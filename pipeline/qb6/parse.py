#!/usr/bin/env python3
"""Parse QB6 static-mirror question pages into pipeline/SCHEMA.md JSONL.

Input : data/corpus/qb6/<subject-dir>/question_node_trees/*.html
Output: data/mapping/qb6/questions.jsonl (+ per-subject parsed.jsonl)

Each page is a server-rendered Rails view of one question node:
  - header h1 "Question <reference code>"
  - meta table (Date / Level / Paper / Time zone / Command term / Q number)
  - one or more `t_qn_question_content` blocks (stem and/or labelled parts)
  - paired `qc_markscheme` blocks
  - "Syllabus sections" tag paths (official IB tags, verbatim)

Granularity quirk: the export contains both whole-question nodes
(`22M.2.SL.TZ2.2a.ii`, question number present) and bare part nodes
(`22M.2.SL.TZ2.a.ii`, no question number) for the same content.  We keep both
through parsing and let dedup.py collapse identical stems, preferring the
record with an explicit question number.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from bs4 import BeautifulSoup, Comment, NavigableString, Tag

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import structured_text as st

PROJ = "/Users/sid/Documents/proj/ib-questionbank"
CORPUS = os.path.join(PROJ, "data", "corpus", "qb6")
MAPPING = os.path.join(PROJ, "data", "mapping", "qb6")

SUBJECT_META = {
    "48-dp-economics": ("Economics", "ECON"),
    "57-dp-biology-first-assessment-2025": ("Biology", "BIO"),
    "58-dp-chemistry-first-assessment-2025": ("Chemistry", "CHEM"),
    "59-dp-physics-first-assessment-2025": ("Physics", "PHYS"),
    "50-dp-mathematics-analysis-and-approaches": ("Mathematics AA", "MAA"),
    "51-dp-mathematics-applications-and-interpretation": ("Mathematics AI", "MAI"),
    "43-dp-biology-last-assessment-2024": ("Biology", "BIO"),
    "45-dp-chemistry-last-assessment-2024": ("Chemistry", "CHEM"),
    "46-dp-physics-last-assessment-2024": ("Physics", "PHYS"),
}

# ---------------------------------------------------------------- helpers
WS_RE = re.compile(r"[ \t\r\f\v]+")
NL_RE = re.compile(r"\n\s*\n+")


def norm_text(s):
    s = s.replace("\xa0", " ")
    s = WS_RE.sub(" ", s)
    s = NL_RE.sub("\n", s)
    return s.strip()


def html_text(node):
    """Serialize question HTML without losing its block/list/table structure."""
    if node is None:
        return ""
    for img in node.select("img.answer-space"):
        img.decompose()

    text_ws = re.compile(r"[ \t\r\f\v\n]+")
    paragraph_tags = {
        "address", "article", "aside", "blockquote", "caption", "dd", "div",
        "dl", "dt", "figcaption", "figure", "footer", "h1", "h2", "h3",
        "h4", "h5", "h6", "header", "main", "nav", "p", "pre", "section",
    }

    def inline_cell(cell):
        value = re.sub(r"\s+", " ", walk_children(cell)).strip()
        return value.replace("|", r"\|")

    def serialize_table(table):
        caption_node = table.find("caption", recursive=False)
        caption = walk_children(caption_node).strip() if caption_node else ""
        rows = [row for row in table.find_all("tr")
                if row.find_parent("table") is table]
        row_data = []
        for row in rows:
            cells = row.find_all(["th", "td"], recursive=False)
            values = [inline_cell(cell) for cell in cells]
            if not values:
                value = re.sub(r"\s+", " ", walk_children(row)).strip()
                values = [value.replace("|", r"\|")] if value else []
            if values:
                row_data.append((row, values))

        lines = []
        for idx, (row, values) in enumerate(row_data):
            lines.append("| " + " | ".join(values) + " |")
            if idx == 0 and (row.find("th") is not None or len(row_data) >= 2):
                lines.append("| " + " | ".join("---" for _ in values) + " |")
        blocks = [block for block in (caption, "\n".join(lines)) if block]
        return "\n\n" + "\n\n".join(blocks) + "\n\n" if blocks else ""

    def serialize_list(list_node):
        ordered = list_node.name.lower() == "ol"
        items = []
        for child in list_node.children:
            if isinstance(child, Tag) and child.name.lower() == "li":
                content = walk_children(child).strip()
                if content:
                    items.append(content if ordered else "- " + content)
            else:
                content = walk(child).strip()
                if content:
                    items.append(content)
        return ("\n\n" if ordered else "\n").join(items)

    def walk(child):
        if isinstance(child, Comment):
            return ""
        if isinstance(child, NavigableString):
            return text_ws.sub(" ", str(child).replace("\xa0", " "))
        if not isinstance(child, Tag):
            return ""
        name = child.name.lower()
        if name == "img":
            return ""
        if name == "br":
            return "\n"
        if name == "hr":
            return "\n\n"
        if name in ("ol", "ul"):
            return "\n\n" + serialize_list(child) + "\n\n"
        if name == "table":
            return serialize_table(child)
        if name in paragraph_tags:
            return "\n\n" + walk_children(child) + "\n\n"
        # Inline formatting and MathML descendants add no structural breaks.
        return walk_children(child)

    def walk_children(parent):
        return "".join(walk(child) for child in parent.children)

    return st.clean_structured(walk_children(node))


def stem_hash(text):
    t = re.sub(r"\s+", " ", (text or "").lower())
    t = re.sub(r"\[[0-9]+\]", "", t)
    t = re.sub(r"[^a-z0-9]+", "", t)
    return hashlib.sha256(t.encode()).hexdigest()[:16]


DATE_RE = re.compile(r"(May|November)\s+(\d{4})", re.I)
CODE_RE = re.compile(
    r"^(?P<session>[0-9]{2}[MN]|SPM|EXEX|EXM)\.(?P<paper>[0-9]+[AB]?)\.(?P<level>[A-Z]{2})"
    r"\.(?P<tz>TZ[0-9]+)\.(?P<rest>.+)$")


def parse_date(s):
    s = (s or "").strip()
    m = DATE_RE.search(s)
    if m:
        mon = "05" if m.group(1).lower() == "may" else "11"
        return f"{m.group(2)}-{mon}", None
    if "specimen" in s.lower():
        y = re.search(r"(\d{4})", s)
        return (f"SPM-{y.group(1)}" if y else "SPM"), True
    if "example" in s.lower():
        return "EXM", True
    return None, None


def parse_code(code):
    """Return dict(session, paper, level, tz, qno, part) from reference code."""
    out = {"session_code": None, "paper": None, "level": None, "tz": None,
           "qno": None, "part": None}
    if not code:
        return out
    m = CODE_RE.match(code.strip())
    if not m:
        return out
    out["session_code"] = m.group("session")
    out["paper"] = m.group("paper")
    out["level"] = m.group("level")
    out["tz"] = m.group("tz")
    rest = m.group("rest")
    dm = re.match(r"^(\d+)(.*)$", rest)
    if dm:
        out["qno"] = dm.group(1)
        out["part"] = dm.group(2).lstrip(".") or None
    else:
        out["part"] = rest.lstrip(".")
    return out


def meta_pairs(soup):
    out = {}
    tbl = soup.select_one("table.meta_info")
    if not tbl:
        return out
    cells = tbl.find_all("td")
    for i in range(0, len(cells) - 1, 2):
        label = cells[i].get_text(" ", strip=True)
        value = cells[i + 1].get_text(" ", strip=True)
        out[label] = value
    return out


# ---------------------------------------------------------------- topics
def parse_syllabus(soup):
    """Official tag paths: list of {path:[{id,label}], codes:[...]}.
    Keeps only the deepest unique paths (root-only paths are skipped when a
    deeper path exists for the same leaf)."""
    paths = []
    h2 = soup.find("h2", string=re.compile("Syllabus sections"))
    if not h2:
        return paths
    container = h2.find_parent("div", class_="p-3") or h2.parent
    for sec in container.select("div.syllabus_section"):
        links = sec.select("a[href*='syllabus_sections/']")
        nodes = []
        for a in links:
            m = re.search(r"syllabus_sections/(\d+)\.html", a.get("href", ""))
            if m:
                nodes.append({"id": m.group(1), "label": norm_text(a.get_text())})
        if nodes:
            paths.append(nodes)
    # dedupe identical paths; drop paths that are prefixes of another path
    uniq = []
    seen = set()
    for p in paths:
        key = tuple(n["id"] for n in p)
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    out = []
    for p in uniq:
        ids = [n["id"] for n in p]
        prefix = False
        for q in uniq:
            qids = [n["id"] for n in q]
            if len(qids) > len(ids) and qids[:len(ids)] == ids:
                prefix = True
                break
        if not prefix:
            out.append(p)
    return out


ECON_OLD_MAP = [
    ("elasticity", "2.5"), ("demand", "2.1"), ("supply", "2.2"),
    ("market equilibrium", "2.3"), ("competitive", "2.3"),
    ("government intervention", "2.7"), ("price control", "2.7"),
    ("subsid", "2.7"), ("tax", "2.7"), ("market failure", "2.8"),
    ("externalit", "2.8"), ("common access", "2.8"), ("public good", "2.8"),
    ("asymmetric information", "2.9"), ("inequalit", "3.4"), ("poverty", "3.4"),
    ("measuring economic activity", "3.1"), ("national income", "3.1"),
    ("ad/as", "3.2"), ("aggregate demand", "3.2"), ("aggregate supply", "3.2"),
    ("macroeconomic objective", "3.3"), ("unemployment", "3.3"),
    ("inflation", "3.3"), ("monetary policy", "3.5"), ("fiscal policy", "3.6"),
    ("supply-side", "3.7"), ("trade", "4.1"), ("protection", "4.2"),
    ("tariff", "4.2"), ("quota", "4.2"), ("economic integration", "4.4"),
    ("exchange rate", "4.5"), ("balance of payments", "4.6"),
    ("sustainable development", "4.7"), ("measuring development", "4.8"),
    ("barrier", "4.9"), ("growth", "4.10"), ("development strateg", "4.10"),
]
SCI_UNIT_RE = re.compile(r"^([A-Z])\s*[\d.]")


def translate_topics(subject, era, paths):
    """Map official tag paths to OUR syllabus-map codes.

    Returns (codes, confidence, verbatim) where verbatim is a compact list of
    the official leaf codes/labels."""
    verbatim = []
    for p in paths:
        leaf = p[-1]
        verbatim.append({"id": leaf["id"], "label": leaf["label"],
                         "path": [n["label"] for n in p]})
    codes = []
    conf = "low"

    if not paths:
        return [], "low", verbatim

    # choose the deepest path, and among equal depth the one with a parseable code
    def parse_econ(p):
        for n in reversed(p):
            m = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", n["label"])
            if m:
                return f"{m.group(1)}.{m.group(2)}"
        return None

    def parse_bio(p):
        for n in reversed(p):
            m = re.match(r"^([A-D])\s*(\d)\.(\d)", n["label"])
            if m:
                return f"{m.group(1)}{m.group(2)}.{m.group(3)}"
        return None

    def parse_chem(p):
        for n in reversed(p):
            m = re.match(r"^(Structure|Reactivity)\s*(\d)\.(\d)", n["label"])
            if m:
                return f"{'S' if m.group(1) == 'Structure' else 'R'}{m.group(2)}.{m.group(3)}"
            m = re.match(r"^([SR])\s*(\d)\.(\d)", n["label"])
            if m:
                return f"{m.group(1)}{m.group(2)}.{m.group(3)}"
        return None

    def parse_phys(p):
        for n in reversed(p):
            m = re.match(r"^([A-E])\.\s*(\d)", n["label"])
            if m:
                return f"{m.group(1)}.{m.group(2)}"
        return None

    def parse_math(p):
        for n in reversed(p):
            m = re.match(r"^([A-Z]?(?:AHL\s*)?)?(\d)\.(\d)", n["label"])
            if m:
                return f"{m.group(2)}.{m.group(3)}"
        return None

    parser = {"Economics": parse_econ, "Biology": parse_bio,
              "Chemistry": parse_chem, "Physics": parse_phys}.get(subject, parse_math)

    def tree_is_current(p):
        """True when the tag path belongs to the live (current) syllabus tree."""
        if subject == "Economics":
            return any("First exams 2022" in n["label"] or
                       re.match(r"^Unit \d", n["label"]) for n in p)
        if subject == "Biology":
            return any(re.match(r"^[A-D]\.\s", n["label"]) and
                       "Topic" not in n["label"] for n in p)
        if subject == "Chemistry":
            return any(re.match(r"^(Structure|Reactivity|S\d|R\d)", n["label"])
                       for n in p)
        if subject == "Physics":
            return any(re.match(r"^[A-E]\.\s", n["label"]) for n in p)
        return True

    # map every path that lands in the current tree (IB also re-tagged some
    # old-session questions into the new tree — keep that crosswalk, but
    # lower confidence for old-era sessions)
    for p in sorted(paths, key=len, reverse=True):
        if not tree_is_current(p):
            continue
        c = parser(p)
        if c and c not in codes and len(codes) < 3:
            codes.append(c)
    if codes:
        conf = "high" if (subject == "Economics" and era == "eco-2022") or \
            (subject in ("Biology", "Chemistry", "Physics") and era == "sci-2025") \
            else "med"
        return sorted(set(codes)), conf, verbatim

    # old / unparsed era: label heuristics for Economics only
    if subject == "Economics":
        for p in paths:
            for n in reversed(p):
                lab = n["label"].lower()
                hit = None
                for kw, code in ECON_OLD_MAP:
                    if kw in lab:
                        hit = code
                        break
                if hit:
                    codes.append(hit)
                    break
        if codes:
            return sorted(set(codes))[:3], "low", verbatim

    return [], "low", verbatim


# ---------------------------------------------------------------- parse
def parse_page(path, subject, subject_dir):
    html = open(path, encoding="utf-8", errors="replace").read()
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    code = ""
    if h1:
        m = re.match(r"\s*Question\s+(.+?)\s*$", h1.get_text(" ", strip=True))
        code = m.group(1) if m else h1.get_text(" ", strip=True)
    meta = meta_pairs(soup)
    c = parse_code(code)

    session, is_specimen = parse_date(meta.get("Date"))
    if not session and c["session_code"]:
        sc = c["session_code"]
        if sc == "SPM":
            session, is_specimen = "SPM", True
        elif sc in ("EXEX", "EXM"):
            session = sc
            is_specimen = True
        else:
            session = f"20{sc[:2]}-{'05' if sc[2] == 'M' else '11'}"
    level = meta.get("Level") or c["level"] or ""
    paper = meta.get("Paper") or c["paper"] or ""
    tz = meta.get("Time zone") or c["tz"] or ""
    qno = c["qno"]
    if not qno:
        qn_meta = (meta.get("Question number") or "").strip()
        if re.match(r"^\d+$", qn_meta):
            qno = qn_meta
    # full question label: explicit question number + sub-part suffix when the
    # page is a leaf node (e.g. 2a.ii); bare part nodes keep just the part.
    if c["part"] and qno:
        q_no = f"{qno}{c['part']}"
    elif c["part"]:
        q_no = c["part"]
    else:
        q_no = qno

    era = None
    if subject == "Economics":
        era = "eco-2022" if (is_specimen or (session and session >= "2022-05")) else "eco-2013"
    elif subject in ("Biology", "Chemistry", "Physics"):
        era = "sci-2025" if (is_specimen or (session and session >= "2025-05")) else "sci-2016"

    container = soup.select_one("div.t_qnt_container_full") or soup
    contents = container.select("div.t_qn_question_content")
    markschemes = container.select("div.qc_markscheme")
    reports = container.select("div.qc_examiners_report")

    # shared stem / data stimulus lives in t_qn_q_resource (P2/P3 especially)
    stem_parts, parts, ms_by_idx = [], [], {}
    resources = container.select("div.t_qn_q_resource") or container.select("div.q_resource")
    for resource in resources:
        rt = st.clean_structured(html_text(resource))
        if rt and (not stem_parts or stem_parts[-1] != rt):
            stem_parts.append(rt)
    ms_iter = 0
    for idx, block in enumerate(contents):
        label_node = block.select_one("div.qn_code_number")
        label = norm_text(label_node.get_text(" ")) if label_node else ""
        label = label.strip("() ") if label else ""
        body = block.select_one("div.qc_body")
        text = html_text(body) if body else ""
        marks_node = block.select_one("div.qc_marks_available")
        marks = None
        if marks_node:
            mm = re.search(r"\[(\d+)\]", marks_node.get_text(" "))
            if mm:
                marks = int(mm.group(1))
        options = []
        if text:
            option_lines = re.findall(r"(?m)^([A-D])[\.\)]\s*(.+)$", text)
            if len(option_lines) >= 2:
                options = [f"{a}. {t}" for a, t in option_lines]
        # markscheme pairing: the next unconsumed ms block after this content
        ms_text = None
        if ms_iter < len(markschemes):
            ms_body = markschemes[ms_iter].select_one("div.card-body")
            ms_text = html_text(ms_body) if ms_body else ""
            if not ms_text and ms_body and ms_body.select("img"):
                ms_text = "[markscheme is image/diagram in source HTML]"
            ms_iter += 1
        if label:
            parts.append({"label": label, "text": text, "marks": marks,
                          "options": options, "markscheme": ms_text})
        else:
            # unlabelled block: stem if labelled parts follow, else whole question
            if any(norm_text(b.select_one("div.qn_code_number").get_text(" "))
                   for b in contents[idx + 1:] if b.select_one("div.qn_code_number")):
                stem_parts.append(text)
            else:
                parts.append({"label": "whole", "text": text, "marks": marks,
                              "options": options, "markscheme": ms_text})
                ms_by_idx[0] = ms_text

    stem_text = st.clean_structured("\n\n".join(p for p in stem_parts if p.strip()))
    max_marks = None
    mm = re.search(r"Maximum\s*mark:\s*(\d+)",
                   meta.get("Marks available", ""), re.I)
    if mm:
        max_marks = int(mm.group(1))
    total_marks = max_marks
    if total_marks is None and parts:
        vals = [p["marks"] for p in parts if p["marks"]]
        total_marks = sum(vals) if vals else None

    ms_parts = {}
    for p in parts:
        if p.get("markscheme"):
            ms_parts[p["label"] or "whole"] = p.pop("markscheme")
        p.pop("markscheme", None)

    if len(parts) == 1 and parts[0]["label"] == "whole":
        # single-node page: the question IS the stem; no sub-parts
        stem_text = st.clean_structured((stem_text + "\n\n" + parts[0]["text"]).strip())
        parts = []

    # assets (real figures only; answer-space placeholders excluded).
    # Inline data: URIs are NOT copied into JSONL (bloat); record hash+bytes,
    # the image itself stays in the raw corpus HTML.
    assets = []
    for img in container.select("img"):
        if "answer-space" in " ".join(img.get("class") or []):
            continue
        src = img.get("src", "")
        if not src or "answer_space" in src:
            continue
        if src.startswith("data:"):
            assets.append({"url": "[embedded data:image in source HTML]",
                           "kind": "image", "sha256": hashlib.sha256(src.encode()).hexdigest()[:16],
                           "bytes_b64": len(src),
                           "alt": norm_text(img.get("alt", ""))})
        else:
            assets.append({"url": src, "kind": "image",
                           "alt": norm_text(img.get("alt", ""))})
    # dedupe by url+hash
    seen = set()
    deduped = []
    for a in assets:
        k = (a["url"], a.get("sha256", ""))
        if k not in seen:
            seen.add(k); deduped.append(a)
    assets = deduped

    paths = parse_syllabus(soup)
    codes, conf, verbatim = translate_topics(subject, era, paths)

    missing_ms = not ms_parts
    flags = []
    if missing_ms:
        flags.append("missing_markscheme")
    if not codes:
        flags.append("topic_unmapped")
    elif conf == "low":
        flags.append("low_conf_topic")
    if subject in ("Biology", "Chemistry", "Physics") and era == "sci-2016":
        flags.append("cross_era_map")
    if subject == "Economics" and era == "eco-2013":
        flags.append("cross_era_map")
    if not qno:
        flags.append("partial_node_no_qno")
    if not session:
        flags.append("missing_session")
    if any("<math" in (p.get("text") or "") for p in parts) or "<math" in stem_text:
        flags.append("math_mathml")
    if any("[markscheme is image" in v for v in ms_parts.values()):
        flags.append("markscheme_image")
    if assets:
        flags.append("stem_includes_diagram")

    rel = os.path.relpath(path, PROJ)
    rec = {
        "id": None,
        "subject": subject,
        "course": level,
        "era": era,
        "session": session,
        "tz": tz or None,
        "paper": paper or None,
        "q_no": q_no or "whole",
        "stem_text": stem_text,
        "parts": parts,
        "total_marks": total_marks,
        "topic_codes": codes,
        "topic_confidence": conf,
        "topic_tags_official": verbatim,
        "difficulty_guess": None,
        "markscheme": {"source_file": rel, "parts": ms_parts},
        "assets": assets,
        "source": {"qb_file": rel, "qb_ref_code": code,
                   "qb_page": os.path.basename(path)},
        "provenance": "Official IB Questionbank (teacher service)",
        "qb_date": meta.get("Date"),
        "qb_command_term": meta.get("Command term") or None,
        "review_flags": flags,
    }
    return rec


def make_id(rec, prefix):
    s = rec["session"] or "NA"
    tz = rec["tz"] or "TZ0"
    paper = rec["paper"] or "P0"
    q = rec["q_no"]
    q = re.sub(r"[^A-Za-z0-9]+", "", str(q)) or "X"
    return f"{prefix}-{rec['course'] or 'XX'}-{s}-{tz}-P{paper}-Q{q}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("subject_dirs", nargs="*", default=None)
    args = ap.parse_args()
    dirs = args.subject_dirs or list(SUBJECT_META)
    os.makedirs(MAPPING, exist_ok=True)
    all_recs = []
    for sdir in dirs:
        if sdir not in SUBJECT_META:
            print("skip unknown subject dir", sdir)
            continue
        subject, prefix = SUBJECT_META[sdir]
        qdir = os.path.join(CORPUS, sdir, "question_node_trees")
        if not os.path.isdir(qdir):
            print("missing", qdir)
            continue
        recs = []
        files = sorted(os.listdir(qdir))
        for i, fn in enumerate(files, 1):
            if not fn.endswith(".html"):
                continue
            p = os.path.join(qdir, fn)
            if os.path.getsize(p) < 500:
                continue
            try:
                rec = parse_page(p, subject, sdir)
            except Exception as e:  # noqa: BLE001
                print(f"  ERR parse {fn}: {str(e)[:120]}")
                continue
            rec["id"] = make_id(rec, prefix)
            rec["_subject_dir"] = sdir
            recs.append(rec)
            if i % 500 == 0:
                print(f"  {sdir}: parsed {i}/{len(files)}")
        # per-subject dump
        out_sub = os.path.join(MAPPING, f"parsed_{prefix.lower()}.jsonl")
        with open(out_sub, "w") as fh:
            for r in recs:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"[{sdir}] parsed {len(recs)} records -> {out_sub}")
        all_recs.extend(recs)

    out = os.path.join(MAPPING, "questions_parsed.jsonl")
    with open(out, "w") as fh:
        for r in all_recs:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"TOTAL parsed {len(all_recs)} -> {out}")


if __name__ == "__main__":
    main()

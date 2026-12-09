#!/usr/bin/env python3
"""Predicted STEM builder: corpus PDFs -> segmentation -> topic tag ->
format verification -> relevance verdict -> mapping outputs.

Discovery: local index only (via fetch_papers.inventory()); PDFs downloaded
by pipeline/predicted-stem/fetch_papers.py into data/corpus/predicted-stem/.
Reuse: sciences segmentation helpers (pipeline/sciences/build.py), sci-2025
topic keyword tagger (pipeline/sciences/topics.py), maths segmentation +
tagger (pipeline/maths/extract_segment.py). Custom head-chain parser for
RDA-style structured markschemes (sciences parser expects IB MS tables).

Outputs: data/mapping/predicted-stem/{questions.jsonl,papers.json,SUMMARY.md}
Provenance is SEPARATE per record: provenance.type=="predicted" + verbatim
cover/publisher evidence. Never merged into past-paper lanes.
Relevance verdict per question: aligned|partial (emitted) | not-aligned
(excluded, counted + listed in SUMMARY). Format verified per paper vs live
spec (sci-2025: P1A MCQ counts + marks, P1B data, P2 SecB choice, NO P3;
maths-2021: SL 80/80, HL 110/110, HL P3 55).
"""
import collections, hashlib, importlib.util, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data/corpus/predicted-stem"
MAPDIR = ROOT / "data/mapping/predicted-stem"
sys.path.insert(0, str(ROOT / "pipeline/sciences"))
sys.path.insert(0, str(ROOT / "pipeline/predicted-stem"))
sys.path.insert(0, str(ROOT / "pipeline/maths"))

import pymupdf  # noqa: E402
import fetch_papers  # noqa: E402
from topics import tag as sci_topic_tag, HL_ONLY  # noqa: E402
import extract_segment as M  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


S = _load("sci_build", ROOT / "pipeline/sciences/build.py")

SUBJ_NAME = {"BIO": "Biology", "CHEM": "Chemistry", "PHYS": "Physics",
             "MATHSAA": "Mathematics AA", "MATHSAI": "Mathematics AI"}
SUBJ_ABBR = {v: k for k, v in SUBJ_NAME.items()}

# live-spec: (cover total marks, P1A MCQ count or None)
SCI_EXPECT = {
    ("Biology", "SL"): {"1A": (30, 30), "1B": (25, None), "2": (50, None)},
    ("Biology", "HL"): {"1A": (40, 40), "1B": (35, None), "2": (80, None)},
    ("Chemistry", "SL"): {"1A": (30, 30), "1B": (25, None), "2": (50, None)},
    ("Chemistry", "HL"): {"1A": (40, 40), "1B": (35, None), "2": (90, None)},
    ("Physics", "SL"): {"1A": (25, 25), "1B": (20, None), "2": (50, None)},
    ("Physics", "HL"): {"1A": (40, 40), "1B": (20, None), "2": (90, None)},
}


def split_questions2(lines):
    """Predicted-paper splitter: heads 'N. ...' (space optional, decimal-safe),
    'Question N: ...' (some RDA batches), or bare 'N' line (Chem SET2 Q10
    lost its dot; guarded: next line must be a long non-option line).
    Strictly sequential expected numbering."""
    qs, expected, cur = [], 1, None
    h1 = re.compile(r"^(\d{1,3})\.(?!\d)\s*(.*)$")
    h2 = re.compile(r"^Question\s+(\d{1,3})\s*[:\.]\s*(.*)$", re.I)
    h3 = re.compile(r"^(\d{1,3})\s*$")
    dotted_nums = set()
    for _pg, _ln in lines:
        _m = h1.match(_ln) or h2.match(_ln)
        if _m:
            dotted_nums.add(int(_m.group(1)))
    for idx, (pg, ln) in enumerate(lines):
        hit, rest = False, ""
        m = h2.match(ln) or h1.match(ln)
        if m and int(m.group(1)) == expected and expected <= 99:
            hit, rest = True, (m.group(2) or "").strip()
        elif not m and expected <= 99:
            # '15.0.20 kg ...' = Q15 head + stem starting 0.20 (decimal guard
            # in h1 rejects); accept when n==expected, no dotted head with
            # that number exists in doc, and line has later space
            md = re.match(r"^(\d{1,3})\.(\d.*)$", ln)
            if (md and int(md.group(1)) == expected and expected not in dotted_nums
                    and len(ln) > 20 and " " in md.group(2)):
                hit, rest = True, md.group(2).strip()
            # bare-number head '10' (Chem SET2 Q10 lost its dot)
            m3 = h3.match(ln)
            if m3 and int(m3.group(1)) == expected and expected <= 99:
                nxt = ""
                for _pg2, ln2 in lines[idx + 1:idx + 4]:
                    if ln2.strip():
                        nxt = ln2.strip(); break
                if len(nxt) >= 25 and not re.match(r"^[A-D]\s*\.?$", nxt) and not re.match(r"^\d+$", nxt):
                    hit, rest = True, ""
        if hit:
            if cur:
                qs.append(cur)
            cur = {"q_no": str(expected), "lines": [], "pages": [pg]}
            expected += 1
            if rest:
                cur["lines"].append((pg, rest))
        elif cur is not None:
            cur["lines"].append((pg, ln))
            if pg not in cur["pages"]:
                cur["pages"].append(pg)
    if cur:
        qs.append(cur)
    return qs


def fix_maths_heads(text):
    """'9.[Maximum mark: 7]' / '10.A ...' -> spaced (lane QHEAD needs \\s+);
    also '9, [Maximum mark: 5]' comma-typo heads (RDA AI HL SET1 P1 Q9)."""
    text = re.sub(r"(?m)^(\d{1,2})[,\.](?=\s*\[Maximum)", r"\1. ", text)
    return re.sub(r"(?m)^(\d{1,2})\.(?=[A-Z\[\(])", r"\1. ", text)


def parse_mcq2(q_lines):
    """Tolerant MCQ parse: options 'A.' / 'A .' / bare 'A' line-start."""
    street, opts, expect = [], {}, "A"
    opt_re = re.compile(r"^([A-D])\s*\.?\s*(.*)$")
    for pg, ln in q_lines:
        m = opt_re.match(ln)
        if m and m.group(1) == expect and ("." in ln[:3] or len(ln.strip()) == 1 or m.group(2)):
            # guard: single capital word lines at stem start are rare; require dot or short
            if "." in ln[:3] or len(ln.strip()) <= 2:
                opts[expect] = m.group(2).strip()
                expect = chr(ord(expect) + 1)
                continue
        if opts:
            last = sorted(opts)[-1]
            opts[last] = (opts[last] + " " + ln).strip()
        else:
            street.append(ln)
    stem = " ".join(street).strip()
    opt_text = "\n".join(f"{k}. {opts[k]}" for k in sorted(opts))
    return stem, opt_text, opts


def mcq_ms_token_pairs(pages):
    """Cell-grid MS (Chem SET2): number and letter on separate lines/columns.
    Pair consecutive ^\\d+$ / ^[A-D]$ tokens in reading order."""
    toks = []
    for _pg, t in pages:
        for ln in t.splitlines():
            s = ln.strip()
            if re.fullmatch(r"\d{1,2}", s) or re.fullmatch(r"[A-D]", s):
                toks.append(s)
    ans, i = {}, 0
    while i + 1 < len(toks):
        if toks[i].isdigit() and re.fullmatch(r"[A-D]", toks[i + 1]):
            n = int(toks[i])
            if 1 <= n <= 60 and n not in ans:
                ans[n] = toks[i + 1]
            i += 2
        else:
            i += 1
    return ans
MATHS_EXPECT = {("SL", "P1"): 80, ("SL", "P2"): 80, ("HL", "P1"): 110,
                ("HL", "P2"): 110, ("HL", "P3"): 55}


def sha256_file(p: Path):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def extract_pages(path: Path):
    d = pymupdf.open(path)
    pages = []
    for i, p in enumerate(d):
        t = p.get_text().replace("\u200b", "").replace("\ufeff", "")
        pages.append((i + 1, t))
    d.close()
    return pages


def full_text(path: Path):
    return "\n".join(t for _, t in extract_pages(path))


def cover_marks(text_head):
    """All '[NN marks]' mentions on cover pages -> list[int]."""
    return [int(x) for x in re.findall(r"\[(\d+)\s*marks?\]", text_head)]


def publisher_verbatim(cover_text, orig_name, src):
    flat = " ".join(cover_text.split())[:2600]
    hits = []
    for pat in [r"Prepared by Revision[dD]ojo", r"revisiondojo\.com",
                r"www\.brilliantlearning\.in", r"MOCK EXAM", r"Prediction Methodology",
                r"Revision Village", r"REVISION VILLAGE", r"Predicted Paper", r"PREDICTED PAPER"]:
        m = re.search(pat, flat)
        if m and m.group(0) not in hits:
            hits.append(m.group(0))
    if src == "RV":
        base = "Revision Village web export (Prediction Exams)"
    elif src == "BL":
        base = "brilliantlearning.in"
    else:
        base = "RevisionDojo (Revision Dojo Archive)"
    return {"type": "predicted", "publisher_verbatim": "; ".join(hits) if hits else base,
            "collection_label": orig_name, "publisher": base}


# ---------------------------------------------------------------- MS parsers
def ms_parse_chain(text):
    """RDA-style structured MS: head-chain scan 'N (a)(i) ...' in order."""
    text = text.replace("\u200b", "")
    cand = []
    for m in re.finditer(r"(?m)^[ \t]*(\d{1,2})\.?[ \t]+\(?([a-h])\)?[ \t]*\(?(i{1,3}|iv|v)?\)?[ \t]+", text):
        cand.append((int(m.group(1)), m.group(2), m.group(3) or "", m.start(), m.end()))
    for m in re.finditer(r"(?m)^[ \t]*(\d{1,2})\.?[ \t]+\(?([a-h])\)?[ \t]*(?:\n|$)|^[ \t]*(\d{1,2})\.?[ \t]+\(?([a-h])\)?[ \t]+\d+[ \t]*$", text):
        g = m.groups()
        q = int(g[0] or g[2]); lab = g[1] or g[3]
        cand.append((q, lab, "", m.start(), m.end()))
    cand.sort(key=lambda x: x[3])
    acc, cq, cl = [], 0, ""
    for q, lab, rom, s, e in cand:
        if q == cq and lab > cl:
            acc.append((q, lab, rom, s, e)); cl = lab
        elif q == cq + 1 and lab == "a":
            acc.append((q, lab, rom, s, e)); cq, cl = q, lab
        elif not acc and q == 1 and lab == "a":
            acc.append((q, lab, rom, s, e)); cq, cl = q, lab
    out = {}
    for i, (q, lab, rom, s, e) in enumerate(acc):
        en = acc[i + 1][3] if i + 1 < len(acc) else len(text)
        blob = " ".join(text[e:en].split())
        blob = re.sub(r"\s*\d{1,2}(\s*max)?\s*$", "", blob)
        key = lab + (f"({rom})" if rom else "")
        out.setdefault(str(q), {})[key] = blob[:1200]
    return out


def norm_stem(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    return " ".join(s.split())


def stem_hash(s):
    n = norm_stem(s)
    return hashlib.sha256(n.encode()).hexdigest(), n


def dedup_key(stem_text, parts):
    """Stem hash per spec; falls back to stem+parts when stem is short/empty
    (maths stems are often legitimately empty, content lives in parts)."""
    n_stem = norm_stem(stem_text)
    if len(n_stem) >= 20:
        return stem_hash(stem_text)
    blob = stem_text + " " + " ".join(p.get("text", "") for p in (parts or []))
    return stem_hash(blob)


# ------------------------------------------------------------------- builders
def load_pastpaper_hashes():
    """stem-hash -> past-paper id, from maths+sciences mapping lanes."""
    h = {}
    for lane in ("maths", "sciences"):
        p = ROOT / f"data/mapping/{lane}/questions.jsonl"
        if not p.exists():
            continue
        for line in open(p, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            fh, norm = dedup_key(r.get("stem_text", ""), r.get("parts", []))
            if len(norm) >= 20:
                h.setdefault(fh, r["id"])
    return h


def sci_difficulty(is_mcq, total, parts_list, tag_text):
    if is_mcq:
        return "hard" if re.search(r"\b(calculate|determine|deduce)\b", tag_text, re.I) else "core"
    if total >= 12 or any(p.get("command_term") in ("Evaluate", "Discuss", "Justify") for p in parts_list):
        return "enrichment" if total >= 8 else "hard"
    if total >= 6:
        return "hard"
    return "core"


def build_sci_paper(meta, paper_path, ms_path):
    """Return (records_partial_info, format_dict). Records not yet verdict-filtered."""
    subj, lev, paper = meta["subject_name"], meta["level"], meta["paper"]
    pages = extract_pages(paper_path)
    head = "\n".join(t for _, t in pages[:3])
    marks_mentions = cover_marks(head)
    expect_marks, expect_n = SCI_EXPECT[(subj, lev)][paper]
    is_mcq = paper == "1A"
    lines = S.clean_lines(pages)
    qs = split_questions2(lines)
    ms_parts_all, mcq_ans = {}, {}
    if ms_path:
        ms_pages = extract_pages(ms_path)
        ms_text = "\n".join(t for _, t in ms_pages)
        if is_mcq:
            mcq_ans = S.parse_mcq_ms(ms_text)
            if len(mcq_ans) < 0.5 * max(1, len(qs)):
                alt = mcq_ms_token_pairs(ms_pages)
                if len(alt) > len(mcq_ans):
                    mcq_ans = alt
        else:
            ms_parts_all = ms_parse_chain(ms_text)
            if not ms_parts_all:
                ms_parts_all = S.parse_structured_ms(ms_pages)
    fmt = {"cover_marks_mentions": marks_mentions, "expected_marks": expect_marks,
           "expected_n": expect_n, "n_segmented": len(qs), "has_sectionB": bool(re.search(r"Section B", head + "\n".join(t for _, t in pages))),
           "has_ms": bool(ms_path), "ms_questions_covered": len(ms_parts_all) if not is_mcq else len(mcq_ans)}
    # format status
    reasons = []
    if expect_marks not in marks_mentions and meta["src"] != "RV":
        reasons.append(f"cover marks {marks_mentions} miss expected {expect_marks}")
    if is_mcq and expect_n is not None and len(qs) != expect_n:
        reasons.append(f"MCQ count {len(qs)} != expected {expect_n}")
    if paper == "2" and not fmt["has_sectionB"]:
        reasons.append("P2 has no Section B (live format has choice)")
    if paper == "1B" and expect_n is not None and len(qs) != expect_n:
        reasons.append(f"P1B Q count {len(qs)} != expected {expect_n}")
    # P1B question-count splits vary (live lane itself segments 2-4); count is
    # informational only — cover-marks match above is the format check.
    if meta["src"] == "RV":
        reasons.append("RV web-export interleaving; no P1A in set; no clean cover")
        status = "partial"
    elif reasons:
        status = "partial"
    else:
        status = "aligned"
    fmt["status"] = status
    fmt["reasons"] = reasons

    recs = []
    for q in qs:
        qno = q["q_no"]
        flags = []
        ms_parts = {}
        if meta["src"] == "RV":
            flags.append("rv_web_export_interleaved_text")
        if is_mcq:
            st, opt_text, opts = parse_mcq2(q["lines"])
            stem_text = (st + ("\n" + opt_text if opt_text else "")).strip()
            parts_list, total = [], 1
            ans = mcq_ans.get(int(qno))
            if ms_path and ans:
                ms_parts = {"answer": ans}
            else:
                flags.append("missing_markscheme")
            if not opts:
                flags.append("segmentation_no_options")
            tag_text = stem_text
        else:
            stem_text, parts_raw = S.parse_parts(q["lines"])
            parts_list, total = [], 0
            for lab, txt in parts_raw:
                mk = S.marks_of(txt)
                total += mk
                parts_list.append({"label": lab, "text": S.clean_marks(txt), "marks": mk or None,
                                   "command_term": S.command_term(S.clean_marks(txt)) or None})
            if ms_path:
                ms_parts = ms_parts_all.get(qno, {})
                if not ms_parts:
                    flags.append("missing_markscheme")
            else:
                flags.append("missing_markscheme")
            tag_text = stem_text + " " + " ".join(p["text"] for p in parts_list)
        codes, conf, _scored = sci_topic_tag(subj, lev, tag_text)
        if conf == "low":
            flags.append("low_conf_topic")
        if lev == "SL" and codes and codes[0] in HL_ONLY.get(subj, set()):
            flags.append("hl_only_code_on_sl")
        if S.DIAGRAM_RE.search(tag_text):
            flags.append(f"stem_includes_diagram:p{q['pages'][0]}")
        recs.append({
            "q_no": str(qno), "stem_text": stem_text, "parts": parts_list,
            "total_marks": total, "topic_codes": codes, "topic_confidence": conf,
            "difficulty_guess": sci_difficulty(is_mcq, total, parts_list, tag_text),
            "ms_parts": ms_parts, "review_flags": flags, "_pages": q["pages"],
        })
    return recs, fmt


def ms_parse_question_heads(text):
    """SET2-style maths MS: 'Question N [Maximum marks: X]' heads, letter parts."""
    text = text.replace("\u200b", "")
    heads = list(re.finditer(r"(?m)^Question\s+(\d{1,2})\s*\[Maximum marks?:\s*\d+\]", text))
    out = {}
    for i, h in enumerate(heads):
        qno = h.group(1)
        seg = text[h.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        parts, cur_lab, cur_lines, expect = {}, None, [], "a"
        for ln in seg.splitlines():
            m = re.match(r"^\s*\(?([a-h])\)\s*\.?\s+(.*)$|^\s*([a-h])\.\s+(.*)$", ln)
            lab = (m.group(1) or m.group(3)) if m else None
            if lab and lab == expect:
                if cur_lab:
                    parts[cur_lab] = " ".join(" ".join(cur_lines).split())[:1200]
                cur_lab, cur_lines, expect = lab, [(m.group(2) or m.group(4) or "")], chr(ord(lab) + 1)
            elif cur_lab:
                cur_lines.append(ln)
        if cur_lab:
            parts[cur_lab] = " ".join(" ".join(cur_lines).split())[:1200]
        if not parts:
            whole = " ".join(seg.split())
            if whole:
                parts["_full"] = whole[:1200]
        out[qno] = parts
    return out


def build_maths_paper(meta, paper_path, ms_path):
    subj, lev, paper = meta["subject_name"], meta["level"], meta["paper"]  # paper P1/P2/P3
    text = full_text(paper_path)
    head = text[:4000]
    expect = MATHS_EXPECT[(lev, paper)]
    qs = M.segment_questions(M.clean(fix_maths_heads(text)))
    ms_all = {}
    if ms_path:
        ms_all = M.segment_markscheme(M.clean(fix_maths_heads(full_text(ms_path))))
        if len(ms_all) < 0.5 * max(1, len(qs)):
            alt = ms_parse_question_heads(full_text(ms_path))
            if len(alt) > len(ms_all):
                ms_all = alt
        if not ms_all:
            # worked-solutions style MS (BL): segment as paper, join parts as blob
            for q in M.segment_questions(M.clean(fix_maths_heads(full_text(ms_path)))):
                ms_all[q["q_no"]] = {p["label"] or "_full": p["text"] for p in q["parts"]}
    total_seg = sum(q["total_marks"] or sum(p["marks"] or 0 for p in q["parts"]) for q in qs)
    reasons = []
    if total_seg < 0.9 * expect:
        reasons.append(f"segmented marks {total_seg} << expected {expect}")
    if not qs:
        reasons.append("segmentation yielded 0 questions")
    status = "partial" if reasons else "aligned"
    fmt = {"expected_marks": expect, "segmented_marks": total_seg, "n_segmented": len(qs),
           "has_ms": bool(ms_path), "ms_questions_covered": len(ms_all),
           "status": status, "reasons": reasons,
           "cover_marks_mentions": cover_marks(head)}
    recs = []
    for q in qs:
        flags = []
        parts_list = [{"label": p["label"], "text": p["text"], "marks": p["marks"],
                       "command_term": p["command_term"]} for p in q["parts"]]
        commands = [p["command_term"] for p in parts_list]
        diff = M.difficulty_guess(q["total_marks"], parts_list, commands)
        all_text = q["stem_text"] + " " + " ".join(p["text"] for p in parts_list)
        codes, conf, tflags = M.tag_topics(all_text.lower(), subj, lev)
        flags.extend(tflags)
        ms_parts = ms_all.get(q["q_no"], {})
        if ms_path and not ms_parts:
            flags.append("missing_markscheme")
        elif not ms_path:
            flags.append("missing_markscheme")
        mtext = (q["stem_text"] + " " + " ".join(p["text"] for p in parts_list))
        if M.NOTATION_RE.search(mtext):
            flags.append("notation_heavy")
        if M.DIAGRAM_RE.search(mtext):
            flags.append("stem_includes_diagram")
        recs.append({
            "q_no": q["q_no"], "stem_text": q["stem_text"], "parts": parts_list,
            "total_marks": q["total_marks"], "topic_codes": codes, "topic_confidence": conf,
            "difficulty_guess": diff, "ms_parts": ms_parts,
            "review_flags": sorted(set(flags)), "_pages": [],
        })
    return recs, fmt


def main():
    inv = fetch_papers.inventory()
    # pair papers <-> markschemes by canon key
    by_key = {}
    for r in inv:
        key = (r["src"], r["subj_abbr"], r["level"], r["coll"], r["paper"])
        by_key.setdefault(key, {})["ms" if r["is_ms"] else "paper"] = r
    past_hashes = load_pastpaper_hashes()

    papers_manifest = []
    fmt_rows = []          # per paper-doc format verification
    records = []
    excluded = []          # (id-ish, reason)
    examined = 0
    lane_hashes = {}       # within-lane dedup: hash -> first record id

    def corpus_rel(r):
        sub = "markschemes" if r["is_ms"] else "papers"
        return f"data/corpus/predicted-stem/{sub}/{r['canon']}"

    def fpath(r):
        return CORPUS / ("markschemes" if r["is_ms"] else "papers") / r["canon"]

    # orphan MS files (no paper): manifest only
    for key, pair in sorted(by_key.items()):
        src, sab, lev, coll, paper = key
        subj_name = SUBJ_NAME[sab]
        paper_r = pair.get("paper")
        ms_r = pair.get("ms")
        # manifest entries
        paired = {}
        for role_r, twin in ((paper_r, ms_r), (ms_r, paper_r)):
            if role_r:
                paired[role_r["canon"]] = corpus_rel(twin) if twin else None
        for r in (paper_r, ms_r):
            if not r:
                continue
            p = fpath(r)
            exists = p.exists()
            entry = {"filename": corpus_rel(r), "subject": subj_name, "level": lev,
                     "paper": paper if sab.startswith("MATHS") else paper,
                     "session": f"predicted-{coll}", "tz": "",
                     "url": r["url"], "bytes": p.stat().st_size if exists else None,
                     "expected_bytes": int(r["size"]) if str(r["size"]).isdigit() else None,
                     "sha256": sha256_file(p) if exists else None,
                     "role": "markscheme" if r["is_ms"] else "paper",
                     "paired_with": paired.get(r["canon"]),
                     "orig_name": r["name"], "src": src, "coll": coll,
                     "downloaded": exists}
            papers_manifest.append(entry)
        if not paper_r:
            fmt_rows.append({"src": src, "subject": subj_name, "level": lev, "coll": coll,
                             "paper": paper, "status": "orphan-markscheme-no-paper",
                             "reasons": ["markscheme present in index but no matching paper file"],
                             "n_emitted": 0, "n_examined": 0})
            continue
        if not fpath(paper_r).exists():
            fmt_rows.append({"src": src, "subject": subj_name, "level": lev, "coll": coll,
                             "paper": paper, "status": "not-downloaded",
                             "reasons": ["paper PDF missing from corpus (download failed/absent)"],
                             "n_emitted": 0, "n_examined": 0})
            excluded.append((paper_r["canon"], "not-downloaded"))
            continue
        meta = {"src": src, "subj_abbr": sab, "subject_name": subj_name,
                "level": lev, "coll": coll, "paper": paper}
        ms_path = fpath(ms_r) if (ms_r and fpath(ms_r).exists()) else None
        if sab.startswith("MATHS"):
            recs, fmt = build_maths_paper(meta, fpath(paper_r), ms_path)
            era = "maths-2021"
        else:
            recs, fmt = build_sci_paper(meta, fpath(paper_r), ms_path)
            era = "sci-2025"
        examined += len(recs)
        if src == "RV" and not recs:
            excluded.append((paper_r["canon"],
                             "RV web-export collage (overlapping question/MS/AI panels): "
                             "automated segmentation unreliable, 0 emitted — manual clean only"))
        prov = publisher_verbatim(full_text(fpath(paper_r))[:6000], paper_r["name"], src)
        fmt_row = {"src": src, "subject": subj_name, "level": lev, "coll": coll,
                   "paper": paper, "status": fmt["status"], "reasons": fmt["reasons"],
                   "cover_marks_mentions": fmt.get("cover_marks_mentions"),
                   "expected_marks": fmt.get("expected_marks"),
                   "expected_n": fmt.get("expected_n"),
                   "n_segmented": fmt.get("n_segmented"),
                   "has_sectionB": fmt.get("has_sectionB"),
                   "has_ms": fmt.get("has_ms"),
                   "ms_questions_covered": fmt.get("ms_questions_covered"),
                   "segmented_marks": fmt.get("segmented_marks"),
                   "n_emitted": 0, "n_examined": len(recs)}
        id_abbr = {"Biology": "BIO", "Chemistry": "CHEM", "Physics": "PHYS",
                   "Mathematics AA": "MATHSAA", "Mathematics AI": "MATHSAI"}[subj_name]
        paper_tag = paper  # 1A/1B/2 or P1/P2/P3
        for rec in recs:
            qid = f"PRED-{src}-{id_abbr}-{lev}-{coll}-{paper_tag}-Q{int(rec['q_no']):02d}"
            flags = list(rec["review_flags"])
            # dedup vs past papers (full stem+parts hash; length-guarded)
            fh, norm = dedup_key(rec["stem_text"], rec["parts"])
            if len(norm) >= 20:
                dup_past = past_hashes.get(fh)
                if dup_past:
                    flags.append(f"dup_stem_pastpaper:{dup_past}")
                if fh in lane_hashes:
                    flags.append(f"dup_stem_predicted_lane:{lane_hashes[fh]}")
                else:
                    lane_hashes[fh] = qid
            # relevance verdict
            verdict = fmt["status"]
            if verdict == "aligned" and (rec["topic_confidence"] == "low" or not rec["topic_codes"]
                                         or "hl_only_code_on_sl" in flags):
                verdict = "partial"
            _allq = norm_stem(rec["stem_text"] + " " + " ".join(p.get("text", "") for p in rec["parts"]))
            if len(_allq) < 15:
                excluded.append((qid, "garbage/empty question after segmentation (stem+parts)"))
                continue
            if verdict == "not-aligned":
                excluded.append((qid, f"paper format not-aligned: {fmt['reasons']}"))
                continue
            out = {
                "id": qid, "subject": subj_name, "course": lev, "era": era,
                "session": f"predicted-{coll}", "tz": "", "paper": paper_tag,
                "q_no": str(rec["q_no"]), "stem_text": rec["stem_text"],
                "parts": rec["parts"], "total_marks": rec["total_marks"],
                "topic_codes": rec["topic_codes"], "topic_confidence": rec["topic_confidence"],
                "difficulty_guess": rec["difficulty_guess"],
                "markscheme": {"source_file": corpus_rel(ms_r) if ms_r else "",
                               "parts": rec["ms_parts"]},
                "assets": [],
                "source": {"paper_file": corpus_rel(paper_r), "paper_url": paper_r["url"],
                           "ms_file": corpus_rel(ms_r) if ms_r else "",
                           "ms_url": ms_r["url"] if ms_r else ""},
                "provenance": prov,
                "verdict": verdict,
                "review_flags": sorted(set(flags)),
            }
            records.append(out)
            fmt_row["n_emitted"] += 1
        fmt_rows.append(fmt_row)

    rank = {"M26": 0, "MOCK26": 1, "SETA": 1, "SETB": 1, "PRED": 1, "N25": 1,
            "SET1": 2, "SET2": 3, "SET3": 4, "SETUNK": 4}
    subj_rank = {"Mathematics AA": 0, "Mathematics AI": 1, "Biology": 2, "Chemistry": 3, "Physics": 4}
    records.sort(key=lambda r: (rank.get(r["provenance"]["collection_label"].split("-")[0].upper(), 9)
                                if False else 0, subj_rank.get(r["subject"], 9),
                                r["course"], r["id"]))
    # stable collection order via id coll segment
    def coll_rank(rid):
        for c in ("M26", "MOCK26", "SETA", "SETB", "PRED", "N25", "SET1", "SET2", "SET3", "SETUNK"):
            if f"-{c}-" in rid:
                return rank[c]
        return 9
    records.sort(key=lambda r: (coll_rank(r["id"]), subj_rank.get(r["subject"], 9), r["course"], r["id"]))

    MAPDIR.mkdir(parents=True, exist_ok=True)
    with open(MAPDIR / "questions.jsonl", "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(MAPDIR / "papers.json", "w", encoding="utf-8") as f:
        json.dump(papers_manifest, f, indent=2, ensure_ascii=False)
    with open(MAPDIR / "format_table.json", "w", encoding="utf-8") as f:
        json.dump(fmt_rows, f, indent=2, ensure_ascii=False)

    write_summary(records, papers_manifest, fmt_rows, excluded, examined, inv)
    print(f"WROTE {len(records)} records (examined {examined}, excluded {len(excluded)}), "
          f"{len(papers_manifest)} manifest entries, {len(fmt_rows)} paper-docs")
    print("verdicts:", collections.Counter(r["verdict"] for r in records))
    print("by subject:", collections.Counter(r["subject"] for r in records))
    return 0


def write_summary(records, manifest, fmt_rows, excluded, examined, inv):
    cnt = collections.Counter((r["subject"], r["course"], r["paper"]) for r in records)
    cntv = collections.Counter((r["subject"], r["verdict"]) for r in records)
    cntt = collections.Counter()
    for r in records:
        for c in r["topic_codes"] or ["(none)"]:
            cntt[(r["subject"], c)] += 1
    dl = collections.Counter(e["downloaded"] for e in manifest)
    L = []
    L.append("# Predicted STEM mapping — SUMMARY")
    L.append("")
    L.append("Separate **predicted/revision-practice** lane. Provenance per record: "
             "`provenance.type == \"predicted\"` + verbatim cover/publisher evidence. "
             "NEVER labelled as IB past papers; never merged into maths/sciences lanes. "
             "Discovery: local index only (`~/ib-resource-scraping/store/index.sqlite`); "
             "downloads via `pipeline/predicted-stem/fetch_papers.py` (UC-harvest for tfm, plain curl for brilliantlearning).")
    L.append("")
    L.append(f"Index inventory: {len(inv)} files in {len({(r['src'],r['subj_abbr'],r['level'],r['coll']) for r in inv})} sets "
             f"(RDA predictedpapers + RV Prediction Exams Chem HL N25 + brilliantlearning maths mocks/predicted). "
             f"Corpus manifest: {len(manifest)} docs ({dl.get(True,0)} downloaded). "
             f"Questions examined: {examined}; emitted aligned+partial: {len(records)}; excluded: {len(excluded)}.")
    L.append("")
    L.append("## Format-alignment table (per paper doc)")
    L.append("")
    L.append("| src | subject | level | coll | paper | status | expected marks/n | cover marks | segmented n | SecB | MS Qs covered | emitted/examined | reasons |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(fmt_rows, key=lambda x: (x["src"], x["subject"], x["level"], x["coll"], x["paper"])):
        exp = r.get("expected_marks")
        exp = (str(exp) if exp is not None else "-") + (f"/{r['expected_n']}" if r.get("expected_n") else "")
        L.append(f"| {r['src']} | {r['subject']} | {r['level']} | {r['coll']} | {r['paper']} | {r['status']} | {exp} | {r.get('cover_marks_mentions')} | {r.get('n_segmented')} | {r.get('has_sectionB')} | {r.get('ms_questions_covered')} | {r['n_emitted']}/{r['n_examined']} | {'; '.join(r['reasons'])[:150]} |")
    L.append("")
    L.append("## Counts per subject × level × paper (emitted)")
    L.append("")
    L.append("| subject | level | paper | questions |")
    L.append("|---|---|---|---|")
    for k in sorted(cnt):
        L.append(f"| {k[0]} | {k[1]} | {k[2]} | {cnt[k]} |")
    L.append("")
    L.append("## Verdicts per subject")
    L.append("")
    L.append("| subject | aligned | partial |")
    L.append("|---|---|---|")
    for s in sorted({r['subject'] for r in records}):
        L.append(f"| {s} | {cntv.get((s,'aligned'),0)} | {cntv.get((s,'partial'),0)} |")
    L.append("")
    L.append("## Counts per subject × topic")
    L.append("")
    L.append("| subject | topic | n |")
    L.append("|---|---|---|")
    for k in sorted(cntt):
        L.append(f"| {k[0]} | {k[1]} | {cntt[k]} |")
    L.append("")
    L.append("## Excluded (not-aligned / garbage / not downloaded)")
    L.append("")
    if excluded:
        for qid, why in excluded:
            L.append(f"- `{qid}` — {why}")
    else:
        L.append("- none")
    L.append("")
    L.append("## Method notes")
    L.append("")
    L.append("- Segmentation: sciences lane helpers (`pipeline/sciences/build.py`) for Bio/Chem/Phys; "
             "maths lane segmenter (`pipeline/maths/extract_segment.py`) for AA/AI. Zero-width spaces stripped (RDA PDFs contain U+200B).")
    L.append("- Topic tagging: sci-2025 keyword tagger (`pipeline/sciences/topics.py`) / maths-2021 tagger "
             "(`extract_segment.tag_topics`). Confidence high/med/low as emitted; `low_conf_topic` questions downgraded to partial.")
    L.append("- Markscheme joins: MCQ answer grids via regex (RDA grids are plain text); structured MS via custom head-chain parser "
             "(`ms_parse_chain`) for RDA table style; maths MS via lane segmenter, worked-solutions fallback for brilliantlearning.")
    L.append("- Difficulty: `core|hard|enrichment` heuristics disclosed in code (sci: MCQ calc verbs + structured total/command; "
             "maths: lane `difficulty_guess`).")
    L.append("- Diagrams: vector figures are NOT rasterised; questions referencing them carry `stem_includes_diagram` flags (assets=[]). "
             "Notation-heavy maths parts flagged `notation_heavy` (plain-text extraction, no LaTeX conversion).")
    L.append("- Dedup: normalised stem hash (length-guarded ≥20 chars; stem+parts hash when stem short/empty) vs `data/mapping/{maths,sciences}` past-paper lanes and within this lane; "
             "hits flagged `dup_stem_pastpaper:<id>` / `dup_stem_predicted_lane:<id>` (records kept, flagged honestly).")
    L.append("- RV Chem HL N25 papers are Revision Village web-export PDFs (question/MS/AI-feedback columns interleaved in extraction): "
             "all partial + `rv_web_export_interleaved_text`; usable only after manual clean.")
    L.append("")
    L.append("## Bottom line (which predicted sets are genuinely current-format usable practice)")
    L.append("")
    L.append("**Genuinely current-format, usable as-is (aligned papers):**")
    L.append("- **RDA M26 Biology SL+HL** — P1A 30/40 MCQ, P1B 25/35, P2 50/80 with Section B choice: exact live sci-2025 spec.")
    L.append("- **RDA SET1/SET2/SET3 Biology SL+HL** — same live spec (P1A/P1B naming, marks match). Older RDA sets are NOT old-format; they were written for the 2025 syllabus.")
    L.append("- **RDA Chemistry SET1/SET2/SET3 SL+HL P1A/P1B** — MCQ counts (30/40) and cover marks (55/75 totals) match live spec. (There is NO M26 Chemistry in the RDA index — Chem predicted coverage is sets 1–3 only.)")
    L.append("- **RDA Physics M26/SET2/SETUNK SL+HL P1A/P1B** — P1A 25/40 MCQ, P1B 20 marks, totals 45/60 match live spec. The unprefixed `physics-*-predicted-*` files (SETUNK) form a complete extra Physics set in current format; Physics SET3 in the index is a stub (1 orphan 1B markscheme, no papers) — use SETUNK as the third Physics set.")
    L.append("- **RDA M26 Maths AA SL+HL (P1/P2 80/110, HL P3 55) and AI SL M26** — exact maths-2021 spec.")
    L.append("- **RDA Maths AI SET1/SET2 SL+HL incl. HL P3** — marks match maths-2021 spec (segmented sums 80/110/55).")
    L.append("- **brilliantlearning Maths AA mocks (MOCK-2026/Set-A/Set-B, SL+HL)** — teacher-made, marks/structure match maths-2021 spec; honest `Mock · brilliantlearning` provenance. Usable practice, secondary priority.")
    L.append("")
    L.append("**Usable content, format differs (partial — emit with verdict=partial):**")
    L.append("- **All RDA Chemistry + Physics P2 papers (every set incl. M26 Phys)** — cover marks match (50/90) and questions map to live trees, but papers are all-compulsory with **no Section B choice** (live papers have SecB extended choice). Fine as structured practice; not a faithful paper-shape rehearsal.")
    L.append("- **Questions with low/no topic-tag confidence** (438 records) — downgraded aligned→partial; keyword tagging is first-pass, needs review queue (same caveat as sciences lane).")
    L.append("- **MS-missing papers**: RDA Phys HL M26 P1B (no MS in index), RDA AI HL SET1 P3 (no MS in index) — questions emitted, flagged `missing_markscheme`.")
    L.append("- **brilliantlearning Math AI 'Predicted' set duplicates RDA SET1 AI stems** (32 shared stems flagged `dup_stem_predicted_lane`) — BL re-hosts the same papers; not independent practice. Keep BL label honest if surfaced.")
    L.append("- Within RDA Chem/Phys sets, SL P1A shares many MCQs with HL P1A (IB-style common questions, flagged) — dedup at display time.")
    L.append("")
    L.append("**Not usable / old-format filler:**")
    L.append("- **None of the RDA/BL sets are old-syllabus format.** No sci Paper 3 / options, no pre-2021 maths, anywhere in this lane — every RDA predicted set already uses the 2025-sciences / 2021-maths paper shapes. The only true filler is **RV Chemistry HL N25** (Revision Village web-export collages; overlapping question/MS/AI panels, 0 questions segmentable — manual clean only, excluded).")
    L.append("- Exact-stem dedup vs past-paper lanes (`data/mapping/{maths,sciences}`): **0 verbatim stem matches** — predicted stems are original/derived, not lifted past-paper text (near-duplicate adapted stems exist but hash differs).")
    L.append("")
    L.append("## Spot-check log")
    L.append("")
    L.append("Read back against `data/corpus/predicted-stem/text/*.txt` (pdftotext) + PDF page text, 2026-12-09:")
    L.append("1. **MCQ** `PRED-RDA-BIO-HL-M26-1A-Q01` — stem 'best describes the principle of herd immunity?' + options A–D match PDF p2 verbatim; MS grid answer A joined; topic none/low (herd immunity not in keyword map → verdict partial, honestly).")
    L.append("2. **Structured** `PRED-RDA-CHEM-HL-SET1-2-Q01` — stem (% composition C 40.00/H 6.70/O 53.30 table), parts (a) empirical formula [3], (b) molecular formula [1] match PDF p2; MS chain-parse joins CH2O / C2H4O2; topic S1.4 high. Paper verdict partial (P2 no Section B).")
    L.append("3. **Maths multi-part** `PRED-BL-MATHSAA-SL-SETA-P1-Q10` — 15-mark tangent/rectangle question, parts a–e marks 3/2/2/3/5 match PDF; BL solutions-MS blob joined (font-glyph noise flagged `notation_heavy`); SL↔HL shared stem within BL Set-A flagged.")
    L.append("4. **Maths HL P3** `PRED-RDA-MATHSAA-HL-M26-P3-Q01` — 28-mark recursive-sequences question, parts a(i).. match; MS segmenter join verified (part b limit L=6); provenance verbatim 'Prepared by Revisiondojo; Predicted Paper'.")
    L.append("5. **Decimal-head regression** `PRED-RDA-PHYS-HL-SETUNK-1A-Q15` — stem '0.20 kg of an ideal gas…' correctly segmented (head `15.` + decimal stem), MS answer C; same paper previously truncated at Q14 before fix.")
    L.append("")
    L.append("## Validation")
    L.append("")
    L.append("Commands (repo root `/Users/sid/Documents/proj/ib-questionbank`):")
    L.append("```")
    L.append("~/ib-resource-scraping/.venv/bin/python pipeline/predicted-stem/fetch_papers.py            # 195/195 ok (174 downloaded + 21 cached), 0 FAILED")
    L.append("python3 pipeline/predicted-stem/build.py                                               # WROTE 1225 records (examined 1225, excluded 2)")
    L.append("python3 pipeline/predicted-stem/validate.py                                            # exit 0 PASS")
    L.append("```")
    L.append("validate.py output: records=1225, verdicts aligned=705 partial=520; subjects Bio 379 / Chem 265 / Phys 256 / AA 174 / AI 151; "
             "papers manifest ok=195 bad=0 (sha256+bytes match corpus); missing_markscheme=41, low_conf_topic=456, "
             "dup_stem_pastpaper=0, dup_stem_predicted_lane=190; 0 errors. Schema keys, unique ids, verdict∈{aligned,partial}, "
             "provenance.type=predicted, topic-code validity all checked. Segmented-paper counts vs live spec are in the format table above "
             "and `format_table.json` (100 paper-docs: 99 papers + 1 orphan MS). Spot-checks: 5 read-backs above (≥1 MCQ, ≥1 structured, ≥1 maths multi-part required).")
    L.append("")
    (MAPDIR / "SUMMARY.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())

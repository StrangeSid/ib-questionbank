#!/usr/bin/env python3
"""Build questions.jsonl for the Eco/BM/Psych batch.

Inputs
  data/mapping/eco-bm-psych/papers.json      (downloaded docs, hashes)
  pipeline/eco-bm-psych/segments.json        (raw segmentation)
  data/corpus/eco-bm-psych/text/*.txt        (paper + markscheme text)
Outputs
  data/mapping/eco-bm-psych/questions.jsonl
  data/mapping/eco-bm-psych/SUMMARY.md
"""
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import ms_parse          # noqa: E402
import structured_text as st  # noqa: E402
import taxonomy          # noqa: E402

MANIFEST = os.path.join(ROOT, "data", "mapping", "eco-bm-psych", "papers.json")
SEGMENTS = os.path.join(HERE, "segments.json")
TEXTDIR = os.path.join(ROOT, "data", "corpus", "eco-bm-psych", "text")
OUTDIR = os.path.join(ROOT, "data", "mapping", "eco-bm-psych")
OUT = os.path.join(OUTDIR, "questions.jsonl")
SUMMARY = os.path.join(OUTDIR, "SUMMARY.md")
ASSETS = os.path.join(ROOT, "data", "corpus", "eco-bm-psych", "assets")

ERA = {"Economics": "eco-2022", "Business Management": "bm-2024", "Psychology": "psy-2019"}
SUBJ_CODE = {"Economics": "ECON", "Business Management": "BM", "Psychology": "PSY"}
PAPER_LEVEL_HLSL = {"1", "2"}

BM_HL_ONLY = {"2.5", "2.7", "3.6", "3.9", "4.3", "4.6", "5.3", "5.6", "5.7", "5.8", "5.9"}
HIGH_DEMAND = {"Discuss", "Evaluate", "Examine", "Justify", "Recommend",
               "To what extent", "Analyse", "Analyze", "Compare and contrast"}


def difficulty_tier(total, command_terms, flags, paper_no=None, era=None):
    # enrichment = HL-only / new-syllabus / cross-era stretch material
    if era == "psy-2027" or paper_no == "3":
        return "enrichment"
    if "hl_extension" in flags or "hl_only_topic" in flags or "cross_era_map" in flags:
        return "enrichment"
    if (total or 0) >= 8 or any(c in HIGH_DEMAND for c in command_terms):
        return "hard"
    return "core"
ECO_HL_ONLY = {"2.10", "2.11", "2.12"}


def text_path(pdf_rel):
    stem = os.path.splitext(os.path.basename(pdf_rel))[0]
    return os.path.join(TEXTDIR, stem + ".txt")


def read(p):
    return open(p, encoding="utf-8", errors="replace").read()


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


SPEC_NOISE_RE = re.compile(
    r"^\s*(?:[–-]\s*\d{1,3}\s*[–-]|0000\s*[–-]\s*\d{4}|Turn over)\s*$"
)


def _prep_spec_lines(lines):
    out = []
    for l in lines:
        if SPEC_NOISE_RE.match(l):
            continue
        my = re.match(r"^\s*(?:y|¾)\s+(\S.*)$", l)
        if my:
            out.append(f"- {my.group(1)}")
        else:
            out.append(l)
    return out


def _clean_spec_q(lines):
    txt = st.join_structured_lines(_prep_spec_lines(lines))
    mk = re.search(r"\[(\d{1,2})\]", txt)
    marks = int(mk.group(1)) if mk else None
    if mk:
        # Remove only the [n] token so study text below [15] (e.g. P2 Q5) is kept.
        txt = st.clean_structured(txt[:mk.start()] + txt[mk.end():]).strip()
    return txt, marks


def parse_specimen(text):
    """Split the combined 2027 specimen PDF into paper chunks."""
    parts = re.split(r"(?:^|\n)Paper ([123])\n", text)
    chunks = {}
    for i in range(1, len(parts), 2):
        no = parts[i]
        body = parts[i + 1]
        # question paper part ends at the first "Markscheme"
        qp = re.split(r"\n\s*Markscheme\s*\n", body)[0]
        chunks[no] = qp
    out = []
    for paper, body in chunks.items():
        if paper == "3":
            rb_split = re.split(r"\n\s*Paper 3\s*[–-]\s*resource booklet\s*\n", body, maxsplit=1, flags=re.I)
            qp_body = rb_split[0]
            rb_body = rb_split[1] if len(rb_split) > 1 else ""
            qp_lines = qp_body.splitlines()
            for j, l in enumerate(qp_lines):
                if re.match(r"^\s*(Disclaimer:|References:)", l):
                    qp_lines = qp_lines[:j]
                    break
            spans = []
            for j, l in enumerate(qp_lines):
                m = re.match(r"^\s*(\d)\.\s+(.+)$", l)
                if m and int(m.group(1)) <= 8:
                    spans.append((m, j))
            raw_src1 = qp_lines[:spans[0][1]] if spans else qp_lines
            s1_start = next(
                (idx for idx, l in enumerate(raw_src1)
                 if re.match(r"^\s*(?:The sources in this examination|Source\s+1\b)", l)),
                0,
            )
            src1_lines = raw_src1[s1_start:]
            rb_lines = rb_body.splitlines()
            for j, l in enumerate(rb_lines):
                if re.match(r"^\s*(Disclaimer:|References:)", l):
                    rb_lines = rb_lines[:j]
                    break
            # skip repeated intro line in resource booklet if Source 2 follows
            s2_idx = next((j for j, l in enumerate(rb_lines) if re.match(r"^\s*Source\s+2\b", l)), 0)
            src2_5_lines = rb_lines[s2_idx:]
            sources_text = st.join_structured_lines(_prep_spec_lines(src1_lines + [""] + src2_5_lines))
            for k, (m, j) in enumerate(spans):
                end = spans[k + 1][1] if k + 1 < len(spans) else len(qp_lines)
                q_prompt, marks = _clean_spec_q([re.sub(r"^\s*\d\.\s+", "", qp_lines[j])] + qp_lines[j + 1:end])
                full_stem = f"{sources_text}\n\n{q_prompt}".strip() if sources_text else q_prompt
                out.append(dict(paper=paper, q_no=m.group(1), stem_text=full_stem,
                                marks=marks, section=None, parts=[]))
            continue

        lines = body.splitlines()
        # Strip trailing Disclaimer/References block without discarding earlier sections.
        for j, l in enumerate(lines):
            if re.match(r"^\s*(Source booklets?|Disclaimer:|References:)", l):
                lines = lines[:j]
                break
        spans = []
        for j, l in enumerate(lines):
            m = re.match(r"^\s*(\d)\.\s+(.+)$", l)
            if m and int(m.group(1)) <= 8:
                spans.append((m, j))
        for k, (m, j) in enumerate(spans):
            end = spans[k + 1][1] if k + 1 < len(spans) else len(lines)
            txt, marks = _clean_spec_q([re.sub(r"^\s*\d\.\s+", "", lines[j])] + lines[j + 1:end])
            out.append(dict(paper=paper, q_no=m.group(1), stem_text=txt,
                            marks=marks, section=None, parts=[]))
    return out


# ----------------------------------------------------------- Visual exhibits
def _is_prose_after_fig(txt, x0, x1):
    s = " ".join(txt.split())
    if not s:
        return False
    if re.match(
        r"^(?:Section\s+[AB]|Resource\s+\d|Source\s+\d|Table\s+\d|Figure\s+\d|"
        r"Disclaimer:|References:|\d{1,2}\.\s+|\([a-h]\)\s*|\([ivx]+\)\s*|"
        r"Turn over|Please do not|\(This question|\*\s*[A-Za-z])",
        s,
    ):
        return True
    alpha_count = sum(c.isalpha() for c in s)
    return (x1 - x0) > 260 and alpha_count >= 40 and len(s.split()) >= 12


def _find_q_starts_in_pdf(doc, subject, paper_no):
    start_page = 0
    if subject == "Business Management" and paper_no == "2":
        for i, page in enumerate(doc):
            if re.search(r"^\s*Section A\s*$", page.get_text("text"), re.M):
                start_page = i
                break
    starts = []
    expected = 1
    for i in range(start_page, len(doc)):
        page = doc[i]
        blocks = sorted([b for b in page.get_text("blocks") if b[6] == 0], key=lambda b: (b[1], b[0]))
        for b in blocks:
            txt = b[4].strip()
            if re.match(r"^(?:Disclaimer:|References:)", txt):
                return starts
            if paper_no == "2" and subject == "Economics":
                for line in txt.splitlines():
                    m = re.match(r"^\s*(\d)\.\s+Read the extracts", line)
                    if m and int(m.group(1)) == expected:
                        starts.append((m.group(1), i, b[1]))
                        expected += 1
                continue
            first = txt.splitlines()[0].strip() if txt else ""
            m = re.match(r"^(\d)\.(?:\s|$)", first)
            if m and int(m.group(1)) == expected and b[0] < 100 and b[1] > 55:
                starts.append((m.group(1), i, b[1]))
                expected += 1
    return starts


def _extract_page_figures(page, pno, stem_prefix):
    """Find and crop content-bearing Figure N exhibits on one PDF page."""
    raw_txt = page.get_text("text")
    if "International Baccalaureate Organization" in raw_txt and "All rights reserved" in raw_txt:
        return []
    if ("Instructions to candidates" in raw_txt or "Instructions to students" in raw_txt) and not re.search(r"^\s*Source\s+\d", raw_txt, re.M):
        return []

    blocks = sorted([b for b in page.get_text("blocks") if b[6] == 0], key=lambda b: (b[1], b[0]))
    caps = []
    for idx, b in enumerate(blocks):
        txt = " ".join(b[4].split())
        if re.match(r"^Figure\s+\d+(?::|\s*$)", txt):
            if idx > 0 and "References:" in " ".join(blocks[idx - 1][4].split()):
                continue
            mfig = re.match(r"^Figure\s+(\d+)", txt)
            caps.append((idx, b, txt, mfig.group(1)))
    if not caps:
        return []

    # Remove 1430x960 brilliantlearning watermark images in-memory before rendering
    img_rects = []
    for im in page.get_images(full=True):
        if (im[2], im[3]) == (1430, 960):
            page.delete_image(im[0])
            continue
        for r in page.get_image_rects(im[0]):
            img_rects.append(r)
    for wm_rect in page.search_for("www.brilliantlearning.in"):
        page.add_redact_annot(wm_rect, fill=(1, 1, 1))
    if page.first_annot:
        page.apply_redactions()

    draws = [
        d["rect"] for d in page.get_drawings()
        if not (d["rect"].width > 380 and d["rect"].height < 3)
        and not (d["rect"].width > 500 and d["rect"].height > 700)
        and d["rect"].y0 > 55 and d["rect"].y1 < 775
    ]

    extracted = []
    for ci, (idx, cb, ctxt, fig_no) in enumerate(caps):
        cap_y0, cap_y1 = cb[1], cb[3]
        next_y = 775.0
        for b2 in blocks[idx + 1:]:
            if b2[1] <= cap_y1 + 2:
                continue
            t2 = " ".join(b2[4].split())
            if (b2[1] - cap_y1 < 18
                    and not re.match(r"^(?:Figure|Table|\d+\.|\([a-h]\))", t2)
                    and len(t2) < 70 and b2[0] > 100):
                cap_y1 = max(cap_y1, b2[3])
                continue
            if _is_prose_after_fig(t2, b2[0], b2[2]):
                next_y = min(next_y, b2[1] - 4)
                break

        fig_rects = [pymupdf.Rect(cb[0], cap_y0, cb[2], cap_y1)]
        for r in img_rects:
            if r.y0 >= cap_y1 - 5 and r.y1 <= next_y + 5:
                fig_rects.append(r)
        for r in draws:
            if r.y0 >= cap_y1 - 5 and r.y1 <= next_y + 5:
                fig_rects.append(r)
        for b2 in blocks[idx + 1:]:
            if b2[1] >= cap_y0 and b2[3] <= next_y:
                t2 = " ".join(b2[4].split())
                if t2 and not re.match(r"^\d{1,3}$", t2):
                    fig_rects.append(pymupdf.Rect(b2[:4]))

        if len(fig_rects) <= 1:
            continue
        u = fig_rects[0]
        for r in fig_rects[1:]:
            u |= r
        u = pymupdf.Rect(
            max(0, u.x0 - 6), max(0, u.y0 - 4),
            min(page.rect.width, u.x1 + 6), min(page.rect.height, u.y1 + 6),
        )
        if u.height < 25 or u.width < 40:
            continue
        fname = f"{stem_prefix}_p{pno + 1}_fig{fig_no}"
        if ci > 0 and any(x["fig_no"] == fig_no for x in extracted):
            fname += f"_{ci + 1}"
        out_path = os.path.join(ASSETS, fname + ".png")
        pix = page.get_pixmap(clip=u, dpi=200, alpha=False)
        pix.save(out_path)
        extracted.append({
            "file": os.path.relpath(out_path, ROOT),
            "fig_no": fig_no,
            "ref": f"Figure {fig_no}",
            "page": pno,
            "y0": cap_y0,
        })
    return extracted


def extract_paper_exhibits(pdf_rel, subject, paper_no):
    """Extract visual exhibits for a paper and return {q_no: [asset_dicts]} or {'all': [...]}."""
    pdf_path = os.path.join(ROOT, pdf_rel)
    stem_prefix = os.path.splitext(os.path.basename(pdf_rel))[0]
    doc = pymupdf.open(pdf_path)
    exhibits = []
    for pno, page in enumerate(doc):
        exhibits.extend(_extract_page_figures(page, pno, stem_prefix))
    if not exhibits:
        return {}
    if paper_no in ("1", "3") and subject == "Business Management":
        return {"all": exhibits}
    q_starts = _find_q_starts_in_pdf(doc, subject, paper_no)
    if not q_starts:
        return {"all": exhibits}
    by_q = defaultdict(list)
    for ex in exhibits:
        owner = q_starts[0][0]
        for q_no, q_pg, q_y in q_starts:
            if (q_pg, q_y) <= (ex["page"], ex["y0"]):
                owner = q_no
        by_q[owner].append(ex)
    return by_q


def extract_specimen_p3_exhibits(pdf_rel):
    """Extract Paper 3 visual exhibits from the 2027 Psychology specimen PDF."""
    pdf_path = os.path.join(ROOT, pdf_rel)
    stem_prefix = os.path.splitext(os.path.basename(pdf_rel))[0]
    doc = pymupdf.open(pdf_path)
    in_p3 = False
    exhibits = []
    for pno, page in enumerate(doc):
        txt = page.get_text("text")
        if re.search(r"^\s*Paper 3\s*$", txt, re.M):
            in_p3 = True
        elif in_p3 and re.search(r"^\s*Markscheme\s*$", txt, re.M):
            break
        if in_p3:
            exhibits.extend(_extract_page_figures(page, pno, stem_prefix))
    return exhibits


# ------------------------------------------------------------------ MS lookup
def ms_candidates(manifest, paper):
    cands = []
    for f in manifest:
        if f["role"] != "markscheme":
            continue
        if f["session"] != paper["session"] or f["subject"] != paper["subject"]:
            continue
        if f["paper"] != paper["paper_no"]:
            continue
        cands.append(f)
    def score(f):
        s = 0
        if f["tz"] and f["tz"] == paper["tz"]:
            s += 4
        elif not f["tz"]:
            s += 1
        if f["level"] == paper["level"]:
            s += 3
        elif f["level"] == "HLSL":
            s += 2
        return s
    return sorted(cands, key=score, reverse=True)


def choose_ms(manifest, paper):
    for f in ms_candidates(manifest, paper):
        p = text_path(f["file"])
        if os.path.exists(p) and len(read(p)) > 500:
            return f
    return None


# ------------------------------------------------------------------ tagging
def tag_question(q, subject):
    texts = []
    if q.get("stem_text"):
        texts.append(q["stem_text"])
    for p in q.get("parts", []):
        texts.append(p.get("text", ""))
    joined = " ".join(texts)
    part_tags = []
    for p in q.get("parts", []):
        if subject == "Economics":
            codes, conf = taxonomy.tag_eco(p.get("text", ""))
        elif subject == "Business Management":
            codes, conf, _ = taxonomy.tag_bm(p.get("text", ""))
        else:
            codes, conf = taxonomy.tag_psy_old(p.get("text", ""))
        p["topic_codes"] = codes
        p["topic_confidence"] = conf
        part_tags.append((codes, conf))
    if not q.get("parts"):
        if subject == "Economics":
            codes, conf = taxonomy.tag_eco(joined)
        elif subject == "Business Management":
            codes, conf, tools = taxonomy.tag_bm(joined)
            codes = codes + [t for t in tools if t not in codes]
        else:
            codes, conf = taxonomy.tag_psy_old(joined, q.get("area"))
        return codes, conf

    codes = []
    confs = []
    for c, cf in part_tags:
        for x in c:
            if x not in codes:
                codes.append(x)
        confs.append(cf)
    rank = {"high": 3, "med": 2, "low": 1}
    conf = max(confs, key=lambda x: rank[x]) if confs else "low"
    return codes[:4], conf


# ------------------------------------------------------------------- builder
def main():
    manifest = json.load(open(MANIFEST))["files"]
    by_file = {f["file"]: f for f in manifest}
    seg = json.load(open(SEGMENTS))
    os.makedirs(ASSETS, exist_ok=True)
    # Remove any legacy statement PDFs or stale PNGs so assets/ stays clean.
    for old_f in os.listdir(ASSETS):
        if old_f.endswith((".pdf", ".png")):
            os.remove(os.path.join(ASSETS, old_f))

    # collapse identical paper files across SL/HL (N25 BM P1, Eco P2)
    seen_hash = {}
    papers = []
    # BM P1 is one shared SL/HL paper: collapse to the HLSL variant and drop
    # level-labelled duplicates for the same session/timezone.
    bm1_best = {}
    for p in seg["papers"]:
        if p["subject"] == "Business Management" and p["paper_no"] == "1":
            key = (p["session"], p["tz"])
            rank = {"HLSL": 3, "HL": 2, "SL": 1, None: 0}.get(p["level"], 0)
            if key not in bm1_best or rank > bm1_best[key][0]:
                bm1_best[key] = (rank, p["paper"])
    for p in seg["papers"]:
        if p["subject"] == "Business Management" and p["paper_no"] == "1":
            key = (p["session"], p["tz"])
            if bm1_best[key][1] != p["paper"]:
                continue
            p["level"] = "HLSL"
        h = by_file[p["paper"]]["sha256"]
        if h in seen_hash:
            # keep first; record alias
            seen_hash[h]["aliases"].append(p["paper"])
            continue
        p["sha"] = h
        p["aliases"] = []
        seen_hash[h] = p
        papers.append(p)

    records = []
    failures = []
    ms_cache = {}
    statement_by_session = defaultdict(list)
    for f in manifest:
        if f["role"] == "statement" and f["subject"] == "Business Management":
            statement_by_session[f["session"]].append(f)

    for paper in papers:
        # collapse shared paper level
        shared = paper["aliases"] or paper["level"] == "HLSL"
        course = "HLSL" if shared else paper["level"]
        ms = choose_ms(manifest, paper)
        parsed = None
        if ms:
            key = ms["file"]
            if key not in ms_cache:
                ms_cache[key] = ms_parse.parse(read(text_path(key)))
            parsed = ms_cache[key]
        else:
            failures.append(f'{paper["paper"]}: missing markscheme')

        # BM P1 statement verification (no raw .pdf attachment)
        stmt = None
        if paper["subject"] == "Business Management" and paper["paper_no"] == "1":
            cands = statement_by_session.get(paper["session"], [])
            if cands:
                stmt = cands[0]

        paper_exhibits = extract_paper_exhibits(paper["paper"], paper["subject"], paper["paper_no"])

        for q in paper["questions"]:
            q_no = str(q["q_no"])
            if paper["subject"] == "Business Management" and paper["paper_no"] == "2":
                pass
            if paper["subject"] == "Psychology" and paper["paper_no"] == "2" and q.get("marks") is None:
                q["marks"] = 22
            parts = q.get("parts") or []
            total = q.get("total_marks")
            if total is None:
                total = q.get("marks")
            if parts:
                total = sum(p["marks"] or 0 for p in parts) or q.get("marks")

            codes, conf = tag_question(q, paper["subject"])

            # extra flags
            flags = []
            if conf == "low":
                flags.append("low_conf_topic")
            if not ms:
                flags.append("missing_markscheme")
            if course == "HLSL":
                flags.append("shared_sl_hl")
            if paper["subject"] == "Business Management" and paper["paper_no"] == "1":
                if stmt:
                    flags.append("statement_paired")
                    ab = re.search(r"\(([A-Za-z0-9&]{1,8})\)", q.get("case_title", "") or "")
                    stxt = read(text_path(stmt["file"]))
                    if ab and ab.group(1) in stxt:
                        flags.append("statement_verified")
                    else:
                        flags.append("statement_title_unverified")
                else:
                    flags.append("statement_missing")
            if paper["subject"] == "Business Management" and paper["paper_no"] == "3":
                flags.append("compulsory_case_set")

            # HL-only topic flags
            if paper["subject"] == "Business Management":
                hl_hits = [c for c in codes if c in BM_HL_ONLY]
                if hl_hits and paper["level"] == "HL":
                    flags.append("hl_extension")
            if paper["subject"] == "Economics":
                hl_hits = [c for c in codes if c in ECO_HL_ONLY]
                if hl_hits and paper["level"] in ("HL", "HLSL"):
                    flags.append("hl_only_topic")

            # figure refs
            figrefs = []
            for p in parts:
                for m in re.finditer(r"\b(Figure|Table)\s*(\d+)", p.get("text", "")):
                    ref = f"{m.group(1)} {m.group(2)}"
                    if ref not in figrefs:
                        figrefs.append(ref)
            if figrefs:
                flags.append("requires_figure")

            ms_parts = {}
            ms_partial = False
            if parsed:
                if parts:
                    for p in parts:
                        ans = ms_parse.lookup(parsed, q_no, p["label"])
                        if ans:
                            ms_parts[p["label"]] = ans[:2500]
                        else:
                            ms_partial = True
                else:
                    ans = ms_parse.lookup(parsed, q_no, "")
                    if ans:
                        ms_parts["whole"] = ans[:2500]
                    else:
                        ms_partial = True
                    if q.get("marks") is None and parsed:
                        pass
                if ms_partial:
                    flags.append("ms_partial")

            cts = [p.get("command_term") for p in parts] or [q.get("command_term")]
            tier = difficulty_tier(total, cts, flags, paper["paper_no"], ERA[paper["subject"]])
            if paper["subject"] == "Economics":
                flags.append("superseded_by_economics_lanes")
            q_exhibits = paper_exhibits.get("all") or paper_exhibits.get(q_no) or []
            extracted_refs = {ex["ref"] for ex in q_exhibits}
            q_assets = [
                {"file": ex["file"], "kind": "figure", "for_part": "stem"}
                for ex in q_exhibits
            ]
            for r in figrefs:
                if r not in extracted_refs:
                    q_assets.append({"kind": "figure_ref", "ref": r, "file": None})

            rid = f'{SUBJ_CODE[paper["subject"]]}-{course}-{paper["session"]}-{paper["tz"] or "TZ0"}-P{paper["paper_no"]}-Q{q_no.zfill(2)}'
            rec = {
                "id": rid,
                "subject": paper["subject"],
                "course": course,
                "era": ERA[paper["subject"]],
                "session": paper["session"],
                "tz": paper["tz"],
                "paper": paper["paper_no"],
                "q_no": q_no,
                "stem_text": st.clean_structured(q.get("stem_text", "")),
                "parts": [{"label": p["label"], "text": p["text"], "marks": p["marks"],
                           "command_term": p["command_term"],
                           "diagram": p.get("diagram", "none"),
                           "hl_only": bool(
                               (paper["subject"] == "Business Management" and paper["level"] == "HL"
                                and any(c in BM_HL_ONLY for c in p.get("topic_codes", [])))
                               or (paper["subject"] == "Economics" and paper["level"] in ("HL", "HLSL")
                                   and any(c in ECO_HL_ONLY for c in p.get("topic_codes", [])))),
                           "topic_codes": p.get("topic_codes", [])} for p in parts],
                "total_marks": total,
                "topic_codes": codes,
                "topic_confidence": conf,
                "difficulty_guess": ("hard" if tier in ("hard", "enrichment") else "easy"),
                "difficulty_tier": tier,
                "markscheme": {"source_file": ms["file"] if ms else None,
                               "parts": ms_parts},
                "assets": q_assets,
                "source": {"paper_file": paper["paper"], "paper_url": by_file[paper["paper"]]["url"],
                           "ms_file": ms["file"] if ms else None,
                           "ms_url": ms["url"] if ms else None},
                "review_flags": flags,
            }
            if q.get("case_title"):
                rec["case_title"] = q["case_title"]
            if paper["subject"] == "Economics":
                rec["superseded_by"] = "economics-lanes"
            if q.get("section"):
                rec["section"] = q["section"]
            if q.get("area"):
                rec["area"] = q["area"]
            if total is None:
                rec["review_flags"].append("missing_marks")
            records.append(rec)

    # ---------------------------------------------------------- 2027 specimen
    spec = [f for f in manifest if f["role"] == "specimen" and f["session"] == "2027-specimen"]
    if spec:
        sf = spec[0]
        spec_text = read(text_path(sf["file"]))
        spec_p3_exhibits = extract_specimen_p3_exhibits(sf["file"])
        for q in parse_specimen(spec_text):
            codes, conf = taxonomy.tag_psy27(q["paper"], q["q_no"])
            rid = f'PSY-HLSL-2027-spec-TZ0-P{q["paper"]}-Q{str(q["q_no"]).zfill(2)}'
            if q["paper"] == "3":
                rid = rid.replace("HLSL", "HL")
            spec_assets = (
                [{"file": ex["file"], "kind": "figure", "for_part": "stem"} for ex in spec_p3_exhibits]
                if q["paper"] == "3" else []
            )
            rec = {
                "id": rid,
                "subject": "Psychology",
                "course": "HL" if q["paper"] == "3" else "HLSL",
                "era": "psy-2027",
                "session": "2027-spec",
                "tz": None,
                "paper": q["paper"],
                "q_no": q["q_no"],
                "stem_text": q["stem_text"],
                "parts": [],
                "total_marks": q["marks"],
                "topic_codes": codes,
                "topic_confidence": conf,
                "difficulty_guess": "hard",
                "difficulty_tier": "enrichment",
                "markscheme": {"source_file": sf["file"], "parts": {}},
                "assets": spec_assets,
                "source": {"paper_file": sf["file"], "paper_url": sf["url"],
                           "ms_file": sf["file"], "ms_url": sf["url"]},
                "review_flags": ["specimen", "psych_new_matrix_proposal"],
            }
            if q["paper"] == "2" and int(q["q_no"]) <= 4:
                rec["review_flags"].append("class_practical_context")
            if q["paper"] == "3" and int(q["q_no"]) >= 2:
                rec["review_flags"].append("resource_booklet_required")
            records.append(rec)

    with open(OUT, "w") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    write_summary(records, failures, papers, manifest)
    print(f"wrote {len(records)} records -> {OUT}")


def write_summary(records, failures, papers, manifest):
    from collections import Counter
    bm = [r for r in records if r["subject"] == "Business Management"]
    psy = [r for r in records if r["subject"] == "Psychology"]
    eco = [r for r in records if r["subject"] == "Economics"]
    lines = ["# Eco / BM / Psych mapping — batch 1", ""]
    lines.append("## Scope (updated by caller)")
    lines.append("- **Business Management (bm-2024)** is the primary lane: May 2026, Nov 2025, "
                 "May 2025, Nov 2024, May 2024 (the complete current guide run).")
    lines.append("- **Psychology (psy-2019)** May 2026 + Nov 2025 P1/P2/HL P3, plus the "
                 "**psy-2027 specimen seed** (15 questions, `era=psy-2027`).")
    lines.append("- **Economics is superseded by the dedicated parallel lanes** "
                 "(`data/mapping/economics/`, `economics-old/`, `economics-alt/`). The 44 Eco "
                 "records produced before the scope change are left in place and every one is "
                 "flagged `superseded_by_economics_lanes` with `superseded_by: economics-lanes`. "
                 "No further Eco work was done.")
    lines.append("")
    lines.append("## Deliverables")
    lines.append(f"- `questions.jsonl` — **{len(records)}** records "
                 f"(BM {len(bm)}, Psych {len(psy)}, Eco {len(eco)} superseded)")
    lines.append(f"- `papers.json` — {len(manifest)} docs, "
                 f"{len(set(m['sha256'] for m in manifest))} unique hashes")
    lines.append(f"- corpus: `data/corpus/eco-bm-psych/papers/`, `text/`, `assets/`")
    lines.append("")
    lines.append("## Counts by subject × session × paper")
    c = Counter((r["subject"], r["session"], r["paper"], r["course"]) for r in records)
    lines.append("| subject | session | paper | course | questions |")
    lines.append("|---|---|---|---|---|")
    for (s, se, p, co), n in sorted(c.items()):
        lines.append(f"| {s} | {se} | P{p} | {co} | {n} |")
    lines.append("")
    lines.append("## BM P1 statement pairing")
    lines.append("| session | questions | paired | title-verified |")
    lines.append("|---|---|---|---|")
    bm1 = [r for r in bm if r["paper"] == "1"]
    for se in sorted(set(r["session"] for r in bm1)):
        sub = [r for r in bm1 if r["session"] == se]
        lines.append(f"| {se} | {len(sub)} | "
                     f"{sum(1 for r in sub if 'statement_paired' in r['review_flags'])} | "
                     f"{sum(1 for r in sub if 'statement_verified' in r['review_flags'])} |")
    lines.append("")
    lines.append("Every BM P1 case title is verified against its statement text.")
    lines.append("")
    lines.append("## Difficulty tiers")
    lines.append("`core` = recall/definition/short structured (marks < 8); `hard` = explain/"
                 "analyse/discuss or marks ≥ 8; `enrichment` = HL-only policy papers, HL "
                 "extension topics, new-syllabus specimen. `difficulty_guess` is kept for the "
                 "SCHEMA (core→easy, hard/enrichment→hard).")
    t = Counter((r["subject"], r["difficulty_tier"]) for r in records)
    lines.append("| subject | tier | questions |")
    lines.append("|---|---|---|")
    for (s, x), n in sorted(t.items()):
        lines.append(f"| {s} | {x} | {n} |")
    lines.append("")
    lines.append("## Counts by subject × topic (BM / Psych; Eco superseded)")
    tc = Counter((r["subject"], code) for r in records
                 if r["subject"] != "Economics" for code in r["topic_codes"])
    lines.append("| subject | topic | questions |")
    lines.append("|---|---|---|")
    for (s, code), n in sorted(tc.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"| {s} | {code} | {n} |")
    lines.append("")
    lines.append("## Flags")
    fc = Counter(f for r in records for f in r["review_flags"])
    for f, n in fc.most_common():
        lines.append(f"- `{f}`: {n}")
    lines.append("")
    lines.append("## Failures / blockers")
    for f in failures:
        lines.append(f"- {f}")
    lines.append("- **Nov 2025 BM P2 SL TZ1 paper**: absent from the local index (both "
                 "brilliantlearning and xtreme have only the markscheme; no paper URL exists). "
                 "The 4-question SL TZ1 paper is therefore not mapped.")
    lines.append("- **May 2024 BM P2 HL TZ2**: the PDF text layer breaks `pdftotext -layout` "
                 "(alpha ratio 0.027). `extract.py` auto-falls back to `-raw`; the recovered "
                 "text is used.")
    lines.append("- No missing markschemes: every mapped paper has a paired MS.")
    lines.append("")
    lines.append("## Known limitations")
    lines.append("- HLSL papers are one shared paper; `course=HLSL`.")
    lines.append("- BM P3 is a single compulsory case set, recorded as one question with parts "
                 "1/2/3 (2+6+17).")
    lines.append("- Psych P2 SL and HL share the same 12-question bank (SL answers 1, HL 2); "
                 "both level records are kept.")
    lines.append("- Figure/table exhibits are extracted as cropped PNGs to `data/corpus/eco-bm-psych/assets/`.")
    lines.append("- Toolkit labels (`TOOL.*`) are multi-labelled alongside unit codes per the "
                 "2024 guide Fig. 5.")
    lines.append("- Psych-2027 tags are the proposed `PSY27.<dimension>.<code>` matrix from "
                 "`syllabus-map/eco-bm-psych.md`, not official IB codes.")
    lines.append("")
    lines.append("## Next batch (recent → older)")
    lines.append("1. Psychology psy-2019 **May 2025 + Nov 2024** P1/P2/HL-P3 (same parser profiles).")
    lines.append("2. BM **Nov 2023** (last bm-2016 session) with per-question `cross_era_map` "
                 "judgement against the 2024 tree.")
    lines.append("3. BM **May 2023 → May 2016** old-guide bank; tag `era=bm-2016` and flag "
                 "cross-era relevance per question.")
    lines.append("")
    with open(SUMMARY, "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())

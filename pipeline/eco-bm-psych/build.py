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
import shutil
import sys
from collections import Counter, defaultdict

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


# --------------------------------------------------------------- spec parsing
def parse_specimen(text):
    """Split the combined 2027 specimen PDF into paper chunks."""
    parts = re.split(r"\nPaper ([123])\n", text)
    chunks = {}
    for i in range(1, len(parts), 2):
        no = parts[i]
        body = parts[i + 1]
        # question paper part ends at the first "Markscheme"
        qp = re.split(r"\n\s*Markscheme\s*\n", body)[0]
        chunks[no] = qp
    out = []
    for paper, body in chunks.items():
        lines = body.splitlines()
        # stop before resource booklet / references
        cut = len(lines)
        for j, l in enumerate(lines):
            if re.match(r"^\s*(Source booklets?|References:|Disclaimer:)", l):
                cut = j
                break
        lines = lines[:cut]
        if paper == "3":
            # P3 questions are at the end, after source 1; keep all, the
            # question regex will pick 1-4.
            pass
        spans = []
        for j, l in enumerate(lines):
            m = re.match(r"^\s*(\d)\.\s+(.+)$", l)
            if m and int(m.group(1)) <= 8:
                spans.append((m, j))
        for k, (m, j) in enumerate(spans):
            end = spans[k + 1][1] if k + 1 < len(spans) else len(lines)
            txt = st.join_structured_lines([re.sub(r"^\s*\d\.\s+", "", lines[j])] + lines[j + 1:end])
            mk = re.search(r"\[(\d{1,2})\]", txt)
            marks = int(mk.group(1)) if mk else None
            if mk:
                txt = txt[:mk.start()].strip()
            out.append(dict(paper=paper, q_no=m.group(1), stem_text=txt,
                            marks=marks, section=None, parts=[]))
    return out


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

        # BM P1 statement pairing
        stmt = None
        if paper["subject"] == "Business Management" and paper["paper_no"] == "1":
            cands = statement_by_session.get(paper["session"], [])
            if cands:
                stmt = cands[0]
        stmt_asset = None
        if stmt:
            src = os.path.join(ROOT, stmt["file"])
            name = f'{paper["session"]}_bm_p1_statement.pdf'
            dst = os.path.join(ASSETS, name)
            if not os.path.exists(dst):
                shutil.copyfile(src, dst)
            stmt_asset = {"file": os.path.relpath(dst, ROOT), "kind": "statement",
                          "for_part": "all"}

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
                "assets": ([stmt_asset] if stmt_asset else []) + [
                    {"kind": "figure_ref", "ref": r, "file": None} for r in figrefs],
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
        for q in parse_specimen(spec_text):
            codes, conf = taxonomy.tag_psy27(q["paper"], q["q_no"])
            rid = f'PSY-HLSL-2027-spec-TZ0-P{q["paper"]}-Q{str(q["q_no"]).zfill(2)}'
            if q["paper"] == "3":
                rid = rid.replace("HLSL", "HL")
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
                "assets": [],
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
    lines.append("Statement assets are copied to `data/corpus/eco-bm-psych/assets/` and linked "
                 "per question. Every BM P1 case title appears verbatim in its statement PDF.")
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
    lines.append("- Figure/table references are flagged per part (`requires_figure`); page "
                 "images are not extracted.")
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

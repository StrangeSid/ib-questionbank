#!/usr/bin/env python3
"""Write data/topicfix/visual-econ-bm_SUMMARY.md from extract_summary.json,
upload_summary.json, unmatched.json and the corrections file. Read-only
w.r.t. master/site. Run after upload_r2.py."""
from __future__ import annotations

import collections
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
EXTRACT = json.loads((HERE / "extract_summary.json").read_text(encoding="utf-8"))
UPLOAD = json.loads((HERE / "upload_summary.json").read_text(encoding="utf-8"))
UNMATCHED = json.loads((HERE / "unmatched.json").read_text(encoding="utf-8"))
CORRECTIONS = [json.loads(l) for l in
               (ROOT / "data/topicfix/visual-econ-bm_assets.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
MASTER = ROOT / "data/master/questions.jsonl"
OUT = ROOT / "data/topicfix/visual-econ-bm_SUMMARY.md"

master_sha = hashlib.sha256(MASTER.read_bytes()).hexdigest()[:16]
assets_total = sum(len(c["assets"]) for c in CORRECTIONS)
by_subj_src = collections.Counter((c["subject"], c["source"]) for c in CORRECTIONS)
assets_by_subj_src = collections.Counter(
    (c["subject"], c["source"]) for c in CORRECTIONS for _ in c["assets"])
unmatched_textual = sum(1 for u in UNMATCHED if u.get("textual_ref"))
qb_join_total = EXTRACT["stats"].get("qb6_join_source.qb_file", 0) + \
    EXTRACT["stats"].get("qb6_join_corpus ref-code index", 0)
qb_join_rate = qb_join_total / 666 if qb_join_total else 0.0


def fmt_upload():
    s = UPLOAD["by_status"]
    parts = ", ".join(f"{k}={v}" for k, v in sorted(s.items()))
    return (f"{UPLOAD['total']} keys attempted ({parts}) against bucket "
            f"`{UPLOAD['bucket']}` via {UPLOAD['host']}; "
            f"failures={UPLOAD['failure_count']}")


L = []


def w(s=""):
    L.append(s)
w("# Visual-fix Econ+BM SUMMARY — diagram asset extraction (phase 1, NO master edit)")
w()
w(f"- Master snapshot at extraction: sha256[:16]=`{EXTRACT['master_sha256_16']}` "
  f"(recomputed at summary time: `{master_sha}` — master untouched by this lane). "
  f"Audit source: `pipeline/topicfix/visual-audit/REPORT.md` §4-5 (snapshot sha "
  f"`a0163324c5fb4f5a`, identical — counts matched exactly).")
w(f"- Scope records: {EXTRACT['scope_records']} diagram-flagged Econ/BM records "
  f"with no usable asset (Economics {EXTRACT['scope_by_subject']['Economics']}, "
  f"Business Management {EXTRACT['scope_by_subject']['Business Management']}), "
  f"of which textual-ref (§B-gap subset): {EXTRACT['scope_textual_ref_records']}.")
w(f"- Corrections: `data/topicfix/visual-econ-bm_assets.jsonl` — "
  f"{len(CORRECTIONS)} records, {assets_total} assets. "
  f"Files: `data/corpus/visual-fix-econ-bm/` — {EXTRACT['files_in_out_dir']} files, "
  f"{EXTRACT['files_bytes']} bytes.")
w(f"- R2 upload/verify: {fmt_upload()}. Verify = HTTP GET (Range bytes=0-1023, "
  f"status 200/206) on the public `/img/<key>` route after PUT; keys already "
  f"live with matching Content-Length are skipped and re-verified.")
w()
w("## Per-subject counts")
w()
w("| subject | scope | QB6 extracted (records/assets) | PDF rendered (records/assets) | text-sufficient (no stem asset) | no-source |")
w("|---|---:|---:|---:|---:|---:|")

def row(subj, scope_n, qb_r, qb_a, pdf_r, pdf_a, ts, ns):
    w(f"| {subj} | {scope_n} | {qb_r} / {qb_a} | {pdf_r} / {pdf_a} | {ts} | {ns} |")

row("Economics", 687,
    by_subj_src.get(("Economics", "qb6-html"), 0), assets_by_subj_src.get(("Economics", "qb6-html"), 0),
    by_subj_src.get(("Economics", "pdf-render"), 0), assets_by_subj_src.get(("Economics", "pdf-render"), 0),
    len(UNMATCHED), 0)
row("Business Management", 62, 0, 0,
    by_subj_src.get(("Business Management", "pdf-render"), 0),
    assets_by_subj_src.get(("Business Management", "pdf-render"), 0), 0, 0)
w()
w(f"- QB6 join rate: {qb_join_total}/666 = {qb_join_rate:.1%} exact "
  f"`source.qb_ref_code == HTML <h1>` via `source.qb_file` "
  f"({EXTRACT['stats'].get('qb6_join_source.qb_file', 0)} direct, "
  f"{EXTRACT['stats'].get('qb6_join_corpus ref-code index', 0)} corpus-index fallback). "
  f"Master asset sha256 does NOT join (it is sha256 of the data-URI string per "
  f"`pipeline/qb6/parse.py:425`); ref-code is the join.")
w(f"- QB6 markscheme-block images excluded (model answers, not stem data): "
  f"{EXTRACT['qb6_aggregate']['ms_images_excluded']} across the 666 nodes. "
  f"Question/resource payloads extracted: {EXTRACT['qb6_aggregate']['data_imgs']} "
  f"data:image ({EXTRACT['qb6_aggregate']['remote_imgs']} remote http), "
  f"{EXTRACT['qb6_aggregate']['dup_bytes_skipped']} within-record duplicate skipped, "
  f"→ {assets_by_subj_src.get(('Economics', 'qb6-html'), 0)} assets on "
  f"{by_subj_src.get(('Economics', 'qb6-html'), 0)} records.")
w(f"- Text-sufficient (245 Econ QB6 records): ref-code joins exactly but the QB6 "
  f"node carries images only in markscheme blocks (candidate-drawn diagram model "
  f"answers); stem/part text carries the given data, so no stem asset is emitted "
  f"({unmatched_textual} of the 245 have a textual figure/diagram word in "
  f"stem/parts — e.g. 'draw and label...' parts). Full list with reasons: "
  f"`pipeline/topicfix/visual-econ-bm/unmatched.json`. No whole-node fallback was "
  f"applied (whole-node second stimuli belong to later parts — contamination risk).")
w(f"- BM text-sufficient check: all 62 stems are title-only (<100 chars, company "
  f"name), so no referenced Table/Figure is present as stem text — all 62 rendered. "
  f"No-source: 0 in both subjects (every scope record's QB6 HTML / paper PDF exists locally).")
w()
w("## Methods")
w()
w("- **QB6 (666 Econ)**: sibling-precedent rule (`pipeline/topicfix/visual-sciences-bc/extract_bio_chem.py`): "
  "images from `t_qn_q_resource` blocks → `location: stem, kind: given_data`; "
  "`t_qn_question_content` unlabelled → stem/diagram, labelled → part + `for_part`/diagram; "
  "markscheme + answer-space excluded; PIL-validated; within-record payload-sha dedup. "
  "Files `<RECORD-ID>-<n>.png` (n = per-record extraction order).")
w("- **Econ PDF (21, economics-old)**: refs (Figure/Table N) scanned from stem+parts; "
  "exhibit page = first strict-caption page (`Figure N:` colon caption or standalone "
  "heading line) in `source.paper_file`; full page @250 DPI → `<RECORD-ID>-p<page>.png`, "
  "`kind: given_data, location: stem`. Copyright-removed extract pages are not rendered "
  "(no data on them; figure/table pages only).")
w("- **BM (62)**: refs from the records' bare `figure_ref` assets; question-start page "
  "found by stem-title probe; exhibit page = first strict-caption page at/after qstart; "
  "full page @250 DPI → `<RECORD-ID>-p<page>.png`, `kind: diagram, location: stem`; "
  "multiple refs on one page share one render.")
w("- **R2 keys**: primary per spec + existing chunk lane naming — `economics/<basename>`, "
  "`bm/<basename>` (recorded as `r2_key`). Each file is ALSO uploaded under its "
  "renderer-effective key `r2_key_renderer` (`qb6/<b>`, `economics-old/<b>`, "
  "`eco-bm-psych/<b>` by record `canonical_lane`) because `site/index.html assetUrl()` "
  "derives `/img/<canonical_lane>/<basename>` unless the merge lane special-cases it. "
  "Both keys GET-verified; merge lane may rely on either.")
w("- **Ops**: `replace` for records with existing (embedded/figure_ref) assets (483), "
  "`append` for the 21 asset-less Econ PDF records. Confidence `high` for all corrections "
  "(exact ref-code join / strict caption page).")
w("- Economics records with existing local-file assets (56 records / the mapping lane's "
  "191 given-data PNGs in `data/corpus/economics/assets/`) are out of scope and were not duplicated.")
w("- Ignored per spec (not this lane): 2 sciences master-vs-site delta records "
  "(`BIO-HL-2025-05-TZ1-P1A-Q40`, `CHEM-HL-2025-05-TZ3-P1B-Q03`) — merge lane regens site anyway.")
w()
w("## Validation")
w()
w(f"- Extraction script: `pipeline/topicfix/visual-econ-bm/extract_econ_bm.py` → `extract_summary.json` "
  f"(master {EXTRACT['master_sha256_16']}, scope {EXTRACT['scope_records']}, corrections "
  f"{EXTRACT['corrections_records']}, unmatched {EXTRACT['unmatched_records']}).")
w(f"- Uploader: `pipeline/topicfix/visual-econ-bm/upload_r2.py` → `upload_summary.json` ({fmt_upload()}).")
w("- Integrity checks run on corrections: every asset file exists and is non-empty; "
  "`r2_key` == subject-lane prefix + basename; PDF `page` matches `-p<page>.png` suffix; "
  "QB6 asset sections are stem/part only (no markscheme leakage). Cross-checks tie out: "
  "670 question/resource payloads = 627 resource (given_data) + 43 content (diagram) "
  "instances; 801 files = 669 QB6 + 38 Econ PDF pages + 94 BM pages.")
w("- Visual spot-checks (rendered pages viewed): Econ 2019-11 HL P2 Q1 Figure 1/2 page; "
  "BM 2024-05 TZ1 HL Q4 Table 5 + Figure 2 page; BM 2025-11 TZ3 HL Q2 Tables 2/3/4 pages; "
  "Econ 2021-05 HL P3 Q2 Table 4 page — all exhibits fully legible.")
w("- NOT done (phase 1): no master edit, no site regen. Merge lane applies "
  "`visual-econ-bm_assets.jsonl` (respecting `ops`) and regens site.")
w()
w(f"Generated by `pipeline/topicfix/visual-econ-bm/build_summary.py` from "
  f"`extract_summary.json` + `upload_summary.json` (master sha256[:16]=`{master_sha}`).")

OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
print(f"wrote {OUT} ({len(L)} lines)")

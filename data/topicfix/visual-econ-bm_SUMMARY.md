# Visual-fix Econ+BM SUMMARY — diagram asset extraction (phase 1, NO master edit)

- Master snapshot at extraction: sha256[:16]=`a0163324c5fb4f5a` (recomputed at summary time: `a0163324c5fb4f5a` — master untouched by this lane). Audit source: `pipeline/topicfix/visual-audit/REPORT.md` §4-5 (snapshot sha `a0163324c5fb4f5a`, identical — counts matched exactly).
- Scope records: 749 diagram-flagged Econ/BM records with no usable asset (Economics 687, Business Management 62), of which textual-ref (§B-gap subset): 573.
- Corrections: `data/topicfix/visual-econ-bm_assets.jsonl` — 504 records, 801 assets. Files: `data/corpus/visual-fix-econ-bm/` — 801 files, 66523380 bytes.
- R2 upload/verify: 1602 keys attempted (live200=1602) against bucket `ibqb-images` via https://ib-questionbook.pages.dev; failures=0. Verify = HTTP GET (Range bytes=0-1023, status 200/206) on the public `/img/<key>` route after PUT; keys already live with matching Content-Length are skipped and re-verified.

## Per-subject counts

| subject | scope | QB6 extracted (records/assets) | PDF rendered (records/assets) | text-sufficient (no stem asset) | no-source |
|---|---:|---:|---:|---:|---:|
| Economics | 687 | 421 / 669 | 21 / 38 | 245 | 0 |
| Business Management | 62 | 0 / 0 | 62 / 94 | 0 | 0 |

- QB6 join rate: 666/666 = 100.0% exact `source.qb_ref_code == HTML <h1>` via `source.qb_file` (666 direct, 0 corpus-index fallback). Master asset sha256 does NOT join (it is sha256 of the data-URI string per `pipeline/qb6/parse.py:425`); ref-code is the join.
- QB6 markscheme-block images excluded (model answers, not stem data): 1191 across the 666 nodes. Question/resource payloads extracted: 670 data:image (0 remote http), 1 within-record duplicate skipped, → 669 assets on 421 records.
- Text-sufficient (245 Econ QB6 records): ref-code joins exactly but the QB6 node carries images only in markscheme blocks (candidate-drawn diagram model answers); stem/part text carries the given data, so no stem asset is emitted (97 of the 245 have a textual figure/diagram word in stem/parts — e.g. 'draw and label...' parts). Full list with reasons: `pipeline/topicfix/visual-econ-bm/unmatched.json`. No whole-node fallback was applied (whole-node second stimuli belong to later parts — contamination risk).
- BM text-sufficient check: all 62 stems are title-only (<100 chars, company name), so no referenced Table/Figure is present as stem text — all 62 rendered. No-source: 0 in both subjects (every scope record's QB6 HTML / paper PDF exists locally).

## Methods

- **QB6 (666 Econ)**: sibling-precedent rule (`pipeline/topicfix/visual-sciences-bc/extract_bio_chem.py`): images from `t_qn_q_resource` blocks → `location: stem, kind: given_data`; `t_qn_question_content` unlabelled → stem/diagram, labelled → part + `for_part`/diagram; markscheme + answer-space excluded; PIL-validated; within-record payload-sha dedup. Files `<RECORD-ID>-<n>.png` (n = per-record extraction order).
- **Econ PDF (21, economics-old)**: refs (Figure/Table N) scanned from stem+parts; exhibit page = first strict-caption page (`Figure N:` colon caption or standalone heading line) in `source.paper_file`; full page @250 DPI → `<RECORD-ID>-p<page>.png`, `kind: given_data, location: stem`. Copyright-removed extract pages are not rendered (no data on them; figure/table pages only).
- **BM (62)**: refs from the records' bare `figure_ref` assets; question-start page found by stem-title probe; exhibit page = first strict-caption page at/after qstart; full page @250 DPI → `<RECORD-ID>-p<page>.png`, `kind: diagram, location: stem`; multiple refs on one page share one render.
- **R2 keys**: primary per spec + existing chunk lane naming — `economics/<basename>`, `bm/<basename>` (recorded as `r2_key`). Each file is ALSO uploaded under its renderer-effective key `r2_key_renderer` (`qb6/<b>`, `economics-old/<b>`, `eco-bm-psych/<b>` by record `canonical_lane`) because `site/index.html assetUrl()` derives `/img/<canonical_lane>/<basename>` unless the merge lane special-cases it. Both keys GET-verified; merge lane may rely on either.
- **Ops**: `replace` for records with existing (embedded/figure_ref) assets (483), `append` for the 21 asset-less Econ PDF records. Confidence `high` for all corrections (exact ref-code join / strict caption page).
- Economics records with existing local-file assets (56 records / the mapping lane's 191 given-data PNGs in `data/corpus/economics/assets/`) are out of scope and were not duplicated.
- Ignored per spec (not this lane): 2 sciences master-vs-site delta records (`BIO-HL-2025-05-TZ1-P1A-Q40`, `CHEM-HL-2025-05-TZ3-P1B-Q03`) — merge lane regens site anyway.

## Validation

- Extraction script: `pipeline/topicfix/visual-econ-bm/extract_econ_bm.py` → `extract_summary.json` (master a0163324c5fb4f5a, scope 749, corrections 504, unmatched 245).
- Uploader: `pipeline/topicfix/visual-econ-bm/upload_r2.py` → `upload_summary.json` (1602 keys attempted (live200=1602) against bucket `ibqb-images` via https://ib-questionbook.pages.dev; failures=0).
- Integrity checks run on corrections: every asset file exists and is non-empty; `r2_key` == subject-lane prefix + basename; PDF `page` matches `-p<page>.png` suffix; QB6 asset sections are stem/part only (no markscheme leakage). Cross-checks tie out: 670 question/resource payloads = 627 resource (given_data) + 43 content (diagram) instances; 801 files = 669 QB6 + 38 Econ PDF pages + 94 BM pages.
- Visual spot-checks (rendered pages viewed): Econ 2019-11 HL P2 Q1 Figure 1/2 page; BM 2024-05 TZ1 HL Q4 Table 5 + Figure 2 page; BM 2025-11 TZ3 HL Q2 Tables 2/3/4 pages; Econ 2021-05 HL P3 Q2 Table 4 page — all exhibits fully legible.
- NOT done (phase 1): no master edit, no site regen. Merge lane applies `visual-econ-bm_assets.jsonl` (respecting `ops`) and regens site.

Generated by `pipeline/topicfix/visual-econ-bm/build_summary.py` from `extract_summary.json` + `upload_summary.json` (master sha256[:16]=`a0163324c5fb4f5a`).

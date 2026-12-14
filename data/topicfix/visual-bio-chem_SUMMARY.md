# Bio+Chem diagram asset extraction — phase 1 (files + R2 + corrections, NO master edit)

Date: 2026-12-14 · Master sha256[:16] before = after = `a0163324c5fb4f5a` (unchanged; audit snapshot REPORT.md §4/§5)
Scripts: `pipeline/topicfix/visual-sciences-bc/extract_bio_chem.py`, `upload_bio_chem.py`
Machine summaries: `pipeline/topicfix/visual-sciences-bc/extract_summary.json`, `unmatched.json`, `upload_summary.json`

## Scope

All Biology + Chemistry diagram-flagged master records with no usable asset (audit `categorize()`):
embedded_sha-only with local QB6 HTML, plus no-asset with local source PDF. This is a superset of the
§B textual-ref gap (Bio 624 / Chem 122); every record in scope was attempted, MCQ (P1A/1B/1) records first
in the corrections file ordering.

| scope | Biology | Chemistry | total |
|---|---:|---:|---:|
| embedded-only:source-HTML-local (QB6) | 457 | 364 | 821 |
| no-asset:source-PDF-local (PDF) | 356 | 140 | 496 |
| **scope total** | **813** | **504** | **1317** |
| of which §B textual-ref | 623 | 121 | 744 |

## Method

- **QB6 HTML**: join on `source.qb_ref_code` == HTML `<h1>Question <code>` (exact; `source.qb_file` first,
  corpus ref-code index fallback). Images taken only from `t_qn_q_resource` (→ stem) and
  `t_qn_question_content` blocks (labelled → part/for_part, unlabelled → stem); markscheme blocks and
  `answer-space` images excluded (206 markscheme images excluded). Bare part nodes with no own-node
  images fall back to the parent whole-question node's resource/part images (ancestor refs derived from
  the exact own ref; confidence `medium`). Corrupt base64 PNG payloads: truncated-salvage attempted.
  Master sha256 does not join to payload sha (audit-verified) — ref-code is the join; 0 remote-http
  question images encountered (2 remote imgs total, both fetched ok).
- **PDF renders**: `source.paper_file` (corpus basename / `data/mapping/sciences/papers.json` fallbacks),
  page from `stem_includes_diagram:pN` flag, 250 DPI. Crop priority: Figure-caption band (9) →
  large raster-image bbox (172) → full page (315). Full-page = `medium` confidence; crops = `high`.

## Results

| outcome | Biology | Chemistry |
|---|---|---|
| QB6 extracted (records / assets) | 411 / 519 | 340 / 402 |
| QB6 unmatched | 46 | 24 |
| PDF rendered (records) | 356 | 140 |
| **corrections records** | **767** | **480** |

- Corrections: `data/topicfix/visual-bio-chem_assets.jsonl` — **1247 records, 1429 assets** (all PNG,
  164,280,628 bytes), MCQ first. §B textual-ref subset covered: 735 / 744 records.
- Files: `data/corpus/visual-fix-bio-chem/<record-id>-<n>.png` (1429 files, 0 orphans).
- Confidence: high 914, medium 333 (315 full-page PDF renders + 18 parent-derived QB6).
- Asset locations: stem 1240, part 189 (for_part set).

## R2 upload

Bucket `ibqb-images`, keys **`biology/<basename>` (879)** and **`chemistry/<basename>` (550)** per phase-1 spec.
REST transport (wrangler OAuth), 8 workers: 952 PUT + 477 skipped-existing (completed by the run killed
mid-flight at server restart; second run resumed idempotently) — **0 failures**. Every key was HEAD-verified
(public `https://ib-questionbook.pages.dev/img/<key>`, 200 + Content-Length == local bytes) during upload;
independent seeded random sample of 30 keys afterwards: **30/30 HTTP 200, size-matched**.
(NB: pages.dev 403s the default Python-urllib UA — browser UA required for checks.)

> **Lane-convention flag for phase 2:** existing Bio/Chem site chunks have NO `/img/biology/` or
> `/img/chemistry/` precedent — renderer lanes derive from asset `key` prefix (existing: `sciences:`,
> `qb6:`, `revisionhub:`, `pestle:`). These objects are uploaded under subject keys per spec, so the
> phase-2 master/site apply MUST emit `url=/img/<r2_key>` (or `key: biology:…`/`chemistry:…`) for the
> corrections assets, otherwise `assetUrl()` constructs source-lane URLs that 404.

## Unmatched (70) — `pipeline/topicfix/visual-sciences-bc/unmatched.json`

- `ref_code_exact_but_no_question_images` ×69 (Bio 45 / Chem 24): QB6 node's only data-image(s) live in
  the markscheme block (excluded deliberately — attaching a labelled answer diagram as the stem would
  leak the key); no parent-node stimulus either. 9 of these are §B textual-ref records (listed in the JSON).
- `ref_code_exact_but_payloads_corrupt_unrecoverable` ×1: `BIO-HL-2019-05-TZ1-P1A-Q22` — payload PNG is
  bit-corrupt mid-IDAT in the source HTML (no IEND, bad zlib data check; PIL/MuPDF/truncated-salvage all
  fail). No local paper PDF for the 2019 session to fall back on.
- PDF records: 496/496 rendered, 0 unmatched.
- Dead remote Mathpix/S3 assets (§5b) were not attempted, per spec.

## Validation (assigned checks)

- Files exist, sizes > 0, PIL full-decode: **1429/1429 pass**; unique r2_keys 1429, no collisions.
- Corrections ids ⊆ master, subjects match master: **1247/1247 pass** (0 bad refs).
- R2 GET/HEAD 200 rate: upload-run verification 1429/1429 (200 + length match); independent sample 30/30.
- Master untouched (sha above). Site/master apply is phase 2 (not done here).

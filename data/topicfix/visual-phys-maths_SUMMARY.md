# Visual phys+maths diagram extraction (phase 1) — SUMMARY

Scope executed: diagram-flagged records with no usable asset for Physics /
Mathematics AA / Mathematics AI, per `pipeline/topicfix/visual-audit/REPORT.md`
§4 (recomputed from current `data/master/questions.jsonl`). Files extracted to
`data/corpus/visual-fix-phys-maths/`, corrections in
`visual-phys-maths_assets.jsonl` (this directory), uploads to R2 bucket
`ibqb-images`. **No master or site edit** (phase 2 applies corrections).

Generator: `pipeline/topicfix/visual-phys-maths/extract.py` →
`data/topicfix/visual-phys-maths_assets.jsonl`; uploader:
`pipeline/topicfix/visual-phys-maths/upload_r2.py` (summary JSON alongside).

## Cohort and outcomes

| subject | diagram-flagged cohort | corrected records | assets | skipped |
|---|---:|---:|---:|---|
| Physics | 731 | 727 | 913 | 4 already have a local file (see below) |
| Mathematics AA | 289 | 235 | 259 | 54 symbolic-extended (below) |
| Mathematics AI | 332 | 304 | 354 | 28 symbolic-extended |

Corrections total: **1266 records, 1526 assets**, all local files present,
ids unique. Every asset: `{file, kind:"diagram", location:"stem", page,
r2_key}` (+ `r2_key_alias` where it differs from the primary key).

### Physics (727)

- **QB6 embedded — 475 records, 646 files.** Joined via `source.qb_file` /
  `source.qb_ref_code` (59-dp-physics corpus). Master `sha256` equals
  sha256(full data-URI string)[:16] (`pipeline/qb6/parse.py`); verified
  sequence-equal to master assets for 475/475 records (0 mismatches) —
  note this is *not* sha of the decoded payload (audit §4 caveat). Images
  extracted in master order as `<ID>-img<n>.png`; all payloads PNG.
  646 instances = 586 distinct payloads (60 duplicate instances across
  duplicate-within-QB6 records; each record keeps its own file/key).
- **PDF — 252 records, 267 files** (252 hint pages + 15 continuation pages).
  Page from `stem_includes_diagram:pN` flag; stem probe verified on the hint
  page for 252/252. Crop methods (hint page): cluster_crop 99,
  multicluster_crop 49, fullpage (no substantive drawing cluster) 104,
  caption_crop 0 (see below). Continuation pages (≤2) added when the hint
  page had no cluster and the next same-question page (`(Question N
  continued)` / "continues on the following page") carried a figure: +15.
- Skipped: 4 records already carry a usable local file
  (`PHYS-HL-2025-11-TZ1-P1A-Q39`, `PHYS-HL-2026-05-TZ3-P1A-Q06`,
  `PHYS-HL-2026-05-TZ2-P1A-Q20`, `PHYS-HL-2026-05-TZ2-P1A-Q39`).

### Mathematics (539 of 621)

- **P1 short questions: all rendered** (AA 125 + AI 199 flagged = 324;
  all P1 in cohort rendered — none skipped).
- **P2/P3 extended: rendered only when the stem itself references visual
  data** (graph/diagram/figure/table/sketch/shown/grid/axes/triangle/
  Argand/histogram/…): 215 of 297. **Skipped 82** (P2 62, P3 20) as
  extended purely symbolic (functions defined algebraically, differential
  equations, investigations, probability from stem tables) with no
  stem-referenced figure — reason `extended_purely_symbolic_skip` per
  record in `extract_stats.json` (`skipped[]`). Question text search can
  find these ids there.
- Rendered maths records carry 613 assets: cluster_crop 281 hint pages,
  multicluster_crop 44, fullpage_nodrawings 213, fullpage_multicluster 1,
  plus 74 following-page assets (diagram/grid on page+1/+2 of the same
  question, gated by absence of the next question's heading).
- Page finding (no `@pN` hints exist for maths): heading-primary — pages
  with a `^<qno>.\s` heading scored by stem-probe hits (dual alnum variants,
  LaTeX commands kept-as-letters vs stripped) + word overlap. 538/539 via
  heading (probe80 for the majority), 1 via probe. Page monotonicity per
  paper by question number: **0 inversions**. Confidence: high 450
  (probe ≥40), med 89 (heading with weak/short stems).
- This fixed 7 wrong pages from a naive first-probe pass (generic stems
  like "The function f is defined by…" colliding across questions in one
  paper; e.g. `MATHS-AA-HL-2023-05-TZ1-P1-Q05` p4→p8).

### Crop method (PDF renders, 250 dpi)

Caption search first (`Figure/Fig. N` from stem → page search → cluster
above caption): attempted on all 791 PDF-cohort records; only 11 stems
contain a Figure/Fig reference and **0 caption hits** on their pages (IB
graphs carry axis titles, not "Figure N" captions) — so 0 caption crops.
Fallback: drawing/image cluster crop (vector drawings + image bboxes
merged, expanded to whole intersecting text blocks, iterative) 424 hint
pages; else full page 317. No blank/tiny fallbacks triggered.

## R2 keys — lane verification (important for phase 2)

Existing site chunks for these subjects use lane **`revisionhub`** only
(RH-downloaded assets); there is no existing `physics/` or `maths/` lane in
chunk URLs. Per task spec, primary keys are **`physics/<basename>`** and
**`maths/<basename>`**. Warning: the current renderer/converter derive the
lane from `canonical_lane`, so a naive phase-2 append + regen would request
`/img/qb6/…`, `/img/sciences/…`, `/img/predicted-stem/…` or `/img/maths/…`.
To make phase 2 work either way, every file was **also uploaded under its
canonical-lane alias** (`r2_key_alias` in corrections: qb6 646, sciences
209, predicted-stem 144; maths-lane records need none — alias = primary).
Phase 2 may either (a) append assets and regen unchanged (alias keys hit),
or (b) add an english-visuals-style converter branch for
`data/corpus/visual-fix-phys-maths/*` → `/img/physics|maths/<basename>`
(primary keys) — do not use both lanes for the same record.

Upload verification (complete): **2525/2525 keys verified** — primary
1526/1526 (`physics/` 913 + `maths/` 613) and alias 999/999, 0 failures
(`pipeline/topicfix/visual-phys-maths/upload_summary.json`). First pass at
8 workers left 835 transport failures (broken pipe/timeout); resumed
idempotently at 3 workers with per-key retries → all verified by REST GET
byte-length == local file. Live spot-checks on
`https://ib-questionbook.pages.dev/img/...` (physics QB6 + PDF crops, maths
AA + AI, qb6/sciences aliases): HTTP 200 with byte sizes matching local.

## Hard cases / known limitations

- **Fullpage_nodrawings (317 hint pages):** no substantive drawing cluster
  on the located page (answer-box/dotted-line artefacts only). These are
  mostly false-flag symbolic questions (word "graph" without a given
  graph) rendered full-page as interim evidence — the figure, if any, is
  not separately cropped. Includes multi-page P2/P3 where the figure sits
  on a later page than start+2, or on the hint page in a form the cluster
  detector misses (tables: rule lines are filtered as separators).
- **Multi-question pages:** MCQ pages hold 2 questions; multicluster crops
  span both figures + intervening text (figure intact, neighbour included).
- **Crop edge clipping:** a few cluster crops clip adjacent stem lines at
  the edge (figure itself complete in spot checks). Tiny QB6 payloads are
  faithful to source (smallest 89×50, 49×178; 58 files <200px in one dim —
  circuit elements/icons).
- **Multi-page figures:** only same-question continuations within +2 pages
  are attached (phys +15, maths +74 following-page assets); longer-range
  figures remain for a follow-up pass.
- Record ids containing `TZ?` are sanitised in basenames (`TZ_`); the
  `file`/`r2_key` values in corrections are authoritative.
- Out of scope (noted, not actioned): audit §5b dead remote (mathpix/S3)
  assets include 7 physics/maths records (e.g. `PHYS-HL-2008-11-TZ0-P2-Q06`,
  `MATHS-AI-SL-2021-05-TZ1-P1-Q11`) — RH-lane records outside the §4
  diagram-flagged cohort.

## Validation run

```
python3 pipeline/topicfix/visual-phys-maths/extract.py
# QB6 475/475 sha-sequence match, 0 problems; phys probe 252/252;
# maths page inversions 0; corrections 1266 records / 1526 assets
python3 pipeline/topicfix/visual-phys-maths/upload_r2.py
# per-key REST GET verify (see upload_summary.json)
```

Master untouched (no edits to `data/master/questions.jsonl` or `site/`).

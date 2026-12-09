# Master build log — steps 1–3 (2026-12-09)

Lane: master build (LLM topic corrections → canonical dedupe of ALL lanes →
site data regeneration). Standing rules honoured (`docs/WORKING_RULES.md`):
Economics first in every table/output ordering; all lanes incl. predicted
inputs; predicted provenance kept honest (`type=predicted`, site `prov`
prefixed `Predicted ·`). Write scope respected: `pipeline/master/`,
`data/master/`, corrections to `data/mapping/{maths,sciences}/questions.jsonl`
(with pre-build backup), `site/data/`, `site/package.json` (deploy name only).
Nothing deployed; `deploy/` untouched.

## STEP 1 — apply LLM topic corrections

Script: `pipeline/master/apply_corrections.py` (idempotent; rerun-safe).

Backups taken BEFORE any edit (never overwritten on rerun):

| File | Backup path | sha256 (pre-correction) | Bytes |
|---|---|---|---|
| `data/mapping/maths/questions.jsonl` | `data/backup-prefixed/pre-build/maths/questions.jsonl` | `f00c70d9e763a8ee92ab220a516978d5cb29b8fabb9f7ce9c97ae4ea84d10c6f` | 4,549,176 |
| `data/mapping/sciences/questions.jsonl` | `data/backup-prefixed/pre-build/sciences/questions.jsonl` | `e39c45a34e05db69ce797f99766ce93250a14a0ff585339efba4b7356fc0c043` | 3,596,021 |

Per correction: `topic_codes := new_codes`, `topic_confidence := confidence`,
`review_flags += retagged_llm` (plus `low_conf_topic` when confidence=low and
codes non-empty, per SCHEMA.md), prior codes preserved as a new entry in
`topic_history` (list of code-lists, appended in application order).

| Lane | Corrections in | Applied | Skipped (orphans) | Already-applied on rerun |
|---|---|---|---|---|
| maths (`topic_corrections.jsonl`) | 1,200 | 1,200 | **0** | 1,200 (files byte-identical after rerun) |
| sciences (bio 364 + chem 229 + phys 343) | 936 | 936 | **0** | 936 (files byte-identical after rerun) |

No duplicate correction ids; no old_codes mismatches vs live files. Machine
report: `pipeline/master/corrections_report.json` (note: after the idempotency
rerun it records already_applied=1,200/936 and `sha256_backup` = the original
pre-correction hashes above).

Validators (baseline BEFORE corrections, then AFTER; logs in `pipeline/master/logs/`):

```
python3 pipeline/maths/validate.py        # pre: exit 0 · post: exit 0
python3 pipeline/sciences/validate.py     # pre: exit 0 · post: exit 0
```

- Maths: RESULT 0 errors / 4 warnings both runs; warning lines identical
  pre/post. `(none)` topic assignments 219 → 0 (empty `topic_codes` after
  correction: 0 AA + 0 AI).
- Sciences: `VALIDATION OK` both runs. Deltas: HL-only code on SL 14 → **0**;
  topic_confidence low 855→263, med 639→1,060, high 374→545;
  `retagged_llm` 936; `low_conf_topic` 869→870; MCQ missing answer 3
  (unchanged); empty `topic_codes` after correction: 28 records.

## STEP 2 — master dedupe (all lanes → `data/master/questions.jsonl`)

Builder: `pipeline/master/build_master.py` (rerun-deterministic; verified:
two consecutive runs produce identical sha256 for `questions.jsonl`
`e2861c8b990610689ea46a8ba35c5f15e6e0267508a680bf7ef78eb80c8a13c0`,
`SUMMARY.md` and `build_stats.json`).

Inputs (41,293 records): economics 164, economics-old 84, eco-bm-psych 449,
maths 1,281, sciences 1,868, languages 240, qb6 5,115, revisionhub 17,003,
pestle 13,727, predicted-economics 62, predicted-stem 1,225,
predicted-humlang 75. **Dropped before dedupe: 44** eco-bm-psych Economics
records carrying `superseded_by=economics-lanes` (listed in
`data/master/dropped_eco_bm_psych_superseded.jsonl`; flagged here per spec).
Records entering dedupe: **41,249** (= total `sources` entries in master,
accounting verified).

Canonical priority: IB past paper current-era (maths-2021, sci-2025, eco-2022,
bm-2024, psy-2027, eng-2026, lang2020) > QB6 > IB past paper old-era >
RevisionHub > Pestle > predicted. Within tier: completeness (markscheme parts
with text, assets, parts, stem length), then (lane, id).

Dedup keys (union-find) + guards added after spot-checks falsified the naive
first build (which produced false mega-groups up to size 48):

- (a) stem-hash: normalized stem (lowercase, punctuation→space, numbers kept)
  + first part labels, ≥5 stem tokens. Guard: stems <20 tokens also hash the
  first part's TEXT (Pestle History topic headers are shared by distinct
  essay questions).
- (a2) combined stem+parts token-set hash, ≥20 tokens (adaptation: economics/
  QB6/predicted-economics carry text in `parts` with empty stems;
  RevisionHub embeds parts in the stem).
- (b) provenance (subject-group, session, tz, paper, q_no, **course**;
  deviation from spec key, justified: without course, SL/HL same-q_no chains
  merged different questions, e.g. maths 2023-11 TZ2 P1 Q2 functions (SL) vs
  probability (HL)). Missing tz stays empty (never assumed TZ0). Provenance
  unions additionally require content-compatible token sets (Jaccard ≥0.5 or
  <5 tokens on a side) — stops mislabeled lane-internal variants bridging
  different questions (verified case: QB6 Kc-equilibrium variant carrying an
  SL-Q22 id bridging HL-Q18 Kc to genuine SL-Q22 redox). Accepted cost:
  degraded cross-lane pairs may under-merge (counted as near-dups below).

Results (full tables in `data/master/SUMMARY.md`, machine form in
`data/master/build_stats.json`; Economics first everywhere):

- **Unique master records: 29,834** (multi-record groups 7,458; largest group 12)
- Canonical wins by lane: revisionhub 11,734 · pestle 8,815 · qb6 5,016 ·
  sciences 1,393 · maths 987 · eco-bm-psych 306 · languages 222 ·
  economics 163 · predicted-stem 1,018 · predicted-humlang 74 ·
  predicted-economics 62 · economics-old 44
- Sources per record: `sources` (every grouped record), `canonical_source`,
  `canonical_lane`, `dup_group_size`, `eras_seen`; `type=predicted` iff
  canonical is predicted. All master records carry every SCHEMA required field.
- **Predicted-only groups: 1,154** (predicted-stem 1,018 + predicted-humlang
  74 + predicted-economics 62 canonical; note every predicted-economics
  record is predicted-only — none exactly matches a past/QB6/RH/Pestle record)
- Unmapped topic (`topic_codes` empty): **6,848** master records (largest:
  History 1,063; Chemistry 1,045; Physics 867; Biology 758; Pestle subjects
  with no topic mapping at all)
- Null era: **3,312**, all canonical lane pestle
- Assets: 9,389 master records with assets; 17,469 asset entries; **47 unique
  asset files missing on disk**
- Near-duplicates (token Jaccard ≥0.8, <1.0, NOT merged; rare-token blocking
  df 2–30 within subject-group, 365,225 candidate pairs checked): **4,641 pairs**
- Master `id` values duplicated across groups: 349 ids (same id string in
  different lanes left ungrouped when content differs) — provenance is carried
  by `canonical_lane`+`sources`; site converter disambiguates if needed (0 cases in chunks)

### Dedupe spot-checks (≥5 groups manually verified) — `pipeline/master/spotcheck.py`

1. **Eco past-vs-QB6 ✓** `ECON-HL-2022-05-TZ0-P1-Q01` (economics, canonical
   tier-1) + QB6 `…-P1-Q1` + Pestle `PESTLE-ECO-22M.1.HL.TZ0.1`: identical
   parts a (perfect vs monopolistic competition) / b (market power). Correct.
2. **RH-vs-past ✓** `BIO-HL-2025-05-TZ3-P1A-Q01` (sciences canonical) + SL twin
   + RevisionHub HL/SL twins: identical pond-skater MCQ stem/options (shared
   SL/HL question). Correct.
3. **Predicted-vs-past NEAR ✓ (unmerged)** predicted-stem
   `PRED-RDA-MATHSAI-HL-SET1-P2-Q05` vs past `MATHS-AI-HL-2024-05-TZ1-P2-Q05`:
   token Jaccard 0.772, same dy/dx=y·cos(x) slope-field question (predicted
   copy has cleaner unicode maths; past extraction degraded). Per spec,
   near-dups are counted, not merged. Honesty flag: this predicted record
   reuses a past question under predicted provenance.
4. **Pestle ✓** canonical QB6 `BIO-SL-2019-05-TZ1-P1A-Q1` + RevisionHub +
   Pestle BIO25S and BIOLEG twins: identical surface-area:volume MCQ. Correct
   tier order (QB6 > RH > Pestle).
5. **Predicted-only ✓** `PRED-RDA-BIO-HL-SET3-1A-Q06` + SL `…-Q11` (same
   predicted monk-seal MCQ, `type=predicted`, no past-paper source). Correct.

## STEP 3 — site data regeneration

- `site/package.json`: deploy `--project-name=exams` → `--project-name=ib-questionbook`
  (only change; `"name"` field untouched).
- Converter: `pipeline/master/convert_master_to_site.py` (successor to
  `site/tools/convert_slice.py`, which is unchanged; reuses its
  clean/convert/usable/UI shape). Selection: usable() ∧ mapped-topic records,
  ranked by (canonical tier asc, session desc, paper, q_no, id), first CAPS
  with ≥2 converted parts and ≥1 scheme part. Caps raised vs original slice
  (was eco 30 / AA 12 / AI 8): economics 150, maths-aa/ai 80, biology/
  chemistry/physics/bm 60, psychology/french-b/french-ab/cs/english-a 60.
- Predicted canonical questions: `prov` prefixed `Predicted ·` (never
  labelled past papers). BM labelled Case study; French/Psychology/CS type
  labels cleared so the UI's own per-subject fallbacks apply.
- Booklets: `{}` (master records carry no real booklet data).

Chunks (`site/data/`, manifest counts in `site/data/manifest.json`):

| Chunk | Questions | Topics | Bytes |
|---|---|---|---|
| economics.json | 150 | 25 | 1,339,049 |
| maths-aa.json | 80 | 48 | 200,374 |
| maths-ai.json | 80 | 42 | 254,545 |
| biology.json | 60 | 26 | 225,352 |
| chemistry.json | 60 | 14 | 255,650 |
| physics.json | 60 | 21 | 171,937 |
| bm.json | 60 | 24 | 568,910 |
| psychology.json | 3 | 1 | 23,886 |
| french-b.json | 29 | 16 | 62,759 |
| french-ab.json | 13 | 7 | 26,410 |
| **total (10 subjects)** | **595** | | **3,128,872** |

`sample-fallback.js`: same payload as the chunks (original mechanism kept) —
**2,790,198 bytes** compact. Converter rerun-deterministic (two runs →
identical aggregate sha256 `89d7fc390aa1d6101a193c729eb7a692f0a8d841d007878a2825140a88bb7c98`).

No chunks for: english-a (0 usable mapped records), cs (0 usable mapped —
Pestle CS topics unmapped), and subjects with no in-scope page in the Draft-C
UI (`later`/absent SUBJECTS ids render disabled): History 2,012 · Geography
271 · ESS 160 · SEHS 489 · Design Technology 320 · Digital Society 60 ·
English A: Literature 8 master records. Frontend step (4) owns adding pages.

Site validation:

```
python3 pipeline/master/site_smoke.py     # exit 0
node --check site/data/sample-fallback.js # exit 0
python3 -m http.server 8123 --directory site   # curl → 200 for /, manifest, economics, maths-aa, biology, sample-fallback.js
```

- Click-path smoke (replicating `applyData`/`questionsForTopic`/
  `renderPractice` data requirements in `site/index.html` — no headless
  browser is available in this lane, stated plainly): economics →
  topic `3.4 Inequality & poverty` → practice
  `ECON-HL-2026-05-TZ0-P3-Q02` (real tier-1 master record, 11 parts, all 11
  with markscheme lines). All 595 chunk questions resolve to a chunk topic,
  a master record, ≥2 parts with a scheme; predicted questions carry the
  `Predicted ·` prov prefix.
- file:// path: `node --check` passes and executing `sample-fallback.js`
  under node yields `window.QB_DATA` with 10 subjects / 595 questions and
  `booklets {}` — the same object `loadData()` falls through to when the
  protocol is not http. (Not a real-browser test.)

## Exact commands run (with exit codes)

```
python3 pipeline/maths/validate.py > logs/maths-validate-pre.log    # 0
python3 pipeline/sciences/validate.py > logs/sciences-validate-pre.log  # 0
python3 pipeline/master/apply_corrections.py                        # 0 (applied 1200+936, orphans 0)
python3 pipeline/maths/validate.py > logs/maths-validate-post.log   # 0
python3 pipeline/sciences/validate.py > logs/sciences-validate-post.log  # 0
python3 pipeline/master/build_master.py                             # 0 (×3 incl. reruns; deterministic)
python3 pipeline/master/spotcheck.py                                # 0
python3 pipeline/master/convert_master_to_site.py                   # 0 (×3; deterministic)
python3 pipeline/master/site_smoke.py                               # 0
node --check site/data/sample-fallback.js                           # 0
python3 pipeline/master/apply_corrections.py                        # 0 (idempotency rerun: 0 applied, files unchanged)
```

## Files changed

- `pipeline/master/apply_corrections.py`, `build_master.py`,
  `convert_master_to_site.py`, `spotcheck.py`, `site_smoke.py`,
  `corrections_report.json`, `BUILD_LOG.md`, `logs/*`
- `data/backup-prefixed/pre-build/{maths,sciences}/questions.jsonl` (new backups)
- `data/mapping/maths/questions.jsonl`, `data/mapping/sciences/questions.jsonl` (corrections only)
- `data/master/questions.jsonl`, `SUMMARY.md`, `build_stats.json`,
  `dropped_eco_bm_psych_superseded.jsonl`
- `site/package.json` (project name), `site/data/{manifest.json,
  sample-fallback.js,economics,maths-aa,maths-ai,biology,chemistry,physics,
  bm,psychology,french-b,french-ab}.json`

## Blockers / honest limitations

1. **Under-merge by design**: exact keys + guards leave 4,641 near-dup pairs
   unmerged (incl. predicted records that reuse past questions verbatim-ish).
   29,834 is therefore an upper bound on true unique questions. Merging
   Jaccard pairs is a separate, riskier pass the spec explicitly excluded.
2. **No site pages** for History/Geography/ESS/SEHS/DT/Digital Society/
   English Literature/CS/English-A in the current Draft-C `index.html`
   (out of this lane's write scope) — those master records (incl. all
   Pestle-only subjects, 3,312 null-era) have no chunk. CS/English-A also
   have 0 usable mapped records today.
3. **47 asset files missing on disk** referenced by canonical master records
   (unique paths) — asset provenance gap in source lanes, not introduced here.
4. **No real-browser test**: http.server + node execution of the fallback
   payload + logic-replicating smoke only. No Cloudflare deploy (per spec).

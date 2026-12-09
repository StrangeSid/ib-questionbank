# Fix log — Maths + Sciences deterministic fixes (F1–F13 lane, step 1)

Inputs: `data/review/maths-sciences-REVIEW.md`, `data/review/CONSISTENCY.md`.
Script: `pipeline/fixes/fix_maths_sciences.py` (idempotent, `--dry-run`).
Scope: `data/mapping/maths/questions.jsonl`, `data/mapping/sciences/questions.jsonl`,
`data/mapping/sciences/papers.json` (German entries only). `topic_codes` untouched.

## Backups (pre-fix-A, taken before any edit)

Copies under `data/backup-prefixed/pre-fix-A/` (sha256 verified identical to originals):

| File | sha256 | Records |
|---|---|---:|
| `data/mapping/maths/questions.jsonl` | `eb226bff103cd210be8a3c5d36e4ba68ac40d9a71e3751b9875b56e8c45ad1ae` | 1281 |
| `data/mapping/sciences/questions.jsonl` | `7c62ad4782ee5d799552ffca51f5f779af317c18d4ce4759d0c63eb313aaf34d` | 2140 |
| `data/mapping/sciences/papers.json` | `4d4f96f58b7e92cd9ed9b04786984c3203b894d9eddfba196067fd5a3dcc9677` | 302 entries |

Backup copies: `pre-fix-A/maths/questions.jsonl`, `pre-fix-A/sciences/questions.jsonl`,
`pre-fix-A/sciences/papers.json` (same sha256 values as above).

## Baseline validation (pre-fix)

- `python3 pipeline/maths/validate.py` — exit 0 (0 errors, 5 warnings incl. mixed difficulty vocabularies).
- `python3 pipeline/sciences/validate.py` — exit 0 (`questions=2140 papers=302`, MCQ missing answer=3 pre-existing).
- `python3 pipeline/review/validate_all.py --no-write` — exit 1 (`files=12 records=41565 errors=40958 warnings=45663`; pre-existing errors in other lanes).

## Dry-run (pre-fix)

`python3 pipeline/fixes/fix_maths_sciences.py --dry-run` — exit 0, no files written.
Counts: F1 German purged 267 (Biology 78, Chemistry 189; sessions 2025-05×100,
2025-11×129, 2026-05×38), sciences papers.json entries removed 36 (18 German
papers + 18 paired markschemes); F2 maths batch-1 changed 406
(medium→core 39, medium→hard 130, hard→enrichment 237; after: core 39 / hard 130 /
enrichment 237), sciences changed 1873 (after: core 1449 / hard 189 / enrichment 235);
F3 P3 fixed 22, flagged 1 (`MATHS-AI-HL-2026-05-TZ1-P3-Q02`), ''-label flagged 145,
relabelled 0 (MS keys are `{}` or `{""}` for all 145 — none unambiguous);
F4 `missing_markscheme` added: maths 0 (all 99 already flagged), sciences 1.

Detector notes: German identified by `source.paper_url` matching /german/i
(267 records; `ms_url` German count 0, `paper_file` German count 0). Maths
difficulty uses the exact `extract_segment.difficulty_guess` heuristic;
sciences uses the caller rule documented in the script docstring (F2).
P3 splits accepted only on exact part-marks reconciliation to `total_marks`.

## Run 2026-12-09T15:14:48+00:00 (fix_maths_sciences.py)

```json
{
  "dry_run": false,
  "counts": {
    "F1_german_purged": 267,
    "F1_sci_papers_entries_removed": 36,
    "F2_maths_batch1_changed": 406,
    "F2_sci_changed": 1873,
    "F3_empty_label_flagged_new": 145,
    "F3_empty_label_flagged_total": 145,
    "F3_p3_fixed": 22,
    "F3_p3_flagged_new": 1,
    "F3_p3_flagged_total": 1,
    "F4_missing_ms_flag_added_maths": 0,
    "F4_missing_ms_flag_added_sciences": 1
  },
  "transitions": {
    "maths_batch1:hard->enrichment": 237,
    "maths_batch1:medium->core": 39,
    "maths_batch1:medium->hard": 130,
    "sci:easy->core": 1448,
    "sci:easy->enrichment": 14,
    "sci:easy->hard": 115,
    "sci:hard->enrichment": 121,
    "sci:medium->core": 1,
    "sci:medium->enrichment": 100,
    "sci:medium->hard": 74
  },
  "german_by_subject": {
    "Biology": 78,
    "Chemistry": 189
  },
  "german_by_session": {
    "2026-05": 38,
    "2025-11": 129,
    "2025-05": 100
  },
  "german_sample_ids": [
    "BIO-HL-2026-05-TZ3-P1B-Q01",
    "BIO-HL-2026-05-TZ3-P1B-Q02",
    "BIO-HL-2026-05-TZ3-P1B-Q03",
    "BIO-HL-2026-05-TZ3-P1B-Q04",
    "BIO-SL-2026-05-TZ2-P1B-Q01"
  ],
  "maths_batch1_difficulty_before": {
    "medium": 169,
    "hard": 237
  },
  "maths_batch1_difficulty_after": {
    "hard": 130,
    "enrichment": 237,
    "core": 39
  },
  "sci_difficulty_before_kept": {
    "easy": 1577,
    "medium": 175,
    "hard": 121
  },
  "sci_difficulty_after": {
    "core": 1449,
    "hard": 189,
    "enrichment": 235
  },
  "maths_records": 1281,
  "sci_records_before": 2140,
  "sci_records_after": 1873,
  "p3_fixed_ids": [
    "MATHS-AA-HL-2023-05-TZ1-P3-Q02",
    "MATHS-AA-HL-2023-11-TZNA-P3-Q01",
    "MATHS-AA-HL-2024-05-TZ1-P3-Q02",
    "MATHS-AA-HL-2024-05-TZ2-P3-Q02",
    "MATHS-AA-HL-2024-11-TZNA-P3-Q02",
    "MATHS-AA-HL-2025-05-TZ3-P3-Q02",
    "MATHS-AA-HL-2025-11-TZ3-P3-Q02",
    "MATHS-AA-HL-2026-05-TZ1-P3-Q02",
    "MATHS-AA-HL-2026-05-TZ2-P3-Q01",
    "MATHS-AA-HL-2026-05-TZ3-P3-Q01",
    "MATHS-AI-HL-2023-05-TZ1-P3-Q01",
    "MATHS-AI-HL-2024-05-TZ1-P3-Q01",
    "MATHS-AI-HL-2024-05-TZ2-P3-Q01",
    "MATHS-AI-HL-2024-05-TZ2-P3-Q02",
    "MATHS-AI-HL-2024-11-TZNA-P3-Q02",
    "MATHS-AI-HL-2025-05-TZ1-P3-Q01",
    "MATHS-AI-HL-2025-05-TZ1-P3-Q02",
    "MATHS-AI-HL-2025-05-TZ2-P3-Q01",
    "MATHS-AI-HL-2025-05-TZ3-P3-Q01",
    "MATHS-AI-HL-2025-05-TZ3-P3-Q02",
    "MATHS-AI-HL-2025-11-TZNA-P3-Q01",
    "MATHS-AI-SL-2023-05-TZ2-P2-Q04"
  ],
  "p3_flagged_ids": [
    "MATHS-AI-HL-2026-05-TZ1-P3-Q02"
  ],
  "empty_label_flagged_count": 145,
  "empty_label_relabelled_ids": []
}
```
German papers.json entries removed: ['data/corpus/sciences/papers/2025-05/BIO-HL-2025-05-TZ3-P1B.pdf', 'data/corpus/sciences/papers/2025-05/BIO-HL-2025-05-TZ3-P1BMS.pdf', 'data/corpus/sciences/papers/2025-05/BIO-SL-2025-05-TZ2-P1B.pdf', 'data/corpus/sciences/papers/2025-05/BIO-SL-2025-05-TZ2-P1BMS.pdf', 'data/corpus/sciences/papers/2025-05/BIO-SL-2025-05-TZ2-P2.pdf', 'data/corpus/sciences/papers/2025-05/BIO-SL-2025-05-TZ2-P2MS.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P1A.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P1AMS.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P1B.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P1BMS.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P2.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P2MS.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P1A.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P1AMS.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P1B.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P1BMS.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P2.pdf', 'data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P2MS.pdf', 'data/corpus/sciences/papers/2025-11/BIO-HL-2025-11-TZ3-P1A.pdf', 'data/corpus/sciences/papers/2025-11/BIO-HL-2025-11-TZ3-P1AMS.pdf', 'data/corpus/sciences/papers/2025-11/BIO-HL-2025-11-TZ3-P2.pdf', 'data/corpus/sciences/papers/2025-11/BIO-HL-2025-11-TZ3-P2MS.pdf', 'data/corpus/sciences/papers/2025-11/BIO-SL-2025-11-TZ3-P1B.pdf', 'data/corpus/sciences/papers/2025-11/BIO-SL-2025-11-TZ3-P1BMS.pdf', 'data/corpus/sciences/papers/2025-11/CHEM-HL-2025-11-TZ3-P1A.pdf', 'data/corpus/sciences/papers/2025-11/CHEM-HL-2025-11-TZ3-P1AMS.pdf', 'data/corpus/sciences/papers/2025-11/CHEM-SL-2025-11-TZ3-P1A.pdf', 'data/corpus/sciences/papers/2025-11/CHEM-SL-2025-11-TZ3-P1AMS.pdf', 'data/corpus/sciences/papers/2025-11/CHEM-SL-2025-11-TZ3-P2.pdf', 'data/corpus/sciences/papers/2025-11/CHEM-SL-2025-11-TZ3-P2MS.pdf', 'data/corpus/sciences/papers/2026-05/BIO-HL-2026-05-TZ3-P1B.pdf', 'data/corpus/sciences/papers/2026-05/BIO-HL-2026-05-TZ3-P1BMS.pdf', 'data/corpus/sciences/papers/2026-05/BIO-SL-2026-05-TZ2-P1B.pdf', 'data/corpus/sciences/papers/2026-05/BIO-SL-2026-05-TZ2-P1BMS.pdf', 'data/corpus/sciences/papers/2026-05/CHEM-SL-2026-05-TZ2-P1A.pdf', 'data/corpus/sciences/papers/2026-05/CHEM-SL-2026-05-TZ2-P1AMS.pdf']

## Post-fix validation

- Idempotency: second `python3 pipeline/fixes/fix_maths_sciences.py --dry-run`
  exit 0 with 0 changes (F1 0, F2 transitions {}, F4 added 0; F3 flagged totals
  persist: ''-label 145, P3 flagged 1).
- `python3 pipeline/maths/validate.py` — exit 0, 0 errors, 4 warnings
  (mixed-difficulty-vocabularies warning gone; remaining warnings are the
  pre-existing Nov 2024 AA SL no-text-layer papers). Difficulty now
  core 166 / hard 415 / enrichment 700. Validator part-sum mismatch line: 7
  (grouped null-mark allocations); strict no-null mismatches remaining: 1
  (the flagged record below).
- `python3 pipeline/sciences/validate.py` — exit 0, `questions=1873 papers=266`,
  MCQ missing answer=3 (pre-existing), HL-only-on-SL=14 (was 15; 1 German
  record purged), `missing_markscheme` flag count 8 (was 7; +1 from F4).
- `python3 pipeline/review/validate_all.py --no-write` — exit 1 (pre-existing
  errors in other lanes; validator has no lane filter, totals only):
  before `files=12 records=41565 errors=40958 warnings=45663`,
  after `files=12 records=41298 errors=40936 warnings=43290`
  (records −267 = German purge; no increase in errors/warnings).
- Field-level audit vs `pre-fix-A` backups: maths changed fields =
  difficulty_guess 406, review_flags 152, parts 22, markscheme 20;
  sciences = difficulty_guess 1873, review_flags 1. `topic_codes` changed
  on 0 records in both lanes. German `paper_url` residual: 0 in both files;
  sciences `papers.json` now 266 entries, 0 German.
- Post-fix sha256: maths `f00c70d9e763a8ee92ab220a516978d5cb29b8fabb9f7ce9c97ae4ea84d10c6f`,
  sciences questions `1ceb2db8ce5be1105258c6234d4bf697d3664e0b2acd51e7d8776c1958389089`,
  sciences papers `0486611c3c318d1d35cf1b1b898f7a3ee0ff26c35996f9f449bc1e6582858076`.

## Remaining known issues (flagged, not guessed)

- P3 flagged (not fixable deterministically): `MATHS-AI-HL-2026-05-TZ1-P3-Q02`
  — duplicate trailing `g(i)` labels, inline `(j)`/`(k)` with ambiguous
  earlier `g(i)` brackets; no split reconciles exactly to total 29.
  Flagged `p3_merged_final_part`; see `pipeline/fixes/p3_flagged_ids.txt`.
- Pre-existing duplicate trailing `g(i)` part labels remain (marks now
  reconcile, labels not guessed) in: `MATHS-AA-HL-2026-05-TZ3-P3-Q01`,
  `MATHS-AI-HL-2024-05-TZ1-P3-Q01`, `MATHS-AI-HL-2025-05-TZ2-P3-Q01`.
- ''-label single-part maths records: 145 flagged `empty_part_label`, 0
  relabelled (markscheme keys are `{}` ×94 or `{""}` ×51 — no unambiguous
  label). See `pipeline/fixes/empty_label_flagged_ids.txt`.
- German corpus PDFs remain on disk under `data/corpus/sciences/papers/`
  (unlisted in `papers.json` now; deleting corpus files was out of scope).
- Difficulty tiers remain length/structure heuristics (see review §Difficulty);
  sciences distribution after fix: core 1449 / hard 189 / enrichment 235.


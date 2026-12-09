# Fix log B — deterministic fixes (F1–F13 script-class), languages/eco/BM/psych

- Script: `pipeline/fixes/fix_hum.py` (idempotent; `--dry-run` prints counts, writes nothing)
- Sources: `data/review/languages-eco-bm-psych-REVIEW.md`, `data/review/CONSISTENCY.md`
- Backups (pre-fix copies + `SHA256SUMS.txt`): `data/backup-prefixed/pre-fix-B/`
- Code patch (explicit caller bullet): `pipeline/economics/extract_segment.py` HL/AO/difficulty/MS-parse
- Syllabus errata: `syllabus-map/eco-bm-psych.md` Eco section, line 12

## Commands / exit codes

```
python3 pipeline/fixes/fix_hum.py --dry-run   # exit 0 (counts below)
python3 -c "compile(open('pipeline/economics/extract_segment.py').read(),...)"  # exit 0 "compile ok"
python3 pipeline/fixes/fix_hum.py             # exit 0 APPLIED
python3 pipeline/fixes/fix_hum.py             # exit 0, zero change counters (idempotent)
python3 pipeline/languages/validate_batch1.py # exit 0 ALL CHECKS PASSED
python3 pipeline/review/validate_all.py --no-write  # exit 1 (out-of-scope lanes qb6/pestle etc.; summary only, no write)
```

Skipped validators: `pipeline/eco-bm-psych/validate.py` (writes `validation_report.json`
inside mapping dir — outside write scope); `validate_all.py` full report (writes
`data/review/CONSISTENCY.md` — outside scope; run with `--no-write`).

## Pre / post sha256

| file | pre | post |
|---|---|---|
| economics/questions.jsonl | ecd08a3414c85560… | 26073ebcf111ce00… |
| economics-old/questions.jsonl | e71dc4a8d30b5709… | f5f018d60293a81b… |
| eco-bm-psych/questions.jsonl | 556fb88c6619d288… | a78c463e2c6ae4d9… |
| languages/questions.jsonl | d922e9bf2f0c31ea… | 21daf0e27029bbcdb… |
| syllabus-map/eco-bm-psych.md | c733d1aedaea2875… | d9c9e333605e797a… |
| pipeline/economics/extract_segment.py | 3021dd6b59bb0a2f… | 65c367aa5db3b981… |

(Full hashes in `data/backup-prefixed/pre-fix-B/SHA256SUMS.txt` and session log.)

## Per-fix counts (before → after)

### Economics lane (164 records, 755 parts) + economics-old (84 records, 385 parts)

- **F2 MS bare-(ii) parser (E3):** root cause is hyphen-indent, not label form —
  `ms_parse.S` allows ≤10 leading spaces, IB indents bare `(ii)` echoes by 11+.
  Widened `S`/`P` to ≤30 spaces (in `extract_segment.py` + local copy in fix script).
  Economics MS-present parts 704/755 → 754/755 (50 of 51 recovered exactly;
  1 is E4 source mislabel, see flagged). Old lane (same defect, not in the 51):
  326/385 → 370/385 (44 recovered; 15 roman-only P3 labels i–l still missing, flagged).
- **F1 HL flag (E6):** rule = `course != SL AND (topic_codes ∩ {2.4,2.10,2.11,2.12} ≠ ∅
  OR HL_KW2 hit)`. 2.1/2.2 are SL+HL topics with HL-only sub-topics (income/substitution
  effects, diminishing marginal utility/returns, increasing marginal costs) matched by
  keywords, NOT code-only. 2.6/2.8/2.9 code-only removed. Bare Lorenz/Gini/multiplier/
  comparative-advantage removed (now: Lorenz construction/drawing, average-tax-rate calc,
  multiplier-with-calculation, comparative-advantage calculation). 65 parts changed
  (38 True→False, 13 False→True shown in sample cap, rest beyond sample cap; total True
  92→65: HL 71→63, HLSL 21→2, SL 0). HLSL recall bounded by topic_codes gaps (F5, separate):
  0 HLSL parts carry whole-HL codes. Record `hl_extension` flag refreshed.
- **F3 difficulty (E8):** part = enrichment iff ≥10mk evaluative
  (evaluate/justify/recommend/discuss/examine/to-what-extent); hard iff ≥10mk other,
  ≥5mk, or ≥4mk with application/analysis/calculation command; else core.
  1–2mk calculations are now core (was: hard). Parts changed: 333 (both econ lanes).
  Question = enrichment iff P3 or ≥2 enrichment parts; hard iff any hard/enrichment part;
  else core. Q distribution after: economics hard 146 / enrichment 18 (all P3) / core 0 —
  core remains unreachable at question level because every IB Econ question contains a
  ≥10mk part; field is a marks/command band, not absolute difficulty.
- **F4 AO (E7):** define/state/identify branch moved before figure/table regex;
  Sketch/Draw → AO2 (case-independent). Parts changed: 77, question-level sets: 7.
  AO4 still never emitted (known limitation, unchanged).

### Eco-BM-Psych lane (449 records)

- **F6 psych heading bleed:** strip trailing exact option headings
  ("Developmental psychology", "Health psychology", "Psychology of human relationships",
  + 4 unused siblings) when preceded by ". " — 30 stems (Q03/Q06/Q09 × 10 papers), verified
  end-with-period. `topic_codes` over-tag (F6 second half) NOT touched (LLM retag separate;
  facet by `area` meanwhile).
- **F7 BM Q03(b):** recovered from paper txt (lines 194–196, verified in-script):
  stem now "(a) Describe one non-financial reward that Myt could offer its employees
  (lines 25–26). (b) Describe one financial reward, other than salaries, that ABC offers
  its employees.", `total_marks` 2→4. MS `whole` already contained (b) text; unchanged.
  P1 convention kept (parts=[], MS whole).
- **F10 BM P3 criteria:** part 3 of all 7 P3 records gained `criteria` field
  `["A: Use of resource materials", "B: Business management tools and theories",
  "C: Evaluation", "D: Sequencing of ideas and plan of action"]` extracted from MS txt
  Criterion A–D headings (colon-style preferred; tag only, no topic_codes change).
- **F8 specimen MS:** 15/15 psy-2027 records segmented — combined specimen PDF has 3
  `Markscheme` regions (P1/P2/P3); split at sequential `N.` markers whose following text
  matches the record stem head; echo stripped through `[n]` token; stored as
  `markscheme.parts.whole`. Psych P3-Q01 stimulus (psy-2019, 2 records) NOT fixed — needs
  segmenter change, flagged below.

### Languages lane (240 records)

- **F9 `.pdf.pdf`:** 88 `source` paths (60 paper + 28 ms) + 28 `markscheme.source_file`
  stripped to single `.pdf`; every stripped basename verified present under
  `data/corpus/languages/`. 0 `.pdf.pdf` remain. No `papers.json` contained `.pdf.pdf`
  (grep count 0 in all lanes) — no papers.json writes.
- **F2/L1 N25 MS:** 12 records (2025-11 FR P2R: B-HL TZ0 ×3, B-SL TZ1 ×3, ab TZ1 ×3, ab TZ3 ×3).
  Column-aware parse of the 4 MS txt files (bare question numbers; target column start
  detected per section from data rows; Accepter/Ne-pas/Points columns excluded by wide gaps).
  Answers filled: 134/150 parts; 16 target cells genuinely blank/accept-only in source
  (left as ""). Records fixed: 12/12. (Builder parser in `pipeline/languages/map_batch1.py`
  still requires dotted numbers — not edited, outside write scope; data fixed directly.)
- **F9 junk listening parts:** rule = paper `2L` AND no `options` AND <12 alphanumeric chars
  after stripping `�` runs, `\x08`, leading `[–N–]` markers. Removed 39 parts in 8 records
  (review's "93" does not reproduce under this or nearby definitions — 39 are literally
  label+page-marker+`�` only; legit short cloze stems with options kept). Records flagged
  `junk_parts_removed`; `total_marks` unchanged (source total). Fully-junk records now have
  fewer/zero parts and must be suppressed by UI via that flag.
- **F9 text cleanup:** 688 part texts cleaned — trailing `�` runs and `\x08` removed,
  leading page markers stripped, footer segments removed by replace (EP booklet codes,
  "Turn over / Tournez la page / Véase al dorso", "Notes/Notas:", trilingual
  "do not write on this page" block) without cutting following question text.
  0 part texts still contain `�`. Review flags deduped on 6 records (L5).

### Syllabus errata

- Line 12: Unit 2 runs 2.1–2.12; 2.12 real HL-only; HL-only whole = 2.4/2.10/2.11/2.12.

## Not deterministically fixed (left flagged / out of scope)

- E4/F11: `ECON-HL-2025-11-TZ0-P3-Q02 a(x)` MS labelled (ix) in source IB MS —
  annotated `ms_mislabel_source`, block NOT assigned (would be silent renumbering).
- Old lane roman-only P3 subparts (i–l, 15 parts across 2021-11/2021-05/2019-11 P3):
  strict_ms key shape differs; left `ms_partial`.
- `ECON-HL-2020-11-TZ0-P3-Q03 a(ii)`: pre-existing record MS text equals b(ii) guidance —
  appears misassigned by old builder fallback; b(ii) now filled correctly, a(ii) untouched.
- F5 topic-code gaps (117 Econ parts empty etc.), F6 psych topic over-tag, F10 BM P3
  part-3 topic tagging: LLM/human retag — explicitly not touched (`topic_codes` unchanged).
- F8 psych P3-Q01 stimulus missing (2 records): needs segmenter change.
- F12 predicted-economics, F13 qb6 parsed-file footgun: out of write scope.
- German purge (user_request title): no German-lane files in caller write scope — not done here.
- BM P3 MS parts 1/2/3 in records are identical concatenated text (pre-existing builder
  fallback); criteria extracted from MS txt directly, MS parts left as-is.
- Languages builder-side parsers (`map_batch1.py` N25 dotted-number regex) and BM/Psych
  segmenter assertions: not edited (outside write scope); data records fixed directly.
  A rebuild from current builders would reintroduce F2/F7/F6 defects — patch builders in a
  follow-up lane.

## Validation

- JSONL validity: 164 + 84 + 449 + 240 lines parse clean.
- `pipeline/languages/validate_batch1.py`: exit 0, ALL CHECKS PASSED.
- `pipeline/review/validate_all.py --no-write`: exit 1 (pre-existing out-of-scope lane
  errors; totals include lanes grown since CONSISTENCY.md snapshot).
- Idempotency: second `fix_hum.py` run produced zero change counters.

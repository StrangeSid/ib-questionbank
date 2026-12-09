# Maths LLM re-tag pass — summary

Lane: LLM re-tag of ALL Maths AA+AI topic codes (`data/mapping/maths/questions.jsonl`,
1,281 records). Output only: `data/mapping/maths/topic_corrections.jsonl` (1,200 lines).
`questions.jsonl` was **not** modified by this lane (verified below). Corrections are
keyed by `id` against the snapshot and are to be applied centrally later.

Trees used: IB AA/AI 2021 guides as condensed in `syllabus-map/maths-sciences-cs.md` §3,
with full subtopic numbering cross-checked against published AA/AI syllabus breakdowns
(separate AA and AI trees; SL papers get SL codes only, HL papers SL+AHL codes).
Topic-level codes (`SL 4`, `AHL 3`) used only where no specific subtopic could be
justified from the text. AA `SL 2.5`/`SL 2.8` deliberately never emitted (numbering
not confirmed in the consulted breakdown; `SL 2` used instead where relevant).

## Counts

| Measure | Count |
|---|---|
| Examined (all AA+AI records) | 1,281 |
| Emitted corrections (`new != old` or old empty) | 1,200 |
| — of which filled previously-empty `topic_codes` | 219 (all empties filled) |
| — of which changed existing codes | 981 |
| Unchanged (explicitly confirmed, not emitted) | 78 |
| Undecidable from text (kept old codes, not emitted) | 3 |
| Emitted confidence: high / med / low | 199 / 1,000 / 1 |

Per course: AA HL 386 examined (349 emitted, 36 unchanged, 1 undecidable);
AA SL 288 (263 emitted, 23 unchanged, 2 undecidable); AI HL 329 (321 emitted, 8 unchanged);
AI SL 278 (267 emitted, 11 unchanged).

## Per-course × topic distribution shift

Records carrying ≥1 code in the topic (old snapshot → after applying corrections):

| Course | T1 Num/Alg | T2 Functions | T3 Geom/Trig | T4 Stats/Prob | T5 Calculus |
|---|---|---|---|---|---|
| AA HL (386) | 85 → 107 | 106 → 60 | 52 → 79 | 53 → 70 | 29 → 111 |
| AA SL (288) | 30 → 50 | 91 → 54 | 39 → 62 | 55 → 69 | 18 → 68 |
| AI HL (329) | 54 → 49 | 55 → 49 | 65 → 75 | 89 → 88 | 44 → 82 |
| AI SL (278) | 24 → 48 | 61 → 47 | 42 → 49 | 91 → 88 | 19 → 47 |

Pattern: the keyword tagger systematically under-tagged Calculus (Topic 5) and
over-tagged Functions (Topic 2) via stem-word fallbacks; most old topic-level
codes (`SL 2`, `AHL 2`, …) refined to specific subtopics, which counts as a change.

Empty `topic_codes` after applying corrections: 0 in every course.

## Low-confidence residue (3 records, kept old codes)

Text degraded beyond topic identification (function formula flattened to fragments;
roots/asymptote tasks only):
- `MATHS-AA-HL-2024-11-TZNA-P2-Q01` (old `AHL 2`)
- `MATHS-AA-SL-2024-11-TZ1-P2-Q01` (old `SL 2`)
- `MATHS-AA-SL-2024-11-TZ2-P2-Q01` (old `SL 2`)

One further emitted record is confidence `low` (tank DE
`MATHS-AI-HL-2026-05-TZ3-P2-Q08` → `AHL 5.14`; stem truncated in batch view).

## Wrong-code patterns found (examples from corrections)

1. **Keyword "straight line" → lines code, content is calculus** (28 records
   `SL 2.1` → `SL 5.x`): e.g. `MATHS-AA-HL-2025-05-TZ2-P2-Q05` `SL 2.1` → `SL 5.9`
   (particle kinematics); `MATHS-AA-HL-2023-11-TZ1-P2-Q04` `SL 2.1` → `SL 5.9`.
2. **Specific-but-wrong subcode from a subpart keyword**: `SL 4.12` z-scores for a
   box-plot mean/median question (`MATHS-AA-HL-2025-11-TZ3-P2-Q02` →
   `SL 4.3, SL 4.2`); `SL 1.7` logs for log-function intersections
   (`MATHS-AA-HL-2023-05-TZ2-P3-Q01` → `SL 2.9, SL 5.8`).
3. **Minority-part keyword becomes the only code**: induction step → whole question
   (`MATHS-AA-HL-2024-05-TZ2-P1-Q12` `AHL 1.15` → `AHL 5.19` primary + `AHL 1.15`);
   counting subpart (`AHL 1.10`) masking a continuous-density question (`AHL 4.14`);
   partial-fractions step masking DE work (`AHL 1.11` → `AHL 5.18` family).
4. **AA-tree codes on AI papers**: `SL 5.11` (AA definite integrals) on AI records →
   AI `AHL 5.11` / `SL 5.5` / `SL 5.8` as appropriate (4 records, e.g.
   `MATHS-AI-HL-2024-05-TZ1-P1-Q09`). Note the review's other "suspect tail" codes are
   in fact valid AI codes with different meanings (`SL 1.7` = amortisation/annuities,
   `AHL 1.12` = complex-number introduction in the AI tree) — those records were
   re-judged on content, not blanket-quarantined.
5. **Topic-level prefix by paper level** (`AHL 2` on HL papers for SL content):
   replaced by the content's own SL/AHL subtopic throughout.

## Text-degradation honesty

Judged from stem+parts text (+ markscheme snippet). Notation flattening
(fractions/roots/superscripts) rarely blocked topic judgment; command terms,
context nouns and markscheme fragments usually sufficed. Genuinely blocked:
the 3 residue records above. A small number of additional records were judged
`med` where diagram/table values were missing but the task type was unambiguous
(e.g. ordered-data statistics with lost values, matrix entries degraded to
placeholders). No record was skipped: all 1,281 have a decision in
`pipeline/retag/batches/decisions_*.jsonl`.

## Second-pass self-check

Deterministic 10% sample of emitted corrections (seed 20261209, 120 of 1,200),
re-read blind against stem+parts+parts markscheme in
`pipeline/retag/check/check_batch.txt`; verdicts in
`pipeline/retag/check/check_verdicts.jsonl`: **120 agree / 0 disagree**,
no corrections changed on second pass.

## Exact commands

```
cp data/mapping/maths/questions.jsonl pipeline/retag/questions_snapshot.jsonl   # sha256 eb226bff…1ae (both files, at snapshot time)
python3 pipeline/retag/batch_stems.py --list                                    # 1281 records, 22 batches of 60
python3 pipeline/retag/batch_stems.py --batch NN > pipeline/retag/batches/batch_NN.txt   # NN=01..22 (LLM judges, writes decisions_NNN.jsonl)
python3 pipeline/retag/merge_corrections.py --stats                             # validate vs AA/AI trees + SL gating; write topic_corrections.jsonl
python3 pipeline/retag/batch_stems.py --check                                   # 120-record second-pass sample
```

Merge validation (exit 0): every emitted code exists in its course tree;
no AHL code on any SL paper; no duplicate/missing decisions (1,281/1,281);
output contains only changed-or-filled records.

Snapshot integrity check (after merge): live `questions.jsonl` `topic_codes`
identical to snapshot for all 1,281 ids (0 diffs). The concurrent fixes lane
changed `difficulty_guess` on 406 records (and other fields on 168) — topic
fields untouched, so these corrections apply by id regardless.

## Files

- `data/mapping/maths/topic_corrections.jsonl` — 1,200 corrections
  `{id, course, old_codes, new_codes, confidence, rationale}` (`course` = e.g. `AA HL`).
- `data/mapping/maths/RETAG_SUMMARY.md` — this file (copy in `pipeline/retag/`).
- `pipeline/retag/` — `questions_snapshot.jsonl`, `batch_stems.py`,
  `merge_corrections.py`, `batches/batch_NN.txt` + `decisions_NNN.jsonl` (22),
  `check/check_batch.txt`, `check/check_verdicts.jsonl`.

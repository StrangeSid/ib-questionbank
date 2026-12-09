# Chemistry LLM re-tag — RETAG_SUMMARY_CHEM

Lane: step (2) LLM re-tag pass (Chemistry topic codes), per
`data/review/maths-sciences-REVIEW.md` recommendation 7 and the §5 Chemistry
tree in `syllabus-map/maths-sciences-cs.md` (Structure 1.1–3.2, Reactivity
1.1–3.4; R1.4 = entropy is the HL-only topic; AHL content sits inside topics).

Outputs (this lane touched nothing else; `questions.jsonl` NOT modified):

- `data/mapping/sciences/chem_topic_corrections.jsonl` — 229 corrections-only rows
  `{id, old_codes, new_codes, confidence, rationale}` (rationale ≤15 words, max seen 14).
- `pipeline/retag-chem/batch_stems.py` — chunked batch printer + resumable appends + export/self-check/stats.
- `pipeline/retag-chem/judged.jsonl` — all 447 first-pass judgments (incl. unchanged);
  `chunk01–16.jsonl` per-batch inputs; `selfcheck_judged.jsonl` second-pass judgments.
- `pipeline/retag-chem/questions_snapshot_at_start.jsonl` — snapshot taken before judging.

## Snapshot + concurrent purge (important)

Snapshot at start: `data/mapping/sciences/questions.jsonl` sha256
`7c62ad4782ee5d799552ffca51f5f779af317c18d4ce4759d0c63eb313aaf34d` (2,140 rows, Chem 692).
Mid-session the parallel German-purge lane rewrote the live file (2,140 → 1,873 rows,
Chem 503; sha256 `1ceb2db8ce5be1105258c6234d4bf697d3664e0b2acd51e7d8776c1958389089`),
removing the 267 URL-`[German]`-tagged sciences rows (Chem 189 + Bio 78).
Verified: for the 1,873 ids common to snapshot/live, `topic_codes` and `stem_text`
are identical (0 diffs), so snapshot old codes remain a valid baseline and no judged
record was orphaned.

## German-medium exclusion (URL tag is unreliable — stem language used)

Per-paper classification by stem language (German vs English stopword tokens,
papers grouped by `paper_url`; implemented in `batch_stems.py:_paper_is_german`):

- URL-`[German]`-tagged Chem records in snapshot: **189** (27.3% — the review's ~27%).
- Of those, **50 are English-medium by stem** (2025-05 TZ2 HL 1A×40 + HL 1B×3,
  SL 1B×3 + SL P2×4). The purge lane removed them from live anyway; corrections for
  them would orphan, so they are **out of scope** (listed here as residue for the
  orchestrator: if purge is ever revisited, these 50 English records were lost).
- **56 German-medium records have no `[German]` URL tag** (2025-11 TZ3 HL 1B×4 + P2×5;
  2026-05 TZ2 HL 1A×40 + P2×7). Still present in live; excluded by the stem filter.
- True German-medium Chem (snapshot): 139 + 56 = **195 (28.2%)**. English-medium: 497.
- Judged scope = English-medium records present in live file = **447**
  (live Chem 503 − 56 German-stem). All 447 judged; 0 remaining.

## Judging rules applied

- Code judged from stem+parts content (not keywords): calculations → the topic of
  the quantity/concept calculated (stoichiometry R2.1, kinetics R2.2, equilibrium
  R2.3, enthalpy R1.1/R1.2-Hess/Born–Haber, fuels R1.3); organic → S3.2 for
  functional-group/structure/spectra work, R3.3 for electron-pair mechanisms
  (nucleophile/electrophile/radical/curly arrows), R3.4 for coordinate/dative
  bonds, complex-ion colour/charges (following the corpus `topics.py` convention).
- MCQ: normally 1 code (2 only when both halves are equally demanded).
  Structured (1B/P2): up to 3 codes covering parts with substantial marks —
  fixes the review's "single code covers only part of a multi-topic question".
  Arithmetic tools (moles inside an enthalpy calculation, etc.) not separately coded.
- Diagram/spectra rule: if the stem/parts text names the concept being assessed
  (e.g. "Maxwell–Boltzmann at lower temperature", "pKa from titration curve"),
  the code is assigned (usually `med`) even though the figure is needed to *answer*;
  `low` + `[]` only when the text cannot support a topic decision (see Residue).
  106/447 judged records are diagram-flagged; 102 coded, 4 left empty.
- HL gating: R1.4 never emitted on SL (script rejects at append). AHL-within-topic
  content on HL is coded to its topic (no separate AHL codes exist for Chem).

## Counts

Judged 447 by course×paper: HL-1A 200 · HL-1B 17 · HL-2 32 · SL-1A 150 · SL-1B 18 · SL-2 30.
Confidence: high 134 · med 282 · low 31. New codes: 373 single · 65 multi (≤3) · 9 empty.
Old codes were ≤1 per record (0 multi).

Corrections emitted: **229** (51.2% of judged); unchanged 218.

| Change class | n |
|---|---|
| empty → coded (fills) | 113 |
| added codes (superset, incl. multi-code structured) | 58 |
| replaced (different code set) | 57 |
| coded → empty (undecidable removal) | 1 |
| unchanged | 218 |

Frequent shifts (old → new): `()→S3.2` ×25, `()→R2.1` ×17, `()→S2.2` ×15,
`(S1.4)→R2.1` ×5, `(S1.4)→S3.2` ×4, `(R2.2)→(R2.2,R2.1)` ×4,
`(R2.1)→R2.2` ×4, `(R1.1)→R1.2` ×3 (combustion-data Hess), `(S1.3)→R3.4` ×3
(complex-ion colour), `(R1.4)→R3.2` ×2.

Old → new code counts (records carrying each code; new is multi-code so sums differ):

| S1.1 | S1.2 | S1.3 | S1.4 | S1.5 | S2.1 | S2.2 | S2.3 | S2.4 | S3.1 | S3.2 |
|---|---|---|---|---|---|---|---|---|---|---|
| 0→6 | 10→11 | 21→29 | 22→19 | 10→12 | 12→14 | 16→38 | 7→8 | 3→8 | 9→27 | 22→61 |

| R1.1 | R1.2 | R1.3 | R1.4 | R2.1 | R2.2 | R2.3 | R3.1 | R3.2 | R3.3 | R3.4 |
|---|---|---|---|---|---|---|---|---|---|---|
| 26→28 | 1→13 | 6→7 | 8→8 | 24→57 | 24→41 | 21→28 | 30→33 | 44→54 | 9→26 | 1→10 |

Empty codes: 121 old → 9 new.

## HL-only-on-SL

Old: exactly **1** record — `CHEM-SL-2025-05-TZ1-P1A-Q27` carried `R1.4` (entropy
keyword fired on a reactivity-series redox question). Corrected to `R3.2` in the
corrections file. New HL-only-on-SL: **0** (append-time gate enforces it).

## Residue

Undecidable (`confidence=low`, `new_codes=[]`) — 9 records. 8 had old `[]` (no
correction row emitted); 1 (`CHEM-SL-2025-11-TZ3-P1B-Q03`, recrystallisation) had
old `R2.1` and is emitted as a removal:

- `CHEM-HL-2025-05-TZ1-P1A-Q12`, `CHEM-SL-2025-05-TZ1-P1A-Q12` — TLC Rf, spots only in chromatogram
- `CHEM-HL-2025-11-TZ1-P1A-Q01`, `CHEM-SL-2025-11-TZ1-P1A-Q01` — separation-methods practical MCQ, no tree topic
- `CHEM-HL-2025-11-TZ1-P1A-Q20`, `CHEM-SL-2025-11-TZ1-P1A-Q16` — energy-profile diagram, R1.1 vs R2.2 undecidable from text
- `CHEM-HL-2026-05-TZ3-P1A-Q08`, `CHEM-SL-2026-05-TZ3-P1A-Q08` — TLC Rf/polarity, spots only in diagram
- `CHEM-SL-2025-11-TZ3-P1B-Q03` — recrystallisation practical, no tree topic

Plus 22 low-confidence *coded* records (weak tree fit, mostly 1B practicals —
colorimetry, chromatography, separation, solution-prep investigations — and the
carbon-allotrope pair `…TZ1-P1A-Q08` HL/SL at S2.2). Full list is derivable:
`python3 pipeline/retag-chem/batch_stems.py stats` → `undecidable_low_empty`;
low-coded ids are those with `confidence=low` in `judged.jsonl`.
Also out-of-scope residue: the 50 English-stem records purged by URL tag (above).

## Self-check (10%)

Deterministic sample (`random.Random(20261209)`, as review lane): 45/447 records
(34 MCQ + 11 structured). First-pass verdicts hidden; stems re-judged blind into
`selfcheck_judged.jsonl`; exact code-set agreement **45/45 (100%)**, 0 disagreements.
Caveat: same judge both passes and sample is MCQ-heavy; treat as a consistency
check, not independent verification. Structured multi-code calls are the risk area.

## Commands (all exit 0 unless noted)

```
cp data/mapping/sciences/questions.jsonl pipeline/retag-chem/questions_snapshot_at_start.jsonl
sha256sum pipeline/retag-chem/questions_snapshot_at_start.jsonl data/mapping/sciences/questions.jsonl
python3 pipeline/retag-chem/batch_stems.py status
python3 pipeline/retag-chem/batch_stems.py batch --size 40        # repeat; judged ids skipped (resumable)
python3 pipeline/retag-chem/batch_stems.py append --file pipeline/retag-chem/chunkNN.jsonl   # x16
python3 pipeline/retag-chem/batch_stems.py export                  # -> chem_topic_corrections.jsonl (229)
python3 pipeline/retag-chem/batch_stems.py selfcheck > pipeline/retag-chem/selfcheck_stems.txt
python3 pipeline/retag-chem/batch_stems.py append --file pipeline/retag-chem/selfcheck_chunk.jsonl --out pipeline/retag-chem/selfcheck_judged.jsonl
python3 pipeline/retag-chem/batch_stems.py selfcheck-compare       # 45/45 exact-set agreement
python3 pipeline/retag-chem/batch_stems.py stats                   # -> stats.json (counts above)
```

Append validation (rejects whole chunk on error): id must be in English-stem Chem
scope, ≤3 distinct codes from the S/R tree, no R1.4 on SL, confidence ∈
{high,med,low}, rationale ≤15 words. Export validation re-run ad hoc: 229 rows,
unique ids, exact 5 keys, `old_codes` matches live file, codes in tree, max
rationale 14 words, no SL+R1.4 — all pass. `questions.jsonl` was never written
by this lane (sha unchanged after the concurrent purge).

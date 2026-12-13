# Maths AA/AI + CS + Economics — topic titles & unmapped fix

Scripts: `pipeline/topicfix/maths-cs-eco/build_titles.py`, `map_unmapped.py`
Outputs: `data/topicfix/maths-cs-eco_titles.json`, `data/topicfix/maths-cs-eco_corrections.jsonl` (430 rows: `{id, subject, topic_codes, confidence, basis, stem_sig}`)
Read-only inputs: `data/master/questions.jsonl`, `syllabus-map/maths-sciences-cs.md`, `syllabus-map/eco-bm-psych.md`. Nothing in master/site/deploy modified.

## Counts before → after

| Subject | n | Unmapped before | Corrected | Unmapped after | Confidence high/med/low |
|---|---|---|---|---|---|
| Mathematics AA | 1691 | 40 | 40 | **0** | 17 / 23 / 0 |
| Mathematics AI | 1658 | 29 | 29 | **0** | 5 / 23 / 1 |
| Computer Science | 283 | 283 | 283 | **0** | 254 / 20 / 9 |
| Economics | 1393 | 78 | 78 | **0** | 32 / 38 / 8 |

## Titles (100% coverage, zero "Topic X" fallbacks)

`maths-cs-eco_titles.json` covers every code used in master ∪ corrections: AA 92 codes, AI 88, CS 28, Eco 31 (all of 1.1, 1.2, 2.1–2.12, 3.1–3.7, 4.1–4.10).

- **Maths AA/AI**: per-code subtopic titles (SL/AHL prefixed), replacing the repeated unit titles. Source per code is cleaned Pestle `subtopics_verbatim` slug titles (record-verbatim; majority slug per code is unanimous in master), cross-checked against syllabus-map shorthand, e.g. SL 1.1 "Operations with numbers in standard form", AHL 5.17 volumes of revolution, AI AHL 4.17 Poisson, AHL 4.19 Markov chains. Codes with no slug got map/stem-inferred titles (flagged `source` in JSON): AA AHL 3.15 (lines intersection/distance, from coded stems), AHL 4.13 Bayes (map), SL 4.10 (bivariate regression/prediction, always co-coded SL 4.4 in master); AI AHL 1.9 (ln laws/modelling), AHL 1.10 (complex polar powers), SL 5.11 (definite integrals/area). Unit-only codes (`SL 1`, `AHL 2`, …) carry unit titles.
- **CS — code-scheme decision: keep OLD cs-2012 codes as primary** (`1.1`–`7.1` core, `A.1`–`D.4` options). Records are era `cs-2012` and 254/283 carry these codes verbatim in `source.subtopics_verbatim`; syllabus-map era rule forbids bulk-ingesting old-era rows into live trees. Each title carries a `cs2027` field = approximate 2027-tree home (A1..B4) for browsing only, not the assigned code.
- **Eco gaps filled** (were site fallback "Topic X"): **2.6 = Price elasticity of supply**, **2.9 = Public goods**, **2.10 = Asymmetric information**. Verified, not guessed: `taxonomy.py` ECO patterns (2.6 PES; 2.9 public goods/free-rider; 2.10 asymmetric information/adverse selection/moral hazard) and coded stems in master (2.10: 10/10 contain "asymmetric"; 2.9: 14/14 contain "public good"; 2.6 stems ask PES determinants). HL-only set 2.4/2.10/2.11/2.12 per map errata. Note: guide headings for 2.8–2.10 are the market-failure series; short forms kept to match existing site title style.

## Unmapped mapping method

- **CS (283)**: 254 from verbatim Pestle slugs (all slug codes, cap 3, high). Remaining 29 (18 Paper-3 case-study stubs + 11 Paper-1, no slug) via keyword rules over stem+parts — P3 parts carry the real sub-questions (genetic algorithms → B.1, P2P/blockchain → C.3, sorting → 4.2, trace tables → 4.3, storage/XOR → 2.1, networks → 3.1 …). 9 low-confidence, all P3 case-study records.
- **Maths (69)**: ordered keyword rules over stem+parts per subject (patterns validated against how mapped records with the same phrases are coded, e.g. discriminant → SL 2.7, solid of revolution → AHL 5.17, box-and-whisker → SL 4.2). A strict token-NN fallback exists in the script but fired 0 times in the final run. 1 low-confidence (AI number-sets table → SL 1.1 best-fit).
- **Eco (78)**: existing `pipeline/eco-bm-psych/taxonomy.py` `tag_eco()` over stem+parts (64), plus a small supplement for firm-theory stems taxonomy misses (diminishing returns/product curves, TC/VC cost figures → 2.11; 14). Pestle records carry pre-2022 guide slugs, translated to 2022 codes by slug content via an explicit crosswalk in the script (never numeric identity).

## Spot-checks (9)

1. `PRED-RDA-MATHSAA-HL-M26-P2-Q08` → AHL 5.17 [high] — "curve y=3ln(x−1) rotated about y-axis, find volume" = volume of revolution. ✓
2. `PESTLE-MAA-19M.1.SL.TZ2.T_7` → SL 2.10 [med] — garden width/perimeter linear equation, solve for x. ✓
3. `PRED-RDA-MATHSAI-SL-SET2-P1-Q08` → SL 4.2 [high] — parts ask for two box-and-whisker diagrams. ✓
4. `PESTLE-CS-17N.2.SL.TZ0.1` → A.1, A.2, A.3 [high, slug] — database transaction/durability/data dictionary. ✓
5. `PESTLE-CS-21N.1.SL.TZ0.6` → 4.2 [med] — "how data is sorted by selection sort, bubble vs selection". ✓
6. `PESTLE-CS-21N.3.HL.TZ0.1` → B.1 [med] — P3 genetic-algorithms case parts (characteristics, elitism). Plausible; P3 has no verbatim slug. ~
7. `PESTLE-ECO-16N.1.SL.TZ0.1` → 1.1 [high, taxonomy] — PPC diagram, why choices must be made. ✓
8. `ECON-HL-2019-05-TZ1-P1-Q1a` → 2.11 [med, supplement] — "law of diminishing returns and firm's short-run cost curves" (taxonomy returned empty). ✓
9. `ECON-HL-2018-05-TZ0-P3-Q1k` → 2.11 [med, taxonomy] — World Cup stadium fixed cost/ticket revenue P3 quant stem. ✓

## Validation (run, all pass)

```
python3 pipeline/topicfix/maths-cs-eco/build_titles.py    # AA 92/92, AI 88/88, Eco 31/31 codes titled; 0 Topic-X fallbacks
python3 pipeline/topicfix/maths-cs-eco/map_unmapped.py    # 430 rows; unmapped after = 0 for all 4 subjects
# inline checker: ids unique; schema keys exact; every corrected id was unmapped in master and subject matches;
# every code in master ∪ corrections has a title; no title matches ^Topic [\d.]+$  -> ALL PASS
```

Residual risk (honest): low-confidence rows are guesses-by-keyword, flagged in `confidence` — CS P3 medicine/dispatch case studies (9 low), Eco 8 low, Maths AI number-sets (1 low). Slugless maths titles (6 codes) are stem/map-inferred as documented in JSON `source` fields.

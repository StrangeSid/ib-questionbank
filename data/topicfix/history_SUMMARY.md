# History topic mapping — summary

Lane: `pipeline/topicfix/history/map_history.py` (read-only on master).
Outputs: `history_corrections.jsonl` (2010 rows: `{id, topic_codes, confidence, basis, stem_sig}`),
`history_titles.json` (98 codes). Taxonomy: `syllabus-map/history.md`.
No master/site/deploy files modified.

## Guide source: FOUND

IB History guide, first examinations 2017 (`OCC_d_3_histx_gui_1501_1_e.pdf`, official OCC PDF).
Local catalog (`~/ib-resource-scraping/store/index.sqlite` fts) lists the History guide folder
on pirateib mirrors, but its index page is Cloudflare-blocked (403); the identical official PDF
was retrieved via a school mirror (peda.net), text-extracted, and its canonical topic/section
titles cross-checked against the literal `Topic N:` / `Section N:` headers in question stems.

## Census (before)

- 2012 History records, **0% mapped**: every record `topic_codes: []`, one site topic "Unmapped".
- Papers: P1 = 163 (`1`: 151 modern + `1S1A/1S2A/1S3A`: 12 legacy 2016-11), P2 = 316,
  P3 = 1533 (`3OP1` 357, `3OP2` 384, `3OP3` 384, `3OP4` 360, legacy `3OP2A` 24 + `3OP5A` 24).
- All records alt-source (Mortar & Pestle QB), `era: null`; no `prov` field — paper/q_no/stem only.
- Headers embedded in stems from 2019-05: P2 `Topic N:` (178 records), P3 `Section N:` (863),
  P1 `Case study N: <title>` (47). Unheaded records are pre-2019-05 papers.

## Key structural findings (validated before use)

1. **Paper 2**: `topic = ceil(q_no/2)` — header agrees on **178/178** headed records.
2. **Paper 3 (OP1–OP4)**: `section = ceil(q_no/2)` (q1–36) — header agrees on **863/863**.
3. **Paper 1**: 4-question blocks are case studies; header's prescribed subject always equals
   block index (**47/47**). Case within subject identified by block-pooled stem keywords.
4. **2016-11 legacy formats** (previous guide): P2 = 30q in five 6-question topic blocks;
   `3OP2/3OP3` = 24q in previous-guide 12-topic lists (do NOT use ceil(q/2)→modern sections);
   `3OP2A` = all-Africa paper; `3OP5A` = Europe+Middle East paper; `1S1A/2A/3A` = P1 sections.

## Coverage (after): 2010/2012 = 99.9%

| Paper code | Before | After |
|---|---|---|
| `1` (P1 modern) | 0/151 | **151/151** (10 case-study codes) |
| `1S1A/1S2A/1S3A` (P1 legacy) | 0/12 | **12/12** (3 legacy codes) |
| `2` (P2) | 0/316 | **316/316** (12 topics) |
| `3OP1` Africa & Middle East | 0/357 | **357/357** (18 sections) |
| `3OP2` Americas | 0/384 | **384/384** |
| `3OP3` Asia & Oceania | 0/384 | **384/384** |
| `3OP4` Europe | 0/360 | **360/360** |
| `3OP2A` (legacy Africa) | 0/24 | **24/24** → `p3.op1.*` by keywords |
| `3OP5A` (legacy Europe/ME) | 0/24 | **22/24** → `p3.op4.*`/`p3.op1.*` by keywords |

By basis: p3-header 863 · p3-qno-position 574 · p2-header 178 · p2-qno-position 108 ·
p1-header 47 · p1-block-keywords 104 · legacy phrase/block 118 · p1-legacy-paper-code 12.
Confidence: high 1782, med 228 (all block/legacy assignments). 98 distinct codes used,
titles cover 100% of used codes, no title equals its code.

### Topic counts by paper (top level)

- P1: military-leaders 34 · conquest-and-its-impact 29 · move-to-global-war 30 ·
  rights-and-protest 36 · conflict-and-intervention 22 · legacy 12 (4/4/4)
- P2: t01–t12 = 23–30 each (316 total)
- P3 OP1–OP4: 18 sections × ~20 each per option (1485 modern records)

## Unmapped (2, deliberate)

| id | stem | reason |
|---|---|---|
| `PESTLE-HIS-16N.3OP5A.HL.TZ0.23` | "one country of the region… changing social structure over ~fifty years" | Region (Middle East) inferable from paper, period unspecified → `p3.op1.s13` vs `s17` undecidable |
| `PESTLE-HIS-16N.3OP5A.HL.TZ0.24` | "one country of the region… causes of urbanization over ~fifty years" | same |

Precision guard: no generic stem was force-tagged; every assignment traces to a header,
a position rule validated at 100% on headed records, a paper code, or a distinctive-phrase rule.

## Hard cases (assigned med confidence, flagged)

- `3OP5A` q5 Greek War of Independence → singleton legacy code `p3.legacy.greek-war-of-independence`
  (no modern section covers it).
- 2016 `3OP3` q22 "Taiwan's economic success" → `p3.op3.s15` (Cold War Asia; `s18` arguable).
- 2016 `3OP3` q18 multi-country political development list → `p3.op3.s18`.
- 2016 `3OP2` q4 Canadian Confederation → `p3.op2.s07` (nation-building; `s09` arguable).
- 2016 P2 q22 "end of Soviet control in Central/Eastern Europe" → `p2.t08` by 6-question block
  position (`t12` arguable; block semantics + keyword check recorded in basis).
- P1 case-study choice within prescribed subject rests on block-pooled keywords (subject itself
  is positional, header-validated 47/47).

## Validation performed

- Header-vs-position agreement asserted in script: P2 178/178, P3 863/863, P1 block 47/47 (0 mismatches).
- Script spot-check sample (12 deterministic): all read correct vs stem
  (e.g. `21M.3OP2 q18` Jim Crow → `p3.op2.s09`; `19M.3OP3 q29` Vietnam War ideology → `p3.op3.s15`;
  `18N.3OP4 q19` Reform Acts → `p3.op4.s10`; `22M.3OP1 q13` Atlantic slave trade → `p3.op1.s07`).
- Independent positional audit: one record per section from unheaded sessions
  (`3OP1` 2018-05, `3OP4` 2018-11, `3OP3` 2017-11; 54 records) — assigned section matches stem content in all 54.
- Full P1 block audit printed by script (47 blocks, one code per block, no mixed blocks).
- Output checks: 2010 unique ids, schema keys exact, titles ⊇ used codes exactly (98), no title == code.

## Skips / notes for merge lane

- Apply corrections by `id`; 2 records intentionally absent (listed above).
- Site chunk generation will now produce ~98 History topics; legacy codes
  (`p1.legacy.*` ×3, `p3.legacy.greek-war-of-independence`) are labelled "(legacy 2016)" in titles.
- 2016-11 records keep `era: null` in master; if an era filter is later added, treat 2016-11
  legacy-format papers (102 records) as previous-guide era per `syllabus-map/history.md`.

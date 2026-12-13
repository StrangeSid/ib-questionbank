# Design Technology / Digital Society / Sports (SEHS) — Syllabus & Past-Paper Map (Dec 2026)

Condensed. Full evidence, tagging rules, coverage and spot-checks:
`data/topicfix/dt-ds-sports_SUMMARY.md`; machine-readable trees:
`data/topicfix/dt-ds-sports_titles.json` (`titles[subject][code]`);
per-question tags: `data/topicfix/dt-ds-sports_corrections.jsonl`.
Guide structures verified Dec 2026: local catalog
`~/ib-resource-scraping/store/index.sqlite` (fts) lists each guide under
`IB SUBJECT GUIDES/…` (3 mirror rows/subject) but the mirrors are
Cloudflare-403; content verified from IBO guide PDFs (ibo.org) instead.

## Era rule (all three) — read first

**No master row for these subjects belongs to the current guide.**
Key every correction by `(era, session)`: DT ≤2022-05 → `dt-2016`,
DS ≤2022-05 → `itgs-2012`, SEHS ≤2022-05 → `sehs-2018`. Current trees
below are for future ingest only. Code strings are era-safe (DT `1`–`10`
vs `A1.1`…; SEHS `1.1` vs `A.1.1`; DS 2024 codes carry a `DS24-` prefix
because e.g. 2024 `3.1` Data ≠ ITGS `3.1` Hardware).

## Design Technology — dt-2016 in master · dt-2027 current

- **dt-2016** (first assessment 2016; master 2017-11…2022-05, 320 rows:
  P1 MCQ 264, P2 41, P3 HL case 15; SL 179/HL 141). Core (SL+HL):
  `1` Human factors & ergonomics · `2` Resource management & sustainable
  production · `3` Modelling · `4` Raw material to final product ·
  `5` Innovation & design · `6` Classic design (practical/psychological
  function lives here, 6.2). HL-only: `7` User-centred design ·
  `8` Sustainability · `9` Innovation & markets · `10` Commercial
  production. Tagging is topic-level; SL rows restricted to 1–6.
- **dt-2027** (first assessment 2027; zero master rows): matrix
  A Design in theory / B Design in practice / C Design in context ×
  1 People / 2 Process / 3 Product / 4 Production → `A1.1` Ergonomics …
  `C4.1` Design for manufacture strategies (24 codes in titles, HL-only
  flagged). Old P3 (HL case study) is removed in 2027 (P1 MCQ + P2 only).

## Digital Society — itgs-2012 in master · ds-2024 current

- **itgs-2012** (first examinations 2012; master 2017-11…2022-05, 60
  rows: P1 53, P2 3, P3 HL case 4; SL 39/HL 21). The subject string
  "Digital Society" is the master rename; these are ITGS papers.
  Strand 1 Social & ethical: `1.1` Reliability/integrity … `1.12` Digital
  citizenship (incl. `1.6` digital divide, `1.7` surveillance).
  Strand 2 Application: `2.1` Business & employment, `2.2` Education,
  `2.3` Environment, `2.4` Health, `2.5` Home & leisure,
  `2.6` Politics & government. Strand 3 IT systems: `3.1` Hardware …
  `3.9` Intro project management; HL `3.10` IT systems in organizations,
  `3.11` Robotics/AI/expert systems, `3.12` annual case study.
  P1 integrates all strands → up to 1 code/strand (max 3).
- **ds-2024** (first assessment 2024, teaching from 2022; zero master
  rows): `1.1` What is digital society? · Concepts `2.1` Change …
  `2.7` Values & ethics · Content `3.1` Data, `3.2` Algorithms,
  `3.3` Computers, `3.4` Networks & the internet, `3.5` Media,
  `3.6` AI, `3.7` Robots & autonomous technologies · Contexts `4.1`
  Cultural … `4.7` Social · HL extension `5.1`–`5.3` (all coded
  `DS24-x.x` in titles).

## Sports, Exercise & Health Science — sehs-2018 in master · sehs-2026 current

- **sehs-2018** (guide first assessment 2018, SL core from 2014; master
  2016-05…2022-05, 489 rows: P1 314, P2 70, P3 105). Core: `1.1` Skeletal
  system, `1.2` Muscular system · `2.1` Ventilatory, `2.2` Cardiovascular
  · `3.1` Nutrition, `3.2` Carbohydrate & fat metabolism, `3.3` Energy
  systems · `4.1` Neuromuscular function, `4.2` Joint & movement type,
  `4.3` Biomechanics fundamentals · `5.1` Skill characteristics/
  classification, `5.2` Information processing, `5.3` Skill learning ·
  `6.1` Statistical analysis, `6.2` Study design, `6.3` Components of
  fitness, `6.4` Training programme design. HL options (Paper 3):
  `A.1`–`A.5` Optimizing physiological performance, `B.1`–`B.6`
  Psychology of sports, `C.1`–`C.9` Physical activity & health,
  `D.1`–`D.7` Nutrition for sports/exercise/health.
  ⚠ Master labels all P3 rows SL — content is the HL options paper;
  tag by content (options), not by the course field.
- **sehs-2026** (first assessment 2026; zero master rows): A Exercise
  physiology & nutrition (`A.1.1` Inter-system communication …
  `A.3.3` Fatigue & recovery HL) · B Biomechanics (`B.1.1` … `B.3.2`
  Injury interventions) · C Sports psychology & motor learning
  (`C.1.1` Personality … `C.5.2` Imagery). Options removed (28 codes).

## Gaps

- 2 SEHS rows honestly unmapped: image-only stems
  (`19N.1.SL.TZ0.27`, `21N.1.SL.TZ0.17`) — no text to tag from.
- DS HL P3 rows (4) carry pre-release boilerplate only; content lives in
  the separate case-study artifact → `3.12` by field rule, low confidence.
- Current-era papers (DS 2024+, SEHS 2026+, DT 2027+) absent from master
  for these subjects — trees seeded in titles, awaiting ingest.
- Nov 2026 papers absent (unreleased at snapshot), as elsewhere.

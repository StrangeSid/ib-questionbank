# Maths / Sciences / CS — Syllabus & Past-Paper Map (Dec 2026)

Condensed from explorer lane report (full text in session archive). Access note:
official `*.ibo.org` PDFs Cloudflare-blocked direct + via yap passthrough;
contents from complete mirrors/indexed official text. See Appendix.

## Corrections to initial assumptions
1. **2025 sciences: NO Paper 3, NO options** (Bio/Chem/Phys) — old options absorbed/dropped.
2. Only **Physics is A–E**. Biology = themes A–D × levels 1–4. Chemistry = Structure 1–3 / Reactivity 1–3.
3. **CS Paper 3 gone from 2027**; case study → Paper 1; options removed; databases+OOP now core.
4. **2028 minor revision** to 2025 sciences (same trees/papers; statements + data booklets). Bio official; Phys secondary; Chem unverified.
5. **Maths AA/AI 2021 live through Nov 2028**; successor May 2029 — do not map yet.

## Era map
Era rule: key every question `(syllabus_era, session)` — `maths-2021`, `sci-2025` (incl. 2028 maintenance), `sci-2016`, `cs-2027`, `cs-2012`. Never bulk-ingest old-era rows into live trees.

| Subject | Live syllabus Dec 2026 | Current-syllabus sessions | Old (era-filter only) |
|---|---|---|---|
| Maths AA/AI | First assessment 2021 (…–Nov 2028; successor May 2029) | May 2021→May 2026 | Pre-2021 SL/HL, Math Studies, Further = different courses, reject |
| Biology | First assess. 2025; 2028-updated guide for May-2028 cohort | May 2025, Nov 2025, May 2026 | ≤Nov 2024 Topics 1–11 + Options A–D, old P3 |
| Chemistry | First assess. 2025 (2028 maintenance unverified) | same | ≤Nov 2024 core 1–11, HL 12–21, Options A–E, old P3 |
| Physics | First assess. 2025; minor 2028 revision | same | ≤Nov 2024 Topics 1–12 + Options, old P3 |
| Computer Science | **First assessment 2027** | **None yet** (specimen only; first papers May 2027) | ≤Nov 2026 Topics 1–4, HL 5–7, case study = old P3, Options A–D |

Corroborated by IB Questionbank labels: Bio/Chem/Phys first 2025 / last 2024; CS last 2026 / first 2027.

## Local catalog audit (read-only, local index)
Method: `a local resource index (SQLite, not included in this repo)` fts rows, rtype∈{paper,markscheme,specimen}. **Rows ≠ deduped files** (same exam × xtreme/brilliantlearning/tfm, TZ variants). Dedup by `(session,subject,level,paper,TZ)`.

| Subject | Current-era rows | Old/other |
|---|---|---|
| Maths AA | ≥2021: 379 paper (HL219 SL160) / 220 ms | 3 unknown-year |
| Maths AI | ≥2021: 309 paper (HL175 SL134) / 202 ms | 3 unknown-year |
| Biology | ≥2025: 163 paper / 109 ms | ≤2024: 677 / 374 |
| Chemistry | ≥2025: 175 paper / 114 ms | ≤2024: 595 / 368 |
| Physics | ≥2025: 177 paper / 101 ms | ≤2024: 524 / 341 |
| Comp. Science | 2027: **0 real papers**, 1 specimen | ≤2026: 346 / 193 |

Booklets: Phys 33 rows, Chem 23, Bio 1 (pre-2028), CS 12 (obsolete), Maths AA/AI 15 each.
Gaps: Nov 2026 missing lane-wide; ~12 MYP rows leak in 2025/26 sciences (filter SL/HL); local blobs near-empty — ingestion must download.

## Mathematics AA & AI (2021)
Papers: P1 SL 90m/80mk 40% (AA no-tech A+B; AI GDC short-response) · HL 120m/110mk 30% | P2 same shape, tech required | P3 HL only 60m/55mk 20% (2 extended) | IA 20mk 20%.
Codes: Topics 1–5, `SL x.y` core + `AHL x.y` HL-only. T1.1–1.5 common AA+AI. Some SL/HL Qs shared — dedup by text.

**AA:** 1 Number&Algebra (1.1 std form, 1.2 arith series, 1.3 geom series, 1.4 financial, 1.5 exp laws ℤ, 1.6 proof, 1.7 exp ℚ/logs, 1.8 infinite geom, 1.9 binomial; AHL 1.10 counting, 1.11 partial fractions, 1.12–14 complex, 1.15 induction, 1.16 systems) · 2 Functions (2.1 lines … 2.11 transformations; AHL 2.12 polynomials–2.16 |f|) · 3 Geom&Trig (3.1 3D distance … 3.8 trig eqs; AHL 3.9–3.18 trig extensions + vectors/planes) · 4 Stats&Prob (4.1 data … 4.12 z-scores; AHL 4.13 Bayes, 4.14 Var) · 5 Calculus (5.1 limits … 5.11 definite/area; AHL 5.12 continuity … 5.19 Maclaurin).

**AI differs:** T1 approximation/amortisation/tech-solving instead of proof/ℚ-exp; AHL matrices+eigenvalues. T2 modelling-centred; transformations/composite → AHL. T3 perp bisectors, **Voronoi**; radians/unit-circle → AHL; AHL matrix transforms, vector kinematics, **graph theory**. T4 Spearman, hypothesis formulation; AHL much larger (regression, CI, **Poisson**, tests, **Markov**). T5 contextual optimisation, trapezoidal rule; trig/exp derivs → AHL; AHL ODE modelling/slope fields/Euler/phase portraits.

2029 successor (planning only): content reduced, nothing added; marks SL 75/75, HL 100/100+P3 50.
Splitting: medium-high — notation/layout extraction, GDC graphs, method marks, long chains; keep whole-part MS.

## Biology SL/HL (2025; 2028-updated)
Papers: P1 SL 55mk (1A 30 MCQ + 1B 4 data Qs/25) / HL 75mk (40 MCQ + 35) · P2 SL 50mk (A 34 + B extended 16, 1-of-2) / HL 80mk (48 + 32, 2-of-3) · IA 20%.
2028: data booklet in P1+P2; ~20 statements draw→recognise; same themes/papers.
Tree (†HL-only): **A Unity&diversity:** A1.1 Water, A1.2 Nucleic acids, A2.1 Origins of cells, A2.2 Cell structure, A2.3 Viruses†, A3.1 Diversity, A3.2 Classification†, A4.1 Evolution, A4.2 Conservation · **B Form&function:** B1.1 Carbs&lipids, B1.2 Proteins, B2.1 Membranes, B2.2 Organelles, B2.3 Specialisation, B3.1 Gas exchange, B3.2 Transport, B3.3 Muscle†, B4.1 Adaptation, B4.2 Niches · **C Interaction:** C1.1 Enzymes, C1.2 Respiration, C1.3 Photosynthesis, C2.1 Chem signalling†, C2.2 Neural, C3.1 Body systems, C3.2 Defence, C4.1 Populations, C4.2 Energy&matter · **D Continuity&change:** D1.1 DNA replication, D1.2 Protein synthesis, D1.3 Mutation/editing, D2.1 Division, D2.2 Gene expression†, D2.3 Water potential, D3.1 Reproduction, D3.2 Inheritance, D3.3 Homeostasis, D4.1 Natural selection, D4.2 Stability, D4.3 Climate.
Splitting: P1A low-med; P1B/P2 high (shared-stem data, Sec-B choice) — ingest stems whole.

## Chemistry SL/HL (2025)
Papers: P1 SL 55mk / HL 75mk (1A MCQ + 1B data) · P2 SL 50mk / HL 90mk · IA 20%. Data booklet all papers (link version per era).
Tree: **S1 Particulate:** 1.1 particulate, 1.2 nuclear atom, 1.3 e- configs, 1.4 mole, 1.5 ideal gases · **S2 Bonding:** 2.1 ionic, 2.2 covalent, 2.3 metallic, 2.4 models→materials · **S3 Classification:** 3.1 periodic, 3.2 functional groups/organic (IR/MS/NMR) · **R1 Drivers:** 1.1 enthalpy, 1.2 cycles, 1.3 fuels, 1.4 entropy (HL-only topic) · **R2 Amount/rate/extent:** 2.1 stoichiometry, 2.2 kinetics, 2.3 equilibrium · **R3 Mechanisms:** 3.1 proton transfer, 3.2 electron transfer, 3.3 electron sharing, 3.4 electron-pair sharing. AHL inside most topics.
Splitting: high — structures/spectra diagrams, booklet-chained calculations; ERs stay whole.

## Physics SL/HL (2025; minor 2028)
Papers: P1 SL 45mk (1A 25 MCQ + 1B 20) / HL 60mk (40 + 20) · P2 SL 50mk / HL 90mk · IA 20%. Data booklet all papers.
Tree (• core, •• +AHL, ••• HL-only): **A Space/time/motion:** A.1 Kinematics•, A.2 Forces&momentum•, A.3 Work/energy/power•, A.4 Rigid body•••, A.5 Relativity••• · **B Particulate:** B.1 Thermal•, B.2 Greenhouse•, B.3 Gas laws•, B.4 Thermo•••, B.5 Circuits• · **C Waves:** C.1 SHM••, C.2 Wave model•, C.3 Phenomena••, C.4 Standing waves•, C.5 Doppler•• · **D Fields:** D.1 Gravitational••, D.2 E/M fields••, D.3 Motion in fields•, D.4 Induction••• · **E Nuclear/quantum:** E.1 Atom••, E.2 Quantum•••, E.3 Decay••, E.4 Fission•, E.5 Fusion&stars•.
Splitting: high — derived graphs, field/circuit diagrams in MCQ, booklet-dependent data sets.

## Computer Science SL/HL (2027)
Papers: P1 (Theme A ER + case-study SR): SL 75m/50mk 35%, HL 120m/80mk 40% · P2 (Theme B ER, **Java & Python parallel versions**, 1 no-code Q): SL 50mk, HL 80mk · IA 30mk (SL 30% / HL 20%).
Case study published ~12mo before May session — ingest as per-session linked asset.
Tree (†HL-only): **A Concepts:** A1 Fundamentals (1.1 hardware, 1.2 data rep/logic, 1.3 OS/control, 1.4 translation†), A2 Networks (2.1–2.4), A3 Databases (3.1–3.3, 3.4 alt-DB†), A4 ML (4.1, 4.2†, 4.3†, 4.4 ethics) · **B Computational thinking:** B1.1 approaches, B2 Programming (2.1–2.5), B3 OOP (3.1, 3.2†), B4 ADT† (whole topic HL-only).
Splitting: medium (code verbatim; Java/Python = parallel, not dupes); case-study dependency = high.

## Priority order
1. **Maths AA+AI 2021→** — largest live corpus, stable to 2028. P1→P2→HL P3.
2. **Sciences 2025+ P1A MCQ** — scarcest current content, cleanest split.
3. **Sciences P1B→P2** — stem-context model.
4. **CS 2027 specimen-first** — seed trees now; bulk-ingest from May 2027.
5. Old-era backfill last, behind era filters; pre-2021 maths never.

## Unverified
- Chemistry 2028 guide relabelling UNVERIFIED (only data-booklet v1.2 signal; official PDF CF-blocked).
- Physics 2028 revision secondary-only. Biology 2028 official; "same 549 understandings" unverified.
- Counts classifier-dependent, upper bounds pre-dedup.

## Appendix — yap access notes
Proxy `http://127.0.0.1:9999` in `~/Documents/proj/yetanotherproxy` (daemon running; SOCKS 1080 unusable for curl). `ibo.org` ∉ `config/yapped.txt` → passthrough → same Cloudflare 403. Owner action: add `ibo.org` suffix to yapped.txt + restart daemon, then retry via 9999.

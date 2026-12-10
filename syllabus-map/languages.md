# Languages — Syllabus & Past-Paper Map (Dec 2026)

Condensed from explorer lane report (full text in session archive). Local catalog only
(`a local resource index (SQLite, not included in this repo)`, 66,137 remote_files rows). Counts = catalog
rows (files with real extension, folder rows + MYP excluded), **not deduped files**.

## Existence (official IB subject list)
- English A: Literature SL/HL ✓, English A: Language & Literature SL/HL ✓ (user "English" — both mapped; Lang&Lit recommended first, §Priority)
- French/German/Spanish B SL/HL ✓, ab initio SL ✓
- Hindi B SL/HL ✓ · Hindi A: Literature SL/HL ✓ (exists) · Hindi A Lang&Lit ✗ · **Hindi ab initio ✗ (does not exist)**
- Out of scope but in catalog: English B/ab initio, French/German/Spanish A — must exclude at ingest.

## Eras (key every question `era=`)
| Course | CURRENT | Previous/Old |
|---|---|---|
| English A | **2026 guide** (first assessment May 2026; P2 30→25 marks, criteria split; only May 2026 sat yet) | 2021 guide: May 2021–Nov 2025 (format-identical except P2 marks; M21–N22 Paper 2 removed, COVID) · 2013 guide May 2013–Nov 2020 (P2 = 6 questions, written-tasks coursework) · pre-2013 A1=Lit / A2=Lang&Lit |
| Language B / ab initio | **2020 guide: Nov 2020 → Nov 2028** (May 2020 cancelled; listening removed M21/N21 only, restored May 2022; 2029 successor = same model) | 2013 guide May 2013–Nov 2019: **Paper numbers reversed** (P1=receptive, P2=writing; + written assignment; B = 3 core + 2 options) · pre-2013 low priority |

## Paper structure (current)
**Language B:** P1 productive writing 30mk/25% (SL 250–400 words, HL 450–600, 1 of 3 tasks) · P2 receptive 65mk/50% (listening 25mk/3 passages + reading 40mk/3 texts) · IA 25%. **No P3.**
**ab initio (SL only):** P1 two tasks (personal + professional/mass-media, 70–150 words each, 15mk ea) · P2 same receptive shape · IA 25%.
**English A:** P1 guided analysis unseen (SL 20mk answer 1 of 2 passages; HL 40mk answer both) · P2 comparative essay on 2 studied works (30mk→25 in 2026; 1 of 4 questions, identical Lit/Lang&Lit) · HL essay coursework (HL only) · individual oral IA. **No P3.**

## Tagging scheme (faceted — numeric dot scheme breaks here)
```
fr.b.sl.p2.lis.C.03        # French B SL P2 listening, Theme C, passage-set 3
fr.ab.sl.p1.wrt.A2.taskB   # French ab initio P1 writing, prescribed topic A2
en.all.hl.p1.tt-blog.01    # English Lang&Lit HL P1, text type blog
en.alit.sl.p2.q2           # Literature SL P2 question 2 (whole-essay tag)
hi.b.hl.p2.read.E          # Hindi B HL P2 reading, Theme E
```
Side facets: `era=`, `session=`, `tz=`, `adapted=covid-reading-only` (B/ab M21/N21).
- B/ab themes: **A** Identities · **B** Experiences · **C** Human ingenuity · **D** Social organization · **E** Sharing the planet. B topics indicative (tag + allow unclassified; P2 passage themes inferred → store confidence). ab initio topics **prescribed** (4/theme; tag strictly).
- English: P1 tag per passage (Lit = form: fiction/drama/poetry/non-fiction; Lang&Lit = text type e.g. blog/cartoon/interview…); P2 whole-question only. Optional multi-tags: Areas (RW/TS/IC), Concepts (identity, culture, creativity, communication, perspective, transformation, representation).

## Catalog counts (current-era paper/MS rows)
| Course | Current P/MS | Notes |
|---|---|---|
| English A Lit | 2026: 9/3 (HLSL) · 2021–25: 64 P, MS only in shared HLSL files (11) | Level-specific MS = 0 (structural) |
| English A Lang&Lit | 2026: 17/6 · 2021–25: ~99 P (incl. 48 BL level-unstated) / ~38 MS | Old ≤2020 LVL? papers 81, MS 0 |
| French B HL/SL | ≥2020: 37/69, 40/68 | Sessions complete Nov2020–May2026 |
| French ab initio | ≥2020: 48/61 | complete |
| Spanish B HL/SL | ≥2020: 34/61, 34/60 | complete |
| Spanish ab initio | ≥2020: 50/58 | complete |
| German B HL/SL | ≥2020: 25/39, 26/41 | xtreme only, no BL |
| German ab initio | ≥2020: 22/25 | **Nov sessions missing after Nov2020** |
| Hindi B HL/SL | ≥2020: 17/22, 19/24 | **May only 2021–26, no Nov** |
| Hindi A Literature | 2021–25: 6 P/0 MS; 2026 HLSL 2/0 | tiny |

## Headline gaps
- **Listening audio unattributable:** 825 of 831 catalog MP3s are anonymous `Track N.mp3` in mixed per-session folders. Only named in-scope audio: Spanish ab initio N25 (×2). Listening booklets exist (so questions ingestible) but must be tagged `audio=missing`.
- Nov 2026 absent everywhere. Duplication across mirrors ~1.5–3× — dedup by (session,TZ,paper,level,hash).
- **Traps to exclude:** MYP `*-la-emergent/capable/proficient` markschemes (incl. fake-looking "Hindi emergent" rows), medium-language papers (e.g. Biology in German medium), English B / other-language A courses.

## Splitting difficulty
4-file listening sets (listening booklet+MS, reading text booklet, reading question booklet) joined by (session,TZ,level,passage#) · visual stimuli inside reading texts (keep page-image crops) · English P1 = 2 passages/PDF, tag per passage · **English P2 + B P1 writing are whole-task tags, not splittable sub-questions** · theme inference = LLM/human judgment with confidence · Hindi Devanagari OCR risky (prefer born-digital) · TZ0/TZA variants need normalization · pre-2020 B/ab paper-number swap (derive skill from cover, not number).

## Priority (languages)
1. French B+ab (2020 era, reading+writing first; listening tagged audio=missing)
2. Spanish B+ab (2020)
3. English A Lang&Lit (2021 + 2026 tagged separately), then Literature
4. German B (2020), then German ab initio (fill Nov gap first)
5. Hindi B (2020, May-only), then Hindi A Literature (completeness only)
6. Old eras last, era-aware only.

## Unverified
English A Literature 2026 guide official URL not located (mirror + IB update summary consistent); 2026 Lit per-area minima — encode from guide; pre-2013 ab initio structure; BL english-ll level from cover only. No syllabus URL blocked by Cloudflare (webfetch retrieved all guides).

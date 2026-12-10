# Syllabus maps (persisted — source of truth, not chat context)

Current-syllabus era boundaries, topic trees/codes, paper structures, and local-catalog
counts per subject, mapped Dec 2026 against the **local index**
(`a local resource index (SQLite, not included in this repo)`; counts are catalog rows, not deduped files).

| File | Covers | Live era(s) |
|---|---|---|
| `maths-sciences-cs.md` | Maths AA/AI, Biology, Chemistry, Physics, CS | Maths 2021→2028 · Sciences 2025→ (2028 maintenance) · CS 2027 (specimen only) |
| `languages.md` | English A Lit/Lang&Lit, French/Spanish/German B+ab initio, Hindi B (+Hindi A Lit) | English 2026 (2021 = previous) · B/ab 2020→2028 |
| `eco-bm-psych.md` | Economics, Business Mgmt, Psychology | Eco 2022→ · BM 2024→ · Psych old 2019–2026 **and** new 2027 (zero papers yet) |

## Era rule (all subjects)
Key every question `(syllabus_era, session)`. Never bulk-ingest old-era rows into live
trees; old eras sit behind an era filter. Current-topic codes differ per subject
(Maths `5.2`, Physics `A.1`, languages faceted `fr.b.sl.p2.lis.C.03` — see languages.md).

## Known gaps in these docs
- Eco Units 3–4 + quantitative toolkit: completed from hosted official guide (see eco-bm-psych.md).
- Official `ibo.org` PDFs Cloudflare-blocked for curl/yap; verified via mirrors + Safari bypass where noted per file.
- Nov 2026 papers absent everywhere (unreleased at snapshot).

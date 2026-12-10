# Alternative question-bank sources — honest provenance audit

Scope: everything EXCEPT direct past-paper extraction. Companion docs:
`FEATURE_MAP.md` (product shape), `syllabus-map/*.md` (era rules — key every
question `(syllabus_era, session)`; never bulk-ingest old-era rows into live
trees), `data/inventory/SUMMARY.md` (past-paper inventory), Economics deep-dive
lane (`pipeline/economics/` + `syllabus-map/eco-bm-psych.md` — cross-linked,
not duplicated here).

Ground truth used: local index `a local resource index (SQLite, not included in this repo)`
(66k+ rows), `manifests/*.json` (tfm_ROOT 21,614 rows = repo.pirateib.sh tree;
dufs_ROOT 11,635 = dl.pirateib.sh; xtreme 23,594; brilliantlearning 4,828),
`FINDINGS.md`, plus 8 file samples fetched 2026-12-09 (see Validation).

**Prime rule (user-facing honesty):** a question is labelled
`IB past paper · <session> · <TZ> · <paper>` only if the source is an official
exam file we hold. Everything below gets a different, truthful label. Never
rebadge commercial/teacher/predicted items as past papers, and never present
old-syllabus questions inside current-era topic trees.

## Verdict table

| Source | Actually contains | Coverage vs launch list | Era (latest guide?) | Local-index access | Verdict | Honest user-facing label |
|---|---|---|---|---|---|---|
| RevisionHub (revisionhub.study) | Subscription QB frontend, 6 subjects (Math AA/AI, Bio, Chem, Phys, BM); data client-side | 5 of 13 launch subjects | Unknown — unverifiable while gated | None — gated (Clerk auth; `/search`, subject pages → sign-up) | **reference-structure-only** (no scraping; Safari read-only observation) | n/a — not ingested |
| pirateIB `IB QUESTIONBANKS` v6 (2025 Sciences) | **Official IB Questionbank** static mirror (questionbank.ibo.org: assets/en/images/packs; data in 2 webpack JS bundles ~950 KB each) | Bio, Chem, Phys (+ Econ per repo resguide map; unverified — dashboard fetch re-challenged) | **Current** (first assess 2025; per resguide + FINDINGS labels) | Dir rows only (23 tfm rows = index.html/README); file tree needs 1 BFS crawl + JS unpack pass | **mine-for-questions** (highest value, most work) | `Official IB Questionbank (teacher service) · topic-tagged by IB` |
| `IB QUESTIONBANKS` v5 (2018–22) + v4 (≤2018) | Official QB by paper/topic, HTML+PDF exports | Maths/sciences/etc. of that era | Old eras | Dir rows only; same unpack need | mine behind **era filter** only | `Official IB Questionbank (teacher service) · <old era>` |
| pirateIB `IB PAST PAPERS - SUBJECT/-YEAR` | Real past papers + MS | Launch subjects | Mixed (session-keyed) | Indexed (tfm 3,358 + dufs 4,005 rows; feeds `data/inventory/`) | primary lane — confirmed, separate | `IB past paper · session · TZ · paper` |
| Mortar & Pestle QB (Pestle) | 22 JSON question banks, 498 MB: Bio/Chem/Phys **2025 merged+split** + legacy per-subject (BM/Econ/ESS/Geo/Hist/Psych/SEHS/CS/DT/DigitalSoc/Math AA+AI); records = HTML question + base64 images + MS/report | 13+ subjects incl. 2025 sciences | **2025 files current**; legacy files old | **No local copy today** (verified). Open `git clone` of `pestle` repo (~528 MiB, no challenge) or CF-gated ZIP on dl | **mine-for-questions** (structured JSON = easiest ingestion) | `Mortar & Pestle community QB` (provenance inside records unverified → content pass) |
| SaveMyExams `sme-assets-pdfs` | 6,169 commercial topic-question PDFs, **opaque hash filenames** (63 KB–15.5 MB, median 852 KB), 1–2 questions each + `topicqs/` split into `2024`/`2025` subdirs (unenumerated) | Unknown mix — 3 samples all Bio HL; needs content pass | Samples align to **2025 Bio tree** (B2.3 / D1.3 / D4.3 topic names); 2024 folder may be old-spec | URLs present locally but names opaque → per-file content pass (header states subject+topic+era) | **mine-for-questions** (secondary; per-file attribution cost) | `Save My Exams topic questions (commercial, not IB past papers)` |
| SaveMyExams - Notes | Revision notes, not questions | — | — | Indexed (255 rows) | reference only | n/a |
| Revision Dojo Archive (RDA) | `exemplars/` 3,730 UUID PDFs + `predictedpapers/` 337 (descriptive names) + `cheatsheets/` 331 | exemplars broad; predicted: m26 sets for ~20 subjects (bio 12, phys 11, psych 10, mathAA 10, econ 8, BM 6, mathAI 4, EngLangLit 4, …) + older set-1/2/3 (bio/chem/phys/mathAI/DT) | **Predicted M26 bio/chem/phys sets use NEW paper structure (P1A/1B naming) = current-era practice**; m26-psych correctly old syllabus (last 2019-era assessment N26) | Indexed (tfm 4,401 + dufs rows); predicted+cheatsheets names readable; exemplars opaque UUIDs | predicted → **separate practice lane**; exemplars → reference-only | `Predicted paper · RevisionDojo M26 (not an IB past paper)` / `Dojo exemplar (student answer)` |
| RevisionDojo live site / `rdojo` clone | Frontend archive (916 MiB Vite/React) — repo roadmap lists Exercises/Lessons/Videos as **scrapers still needed** → Dojo's own topic question bank is NOT in the mirror | — | — | Clone possible, no challenge; CF on live | **skip for questions** (not present) | n/a |
| StudyIB (repo `StudyIB/`) | Static mirror of studyib.net ("Your IB Learning Companion"): physics 271 pages, spanishb 66, mathsAI 47, mathsAA 13, englishalanglit 17, bio 13, chem 12 + `practice-papers/` (teacher-made SL/HL practice papers + MS) | 7 subjects, shallow | **OLD**: physics topics include 2016-era options (astro, energy-production, engineering) | Indexed (755 rows); HTML pages, descriptive URLs; dir rows need plain-path fetch (`/dir/index.html` serves TFM wrapper — use file rows or `?p=` direct links) | **reference-structure-only** (+ old-era practice lane if ever, behind era filter) | `StudyIB (studyib.net) teaching-site mirror · old syllabus` |
| ThinkIB (repo `ThinkIB/`) | InThinking teacher-site mirror: bio_psych 97, history 73, chem 56, bm_econ 45, englisha 24, englishb 15, mathanalysis 15 + InThinking Math mocks (AAHL/AASL) | Broad but courseware | Teacher pages — era per page, mostly old-era courseware; sample PDF = 2013 journal article | Indexed (390 rows); opaque numeric page IDs → content pass per page | **reference only**; small maths-mocks lane if ever | `InThinking courseware (teacher subscription)` |
| brilliantlearning.in | WP site: past-paper mirrors (primary lane) + `topic-*` booklets (266 rows, teacher-original topical compilations, excluded from inventory) + mock HL/SL papers | Broad | Mixed — booklets/mocks are teacher-made | Open REST (proven); `_pda` protection ineffective | topical/mocks → **practice lane**, honest label; past papers already primary | `brilliantlearning topical booklet / mock (not an IB past paper)` |
| XtremePapers (`papers.xtremepape.rs`) | Real past papers + MS | Launch subjects | session-keyed | Open, indexed (23,594 rows) — best open past-paper source | primary — confirmed | `IB past paper · …` |
| ibdocs.re (+ dl mirrors) | Real past papers year/session tree + exemplars | Launch subjects | session-keyed | Open SSR, indexed (622 rows) | primary — confirmed | `IB past paper · …` |
| Village (Revision Village clone, `village` repo) | 200 `*.questionData.js` webpack chunks, **AES-encrypted** (`U2FsdGVkX1…`, key in obfuscated main.js) + RV - Other Materials (AAHL bootcamp, notes, prediction exams) | Math/sciences-ish | Unknown until decrypted | Clone easy (125 MiB); decryption = bespoke work | **skip** (high effort; RV provenance disputed per FEATURE_MAP) | n/a |
| PaperPlainz | Math AA/AI concept explanations, revision summaries, IA guide (courseware, not a QB dump) | Maths only | 2021-era (current) | Indexed (253 rows) | reference only | n/a |
| TeachMe Biology | Videos named by **new 2025 codes** (`(A1.1) - Water … .mp4`), notes, mocks | Bio | current-era videos | Indexed (161 rows) | reference only; mocks → practice lane | `TeachMe Biology mock (teacher-made)` |
| ibGenius / Lewwinski BM / IB Biz / Bananaomics 2022 / IB English Guys / LitLearn / LitCharts / theoryofknowledge.net | BM toolkit PDFs, BM courseware per unit, BM case-study review sheets, Econ unit notes/worksheets, English/TOK notes | single-subject courseware | Unit structures consistent with current guides; per-topic era NOT verified (dir names only) | Indexed | reference/notes lane only | n/a |

Not investigated per caller: nothing. All named leads covered above or in
FINDINGS (openslum/inkstall/PapersDaddy etc. deferred there as past-paper
mirror/frontends, not question banks).

## Per-source notes (evidence)

### RevisionHub — structure reference only
FINDINGS §16: Next.js + Clerk; 6 subjects; question data loads client-side,
no public REST. Gated == no connector without a donated account; we do not
scrape it. Allowed use: logged-in read-only Safari observation for UX
structure (already reflected in FEATURE_MAP "Learned from" column). Its own
question provenance is unverifiable from outside, which is itself the
argument for our per-question provenance moat.

### IB QUESTIONBANKS v6 — official IB QB, current era
The `6. Sixth Edition - 2025 Sciences/questionbank/` tree is a full static
mirror of `questionbank.ibo.org` (`assets/ en/ images/ packs/`; `en/users/
pirateIB/dashboard.html`; dl host serves an HTML redirect into the app).
Question data sits in `packs/js/application-*.js` — two webpack bundles,
~950 KB each (checked 2026-12-09). v6 per the repo's own resguide map covers
**Econ/Chem/Bio/Phys** at 2025/2022 spec — i.e. official IB questions already
topic-tagged to the CURRENT sciences tree. This is the single highest-value
non-past-paper source: real IB-authored items, syllabus-aligned by the IB
itself. Costs: enumerate files (1 TFM BFS crawl of the dir — only index rows
in local manifest today), unpack webpack bundles, map their internal topic
codes to ours. Corroboration: FINDINGS notes QB labels "Bio/Chem/Phys first
2025 / last 2024; CS last 2026 / first 2027" — QB6 is the current-era
edition. Honest label: these are official IB Questionbank items but usually
NOT attributable to a specific exam session → they get the QB label, never a
past-paper session label. **No CS edition exists anywhere in the QB mirrors**
(v6 is sciences+Econ), so QB cannot fill CS 2027.

### Mortar & Pestle (pestle) — best machine-readable lane, not local
FINDINGS §10: repo `pestle` (Forgejo, open clone, no CF) = 528 MiB;
`assets/jsonqb/` holds 22 JSON QBs incl. `Biology/Chemistry/Physics 2025 QB
merged+split` — current-era sciences as structured JSON (records: question
HTML + base64 PNGs + markscheme/report modal data). README.txt documents
topic-prefix conventions for Psych/Geo/History syllabus splits. No local copy
exists anywhere on this machine (verified by filesystem search 2026-12-09;
tmp clones from the Oct survey are gone). Alternative access: dl host
`IB QUESTIONBANKS/Mortar & Pestle` dir (CF-gated; dufs listing of that dir
returned non-JSON on this run) and `pestle.pages.dev` (open, but data fetch
URL is a dead R2 stub per FINDINGS §14). Verdict: clone the git repo when the
mining lane starts; one-time ~528 MiB. Provenance of Pestle's records is
community-mixed (likely SME/QB-derived + original) → tag all items with the
Pestle label; spot-check for SME/QB text overlap before trusting markschemes.

### SaveMyExams assets — current-era topic MCQs, opaque names
6,169 PDFs with short-hash filenames (`--NxLNzKD5AwuTOD.pdf`), sizes 63 KB–
15.5 MB (median 852 KB). Sampled 3 (smallest ones, all Biology HL MCQ sheets,
1–2 questions each, "Scan here for your answers" → answers live on SME's site
= **markschemes are NOT in the dump**; sheets end with a QR/link, so pairing
requires SME site or community answer keys). Topics sampled map to the 2025
Biology tree (Cell Specialisation = B2.3; Mutations & Gene Editing = D1.3;
Climate Change = D4.3), and an unenumerated `topicqs/` subdir splits into
`2024` and `2025` — evidence of era organisation. Subject mix of the flat
6,169 files is UNKNOWN (3/3 samples happened to be Bio HL) → a content pass
(pdftotext first page = subject + topic + level, machine-readable) is
mandatory before any count claims. `SaveMyExams - Notes` (255 rows) is
notes — excluded from mining.

### Revision Dojo Archive — predicted/exemplars, named honestly
- `predictedpapers/` 337 files, **descriptive filenames**
  (`m26-psychology-predicted-paper-1-sl.pdf`, `set-1-biology-hl-predicted-paper-1a-markscheme.pdf`).
  Sampled M26 Psychology P1 SL: cover reads "M26 Predicted paper — Prepared
  by RevisionDojo", fake paper code `2226–5819`, 49 marks = old-syllabus Psych
  P1 shape (correct for the N26 cohort; new Psych starts May 2027). The
  `set-N` biology/chemistry/physics files use **new** P1A/P1B naming →
  current-era practice value for thin sciences 2025+.
- `exemplars/` 3,730 UUID PDFs — sampled: one = a high-scoring English A HL
  essay (religious persecution / *Brown Boys Swim* — student answer exemplar,
  not a question); one = image-only PDF with no text layer (pdftotext
  returned 1 byte) → OCR consideration if ever mined. Verdict: exemplars are
  coursework answers, reference-only for us.
- `cheatsheets/` 331 — notes lane.
- The Dojo **topic question bank itself is not in any local mirror**: the
  rdojo repo roadmap lists Exercises/Lessons/Videos as scrapers still
  needed. Record that honestly: "pirate dojo" as a question source = NOT
  locally accessible; only its predicted papers/exemplars/cheatsheets are.

### StudyIB — old-syllabus teaching-site mirror
755 rows: static crawl of studyib.net. Physics (largest, 271) pages carry
2016-era structure incl. retired options (astro, energy-production,
engineering) — an era mismatch with our 2025 sciences trees. Question-style
content = embedded quizzes in HTML + `practice-papers/` (teacher-made SL/HL
practice papers + mark schemes, confirmed by listing: `sl-practice-paper-1-mark-scheme3.pdf`,
`hl-practice-1-ms2.pdf` etc.). Subjects: physics, biology, chemistry,
mathsAA(13)/mathsAI(47), englishalanglit(17), spanishb(66). Access quirk
verified: plain-path fetch of a DIR row (`/…/index.html`) returns the
TinyFileManager wrapper listing; real FILE rows (`/StudyIB/about.html`)
serve content. So: parse only file rows or use `?p=` direct links.
Verdict: reference-structure; the practice papers could seed a small
old-era practice lane, but nothing here is current-era sciences.

### ThinkIB — courseware, not a QB
390 rows = InThinking subject sites. Opaque numeric page IDs (needs content
pass). Sampled `bio_psych/P132Klaus.pdf` = a 2013 *Preslia* journal article
(plant ecology) used as class reading — representative: InThinking = teacher
articles/activities/readings. "InThinking Math mocks" (AAHL/AASL) = teacher
mocks, small volume. Verdict: reference-only; skip for v1 mining.

### Predicted & mock collections (cross-source rule)
Sources: RDA `predictedpapers/` (337), RV `Prediction Exams` (in RV - Other
Materials; Village clone = AES-locked, so effectively unavailable),
brilliantlearning mock HL/SL PDFs, TeachMe Biology `Mocks/`, InThinking Math
mocks, BL `topic-*` booklets. **None of these are IB past papers** — they are
teacher/commercial guesses at paper shape. Rule: they may ONLY appear in a
separate, clearly-badged "Predicted & practice" lane, era-checked per
subject against syllabus-map (M26 Psych predicted = old syllabus is
*correct-for-cohort*, but must never render inside the 2027 tree).

## Cross-cutting: can alt sources fill our thin subjects without mislabelling?

| Thin area | Alt coverage | Honest call |
|---|---|---|
| Sciences 2025+ (only 3 sessions sat) | **QB6** (official, current-era, topic-tagged) + **M&P 2025 merged/split JSONs** + **SME topicqs/2025** + Dojo `set-N` predicted (new P1A/1B shape) | Yes — richest supplement lane; all under QB/M&P/SME/predicted labels, never past-paper labels. QB6 highest value, M&P easiest, SME broadest-but-opaque |
| CS 2027 (specimen only until May 2027) | **Nothing current.** No CS edition in QB mirrors; M&P `CS QB.json` = legacy syllabus; StudyIB/ThinkIB have no CS | Gap stands. Seed tree from specimen (syllabus-map) + May 2027 harvest. Do not accept old-syllabus CS as filler without era badge |
| Psych 2027 (zero papers until May 2027) | **Nothing current.** RDA m26-psych predicted = old syllabus; M&P Psych QB = legacy; ThinkIB bio_psych = old courseware | Gap stands. Watch for M27-era predicted sets nearer May 2027; label strictly |
| Hindi A Lit / Hindi B (tiny + May-only) | **Zero alt coverage** (no SME/QB/Dojo/StudyIB/ThinkIB Hindi; no predicted Hindi) | Past-papers-only, era-filtered. No supplement exists — say so on the coverage page |
| German B / German ab initio (Nov gap) | StudyIB has Spanish only; no German alt source | Same: gap remains, listening audio already `audio=missing` |
| Economics 2022 / BM 2024 | QB6 Econ (per resguide map, unverified), M&P Econ+BM JSONs, Bananaomics/Lewwinski/ibGenius courseware | Econ covered by its own deep-dive lane (`pipeline/economics/`) — use that lane's samples, don't duplicate |

## Recommended mining order (question-bearing sources only)

1. **Mortar & Pestle git clone** — structured JSON, current-era sciences
   included, lowest parsing cost per question; content-pass to validate
   provenance + markscheme quality.
2. **IB QUESTIONBANKS v6 unpack** — official IB items, current sciences+Econ;
   one BFS enumerate + webpack-bundle unpack spike, then per-subject extract
   mapped to our topic codes. (v5/v4 behind era filters, later.)
3. **SME content pass** — pdftotext page-1 header → subject/level/topic/era
   attribution for 6,169 files; ingest only `topicqs/2025`-era and header-
   current files; markschemes absent (answer QR) → decide: ingest as
   ungraded practice or skip.
4. **Predicted/practice lane** — Dojo predicted (M26 + sets), BL mocks —
   separate UI lane with hard labels; useful immediately for sciences 2025+.
5. **Reference-only** — StudyIB, ThinkIB, SME-notes, PaperPlainz,
   Bananaomics/Lewwinski/ibGenius/TeachMeBiology: inform our topic trees and
   explanations (Phase 2), not the question store.
6. **Skip** — Village (AES + disputed provenance), rdojo live-QB (absent),
   RDA exemplars (coursework answers, not questions).

## Provenance label taxonomy (user-facing)

- `IB past paper · May 2023 · TZ2 · P1B · Q4(a)(ii) · 3 marks` — only from
  official exam files (xtreme/ibdocs/BL mirrors/pirateIB past-paper dirs).
- `Official IB Questionbank · <subject> · <topic>` — QB4/5/6 items.
- `Mortar & Pestle community QB · <subject> · <topic>`.
- `Save My Exams topic questions · <subject> · <topic> · <era>`.
- `Predicted paper · RevisionDojo M26` / `Mock · brilliantlearning` /
  `Practice paper · StudyIB` — practice lane only, never mixed with papers.
- `InThinking/StudyIB/LitCharts courseware` — notes/reference surfaces only.

Era badges ride on every label (`syllabus era` chip per FEATURE_MAP old-era
filter). Any item whose era can't be established defaults to hidden-behind-
era-filter, not guessed.

## Validation (what was actually inspected)

Samples (8 usable, `data/alt-samples/` extracts + raw in tmp):
1. `sme-Pts~sToE_L3Zs__P.pdf` — pdftotext p.1 → SME Bio HL MCQ "Climate Change" (2025 D4.3 topic names).
2. `sme-wPG7lyWa6H4qRYoy.pdf` → SME Bio HL "Mutations & Gene Editing" (D1.3).
3. `sme-_h4Syx_pSum9D3lD.pdf` → SME Bio HL "Cell Specialisation" (B2.3).
4. `rda-exemplar-2f8f66b5-…pdf` → English A HL essay exemplar (student answer).
5. `rda-exemplar-b4851d7c-…pdf` → image-only PDF, no text layer (pdftotext 1 byte).
6. `rda-predicted-m26-psychology-predicted-paper-1-sl.pdf` → "Prepared by RevisionDojo", old-syllabus Psych shape.
7. `studyib-about.html` → studyib.net mirror confirmation.
8. `thinkib-P132Klaus.pdf` → academic journal article (courseware evidence).

Method: UC-harvest (`ib_scrape/connectors/uc_harvest.py`, SeleniumBase UC
headless → curl_cffi chrome session) against repo.pirateib.sh; pdftotext
(poppler 26.09.0) for headers. Listings (no downloads): SME `topicqs/` (→
2024/2025 subdirs), QB6 `questionbank/{packs,en,packs/js}` (→ webpack
bundles), QB5 `questionbank.ibo.org` root, StudyIB `practice-papers/` (→
teacher practice papers + MS), dl.pirateib.sh root `?json`.

Blockers / honest failures:
- dl.pirateib.sh subdir `?json` listing failed twice ("non-JSON response" —
  QB6 dir serves an HTML redirect into the mirrored app; dufs JSON worked at
  root only on retry). Repo-host TFM listing used instead.
- QB6 `dashboard.html` direct fetch → CF re-challenge (403) once; treat QB6
  file enumeration as pending.
- 2 initial StudyIB/ThinkIB HTML fetches hit the TFM wrapper page (dir rows
  append `index.html`) — replaced by file-row fetches; quirk documented.
- Pestle/M&P: no local copy; clone not performed (size, and outside this
  audit's no-bulk rule) — all claims sourced from FINDINGS §10.
- Village not decrypted (out of scope; skip verdict).
- No bulk downloads; no Vercel deployment calls (localhost sqlite read-only
  + direct pirateIB host fetches only).

Known-unverified: QB6 subject set beyond sciences (resguide says +Econ);
SME full subject mix; M&P record provenance; Dojo predicted-paper syllabus
alignment per subject beyond the sampled Psych + naming conventions.

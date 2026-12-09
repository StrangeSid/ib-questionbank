# The Question Book — Draft C, finalised

Warm-paper / editorial IB question bank, finalised from Draft C for hosting on a personal
website (user + friends). Single self-contained `index.html` — no external fonts,
scripts, images or CDN (system serif stack only), works from `file://` or any static host.
The page reads as the finished product: no draft/sample/meta wording anywhere in the UI
(verified by grep + rendered-text checks). This README is the only place that still talks
about the draft.

Answers are saved in the reader's local instance (`localStorage`): per-part working,
per-part marks, bookmarks, theme, subject set and finding-strip filters all persist
across reloads on the same device/browser.

## Order of the book

Running head (wordmark · Contents / Your set / Progress · Evening paper) → pinned
**finding strip** → subject selection → subject topics → question list → practice →
progress. Margin column carries only functional items: counts, links, metadata.
No instructional/explainer prose anywhere in the UI — form labels are single words
(“Working”), buttons carry the action (“View markscheme”, “Got it right”).

## Finding strip (top bar)

Pinned slip under the running head; small-cap labels over hairline-underlined serif
selects; scrolls horizontally on phones.

- **Subject** — opens that subject's bank.
- **Unit** — topic-unit prefix for the current subject (Maths `1–5`, Physics `A–E`,
  Chemistry `1, 2, 6, 8, 10, 18` kept whole). Filters the subject's topic list.
- **Topic** — syllabus codes (`1.2`, `3.4`, `5.2`, `A.1`…) with titles; jumps to that
  topic's questions and sets its unit.
- **Level** — All / SL / HL / ab initio, mapped onto each subject's own spelling
  (HL → “B HL” for languages); also sets the subject page level.
- **Paper** — P1 / P2 / P3, matched against each question's provenance.
- **Difficulty** — **Core / Hard / Enrichment** (below).
- **Status** — Got it right ✓ / Got it wrong ✗ / Partly marked / Not yet / Bookmarked ★,
  derived live from per-part marks.

Filters persist, are summarised on the page (“Finding: …”), and clear via
*Clear finding ×* in the strip. Practice prev/next follows the filtered list.

## Difficulty tiers

- **Core** — base/fundamental: single-step recall and routine technique.
- **Hard** — demanding: multi-step, requires concept clarity.
- **Enrichment** — truly demanding, sparingly used: interdisciplinary links and
  higher-order thinking/evaluation. Only a small share of questions carry this tier
  (11 fully written questions span Core/Hard sensibly, with one Enrichment).

## Home — subject selection first

Eyebrow “IB Question Bank”, heading “Choose a subject”, a one-line progress count
(`N answered of M · P% got it right · K to revisit`), then a prominent search bar
(`/` focuses it) that matches **subjects and question text** — matching questions appear
as a “Questions” section linking straight into practice.

Below: **Your set** pinned first (each row at its chosen level), then all launch
subjects by group I–VI with dot leaders to question counts; out-of-scope subjects sit
muted as “Later”. Selecting a subject opens its question bank (topics within).

## Subject bank

Level switch as underlined text (set level wins), factual count line, **Formula booklet**
link where applicable, topic rows (rust code · title · dot leader · five dots for how
much is secure · plain status word · counts), then **By paper** rows (P1/P2/P3 with
counts; clicking sets the paper filter and opens that paper's first topic list).

## Question list & practice

Every question row and practice page carries: provenance (session · timezone · paper ·
question), **paper** (P1/P2/P3, incl. 1A/1B where the provenance has them), **type**
(short answer / structured / data response / case study / essay / unseen-text analysis /
reading comprehension, as applicable), **Assessment Objectives** (AO1/AO2/AO3-style,
per subject family — short form “AO1 · AO2” in lists, full labels on the practice page),
**difficulty tier**, marks, and derived status (✓ got it right · ✗ got it wrong ·
◐ partly · — not yet · ★ bookmarked).

Practice, per sub-part: ruled **Working** box (saved per part), **View markscheme**
revealing that part's answer key inline, and **Got it right ✓ / Got it wrong ✗**
buttons (exact wording throughout, incl. the status filter). Bookmark is per question.
All of it persists in local storage. Status derivation: any part wrong → ✗; all parts
right → ✓; some right → ◐.

## Formula booklets

`#/booklet/<subject>` — per-subject booklets in the same ruled style, each entry a
label, the formula/value, and a short note: **Maths AA, Maths AI, Physics, Chemistry
(data booklet), Biology (data booklet), Economics (quantitative toolkit)**. Linked from
the subject page, the practice page, and the practice margin. Other subjects have no
booklet entry (formulas are given in their papers).

## Your set

`#/yourset` — the subject-combination picker: every launch subject with level switches
and *＋ Add / ✓ In your set*. English A SL/HL; French/Spanish/German B + ab initio;
**Hindi B only (no ab initio)**; Maths AA/AI as separate subjects; Economics, Business
Management, Physics, Chemistry, Computer Science, Psychology, Biology. Persists with
chosen levels; contents leads with the set.

## Progress

Counts first, no prose: answered of total, % got it right, wrong count — on Home, on
each subject/topic, in the margin, and on the Progress page: weakest-topics list
(hairline tracks, right-of-answered counts) then the revisit shelf
(got-it-wrong ∪ bookmarked). Topic rows show five dots (how much is secure) + one word.

## Palette

- **Light (daylight paper):** warm paper `#faf7f2`, ink `#2b2118`, deep rust `#9a3b1c`,
  hairlines `#ddd0bd`. Unchanged.
- **Evening paper (dark), revised:** deep warm ink background `#171009` with clear
  surface steps (`#241a10` raised, `#302315` inset/answer-key), cream text `#f4e8d2`,
  softened-but-brightened rust accent `#efa268`, muted text lifted from washed grey-brown
  to `#bfa07d` (secondary `#97805f`), hairlines `#4d3a26 / #72593d`. Measured contrast on
  the dark ground: body ink 15.5:1, soft ink 11.6:1, accent 9.0:1, muted 7.7:1,
  dim-soft 5.0:1 — all comfortably legible; hairlines stay decorative-only.
  Theme persists per reader; `d` toggles, button in the running head.

## Keys & storage

`/` focus search · `d` evening/daylight (outside fields) · `Esc` clear search.
`localStorage`: `stylec-theme-v1`, `stylec-state-v1` (per-part marks `q-chem-ph#1`,
per-part working, bookmarks, set, filters). Older per-question state migrates to
per-part keys automatically.

## Remaining rough edges for the production build

- **Question content is placeholder-grade:** 12 fully written questions; other topics
  generate template rows. Real bank must supply stems, diagrams/graphs, and official
  markschemes per part, plus P3/1A-1B coverage and MCQ types where subjects have them.
- **Progress bases are seeded topic totals** (attempted/secure/missed per topic in the
  data) plus the reader's own per-part marks. For real users, drop the seeded bases and
  compute entirely from each reader's saved marks — the UI and storage shape already
  support that; counts and weakest-topic ranking will then be purely personal.
- **AO/type/difficulty tagging** is rule-based per subject/tier; real tagging should come
  from the index (per question) — the display slots are already in lists and practice.
- **Topic codes/titles** follow current-syllabus shapes but should be verified against
  official subject guides before the bank is populated.
- **No accounts/sync:** progress lives in each browser's local storage only (right fit
  for a personal site + friends on their own devices; a shared login/front-end split can
  replace the storage layer without changing any screen).
- Formula booklets are curated summaries, not the official IB booklet — swap in official
  values per subject when publishing colour PDFs/images are available.
- The finding strip is one horizontally scrolling row on phones (later selects need a
  swipe); acceptable at this scope, worth a wrap/collapse pass if it annoys in use.

## Validation (finalisation pass)

Headless Chrome via `file://`, desktop 1440 + phone 390 emulation (CDP, 780×1688 @2×),
light and dark captures inspected (home, practice with markschemes revealed, booklet,
progress). Scripted CDP run against the shipped page: **28/28 checks passed** — home is
subject-first with progress count and no forbidden UI text (rendered-text grep for
sample/draft/invented/local-index/browser/explainer strings, all routes); search finds
question text (“hydrochloric” → practice row); strip holds only Core/Hard/Enrichment
(no Easier/Harder anywhere); Enrichment filter isolates the Economics extended-response
question with AO + type on its row, Hard isolates the Chemistry pH question; practice
head shows P2 · Structured · Hard · AO1–AO3; three “Working” boxes, three exact
“Got it right” and three “Got it wrong” per-part buttons, markscheme reveal contains
the pH answer; per-part mark + working persist across reload; Chemistry/Maths booklets
render with expected content; By-paper jump sets the Paper 2 filter; `/` focuses search;
theme toggles and persists. Phone: `scrollWidth == innerWidth` (no page overflow;
strip scrolls internally). `node --check` clean; zero external references.
Dark-mode contrast measured numerically (see Palette). Defects fixed this pass:
booklet data bracket syntax (caught by `node --check` before shipping); five scripted
checks initially failed on test-side casing only (CSS-uppercased labels) — page output
verified correct in each case, checks corrected, 28/28 green.

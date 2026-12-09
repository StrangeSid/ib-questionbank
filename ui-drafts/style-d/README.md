# Draft D — Minimal two-pane app shell

A comparison variant for the IB question bank: not a document (B) or a book (C),
but a **persistent app frame** — a navigation sidebar that never leaves, and a
main pane where the work happens. Single self-contained `index.html`, open via
`file://`. No external assets, fonts, scripts or CDN (system sans only; mono
just for codes/provenance). All questions, counts and progress figures are
invented **sample data**, labelled as such; nothing is a real past paper. No
API calls — a future real version would read a local index only.

Open it double-click style. Keys: `/` focuses search (from anywhere),
`Esc` clears search / closes the picker or phone drawer. Theme persists in
`localStorage` (`styled-theme-v1`); your subjects, marks, bookmarks, working
and reports in `styled-state-v1` — this browser only. First run seeds a small
sample persona (5 subjects, a couple of marks/bookmarks); delete that key in
devtools to reset.

## Design rationale

- **The frame persists, the content swaps.** Sidebar (navigation) and the
  pinned top bar (search + filters) stay put; only the main pane changes
  between the question list and practice. You always know where you are and
  how to get elsewhere — the opposite trade-off to B's single narrowing path.
- **One accent, boxed panels, hairlines.** Indigo (`#4f46e5`, lightened in
  dark) is the only brand colour — active states, codes, focus rings, the
  primary button. Everything else is neutral panels on a grey ground with
  1px hairline borders and small radii. Missed is the sole second colour,
  used only for that status.
- **Provenance first, everywhere.** Every row leads with
  `May 2024 · TZ2 · Paper 1 · Q4 · 7 marks` in mono before the title, so
  trust/exam relevance is read before the stem, not hunted for in a footer.
- **Two ways to narrow, one result.** The sidebar (subject → unit → topic)
  and the top bar (subject/unit/topic/level/paper/difficulty/status/era)
  write to the same filter state — pick a topic in either place and both
  update. No separate pages to keep in sync.
- **Practice mirrors marking.** Stem, then per-part working box, per-part
  markscheme reveal, per-part Got it / Missed. Marking a part auto-reveals
  its scheme; pressing the same mark again un-marks it.

## How the pieces interact

- **Subject combination picker** ("My subjects → Edit combination" in the
  sidebar) is the only place you choose your Diploma subjects and levels:
  English A Literature / Language & Literature (SL/HL), French/Spanish/German
  B (SL/HL) and ab initio, Hindi B only (no ab initio row exists), Maths AA/AI
  (SL/HL), Economics, Business Management, Physics, Chemistry, Computer
  Science, Psychology, Biology (SL/HL). Saving pins them at the top of the
  sidebar (★), marks them in the tree and the subject dropdown, and drives
  the weakest-topics block. Persisted locally.
- **Sidebar** = Groups 1–5 as folds (Group 6 is later, honestly absent).
  Clicking a subject expands its unit → topic tree (codes like `5.2`, `A.1`,
  `1.2`, with sample counts and HL badges). Clicking a unit or topic filters
  the main pane and highlights the same selection in the top bar.
- **Top bar** (pinned across the main pane) is the filter bench: Subject,
  Course (AA/AI — enabled only for maths, then it switches subject), Unit,
  Topic, Level (All/SL/HL/ab initio segmented), Paper, Difficulty, Status
  (incl. Bookmarked), Era, plus Reset. All are functional on the sample pool;
  search (`/`) layers on top of them.
- **Question list** rows/cards show provenance, title, stem excerpt, topic
  code, paper, difficulty dots, level, status pill (✓ Got it / × Missed /
  ◐ Partly done / — Not done) and a ★ bookmark toggle. Clicking a card swaps
  the main pane to practice; Prev/Next walk the currently filtered list.
- **Weakest topics** (sidebar footer) ranks your picked subjects' topics by
  missed rate (seeded sample attempts + your own marks). Clicking one jumps
  straight to that topic's filtered list.
- **Phone** (≤920px): the sidebar becomes an off-canvas drawer (☰ button +
  scrim), the filter bench becomes a single horizontally-scrolling row so
  the pinned header stays short, and practice actions go full-width.

## Sample data, honestly labelled

14 hand-written sample questions (Maths AA/AI, Physics, Chemistry, Biology,
Economics, English A Lang & Lit and Literature, Spanish B, French ab initio,
CS, Psychology) carry the practice view. Every other topic gets generated
placeholder questions so the tree/top-bar filters always have something real
to filter — they're titled “… — sample N” with templated stems/schemes.
Sidebar counts are invented pool totals for judging density; the list header
says how many sample questions are actually shown.

## Known rough edges (expected in a draft)

- Topic codes/titles are plausible samples, not verified against current
  subject guides. HL-only topics are badged and auto-switch the level filter
  when picked at SL, but there is no full SL/HL syllabus-diff logic.
- Generated filler questions repeat a template; only the hand-written ones
  show the intended standard. No diagrams, images or formula rendering.
- Seeded per-topic attempt figures are invented, so “% secure” describes the
  sample persona, not you — your marks add on top of the seeds.
- The level segmented control shows “ab initio” for every subject (it simply
  filters to nothing outside language ab initio subjects) — a real version
  would hide it per subject.
- Question cards are `<article role="button">` wrappers around a real
  bookmark button — fine for a draft, would be cleaned up for production.
- The picker re-renders on each toggle (focus moves back to the dialog);
  acceptable here, worth smoothing in a real build.
- No account/sync, no test builder, no by-paper view — deliberately out of
  scope: this draft tests only whether the app-frame layout earns its keep.

## Three feedback questions

1. **Frame vs. document (vs B and C):** B narrows one path, C is a book —
   D keeps navigation + filters permanently visible. Does the persistent
   frame make you faster to switch topics mid-session, or does the sidebar
   just eat width you would rather give the questions?
2. **Filters in the top bar:** subject/unit/topic/level/paper/difficulty/
   status/era all live in one pinned bench, mirrored by the sidebar tree.
   Is that duplication reassuring (two ways in) or clutter — and is anything
   here you would cut or promote?
3. **Your subjects as the home screen:** the picker pins your combination and
   the weakest-topics footer drives the next session. Compare that with B's
   home-page “Needs attention” strip and C's progress page — which persona
   makes you want to open it tomorrow?

## Validation done for this draft

Headless Chrome via CDP against the shipped file (fresh profile, `file://`):
31/31 scripted checks passed, zero page errors — desktop light + dark
(screenshots inspected), list render (27 Maths AA sample cards), practice
open → markscheme reveal → Got it/Missed switch → working text, all persisted
to `localStorage` and surviving reload; topic filter (`5.2` only), weakest-
topic click, subject-select switch, `/` focuses search, picker open/save
(added French ab initio; asserted no Hindi ab initio row anywhere), sidebar
pin count update, theme toggle persistence. Phone 390px emulation:
`scrollWidth == innerWidth` (no horizontal overflow) before and after
filtering, menu button visible, drawer opens/closes, topic tap inside the
drawer filters and closes it. JS syntax-checked with `node --check`; grepped
clean for external references (no `http`, `<link>`, external `src`, `@import`
or `url(`).

Defects found by inspection and fixed during the draft: seeded “missed”
counts going negative for large hashes (secure % over 100%); progress bars
invisible (inline span ignores height); sidebar subject/topic/weakest clicks
not re-rendering the question list (stale list under a changed subject
select); phone filter bench stacking into a tall pinned block (now a
one-row scroll strip); search placeholder and weakest-topic titles
truncating on narrow screens.

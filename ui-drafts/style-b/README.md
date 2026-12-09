# Draft B — Clean & minimal

Comparison variant for the IB question bank. Intentionally departs from the
brutalist/mono direction of variant A toward a calm, mainstream minimal SaaS
feel: system sans-serif, white/off-white surfaces, hairline borders, one
restrained blue accent, generous whitespace, small-caps labels. Monospace is
used only for codes, provenance lines, and numbers. Markscheme/sample data is
plausible but fictional — clearly labelled "Sample data" throughout.

Open `index.html` directly from disk (`file://`). No network, no fonts, no
build step. Single file, no external references.

## Iteration 2 — what changed

- **Left-aligned layout.** The page column is anchored to the left margin
  (desktop and phone) instead of centred. Alignment change only — the same
  quiet sans/hairline system, so the reading column starts where the eye
  expects a document to start.
- **Pinned top bar.** A sticky bar under the header now holds the question
  finder: Subject, Stream (AA/AI, maths only), Level (SL/HL), Unit, Topic
  (`1.2`, `3.4`, `5.2`, `A.1`…), Paper, Difficulty, Status, and Era, plus a
  live “N in set” count and a **View questions** button. Subject/Stream/Level/
  Unit/Topic changes navigate straight to the matching topic list; Paper/
  Difficulty/Status/Era just re-filter the current list (and the practice
  prev/next set). The filter chips on the question list stay in sync with
  the top bar. On a phone the bar becomes one horizontally scrollable row.
- **Tabs under the top bar.** Subjects · Topics · Questions · Practice, with
  the current view underlined, so the hierarchy reads top bar → tabs →
  content.
- **My subjects picker.** Home now leads with “My subjects”. The picker
  (header button or “Choose subjects”) lets you build your combination —
  e.g. English A (Literature or Language & literature) SL/HL, French/
  Spanish/German B or ab initio, Hindi B only (no ab initio exists), Maths
  AA or AI at SL/HL, Economics, Business management, Physics, Chemistry,
  Computer science, Psychology, Biology — up to 6, the usual diploma load.
  Persisted in `localStorage` (`style-b-mysubjects`). My subjects appear
  first as an optgroup in the top-bar Subject selector, lead the home page
  as tappable cards (level + topic/question counts, × to remove), and set
  the level used when you open that subject. A sample default combination
  (Maths AA HL, Physics HL, English A SL, French B SL) is seeded on first
  run so the layout is visible immediately.
- **Full practice for every question.** Opening any card lands in the same
  complete practice view: full provenance (`May 2023 · TZ2 · Paper 1 ·
  Q4(a)(ii) · 3 marks`), topic code, bookmark, and per sub-part — an
  **answer/working textarea**, **reveal-markscheme**, and **Got it / Missed**
  self-marking. Answers, revealed markschemes, per-part marks, and bookmarks
  all persist in `localStorage` (`style-b-answers`, `style-b-revealed`,
  `style-b-partmarks`, `style-b-bookmarks`) and survive reload. The practice
  footer counts both marked and answered parts; list cards show an
  “✎ n/m answered” tag when you have typed anything.
- **Organisation.** Top bar (find) → tabs (where am I) → content. “Needs
  attention” (weakest topics) stays on home but now sits below My subjects
  and the stats line, so your combination leads and weaknesses support it.

## How the picker and top bar work

- **Picker:** grouped by IB group; each row has an SL/HL segmented control
  (single-level subjects show their one level) and an Add/Added toggle.
  Changes save immediately; the 7th subject is refused with a note. Esc,
  backdrop click, or Done closes it and returns focus to the opener.
- **Top bar:** Subject lists My subjects first, then the other in-scope
  subjects, then later subjects (disabled). Stream (AA/AI) only appears for
  maths and switches AA↔AI. Unit lists syllabus sections for the subject;
  Topic lists codes in that unit for the current level (HL-only topics
  hidden at SL). **View questions** opens the list for Topic = All topics if
  no single topic is chosen. Era filters by the year in each question’s
  provenance (found by regex, so `Nov 2022 · …` matches 2022).

## Rough edges (known, sample-data limits)

- Topic/question counts, provenance, stems, and markschemes are plausible
  sample data. Several subjects use a short placeholder topic tree, and
  topics with no sample question fall back to same-subject questions so the
  demo never dead-ends — the provenance line on each card shows the source.
- Answers/marks/bookmarks persist per browser profile on this device only
  (no accounts/sync). Clearing site data resets them, and the seeded My
  subjects default returns.
- The phone top bar scrolls sideways by design; the sticky header is tall
  there. Worth your eye: is scroll-row acceptable, or should phone collapse
  the finder behind a “Find questions” disclosure?
- Maths AA/AI are modelled as two subjects with an AA/AI Stream switch in
  the top bar rather than one subject — simpler, but the picker lists them
  as separate rows.

## Design rationale (5 bullets)

- **One question per screen width.** Home → subject → topic → questions →
  practice is a single narrowing path, so the current job is always obvious
  and there is nowhere else to get lost.
- **Hairlines over boxes-within-boxes.** Separation comes from 1px borders and
  whitespace, not shadows, gradients, or coloured panels — the page reads as
  a quiet document, which suits long past-paper stems.
- **Provenance is the metadata that matters.** Every question card leads with
  `May 2023 · TZ2 · Paper 1 · Q4(a)(ii) · 3 marks` in mono, so trust and
  exam relevance are visible before the stem, not buried in a footer.
- **Progress is shown, not gamified.** Five quiet dots per topic and a
  "Needs attention" strip on home (weakest topics first) surface what to do
  next without streaks, badges, or celebratory animation.
- **Practice is part-by-part.** Each sub-part reveals its own markscheme and
  takes its own Got it / Missed mark, mirroring how marks are actually lost —
  one part at a time — with bookmarking available wherever a question appears.

## How minimalism was kept while features stay

- **Features:** subject search (`/` focuses it from anywhere), pinned finder
  top bar, My subjects combination picker, SL/HL level switch with HL-only
  topics hidden at SL, filter chips (paper / difficulty / status, with
  counts) synced to the top bar, per-part answer spaces + markscheme reveal
  + Got it/Missed, bookmarks, weakest-topic shortcuts, dark mode — all
  persisted locally.
- **What was cut to pay for them:** no sidebar, no dashboard widgets, no
  illustrations, no icon set beyond text glyphs, no decorative colour — status
  is the only other colour used, and only as small dots/labels.
- **Hierarchy does the work:** small-caps section labels, mono codes in soft
  accent pills, and one dark "pressed" state for chips/buttons mean the eye
  groups things without extra chrome.
- **Phone collapse** is structural: rows stack, progress dots and counts
  hide, the top bar scrolls sideways, filter rows scroll horizontally, and
  tap targets stay full-width.

## Feedback questions for the user

1. **Top bar density:** the pinned finder (Subject → Era) is powerful but
   tall, especially on a phone where it scrolls sideways. Keep it always
   visible, or hide the secondary filters (Paper/Difficulty/Status/Era)
   behind the question-list chips on small screens?
2. **My subjects first:** home now opens with your combination before search
   and all subjects. Is that the right lead for a daily-practice habit — or
   should search / “continue where I left off” outrank it?
3. **Answer spaces:** every sub-part now has its own autosaving working box.
   Does typing answers inside the bank feel like real practice, or would you
   mostly write on paper and just want Got it/Missed + markscheme?
4. **Left-aligned calm vs. centred focus:** iteration 2 anchors everything
   to the left margin. Does the long empty right edge on desktop feel
   intentional and document-like, or wasteful next to the other variants?

## Screens covered

1. Subjects home — My subjects lead, then all 6 IB groups; in-scope subjects
   (English A SL/HL; French/Spanish/German B + ab initio; Hindi B, no ab
   initio; Maths AA/AI all levels; Economics, Business management; Physics,
   Chemistry, Computer science, Psychology, Biology) clickable, the rest
   muted as "Later". Search + `/` shortcut.
2. Subject + topic tree — SL/HL segmented switch, syllabus-version note,
   topic codes (`5.2`, `A.1`), counts, progress dots.
3. Question list — top-bar finder + filter chips (paper, difficulty, status,
   era); provenance cards with answered/bookmarked tags.
4. Practice — stem + sub-parts, per-part answer space, markscheme reveal,
   Got it/Missed, bookmark, prev/next within the filtered set; all persisted.
5. Progress strip — weakest topics on home (and a progress bar per subject).

Sample data only. No real past-paper content is reproduced.

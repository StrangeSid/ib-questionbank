# IB Question Bank — Draft E: Focus mode

Throwaway single-file prototype (`index.html`, open via `file://`, no build step, no external assets/CDN/fonts) for visual/UX feedback. All 30 questions are **invented sample data** — every question carries a `SAMPLE` tag, provenance lines are illustrative, and nothing here is a real past paper.

## How to open

Double-click `index.html` or open it in any browser. Keys: `/` focuses search, `Enter` in search jumps to the first matching question, `←`/`→` move through the queue (outside text fields), `Esc` clears search / closes the picker. Theme, subject combination, filters, current question, working-box text, reveals and self-marks persist in `localStorage` (`focusE-theme-v1`, `focusE-state-v1`) — this browser only.

## The idea

One question on screen. Almost no chrome. The question *is* the page.

- **Slim top bar (the only chrome):** `[Subject ▾] [Unit ▾] [Topic ▾ e.g. 5.2] [All/SL/HL] [Paper ▾] [Difficulty ▾]` + **[My subjects]** picker button + theme toggle. Below it, a quiet second line: queue position (`Question 4 of 12 · 5.2 Integration · May 2023 TZ2 P1 Q4 · 7 marks` + `SAMPLE` tag), the three view links (`Practice · Topics · Progress`), and search. A 3px accent line under the bar shows queue position.
- **Practice view:** stem large (28px), sub-parts with mark counts, **one working box for the whole question** (deliberately single, unlike per-part boxes — planning and working live together), per-part `Reveal markscheme`, per-part **Got it / Missed** self-mark (marking auto-reveals that part's scheme), a status chip summarising the question (`Got it` / `Missed` / `Missed · some got it` / `In progress`), then `← Previous` / `Next question →`.
- **My subjects picker** (full-screen sheet, one tap from the top bar): tap SL/HL chips per subject. Sets what the top-bar subject list offers and the default level per subject; persisted. Rules baked in: English A Literature and Language & Literature are separate SL/HL subjects; French/Spanish/German appear as **B (SL/HL)** and **ab initio (SL only)**; **Hindi B only — no ab initio**, stated on screen as deliberate; Maths AA and AI are separate subjects, all levels; Economics, Business Management, Physics, Chemistry, Computer Science, Psychology, Biology all present. Sample default combination (Maths AA HL, English Lang&Lit HL, Biology HL, Economics SL) is offered with a one-tap reset.
- **Topics view (bare on purpose):** plain unit → topic list for the top-bar subject. Each row shows the syllabus code, sample-question count under the current level filter, your got/missed counts, and a dot (green got it / orange missed / split both). Tap a row → that topic's queue loads in Practice. Typing in search (top bar) filters topics and lists matching questions, each tappable. Topics with no sample questions say so honestly instead of hiding.
- **Progress view (one screen):** counts (questions tried / parts got / parts missed) for the top-bar subject, weakest topics first (ranked by Missed parts, got/missed bar, `Practise →` jumps straight in), then solid topics. Sample seed marks are loaded on first run so the screen can be judged — labelled as such, with a `Clear all local progress` button.

Sample coverage: 30 invented questions across Maths AA (8) and AI (2), both English A courses, French/Spanish/German B + ab initio, Hindi B, Economics (2), Business, Physics (2), Chemistry (2), Computer Science, Psychology, Biology (2). Topic maps exist for every subject in the picker even where a topic has no sample question yet.

## Design decisions

- **Palette:** neutral warm grey + ink + **one accent** (burnt orange `#a34a24` light / `#e0955f` dark). Green is reserved purely for "got it" semantics. Light `--bg #f6f4ee`, panel `#fffdf8`. Dark is soft warm charcoal (`#242320` bg, `#2d2c28` panel) — deliberately not pure black.
- **Type:** system sans stack only (no webfonts, per draft constraints), generous scale: 17px base, stem ~28px/1.45, parts ~18px. Hierarchy comes from size and weight, not boxes.
- **Layout:** single centred column, max-width 760px, hairline dividers between parts instead of cards around everything. The markscheme is the one boxed element (panel + accent left rule) so it reads as "the answer key" at a glance. No shadows on the practice surface; the picker sheet and toast are the only elevated elements.
- **Phone-first header:** on narrow screens the filter controls drop to their own horizontally scrollable row (brand + My subjects + theme on row one), search goes full-width, and tap targets stay ≥38px. No horizontal page overflow at 390px.
- **Motion:** essentially none — instant question swaps, one 3px progress line animates its width. (A fade-in was tried and removed: it made headless captures illegible and adds nothing to a practice instrument.)
- **Persistence:** theme (`focusE-theme-v1`); everything else in `focusE-state-v1` — subject combination, filters, view, current question, per-question working-box text, reveals, and per-part marks. Seeded sample marks are flagged (`seeded:true`) so they're distinguishable and clearable.

## Deliberately left out

- **No timer.** Focus mode is untimed by design; a clock is pressure this draft is testing *against*.
- **No per-part answer boxes.** One shared working box even for multi-part questions — one of the three feedback questions below.
- **No diagrams/images, no maths typesetting** (unicode ∫ π ² √ ≤ only), no formula booklet, no test builder, no bookmarks/review queue, no accounts/sync/export. Progress shows the top-bar subject only, not a cross-subject dashboard.
- **No search-as-you-type in Practice** (Enter jumps to the first match; in Topics, typing filters live). No reveal-all button — reveal is per part.
- **Level segment disables levels you haven't picked** for that subject in My subjects (e.g. HL greyed out for an ab-initio-only combination) rather than offering a queue you can't use.

## Known rough edges (expected in a draft)

- Syllabus codes, topic names and counts are plausible samples, not verified against current subject guides.
- Markscheme text is plain and sometimes teaches the slip ("watch the pairing…") — real markschemes won't sound like this; it's sample scaffolding.
- Hindi B sample is glossed in English (Devanagari passage + English translation) because a draft shouldn't fake fluency.
- The phone filter row scrolls horizontally; off-screen filters (Difficulty) are discoverable only by swiping the row. Watch whether that reads as intentional on a real phone.
- Search is substring over stem/parts/topic/paper/subject — no stemming, no ranking. `Progress` follows the top-bar subject, which surprises if you marked work in another subject and forgot to switch.
- Working-box text persists per question but is never graded or exported; clearing it means selecting and deleting by hand.
- Two subtle behaviours worth knowing: changing Subject resets Unit/Topic and picks your preferred picked level; tapping a topic in Topics sets Unit+Topic filters (so the empty-queue state appears honestly for topics with no sample questions, with a `Show all topics` reset).

## Questions for your feedback

1. **One working box vs per-part boxes:** does a single shared box keep long multi-part questions calmer, or do you lose track of which answer belongs to which part when checking?
2. **Chrome weight:** is Practice + Topics + Progress enough navigation in the slim second line, or does the top-bar filter row (six controls) already feel like too much before you've seen a question? Would you accept filters living one tap away (behind a single `Filters` button) in exchange for an even quieter bar?
3. **Marking grain:** per-part Got it/Missed with a summarised question chip — right level of bookkeeping for "know what you know", or should marking be per question only (faster) / should Missed parts automatically queue a retry at the end of the session?

## Validation done for this draft

Opened via `file://` in headless Chrome and Firefox — shipped file untouched; all interaction tests ran on injected-script temp copies in the OS temp dir.

- **Screenshots inspected:** desktop 1280×950 light + dark (practice), desktop Topics, desktop Progress, desktop subject picker, phone 390×1400 light + dark (Firefox headless). All rendered with correct contrast in both themes; no horizontal overflow at 390px or 756px.
- **Scripted click-path (Chrome headless, temp harness copy):** initial queue `Question 1 of 8 · 5.2 Integration · May 2023 · TZ2 · P1 Q4 · 7 marks`; Reveal markscheme → scheme visible with expected text; Got it → `localStorage` marks updated (`aa-int1: ["got","got"]`), chip reads `Got it`; working-box text persisted per question and cleared correctly on Next; Next → `Question 2 of 8`; Topics view → tapping row `5.2` loaded `Question 1 of 2` with Topic filter set to `5.2`; picker → toggling French B HL persisted (`french-b:HL` in `focusE-state-v1`) and the top-bar subject list gained `French B (HL)`; search `Integration` + Enter jumped to the 5.2 question under Maths AA; theme toggle persisted `dark` to localStorage; Progress showed stats `3 / 4 / 1`, weakest topic `5.1 Differentiation`, and solid-topic lines; `/` focused search. No-overflow assertion passed (`scrollWidth ≤ innerWidth`).
- **Second click-path:** topic with no sample questions (`1.1`) → honest empty-queue state; its `Show all topics` reset restored `Question 1 of 8`; Difficulty `Stretch` filter → `Question 1 of 3`; `→` arrow key advanced the queue; SL segment correctly disabled when only HL is picked for the subject.
- **Static checks:** `node --check` clean on both inline scripts; grep for `http://`, `https://`, `<link`, `@import`, `url(`, `src=` — none. File is 1025 lines / ~72 KB, single self-contained HTML.

**Defects caught and fixed during validation:** (1) a systematic `"]},` typo (missing `]` closing each `parts` array, 28 occurrences + 2 variants) that made the whole script unparseable — found via `node --check`, rendered page was blank before the fix; (2) view re-renders after Reveal/Got it/Next appended a second copy of the question instead of replacing it (stale duplicate DOM, duplicate IDs) — fixed by clearing `main` at the top of each view renderer, then re-verified by the harness (`schemeVisible`, chip text, per-question working box all correct); (3) a wrong stated answer in the `aa-int2` sample (volume `32π/3` corrected to `8π`, with the method line cleaned up); (4) header bar too narrow at desktop widths (Difficulty control clipped off-edge at 1280px) — widened to 1240px; (5) phone header squeezed the subject select — controls now take their own full-width scrollable row; (6) removed the fade-in animation after headless captures showed it mid-flight (illegible in captures, no benefit in use).

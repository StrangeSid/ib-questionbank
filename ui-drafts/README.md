# IB Question Bank — UI Draft 2 (Style A, iteration 2)

Throwaway single-file prototype (`index.html`, open via `file://`, no build step, no external assets) for visual/UX feedback before anything is polished into a real frontend. All questions, counts, formulae rows and progress numbers are **invented sample data** — invented stems say so, and nothing here is a real past paper.

## How to open

Double-click `index.html` or open it in any browser. Keys: `/` focuses search (bank search from most views), `Esc` clears search, `d` toggles dark mode (outside text fields). Theme, bookmarks, self-marks, reports and your subject combination persist in `localStorage` (`ibqb-theme-v1`, `ibqb-state-v1`, `ibqb-combo-v2`) — this browser only. Top-bar filters are session-only (not persisted).

## The eight views

| Nav | What it shows | Draft behaviour |
|:--|:--|:--|
| `[ subjects ]` (home) | All 6 IB groups as cascading rows: group headers, subject code, levels, sampled count, `in scope` / dashed `coming` tag. Overall ASCII progress bar + review-queue count. Search filters subjects (try `hindi`, `ab initio`). | Clicking an in-scope subject opens its Subject page. Group 6 (arts/elective) is an honest empty slot. Hindi correctly has **no ab initio row**. |
| `[ subject ]` | Syllabus topic tree for the chosen subject: unit → topic folds (`[+]`/`[-]`), syllabus codes (Maths `1.1`,`5.2`; Physics `A.1`…), `[ HL ]` tags, sampled counts, attempted bar. Level/course switch (SL/HL, AA/AI via subject choice, B SL/B HL/ab initio) + syllabus-era toggle. | Per-topic buttons: jump to filtered bank, practise that topic's first sampled question, or pre-tick it in Test Builder. |
| `[ question bank ]` | Filter row (level SL/HL/both, paper select, difficulty, status) + search. Cards lead with provenance: `May 2023 · TZ2 · Paper 1B · Q4(a)(ii) · 3 marks · SL 5.2` style line, then title, stem, pills (subject/paper/difficulty/era/status Right/Wrong/Not done) and ★ bookmark state. | Filters/search are live. Bookmark toggles persist and feed the Review queue. `practise →` loads that question in Practice. |
| `[ practice ]` | One question: shared stem box, sub-parts `(a)(i)/(ii)…`, per-part answer textarea, per-part `[ reveal markscheme ]`, `[ ✓ got it ]` / `[ ✗ missed ]` self-mark, bookmark, `report reflects/typo` flag, prev/next, elapsed timer, per-question ASCII bar. | Revealing and self-marking auto-show that part's scheme. Self-marks persist, recolour the bank status, and Missed parts join the Review queue. Report flag is saved locally with a timestamp line. |
| `[ by paper ]` | Session/paper table (May/Nov × TZ × Paper, question ref, marks, done state) for the selected subject. | Subject select dims other subjects' rows; `[ open → ]` loads the question in Practice. |
| `[ test builder ]` | Topic tick-list (`[ ]`/`[x]`) for a subject, HL-only inclusion toggle, target-marks select, live totals (topics / pool / drawn questions+marks / estimated time). | `[ generate test ]` produces a fake-draw list (seed-free round-robin over ticked topics, ~4 marks each) and can hand off to Practice. |
| `[ progress ]` | Per-topic table: ASCII bar, Right/Wrong/Ungraded/Remaining counts; weak topics (sample rule: ≥8 wrong, or ≥35% of attempted) flagged red `weak — review first` and sorted to top. Overall bar + counts. Review queue list below. | Subject select re-renders; Review queue = bookmarked ∪ Missed, each row opens in Practice. |
| `[ formulae ]` | Folded booklet sheet per in-scope subject (formula / meaning / notes rows). | Placeholder rows where the real official booklet text will land later. |

Subject coverage represented (sample trees for every one): English A SL/HL; French, Spanish, German (B + ab initio levels shown); Hindi B only; Maths AA and AI SL/HL; Economics and BM SL/HL; Physics, Chemistry, Computer Science, Psychology, Biology. Group 6 is shown as `coming`.

## Design decisions + ib-workspace traits adapted

Copied from the ib-workspace shells (`CHECKLIST_SHELL.html`, `NOTES_SHELL.html`, `DIAGNOSTIC_SHELL.html`, `Exam Syllabus/index.html`) rather than inventing a generic SaaS look:

- **Palette (light, verbatim):** `--bg #f3f1e8`, `--panel #fbfaf4`, `--ink #14130d`, `--dim #6c695b`, `--line`, `--hair #bdb9a7`, `--hl #e7e4d5`, `--accent #0e6b33`, `--warn #8a3b2e`.
- **Dark mode (new, first-class):** `--bg #151613`, `--panel #1d1f1b`, `--ink #ece9da`, `--line` flips to ink, `--accent #67c48d`, `--warn #e58a6d`, warm dark greens instead of blue-grey. Toggle is `[ dark mode ]`/`[ light mode ]` in the top nav, persists in `localStorage`, respects `color-scheme`.
- **Type:** `ui-monospace` stack everywhere, 13.5px body, `>` prompt + dim suffix H1, uppercase letter-spaced `.path`/`.meta` lines — exactly the shell's header grammar. No webfonts.
- **Layout:** single left-aligned column, `max-width: 900px`, `margin: 0` (not centred), 32px page padding, collapsing to 14px under 560px.
- **Chrome:** square corners (`border-radius: 0`), 1px ink borders with hairline dividers, hover = invert (ink bg / paper text), accent outline on focus. The shell's pack-nav becomes the view nav (`[ subjects ] [ subject ] …`), current view in accent.
- **Progress:** ASCII bars `[################........]` (24 cells) in the header status row and progress table — the shells' signature, not a rounded progress bar.
- **Folds:** native `<details>` unit → topic cascade with `[+]`/`[-]` pseudo-markers, counts right-aligned, `[x]` style tick boxes in Test Builder (from the checklist shell).
- **Search:** `/` hotkey focusing the active search box (from NOTES/DIAGNOSTIC shells), `Esc` clears.
- **Cards/tables:** provenance in small uppercase dim text (from diagnostic `.qmeta`), left callout rules for stem/markscheme (from `.callout`/`.exam`), hairline table rows (from index hub).
- **Motion:** intentionally none beyond instant folds/hover inversion — matches the source aesthetic; flagged as a feedback question below.

## Iteration 2 — what changed (Style A direction)

Draft 1 kept the ib-workspace identity but was terminal-cryptic and cluttered. Iter2 keeps mono/cream/square borders, but reorganises everything into boxed panels with plain labels and bigger targets:

- **Pinned top bar (global, sticky, all views):** Subject · Unit · Topic · Level · Paper · Difficulty · Status · Syllabus era, plus `[ Reset filters ]`, `[ Show questions ↓ ]` and a live match count. Subject is an `<optgroup>` list: **★ My subjects first**, then the rest, plus `All subjects`. Unit lists the chosen subject's units; Topic lists real codes (`5.2 — Integration and area`, `A.1 — …`). Changing any of it re-filters the bank instantly, updates the breadcrumb, and re-pools Practice (below). Era works now: `Current · 2021`, `Current · 2025 outline`, `Old · pre-2014` (legacy honestly returns 0 sampled questions). The bank view keeps its own small filter row too — both rows stay in sync.
- **“You are here” breadcrumb** under the tabs: e.g. `Question bank › Maths AA › SL › 5.2 — Integration and area`, updated on every filter/view change. Current tab is a filled black box with a sub-label (`search & filter`, `answer + markscheme`…); tabs are a tidy 4×2 grid (2 columns on phones), ≥44px tall.
- **Boxed everything:** top bar is a 2px-bordered panel; home panels (`★ My subjects`, `All subjects`), question cards, practice parts, syllabus units and the picker rows are all bordered boxes on the panel colour. Buttons grew to 36–44px targets; `[ ]` brackets remain only as a light brand tic on actions, labels themselves are plain words.
- **Practice honours the filter:** prev/next steps through the *currently filtered* set (`question 1 of 1 in the current filtered set · 10 sampled total`), and if your current question falls outside a new filter you are moved to the first match. Answer boxes, per-part `[ reveal markscheme ]`, Got it/Missed, bookmark and report all keep working (iter1 fixes retained).

### My subjects — combination picker

`[ ★ My subjects (n) ]` in the top bar (or `[ Choose / change my subjects ]` on Home) opens a modal listing every in-scope subject with a tick-box and a level dropdown:

- English A: SL/HL · French/Spanish/German: ab initio / B SL / B HL · **Hindi: B SL/B HL only — no ab initio option exists** · Maths AA: SL/HL · Maths AI: SL/HL · Economics, BM, Physics, Chemistry, Computer Science, Psychology, Biology: SL/HL.
- `[ Save my subjects ]` persists to `localStorage` (`ibqb-combo-v2`); `[ Clear all ]` empties it. First-run default is a sample 6: English HL, Maths AA SL, Physics HL, Chemistry SL, Economics SL, French B SL — change it freely.
- Effect: Home leads with a boxed **★ My subjects** card grid (your level, sampled counts, `Topics` / `Questions` / `Practise` buttons per card); the top-bar Subject dropdown puts your subjects in a ★ optgroup first; picking one there also adopts your saved level.

### Feature map (where things live now)

| Layer | Controls | Drives |
|:--|:--|:--|
| Top bar (always visible) | subject, unit, topic, level, paper, difficulty, status, era, reset, match count | bank list, practice pool, breadcrumb, subject tree scope |
| Tabs | Subjects · Subject & topics · Question bank · Practice · By paper · Test builder · Progress · Formulae | the eight views (unchanged set) |
| Home panels | My subjects cards, all-subjects search + group lists | jump into a subject/bank/practice at your level |
| Picker modal | tick + level per subject, save/clear | home pinning, top-bar ordering, `localStorage` |

## Known rough edges (expected in a draft)

- Syllabus codes, topic names, eras and counts are plausible samples, not verified against current subject guides — trees are layout stand-ins per subject.
- Practice timer runs whenever Practice is opened and never resets per question; per-part answer textareas are not persisted (marks/bookmarks/reports are).
- Self-mark summary in the bank collapses a question to Right/Wrong (any Missed ⇒ Wrong) — real product may want per-part granularity.
- Maths AA/AI are separate subjects (not a course switch on one page). The top-bar Level list always offers SL/HL generically alongside subject-specific levels (ab initio / B SL / B HL) — slightly redundant on language subjects.
- Top-bar Subject defaults to the current subject, so the bank opens drilled to one subject (2 sampled SL Maths questions) rather than showing all 10 — use `All subjects` there to widen. The duplicate bank filter row and the top bar can disagree in *presentation* (both sync values, but the bank row lacks unit/topic/era).
- My-subjects cards show sampled counts only; there is no per-subject progress bar on the card yet, and Group 6 cannot be picked (not loaded).
- Test Builder draw is deterministic round-robin with a flat ~4-mark assumption — no real sampling, traps for HL-only at SL handled only by the include toggle.
- Progress numbers are hard-coded samples keyed by topic code; overlapping codes across subjects (e.g. `1.1`) reuse the same sample row.
- Tables scroll horizontally on phones; subject rows wrap but provenance lines are long on narrow screens — worth eyeballing at 360px.
- No images/diagrams, no formula rendering beyond plain text, no account/sync — all deferred until the design is signed off.

## Questions for your feedback

Iter1 questions (density, mono-everywhere, dark palette, practice flow, nav weight) are partly answered by this iteration — boxed panels + plain labels + pinned filters were the direction you picked. New questions:

1. **Top bar weight:** eight selects pinned on every screen — is that the right amount always-visible, or should some (era/status) hide behind a “More filters” expander? On phones it stacks to full width — acceptable, or collapse to a `[ Filters ]` sheet?
2. **Bank default scope:** with the top bar on Maths AA you open the bank seeing only that subject's questions. Right default for revision, or should the bank always open on “All subjects” and the top bar only drill when you touch it?
3. **My subjects placement:** picker as a modal + pinned home cards — good, or would you rather a dedicated “My subjects” tab/page you can revisit? Should cards show progress/weak topics per subject?
4. **Boxes vs density:** boxed cards/panels read friendlier but show fewer questions per screen. Acceptable trade, or tighten card padding once the style is chosen?
5. **Tabs 4×2:** the eight views as a two-row tab grid under the top bar — clear enough, or merge any (e.g. Formulae into Subject page, By paper into Bank)?

## Validation done

**Iter2:** headless Chrome via `file://` (1280px): home light + dark, picker modal, topic-filtered bank (`5.2` → 1 card, breadcrumb updated), topic-filtered practice (`question 1 of 1 in the current filtered set`); headless Firefox at true 390px for phone (top bar stacks, tabs 2-column, ★ Maths shown in Subject select). Scripted click-paths in temp copies (shipped file untouched): (a) picker — ticked Spanish, set B HL, unticked Chemistry, Save → `localStorage` `ibqb-combo-v2` = `{english:HL, french-b:B SL, spanish:B HL, maths-aa:SL, economics:SL, physics:HL}`, count 6; **reloaded the shipped file in the same browser profile → Spanish B HL card present on Home, Chemistry gone, count still 6** (persist verified); (b) top bar — Unit=Calculus + Difficulty=medium → match count 1, Practice pool 1-of-1 (this caught a stale-render bug: entering Practice by tab didn't re-render, fixed by re-pooling on tab entry; re-test passed). `grep` for external refs (`http`, `<link`, `src=`) = 0. Defects fixed this iteration: uneven tab wrap (now a 4×2 grid), duplicate `selected` subject options (My subjects excluded from the All group), stale practice count on tab entry.

**Iter1 (kept for history):** Chrome desktop + Firefox 390px screenshots inspected; practice Got-it persistence caught/fixed a scheme-hide re-render bug; single-file/no-external-refs confirmed.

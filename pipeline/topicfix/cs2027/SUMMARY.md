# CS FA2027 realignment — SUMMARY

User request: CS questions must align to the FA2027 subject guide; filter and prune old-syllabus content. Deployed CS now carries **2027 codes only**.

2027 tree source: official CS guide (first assessment 2027), syllabus roadmap pp.26–27 + understanding statements, fetched from the local catalog mirror (`Computer-Science-Syllabus-Guide.pdf`, brilliantlearning). 25 subtopics: A1.1–A4.4 (Theme A), B1.1–B4.1 (Theme B). HL-only codes: A1.4, A3.4, A4.2, A4.3, B3.2, B4.1.

## Audit verdicts (283 records)

- **ALIGN 181** → kept, recoded to 2027 subtopic(s) (≤2, genuine spans only)
- **PARTIAL 32** → pruned (some 2027-matching content but core old-only: minority-part hit, cross-area weak hit, or HL-only content on an SL record)
- **PRUNE 70** → pruned (no 2027 counterpart)

Rule (documented in `audit_align.py`): lexicon scoring per 2027 subtopic built from guide understandings over stem+parts; ALIGN requires score ≥2, dominant (stem hit or ≥half parts, incl. any-home record-level dominance), old-code home-set consistency (or strong cross-area score), and level match (HL-only code on SL record → PARTIAL). 11 marginal records decided by documented overrides after reading parts individually.

## Kept / pruned per old code (record counts; multi-code records counted per code)

| Old | Kept | Pruned | | Old | Kept | Pruned |
|---|---|---|---|---|---|---|
| 1.1 Systems in orgs | 0 | 18 | | A.4 Further DB models | 6 | 0 |
| 1.2 System design | 2 | 19 | | B.1 Basic model | 8 | 13 |
| 2.1 Computer org | 31 | 7 | | B.2 Simulations | 0 | 13 |
| 3.1 Networks | 21 | 2 | | B.3 Visualization | 0 | 6 |
| 4.1 General principles | 4 | 1 | | B.4 Comm. modelling | 7 | 2 |
| 4.2 CT/program design | 24 | 2 | | C.1 Creating the web | 0 | 17 |
| 4.3 Intro programming | 13 | 5 | | C.2 Searching the web | 0 | 7 |
| 5.1 Abstract data structures | 28 | 0 | | C.3 Distributed web | 0 | 13 |
| 6.1 Resource management | 13 | 1 | | C.4 Evolving web | 0 | 8 |
| 7.1 Control | 8 | 2 | | C.5 Analysing the web | 0 | 5 |
| A.1 DB basics | 10 | 1 | | C.6 Intelligent web | 0 | 6 |
| A.2 Relational model | 15 | 2 | | D.1 Objects concept | 7 | 1 |
| A.3 Further DB mgmt | 6 | 1 | | D.2 OOP features | 6 | 1 |
| | | | | D.3/D.4 Program development | 12 / 9 | 1 / 0 |

New-code distribution (181 records): B2.4×22, A1.2×20, B3.1×20, A1.3×17, A4.3×16, B2.2×16, A1.1×13, A3.2×12, A2.1×10, B2.3×10, B4.1×10, B1.1×6, A2.3×5, A3.4×5, B2.1×5, A2.4×4, A3.1×3, A3.3×2, A2.2×1, A4.1×1 (20 of 25 tree codes used).

## Examples pruned (why obsolete)

- Old C.1/C.4 web science: HTML/CSS site templates (BuildYourWebSite), surface/deep/dark-web essay — web authoring/web-science removed from 2027.
- Old B.1/B.2/B.3 modelling & simulation: spreadsheet finance models, bread-shop/sea-ice simulations, visualisation — no 2027 counterpart.
- Old 1.1/1.2 systems in organizations: stakeholders, changeover/implementation methods, prototyping for requirements — removed (2027 has no systems-lifecycle topic).
- Old 4.3 "features of a computer language", "fundamental operations add/retrieve" — pre-programming framing; no such understanding in 2027 B2.1.
- SL records on compilers → PARTIAL: translation is HL-only (A1.4) in 2027.

## Examples remapped old → 2027

- 2.1 truth tables / logic diagrams → A1.2; 2.1 fetch–decode–execute/buses → A1.1
- 5.1 stacks/queues/arrays → B2.2; linked lists/BST (HL) → B4.1; recursion/trace (HL) → B2.4
- 6.1 scheduling/virtual memory, 7.1 control (HL) → A1.3
- A.x databases → A3.2 design / A3.3 SQL; A.4 data warehouses & mining (HL) → A3.4 (+A4.3 techniques)
- B.4 ANN / genetic algorithms (HL) → A4.3 (genetic algorithms = A4.3.7)
- D.x OOP → B3.1 (single class); D.4 LinkedList development (HL) → B4.1

## Apply

- Backup: `data/master/questions.jsonl` → `data/backup-prefixed/pre-cs2027/questions.jsonl` (sha256 `44ea6315…` pre, `d37cdcbb…` post; non-CS lines byte-identical).
- Aligned records: `topic_codes` := 2027 codes, `topic_history` appended `{from, to, source: "cs2027-realign"}`.
- Pruned 102 records removed from master, archived full in `data/topicfix/cs2027_pruned.jsonl` (with `_cs2027_verdict`). Audit trail: `data/topicfix/cs2027_audit.tsv`.
- Titles: CS section of `site/tools/topic_titles.json` replaced with 2027 roadmap titles (25 codes).
- Regen: `convert_master.py` (29732 questions == master; CS 181), `build_search_index.py`, `validate_site.py` RESULT OK (exit 0). Restaged `site/` → `deploy/staging/`.

## Verify + deploy

- Local (staging via headless Chrome/CDP, `verify_cs.js`): CS topics page shows only 2027 codes/titles, 181 questions · 20 topics, no Unmapped row; search "packet switching" hits CS; search "dark web" (pruned old-only) → no CS hits. Screenshot `/tmp/cs2027-topics.png`.
- Deployed: `npx wrangler pages deploy staging --project-name ib-questionbook --branch main` → https://1caa3a43.ib-questionbook.pages.dev (deployment `1caa3a43`). Live re-verified with same script (all PASS, screenshot `/tmp/cs2027-live-topics.png`).
- Remaining CS count live: **181**.

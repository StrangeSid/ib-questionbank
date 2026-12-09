# Question mapping schema (all lanes MUST use)

Discovery ONLY from local index: `~/ib-resource-scraping/store/index.sqlite`
(`remote_files`/`fts`) + `manifests/*.json`. **Never Vercel/API calls.**
Download PDFs from index URLs (reuse `~/ib-resource-scraping/ib_scrape` connectors
where Cloudflare clearance is needed; rate-limit; expect mirror duplicates —
dedup by `(session, subject, level, paper, tz)` + file hash).
Order: **most recent session first → older**. Current-era sessions first (see
`syllabus-map/`), then older-era papers whose questions still map onto the live
tree (tag `era` honestly; cross-era relevance is a per-question judgment).

## Outputs per lane-group dir `data/mapping/<group>/`
- `questions.jsonl` — one record per question (below)
- `papers.json` — manifest of downloaded docs: filename, subject/level/paper/session/tz,
  url, bytes, sha256, role (paper|markscheme|booklet|statement|resource), paired_with
- `SUMMARY.md` — counts per subject × topic × era, failures/blockers, next-batch order,
  spot-check log (2+ questions read back against PDF text)

## questions.jsonl record
```json
{
  "id": "PHYS-HL-2026-05-TZ1-P1-Q07",
  "subject": "Physics", "course": "HL", "era": "sci-2025",
  "session": "2026-05", "tz": "TZ1", "paper": "1A|1B|2|3",
  "q_no": "7", "stem_text": "...",
  "parts": [{"label": "a", "text": "...", "marks": 3, "command_term": "Calculate"}],
  "total_marks": 7,
  "topic_codes": ["A.2"], "topic_confidence": "high|med|low",
  "difficulty_guess": "core|hard|enrichment",
  "markscheme": {"source_file": "...", "parts": {"a": "..."}},
  "assets": [{"file": "data/corpus/.../p1-q7-fig1.png", "kind": "diagram|table|graph", "for_part": "b"}],
  "source": {"paper_file": "...", "paper_url": "...", "ms_file": "...", "ms_url": "..."},
  "review_flags": ["missing_markscheme", "stem_includes_diagram", "cross_era_map", "low_conf_topic"]
}
```
Difficulty tiers (user-defined, use these exact values):
- `core` — base/easy/fundamental: direct syllabus knowledge, single concept.
- `hard` — demanding: requires concept clarity, multi-step/linked concepts.
- `enrichment` — truly demanding: thorough knowledge, interdisciplinary links, higher-order thinking.
(Parser-heuristic guesses from older batches used easy/medium/hard — remap: easy→core, medium→hard, hard→enrichment, stretch→enrichment.)

Per-question display metadata (web): assessment objective(s) (`ao`: AO1 recall/AO2 apply/AO3 analyse-style per subject), paper (P1/P2/P3 incl. 1A/1B), type (`mcq|short|structured|extended|data_response|essay|case`), difficulty tier above.

Era values: `maths-2021`, `sci-2025`, `sci-2016`, `cs-2027`, `cs-2012`, `eng-2026`,
`eng-2021`, `lang2020`, `lang2013`, `eco-2022`, `eco-2013`, `bm-2024`, `bm-2016`,
`psy-2027`, `psy-2019` (see syllabus-map files).

Topic codes per subject from `syllabus-map/` only — do not invent codes.
Uncertain → `topic_confidence=low` + `review_flags` entry, never silent guesses.

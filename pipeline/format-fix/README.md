# Format-fix lane — case-study / stimulus paragraph reflow (2026-12-17)

Fixes the "wall of text" formatting of long Business Management and Economics
case-study / data-response stems in `site/data/`.

## Root causes fixed

1. **Upstream extractors collapsed all whitespace to single spaces** before
   `data/master/questions.jsonl` was built:
   - `pipeline/eco-bm-psych/{extract.py,segment.py,build.py}` (PyMuPDF fallback
     is now block-based with vertical-gap paragraph breaks; `join_lines` /
     `mkpart` / specimen parsing keep `\n\n` blocks; `build.py` `stem_text`
     uses the structure-preserving cleaner).
   - `pipeline/economics/extract_segment.py` and
     `pipeline/economics-old/extract_old.py` (`clean`/`join`/`mkpart` keep
     structure; old P3 PyMuPDF lines use blocks + gap paragraphs; boilerplate
     stripping no longer eats paragraph breaks).
   - `pipeline/predicted-economics/build_questions.py` (stems/parts/markscheme
     excerpts keep structure; `ms_excerpt` maps normalised probes back to the
     structured source offsets).
   - `pipeline/revisionhub/map.py` (`clean_part_text` and stem resolution use
     `structured_text.reflow_text`; shared-context bodies separated by `\n\n`;
     `![[shared-context:...]]` placeholders are stripped from parts and
     markschemes; `norm_stem()` stays single-line for dedup only).
   - `pipeline/qb6/parse.py` (`html_text` is a block-aware BeautifulSoup
     serializer: `<p>`/`<div>` → paragraphs, `<ol><li>` → numbered-stimulus
     paragraphs, `<ul><li>` → bullet lines, `<table>` → markdown pipe rows,
     inline tags never split lines; table captions kept).
   - `pipeline/pestle/extract_pestle.py` (`norm_text` is block-aware HTML
     rendering with the same paragraph/list/table handling; `parse_merged_ms`
     joins whole chunks with `\n\n`).
   - Shared helper: **`pipeline/structured_text.py`** (`clean_structured`,
     `join_structured_lines`, `reflow_text`). Rules: blank lines → `\n\n`;
     soft wraps joined with a space; `## ` headings and `Text A:` / `Resource 1:`
     / `Extract 1:` / `Source 1:` / `Figure 1:` / `Table 1:` / `[Case Study]` /
     `Case study:` markers stay on their own line; long numbered stimulus
     paragraphs (`1. ...` / raw `1   ...`) → `\n\n` paragraphs, short list items
     stay adjacent with `\n`; bullets → `- ` lines; PDF aligned table rows are
     normalised to markdown pipe rows (with wrapped label fragments merged into
     the row) and blank lines inside tables dropped; page furniture lines
     dropped; PUA glyphs/control chars/dotted leaders stripped.
2. **Site converter flattened every non-CS subject**:
   - `site/tools/convert_slice.py` now uses `clean_structured` (shared helper)
     for all non-CS subjects; CS keeps `clean_preserve` (indentation preserved).
     `clean()` remains only for the single-line usability checks.
   - `site/tools/convert_master.py:scheme_lines()` uses `clean_structured`.
3. **Renderer**: `site/index.html` now renders structured prose blocks in
   practice (stem + parts): `## ` headings (`h4.mdh`), bullet/numbered lists
   (`ul/ol.mdlist`), markdown pipe tables (`table.mdtable`), paragraphs split
   on blank lines; `previewRich` flattens newlines/markdown markers for list
   previews so rows stay single-line. CS path unchanged.

## Regeneration sequence (2026-12-17)

Lane backups are in `data/backup-prefixed/pre-format-fix/<lane>/questions.jsonl`;
master pre-apply backup is `data/backup-prefixed/pre-format-fix-master/questions.jsonl`
(sha256 `3f7b618d66e93f30b564d180383d5954e68aedd38413e22f09c68a144a007540`).

```bash
python3 pipeline/eco-bm-psych/segment.py && python3 pipeline/eco-bm-psych/build.py
python3 pipeline/economics/extract_segment.py build
python3 pipeline/economics-old/extract_old.py build
python3 pipeline/predicted-economics/build_questions.py
python3 pipeline/revisionhub/map.py
python3 pipeline/qb6/parse.py && python3 pipeline/qb6/dedup.py
python3 pipeline/pestle/extract_pestle.py
python3 pipeline/format-fix/apply_text_reflow.py   # master text fields only
python3 site/tools/convert_master.py
python3 site/tools/build_search_index.py
python3 site/tools/validate_site.py
```

All commands exited 0. Lane counts unchanged vs backups:
eco-bm-psych 449, economics 164, economics-old 84, predicted-economics 62,
revisionhub 17,003, pestle 13,727; qb6 5,115 → 5,114 (current parser maps 29
legacy-example pages to `EXM` session instead of the stale `EXEX` keys in the
old mapping; those 29 master canonical qb6 records were left untouched and
reported as `unmatched`).

## Master apply (`apply_text_reflow.py`)

The master is layered (texify, topicfix, english texts, visual assets, cs2027),
so `build_master.py` was not re-run. `apply_text_reflow.py` refreshes only the
text fields (`stem_text`, `parts`, `markscheme`) of master records whose
`canonical_source.lane` is one of the regenerated lanes, field-by-field:
- master value == old lane value → replace with regenerated lane value;
- master value == new lane value → already applied (idempotent rerun);
- master value differs from both (a downstream text layer such as texify
  changed it) → left untouched, counted `skipped_modified`;
- exception: `stem_text` where the only difference is texify `\(\mathrm{...}\)`
  spans — the spans are re-applied onto the newly structured lane text
  (`stem_texmerge`; 2 Economics texified long stems + 41 RH, 22 qb6, 84 pestle
  stems).

Final run: 20,771 records changed; master sha256
`4c86fe82caececa4ee1d736e86b10d54754ea00f022c3e7c7d57181445891cd6`.
Per-lane table, samples and skipped-field counts: `SUMMARY.md`; run history:
`APPLY_LOG.md`.

## Verification evidence

- `python3 site/tools/validate_site.py` → `RESULT OK` (29,747 records == master;
  chunks ≤ 20 MiB; fallback ≤ 5 MiB; no data: URIs).
- Report check: all `bm__*.json` / `economics__*.json` stems > 1000 chars have
  `\n\n` (`zero_para=0` in all 11 files).
- `node site/tools/headless_check.js` against local http.server → `RESULT OK`.
- DOM checks: BM 2025 P1 (`BM-HL-2025-05-TZ1-P1-Q07`) renders `h4.mdh`
  headings, `ul.mdlist` bullets and `table.mdtable` tables; predicted
  `PRED-ECON-M26-HLSL-P2-Q1` and current-era `ECON-HLSL-2026-05-TZ1-P2-Q01`
  render their data tables as `<table class="mdtable">`; revisionhub
  `![[shared-context:...]]` placeholders no longer appear in `site/data/`.
- Screenshots read back: BM case study headings/bullets/paragraphs, predicted
  Economics table with header row and grid.
- Deployed to Cloudflare Pages `ib-questionbook` (branch main), deployment
  https://bba74504.ib-questionbook.pages.dev; live `exams.sidevv.xyz` verified
  with cache-buster (index has `mdtable`/`renderStemHTML`; bm__bm-2024__2.json
  46 long stems, 0 without `\n\n`).

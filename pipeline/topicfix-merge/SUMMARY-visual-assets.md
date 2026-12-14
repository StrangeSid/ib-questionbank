# Visual-assets merge (phase 2) — summary

Master sha256 after: `3f7b618d66e93f30b564d180383d5954e68aedd38413e22f09c68a144a007540` (lines: 29747).
Every new/changed asset entry carries explicit `url=/img/<r2_key>`;
convert_master.py passes `/img/` urls through verbatim.

| group | rows | applied_new | already | assets added | assets replaced | assets dropped | unmatched | subject mismatch | ambiguous | ops |
|---|---|---|---|---|---|---|---|---|---|---|
| visual-languages | 62 | 0 | 62 | 0 | 0 | 0 | 0 | 0 | 0 | {'replace': 34, 'append': 21, 'drop': 7} |
| visual-bio-chem | 1247 | 0 | 1247 | 0 | 0 | 0 | 0 | 0 | 0 | {'append': 1247} |
| visual-phys-maths | 1266 | 0 | 1266 | 0 | 0 | 0 | 0 | 0 | 0 | {'append': 1266} |
| visual-econ-bm | 504 | 0 | 504 | 0 | 0 | 0 | 0 | 0 | 0 | {'replace': 483, 'append': 21} |

Totals: {'rows': 3079}

Skip lists are in MERGE_LOG.md. Regenerate with:
`python3 pipeline/topicfix-merge/apply_visual_assets.py` (see `--dry-run`).

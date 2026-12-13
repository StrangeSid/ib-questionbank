# Texify merge — combined summary

Per-group counts from `pipeline/texify-merge/apply_texify.py`
(master sha256 after merge: `3194c00c88bd5cf858415decf621fe26cd61414202a4110d3a16d10387a76729`; lines: 29834).
Applied = texify record matched (id + subject + labels + stem
signature) and fields replaced. Values-changed counts records
whose texified text differs from the pre-texify backup
(data/backup-prefixed/pre-texify-merge/questions.jsonl); this
is invariant on idempotent re-runs (see MERGE_LOG.md).

| group | texify lines | applied | values changed | unmatched | subject mismatch | signature mismatch | ambiguous | label mismatch |
|---|---|---|---|---|---|---|---|---|
| maths | 3199 | 3199 | 3199 | 0 | 0 | 0 | 0 | 0 |
| physics | 1527 | 1527 | 1527 | 0 | 0 | 0 | 0 | 0 |
| chemistry | 1436 | 1436 | 1436 | 0 | 0 | 0 | 0 | 0 |
| economics | 237 | 237 | 237 | 0 | 0 | 0 | 0 | 0 |
| bm | 94 | 94 | 94 | 0 | 0 | 0 | 0 | 0 |
| psychology | 9 | 9 | 9 | 0 | 0 | 0 | 0 | 0 |
| biology | 265 | 265 | 265 | 0 | 0 | 0 | 0 | 0 |
| cs | 7 | 7 | 7 | 0 | 0 | 0 | 0 | 0 |
| ess | 32 | 32 | 32 | 0 | 0 | 0 | 0 | 0 |
| geography | 20 | 20 | 20 | 0 | 0 | 0 | 0 | 0 |
| dt | 4 | 4 | 4 | 0 | 0 | 0 | 0 | 0 |
| sports | 31 | 31 | 31 | 0 | 0 | 0 | 0 | 0 |
| languages | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| history | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| digital-society | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Totals: {'texify_lines': 6861, 'applied': 6861, 'values_changed': 6861, 'unmatched': 0, 'subject_mismatch': 0, 'signature_mismatch': 0, 'ambiguous': 0, 'label_mismatch': 0}

Skip lists (unmatched / mismatched / ambiguous record ids) are in
`MERGE_LOG.md`. Regenerate with:
`python3 pipeline/texify-merge/apply_texify.py` (see `--dry-run`).

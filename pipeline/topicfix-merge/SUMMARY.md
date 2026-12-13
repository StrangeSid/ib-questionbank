# Topicfix merge — combined summary

remaining-review included: **False** — `data/topicfix/remaining-review_corrections.jsonl` was ABSENT at apply time; remaining-review rows are EXCLUDED from this merge.

Master sha256 after merge: `f0eafdfc0d0f0e4c29d584c1ed925d3028ec26b4bf64c4edaef1f39801f062f8` (lines: 29834).
Applied = correction matched (id+subject+stem_sig) and codes set
vs the pre-topicfix backup (empty-topic overwrite; languages
renumber; remaining-review superseding). History entries appended
on change; reruns idempotent (per-run counters in MERGE_LOG.md).

| group | lines | applied (vs backup) | superseded_by_rr | unmatched | subject mismatch | sig mismatch | ambiguous | skip_nonempty | code mismatch |
|---|---|---|---|---|---|---|---|---|---|
| languages | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| bm-psych | 222 | 222 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| history | 2010 | 2010 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sciences | 791 | 791 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| maths-cs-eco | 430 | 430 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ess-geo | 431 | 431 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| dt-ds-sports | 869 | 867 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Unmapped (empty topic_codes) per subject

| subject | records | before | after |
|---|---|---|---|
| Biology | 4868 | 795 | 607 |
| Business Management | 764 | 116 | 1 |
| Chemistry | 9036 | 1190 | 836 |
| Computer Science | 283 | 283 | 0 |
| Design Technology | 320 | 320 | 0 |
| Digital Society | 60 | 60 | 0 |
| Economics | 1393 | 78 | 0 |
| English A Lang & Lit | 45 | 0 | 0 |
| English A: Language & Literature | 14 | 0 | 0 |
| English A: Literature | 8 | 0 | 0 |
| Environmental Systems and Societies | 160 | 160 | 0 |
| French B | 97 | 0 | 0 |
| French ab initio | 80 | 0 | 0 |
| Geography | 271 | 271 | 0 |
| History | 2012 | 2012 | 2 |
| Mathematics AA | 1691 | 40 | 0 |
| Mathematics AI | 1658 | 29 | 0 |
| Physics | 6180 | 883 | 634 |
| Psychology | 405 | 122 | 15 |
| Sports Exercise Health Science | 489 | 489 | 2 |

Totals: lines=4759 applied_vs_backup=4757 superseded_by_rr=0 unmatched=0 subject_mismatch=0 sig_mismatch=0 ambiguous=0 skip_nonempty=0 code_mismatch=0

Skip lists are in `MERGE_LOG.md`. Regenerate with:
`python3 pipeline/topicfix-merge/apply_topicfix.py` (see `--dry-run`).

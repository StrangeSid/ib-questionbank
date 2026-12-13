# Remaining-review merge (round 2) — summary

Master sha256 after: `44ea631537223ce9747fb6145d9d99e77d83581bab57d6b74cf56f65a0478206` (lines: 29834).
Backup (pre-remaining-review): sha256 `f0eafdfc0d0f0e4c29d584c1ed925d3028ec26b4bf64c4edaef1f39801f062f8` (data/backup-prefixed/pre-remaining-review/questions.jsonl);
empty-before counts below are from that backup.

Rows: 1839 (assignments 1826, audit-revised 13); applied_vs_backup=1854 (assignments 1826, audit 13, OPT-SPORT 15); unmatched=0 subject_mismatch=0 sig_mismatch=0 ambiguous=0 skip_nonempty=0.

## OPT-SPORT records (15 expected)

- `PESTLE-PSY-16N.2.BP.TZ0.13`
- `PESTLE-PSY-16N.2.BP.TZ0.14`
- `PESTLE-PSY-16N.2.BP.TZ0.15`
- `PESTLE-PSY-17M.2.BP.TZ0.13`
- `PESTLE-PSY-17M.2.BP.TZ0.14`
- `PESTLE-PSY-17M.2.BP.TZ0.15`
- `PESTLE-PSY-17N.2.BP.TZ0.13`
- `PESTLE-PSY-17N.2.BP.TZ0.14`
- `PESTLE-PSY-17N.2.BP.TZ0.15`
- `PESTLE-PSY-18M.2.BP.TZ0.13`
- `PESTLE-PSY-18M.2.BP.TZ0.14`
- `PESTLE-PSY-18M.2.BP.TZ0.15`
- `PESTLE-PSY-18N.2.BP.TZ0.13`
- `PESTLE-PSY-18N.2.BP.TZ0.14`
- `PESTLE-PSY-18N.2.BP.TZ0.15`

## Unmapped (empty topic_codes) per subject

| subject | records | before | after |
|---|---|---|---|
| Biology | 4868 | 607 | 48 |
| Business Management | 764 | 1 | 0 |
| Chemistry | 9036 | 836 | 110 |
| Computer Science | 283 | 0 | 0 |
| Design Technology | 320 | 0 | 0 |
| Digital Society | 60 | 0 | 0 |
| Economics | 1393 | 0 | 0 |
| English A Lang & Lit | 45 | 0 | 0 |
| English A: Language & Literature | 14 | 0 | 0 |
| English A: Literature | 8 | 0 | 0 |
| Environmental Systems and Societies | 160 | 0 | 0 |
| French B | 97 | 0 | 0 |
| French ab initio | 80 | 0 | 0 |
| Geography | 271 | 0 | 0 |
| History | 2012 | 2 | 1 |
| Mathematics AA | 1691 | 0 | 0 |
| Mathematics AI | 1658 | 0 | 0 |
| Physics | 6180 | 634 | 95 |
| Psychology | 405 | 15 | 0 |
| Sports Exercise Health Science | 489 | 2 | 2 |

Total empty: 2097 -> 256.

Notes: 46 SL-labelled P3 records intentionally carry HL-only codes
(lane-documented accept). Skip lists are in MERGE_LOG.md.
Regenerate with: `python3 pipeline/topicfix-merge/apply_remaining.py`
(see `--dry-run`).

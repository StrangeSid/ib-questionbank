# Official IB Questionbank (QB6) parsed questions — local data placeholder

> **Placeholder only.** This public repository contains no data
> payloads. The real files live locally in this directory and are
> intentionally excluded by `.gitignore`. This note records what
> is there, its shape, and how to regenerate it.

## What lives here locally (not committed)

Line-delimited JSON / manifests on the local machine:

  - `duplicates.jsonl` — 8,578 records, 1.1 MiB
  - `parsed_bio.jsonl` — 4,297 records, 6.9 MiB
  - `parsed_chem.jsonl` — 2,863 records, 5.4 MiB
  - `parsed_econ.jsonl` — 2,560 records, 9.4 MiB
  - `parsed_phys.jsonl` — 3,973 records, 5.3 MiB
  - `questions.jsonl` — 5,115 records, 11.9 MiB
  - `questions_parsed.jsonl` — 13,693 records, 27.0 MiB
- Local total size: **91.2 MiB** across 12 files (.jsonl ×7, .json ×3, .md ×2).
- A lane `SUMMARY.md` (counts by subject × topic × era, gaps,
  spot-check log) is kept with the local data, not committed.
- Includes parsed per-subject files (bio/chem/phys/econ) plus a combined parsed file and a dedup report locally.

## Format

Records follow `pipeline/SCHEMA.md`: one JSON object per question
with `id`, `subject`, `course`, `era`, `session`, `tz`, `paper`,
`q_no`, `stem_text`, nested `parts[]` (label/text/marks),
`total_marks`, `topic_codes[]`, `topic_confidence`, difficulty
tier, `markscheme`, `assets[]`, `source`, and `review_flags[]`.
Topic codes come only from `syllabus-map/`; see `examples/` for
two synthetic records in exactly this shape.

## How it is generated

- Generator scripts: `pipeline/qb6/parse.py, download.py, fetch_lib.py, dedup.py` (see each script's header
  for invocation; discovery uses only the local index at
  `~/ib-resource-scraping/store/index.sqlite`).
- Source corpus (local only): `data/corpus/qb6/ (per-subject bundles, question_node_trees/)`.
- Rerunning the pipeline scripts against that corpus rebuilds
  this directory; summaries/counts above will drift as batches grow.

## Why excluded from this repository

- Real exam / third-party source material — private-use only,
  not redistributable in a public repo.
- Size: several lanes exceed GitHub's 100 MB per-file limit
  (e.g. large `.jsonl` banks), and lane totals are far larger.
- Regenerable deterministically from the local corpus + scripts.

See the root `README.md` “Repository contents” for the full map.

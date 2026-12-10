# Maths (AA/AI) mapped past papers — local data placeholder

> **Placeholder only.** This public repository contains no data
> payloads. The real files live locally in this directory and are
> intentionally excluded by `.gitignore`. This note records what
> is there, its shape, and how to regenerate it.

## What lives here locally (not committed)

Line-delimited JSON / manifests on the local machine:

  - `questions.jsonl` — 1,281 records, 4.4 MiB
  - `topic_corrections.jsonl` — 1,200 records, 239.6 KiB
- Local total size: **4.8 MiB** across 5 files (.md ×2, .jsonl ×2, .json ×1).
- A lane `SUMMARY.md` (counts by subject × topic × era, gaps,
  spot-check log) is kept with the local data, not committed.

## Format

Records follow `pipeline/SCHEMA.md`: one JSON object per question
with `id`, `subject`, `course`, `era`, `session`, `tz`, `paper`,
`q_no`, `stem_text`, nested `parts[]` (label/text/marks),
`total_marks`, `topic_codes[]`, `topic_confidence`, difficulty
tier, `markscheme`, `assets[]`, `source`, and `review_flags[]`.
Topic codes come only from `syllabus-map/`; see `examples/` for
two synthetic records in exactly this shape.

## How it is generated

- Generator scripts: `pipeline/maths/extract_segment.py, pipeline/maths/download_candidates.py, pipeline/maths/validate.py; corrections via pipeline/retag/merge_corrections.py` (see each script's header
  for invocation; discovery uses only the local index at
  `~/ib-resource-scraping/store/index.sqlite`).
- Source corpus (local only): `data/corpus/maths/ (session folders, e.g. 2023-05 … 2026-05)`.
- Rerunning the pipeline scripts against that corpus rebuilds
  this directory; summaries/counts above will drift as batches grow.

## Why excluded from this repository

- Real exam / third-party source material — private-use only,
  not redistributable in a public repo.
- Size: several lanes exceed GitHub's 100 MB per-file limit
  (e.g. large `.jsonl` banks), and lane totals are far larger.
- Regenerable deterministically from the local corpus + scripts.

See the root `README.md` “Repository contents” for the full map.

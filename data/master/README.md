# Master deduped question bank — local data placeholder

> **Placeholder only.** This public repository contains no data
> payloads. The real files live locally in this directory and are
> intentionally excluded by `.gitignore`. This note records what
> is there, its shape, and how to regenerate it.

## What lives here locally (not committed)

Line-delimited JSON / manifests on the local machine:

  - `dropped_eco_bm_psych_superseded.jsonl` — 44 records, 6.0 KiB
  - `questions.jsonl` — 29,834 records, 152.3 MiB
- Local total size: **152.3 MiB** across 4 files (.jsonl ×2, .md ×1, .json ×1).
- A lane `SUMMARY.md` (counts by subject × topic × era, gaps,
  spot-check log) is kept with the local data, not committed.
- The local master file (~29,834 records) exceeds GitHub's 100 MB per-file limit.

## Format

Records follow `pipeline/SCHEMA.md`: one JSON object per question
with `id`, `subject`, `course`, `era`, `session`, `tz`, `paper`,
`q_no`, `stem_text`, nested `parts[]` (label/text/marks),
`total_marks`, `topic_codes[]`, `topic_confidence`, difficulty
tier, `markscheme`, `assets[]`, `source`, and `review_flags[]`.
Topic codes come only from `syllabus-map/`; see `examples/` for
two synthetic records in exactly this shape.

## How it is generated

- Generator scripts: `pipeline/master/build_master.py, apply_corrections.py, convert_master_to_site.py, spotcheck.py` (see each script's header
  for invocation; discovery uses only the local index at
  `~/ib-resource-scraping/store/index.sqlite`).
- Source corpus (local only): `All lane outputs under data/mapping/ (deduped + corrections applied)`.
- Rerunning the pipeline scripts against that corpus rebuilds
  this directory; summaries/counts above will drift as batches grow.

## Why excluded from this repository

- Real exam / third-party source material — private-use only,
  not redistributable in a public repo.
- Size: several lanes exceed GitHub's 100 MB per-file limit
  (e.g. large `.jsonl` banks), and lane totals are far larger.
- Regenerable deterministically from the local corpus + scripts.

See the root `README.md` “Repository contents” for the full map.

# Sciences (Physics/Chemistry/Biology) mapped past papers — local data placeholder

> **Placeholder only.** This public repository contains no data
> payloads. The real files live locally in this directory and are
> intentionally excluded by `.gitignore`. This note records what
> is there, its shape, and how to regenerate it.

## What lives here locally (not committed)

Line-delimited JSON / manifests on the local machine:

  - `bio_topic_corrections.jsonl` — 364 records, 65.8 KiB
  - `chem_topic_corrections.jsonl` — 229 records, 40.3 KiB
  - `phys_topic_corrections.jsonl` — 343 records, 66.1 KiB
  - `questions.jsonl` — 1,868 records, 3.5 MiB
- Local total size: **3.8 MiB** across 9 files (.jsonl ×4, .md ×4, .json ×1).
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

- Generator scripts: `pipeline/sciences/build.py, pipeline/sciences/topics.py, pipeline/sciences/validate.py; retag passes in pipeline/retag-bio/, pipeline/retag-chem/, pipeline/retag-phys/` (see each script's header
  for invocation; discovery uses only the local index at
  `~/ib-resource-scraping/store/index.sqlite`).
- Source corpus (local only): `data/corpus/sciences/ (papers/, text/, assets/)`.
- Rerunning the pipeline scripts against that corpus rebuilds
  this directory; summaries/counts above will drift as batches grow.

## Why excluded from this repository

- Real exam / third-party source material — private-use only,
  not redistributable in a public repo.
- Size: several lanes exceed GitHub's 100 MB per-file limit
  (e.g. large `.jsonl` banks), and lane totals are far larger.
- Regenerable deterministically from the local corpus + scripts.

See the root `README.md` “Repository contents” for the full map.

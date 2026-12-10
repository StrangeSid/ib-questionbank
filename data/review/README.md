# Review / audit outputs — local data placeholder

> **Placeholder only.** This public repository contains no data
> payloads. The real files live locally in this directory and are
> intentionally excluded by `.gitignore`. This note records what
> is there, its shape, and how to regenerate it.

## What lives here locally (not committed)

No `.jsonl` bank output in this lane (see notes below).

- Local total size: **278.6 KiB** across 11 files (.txt ×4, .md ×3, .json ×3, .tsv ×1).
- A lane `SUMMARY.md` (counts by subject × topic × era, gaps,
  spot-check log) is kept with the local data, not committed.
- Local outputs include CONSISTENCY.md, per-lane REVIEW.md audits, verdict TSVs, and raw audit dumps (*.txt/*.json) — raw dumps are not committed.

## Format

Records follow `pipeline/SCHEMA.md`: one JSON object per question
with `id`, `subject`, `course`, `era`, `session`, `tz`, `paper`,
`q_no`, `stem_text`, nested `parts[]` (label/text/marks),
`total_marks`, `topic_codes[]`, `topic_confidence`, difficulty
tier, `markscheme`, `assets[]`, `source`, and `review_flags[]`.
Topic codes come only from `syllabus-map/`; see `examples/` for
two synthetic records in exactly this shape.

## How it is generated

- Generator scripts: `pipeline/review/review_maths_sciences.py, audit_languages.py, audit_economics.py, audit_bm_psych.py, remap_difficulty.py, validate_all.py` (see each script's header
  for invocation; discovery uses only the local index at
  `~/ib-resource-scraping/store/index.sqlite`).
- Source corpus (local only): `All lane outputs under data/mapping/`.
- Rerunning the pipeline scripts against that corpus rebuilds
  this directory; summaries/counts above will drift as batches grow.

## Why excluded from this repository

- Real exam / third-party source material — private-use only,
  not redistributable in a public repo.
- Size: several lanes exceed GitHub's 100 MB per-file limit
  (e.g. large `.jsonl` banks), and lane totals are far larger.
- Regenerable deterministically from the local corpus + scripts.

See the root `README.md` “Repository contents” for the full map.

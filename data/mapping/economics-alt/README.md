# Economics alternative-source samples (evidence only, no question bank output) — local data placeholder

> **Placeholder only.** This public repository contains no data
> payloads. The real files live locally in this directory and are
> intentionally excluded by `.gitignore`. This note records what
> is there, its shape, and how to regenerate it.

## What lives here locally (not committed)

No `.jsonl` bank output in this lane (see notes below).

- Local total size: **18.2 MiB** across 36 files (.pdf ×21, .html ×13, .md ×1, .json ×1).
- A lane `SUMMARY.md` (counts by subject × topic × era, gaps,
  spot-check log) is kept with the local data, not committed.
- Sample source PDFs/HTML (dojo/sme/rv/bananaomics/ibq/thinkib) are evidence extracts for `docs/ALT_SOURCES.md`, excluded by the `*.pdf` rule and this placeholder policy.

## Format

Records follow `pipeline/SCHEMA.md`: one JSON object per question
with `id`, `subject`, `course`, `era`, `session`, `tz`, `paper`,
`q_no`, `stem_text`, nested `parts[]` (label/text/marks),
`total_marks`, `topic_codes[]`, `topic_confidence`, difficulty
tier, `markscheme`, `assets[]`, `source`, and `review_flags[]`.
Topic codes come only from `syllabus-map/`; see `examples/` for
two synthetic records in exactly this shape.

## How it is generated

- Generator scripts: `pipeline/economics-alt/sample_check.py; evidence write-up in docs/ALT_SOURCES.md (local copy also at data/mapping/economics-alt/ALT_SOURCES.md)` (see each script's header
  for invocation; discovery uses only the local index at
  `~/ib-resource-scraping/store/index.sqlite`).
- Source corpus (local only): `sample PDFs/HTML kept locally under data/mapping/economics-alt/samples/; sources via ~/ib-resource-scraping`.
- Rerunning the pipeline scripts against that corpus rebuilds
  this directory; summaries/counts above will drift as batches grow.

## Why excluded from this repository

- Real exam / third-party source material — private-use only,
  not redistributable in a public repo.
- Size: several lanes exceed GitHub's 100 MB per-file limit
  (e.g. large `.jsonl` banks), and lane totals are far larger.
- Regenerable deterministically from the local corpus + scripts.

See the root `README.md` “Repository contents” for the full map.

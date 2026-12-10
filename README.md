# ib-questionbank — IB Question Book (documentation + code edition)

Private-use IB question bank: real past-paper questions, split per question/part,
tagged by syllabus topic code (e.g. `1.2`, `5.2`, `A.1`), browsable by topic and by paper.

Modelled on revisionhub.study, extended to subjects it lacks.
Aesthetic adapted from `../ib-workspace` exam-pack shells, **plus dark mode**.

> **This public repository is the documentation + code edition.** It contains
> the product plan, syllabus maps, pipeline scripts, UI drafts, the frontend,
> and the deploy code — but **no question/data payloads**. The real banks
> (past-paper, predicted-paper, QB6/Pestle/RevisionHub extracts; ~30k records
> in the deduped master bank alone) stay local: they are third-party IB source
> material for private use, several files exceed GitHub's 100 MB limit, and
> every one regenerates from the local corpus (`~/ib-resource-scraping`) via
> the `pipeline/` scripts. Each excluded directory carries a placeholder
> `README.md` recording contents, record counts, format, and regeneration
> path. Two clearly-labelled **synthetic** sample records live in `examples/`
> (format illustration only — not real exam questions).

## Architecture

```
~/ib-resource-scraping (local index + source PDFs)        ← discovery only, never the Vercel deploy
        │  pipeline/<lane>/…py                             ← ingest, split, tag, validate (pipeline/SCHEMA.md)
        ▼
data/mapping/<lane>/questions.jsonl  +  papers.json/SUMMARY  ← per-lane banks (local only)
        │  pipeline/master/ + pipeline/fixes/ + pipeline/review/
        ▼
data/master/questions.jsonl (~29,834 records, local only)  ← deduped master bank
        │  site/tools/convert_master.py …
        ▼
site/data/*.json chunks + search indexes + manifest        ← frontend payload (local only)
        │  site/index.html (static SPA, no build step)
        ▼
deploy/  Cloudflare Pages (functions, D1 progress sync, R2 images) @ exams.sidevv.xyz
```

Auth is Clerk (publishable key in the frontend by design; the secret key
lives only in the Cloudflare Pages secret store — see `docs/CLERK_MCP.md`
and `deploy/README_DEPLOY.md`). Progress sync uses D1; question images are
served privately via R2 through `/img/*`.

## Status

- Pipeline lanes built and validated for maths, sciences, languages,
  economics (current + superseded), eco/BM/psych, predicted papers
  (STEM / hum-lang / economics), QB6, Pestle, and RevisionHub.
- Master deduped bank built; frontend chunks + search indexes generated.
- Site frontend finalised (Draft C lineage); UI drafts A–E retained.
- Deploy: Cloudflare Pages functions (Clerk Bearer verification, `/api/me`,
  `/api/progress`, `/img/*`), D1 schema, Wrangler config. Checklist and run
  log in `deploy/README_DEPLOY.md`.

## Repository contents

| Path | What it is | Data payloads? |
|---|---|---|
| `docs/` | Product plan, feature map, hosting + Clerk decisions, alt-source notes | No (docs) |
| `syllabus-map/` | Per-subject syllabus versions, topic trees, paper sessions | No (docs) |
| `pipeline/` | Ingestion/tagging/review scripts (`.py`/`.md`) + `SCHEMA.md` record format | No (code/docs) |
| `ui-drafts/` | Throwaway HTML design drafts A–E (invented samples) | No |
| `site/` | Finalised Question Book frontend (`index.html`, `tools/`, README) | No — `site/data/` is placeholder-only |
| `deploy/` | Pages functions, Wrangler/D1 schema, deploy runbook | No (code/docs; secrets never committed) |
| `examples/` | 2 synthetic records illustrating the schema | No (invented) |
| `data/mapping/<lane>/`, `data/master/`, `data/inventory/`, `data/review/`, `site/data/` | Local banks/inventory/reviews/chunks | **Excluded** — placeholder `README.md` in each |

Excluded locally (regenerable, see each placeholder): `data/corpus/`
(~4.3 GB source PDFs/assets), `data/backup-prefixed/`, `data/mapping/**/*.jsonl`
(incl. RevisionHub ~102 MB and master ~152 MB files over GitHub's limit),
`site/data/` chunks/indexes/fallback (~69 MB), `deploy/staging/`,
`node_modules/`, downloaded PDFs. `.gitignore` enforces all of this.

## Scope (launch subjects)

- English A — SL/HL
- French, Spanish, German — Language B (SL/HL) + ab initio
- Hindi — Language B (SL/HL), **no ab initio**
- Mathematics — all levels (AA SL/HL, AI SL/HL)
- Economics, Business Management
- Physics, Chemistry, Computer Science, Psychology, Biology

## Layout

- `docs/` — product plan, feature map (learned from incumbents), decisions
- `research/` — competitor teardowns
- `syllabus-map/` — per-subject current syllabus version, topic tree, matching past-paper sessions
- `pipeline/` — ingestion: PDF → split questions → tag topics → markscheme pairing
- `ui-drafts/` — throwaway HTML drafts for visual/UX iteration (not production frontend)
- `data/` — manifests/extracts (generated; corpus lives in `~/ib-resource-scraping`)

## Sources

- File catalog + connectors: `~/ib-resource-scraping` (66,791 records) — **use the local index** (`store/index.sqlite` / local API mode), never the Vercel deployment, for all pipeline/API calls
- Taxonomy/design conventions: `../ib-workspace`
- Private use only.

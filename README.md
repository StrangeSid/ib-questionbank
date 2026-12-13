# The Question Book — IB Question Bank

Real IB past-paper questions, split per sub-question and tagged by syllabus topic code, with markschemes, figures, and your own progress tracked per topic. Built for private revision — the author and friends.

**Hosted version:** [exams.sidevv.xyz](https://exams.sidevv.xyz) — open site, no sign-in; progress is saved locally in your browser.

![Home page: subject contents with your set, search, and progress](docs/assets/home.png)

## How it works

```mermaid
flowchart LR
  A[Past-paper sources<br/>local corpus, not in this repo] --> B[Extract + segment<br/>per question / sub-part]
  B --> C[Tag by syllabus topic<br/>code, paper, marks, AO]
  C --> D[Dedupe + review<br/>single master bank]
  D --> E[Static site chunks<br/>+ per-subject search indexes]
  E --> F[Cloudflare Pages<br/>+ R2 figures]
  F --> G[Progress saved<br/>in your browser]
```

1. **Discover & download** papers from a local resource index (kept outside this repo).
2. **Extract** each paper and markscheme to text, segment into questions and sub-parts, and crop figures.
3. **Tag** every sub-question with its syllabus topic code, paper, marks, assessment objectives, and difficulty tier.
4. **Deduplicate** across sources into one master bank (predicted papers are kept separate and badged in the UI).
5. **Publish** as static JSON chunks per subject plus prebuilt search indexes; figures live in object storage.
6. **Save locally** progress (answers, bookmarks, working, your set, filters, theme) in browser local storage — no account or server sync.

## Features

- **Topic tree by syllabus codes** — e.g. Economics `2.11`, Maths `SL 5.2`, Biology `A.1` — with question counts and a quiet progress marker per topic.
- **Finding strip filters** — subject, multi-select units/subunits (checkbox panels), level, paper, difficulty (Core / Hard / Enrichment), and status. Filters persist across every page and combine with search.
- **Intent-aware search** — type plain words (“elasticity”, “may 2023 paper 2”, “2.11 price”); topic codes, paper, session, TZ, marks, difficulty, type, and subject aliases are detected as removable chips, the rest is stemmed/fuzzy ranked text search over all subjects. Results always respect the active filters.
- **Practice page per question** — full provenance (session · timezone · paper · question · marks), type and assessment objectives, figures in place, a working area per sub-part, and the markscheme revealed per sub-part.
- **Self-marking** — *Got it right* / *Got it wrong* per sub-part, plus bookmarks; weakest topics surface on the progress page.
- **Formula booklets** where the data provides them (Maths, Physics, Chemistry, Biology, Economics toolkit).
- **Predicted papers** badged separately from real past papers — provenance is always visible, never blended silently.
- Warm paper light theme by default, with an “evening paper” dark mode. Keyboard: `/` focuses search, `d` toggles theme.

## Using the site

1. **Pick your subjects** on the home page (or in *Your set*) and choose SL/HL per subject.
2. **Filter** with the strip at the top — units and subunits are multi-select checkbox panels; paper, difficulty, and status combine freely and stay applied as you move between pages.
3. **Search** from the header box or press `/`. Plain words work (“elasticity”, “may 2023 paper 2”); detected topics/papers/sessions appear as chips you can remove.
4. **Practise**: open a question, write your working per sub-part, reveal the markscheme when ready, and mark each part *Got it right* or *Got it wrong*. Star questions to revisit them.
5. **Progress** summarises answered questions and your weakest topics, with one-click jumps back into practice.

## Quick start

You need the generated data to run the full bank. The corpus itself is **not** distributed in this repo (see [Sources & honesty](#sources--honesty)); everything here regenerates from the pipeline.

```bash
git clone https://github.com/StrangeSid/ib-questionbank.git
cd ib-questionbank/site
python3 -m http.server 8000   # preview (needs generated site/data chunks — see below)
```

Generate the data (local corpus required — see [Sources & honesty](#sources--honesty)):

```bash
# 1. Build the master bank from your local corpus
python3 pipeline/master/build_master.py        # example entry point; see pipeline/ per lane

# 2. Convert master records to site chunks + search indexes
python3 site/tools/convert_master.py
python3 site/tools/build_search_index.py
python3 site/tools/validate_site.py
```

Deploy your own instance (Cloudflare account + a domain on Cloudflare):

```bash
cd deploy
npx wrangler pages deploy staging --project-name <your-project> --branch main
```

See [`docs/HOSTING.md`](docs/HOSTING.md) for the hosting decision record and [`deploy/README_DEPLOY.md`](deploy/README_DEPLOY.md) for the deploy guide (custom domain, bindings, verification). The site is open — no account, sign-in, or secrets are needed; progress (marks, working, bookmarks, your set, filters, theme) is kept only in each browser's local storage. The `/api/*` Pages Functions and D1 progress store in `deploy/` remain deployed but are not called by the frontend.

## Repository layout

| Path | What it is |
|---|---|
| `site/` | The single-page app (`index.html`, no build step) plus `tools/` converters and generated `data/` chunks (git-ignored; regenerable). |
| `pipeline/` | Ingest/extract/tag/dedupe scripts per source lane, plus `SCHEMA.md` — the record format contracts. |
| `data/` | Generated banks and manifests (git-ignored payloads; each directory has a placeholder `README.md` with counts and regeneration notes). |
| `deploy/` | Cloudflare Pages Functions (`/api/*` backend, currently unused by the frontend; `/img/*` figures), D1 schema, wrangler config, and the deploy guide. `staging/` is the deployable copy of the site. |
| `docs/` | Product plan, feature map, hosting notes, and working rules. |
| `syllabus-map/` | Per-subject topic-code maps used for tagging, with catalog counts. |
| `examples/` | Two clearly labelled synthetic records illustrating the data format. |
| `ui-drafts/` | Early design explorations (A–E); the shipped design comes from the “paper book” draft. |
| `research/` | Source audits that informed scope decisions. |

## Sources & honesty

- **Syllabus & assessment structure:** [IBO subject guides and the official Questionbank](https://www.ibo.org/programmes/diploma-programme/curriculum-and-assessment/). Topic codes, paper structures, and markschemes follow the official guides for each syllabus version.
- **Past papers:** collected from public mirrors reachable through git, notably [pirateIB/pestle](https://git.pirateIB.sh/pirateIB/pestle) (mirror at [repo.pirateib.sh](https://repo.pirateib.sh)), indexed locally by the companion project [ib-resource-scraping](https://github.com/StrangeSid/ib-resource-scraping).
- **Platform:** [Cloudflare Pages](https://developers.cloudflare.com/pages/) and [R2](https://developers.cloudflare.com/r2/) for hosting and figures. Progress is stored only in browser local storage; the [D1](https://developers.cloudflare.com/d1/) progress store behind `/api/*` remains deployed but is not used by the frontend.
- **Related projects by the author:** [ib-workspace](https://github.com/StrangeSid/ib-workspace) (the wider IB/MYP study workspace this bank grew out of) and [ib-resource-scraping](https://github.com/StrangeSid/ib-resource-scraping) (the local corpus index).

The question corpus is **not redistributed in this repository** — it is third-party exam material, it is large, and every record regenerates locally from the sources above via `pipeline/`. Within the app, real past papers and predicted papers are always labelled by provenance (session and paper are shown on every question), and older syllabus eras are badged rather than silently mixed in.

## Status & limitations

- The hosted site at exams.sidevv.xyz is open to anyone with the link (built for the author and friends); the code and docs here are public so others can build the same thing for their own cohorts. Progress stays in each visitor's browser — it is not synced between devices.
- Coverage follows the generated bank (roughly 30k deduped records across subjects); some subjects and old-syllabus papers are thinner than others — counts are shown honestly per topic in the app.
- Formula booklets appear only where booklet data exists; figures render where image extraction succeeded and hide gracefully otherwise.
- Progress is local-only (browser local storage): clearing site data or switching browser/device starts fresh.

## Licence & privacy

Code and documentation in this repository are the author's work. Exam questions, markschemes, and figures are © their respective publishers/boards and are **not** included in this repository. The hosted instance is open at exams.sidevv.xyz; no student data is published, and progress is stored only in visitors' browsers.

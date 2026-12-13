# Deploy guide — The Question Book

Static site + Pages Functions on Cloudflare. The site is open (no login); progress is saved only in browser local storage, figures are served from R2. Live instance: [exams.sidevv.xyz](https://exams.sidevv.xyz).

## What gets deployed

| Piece | Where |
|---|---|
| Site (single-page app + generated `data/` chunks) | `staging/` — a copy of `site/` plus `functions/`, built before each deploy |
| API (`/api/me`, `/api/progress`) | Pages Functions in `functions/api/` — still deployed, but **unused by the frontend** |
| Images (`/img/*`) | Pages Function in `functions/img/` serving the private R2 bucket |
| Progress store (unused backend) | D1 database `ibqb-progress` (binding `DB`), schema in `schema.sql` |
| Images | R2 bucket `ibqb-images` (binding `IMAGES`) — stays private, no public domain |
| Progress (frontend) | Browser local storage only (`qb-state-v1`, `qb-theme-v1`) — no account, no server sync |

Earlier plans used Cloudflare Access as the login gate, then Clerk sign-in; both were removed on 2026-12-13 (see [`../docs/HOSTING.md`](../docs/HOSTING.md)). The `/api/*` functions remain in `functions/` and fail closed (401) without a Clerk session if probed directly, but the frontend does not call them; `/img/*` is served by its function as before. No auth provider, publishable key, or Pages secret is needed to deploy the current frontend.

## Prerequisites

- A Cloudflare account with a domain on Cloudflare, and `wrangler` logged in (`npx wrangler login`).
- No auth provider or secrets are needed for the frontend (the site is open; progress is local-only).
- Generated site data: `site/data/manifest.json` + per-subject chunks + `search-index__*.json` (see the README’s Quick start).

## One-time setup

1. **D1 database** (existing unused backend — skip if it already exists; only needed if reviving `/api/progress`):
   ```bash
   cd deploy
   npx wrangler d1 create ibqb-progress
   npx wrangler d1 execute ibqb-progress --remote --file=./schema.sql
   ```
   Put the returned `database_id` into `wrangler.toml` (`[[d1_databases]]`, binding `DB`).
2. **R2 bucket** (skip if it exists):
   ```bash
   npx wrangler r2 bucket create ibqb-images
   ```
   Keep it private: no `r2.dev` subdomain, no custom domain. Upload scripts live in `pipeline/assets/` (`upload_r2.py` for corpus figures, `upload_rh.py` for RevisionHub figures; both resume-safely overwrite by key `<lane>/<basename>`).
3. **Staging copy:** `staging/` must contain the current `site/` (index, `_headers`, `data/`) and a copy of `functions/`. Refresh it before every deploy:
   ```bash
   cp site/index.html deploy/staging/index.html
   cp site/_headers deploy/staging/_headers
   rsync -a --delete site/data/ deploy/staging/data/
   rsync -a --delete deploy/functions/ deploy/staging/functions/
   ```
4. **Custom domain:** Workers & Pages → `ib-questionbook` → Custom domains → attach your subdomain (e.g. `exams.sidevv.xyz`). Use the dashboard flow — it creates the proxied DNS record itself; don’t hand-create the CNAME. No login gate or Access application is put in front of it.

## Deploy

```bash
cd deploy
npx tsc --noEmit -p tsconfig.json   # typecheck functions
npx wrangler pages deploy staging --project-name ib-questionbook --branch main
```

Wrangler prints the per-deployment URL (`https://<id>.ib-questionbook.pages.dev`); the custom domain updates with each production deploy.

## Verify

- [ ] Open the site (any browser, no account): it opens directly to content — no sign-in gate and no redirect on load.
- [ ] Mark a question *Got it right*, reload — the mark persists (browser local storage; check `qb-state-v1` in devtools).
- [ ] (Unused backend, optional probe) `GET /api/me` may return 401 — the frontend does not call it, so this does not affect the site.
- [ ] A question with figures shows its images (stem figures and any markscheme figures).
- [ ] Search a common word (e.g. “market”): results appear promptly, page stays responsive.
- [ ] `data/manifest.json` and a sample `search-index__*.json` return 200.

## Backups & notes

- Current frontend progress lives only in each browser's local storage (`qb-state-v1`); there is no server copy to export or back up. `npx wrangler d1 export ibqb-progress --remote --output=backup.sql` exports only the legacy, unused D1 backend store.
- `wrangler.toml` in this directory is reference for bindings (`DB` → `ibqb-progress`, `IMAGES` → `ibqb-images`); the deployed project config lives in Cloudflare (Pages project `ib-questionbook`).
- `index.html` is served `no-cache` via `_headers`.

## Run log 24 — 2026-12-10 KaTeX maths rendering (vendored)

Proper mathematical notation in practice surfaces (stem, sub-parts,
markscheme lines, booklet formulas) via vendored KaTeX 0.16.11
(`site/vendor/katex/`: min js/css + 20 woff2 fonts + LICENSE, 596K total,
relative paths so file:// works). `renderRich()` applies at practice/booklet
render sites only (lists/search previews stay plain):
- PRIMARY: data-lane delimited segments — `\(...\)` inline and `\[...\]`
  display — rendered as-is via KaTeX, never re-scanned (no double-wrapping).
- FALLBACK (undelimited PDF text): conservative detector — unicode
  super/subscripts, symbol/Greek chars, equation tokens (=, ^, _), function
  names, numeric fractions (`\frac`), units (`m/s²` -> `\mathrm{m/s^{2}}`),
  chemical tokens (H2O, C6H12O6, and element subscripts inside compound
  equation tokens). Prose (NZ$24, dates, Paper 2, codes) stays plain;
  verified zero .katex elements on a prose-only Eco P1 record. Results are
  cached per field text; markscheme texifies only on reveal.
Verified: Maths integral record renders ∫ properly; capsicum PED markscheme
renders the 9/11 fraction stacked; Chemistry equation renders with →/Δ in
math italics; Physics markscheme texifies on reveal (3 elements). Honest
limit: PDF extraction space-tokenises formulas ("Fe 2 O 3 (s)"), so
subscript position is lost in the source and cannot be reconstructed
client-side — the delimited data-lane text fixes this properly when it lands.
Deploy `5f27947b`.

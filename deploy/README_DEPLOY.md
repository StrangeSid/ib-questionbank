# Deploy guide — The Question Book

Static site + Pages Functions on Cloudflare, sign-in with Clerk, progress sync in D1, figures in R2. Live instance: [exams.sidevv.xyz](https://exams.sidevv.xyz) (private, sign-in required).

## What gets deployed

| Piece | Where |
|---|---|
| Site (single-page app + generated `data/` chunks) | `staging/` — a copy of `site/` plus `functions/`, built before each deploy |
| API (`/api/me`, `/api/progress`) | Pages Functions in `functions/api/` |
| Images (`/img/*`) | Pages Function in `functions/img/` serving the private R2 bucket |
| Progress store | D1 database `ibqb-progress` (binding `DB`), schema in `schema.sql` |
| Images | R2 bucket `ibqb-images` (binding `IMAGES`) — stays private, no public domain |
| Auth | Clerk production instance; publishable key in `site/index.html`, secret key as a Pages secret |

Earlier plans used Cloudflare Access as the login gate; that app has been deleted and replaced by Clerk (see `docs/HOSTING.md`). `/api/*` fails closed (401) without a valid Clerk session; `/img/*` is served by the function without the Access plugin.

## Prerequisites

- A Cloudflare account with a domain on Cloudflare, and `wrangler` logged in (`npx wrangler login`).
- A Clerk application (production instance) with your site origins added under **Redirect URLs** (include wildcard deployment origins you test on, e.g. `https://*.ib-questionbook.pages.dev/*`).
- Generated site data: `site/data/manifest.json` + per-subject chunks + `search-index__*.json` (see the README’s Quick start).

## One-time setup

1. **D1 database** (skip if it already exists):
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
3. **Secrets** (values never committed):
   ```bash
   npx wrangler pages secret put CLERK_SECRET_KEY --project-name ib-questionbook
   ```
4. **Staging copy:** `staging/` must contain the current `site/` (index, `_headers`, `data/`) and a copy of `functions/`. Refresh it before every deploy:
   ```bash
   cp site/index.html deploy/staging/index.html
   cp site/_headers deploy/staging/_headers
   rsync -a --delete site/data/ deploy/staging/data/
   rsync -a --delete deploy/functions/ deploy/staging/functions/
   ```
5. **Custom domain:** Workers & Pages → `ib-questionbook` → Custom domains → attach your subdomain (e.g. `exams.sidevv.xyz`). Use the dashboard flow — it creates the proxied DNS record itself; don’t hand-create the CNAME.

## Deploy

```bash
cd deploy
npx tsc --noEmit -p tsconfig.json   # typecheck functions
npx wrangler pages deploy staging --project-name ib-questionbook --branch main
```

Wrangler prints the per-deployment URL (`https://<id>.ib-questionbook.pages.dev`); the custom domain updates with each production deploy.

## Verify

- [ ] Open the site signed out: on-site sign-in gate (no surprise redirect on load).
- [ ] Sign in (Google or email code): header shows your account; page works normally.
- [ ] `GET /api/me` in the signed-in page context returns 200; signed out it returns 401.
- [ ] Mark a question *Got it right*, reload — the mark persists (D1 sync round-trip).
- [ ] A question with figures shows its images (stem figures and any markscheme figures).
- [ ] Search a common word (e.g. “market”): results appear promptly, page stays responsive.
- [ ] `data/manifest.json` and a sample `search-index__*.json` return 200.

## Backups & notes

- Export progress any time: `npx wrangler d1 export ibqb-progress --remote --output=backup.sql`
- `wrangler.toml` in this directory is reference for bindings; the deployed project config lives in Cloudflare (Pages project `ib-questionbook`).
- Recent fix (2026-12-10, deploy `2cc10802`): Contents navigation after visiting Your set could silently stick in some browser sessions; `go()` now has a hash watchdog and render dispatch falls back to home on error. `index.html` is served `no-cache` via `_headers`.

## Run log 22 — 2026-12-10 Contents returns to filtered subject

With a subject chosen in the strip, Contents (nav or breadcrumb) now lands on
that subject's screen with the other filters still applied, instead of the
generic "Choose a subject" home. The home route (`#/`) renders the filtered
subject whenever `filters.subject` names a loaded subject; strip Subject =
All subjects restores the true contents list. Verified headless + Safari GUI
(deploy `3ceaec43`).

## Run log 23 — 2026-12-10 login removed, local-only saving

The Clerk sign-in gate, hosted/embedded sign-in flows, header account chip,
and the SyncStore network layer have been removed from the frontend. Progress
(marks, working, bookmarks, Your Set, filters, theme) now persists only in
browser localStorage (`qb-state-v1` / `qb-theme-v1`) — same keys and shape as
before, so existing local progress carries over. The site opens directly to
content for anyone with the link (unlisted-URL model). Backend Clerk
verification in `functions/` remains deployed but is no longer called by the
frontend (`/api/me` still fails closed if probed directly). Verified: cold
load has no gate and no Clerk network requests; mark/working/bookmark/set/
filter/theme all survive reload, locally and on deployment `4b2ec0d4`.

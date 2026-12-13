# Hosting — decision record (verified Dec 2026)

> **Superseded (2026-12-13): login removed.** The Access gate below was
> replaced by Clerk sign-in, and both have now been removed. Current state:
> the site at `exams.sidevv.xyz` is an open static site with no login gate;
> progress, bookmarks, working, your set, filters, and theme are saved only
> in browser local storage (`localStorage`), with no server auth or sync.
> The backend `/api/*` Pages Functions and their D1 progress store remain
> deployed but are not called by the frontend; R2 figures are still served
> via `/img/*`. The live setup is documented in
> [`deploy/README_DEPLOY.md`](../deploy/README_DEPLOY.md). The sections below
> are kept as the historical decision record (Access plan, then Clerk) and
> are not current setup instructions — Clerk keys, secrets, and dashboard
> auth configuration are no longer needed.

## Current hosting (2026-12-13)

- **Pages:** static site (`staging/` in `deploy/`) on Cloudflare Pages,
  custom domain `exams.sidevv.xyz`; open to anyone with the link.
- **Figures:** R2 bucket `ibqb-images` (binding `IMAGES`), served privately
  via the `/img/*` Pages Function.
- **Unused backend:** `/api/me` and `/api/progress` Functions plus the D1
  database `ibqb-progress` (binding `DB`) remain deployed but unused by the
  frontend — probing `/api/me` directly may return 401; that is expected.
- **Browser state:** local storage only (`qb-state-v1`, `qb-theme-v1`).


## Historical decision record (2026-12-09)

### DECISION (user, 2026-12-09)
**Going with Cloudflare Pages + Access + D1 + R2. Domain: `sidevv.xyz` (already on Cloudflare). App subdomain: `exams.sidevv.xyz`.**
Friends-only via Access email allowlist. Live account mutations only via user's own wrangler login; Access app + custom-domain steps are dashboard checklist items (see below).

## TL;DR
**Cloudflare Pages (static site on subdomain) + Cloudflare Access (login gate, free ≤50 users) + D1 (per-user progress sync via Pages Functions) + R2 (private question images). $0/month at 2–20 users.**
Why: frontend is static, Access *is* the login page (Google button/email PIN, zero app code), Pages bandwidth unlimited, D1 never pauses, R2 egress free, works on existing domain. Rollout: (1) gate+hosting untouched app, (2) D1 sync.

**Google fallback:** Firebase Spark (Hosting+Auth+Firestore, no card) is best alternative *only if* true in-app accounts are wanted — but Auth needs app code, static assets aren't edge-gated, Hosting caps 360MB/day transfer, Cloud Storage is Blaze-only (card). Cloud Run needs billing account/card even at $0 usage ($300 trial dies day 90). Sites: firebase.google.com/pricing · cloud.google.com/run/pricing

## Options compared
| Option | Login UX | Free limits (verified) | Effort | Breaks at limit |
|---|---|---|---|---|
| **A. Cloudflare Pages+Access+D1+R2 (recommended)** | Hosted Google/OTP, allowlisted emails, no sign-up page, zero code | Access ≤50 users $0; Pages 500 builds/mo, 20k files, 25MiB/file, static unlimited; Workers 100k req/day; D1 5GB/100k writes/day; R2 10GB-mo egress free | Low: DNS+policy 30–60min; sync ~3 Functions | 51st Access user → $7/user/mo cliff [unverified whether all seats bill] |
| B. Vercel Hobby + Clerk Hobby | Best UX prebuilt components, Google/social, email codes; ≤3 social, 7-day sessions, Clerk branding | Clerk ≤50k MRU free; Vercel 100GB transfer, 1M req | Medium: Clerk integration work; Hobby personal/non-commercial [secondary ToS] | Clerk >50k → forced Pro $20–25/mo; Vercel caps pause |
| C. Static + Supabase Auth/PG/Storage | App accounts Google/magic-link, you wire button, RLS | 50k MAU, 500MB DB, 1GB storage, 5GB egress; **pauses after 1wk idle** | Medium: auth code+RLS+schema | Idle pause; 1GB tight; Pro $25/mo |
| D. PocketBase self-hosted (Oracle free VM/VPS $4–6) | Built-in auth+dashboard, you invite users | Machine cost only; no quotas | Med-high ops (your uptime/backups/security) | Nothing pauses; free-VM reclaim risk [unverified] |
| E. Auth.js self-hosted | None built-in, you build flows | Software free, hosting extra | Highest; needs real server (incompatible w/ static draft) | You own auth bugs |

## Architecture
```
quiz.example.com ──► Cloudflare edge
  ├─ Access Application (whole subdomain, Allow=[friend emails] via Google IdP and/or One-time PIN)
  ├─ Pages deployment: index.html/JS/CSS + data/<set>.json (chunked Q JSON behind gate)
  │    ├─ /api/* Pages Functions ──► D1 user_progress  [progress sync]
  │    └─ /img/* Pages Function  ──► R2 private bucket [question images]
  └─ *.pages.dev bulk-redirected to custom domain (close back door)
```
Subdomain not path (clean Access app); images in R2 not Pages (20k-file cap); JSON chunked per set with versioned manifest, lazy-loaded.

## Identity + progress sync (historical Access plan — not current)
Access JWT (`CF_Authorization` cookie) carries `email`+`sub`. Use `@cloudflare/pages-plugin-cloudflare-access` on `/api/*`,`/img/*`; every endpoint re-derives user server-side (`GET /api/me` for display only; never trust client-sent user id). Key D1 by verified email (store `sub` too — `sub` changes on remove/re-add).

```sql
CREATE TABLE user_progress (
  user_key TEXT NOT NULL, section TEXT NOT NULL, -- 'answers'|'bookmarks'|'notes'|'prefs'
  value TEXT NOT NULL, updated_at INTEGER NOT NULL,
  PRIMARY KEY (user_key, section));
```
Client: localStorage = offline cache; on load pull server, merge per-section by `updatedAt`; debounce ~3s saves, flush on `pagehide`. Last-write-wins per section (fine at this scale). D1 not KV (KV free 1k writes/day).

## Setup checklist (historical — Access/Clerk steps superseded)
Phase 1 (gate, no app changes): 1) Add domain zone to Cloudflare (copy DNS records first). 2) Zero Trust org. 3) Deploy Pages + custom domain via dashboard flow. 4) Bulk-redirect `*.pages.dev`, Access-protect previews. 5) IdP: Google OAuth and/or One-time PIN. 6) Access self-hosted app on subdomain, Allow per-email, 24h session. 7) Incognito verify (allowlisted in, others blocked).
Phase 2 (sync+images): 8) `wrangler d1 create` + schema. 9) Functions w/ Access plugin + `/api/me`,`/api/progress`. 10) Private R2 bucket, cropped images only (NO source PDFs), immutable cache. 11) Chunk JSON + manifest, check file count ≪20k. 12) Client SyncStore. 13) Periodic `wrangler d1 export` backups. 14) Invite via custom-domain link only.

## Costs/limits
At target scale **$0/mo** (hundreds of builds≪500, MBs D1≪5GB, images ≪10GB R2, egress free). First paid: Workers Paid $5/mo (quota headroom); Access >50 users $7/user/mo [cliff unverified]. Exceeding CF free quotas errors until reset — never auto-billed.

## Risks
- Access = gate not accounts: adding a friend = edit allowlist (fine for friends-only).
- Back doors: `*.pages.dev` + any public R2 domain must be closed (steps 4/10 mandatory).
- Lock-in moderate: progress exportable JSON (D1), questions static JSON, images S3-compatible R2.
- `/cdn-cgi/access/claims` client pattern **[unverified]** — use server-side JWT/plugin.
- Sources (official, 2026-12-09): cloudflare.com/plans/sase-zero-trust · developers.cloudflare.com/pages/platform/limits · cloudflare-one access JWT/OTP docs · d1/r2/workers pricing · clerk.com/pricing · vercel.com/pricing · supabase.com/pricing · firebase.google.com/pricing · docs.cloud.google.com/free

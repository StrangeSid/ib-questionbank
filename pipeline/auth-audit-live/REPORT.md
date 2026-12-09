# Live Google sign-in reproduction — exams.sidevv.xyz (fresh context, Safari GUI)

Date (UTC): 2026-12-10 ~05:36–05:40Z. Agent: Fixer subagent, fresh-context reproduction only. No code edits.
Scope dir: `ib-questionbank/pipeline/auth-audit-live/` (`run_repro.sh`, `poll_hops.applescript`, `hops-scrubbed.log`, this report).

## Safety / method constraints honored

- Operated ONLY on agent-created Safari window id **40345** (blank new window, addressed by id in every
  AppleScript). User windows (Clerk dashboard id 36505, Google Cloud console id 40068) never navigated or
  closed; owner was concurrently active in them — observed read-only counts only at start.
- **Private window deviation (documented):** attempt to create a true Safari Private window via
  AppleScript `private:true` failed (`-1700` cannot convert properties of document); Shift-Cmd-N keystroke
  via System Events had no effect. Fell back to a fresh normal window/tab. Rationale: Safari Private
  Browsing isolates cookies, so the saved Google profile chooser (required for the authorized owner-account
  click, no password entry) cannot appear there; and there was no user session to destroy (prod users=0,
  both human attempts returned signed-out). Fresh-tab state was probed before clicking (below).
- "Allow JavaScript from Apple Events" in Safari was **already ON** before this session (probe `1+1 → 2`
  on agent's own blank window succeeded immediately; nothing toggled, nothing to restore).
- No password entry anywhere. Chooser clicks: owner account `[data-identifier="siddhantharsoda11@gmail.com"]`
  only. Total real chooser submissions: **2** (attempt 1 + attempt 2 below), after which clicking stopped
  per max-2 rule. Two earlier probe clicks hit "target-absent" (page not ready) and submitted nothing.
- All secret param VALUES redacted (code/state/client_id/nonce/tokens/dsh/part). Param NAMES, hosts, paths,
  and search-vs-hash locations preserved. Raw URL logs deleted after scrubbing to `hops-scrubbed.log`.

## Hop table (both attempts identical in shape)

| # | Timestamp UTC | Hop (origin + path) | Search params (names only) | Hash |
|---|---|---|---|---|
| 0 | 05:36:44Z (a1) | `https://exams.sidevv.xyz/` — gate load | [] | none |
| 1 | a1/a2 | Click `Continue with Google` (`signInGoogle`) → Clerk `authenticateWithRedirect({strategy:"oauth_google", redirectUrl: origin+pathname})` | — | — |
| 2 | 05:36:5xZ (a1) | `https://accounts.google.com/v3/signin/accountchooser` | access_type, claims, client_id, prompt(`select_account`), **redirect_uri=`https://clerk.sidevv.xyz/v1/oauth_callback`**, response_type(`code`), scope(`openid email profile`), state, dsh, o2v, service, flowName, opparams, continue(→`/signin/oauth/v3/consent`), app_domain(`clerk.sidevv.xyz`) | none |
| 3 | 05:37:09–10Z (a1) | Owner account clicked (target present, **no password field**, 5 identifiers listed; others not recorded) | — | — |
| 4 | 05:37:11Z | `https://accounts.google.com/ServiceLogin` → `/InteractiveLogin` | (ServiceLogin: subset incl. redirect_uri, state; InteractiveLogin: authuser, continue, rart, dsh) | none |
| 5 | 05:37:12Z | `https://accounts.google.com/signin/oauth/v3/consent` | authuser, part, flowName, as, client_id, requestPath, pli, rapt | none |
| 6 | ~05:37:12–13Z | `https://clerk.sidevv.xyz/v1/oauth_callback` (Clerk FAPI exchange; sub-second, not separately sampled by the ~1 Hz external poller on a1; see user Clerk logs: `external_account_connected_payload` exists) | code, state (inferred, not captured) | none |
| 7 | 05:37:13Z (a1) | **`https://exams.sidevv.xyz/#` — LANDING. Bare: NO search, NO `__clerk_status`, NO `__clerk_handshake`, NO hash route.** 7 consecutive external polls from first sighting all bare. | **[]** | empty (`#` only, `location.hash === ""`) |
| 7′ | a2 ~05:38:3xZ | Same bare landing `https://exams.sidevv.xyz/#` (tight poller script failed to parse — disclosed below; landing evidence = Navigation Timing + state, identical to a1) | **[]** | empty |

## Return-page forensics (priority 2 probes, both attempts + synthetic test in §Synthetic)

Pre-click baseline (a1, fresh tab): gate visible ("Sign in to continue / Continue with Google"),
`window.Clerk` loaded, `Clerk.user = null`; visible cookies `__client_uat=0; __client_uat_zNocr_5O=0;
__client_uat_Xa9j0GOT=0; __clerk_db_jwt_Xa9j0GOT=dvb_3NGYFu3Ep6nGNaeHF1L4W26SeEx`; localStorage keys:
`__clerk_protect_st:*`, `__clerk_protect_pid`, `__clerk_environment`; `GET /api/me` → **401**
`{"error":"Unauthorized"}`.

On return (a1 and a2 consistent):

- `location.href = https://exams.sidevv.xyz/#`; `location.search = ""`.
- **Navigation Timing entry name: `https://exams.sidevv.xyz/` searchParams=[] hashLen=0, redirectCount=0**
  (original landing URL retained by the browser — see synthetic test proving retention). Referrer = origin
  `https://accounts.google.com/` (policy-stripped).
- `Clerk.user = null`; `Clerk.session` = none; `Clerk.client.signIn.status = "needs_identifier"` with a
  **fresh** attempt id minted by the return load's own `/v1/client` call (a1 `sia_3NGku30TkxmPLpeDpq03067qTc2`,
  a2 `sia_3NGl6b5mGDslYEuqxbEHfKnJKSS` — neither is a Google attempt); `signIn.createdSessionId = null`;
  `signUp.status = null`; `ClerkAuth.ready = true`, `ClerkAuth.user = null` → gate re-rendered signed-out
  (race ruled out: init completed, user genuinely null). Gate visible both times.
- Cookies **byte-identical before/after** (same 4 names; `__clerk_db_jwt_Xa9j0GOT` value unchanged across
  a1 and a2): the satellite callback never rotated/synced the app-domain client jar.
- localStorage key set unchanged (same 5 `__clerk_*` keys).
- Paired fetches in return-page context: `GET https://clerk.sidevv.xyz/v1/environment?__clerk_api_version=2025-11-10`
  → **200**; `GET /v1/client` → 200 with **`sessions: []`** and the fresh `needs_identifier` sign-in
  (supported factors include `oauth_google`) — the browser's Clerk client jar does NOT contain the
  completed Google attempt; `GET /api/me` → **401** `{"error":"Unauthorized"}` (no `__session`/Bearer works).
- Performance resources on return doc: only `clerk-js@6` CDN, `/v1/environment`, `/v1/client`
  (a2/synthetic also `/v1/client/sign_ups`). **No handshake call, no `oauth_callback` resource, no request
  carrying `__clerk_status`** (`/v1/client` params: only `__clerk_api_version,_clerk_js_version`).
- Environment displayConfig: `afterSignInUrl`/`afterSignUpUrl = https://exams.sidevv.xyz`;
  `signInForceRedirectUrl`/`signInFallbackRedirectUrl` = null (unset). No service worker (registrations=0).

Console errors: pre-click capture installed via sessionStorage logger on the first document
(`window.onerror` + `unhandledrejection` + wrapped `console.error`, mirrored to sessionStorage):
**[] — zero errors before the Google click**. That capture dies on cross-origin navigation (by design it
cannot survive to the return document); a late capture installed on the return doc caught nothing after.
No error was observed at any point — consistent with the owner's empty-console report and with the app's
silent `catch(e){}` around `handleRedirectCallback` (site/index.html:1042). Return-navigation console
errors during the ~1 s landing window are therefore a stated gap, mitigated by Navigation Timing +
resource-timing + state probes above.

## Synthetic discriminator test (no Google attempt consumed)

Navigated own tab to `https://exams.sidevv.xyz/?__clerk_status=AUDITDUMMY123#/probe` and sampled every 1 s
for 10 s: **URL with search param and hash survived untouched**; Navigation Timing name RETAINED
`searchParams=[__clerk_status] hashLen=7`; Clerk state stayed signed-out; no handshake resource. Proves:
(1) neither `Clerk.load()` nor the app's hash router strips search params (app has no `replaceState`
anywhere — grep-verified; `parseHash()` is read-only); (2) WebKit Navigation Timing retains the original
query — so the clean navName on both real landings means **the callback redirect genuinely arrived at
`exams.sidevv.xyz/` with no `__clerk_status`/`__clerk_handshake` in search or hash**. The "<1 s cleanup
race" theory is dead.

Code/order trace (site/index.html): boot calls `ClerkAuth.init()` first (line 2078, un-awaited), which
awaits `waitForClerk()` + `Clerk.load()`, only THEN reads `location.search + location.hash` for
`__clerk_status|__clerk_handshake` (lines 1040–1042) and calls `handleRedirectCallback({handleStatusCache:true})`
inside a silent catch. Router `render()` runs later and never touches search. So IF params had landed,
this order would have worked (synthetic test confirms params persist through load). They never landed.

## Ranked cause

1. **MOST LIKELY — Clerk v6 redirect contract mismatch: `redirectUrl` without `redirectUrlComplete`.**
   Current code: `authenticateWithRedirect({strategy:"oauth_google", redirectUrl: location.origin + location.pathname})` only.
   Clerk v6 SDK typing/docs define `redirectUrl` as the *callback route that calls `handleRedirectCallback`* and
   `redirectUrlComplete` (typed required in current SDK) as where to land *after* completion. With the app root
   passed as `redirectUrl` and no `redirectUrlComplete`, FAPI `oauth_callback` determined the final redirect
   (afterSignInUrl / bare redirectUrl) and 302'd straight to `https://exams.sidevv.xyz/` **without appending the
   `__clerk_status` ticket** (both landings + navName + resource list prove absence). The app's post-load marker
   check then correctly finds nothing and never calls `handleRedirectCallback` → exchange-on-satellite is never
   redeemed in this browser (db_jwt unchanged; `/v1/client` `sessions:[]` + fresh `needs_identifier`) → gate
   re-renders signed-out, silently. Fits ALL evidence incl. owner's Clerk logs (`external_account_connected_payload`
   exists server-side; attempt abandoned +2h; users=0) and empty console.
   *Fix direction for a later code owner (not applied here): pass `redirectUrlComplete` (dedicated sso-callback
   route that unconditionally calls `handleRedirectCallback`, then navigates), and stop swallowing callback errors.*
2. **Contributing/aggravating — production handshake channel never engages.** Clerk backend docs: in production the
   `__clerk_handshake` arrives as a **cookie**, in dev as a query param. No handshake cookie is visible on the app
   domain and, decisively, `/v1/client` shows the satellite jar itself holds no session/attempt — so neither the
   query-ticket nor the cookie-sync path delivered the completed attempt to this browser. Same root as (1) most
   plausibly; listed separately because even a correct frontend ticket call needs this sync to have happened
   server-side at `oauth_callback`.
3. **Ruled out:** SPA hash-router stripping search (synthetic test + no-replaceState grep); `Clerk.load()` param
   consumption (synthetic, 10 s survival + navName retention); gate render race (init completed `ready=true`,
   user null, `getToken` impossible, `/api/me` 401 — no session exists anywhere, not merely unrendered);
   bot-block on these attempts (none — both flows completed Google exchange to landing; `action_blocked` was on
   earlier automated attempts, not these GUI-profile clicks); password prompt (none presented); wrong-account
   click (target verified present and clicked; consent hop observed).

## Caveats

- Attempt-2 tight poller (`poll_hops.applescript`) failed with an AppleScript parse error (reserved word
  `last` as variable name at line 6; script since fixed and `osacompile`-verified) — returned in ~4 s with an
  error line; attempt-2 landing evidence rests on
  Navigation Timing + state probes (identical to a1), not on dense external polling. Raw (error-only) log deleted.
- The `clerk.sidevv.xyz/v1/oauth_callback` hop itself was not sampled directly (sub-second between consent and
  landing polls on a1); its existence/params are from the Google `redirect_uri` and owner's Clerk logs.
- Clerk docs consulted via ctx7 (`/clerk/javascript`, library + 2 docs queries): `redirectUrl`/`redirectUrlComplete`
  contract, `handleRedirectCallback` semantics, prod-vs-dev `__clerk_handshake` delivery, param names unchanged in
  v6 (`__clerk_status`, `__clerk_handshake` confirmed in installed bundles too).
- Agent window 40345 closed after probing; user windows untouched. No code edited. No password entered.

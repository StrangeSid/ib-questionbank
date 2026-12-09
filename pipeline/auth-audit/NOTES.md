# Frontend return-path audit — Google sign-in lands back at gate (deploy 722af4ce)

Scope: read-only audit of `site/index.html` + Clerk v6.50.1 bundle/source + docs.
No site edits. Mock repro: `mock-test.mjs` (17/17 pass).

## Symptom ↔ Clerk logs (given)

Google account selected → back at `exams.sidevv.xyz/#` → gate again, `Clerk.user` null,
prod users=0. Logs: `external_account_connected_payload` exists (verified email,
`eac_3NGk…`, identification `idn_3NGk…`, `oauth_google`), sign-in attempt
`sia_3NGk…` logs `external_account_not_found`, abandoned +2h. I.e. Google exchange
succeeded and Clerk banked the external account on a sign-up identification, but no
session/user was ever created. That is exactly "transfer never consumed".

## 1. Init trace (file:line)

| Step | Location | Fact |
|---|---|---|
| Clerk script | `index.html:17` | `async` v6 plain bundle (deployed bundle identifies as 6.50.1), `data-clerk-publishable-key=pk_live_…eiQ`, chunk URLs derived from `document.currentScript` |
| Wait for global | `:896-905,1032` | poll `window.Clerk.load` ≤12s |
| Gate shown | `:1023,1030` | buttons wired, gate unhidden immediately on http — signed-out UI from t=0 until `apply()` after load |
| Load | `:1034-1035` | `this._loadPromise = Clerk.load({publishableKey, appearance}); await …` |
| Return check | `:1040-1043` | ** reads `location.search+location.hash` only AFTER load resolves**; calls `handleRedirectCallback({handleStatusCache:true})`, errors swallowed `catch(e){}` |
| Snapshot/listener | `:1044-1057` | `ready=true; user=window.Clerk.user` snapshot, **then** `addListener`, then `apply()` gate decision, then `SyncStore.enableAndPull()` if user |
| Google | `:998-1015` | `client.signIn.authenticateWithRedirect({strategy:"oauth_google", redirectUrl: origin+pathname})` — no `redirectUrlComplete`; any throw → hosted portal (`:950-961`, old `redirect_url` param) |
| Bootstrap order | `:2078,2079,2085` | `ClerkAuth.init()` started (not awaited) before `loadData()`/`render()`; router `parseHash :1176-1188` read-only, file contains **no** `history.replaceState`; `go() :1189` only on nav clicks |

## 2. What Clerk v6.50 actually does on return

From deployed bundle (`@clerk/clerk-js@6` = 6.50.1) and `clerk/javascript@main` source:

- During `load()`: environment+client fetched. Client JSON now carries the pending
  `signIn`/`signUp` attempt state produced by the OAuth verification (for a new user:
  sign-in `firstFactorVerification.status="transferable"`,
  error `external_account_not_found`; sign-up identification `idn_…` banked).
- **Before load() resolves**, `#clearClerkQueryParams()` runs
  (`clerk.ts:3775`, def `:4136-4152`; bundle `#tw` at ~313586/318867):
  `removeClerkQueryParam('__clerk_handshake')` (+nonce/help/synced) deletes them from
  `location.search` via `history.replaceState`
  (`shared/.../queryParams.ts`: `getClerkQueryParam`/`removeClerkQueryParam` use
  `new URL(location.href).searchParams` only). Then status `ready` is emitted.
- `__clerk_status` is **not** OAuth-return vocabulary. In
  `queryParams.ts:25-42` its typed values are email-link verify
  (`verified|transferable|expired|client_mismatch|failed`) and ticket
  (`sign_in|sign_up|complete`). OAuth completion state lives on the client
  signIn/signUp objects, not in a status param. (Bundle popup-transport checks
  `__clerk_status=failed` only on Clerk's own popup-callback error path.)
- `handleRedirectCallback` (`clerk.ts:3080+`, bundle @304529) does **not** parse the
  URL. It runs `_handleRedirectCallback` (`:2719+`) over `client.signIn/signUp`:
  - `si.status==="complete"` → `setActive(createdSessionId)` → navigate after-sign-in URL
  - sign-up externalAccount `transferable` + `EXTERNAL_ACCOUNT_EXISTS` → `signIn.create({transfer:true})`
  - **`si.firstFactorVerification.status==="transferable" || continuation==="transfer_to_sign_up"` → `signUp.create({transfer:true})` → complete: `setActive` / `missing_requirements`: navigate continue-sign-up**
  - fallthrough → `navigateToSignIn()` = `params.signInUrl || displayConfig.signInUrl` (portal) — this is the plain-load portal redirect seen earlier when called unconditionally
- Param names in v6.50: `fallbackSignInUrl`/`fallbackSignUpUrl`/`handleStatusCache` occur **0 times** in the bundle. Current names (Clerk ref): `signInUrl, signUpUrl, continueSignUpUrl, signInForceRedirectUrl, signUpForceRedirectUrl, signInFallbackRedirectUrl, signUpFallbackRedirectUrl` (fallbacks default `/`; signIn/signUpUrl default to portal `displayConfig` URLs).
- `authenticateWithRedirect` in bundle (@167865): sends `redirectUrl: buildUrlWithAuth(redirectUrl)`, `actionCompleteRedirectUrl: redirectUrlComplete` to FAPI create/prepare. Site omits `redirectUrlComplete` → sends undefined.

### Docs quotes

- Legacy OAuth guide (the `authenticateWithRedirect` flow):
  <https://clerk.com/docs/guides/development/custom-flows/authentication/legacy/oauth-connections.md?sdk=js-frontend>
  > "Starts the authentication process by calling `SignIn.authenticateWithRedirect(params)`. This method requires a `redirectUrl` param… Creates a route at the URL that the `redirectUrl` param points to… render the prebuilt `<AuthenticateWithRedirectCallback/>` component or call the `Clerk.handleRedirectCallback()` method"
  Example passes `redirectUrlComplete: '/sign-in/tasks'`.
- New OAuth guide:
  <https://clerk.com/docs/guides/development/custom-flows/authentication/oauth-connections.md?sdk=js-frontend>
  > "The following example **will both sign up _and_ sign in users**, eliminating the need for a separate sign-up page."
  > "In a JavaScript application, call `Clerk.handleRedirectCallback()` on your SSO callback route instead [of `<HandleSSOCallback/>`]."
- SignIn reference: <https://clerk.com/docs/js-frontend/reference/objects/sign-in.md#authenticatewithredirect>
  `redirectUrl` = "callback route… that calls `Clerk.handleRedirectCallback`"; `redirectUrlComplete` listed as required `string`.
- Clerk reference: <https://clerk.com/docs/js-frontend/reference/objects/clerk.md#handleredirectcallback>
  > "Completes a custom OAuth or SAML redirect flow that was started by calling `SignIn.authenticateWithRedirect(params)` or `SignUp.authenticateWithRedirect(params)`."
  Params type `HandleOAuthCallbackParams`; force/fallback redirect URLs default `/`, signIn/signUpUrl default to displayConfig portal URLs.

## 3. Ranked root causes

### R1 (ROOT, high confidence) — Post-load handshake check is dead; transfer never runs
Site reads return params at `:1040` **after** `await Clerk.load()` (`:1035`), but v6
`load()` strips `__clerk_handshake` from search before resolving. Real OAuth return
for `redirectUrl=https://exams.sidevv.xyz/` carries the handshake in **search**
(FAPI sets searchParams on the callback URL; our redirectUrl has no fragment). There
is no `__clerk_status` on OAuth return to rescue the condition. ⇒
`handleRedirectCallback` never called ⇒ `signUp.create({transfer:true})`/`setActive`
never executed ⇒ attempt abandoned, identification banked, users=0, gate at `/`.
Mock scenario A reproduces exactly; B (status present) and C (plain load) behave correctly.

### R2 (high, latent) — Callback invoked with ignored/empty params + errors swallowed
`:1042` passes `{handleStatusCache:true}` (v5-era, ignored in v6.50), no
force-redirect/signInUrl/signUpUrl, and `catch(e){}` hides everything — e.g.
`clerkOAuthCallbackDidNotCompleteSignInSignUp` throw when transfer neither completes
nor `missing_requirements`, or FAPI errors when instance sign-up is disabled.
`missing_requirements` would navigate to portal `signUpUrl/continue` (displayConfig
default) — survivable only if portal sign-up page works; unobserved in this incident.
After fix R1, R2 becomes the next failure surface; must log + surface errors.

### R3 (medium) — `redirectUrlComplete` missing on `authenticateWithRedirect`
`:1007-1010`. Docs type it required; bundle forwards `actionCompleteRedirectUrl:
undefined`. Probably tolerated (FAPI defaults), but fix explicitly.

### R4 (low) — Listener registered after callback+snapshot
`:1042-1048`. Today snapshot-after-callback masks it; register listener before
callback so `setActive` emissions drive `apply()`/sync directly.

### R5 (demoted, evidence against) — SPA hash router swallowing params
Router never rewrites the URL (no `replaceState` in file; `parseHash` read-only;
`init()` starts before first `render()`). Fragment-only params would pass site's
condition but Clerk helpers are search-only ⇒ client attempt stale ⇒ callback
fallthrough to portal (not observed; user landed at app gate). Return params are in
search. Not root.

### R6 (low) — redirectUrl allowlist / trailing slash
`origin+pathname` = `https://exams.sidevv.xyz/`. Google navigation itself succeeded
(account-select reached), so FAPI accepted it; caller confirms allowlist crest entries
`https://exams.sidevv.xyz/` and `/*`. Not root.

### R7 (verify in dashboard lane, frontend cannot fix) — instance sign-up enabled?
Transfer requires sign-up enabled + Google connection usable for sign-up. If prod
instance has sign-up disabled, `signUp.create({transfer:true})` errors → (today:
swallowed). Strategy name `oauth_google` is correct for v6; sign-in-only entry point
is correct **because** callback transfers (docs quote above) — contingent on R1+R7.

Session detection (`Clerk.user` = `session?.user`; `getToken :933-940` gated on
ready+user+session; `SyncStore` pull `/api/progress :1095+` only when user) is
downstream of R1, not causal.

## 4. Recommended fixes (diff sketches — NOT applied)

### Fix A (minimal, recommended): capture-before-load + pending-state guard + correct params
```diff
   async init(){
     this.wireGateButtons();
     if (!this.isHttp()){ …; return false; }
+    /* Capture BEFORE Clerk.load(): v6 load() strips __clerk_handshake
+       from search (replaceState) before its promise resolves. */
+    const retBeforeLoad = location.search + location.hash;
+    const hadClerkParams = retBeforeLoad.indexOf("__clerk_") >= 0;
     const gate = this.gateEl();
     if (gate) gate.hidden = false;
     try{
       await waitForClerk(12000);
       if (!window.Clerk || !window.Clerk.load) throw new Error("Clerk unavailable");
       this._loadPromise = window.Clerk.load({publishableKey:CLERK_PUBLISHABLE_KEY, appearance:this.appearance()});
       await this._loadPromise;
-      const ret = location.search + location.hash;
-      if (window.Clerk.handleRedirectCallback && (ret.indexOf("__clerk_status") >= 0 || ret.indexOf("__clerk_handshake") >= 0)){
-        try{ await window.Clerk.handleRedirectCallback({handleStatusCache:true}); }catch(e){}
-      }
-      this.ready = true;
-      this.user = window.Clerk.user || null;
-      if (window.Clerk.addListener && !this._listening){
-        this._listening = true;
-        window.Clerk.addListener(({user})=>{
-          this.user = user || null;
-          this.apply();
-          if (this.user){ SyncStore.enableAndPull(); }
-          else { SyncStore.enabled = false; }
-        });
-      }
+      this.ready = true;
+      if (window.Clerk.addListener && !this._listening){
+        this._listening = true;
+        window.Clerk.addListener(({user})=>{
+          this.user = user || null;
+          this.apply();
+          if (this.user){ SyncStore.enableAndPull(); }
+          else { SyncStore.enabled = false; }
+        });
+      }
+      /* Call callback only on a real return: captured params OR a pending
+         client attempt. Unconditional call falls through to portal sign-in. */
+      const c = window.Clerk.client;
+      const pending = !!(c && ((c.signIn && c.signIn.id) || (c.signUp && c.signUp.id)));
+      if (window.Clerk.handleRedirectCallback && (hadClerkParams || pending)){
+        try{
+          await window.Clerk.handleRedirectCallback({
+            signInForceRedirectUrl: location.origin + location.pathname + "#/",
+            signUpForceRedirectUrl: location.origin + location.pathname + "#/",
+          });
+        }catch(e){ console.error("Clerk OAuth callback failed", e); /* surface in gate note */ }
+      }
+      this.user = window.Clerk.user || null;
```
Note: `missing_requirements` still navigates to portal continue (displayConfig
default) — acceptable fallback; if product wants in-app continue page later, pass
`continueSignUpUrl` + build the page. Do **not** pass `signInUrl/signUpUrl` (would
point fallthrough at this SPA, hiding real errors).

```diff
         await window.Clerk.client.signIn.authenticateWithRedirect({
           strategy: "oauth_google",
-          redirectUrl: location.origin + location.pathname
+          redirectUrl: location.origin + location.pathname,
+          redirectUrlComplete: location.origin + location.pathname + "#/"
         });
```

### Fix B (docs-canonical, larger): dedicated callback path
Serve same `index.html` at `/sso-callback` (Pages rewrite), set
`redirectUrl: origin+"/sso-callback"`, and in `init()` branch:
`if (location.pathname.endsWith("/sso-callback")) { await load; await handleRedirectCallback({signInForceRedirectUrl: appRoot, signUpForceRedirectUrl: appRoot}); }`
— unconditional on that path only, so plain-load portal fallthrough cannot trigger.
More deploy surface (rewrite + allowlist `…/sso-callback`); Fix A achieves the same
guard without routing changes.

### Fix C (future): Core-3 `signIn.sso()` + `HandleSSOCallback`
Plain-script bundle has no React component; docs' JS equivalent is
`handleRedirectCallback` with `customNavigate` callbacks (Fix A/B shape). Revisit
only if migrating bundles.

## 5. Local repro

`node ib-questionbank/pipeline/auth-audit/mock-test.mjs` → 17/17 PASS.
Static line-order assertions + simulated v6 load-cleanup + `_handleRedirectCallback`
branch replica. Scenario A (handshake-only search return): current site code →
callback never called → abandoned+gate; fixed logic → transfer completes.
Headless-Chrome live-Google completion skipped: automation is bot-blocked per caller
context and stubbed-Clerk simulation covers the gate state machine deterministically.

## 6. Verify-next (dashboard/MCP lane)

1. Prod instance: sign-up **enabled**; Google connection enabled for sign-up.
2. Dashboard `afterSignInUrl`/`afterSignUpUrl` values (force-redirect params in Fix A override).
3. After Fix A deploy: retry human Google sign-in; expect `sign_up` attempt
   `complete` + user created; if `missing_requirements`, note portal-continue landing.

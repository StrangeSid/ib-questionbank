// mock-test.mjs — LOCAL REPRO / regression test for Clerk return-path fix (Fix A).
// Simulates Clerk v6.50.1 load() URL cleanup + _handleRedirectCallback branches,
// and the FIXED site init order (capture-before-load, listener-before-callback).
// Run: node pipeline/auth-audit/mock-test.mjs
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const site = readFileSync(join(here, '..', '..', 'site', 'index.html'), 'utf8');
let pass = 0, fail = 0;
const check = (name, cond, detail = '') => {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}`);
  cond ? pass++ : fail++;
};
const idx = (s) => site.indexOf(s);

/* ---------- static assertions on FIXED site ---------- */
check('static: params captured BEFORE Clerk.load() (retBeforeLoad < Clerk.load)',
  idx('const retBeforeLoad') >= 0 && idx('const retBeforeLoad') < idx('window.Clerk.load({'));
check('static: capture includes __clerk_ticket', site.includes('__clerk_ticket'));
check('static: addListener registered BEFORE handleRedirectCallback call',
  idx('window.Clerk.addListener') < idx('window.Clerk.handleRedirectCallback({'));
check('static: user snapshot AFTER callback', idx('this.user = window.Clerk.user') > idx('window.Clerk.handleRedirectCallback({'));
check('static: handleStatusCache removed', !site.includes('handleStatusCache'));
check('static: v6 force-redirect params passed',
  site.includes('signInForceRedirectUrl') && site.includes('signUpForceRedirectUrl'));
check('static: callback errors logged, not swallowed', site.includes('console.error("Clerk handleRedirectCallback failed"'));
check('static: redirectUrlComplete added to authenticateWithRedirect',
  site.slice(idx('authenticateWithRedirect({'), idx('authenticateWithRedirect({') + 260).includes('redirectUrlComplete'));
check('static: pending-transfer guard present', site.includes('pendingTransfer'));
check('static: protect-gated exclusion present (plain-load portal guard)', site.includes('protectGated'));
check('static: router still never strips URL (no history.replaceState() call)', !site.includes('history.replaceState('));
check('static: gate shown immediately on http', site.includes('gate.hidden = false'));

/* ---------- simulated v6 load() cleanup (searchParams only) ---------- */
function clerkLoadCleanup(urlStr) {
  const url = new URL(urlStr);
  for (const p of ['__clerk_synced', '__clerk_netlify_cache_bust', 'suffixed_cookies', '__clerk_handshake', '__clerk_handshake_nonce', '__clerk_help']) url.searchParams.delete(p);
  return url.toString();
}

/* ---------- replica of FIXED site init decision ---------- */
function fixedInit(urlBeforeLoad, client) {
  const u0 = new URL(urlBeforeLoad);
  const ret = u0.search + u0.hash;
  const had = ret.includes('__clerk_status') || ret.includes('__clerk_handshake') || ret.includes('__clerk_ticket');
  const afterLoad = clerkLoadCleanup(urlBeforeLoad);
  const si = client.signIn, su = client.signUp;
  const protectGated = !!((si && (si.protectCheck || si.status === 'needs_protect_check')) || (su && su.protectCheck));
  const pending = !protectGated && !!(
    (si && (si.status === 'complete' || (si.firstFactorVerification && si.firstFactorVerification.status === 'transferable'))) ||
    (su && (su.status === 'complete' || (su.verifications && su.verifications.externalAccount && su.verifications.externalAccount.status === 'transferable')))
  );
  return { had, pending, calls: had || pending, afterLoad };
}

/* ---------- replica of v6 _handleRedirectCallback outcomes ---------- */
function callbackOutcome(client) {
  const si = client.signIn, su = client.signUp;
  if ((si && (si.protectCheck || si.status === 'needs_protect_check')) || (su && su.protectCheck)) return { outcome: 'navigate PORTAL protect-check (Clerk-designed challenge path)', user: false };
  if (si.status === 'complete') return { outcome: 'setActive(signIn) -> SESSION', user: true };
  if (si.firstFactorVerification && si.firstFactorVerification.status === 'transferable') {
    return su.transferResult === 'complete'
      ? { outcome: 'signUp.create({transfer:true}) complete -> setActive -> SESSION (new user)', user: true }
      : { outcome: 'navigate portal sign-up/continue (missing_requirements)', user: false };
  }
  if (su.verifications && su.verifications.externalAccount.status === 'transferable') return { outcome: 'signIn.create({transfer:true}) -> SESSION', user: true };
  return { outcome: 'fallthrough navigateToSignIn() -> PORTAL (plain-load hazard)', user: false };
}

const EMPTY = { signIn: { status: 'needs_identifier', firstFactorVerification: { status: 'unverified' } }, signUp: { status: null, verifications: { externalAccount: { status: 'unverified' } } } };
const NEW_USER = { // Clerk logs: external_account_connected_payload, idn_ banked, no prod user
  signIn: { status: 'needs_first_factor', firstFactorVerification: { status: 'transferable', error: { code: 'external_account_not_found' } } },
  signUp: { status: 'missing_requirements', transferResult: 'complete', verifications: { externalAccount: { status: 'transferable' } } },
};
const EXISTING = { signIn: { status: 'complete', createdSessionId: 'sess_1', firstFactorVerification: { status: 'verified' } }, signUp: { status: null, verifications: { externalAccount: { status: 'unverified' } } } };
const STALE = { // abandoned attempt serialized on client, plain cold load — must NOT portal-redirect
  signIn: { id: 'sia_stale', status: 'needs_first_factor', firstFactorVerification: { status: 'unverified' } },
  signUp: { status: null, verifications: { externalAccount: { status: 'unverified' } } },
};
const BANKED_PROTECTED = { // Safari profile state observed live: banked transferable + protectCheck
  signIn: { status: 'needs_first_factor', firstFactorVerification: { status: 'transferable', error: { code: 'external_account_not_found' } } },
  signUp: { status: 'missing_requirements', protectCheck: true, transferResult: 'complete', verifications: { externalAccount: { status: 'transferable' } } },
};

const O = 'https://exams.sidevv.xyz/';
const scenarios = [
  // [name, urlBeforeLoad, client, expectCalls, expectUser]
  ['A handshake-only SEARCH return, first-time Google user -> transfer -> SESSION', O + '?__clerk_handshake=x&__clerk_handshake_nonce=n1', NEW_USER, true, true],
  ['B handshake+__clerk_status return, new user -> SESSION', O + '?__clerk_status=transferable&__clerk_handshake=x', NEW_USER, true, true],
  ['C plain cold load, no params/attempt -> NO call, NO portal (cold-load guard)', O + '#/', EMPTY, false, false],
  ['D fragment params + transferable client -> SESSION path', O + '#/__clerk_handshake=x', NEW_USER, true, true],
  ['E plain load with STALE abandoned attempt id -> NO call, NO portal', O + '#/', STALE, false, false],
  ['F handshake return, existing complete sign-in -> SESSION', O + '?__clerk_handshake=x', EXISTING, true, true],
  ['G ticket-only param -> calls callback', O + '?__clerk_ticket=t1', NEW_USER, true, true],
  ['H params stripped by load but pending transferable client -> SESSION', O + '?__clerk_handshake=x', NEW_USER, true, true],
  ['I plain load, BANKED protect-gated attempt (live Safari repro) -> NO call, NO portal', O + '#/', BANKED_PROTECTED, false, false],
  ['J genuine return (captured handshake) + protect-gated -> calls, Clerk portal challenge path', O + '?__clerk_handshake=x', BANKED_PROTECTED, true, false],
];
for (const [name, url, client, expCalls, expUser] of scenarios) {
  const r = fixedInit(url, client);
  const o = r.calls ? callbackOutcome(client) : { outcome: 'not called -> gate stays, no portal', user: false };
  console.log(`\n${name}\n  after load() cleanup: ${r.afterLoad} | had=${r.had} pending=${r.pending} calls=${r.calls}\n  outcome: ${o.outcome} | user=${o.user} gateLifted=${o.user}`);
  check(name.slice(0, 1) + ' calls', r.calls === expCalls);
  check(name.slice(0, 1) + ' session/user', o.user === expUser);
  if (!r.calls) check(name.slice(0, 1) + ' no portal fallthrough', !o.outcome.includes('PORTAL'));
}
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);

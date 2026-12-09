/**
 * Legacy Cloudflare Access shim -- the Access plugin is GONE (its edge
 * authorized exchange never minted sessions for this app; see run logs
 * 6-11 in README_DEPLOY.md). Authentication is now Clerk Bearer-token
 * verification in ./clerk.ts.
 *
 * This module only re-exports jsonError so the untouched /img route's
 * existing import keeps working. Do not add Access config back here.
 */
export { jsonError } from "./clerk";

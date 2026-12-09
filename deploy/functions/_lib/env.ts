/** Bindings declared in wrangler.toml -- keep in sync with that file. */
export interface Env {
  DB: D1Database;
  IMAGES: R2Bucket;
  /**
   * Clerk secret key. Set ONLY via
   * `wrangler pages secret put CLERK_SECRET_KEY --project-name ib-questionbook`
   * (never commit the value). Used by _lib/clerk.ts to fetch the JWKS and
   * verify Bearer session tokens. Optional here so local typecheck/preview
   * without the secret still compiles; verification fails closed without it.
   */
  CLERK_SECRET_KEY?: string;
}

/**
 * @deprecated Legacy shape populated by the removed Cloudflare Access
 * plugin. Kept only because the untouched /img route still names this
 * type in its EventContext generic; it carries no data any more.
 */
export interface AccessData {
  cloudflareAccessJWT?: {
    payload?: {
      email?: string;
      sub?: string;
      [key: string]: unknown;
    };
  };
}

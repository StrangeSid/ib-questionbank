import { verifyToken } from "@clerk/backend";
import type { Env } from "./env";

/**
 * Clerk session-token verification for the Pages Functions API.
 *
 * The client sends the Clerk session token as `Authorization: Bearer <jwt>`
 * (from `Clerk.session.getToken()` in the browser). We verify it server-side
 * with @clerk/backend's verifyToken, which fetches the instance JWKS using
 * CLERK_SECRET_KEY (set only via `wrangler pages secret put` -- never in
 * source). Any failure -- missing header, bad/expired token, missing
 * secret -- fails closed: callers get null and must answer 401 (missing
 * secret is reported as a distinct 500 by verifyClerkUserResult so the
 * misconfiguration is diagnosable, still without serving data).
 *
 * Identity is ALWAYS the verified `sub` claim. Never accept a user id or
 * email from the request body/query.
 */
export interface ClerkUser {
  /** Clerk user id (JWT `sub`) -- the stable user_key for progress rows. */
  id: string;
  sub: string;
  /** Present only if the session-token claims carry an email. */
  email?: string;
}

export type ClerkVerifyResult =
  | { ok: true; user: ClerkUser }
  | { ok: false; status: 401 | 500; error: string };

function bearerToken(request: Request): string | null {
  const header = request.headers.get("Authorization") || "";
  const match = /^Bearer\s+(.+)$/i.exec(header.trim());
  return match ? match[1].trim() : null;
}

export async function verifyClerkUser(
  request: Request,
  env: Env,
): Promise<ClerkVerifyResult> {
  const token = bearerToken(request);
  if (!token) {
    return { ok: false, status: 401, error: "Unauthorized" };
  }
  const secretKey = env.CLERK_SECRET_KEY;
  if (!secretKey) {
    // Fail closed, but say why: the wrangler secret is not set on this
    // deployment (see README_DEPLOY.md Clerk run log).
    return { ok: false, status: 500, error: "Auth not configured" };
  }
  try {
    const payload = await verifyToken(token, { secretKey });
    const sub = typeof payload?.sub === "string" ? payload.sub : "";
    if (!sub) {
      return { ok: false, status: 401, error: "Unauthorized" };
    }
    const rawEmail = (payload as { email?: unknown }).email;
    const email =
      typeof rawEmail === "string" && rawEmail.includes("@")
        ? rawEmail.toLowerCase()
        : undefined;
    return { ok: true, user: { id: sub, sub, email } };
  } catch {
    return { ok: false, status: 401, error: "Unauthorized" };
  }
}

export function jsonError(message: string, status: number): Response {
  return Response.json({ error: message }, { status });
}

import { jsonError, verifyClerkUser } from "../_lib/clerk";
import type { Env } from "../_lib/env";

/**
 * GET /api/me -- display/debug only.
 * The client sends its Clerk session token as a Bearer header; this
 * handler verifies it server-side (_lib/clerk.ts) and derives the
 * identity from the verified claims. The client must never send a
 * user id. Unauthenticated requests fail closed with 401.
 */
async function handle(
  context: EventContext<Env, string, Record<string, unknown>>,
): Promise<Response> {
  if (context.request.method !== "GET") {
    return jsonError("Method not allowed", 405);
  }
  const result = await verifyClerkUser(context.request, context.env);
  if (!result.ok) {
    return jsonError(result.error, result.status);
  }
  const user = result.user;
  return Response.json({
    id: user.id,
    sub: user.sub,
    email: user.email ?? null,
  });
}

export const onRequest = handle;

import { jsonError, verifyClerkUser } from "../_lib/clerk";
import type { Env } from "../_lib/env";

/**
 * GET  /api/progress  -> { id, sections: [{ section, value, updated_at }] }
 * PUT  /api/progress  -> body { section, value, updated_at? }
 *                     or { sections: [{ section, value, updated_at? }, ...] }
 *                     (POST accepted as an alias for PUT)
 *
 * Identity is ALWAYS the verified Clerk token `sub` (user_key) -- any
 * user_key/email in the body is ignored. Unauthenticated requests fail
 * closed with 401. `value` is stored as a JSON
 * string; pass a string to store verbatim, or any JSON value to store
 * its JSON.stringify() form. `updated_at` (epoch ms) defaults to now;
 * a write only overwrites a row when its updated_at >= the stored one
 * (per-section last-write-wins, stale devices cannot clobber newer data).
 */

const SECTIONS = new Set(["answers", "bookmarks", "notes", "prefs"]);
const MAX_VALUE_CHARS = 1_000_000;

interface ProgressRow {
  section: string;
  value: string;
  updated_at: number;
}

interface SectionInput {
  section: string;
  value: string;
  updated_at: number;
}

function parseSectionInput(raw: unknown): SectionInput | Response {
  if (typeof raw !== "object" || raw === null) {
    return jsonError("Expected a JSON object body", 400);
  }
  const body = raw as Record<string, unknown>;
  const section = body.section;
  if (typeof section !== "string" || !SECTIONS.has(section)) {
    return jsonError(
      `section must be one of: ${[...SECTIONS].join(", ")}`,
      400,
    );
  }
  if (!("value" in body) || body.value === undefined) {
    return jsonError("value is required", 400);
  }
  const value =
    typeof body.value === "string" ? body.value : JSON.stringify(body.value);
  if (value.length > MAX_VALUE_CHARS) {
    return jsonError("value too large", 413);
  }
  let updatedAt = Date.now();
  if (body.updated_at !== undefined) {
    if (
      typeof body.updated_at !== "number" ||
      !Number.isFinite(body.updated_at) ||
      body.updated_at <= 0
    ) {
      return jsonError("updated_at must be a positive epoch-ms number", 400);
    }
    updatedAt = Math.floor(body.updated_at);
  }
  return { section, value, updated_at: updatedAt };
}

async function readSections(
  env: Env,
  userKey: string,
  only?: string[],
): Promise<ProgressRow[]> {
  if (only && only.length > 0) {
    const placeholders = only.map(() => "?").join(", ");
    const { results } = await env.DB.prepare(
      `SELECT section, value, updated_at FROM user_progress
        WHERE user_key = ? AND section IN (${placeholders})`,
    )
      .bind(userKey, ...only)
      .all<ProgressRow>();
    return results;
  }
  const { results } = await env.DB.prepare(
    `SELECT section, value, updated_at FROM user_progress WHERE user_key = ?`,
  )
    .bind(userKey)
    .all<ProgressRow>();
  return results;
}

async function handle(
  context: EventContext<Env, string, Record<string, unknown>>,
): Promise<Response> {
  const result = await verifyClerkUser(context.request, context.env);
  if (!result.ok) {
    return jsonError(result.error, result.status);
  }
  const user = result.user;
  const { request, env } = context;

  if (request.method === "GET") {
    const sections = await readSections(env, user.id);
    return Response.json({
      id: user.id,
      sub: user.sub,
      email: user.email ?? null,
      sections,
    });
  }

  if (request.method === "PUT" || request.method === "POST") {
    let body: unknown;
    try {
      body = await request.json();
    } catch {
      return jsonError("Body must be valid JSON", 400);
    }

    let inputs: SectionInput[] = [];
    const maybeBatch = (body as Record<string, unknown>)?.sections;
    if (Array.isArray(maybeBatch)) {
      // Last occurrence of a section in the batch wins.
      const bySection = new Map<string, SectionInput>();
      for (const item of maybeBatch) {
        const parsed = parseSectionInput(item);
        if (parsed instanceof Response) return parsed;
        bySection.set(parsed.section, parsed);
      }
      inputs = [...bySection.values()];
    } else {
      const parsed = parseSectionInput(body);
      if (parsed instanceof Response) return parsed;
      inputs = [parsed];
    }
    if (inputs.length === 0) {
      return jsonError("No sections to save", 400);
    }

    const stmt = env.DB.prepare(
      `INSERT INTO user_progress (user_key, section, value, updated_at)
       VALUES (?, ?, ?, ?)
       ON CONFLICT (user_key, section) DO UPDATE
         SET value = excluded.value, updated_at = excluded.updated_at
       WHERE excluded.updated_at >= user_progress.updated_at`,
    );
    await env.DB.batch(
      inputs.map((i) =>
        stmt.bind(user.id, i.section, i.value, i.updated_at),
      ),
    );

    // Return what is actually stored (a stale write is silently skipped).
    const sections = await readSections(
      env,
      user.id,
      inputs.map((i) => i.section),
    );
    return Response.json({
      id: user.id,
      sub: user.sub,
      email: user.email ?? null,
      sections,
    });
  }

  return jsonError("Method not allowed", 405);
}

export const onRequest = handle;

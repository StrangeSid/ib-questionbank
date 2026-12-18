import { jsonError } from "../_lib/access";
import type { AccessData, Env } from "../_lib/env";

/**
 * GET|HEAD /img/<key> -> streams object <key> from the private R2 bucket
 * `ibqb-images` (binding IMAGES). NOT Access-plugin gated in front of the
 * handler: the Access APPLICATION gates the whole exams.sidevv.xyz subdomain
 * at the edge, so /img needs no second gate (and an ungated pages.dev preview
 * must still load figures). /api/* keeps the plugin for identity (fail-closed).
 * Crop keys only (e.g. /img/q-physics-kinematics-001.png) -- never
 * put source PDFs in the bucket. Missing keys are 404.
 *
 * Cache: `private, max-age=31536000, immutable` -- keys are treated as
 * immutable/versioned, so publish changed crops under a NEW key.
 */

const CONTENT_TYPES: Record<string, string> = {
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  gif: "image/gif",
  webp: "image/webp",
  avif: "image/avif",
  svg: "image/svg+xml",
  bmp: "image/bmp",
  ico: "image/x-icon",
  mp3: "audio/mpeg",
  m4a: "audio/mp4",
  ogg: "audio/ogg",
  wav: "audio/wav",
  pdf: "application/pdf",
};

function guessContentType(key: string): string {
  const ext = key.split(".").pop()?.toLowerCase();
  return (ext && CONTENT_TYPES[ext]) || "application/octet-stream";
}

async function handle(
  context: EventContext<Env, "path", AccessData>,
): Promise<Response> {
  const { request, env, params } = context;
  if (request.method !== "GET" && request.method !== "HEAD") {
    return jsonError("Method not allowed", 405);
  }

  const rawParts = Array.isArray(params.path)
    ? params.path
    : [params.path ?? ""];
  const parts = rawParts.map((p) => {
    try {
      return decodeURIComponent(p);
    } catch {
      return p;
    }
  });
  const key = parts.filter(Boolean).join("/");

  if (
    !key ||
    key.startsWith("/") ||
    key.includes("\\") ||
    key.split("/").some((segment) => segment === "." || segment === "..")
  ) {
    return new Response("Not found", {
      status: 404,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Cache-Control": "no-store",
      },
    });
  }

  const rangeHeader = request.headers.get("Range");
  const object =
    request.method === "GET" && rangeHeader
      ? await env.IMAGES.get(key, { range: request.headers })
      : await env.IMAGES.get(key);
  if (!object) {
    return new Response("Not found", {
      status: 404,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Cache-Control": "no-store",
      },
    });
  }

  const etag = object.httpEtag ?? object.etag;
  const headers = new Headers({
    "Content-Type":
      object.httpMetadata?.contentType ?? guessContentType(key),
    "Cache-Control": "private, max-age=31536000, immutable",
    "Accept-Ranges": "bytes",
  });
  if (etag) {
    headers.set("ETag", etag);
    if (!rangeHeader && request.headers.get("If-None-Match") === etag) {
      return new Response(null, { status: 304, headers });
    }
  }

  if (request.method === "HEAD") {
    if (object.size !== undefined) {
      headers.set("Content-Length", String(object.size));
    }
    return new Response(null, { headers });
  }

  const range = object.range as
    | { offset?: number; length?: number; suffix?: number }
    | undefined;
  if (rangeHeader && range && object.size !== undefined) {
    const start =
      range.offset !== undefined
        ? range.offset
        : Math.max(0, object.size - (range.suffix ?? 0));
    const len =
      range.length !== undefined ? range.length : object.size - start;
    const end = start + len - 1;
    headers.set("Content-Range", `bytes ${start}-${end}/${object.size}`);
    headers.set("Content-Length", String(len));
    return new Response(object.body, { status: 206, headers });
  }

  if (object.size !== undefined) {
    headers.set("Content-Length", String(object.size));
  }
  return new Response(object.body, { headers });
}

export const onRequest = handle;

import "server-only";

import { studioConfig } from "./config";
import { sessionStore } from "./store";
import type { StudioSession } from "./session";

/**
 * The only way the Studio talks to the API (design section 19.2): fixed base URL and path templates (no caller-supplied
 * URL), no caching, no redirects, a timeout, a size cap, and generic errors that never repeat an upstream body. It must
 * not import lib/api.ts, whose server requests are cached for 60 seconds.
 */
const ID = /^(ZD|ZS|ZE)-[0-9]{6,}$/;
const FILTERS = ["status", "review_status", "usage_tier", "source_id", "entry_type", "part_of_speech", "domain"] as const;
const MAX_BYTES = 2_000_000;
const TIMEOUT_MS = 15_000;

export type OwnerCall =
  | { kind: "summary" }
  | { kind: "senses"; filters: Record<string, string>; limit?: number; cursor?: string }
  | { kind: "search"; q: string; filters: Record<string, string>; limit?: number; cursor?: string }
  | { kind: "sense" | "history" | "entry"; id: string };

export type OwnerResult = { status: number; body: unknown; retryAfter?: string };

function query(filters: Record<string, string>, limit?: number, cursor?: string): string {
  const params = new URLSearchParams();
  for (const name of FILTERS) {
    const value = filters[name];
    if (value) {
      if (value.length > 64) throw new RangeError("filter");
      params.set(name, value);
    }
  }
  if (limit !== undefined) params.set("limit", String(Math.min(Math.max(Math.trunc(limit), 1), 100)));
  if (cursor) {
    if (cursor.length > 600) throw new RangeError("cursor");
    params.set("cursor", cursor);
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

function target(call: OwnerCall): { method: "GET" | "POST"; path: string; body?: unknown } {
  const base = "/api/v1/owner/dictionary";
  switch (call.kind) {
    case "summary": return { method: "GET", path: `${base}/summary` };
    case "senses": return { method: "GET", path: `${base}/senses${query(call.filters, call.limit, call.cursor)}` };
    case "search": return { method: "POST", path: `${base}/senses/search${query(call.filters, call.limit, call.cursor)}`, body: { q: call.q } };
    case "sense": case "history": case "entry": {
      if (!ID.test(call.id)) throw new RangeError("id");
      const path = call.kind === "entry" ? `${base}/entries/${call.id}` : `${base}/senses/${call.id}${call.kind === "history" ? "/history" : ""}`;
      return { method: "GET", path };
    }
  }
}

const GENERIC: Record<number, [string, string]> = {
  401: ["session_expired", "Your session has ended. Sign in again."],
  403: ["forbidden", "You do not have permission to do that."],
  404: ["not_found", "Not found."],
  422: ["invalid_request", "The request was not valid."],
  429: ["rate_limited", "Too many requests. Wait a moment and try again."],
};

export function genericError(status: number): OwnerResult {
  const [code, message] = GENERIC[status] ?? ["unavailable", "The review service is unavailable. Try again shortly."];
  return { status: GENERIC[status] ? status : 502, body: { error: { code, message } } };
}

async function readCapped(response: Response): Promise<unknown> {
  const length = Number(response.headers.get("content-length"));
  if (Number.isFinite(length) && length > MAX_BYTES) throw new RangeError("too large");
  const reader = response.body?.getReader();
  if (!reader) return null;
  const chunks: Uint8Array[] = [];
  let total = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > MAX_BYTES) {
      await reader.cancel();
      throw new RangeError("too large");
    }
    chunks.push(value);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

export async function callOwnerApi(session: StudioSession, call: OwnerCall): Promise<OwnerResult> {
  let planned;
  try {
    planned = target(call);
  } catch {
    return genericError(422);
  }
  try {
    const response = await fetch(`${studioConfig().apiUrl}${planned.path}`, {
      method: planned.method, cache: "no-store", redirect: "error", signal: AbortSignal.timeout(TIMEOUT_MS),
      headers: {
        authorization: `Bearer ${session.accessToken}`, accept: "application/json",
        ...(planned.body ? { "content-type": "application/json" } : {}),
      },
      body: planned.body ? JSON.stringify(planned.body) : undefined,
    });
    if (response.status === 401) {
      sessionStore().destroy(session.id); // the API no longer accepts the token: the session is over
      return genericError(401);
    }
    if (!response.ok) {
      const error = genericError(response.status);
      const retry = response.headers.get("retry-after");
      return retry && /^[0-9]{1,5}$/.test(retry) ? { ...error, retryAfter: retry } : error;
    }
    return { status: 200, body: await readCapped(response) };
  } catch {
    return genericError(502);
  }
}

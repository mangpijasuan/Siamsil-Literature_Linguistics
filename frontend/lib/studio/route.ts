import "server-only";

import { NextResponse } from "next/server";

import { callOwnerApi, genericError, type OwnerCall, type OwnerResult } from "./api";
import { SESSION_COOKIE } from "./config";
import { currentSession } from "./guard";
import { applyPrivacyHeaders } from "./headers";
export { listParams } from "./query";

/** A JSON response that is never cached and never indexed, errors included. */
export function studioJson(body: unknown, status = 200, init: { retryAfter?: string; clearSession?: boolean } = {}): NextResponse {
  const response = NextResponse.json(body, { status });
  applyPrivacyHeaders(response.headers);
  if (init.retryAfter) response.headers.set("Retry-After", init.retryAfter);
  if (init.clearSession) response.cookies.set(SESSION_COOKIE, "", { path: "/", secure: true, httpOnly: true, sameSite: "strict", maxAge: 0 });
  return response;
}

export function respond(result: OwnerResult): NextResponse {
  return studioJson(result.body, result.status, { retryAfter: result.retryAfter, clearSession: result.status === 401 });
}

/** Run an owner call for the signed-in owner; anyone else gets the same generic 401. */
export async function withOwner(build: () => OwnerCall | null): Promise<NextResponse> {
  const session = await currentSession();
  if (!session) return respond(genericError(401));
  const call = build();
  if (!call) return respond(genericError(422));
  return respond(await callOwnerApi(session, call));
}

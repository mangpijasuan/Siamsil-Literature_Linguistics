import { NextResponse, type NextRequest } from "next/server";

import { createHash, randomBytes } from "node:crypto";

import { APPEARANCE_BOOT_SCRIPT } from "@/lib/appearance";
import { PREFERENCES_BOOT_SCRIPT } from "@/lib/bible/preferences";
import { SESSION_COOKIE, studioConfig } from "@/lib/studio/config";
import { applyPrivacyHeaders, contentSecurityPolicy } from "@/lib/studio/headers";
import { looksLikeId } from "@/lib/studio/session";

// Request interceptor for the owner's Studio. It is a convenience layer, not the security boundary: it cannot see the
// server-side session store, so it only checks that a session cookie is present. Every page and handler checks the
// session itself, and the API checks the owner.
export const config = { matcher: ["/studio", "/studio/:path*", "/api/v1/owner/:path*"] };

const hash = (script: string) => createHash("sha256").update(script).digest("base64");
const BOOT_HASHES = [hash(APPEARANCE_BOOT_SCRIPT), hash(PREFERENCES_BOOT_SCRIPT)];
const OPEN_PATHS = ["/studio/login", "/studio/callback", "/studio/signed-out"];

function privateJson(status: number, code: string, message: string) {
  return new NextResponse(JSON.stringify({ error: { code, message } }), {
    status, headers: applyPrivacyHeaders(new Headers({ "content-type": "application/json" })),
  });
}

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  // The owner API is never reachable through this public site's /api rewrite; it is reached only from this server.
  if (pathname.startsWith("/api/v1/owner/")) return privateJson(404, "not_found", "Not found.");

  const studio = studioConfig();
  if (!studio.enabled) {
    // Off: indistinguishable from a path that does not exist, for pages, data requests and handlers alike.
    return NextResponse.rewrite(new URL("/__studio-not-available", request.url), { headers: applyPrivacyHeaders(new Headers()) });
  }

  const signedIn = looksLikeId(request.cookies.get(SESSION_COOKIE)?.value);
  const open = OPEN_PATHS.includes(pathname) || pathname.startsWith("/studio/signed-out/");
  if (!signedIn && !open) {
    if (pathname.startsWith("/studio/api/")) return privateJson(401, "session_expired", "Your session has ended. Sign in again.");
    return NextResponse.redirect(new URL("/studio/login", request.url), { status: 302, headers: applyPrivacyHeaders(new Headers()) });
  }

  const nonce = randomBytes(16).toString("base64");
  const csp = contentSecurityPolicy(nonce, BOOT_HASHES, process.env.NODE_ENV !== "production");
  const headers = new Headers(request.headers);
  headers.set("content-security-policy", csp);
  headers.set("x-nonce", nonce);
  const response = NextResponse.next({ request: { headers } });
  applyPrivacyHeaders(response.headers);
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

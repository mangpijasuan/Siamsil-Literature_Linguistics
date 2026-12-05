import { NextResponse } from "next/server";

import { FLOW_COOKIE, missingSettings, studioConfig } from "@/lib/studio/config";
import { FLOW_COOKIE_OPTIONS } from "@/lib/studio/guard";
import { applyPrivacyHeaders } from "@/lib/studio/headers";
import { beginSignIn } from "@/lib/studio/oidc";
import { newId } from "@/lib/studio/session";
import { sessionStore } from "@/lib/studio/store";

export const dynamic = "force-dynamic";

// Starts the OIDC authorization-code flow with PKCE. State, nonce and the PKCE verifier stay on the server; the browser
// gets only an opaque, single-use, short-lived identifier in a Lax cookie (the redirect back is a cross-site navigation).
export async function GET() {
  const config = studioConfig();
  if (!config.enabled) return new NextResponse(null, { status: 404 });
  const missing = missingSettings(config);
  if (missing.length) {
    return new NextResponse("Sign-in is not configured.", { status: 503, headers: applyPrivacyHeaders(new Headers({ "content-type": "text/plain" })) });
  }
  try {
    const { url, flow } = await beginSignIn(config);
    const flowId = newId();
    sessionStore().saveFlow(flowId, { ...flow, createdAt: Date.now() });
    const response = NextResponse.redirect(url, 302);
    applyPrivacyHeaders(response.headers);
    response.cookies.set(FLOW_COOKIE, flowId, FLOW_COOKIE_OPTIONS);
    return response;
  } catch {
    return new NextResponse("Sign-in is unavailable.", { status: 503, headers: applyPrivacyHeaders(new Headers({ "content-type": "text/plain" })) });
  }
}

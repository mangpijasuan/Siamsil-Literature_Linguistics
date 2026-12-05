import { NextResponse } from "next/server";

import { FLOW_COOKIE, SESSION_COOKIE, studioConfig } from "@/lib/studio/config";
import { SESSION_COOKIE_OPTIONS } from "@/lib/studio/guard";
import { applyPrivacyHeaders } from "@/lib/studio/headers";
import { completeSignIn } from "@/lib/studio/oidc";
import { sessionStore } from "@/lib/studio/store";

export const dynamic = "force-dynamic";

function refuse(status = 403) {
  const response = new NextResponse("Sign-in was not completed.", { status, headers: applyPrivacyHeaders(new Headers({ "content-type": "text/plain" })) });
  response.cookies.set(FLOW_COOKIE, "", { path: "/", secure: true, httpOnly: true, sameSite: "lax", maxAge: 0 });
  return response;
}

// The provider's redirect. The reason for a refusal is never shown, since it could reveal what is configured.
export async function GET(request: Request) {
  const config = studioConfig();
  if (!config.enabled) return new NextResponse(null, { status: 404 });
  const url = new URL(request.url);
  const cookie = request.headers.get("cookie")?.split(/;\s*/).find((part) => part.startsWith(`${FLOW_COOKIE}=`))?.slice(FLOW_COOKIE.length + 1);
  const flow = sessionStore().takeFlow(cookie); // single use, even when the rest fails
  const code = url.searchParams.get("code");
  const state = url.searchParams.get("state");
  if (!flow || !code || !state || state !== flow.state || url.searchParams.has("error")) return refuse();
  try {
    const identity = await completeSignIn(config, { code, verifier: flow.verifier, nonce: flow.nonce });
    const session = sessionStore().create(identity);
    const response = NextResponse.redirect(new URL("/studio", config.redirectUri!), 302);
    applyPrivacyHeaders(response.headers);
    response.cookies.set(SESSION_COOKIE, session.id, SESSION_COOKIE_OPTIONS);
    response.cookies.set(FLOW_COOKIE, "", { path: "/", secure: true, httpOnly: true, sameSite: "lax", maxAge: 0 });
    return response;
  } catch {
    return refuse();
  }
}

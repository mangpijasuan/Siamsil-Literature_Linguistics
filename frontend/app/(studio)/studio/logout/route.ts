import { NextResponse } from "next/server";

import { SESSION_COOKIE, studioConfig } from "@/lib/studio/config";
import { sameOriginRequest } from "@/lib/studio/origin";
import { applyPrivacyHeaders } from "@/lib/studio/headers";
import { sessionStore } from "@/lib/studio/store";

export const dynamic = "force-dynamic";

// Ends the session on the server, so a copied cookie stops working, then clears the cookie.
export async function POST(request: Request) {
  const config = studioConfig();
  if (!config.enabled) return new NextResponse(null, { status: 404 });
  if (!sameOriginRequest(request, config)) return new NextResponse(null, { status: 403, headers: applyPrivacyHeaders(new Headers()) });
  const cookie = request.headers.get("cookie")?.split(/;\s*/).find((part) => part.startsWith(`${SESSION_COOKIE}=`))?.slice(SESSION_COOKIE.length + 1);
  sessionStore().destroy(cookie);
  const response = new NextResponse(null, { status: 204, headers: applyPrivacyHeaders(new Headers()) });
  response.cookies.set(SESSION_COOKIE, "", { path: "/", secure: true, httpOnly: true, sameSite: "strict", maxAge: 0 });
  return response;
}

import "server-only";

import { cookies } from "next/headers";

import { SESSION_COOKIE, studioConfig } from "./config";
import { sessionStore } from "./store";
import type { StudioSession } from "./session";

/** The signed-in owner's session, or null. Checks the pinned issuer and subject on every call, not only at sign-in. */
export async function currentSession(): Promise<StudioSession | null> {
  const config = studioConfig();
  if (!config.enabled) return null;
  const jar = await cookies();
  const session = sessionStore().get(jar.get(SESSION_COOKIE)?.value);
  if (!session) return null;
  if (session.subject !== config.ownerSubject || session.issuer.replace(/\/+$/, "") !== config.issuer?.replace(/\/+$/, "")) {
    sessionStore().destroy(session.id);
    return null;
  }
  return session;
}

export const SESSION_COOKIE_OPTIONS = { httpOnly: true, secure: true, sameSite: "strict" as const, path: "/" };
export const FLOW_COOKIE_OPTIONS = { httpOnly: true, secure: true, sameSite: "lax" as const, path: "/", maxAge: 600 };

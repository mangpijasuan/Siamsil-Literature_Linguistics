import "server-only";

import { studioConfig } from "./config";
import { MemorySessionStore, type SessionStore } from "./session";

const KEY = Symbol.for("siamsil.studio.sessionStore");

/** One store per server process. Kept on globalThis so development hot reloads do not sign the owner out. */
export function sessionStore(): SessionStore {
  const holder = globalThis as unknown as Record<symbol, SessionStore | undefined>;
  holder[KEY] ??= new MemorySessionStore(() => studioConfig().idleMs, () => studioConfig().absoluteMs);
  return holder[KEY]!;
}

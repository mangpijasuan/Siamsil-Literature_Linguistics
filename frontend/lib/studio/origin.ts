import type { StudioConfig } from "./config.ts";
import { studioConfig } from "./config.ts";

/**
 * State-changing requests need the custom header and an Origin equal to this site's (the redirect URI's origin), on
 * top of the SameSite=Strict cookie. GET requests never change state, so they are not checked here.
 */
export function sameOriginRequest(request: Request, config: StudioConfig = studioConfig()): boolean {
  if (request.headers.get("x-studio-request") !== "1") return false;
  const origin = request.headers.get("origin");
  if (!origin || !config.redirectUri) return false;
  try {
    return new URL(origin).origin === new URL(config.redirectUri).origin;
  } catch {
    return false;
  }
}

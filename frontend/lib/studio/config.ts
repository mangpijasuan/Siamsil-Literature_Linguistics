/**
 * Owner Studio configuration (docs/SZSD_OWNER_REVIEW_CENTER_V1.md section 19). Read from the environment on each
 * call, never at import time, so tests can change it. Off by default: with the flag unset every /studio path is a 404.
 */

export type StudioConfig = {
  enabled: boolean;
  apiUrl: string;
  issuer: string | null;
  clientId: string | null;
  clientSecret: string | null;
  redirectUri: string | null;
  audience: string | null;
  scopes: string;
  ownerSubject: string | null;
  idleMs: number;
  absoluteMs: number;
};

function number(value: string | undefined, fallback: number, min: number, max: number): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed >= min && parsed <= max ? parsed : fallback;
}

export function studioConfig(env: Record<string, string | undefined> = process.env): StudioConfig {
  const text = (name: string) => env[`SIAMSIL_STUDIO_${name}`]?.trim() || null;
  const enabled = env.SIAMSIL_STUDIO_ENABLED === "true";
  // The Studio keeps its sessions in this server process (decision D11), so a production build must say it runs on
  // one private server. A serverless or multi-instance deployment cannot use it.
  const allowed = env.NODE_ENV !== "production" || env.SIAMSIL_STUDIO_PRIVATE_SERVER === "true";
  return {
    enabled: enabled && allowed,
    apiUrl: (text("API_URL") ?? "http://127.0.0.1:8001").replace(/\/+$/, ""),
    issuer: text("OIDC_ISSUER"),
    clientId: text("OIDC_CLIENT_ID"),
    clientSecret: text("OIDC_CLIENT_SECRET"),
    redirectUri: text("OIDC_REDIRECT_URI"),
    audience: text("OIDC_AUDIENCE"),
    scopes: text("OIDC_SCOPES") ?? "openid profile",
    ownerSubject: text("OWNER_SUBJECT"),
    idleMs: number(env.SIAMSIL_STUDIO_IDLE_MINUTES, 30, 1, 240) * 60_000,
    absoluteMs: number(env.SIAMSIL_STUDIO_ABSOLUTE_HOURS, 8, 1, 24) * 3_600_000,
  };
}

/** What is missing before the sign-in flow can run, by setting name. Empty when complete. */
export function missingSettings(config: StudioConfig): string[] {
  const missing: string[] = [];
  if (!config.issuer) missing.push("OIDC_ISSUER");
  if (!config.clientId) missing.push("OIDC_CLIENT_ID");
  if (!config.redirectUri) missing.push("OIDC_REDIRECT_URI");
  if (!config.ownerSubject) missing.push("OWNER_SUBJECT");
  return missing;
}

export const SESSION_COOKIE = "__Host-siamsil-studio";
export const FLOW_COOKIE = "__Host-siamsil-studio-flow";

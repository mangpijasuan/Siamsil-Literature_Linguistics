import "server-only";

import { createRemoteJWKSet, jwtVerify } from "jose";

import { challengeFor, newVerifier, randomToken } from "./pkce";
import type { StudioConfig } from "./config";

type Discovery = { issuer: string; authorization_endpoint: string; token_endpoint: string; jwks_uri: string };

const TIMEOUT_MS = 10_000;
let discovered: { at: number; issuer: string; value: Discovery; jwks: ReturnType<typeof createRemoteJWKSet> } | null = null;

function safeEndpoint(value: unknown, name: string): string {
  if (typeof value !== "string") throw new Error(`discovery: ${name} missing`);
  const url = new URL(value);
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
  if (url.protocol !== "https:" && !(local && url.protocol === "http:")) throw new Error(`discovery: ${name} must be https`);
  return url.toString();
}

async function discovery(config: StudioConfig) {
  if (discovered && discovered.issuer === config.issuer && Date.now() - discovered.at < 10 * 60_000) return discovered;
  const issuer = safeEndpoint(config.issuer, "issuer").replace(/\/+$/, "");
  const response = await fetch(`${issuer}/.well-known/openid-configuration`, {
    cache: "no-store", redirect: "error", signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) throw new Error("discovery failed");
  const document = (await response.json()) as Record<string, unknown>;
  if (typeof document.issuer !== "string" || document.issuer.replace(/\/+$/, "") !== issuer) throw new Error("discovery: issuer mismatch");
  const value: Discovery = {
    issuer: document.issuer,
    authorization_endpoint: safeEndpoint(document.authorization_endpoint, "authorization_endpoint"),
    token_endpoint: safeEndpoint(document.token_endpoint, "token_endpoint"),
    jwks_uri: safeEndpoint(document.jwks_uri, "jwks_uri"),
  };
  discovered = { at: Date.now(), issuer: config.issuer!, value, jwks: createRemoteJWKSet(new URL(value.jwks_uri), { timeoutDuration: TIMEOUT_MS }) };
  return discovered;
}

/** The provider URL to send the owner to, and the secrets to remember until the callback (never sent to the browser). */
export async function beginSignIn(config: StudioConfig) {
  const { value } = await discovery(config);
  const flow = { state: randomToken(), nonce: randomToken(), verifier: newVerifier() };
  const url = new URL(value.authorization_endpoint);
  url.search = new URLSearchParams({
    response_type: "code", client_id: config.clientId!, redirect_uri: config.redirectUri!, scope: config.scopes,
    state: flow.state, nonce: flow.nonce, code_challenge: challengeFor(flow.verifier), code_challenge_method: "S256",
    ...(config.audience ? { audience: config.audience } : {}),
  }).toString();
  return { url: url.toString(), flow };
}

export class SignInRefused extends Error {}

/** Exchange the code and verify the ID token. Throws SignInRefused for any reason; the reason is not shown to the browser. */
export async function completeSignIn(config: StudioConfig, input: { code: string; verifier: string; nonce: string }) {
  const { value, jwks } = await discovery(config);
  const body = new URLSearchParams({
    grant_type: "authorization_code", code: input.code, redirect_uri: config.redirectUri!, client_id: config.clientId!,
    code_verifier: input.verifier, ...(config.clientSecret ? { client_secret: config.clientSecret } : {}),
  });
  const response = await fetch(value.token_endpoint, {
    method: "POST", body, cache: "no-store", redirect: "error", signal: AbortSignal.timeout(TIMEOUT_MS),
    headers: { "content-type": "application/x-www-form-urlencoded", accept: "application/json" },
  });
  if (!response.ok) throw new SignInRefused("token exchange failed");
  const tokens = (await response.json()) as { access_token?: unknown; id_token?: unknown };
  if (typeof tokens.access_token !== "string" || typeof tokens.id_token !== "string") throw new SignInRefused("tokens missing");
  let payload;
  try {
    ({ payload } = await jwtVerify(tokens.id_token, jwks, {
      issuer: value.issuer, audience: config.clientId!, algorithms: ["RS256", "ES256"], clockTolerance: 30,
    }));
  } catch {
    throw new SignInRefused("id token invalid");
  }
  if (payload.nonce !== input.nonce) throw new SignInRefused("nonce mismatch");
  if (typeof payload.sub !== "string" || payload.sub !== config.ownerSubject) throw new SignInRefused("not the pinned owner");
  return { issuer: value.issuer, subject: payload.sub, accessToken: tokens.access_token };
}

export function resetDiscoveryForTests(): void {
  discovered = null;
}

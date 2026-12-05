import { createHash, randomBytes } from "node:crypto";

/** A PKCE verifier (RFC 7636): 43 to 128 URL-safe characters. */
export function newVerifier(): string {
  return randomBytes(48).toString("base64url");
}

export function challengeFor(verifier: string): string {
  return createHash("sha256").update(verifier).digest("base64url");
}

export function randomToken(): string {
  return randomBytes(24).toString("base64url");
}

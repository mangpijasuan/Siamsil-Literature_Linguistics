#!/usr/bin/env node
// A stand-in OpenID Connect provider for LOCAL verification of the Owner Studio with synthetic data. It signs in
// whoever asks, as one fixed subject, so it must never be reachable from anywhere but this machine. It refuses to
// start unless MOCK_OIDC_I_UNDERSTAND_THIS_IS_INSECURE=yes and binds to 127.0.0.1 only.
//
//   MOCK_OIDC_I_UNDERSTAND_THIS_IS_INSECURE=yes MOCK_OIDC_SUBJECT=owner-synthetic node scripts/studio-mock-oidc.mjs
import { createServer } from "node:http";
import { createHash, randomBytes } from "node:crypto";

import { SignJWT, exportJWK, generateKeyPair } from "jose";

if (process.env.MOCK_OIDC_I_UNDERSTAND_THIS_IS_INSECURE !== "yes") {
  console.error("Refusing to start: set MOCK_OIDC_I_UNDERSTAND_THIS_IS_INSECURE=yes (local testing only).");
  process.exit(2);
}
const PORT = Number(process.env.MOCK_OIDC_PORT ?? 9100);
const ISSUER = `http://127.0.0.1:${PORT}`;
const SUBJECT = process.env.MOCK_OIDC_SUBJECT ?? "owner-synthetic";
const CLIENT_ID = process.env.MOCK_OIDC_CLIENT_ID ?? "siamsil-studio";
const API_AUDIENCE = process.env.MOCK_OIDC_API_AUDIENCE ?? "siamsil-api";
const REDIRECT = process.env.MOCK_OIDC_REDIRECT_URI ?? "http://127.0.0.1:3070/studio/callback";
const TOKEN_MINUTES = Number(process.env.MOCK_OIDC_TOKEN_MINUTES ?? 60);

const { publicKey, privateKey } = await generateKeyPair("RS256");
const jwk = { ...(await exportJWK(publicKey)), kid: "mock-1", alg: "RS256", use: "sig" };
const codes = new Map();

const sign = (claims, audience, expires) =>
  new SignJWT(claims).setProtectedHeader({ alg: "RS256", kid: "mock-1" }).setIssuer(ISSUER).setSubject(SUBJECT)
    .setAudience(audience).setIssuedAt().setExpirationTime(expires).setJti(randomBytes(8).toString("hex")).sign(privateKey);

function send(response, status, body, headers = {}) {
  response.writeHead(status, { "content-type": "application/json", "cache-control": "no-store", ...headers });
  response.end(typeof body === "string" ? body : JSON.stringify(body));
}

createServer(async (request, response) => {
  const url = new URL(request.url, ISSUER);
  if (url.pathname === "/.well-known/openid-configuration") {
    return send(response, 200, { issuer: ISSUER, authorization_endpoint: `${ISSUER}/authorize`, token_endpoint: `${ISSUER}/token`, jwks_uri: `${ISSUER}/jwks` });
  }
  if (url.pathname === "/jwks") return send(response, 200, { keys: [jwk] });
  if (url.pathname === "/authorize") {
    const q = url.searchParams;
    if (q.get("client_id") !== CLIENT_ID || q.get("redirect_uri") !== REDIRECT || q.get("response_type") !== "code" || q.get("code_challenge_method") !== "S256") {
      return send(response, 400, { error: "invalid_request" });
    }
    const code = randomBytes(16).toString("hex");
    codes.set(code, { challenge: q.get("code_challenge"), nonce: q.get("nonce"), at: Date.now() });
    const back = new URL(REDIRECT);
    back.searchParams.set("code", code);
    back.searchParams.set("state", q.get("state") ?? "");
    response.writeHead(302, { location: back.toString() });
    return response.end();
  }
  if (url.pathname === "/token" && request.method === "POST") {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    const form = new URLSearchParams(Buffer.concat(chunks).toString());
    const entry = codes.get(form.get("code") ?? "");
    codes.delete(form.get("code") ?? "");
    const verifier = form.get("code_verifier") ?? "";
    if (!entry || Date.now() - entry.at > 60_000 || form.get("redirect_uri") !== REDIRECT || form.get("client_id") !== CLIENT_ID
        || createHash("sha256").update(verifier).digest("base64url") !== entry.challenge) {
      return send(response, 400, { error: "invalid_grant" });
    }
    const expires = `${TOKEN_MINUTES}m`;
    return send(response, 200, {
      token_type: "Bearer",
      id_token: await sign({ nonce: entry.nonce, name: "Synthetic Owner" }, CLIENT_ID, expires),
      access_token: await sign({ name: "Synthetic Owner" }, API_AUDIENCE, expires),
      expires_in: TOKEN_MINUTES * 60,
    });
  }
  send(response, 404, { error: "not_found" });
}).listen(PORT, "127.0.0.1", () => console.log(`mock OIDC provider on ${ISSUER} as subject ${SUBJECT}`));

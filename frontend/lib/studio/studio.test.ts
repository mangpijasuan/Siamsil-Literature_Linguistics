import assert from "node:assert/strict";
import { test } from "node:test";

import { missingSettings, studioConfig } from "./config.ts";
import { PRIVACY_HEADERS, applyPrivacyHeaders, contentSecurityPolicy } from "./headers.ts";
import { sameOriginRequest } from "./origin.ts";
import { challengeFor, newVerifier } from "./pkce.ts";
import { listParams } from "./query.ts";
import { FLOW_TTL_MS, MAX_SESSIONS, MemorySessionStore, looksLikeId, newId } from "./session.ts";

const READY = {
  SIAMSIL_STUDIO_ENABLED: "true", SIAMSIL_STUDIO_OIDC_ISSUER: "https://id.example", SIAMSIL_STUDIO_OIDC_CLIENT_ID: "studio",
  SIAMSIL_STUDIO_OIDC_REDIRECT_URI: "https://studio.example/studio/callback", SIAMSIL_STUDIO_OWNER_SUBJECT: "owner-1",
};

test("the Studio is off unless switched on, and a production build must say it runs on one private server", () => {
  assert.equal(studioConfig({}).enabled, false);
  assert.equal(studioConfig({ SIAMSIL_STUDIO_ENABLED: "yes" }).enabled, false);
  assert.equal(studioConfig({ ...READY, NODE_ENV: "development" }).enabled, true);
  assert.equal(studioConfig({ ...READY, NODE_ENV: "production" }).enabled, false);
  assert.equal(studioConfig({ ...READY, NODE_ENV: "production", SIAMSIL_STUDIO_PRIVATE_SERVER: "true" }).enabled, true);
});

test("timeouts are bounded and the API address is normalised", () => {
  const config = studioConfig({ SIAMSIL_STUDIO_IDLE_MINUTES: "99999", SIAMSIL_STUDIO_ABSOLUTE_HOURS: "0", SIAMSIL_STUDIO_API_URL: "http://api.local:8001//" });
  assert.equal(config.idleMs, 30 * 60_000);
  assert.equal(config.absoluteMs, 8 * 3_600_000);
  assert.equal(config.apiUrl, "http://api.local:8001");
});

test("missing sign-in settings are named, never their values", () => {
  assert.deepEqual(missingSettings(studioConfig({ SIAMSIL_STUDIO_ENABLED: "true" })), ["OIDC_ISSUER", "OIDC_CLIENT_ID", "OIDC_REDIRECT_URI", "OWNER_SUBJECT"]);
  assert.deepEqual(missingSettings(studioConfig(READY)), []);
});

test("PKCE challenge matches the RFC 7636 example, and verifiers are long and unique", () => {
  assert.equal(challengeFor("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"), "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM");
  const a = newVerifier(), b = newVerifier();
  assert.ok(a.length >= 43 && a.length <= 128 && a !== b);
});

function store(now: { t: number }) {
  return new MemorySessionStore(() => 30 * 60_000, () => 8 * 3_600_000, () => now.t);
}
const owner = { issuer: "https://id.example", subject: "owner-1", accessToken: "token" };

test("a session is found by its opaque identifier, and unknown or malformed identifiers are not", () => {
  const clock = { t: 1000 };
  const s = store(clock);
  const session = s.create(owner);
  assert.ok(looksLikeId(session.id));
  assert.equal(s.get(session.id)?.subject, "owner-1");
  for (const bad of [undefined, null, "", "x", newId(), `${session.id}x`, "../../etc"]) assert.equal(s.get(bad), null, String(bad));
});

test("idle and absolute timeouts end a session", () => {
  const clock = { t: 0 };
  const s = store(clock);
  const idle = s.create(owner);
  clock.t = 29 * 60_000;
  assert.ok(s.get(idle.id)); // touching it resets the idle timer
  clock.t = 29 * 60_000 + 31 * 60_000;
  assert.equal(s.get(idle.id), null);
  const long = s.create(owner);
  for (let i = 1; i <= 17; i++) { clock.t += 29 * 60_000; assert.ok(s.get(long.id) || clock.t - long.createdAt > 8 * 3_600_000); }
  clock.t = long.createdAt + 8 * 3_600_000 + 1;
  assert.equal(s.get(long.id), null);
});

test("at most two sessions at once, and signing in again retires the oldest", () => {
  const clock = { t: 0 };
  const s = store(clock);
  const made = [];
  for (let i = 0; i < MAX_SESSIONS + 2; i++) { clock.t += 1; made.push(s.create(owner)); }
  assert.equal(s.count(), MAX_SESSIONS);
  assert.equal(s.get(made[0].id), null);
  assert.ok(s.get(made.at(-1)!.id));
});

test("destroying a session ends it on the server", () => {
  const s = store({ t: 0 });
  const session = s.create(owner);
  s.destroy(session.id);
  assert.equal(s.get(session.id), null);
});

test("a sign-in flow can be used once and expires", () => {
  const clock = { t: 0 };
  const s = store(clock);
  const id = newId();
  s.saveFlow(id, { state: "a", nonce: "b", verifier: "c", createdAt: 0 });
  assert.equal(s.takeFlow(id)?.state, "a");
  assert.equal(s.takeFlow(id), null);
  s.saveFlow(id, { state: "a", nonce: "b", verifier: "c", createdAt: 0 });
  clock.t = FLOW_TTL_MS + 1;
  assert.equal(s.takeFlow(id), null);
  assert.equal(s.takeFlow("nope"), null);
});

test("every Studio response is no-store, no-index and no-referrer", () => {
  const headers = applyPrivacyHeaders(new Headers());
  for (const [name, value] of Object.entries(PRIVACY_HEADERS)) assert.equal(headers.get(name), value);
  assert.equal(headers.get("cache-control"), "no-store, private");
  assert.match(headers.get("x-robots-tag")!, /noindex/);
  assert.equal(headers.get("referrer-policy"), "no-referrer");
});

test("the content security policy allows scripts only by nonce or hash and forbids framing and base changes", () => {
  const csp = contentSecurityPolicy("abc123", ["HASH1", "HASH2"]);
  assert.match(csp, /script-src 'self' 'nonce-abc123' 'sha256-HASH1' 'sha256-HASH2'(;|$)/);
  assert.doesNotMatch(csp.split("; ").find((d) => d.startsWith("script-src"))!, /unsafe/);
  for (const part of ["default-src 'self'", "object-src 'none'", "base-uri 'none'", "frame-ancestors 'none'", "form-action 'self'"]) assert.ok(csp.includes(part), part);
  assert.ok(contentSecurityPolicy("n", [], true).includes("'unsafe-eval'"));
});

test("a state-changing request needs the custom header and this site's Origin", () => {
  const config = studioConfig(READY);
  const request = (headers: Record<string, string>) => new Request("https://studio.example/studio/api/senses/search", { method: "POST", headers });
  assert.equal(sameOriginRequest(request({ "x-studio-request": "1", origin: "https://studio.example" }), config), true);
  assert.equal(sameOriginRequest(request({ origin: "https://studio.example" }), config), false);
  assert.equal(sameOriginRequest(request({ "x-studio-request": "1" }), config), false);
  assert.equal(sameOriginRequest(request({ "x-studio-request": "1", origin: "https://evil.example" }), config), false);
  assert.equal(sameOriginRequest(request({ "x-studio-request": "1", origin: "null" }), config), false);
});

test("list requests accept only filters, a limit and a cursor, and refuse anything else without echoing it", () => {
  assert.deepEqual(listParams("https://x/studio/api/senses?status=draft&limit=50&cursor=abc"), { filters: { status: "draft" }, limit: 50, cursor: "abc" });
  for (const bad of ["?q=word", "?text=word", "?limit=abc", "?limit=1000", "?status=draft&x=1"]) assert.equal(listParams(`https://x/s${bad}`), null, bad);
});

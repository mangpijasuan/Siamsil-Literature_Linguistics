// Security checks for the owner's Studio against a RUNNING local stack: the Studio on :3070, the API on :8001 and the mock
// OIDC provider on :9100, with the synthetic data from backend/scripts/seed_synthetic_review_data.py (see
// docs/OWNER_STUDIO_FRONTEND.md for the exact commands). It signs in through the real flow, then tries to misuse it.
// Exit code 1 if any check fails. Local use only: it talks to localhost and never touches real data.
// Security checks against running Studio (3070), API (8001) and mock provider (9100).
const BASE = "http://127.0.0.1:3070";
const out = []; const check = (name, ok, extra = "") => { out.push(`${ok ? "PASS" : "FAIL"} ${name}${extra ? " — " + extra : ""}`); };
const priv = (r) => r.headers.get("cache-control") === "no-store, private" && /noindex/.test(r.headers.get("x-robots-tag") ?? "") && r.headers.get("referrer-policy") === "no-referrer";

async function signIn() {
  // follow redirects manually, carrying cookies
  let jar = {}; let url = `${BASE}/studio/login`;
  for (let i = 0; i < 6; i++) {
    const r = await fetch(url, { redirect: "manual", headers: { cookie: Object.entries(jar).map(([k, v]) => `${k}=${v}`).join("; ") } });
    for (const c of r.headers.getSetCookie()) { const [kv] = c.split(";"); const [k, v] = kv.split("="); jar[k] = v; }
    const loc = r.headers.get("location"); if (!loc) return { jar, final: r };
    url = new URL(loc, url).toString();
  }
  return { jar, final: null };
}
const cookieHeader = (jar) => Object.entries(jar).filter(([, v]) => v).map(([k, v]) => `${k}=${v}`).join("; ");

// 1 unauthenticated
let r = await fetch(`${BASE}/studio`, { redirect: "manual" });
check("unauthenticated /studio redirects to login", r.status === 302 && r.headers.get("location")?.endsWith("/studio/login"));
r = await fetch(`${BASE}/studio/api/summary`);
check("unauthenticated API is 401 JSON, private headers", r.status === 401 && priv(r) && (await r.json()).error.code === "session_expired");
r = await fetch(`${BASE}/studio/api/senses?limit=5`, { headers: { cookie: "__Host-siamsil-studio=" + "A".repeat(43) } });
check("unknown session id is 401", r.status === 401);
r = await fetch(`${BASE}/studio/api/senses?limit=5`, { headers: { cookie: "__Host-siamsil-studio=not-a-valid-id" } });
check("malformed session id is 401", r.status === 401);

// 2 public API rewrite
r = await fetch(`${BASE}/api/v1/owner/dictionary/summary`, { headers: { authorization: "Bearer x" } });
check("owner API is not reachable through the public /api rewrite", r.status === 404 && priv(r));

// 3 sign in
const { jar, final } = await signIn();
const session = jar["__Host-siamsil-studio"];
check("sign-in gives an opaque 43-character session id", typeof session === "string" && session.length === 43 && !session.includes("."), `final ${final?.status}`);
const h = { cookie: cookieHeader(jar) };
r = await fetch(`${BASE}/studio/api/summary`, { headers: h });
const summary = await r.json();
check("signed-in summary works through the BFF", r.status === 200 && summary.senses > 0 && priv(r));
r = await fetch(`${BASE}/studio/api/senses/ZS-800001`, { headers: h });
const one = await r.json();
check("detail has no raw payload", r.status === 200 && !("raw" in one) && !JSON.stringify(one).includes("synthetic\":true"));
check("BFF never exposes the token", !JSON.stringify(one).includes("eyJ"));

// 4 inputs
for (const [name, path] of [["text in query", "/studio/api/senses?q=hello"], ["unknown param", "/studio/api/senses?x=1"], ["bad id", "/studio/api/senses/not-an-id"], ["unknown id", "/studio/api/senses/ZS-999999"]]) {
  r = await fetch(`${BASE}${path}`, { headers: h }); const t = await r.text();
  check(`${name} refused without echo`, [404, 422].includes(r.status) && !t.includes("hello") && priv(r), `status ${r.status}`);
}
r = await fetch(`${BASE}/studio/api/senses?limit=999`, { headers: h }); const big = await r.json();
check("an oversized limit is clamped to 100", r.status === 200 && big.items.length <= 100);
r = await fetch(`${BASE}/studio/api/senses?limit=abc`, { headers: h }); check("a non-numeric limit is refused", r.status === 422);
// 5 CSRF on POST search
const body = JSON.stringify({ q: "placeholder" });
const post = (headers) => fetch(`${BASE}/studio/api/senses/search`, { method: "POST", body, headers: { ...h, "content-type": "application/json", ...headers } });
r = await post({}); check("search POST without custom header or Origin is refused", r.status === 403);
r = await post({ "x-studio-request": "1" }); check("search POST without Origin is refused", r.status === 403);
r = await post({ "x-studio-request": "1", origin: "https://evil.example" }); check("search POST from another origin is refused", r.status === 403);
r = await post({ "x-studio-request": "1", origin: BASE }); const found = await r.json();
check("search POST from this origin works", r.status === 200 && found.items.length > 0 && priv(r));
r = await fetch(`${BASE}/studio/api/senses/search`, { method: "POST", body: JSON.stringify({ q: "a" }), headers: { ...h, "content-type": "application/json", "x-studio-request": "1", origin: BASE } });
check("one-character search is refused", r.status === 422);
r = await fetch(`${BASE}/studio/api/senses/search?q=placeholder`, { method: "POST", body, headers: { ...h, "content-type": "application/json", "x-studio-request": "1", origin: BASE } });
check("search text in the URL is refused", r.status === 422);

// 6 logout kills the session on the server
r = await fetch(`${BASE}/studio/logout`, { method: "POST", headers: { ...h, "x-studio-request": "1" } });
check("logout without Origin is refused and the session survives", r.status === 403);
r = await fetch(`${BASE}/studio/api/summary`, { headers: h }); check("session still alive after refused logout", r.status === 200);
r = await fetch(`${BASE}/studio/logout`, { method: "POST", headers: { ...h, "x-studio-request": "1", origin: BASE } });
check("logout is 204 and clears the cookie", r.status === 204 && /Max-Age=0/i.test(r.headers.get("set-cookie") ?? ""));
r = await fetch(`${BASE}/studio/api/summary`, { headers: h });
check("a copied cookie is dead after logout (server-side revocation)", r.status === 401);

// 7 callback abuse
r = await fetch(`${BASE}/studio/callback?code=abc&state=def`, { redirect: "manual" });
check("callback without a flow is refused", r.status === 403 && priv(r));
const flow = await fetch(`${BASE}/studio/login`, { redirect: "manual" });
const flowCookie = flow.headers.getSetCookie().find((c) => c.startsWith("__Host-siamsil-studio-flow="));
check("flow cookie is HttpOnly, Secure, SameSite=Lax", /HttpOnly/i.test(flowCookie) && /Secure/i.test(flowCookie) && /SameSite=lax/i.test(flowCookie), flowCookie.replace(/=[^;]+/, "=…"));
const auth = new URL(flow.headers.get("location"));
check("authorization request uses S256 PKCE, state and nonce", auth.searchParams.get("code_challenge_method") === "S256" && auth.searchParams.get("state")?.length >= 20 && auth.searchParams.get("nonce")?.length >= 20 && !auth.search.includes("verifier"));
r = await fetch(`${BASE}/studio/callback?code=abc&state=WRONG`, { redirect: "manual", headers: { cookie: flowCookie.split(";")[0] } });
check("callback with the wrong state is refused", r.status === 403);
r = await fetch(`${BASE}/studio/callback?code=abc&state=${auth.searchParams.get("state")}`, { redirect: "manual", headers: { cookie: flowCookie.split(";")[0] } });
check("the flow is single use (state was consumed by the failed attempt)", r.status === 403);

console.log(out.join("\n"));
const failed = out.some((l) => l.startsWith("FAIL"));
console.log(failed ? "SOME FAILED" : "ALL PASSED");
process.exit(failed ? 1 : 0);

# Owner Studio frontend (RC-4)

Status: built and verified locally with synthetic data. Off by default. Not deployed. Read
`docs/SZSD_OWNER_REVIEW_CENTER_V1.md` (sections 6, 17, 19) first; this page records what RC-4 built and how it was checked.

## What it is

A private area at `/studio` for the project owner: sign in through an OpenID Connect provider, then list, filter, search and
read dictionary senses with their decision state, history and rights notice. **Read-only.** Decisions, editing, the diff view
and keyboard shortcuts are RC-5. Nothing publishes or releases anything.

## Structure

| Piece | Where | Notes |
|---|---|---|
| Public shell | `app/(public)/layout.tsx` | Route-group move (#184); URLs unchanged. |
| Studio pages and handlers | `app/(studio)/studio/…` | Own layout; no public navigation; `force-dynamic`. |
| Request interceptor | `proxy.ts` | Flag off: 404 for everything under `/studio`. Not signed in: redirect or 401 JSON. Adds the privacy headers and a per-request CSP nonce. Also answers 404 to `/api/v1/owner/*`, so the public `/api` rewrite can never reach the owner API. |
| Session | `lib/studio/session.ts`, `store.ts` | Server-side, in this process (decision D11). Idle 30 min, absolute 8 h, at most 2 sessions. A restart signs the owner out. |
| Sign-in | `lib/studio/oidc.ts`, `login`, `callback` routes | Authorization code + PKCE (S256), state and nonce kept on the server, ID token verified with `jose` (RS256/ES256 only, issuer, audience, nonce, expiry), subject must equal the pinned owner. |
| API client | `lib/studio/api.ts` | The only way the Studio calls the API: fixed paths, no cache, no redirects, timeout, 2 MB cap, generic errors. ESLint forbids importing the public `lib/api.ts` in Studio code. |
| BFF endpoints | `app/(studio)/studio/api/**` | summary, senses (filters only), search (POST body only), sense, history, entry. |
| UI | `components/studio/StudioWorkspace.tsx`, `studio.css` | Three panes by container width (≥1200), two (768–1199), one below; status is text + icon + colour. |

## Configuration

See `.env.example` (all `SIAMSIL_STUDIO_*`). The backend needs the matching owner settings (`SIAMSIL_OWNER_REVIEW_ENABLED`,
`SIAMSIL_OWNER_OIDC_SUBJECT`, `SIAMSIL_OWNER_CURSOR_SECRET`) and must be reachable only from the Studio server. The API token the provider
issues must be accepted by the backend (its audience and JWKS settings), because the Studio forwards it as the bearer token.
**No refresh tokens are kept**: when the access token expires, the API answers 401, the session ends, and the owner signs in again.

In a production build the Studio refuses to start unless `SIAMSIL_STUDIO_PRIVATE_SERVER=true` says it runs on one private server.
It cannot be used on a serverless or multi-instance deployment (sessions are in memory). Keep it off for the public site.

## Local verification (synthetic data)

```bash
# 1. database and synthetic data (backend/, venv active)
createdb siamsil_studio && SIAMSIL_DATABASE_URL=postgresql+psycopg://…/siamsil_studio alembic upgrade head
python scripts/seed_synthetic_review_data.py
# 2. a stand-in OIDC provider (local only; refuses to start without the acknowledgement)
MOCK_OIDC_I_UNDERSTAND_THIS_IS_INSECURE=yes node frontend/scripts/studio-mock-oidc.mjs
# 3. the API with the owner settings (issuer http://127.0.0.1:9100, audience siamsil-api, subject owner-synthetic)
# 4. the Studio: npm run build && SIAMSIL_STUDIO_ENABLED=true SIAMSIL_STUDIO_PRIVATE_SERVER=true … npx next start -p 3070
node frontend/scripts/studio-verify.mjs
```

### Results (2026-12-05, synthetic data, production build)

- **Real sign-in flow** (mock provider, real API, real PostgreSQL): sign-in, list, detail, filter, body-only search, sign-out all work; **no console errors under the strict CSP** (nonce and hashes only; no `unsafe-inline` for scripts).
- **Session cookie** `__Host-siamsil-studio`: 43-character opaque id, `HttpOnly; Secure; SameSite=Strict; Path=/`; nothing in local storage; no token anywhere in the page.
- **`studio-verify.mjs`: 30 checks pass** (unauthenticated redirect/401, unknown and malformed session ids, owner API unreachable through the public rewrite, text or unknown parameters refused without echo, POST needs the custom header and this site's Origin, logout needs the same and revokes the session on the server so a copied cookie is dead, callback without a flow, with the wrong state, and replayed are refused, PKCE S256/state/nonce present, flow cookie `Lax`).
- **Flag off:** every `/studio` path, with GET, POST and RSC/prefetch headers, returns 404; `robots.txt` disallows; the sitemap has no Studio URL.
- **Wrong person:** a provider that signs in a different subject is refused (403), no session is created.
- **API refuses the token** (wrong audience): the Studio returns 401, ends the session and clears the cookie.
- **Accessibility (axe-core, WCAG 2.0/2.1/2.2 A and AA rules):** 0 violations at 1440 (light and dark), 1000, 720 (200% zoom of 1440) and 390 px; no horizontal page scroll at any of them. Keyboard: sensible tab order, Enter opens a sense, **focus returns to the row** after Back on a phone. Forced-colours and reduced-motion render. The sticky header leaves room for focus (`scroll-padding-top`).
- `eslint`, `tsc`, 72 unit tests, `next build` and `opennextjs-cloudflare build` pass; the public route table is unchanged apart from the Studio routes.

## Findings

1. **Public `/api` rewrite.** `next.config.ts` forwards every `/api/*` request to the backend, so with the owner API on, `/api/v1/owner/*` would be reachable from the public site. `proxy.ts` now answers 404 for that prefix before the rewrite (tested). The backend flag must still be off on any publicly reachable backend.
2. **JWKS caching.** `jose` caches provider keys; if a provider replaces a key but keeps the same `kid`, sign-in fails until the cache expires (about 30 s) or the server restarts. Providers rotate with new `kid`s, so this only showed up when the mock provider restarted.
3. **Approval-currency filter is missing.** Section 19.5 asks the filters to offer "Stale"; the API computes currency per row and cannot filter on it at 450K senses without a stored value. Proposal for RC-5: maintain a small `approval_currency` column in the same transaction as each write, then filter on it. Until then the badge shows Stale but the filter does not.
4. **One-character search** is refused in the browser and by the API (minimum two).
5. **The provider is still unchosen (D5).** Everything here uses standard OIDC and was verified against a mock; a real provider needs its audience, token lifetime and passkey/password-manager support confirmed (WCAG 3.3.8).

## Not done

Decisions, edit forms, diff, keyboard shortcuts and settings (RC-5); rate limiting at the Studio layer and an independent security review (RC-6); real data (RC-7).

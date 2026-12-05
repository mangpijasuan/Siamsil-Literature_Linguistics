/**
 * Headers every Studio response carries, errors included (design section 19.2). Pure, so they are unit-tested and
 * shared by the request interceptor (proxy.ts) and the route handlers.
 */
export const PRIVACY_HEADERS: Record<string, string> = {
  "Cache-Control": "no-store, private",
  "X-Robots-Tag": "noindex, nofollow, noarchive",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Resource-Policy": "same-origin",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
};

export function contentSecurityPolicy(nonce: string, scriptHashes: string[], dev = false): string {
  const scripts = [`'self'`, `'nonce-${nonce}'`, ...scriptHashes.map((hash) => `'sha256-${hash}'`)];
  if (dev) scripts.push(`'unsafe-eval'`); // React's development tooling only
  return [
    `default-src 'self'`,
    `script-src ${scripts.join(" ")}`,
    // Framework and component styles are inline; scripts are the dangerous half, and they are nonce/hash only.
    `style-src 'self' 'unsafe-inline'`,
    `img-src 'self' data:`,
    `font-src 'self'`,
    `connect-src 'self'${dev ? " ws: wss:" : ""}`,
    `object-src 'none'`,
    `base-uri 'none'`,
    `form-action 'self'`,
    `frame-ancestors 'none'`,
  ].join("; ");
}

export function applyPrivacyHeaders(headers: Headers): Headers {
  for (const [name, value] of Object.entries(PRIVACY_HEADERS)) headers.set(name, value);
  return headers;
}

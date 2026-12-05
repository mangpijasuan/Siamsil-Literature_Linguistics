import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // The owner's Studio talks to the API only through lib/studio/api.ts (no caching, fixed paths); the public client's
  // 60-second revalidating fetch must never be used there.
  {
    files: ["app/(studio)/**", "components/studio/**", "lib/studio/**"],
    rules: {
      "no-restricted-imports": ["error", { patterns: [{ group: ["@/lib/api", "**/lib/api", "../api", "./api-public"], message: "Studio code must use lib/studio/api.ts, not the public cached client." }] }],
    },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    // Standalone static app (plain browser scripts, vendored QR library), not part of the Next.js code.
    "public/church-manager/**",
  ]),
]);

export default eslintConfig;

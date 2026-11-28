import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      // L'MVP carica sessioni, documenti e utenti in useEffect lato client.
      "react-hooks/set-state-in-effect": "off",
    },
  },
  globalIgnores([
    ".next/**",
    "out/**",
    "out-desktop/**",
    "build/**",
    "node_modules/**",
    "next-env.d.ts",
  ]),
]);

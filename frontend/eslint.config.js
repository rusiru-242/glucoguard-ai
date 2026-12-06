import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "coverage", "playwright-report", "test-results", "src/api/schema.d.ts"] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ["**/*.{ts,tsx}"],
    languageOptions: { ecmaVersion: 2023, globals: { ...globals.browser, ...globals.node } },
    plugins: { "react-hooks": reactHooks, "react-refresh": reactRefresh },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
      "no-restricted-globals": [
        "error",
        { name: "localStorage", message: "No patient data in web storage (privacy rule)." },
        { name: "sessionStorage", message: "No patient data in web storage (privacy rule)." },
      ],
      "no-restricted-properties": [
        "error",
        { object: "window", property: "localStorage", message: "No web storage (privacy rule)." },
        { object: "window", property: "sessionStorage", message: "No web storage (privacy rule)." },
      ],
    },
  },
  {
    // the app root (routes, query client factory) and shadcn primitives (cva variants) export
    // non-components by design; fast refresh still works for every page and component
    files: ["src/App.tsx", "src/components/ui/**"],
    rules: { "react-refresh/only-export-components": "off" },
  },
  {
    // the privacy test reads web storage to prove it stays empty
    files: ["src/test/privacy.test.tsx"],
    rules: { "no-restricted-globals": "off" },
  },
);

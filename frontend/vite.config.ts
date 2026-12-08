/// <reference types="vitest/config" />
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";
import { contentSecurityPolicy, cspPlugin, SECURITY_HEADERS, vercelCheckPlugin } from "./csp";

export default defineConfig(({ mode }) => {
  const apiBase = loadEnv(mode, import.meta.dirname, "VITE_").VITE_API_BASE_URL;
  return {
    plugins: [
      react(),
      tailwindcss(),
      cspPlugin(apiBase),
      vercelCheckPlugin(apiBase, path.resolve(import.meta.dirname, "vercel.json")),
    ],
    resolve: {
      alias: {
        "@": path.resolve(import.meta.dirname, "src"),
        // generated API response examples, used only by the test mocks (MSW)
        "@examples": path.resolve(import.meta.dirname, "../backend/app/schemas/example_responses"),
        // Phase 07 dashboard and Phase 08 global-explanation JSON, also for the test mocks only
        "@reports": path.resolve(import.meta.dirname, "../reports"),
      },
    },
    server: {
      port: 5180,
      strictPort: true, // fail clearly instead of moving to another port
      // the About page imports documentation/references.md: the dev server may read only that file
      // outside frontend/ (never .env or data). Vitest needs the default (it reads reports/ fixtures).
      fs: process.env.VITEST
        ? undefined
        : {
            allow: [
              import.meta.dirname,
              path.resolve(import.meta.dirname, "../documentation/references.md"),
            ],
          },
    },
    // pages are code-split; the entry chunk is react-dom + react-router + TanStack Query
    // (about 160 kB gzipped), so the default 500 kB minified warning is raised slightly
    build: { chunkSizeWarningLimit: 700 },
    // `vite preview` serves the built app with the header form of the CSP (adds frame-ancestors)
    preview: {
      headers: {
        "Content-Security-Policy": contentSecurityPolicy(apiBase, true),
        ...SECURITY_HEADERS,
      },
    },
    test: {
      globals: true,
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      include: ["src/**/*.test.{ts,tsx}"],
      css: false,
      testTimeout: 15000,
    },
  };
});

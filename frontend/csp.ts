/**
 * Content-Security-Policy for the built frontend (Phase 11).
 *
 * `vite build` writes the policy into index.html as a <meta> tag; `vite preview` also sends it as
 * a response header together with frame-ancestors and the other security headers, which a
 * <meta> policy cannot carry. A production host must send the header version (see
 * documentation/security.md). The dev server gets no CSP: Vite's HMR client needs inline code.
 *
 * Scripts come only from the app's own origin: no inline <script>, no eval (zod runs jitless),
 * no third-party code. Styles also allow 'unsafe-inline': the Radix dialog's scroll lock
 * (react-remove-scroll) injects a small <style> element at runtime, and a static site cannot
 * issue per-request nonces. Inline styles cannot run code; the script policy is what stops XSS.
 * The only connection target besides the app is the API origin; a same-origin build
 * (VITE_API_BASE_URL=/api/v1, the Docker image) connects to 'self' only. The API sends the
 * header form of the same-origin policy (FRONTEND_CSP in backend/app/security.py).
 */
import { readFileSync } from "node:fs";
import type { Plugin } from "vite";

const DEFAULT_API = "http://127.0.0.1:8000/api/v1";

/** The API's origin, or null when the API is same-origin (a relative base such as "/api/v1"). */
export function apiOrigin(apiBase: string | undefined): string | null {
  const base = apiBase || DEFAULT_API;
  if (base.startsWith("/")) return null;
  return new URL(base).origin;
}

export function contentSecurityPolicy(apiBase: string | undefined, header = false): string {
  const directives = [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    ["connect-src 'self'", apiOrigin(apiBase)].filter(Boolean).join(" "),
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "worker-src 'self' blob:",
  ];
  // only honoured as an HTTP header, never from a <meta> tag
  if (header) directives.push("frame-ancestors 'none'");
  return directives.join("; ");
}

export const SECURITY_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "X-Frame-Options": "DENY",
  "Cross-Origin-Opener-Policy": "same-origin",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
};

/** Injects the <meta> policy into the built index.html (build only). */
export function cspPlugin(apiBase: string | undefined): Plugin {
  return {
    name: "glucoguard-csp",
    apply: "build",
    transformIndexHtml() {
      return [
        {
          tag: "meta",
          attrs: {
            "http-equiv": "Content-Security-Policy",
            content: contentSecurityPolicy(apiBase),
          },
          injectTo: "head-prepend",
        },
      ];
    },
  };
}

interface VercelConfig {
  headers?: { source: string; headers: { key: string; value: string }[] }[];
}

/**
 * Problems with a Vercel deployment's configuration, empty when it is consistent: the API base
 * must be an absolute https URL, and vercel.json's Content-Security-Policy header (all paths)
 * must equal the header form of this file's policy for that API, so the header and the
 * <meta> policy the build writes allow the same API origin and nothing else.
 */
export function vercelProblems(config: VercelConfig, apiBase: string | undefined): string[] {
  if (!apiBase || !apiBase.startsWith("https://")) {
    return [
      "VITE_API_BASE_URL must be set in the Vercel project to the API's https URL, e.g. " +
        "https://<service>.onrender.com/api/v1",
    ];
  }
  const all = (config.headers ?? []).find((h) => h.source === "/(.*)");
  const csp = all?.headers.find((h) => h.key === "Content-Security-Policy")?.value;
  const expected = contentSecurityPolicy(apiBase, true);
  if (csp !== expected) {
    return [
      `frontend/vercel.json's Content-Security-Policy does not allow exactly the API at ` +
        `${apiOrigin(apiBase)}. Set its value to:\n${expected}`,
    ];
  }
  return [];
}

/** On Vercel (VERCEL=1), fails the build when vercel.json and VITE_API_BASE_URL disagree. */
export function vercelCheckPlugin(apiBase: string | undefined, configPath: string): Plugin {
  return {
    name: "glucoguard-vercel-check",
    apply: "build",
    buildStart() {
      if (process.env.VERCEL !== "1") return;
      const config = JSON.parse(readFileSync(configPath, "utf-8")) as VercelConfig;
      const problems = vercelProblems(config, apiBase);
      if (problems.length) this.error(problems.join("\n"));
    },
  };
}

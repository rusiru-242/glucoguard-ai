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

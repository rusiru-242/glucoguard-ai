import { readFileSync } from "node:fs";
import path from "node:path";
import { contentSecurityPolicy, SECURITY_HEADERS, vercelProblems } from "../csp";

/** frontend/vercel.json: the static site's headers, SPA fallback and caching on Vercel. */
const config = JSON.parse(
  readFileSync(path.resolve(import.meta.dirname, "../vercel.json"), "utf-8"),
) as {
  outputDirectory: string;
  rewrites: { source: string; destination: string }[];
  headers: { source: string; headers: { key: string; value: string }[] }[];
};
const header = (source: string, key: string) =>
  config.headers.find((h) => h.source === source)?.headers.find((h) => h.key === key)?.value;
// the placeholder API in vercel.json: render.yaml's service name on onrender.com
const API = "https://glucoguard-ai-api.onrender.com/api/v1";
const pathRe = (source: string) => new RegExp(`^${source}$`);

describe("vercel.json", () => {
  it("allows exactly the Render API in the header CSP (same policy as the build's <meta>)", () => {
    expect(header("/(.*)", "Content-Security-Policy")).toBe(contentSecurityPolicy(API, true));
    expect(vercelProblems(config, API)).toEqual([]);
  });

  it("sends the same security headers as vite preview", () => {
    for (const [key, value] of Object.entries(SECURITY_HEADERS)) {
      expect(header("/(.*)", key)).toBe(value);
    }
  });

  it("falls back to index.html for app routes but not for missing assets", () => {
    expect(config.outputDirectory).toBe("dist");
    const [rewrite] = config.rewrites;
    expect(rewrite?.destination).toBe("/index.html");
    const re = pathRe(rewrite!.source);
    for (const route of ["/", "/assess", "/report", "/models/module_a.elevated_risk"]) {
      expect(re.test(route)).toBe(true);
    }
    expect(re.test("/assets/index-abc123.js")).toBe(false);
  });

  it("caches hashed assets for a year and revalidates everything else", () => {
    expect(header("/assets/(.*)", "Cache-Control")).toBe("public, max-age=31536000, immutable");
    expect(header("/((?!assets/).*)", "Cache-Control")).toBe("public, max-age=0, must-revalidate");
    // no path gets two Cache-Control rules
    for (const p of ["/", "/assess", "/assets/a.js", "/favicon.svg"]) {
      const rules = config.headers.filter(
        (h) => pathRe(h.source).test(p) && h.headers.some((x) => x.key === "Cache-Control"),
      );
      expect(rules, p).toHaveLength(1);
    }
  });

  it("reports a missing or mismatched API URL", () => {
    expect(vercelProblems(config, undefined)[0]).toMatch(/VITE_API_BASE_URL must be set/);
    expect(vercelProblems(config, "/api/v1")[0]).toMatch(/VITE_API_BASE_URL must be set/);
    const other = vercelProblems(config, "https://other-api.onrender.com/api/v1");
    expect(other[0]).toMatch(
      /does not allow exactly the API at https:\/\/other-api\.onrender\.com/,
    );
    expect(other[0]).toContain("connect-src 'self' https://other-api.onrender.com;");
  });
});

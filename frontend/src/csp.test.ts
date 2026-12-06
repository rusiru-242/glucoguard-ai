import { readFileSync } from "node:fs";
import path from "node:path";
import { apiOrigin, contentSecurityPolicy } from "../csp";

/** FRONTEND_CSP from backend/app/security.py (adjacent Python string literals joined). */
function backendFrontendCsp(): string {
  const source = readFileSync(
    path.resolve(import.meta.dirname, "../../backend/app/security.py"),
    "utf-8",
  );
  const block = /FRONTEND_CSP = \(([\s\S]*?)\n\)/.exec(source);
  if (!block) throw new Error("FRONTEND_CSP not found in backend/app/security.py");
  return [...(block[1] ?? "").matchAll(/"([^"]*)"/g)].map((m) => m[1]).join("");
}

describe("content security policy", () => {
  it("connects to a cross-origin API by origin", () => {
    expect(apiOrigin("http://127.0.0.1:8000/api/v1")).toBe("http://127.0.0.1:8000");
    expect(contentSecurityPolicy("https://api.example.org/api/v1")).toContain(
      "connect-src 'self' https://api.example.org;",
    );
  });

  it("treats a relative API base as same-origin", () => {
    expect(apiOrigin("/api/v1")).toBeNull();
    expect(contentSecurityPolicy("/api/v1")).toContain("connect-src 'self';");
  });

  it("matches the policy the API sends with the built app (same-origin image)", () => {
    expect(contentSecurityPolicy("/api/v1", true)).toBe(backendFrontendCsp());
  });
});

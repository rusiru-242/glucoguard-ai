/// <reference lib="dom" />
/**
 * Accessibility (axe-core) and Content-Security-Policy checks on every page, in light and dark
 * mode, against the built app served by `vite preview` (the production CSP header applies).
 *
 * Fails on any axe violation of impact "serious" or "critical" (WCAG 2.0/2.1/2.2 A + AA rules)
 * and on any CSP violation reported by the browser.
 */
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const API = `http://127.0.0.1:${process.env.E2E_API_PORT ?? 8765}/api/v1`;
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

declare global {
  interface Window {
    __csp: string[];
  }
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    window.__csp = [];
    document.addEventListener("securitypolicyviolation", (e) => {
      window.__csp.push(`${e.violatedDirective} ${e.blockedURI}`);
    });
  });
});

async function audit(page: Page, label: string) {
  const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  const bad = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  const summary = bad.map(
    (v) =>
      `${v.id} (${v.impact}): ${v.help} at ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`,
  );
  expect(summary, `axe on ${label}`).toEqual([]);
  const csp = await page.evaluate(() => window.__csp);
  expect(csp, `CSP violations on ${label}`).toEqual([]);
  // reported for the record (minor / moderate are listed in the test output, not failed)
  const other = results.violations.filter((v) => !bad.includes(v)).map((v) => v.id);
  if (other.length) console.log(`[a11y] ${label}: minor/moderate: ${other.join(", ")}`);
}

async function setTheme(page: Page, theme: "light" | "dark") {
  const toggle = page.getByRole("button", { name: /Switch to (dark|light) mode/ });
  const isDark = await page.evaluate(() => document.documentElement.classList.contains("dark"));
  if ((theme === "dark") !== isDark) await toggle.click();
}

for (const theme of ["light", "dark"] as const) {
  test.describe(`${theme} mode`, () => {
    test("static pages", async ({ page }) => {
      for (const path of ["/", "/about", "/does-not-exist"]) {
        await page.goto(path);
        await setTheme(page, theme);
        await expect(page.getByRole("main")).toBeVisible();
        await page.waitForLoadState("networkidle");
        await audit(page, `${path} (${theme})`);
      }
    });

    test("models page, every tab", async ({ page }) => {
      await page.goto("/models");
      await setTheme(page, theme);
      const tabs = page.getByRole("tab");
      await expect(tabs.first()).toBeVisible();
      const n = await tabs.count();
      for (let i = 0; i < n; i++) {
        await tabs.nth(i).click();
        await page.waitForLoadState("networkidle");
        await audit(page, `/models tab ${i + 1} of ${n} (${theme})`);
      }
    });

    test("assessment form steps and report", async ({ page }) => {
      await page.goto("/assess");
      await setTheme(page, theme);
      await page.getByRole("button", { name: /Hospital discharge/ }).click();
      const steps = page.getByRole("navigation", { name: "Form steps" }).getByRole("button");
      const n = await steps.count();
      for (let i = 0; i < n; i++) {
        await steps.nth(i).click();
        // open the collapsed parts (More details, drug list) so axe checks them too
        for (const summary of await page.locator("form details > summary").all()) {
          await summary.click();
        }
        await audit(page, `/assess step ${i + 1} of ${n} (${theme})`);
      }
      await page.getByRole("button", { name: /Get report/ }).click();
      await expect(page).toHaveURL(/\/report$/);
      await expect(page.getByTestId("module-card-C")).toBeVisible();
      await page.waitForLoadState("networkidle");
      await audit(page, `/report (${theme})`);
    });

    test("batch page with results", async ({ page, request }) => {
      const template = await request.get(`${API}/templates/combined.csv`);
      await page.goto("/batch");
      await setTheme(page, theme);
      await audit(page, `/batch empty (${theme})`);
      await page.getByTestId("file-input").setInputFiles({
        name: "combined_template.csv",
        mimeType: "text/csv",
        buffer: await template.body(),
      });
      await page.getByRole("button", { name: /Upload and run/ }).click();
      await expect(page.getByTestId("job-status")).toContainText("Done", { timeout: 60_000 });
      await expect(page.getByTestId("results-count")).toBeVisible();
      await audit(page, `/batch results (${theme})`);
      await page.getByRole("button", { name: "Details for row 1" }).click();
      await audit(page, `/batch row details (${theme})`);
    });
  });
}

test("the preview server sends the header CSP with frame-ancestors", async ({ request }) => {
  test.skip(!!process.env.E2E_DEV, "dev server has no CSP");
  const r = await request.get("/");
  const csp = r.headers()["content-security-policy"] ?? "";
  expect(csp).toContain("frame-ancestors 'none'");
  expect(csp).toContain("script-src 'self'");
  const scriptSrc = csp.split(";").find((d) => d.trim().startsWith("script-src")) ?? "";
  expect(scriptSrc).not.toMatch(/unsafe-inline|unsafe-eval/);
  expect(r.headers()["x-content-type-options"]).toBe("nosniff");
});

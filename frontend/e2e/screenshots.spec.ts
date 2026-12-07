/**
 * Page screenshots for documentation/screenshots/ (light mode, plus the report in dark mode).
 * Only the fictional example patients (demo_data/super_cases.json) and the API's own
 * template are used.
 *
 *   SCREENSHOTS=1 npx playwright test e2e/screenshots.spec.ts
 */
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const OUT = path.resolve(import.meta.dirname, "..", "..", "documentation", "screenshots");
const API = `http://127.0.0.1:${process.env.E2E_API_PORT ?? 8765}/api/v1`;

test.skip(!process.env.SCREENSHOTS, "set SCREENSHOTS=1 to refresh the documentation screenshots");
test.use({ viewport: { width: 1366, height: 900 }, colorScheme: "light" });

const shot = (page: Page, name: string) =>
  page.screenshot({ path: path.join(OUT, `${name}.png`), fullPage: true, animations: "disabled" });

async function makeReport(page: Page) {
  await page.goto("/assess");
  await page.getByRole("button", { name: /Hospital discharge/ }).click();
  await page
    .getByRole("navigation", { name: "Form steps" })
    .getByRole("button", { name: /Review/ })
    .click();
  await page.getByRole("button", { name: /Get report/ }).click();
  await expect(page.getByTestId("module-card-C")).toBeVisible();
  await expect(page.getByTestId("context-module_c.readmit_30d").first()).toContainText(
    /Sensitivity\d/,
  );
}

test("home", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("module_c.readmit_30d").first()).toBeVisible();
  await shot(page, "01-home");
});

test("assessment form", async ({ page }) => {
  await page.goto("/assess");
  await page.getByRole("button", { name: /P3 Diagnosed patient/ }).click();
  await shot(page, "02-assess");
  // the hospital encounter step: sub-sections and the diagnosis input with its ICD-9 name
  await page.getByRole("button", { name: /P4 Hospital discharge/ }).click();
  await page
    .getByRole("navigation", { name: "Form steps" })
    .getByRole("button", { name: /Hospital encounter/ })
    .click();
  await expect(page.getByText("ICD-9 428 · Heart failure")).toBeVisible();
  await shot(page, "11-assess-encounter");
});

test("assessment form on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/assess");
  await page.getByRole("button", { name: /P2 High-risk adult/ }).click();
  await page
    .getByRole("navigation", { name: "Form steps" })
    .getByRole("button", { name: /Blood pressure/ })
    .click();
  await shot(page, "12-assess-mobile");
});

test("report (light and dark)", async ({ page }) => {
  await makeReport(page);
  await shot(page, "03-report-light");
  await page.getByRole("button", { name: /Switch to dark mode/ }).click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await shot(page, "04-report-dark");
  await page.getByRole("button", { name: /Switch to light mode/ }).click();
  // the research models' inputs are asked on the form in Research view
  await page.goto("/assess");
  await page.getByRole("button", { name: /Hospital discharge/ }).click();
  await page.getByRole("switch", { name: /Research view/ }).click();
  await page
    .getByRole("navigation", { name: "Form steps" })
    .getByRole("button", { name: /Review/ })
    .click();
  await page.getByRole("button", { name: /Get report/ }).click();
  await expect(page.getByTestId("research-view")).toBeVisible();
  await shot(page, "05-report-research-view");
});

test("batch", async ({ page, request }) => {
  const template = await request.get(`${API}/templates/combined.csv`);
  await page.goto("/batch");
  await page.getByTestId("file-input").setInputFiles({
    name: "combined_template.csv",
    mimeType: "text/csv",
    buffer: await template.body(),
  });
  await page.getByRole("button", { name: /Upload and run/ }).click();
  await expect(page.getByTestId("results-count")).toBeVisible({ timeout: 60_000 });
  await shot(page, "06-batch");
  await page.getByRole("button", { name: /Details for row 1/ }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.screenshot({
    path: path.join(OUT, "07-batch-row-detail.png"),
    animations: "disabled",
  });
});

test("models", async ({ page }) => {
  await page.goto("/models");
  await expect(page.getByTestId("global-importance")).toBeVisible();
  await shot(page, "08-models");
  await page.getByRole("tab", { name: /Kidney \(primary\)/ }).click();
  await expect(page.getByTestId("kidney-comparison")).toBeVisible();
  await expect(page.getByTestId("global-importance")).toBeVisible();
  await shot(page, "09-models-kidney");
});

test("about", async ({ page }) => {
  await page.goto("/about");
  await expect(page.getByTestId("fairness-flags")).toBeVisible();
  await shot(page, "10-about");
});

test("phone and tablet", async ({ page }) => {
  // phone: home with the navigation drawer open, and the report's at-a-glance cards
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByTestId("home-hero-image")).toBeVisible();
  await page.getByRole("button", { name: "Open navigation menu" }).click();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
  await page.screenshot({
    path: path.join(OUT, "13-home-mobile-menu.png"),
    animations: "disabled",
  });
  await makeReport(page);
  await page
    .getByTestId("glance-card-b_kidney")
    .evaluate((el) => el.scrollIntoView({ block: "start" }));
  await page.screenshot({ path: path.join(OUT, "14-report-mobile.png"), animations: "disabled" });
  // tablet: the home page
  await page.setViewportSize({ width: 768, height: 1024 });
  await page.goto("/");
  await expect(page.getByText("module_c.readmit_30d").first()).toBeVisible();
  await page.screenshot({ path: path.join(OUT, "15-home-tablet.png"), animations: "disabled" });
});

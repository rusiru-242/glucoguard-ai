/**
 * Smoke test against the real local API (SQLite) and the dev server. Uses only the fictional
 * examples published in the API's OpenAPI document and the API's own upload template.
 */
import { expect, test } from "@playwright/test";

const API = `http://127.0.0.1:${process.env.E2E_API_PORT ?? 8765}/api/v1`;

test("diagnosed patient with a hospital encounter gets three module cards", async ({ page }) => {
  await page.goto("/assess");
  await expect(
    page.getByText("Research prototype — not for clinical diagnosis.").first(),
  ).toBeVisible();
  await page.getByRole("button", { name: /Hospital discharge/ }).click();
  await expect(page.getByTestId("preview-B")).toHaveAttribute("data-will-run", "true");
  await expect(page.getByTestId("preview-C")).toHaveAttribute("data-will-run", "true");
  await page
    .getByRole("navigation", { name: "Form steps" })
    .getByRole("button", { name: /Review/ })
    .click();
  await page.getByRole("button", { name: /Get report/ }).click();

  await expect(page).toHaveURL(/\/report$/);
  for (const code of ["A", "B", "C"]) {
    await expect(page.getByTestId(`module-card-${code}`)).toBeVisible();
  }
  await expect(
    page.getByTestId("module-card-B").locator('[data-status="ok"]').first(),
  ).toBeVisible();
  await expect(
    page.getByTestId("module-card-C").getByRole("list", { name: "Risk tiers" }),
  ).toBeVisible();
  await expect(page.getByTestId("research-view")).toHaveCount(0);
});

test("combined template upload runs a job and the results download", async ({ page, request }) => {
  const template = await request.get(`${API}/templates/combined.csv`);
  expect(template.ok()).toBeTruthy();
  const body = await template.body();

  await page.goto("/batch");
  await page.getByTestId("file-input").setInputFiles({
    name: "combined_template.csv",
    mimeType: "text/csv",
    buffer: body,
  });
  await page.getByRole("button", { name: /Upload and run/ }).click();
  await expect(page.getByTestId("job-status")).toContainText("Done", { timeout: 60_000 });
  await expect(page.getByTestId("results-count")).toContainText("of 1 rows");

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByTestId("download-csv").click(),
  ]);
  const file = await download.path();
  expect(file).toBeTruthy();
  const fs = await import("node:fs");
  const text = fs.readFileSync(file!, "utf-8");
  expect(text.split(/\r?\n/)[0]).toContain("a_status");
});

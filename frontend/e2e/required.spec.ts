/// <reference lib="dom" />
/**
 * Required fields against the built app: an empty form cannot be submitted, the Review step
 * lists the missing fields as links that open the right step, the error state passes axe, and
 * an example patient with every required field filled in can be submitted.
 */
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

test("an incomplete form is blocked and its missing fields are linked", async ({ page }) => {
  await page.goto("/assess");
  await expect(page.getByTestId("required-legend")).toBeVisible();
  const steps = page.getByRole("navigation", { name: "Form steps" }).getByRole("button");
  await steps.last().click();

  const submit = page.getByTestId("submit-report");
  await expect(submit).toBeDisabled();
  const summary = page.getByTestId("missing-summary");
  await expect(summary.getByRole("heading")).toHaveText(/\d+ required fields? missing/);

  const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  const bad = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(bad.map((v) => v.id)).toEqual([]);

  // the first link opens its step and focuses the field, which is marked invalid
  const link = summary.locator("[data-testid^='go-']").first();
  await link.click();
  const focused = page.locator(":focus");
  await expect(focused).toHaveAttribute("aria-invalid", "true");
  await expect(focused).toHaveAttribute("aria-describedby", /-err/);
});

test("an example patient with every required field can be submitted", async ({ page }) => {
  await page.goto("/assess");
  await page.getByRole("button", { name: /Hospital discharge/ }).click();
  const steps = page.getByRole("navigation", { name: "Form steps" }).getByRole("button");
  await steps.last().click();
  await expect(page.getByTestId("missing-summary")).toHaveCount(0);
  await expect(page.getByTestId("submit-report")).toBeEnabled();
  await page.getByTestId("submit-report").click();
  await expect(page).toHaveURL(/\/report$/);
});

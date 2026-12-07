/// <reference lib="dom" />
/**
 * The form against the real API and models (configs/form_layout.yaml order):
 * - each example patient P1-P5 gives exactly the outputs recorded in demo_data/super_cases.json;
 * - the keyboard Tab order follows the layout order;
 * - on a phone-sized screen every step fits the width and passes axe (serious / critical).
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const GENERATED = path.resolve(import.meta.dirname, "..", "src", "generated");
const read = <T>(name: string) =>
  JSON.parse(readFileSync(path.join(GENERATED, name), "utf-8")) as T;
const layout = read<{ steps: { title: string }[]; input_order: string[] }>("form_layout.json");
const cases = read<{
  cases: { key: string; label: string; request: unknown; expected: Record<string, unknown> }[];
}>("super_cases.json");

const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const toKey = (id: string) => (id.includes(".") ? id.replace(".", "__") : id);

type Result = Record<string, unknown>;
/** status, probability, category and flags (what super_cases.json pins, minus explanations) */
function outputs(r: Result): Result {
  const out: Result = {};
  for (const k of [
    "status",
    "probability",
    "risk_category",
    "recommend_lab_test",
    "undiagnosed_diabetes_probability",
    "in_top_20_percent",
  ]) {
    if (k in r) out[k] = r[k];
  }
  if (r.complications && typeof r.complications === "object") {
    out.complications = Object.fromEntries(
      Object.entries(r.complications as Record<string, Result>).map(([k, v]) => [k, outputs(v)]),
    );
  }
  return out;
}

async function load(page: Page, key: string) {
  await page.goto("/assess");
  await page.getByRole("button", { name: new RegExp(`^${key} `) }).click();
}

for (const c of cases.cases) {
  test(`${c.key} ${c.label}: the report's outputs equal demo_data/super_cases.json`, async ({
    page,
  }) => {
    await load(page, c.key);
    await page
      .getByRole("navigation", { name: "Form steps" })
      .getByRole("button", { name: /Review/ })
      .click();
    const [response] = await Promise.all([
      page.waitForResponse((r) => r.url().includes("/predict/combined")),
      page.getByRole("button", { name: /Get report/ }).click(),
    ]);
    expect(JSON.parse(response.request().postData() ?? "{}")).toEqual(c.request);
    const body = (await response.json()) as { modules: Record<string, Result> };
    for (const [module, expected] of Object.entries(c.expected as Record<string, Result>)) {
      expect(outputs(body.modules[module]!), `${c.key} ${module}`).toEqual(outputs(expected));
    }
    await expect(page.getByTestId("information-provided")).toBeVisible();
  });
}

test("Tab moves through the inputs in form order", async ({ page }) => {
  await load(page, "P4");
  const nav = page.getByRole("navigation", { name: "Form steps" });
  for (const step of layout.steps) {
    await nav.getByRole("button", { name: new RegExp(step.title) }).click();
    const card = page.getByRole("heading", { level: 2, name: step.title }).locator("xpath=../..");
    const expected = await card
      .locator("input:not([aria-hidden=true]):not([role=switch]), select")
      .evaluateAll((els) => els.map((e) => e.id));
    // every expected id is in the layout's order
    const order = layout.input_order.map(toKey);
    const pos = expected.map((id) => order.indexOf(id));
    expect(
      pos.every((p, i) => p >= 0 && (i === 0 || p > pos[i - 1]!)),
      step.title,
    ).toBe(true);
    // the medication list is collapsed: its drugs are not tabbable until opened
    const tabbable = expected.filter((id) => !id.startsWith("hospital_encounter__med_"));
    await page.locator(`#${tabbable[0]}`).focus();
    const seen = [tabbable[0]];
    for (let i = 1; i < tabbable.length; i++) {
      await page.keyboard.press("Tab");
      // skip links, buttons and the summary between inputs
      for (let guard = 0; guard < 5; guard++) {
        const tag = await page.evaluate(() => document.activeElement?.tagName);
        if (tag === "INPUT" || tag === "SELECT") break;
        await page.keyboard.press("Tab");
      }
      seen.push(await page.evaluate(() => document.activeElement?.id ?? ""));
    }
    expect(seen, step.title).toEqual(tabbable);
  }
});

test.describe("phone-sized screen", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("every step fits the width and passes axe", async ({ page }) => {
    await load(page, "P4");
    await page.getByRole("switch", { name: /Research view/ }).click();
    const nav = page.getByRole("navigation", { name: "Form steps" });
    const steps = nav.getByRole("button");
    const n = await steps.count();
    for (let i = 0; i < n; i++) {
      await steps.nth(i).click();
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow, `step ${i + 1}: horizontal overflow`).toBeLessThanOrEqual(0);
      const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
      const bad = results.violations
        .filter((v) => v.impact === "serious" || v.impact === "critical")
        .map((v) => `${v.id}: ${v.nodes.map((x) => x.target.join(" ")).join(" | ")}`);
      expect(bad, `axe on step ${i + 1} (mobile)`).toEqual([]);
    }
  });
});

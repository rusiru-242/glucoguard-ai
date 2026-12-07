/**
 * Responsive layout: every page at phone, tablet, laptop and desktop widths must fit the
 * viewport (no sideways scrolling of the page; wide tables scroll inside their own region).
 * With RESPONSIVE_SHOTS=1 full-page screenshots go to var/e2e/responsive/ for a visual check.
 */
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const WIDTHS = [
  { name: "phone-small", width: 360, height: 740 },
  { name: "phone", width: 390, height: 844 },
  { name: "tablet", width: 768, height: 1024 },
  { name: "tablet-landscape", width: 1024, height: 768 },
  { name: "desktop", width: 1440, height: 900 },
];
const API = `http://127.0.0.1:${process.env.E2E_API_PORT ?? 8765}/api/v1`;
const SHOTS = path.resolve(import.meta.dirname, "..", "..", "var", "e2e", "responsive");

/** Elements that reach past the right edge, outside any horizontally scrolling region. */
async function overflow(page: Page) {
  return page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    const scrolls = (el: Element | null): boolean => {
      for (let e = el?.parentElement; e && e !== document.body; e = e.parentElement) {
        const ox = getComputedStyle(e).overflowX;
        if (ox === "auto" || ox === "scroll" || ox === "hidden" || ox === "clip") return true;
      }
      return false;
    };
    const out: string[] = [];
    for (const el of Array.from(document.body.querySelectorAll("*"))) {
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;
      if (r.right > vw + 1 && !scrolls(el)) {
        const id = el.getAttribute("data-testid") ?? el.id ?? "";
        const text = (el.textContent ?? "").trim().slice(0, 40);
        out.push(
          `${el.tagName.toLowerCase()}${id ? `#${id}` : ""} right=${Math.round(r.right)} "${text}"`,
        );
      }
    }
    return {
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: vw,
      offenders: out.slice(0, 8),
    };
  });
}

async function check(page: Page, label: string) {
  await page.waitForLoadState("networkidle");
  const o = await overflow(page);
  if (process.env.RESPONSIVE_SHOTS) {
    await page.screenshot({
      path: path.join(SHOTS, `${label}.png`),
      fullPage: true,
      animations: "disabled",
    });
  }
  expect(o.offenders, `${label}: page wider than the viewport`).toEqual([]);
  expect(o.scrollWidth, label).toBeLessThanOrEqual(o.clientWidth);
}

async function openStep(page: Page, name: RegExp) {
  const nav = page.getByRole("navigation", { name: "Form steps" });
  await nav.getByRole("button", { name }).click();
}

for (const vp of WIDTHS) {
  test.describe(`${vp.name} (${vp.width}px)`, () => {
    test.use({ viewport: { width: vp.width, height: vp.height } });

    test("home, models and about", async ({ page }) => {
      await page.goto("/");
      await expect(page.getByTestId("home-hero-image")).toBeVisible();
      await expect(page.getByText("module_c.readmit_30d").first()).toBeVisible();
      await check(page, `${vp.name}-home`);
      // phones: the main navigation is a drawer behind the menu button
      const menu = page.getByRole("button", { name: "Open navigation menu" });
      const nav = page.getByRole("navigation", { name: "Main" });
      if (vp.width < 768) {
        await expect(nav).toBeHidden();
        await menu.click();
        await expect(nav).toBeVisible();
        await expect(page.getByRole("button", { name: "Close navigation menu" })).toHaveAttribute(
          "aria-expanded",
          "true",
        );
        await check(page, `${vp.name}-home-menu`);
        await nav.getByRole("link", { name: "Batch" }).click();
        await expect(page).toHaveURL(/\/batch$/);
        await expect(nav).toBeHidden();
      } else {
        await expect(menu).toBeHidden();
        await expect(nav).toBeVisible();
      }
      await page.goto("/models");
      await expect(page.getByTestId("global-importance")).toBeVisible();
      await check(page, `${vp.name}-models`);
      await page.goto("/about");
      await expect(page.getByTestId("fairness-flags")).toBeVisible();
      await check(page, `${vp.name}-about`);
    });

    test("assessment form and report", async ({ page }) => {
      await page.goto("/assess");
      await page.getByRole("button", { name: /P4 Hospital discharge/ }).click();
      await check(page, `${vp.name}-assess`);
      await openStep(page, /Hospital encounter/);
      await check(page, `${vp.name}-assess-encounter`);
      await openStep(page, /Review/);
      await check(page, `${vp.name}-assess-review`);
      await page.getByRole("button", { name: /Get report/ }).click();
      await expect(page.getByTestId("module-card-C")).toBeVisible();
      await check(page, `${vp.name}-report`);
    });

    test("batch with results", async ({ page, request }) => {
      const template = await request.get(`${API}/templates/combined.csv`);
      await page.goto("/batch");
      await check(page, `${vp.name}-batch`);
      await page.getByTestId("file-input").setInputFiles({
        name: "combined_template.csv",
        mimeType: "text/csv",
        buffer: await template.body(),
      });
      await page.getByRole("button", { name: /Upload and run/ }).click();
      await expect(page.getByTestId("results-count")).toBeVisible({ timeout: 60_000 });
      await check(page, `${vp.name}-batch-results`);
    });
  });
}

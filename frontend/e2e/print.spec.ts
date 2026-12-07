/// <reference lib="dom" />
/**
 * The printed patient report, through Chromium's print path (page.pdf, as "Save as PDF" does),
 * for each example patient P1-P5 (demo_data/super_cases.json) against the real API and models:
 * - a reasonable number of A4 pages and no empty page;
 * - the running header (name, research-prototype notice, report ID, patient ID, generated time)
 *   and footer ("Page X of Y", version, disclaimer) on every page, and the notice nowhere else;
 * - the sections in order: summary, information provided, module details, how to read;
 * - printed in the light theme even when the app is in dark mode;
 * - "Download PDF" suggests GlucoGuard_Report_<PatientID>_<date>.pdf and sends nothing.
 *
 * The PDFs are written to var/e2e/; with SCREENSHOTS=1 they are also saved as the sample reports
 * in documentation/sample_reports/.
 */
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { pdfPageTexts } from "./pdf";

const ROOT = path.resolve(import.meta.dirname, "..", "..");
const OUT = path.join(ROOT, "var", "e2e");
const SAMPLES = path.join(ROOT, "documentation", "sample_reports");
const cases = (
  JSON.parse(
    fs.readFileSync(path.join(ROOT, "frontend", "src", "generated", "super_cases.json"), "utf-8"),
  ) as { cases: { key: string; label: string; input: Record<string, unknown> }[] }
).cases;

const BANNER = "Research prototype — not for clinical diagnosis.";
/**
 * Margin-box text is drawn glyph by glyph: compare without whitespace. The font's contextual
 * forms draw some hyphens with the minus glyph (U+2212): compare those as hyphens.
 */
const squash = (s: string) => s.replace(/\s+/g, "").replace(/−/g, "-");
const count = (hay: string, needle: string) => hay.split(squash(needle)).length - 1;

async function openReport(page: Page, key: string) {
  await page.goto("/assess");
  await page.getByRole("button", { name: new RegExp(`^${key} `) }).click();
  await page
    .getByRole("navigation", { name: "Form steps" })
    .getByRole("button", { name: /Review/ })
    .click();
  await page.getByRole("button", { name: /Get report/ }).click();
  await expect(page).toHaveURL(/\/report$/);
  await expect(page.getByTestId("module-card-C")).toBeVisible();
  // the context grids and baselines come from /models and the evaluation files
  await page.waitForLoadState("networkidle");
}

for (const c of cases) {
  test(`${c.key}: printed report pages, header and footer`, async ({ page }) => {
    await openReport(page, c.key);
    const reportId = (await page.getByTestId("meta-Report ID").textContent())!.trim();
    expect(reportId).toMatch(/^GG-[A-Z2-9]{4}-[A-Z2-9]{4}$/);
    await page.emulateMedia({ media: "print" });
    const pdf = await page.pdf({ preferCSSPageSize: true, printBackground: true });
    fs.mkdirSync(OUT, { recursive: true });
    fs.writeFileSync(path.join(OUT, `report-${c.key}.pdf`), pdf);
    if (process.env.SCREENSHOTS) {
      fs.mkdirSync(SAMPLES, { recursive: true });
      fs.writeFileSync(path.join(SAMPLES, `GlucoGuard_Report_${c.key}.pdf`), pdf);
    }

    const pages = pdfPageTexts(pdf).map(squash);
    expect(pages.length, "page count").toBeGreaterThanOrEqual(3);
    expect(pages.length, "page count").toBeLessThanOrEqual(14);
    const patientId = String(c.input.patient_id);
    // the running header and footer alone (their text is the same on every page but the counter)
    const chrome =
      squash(
        `GlucoGuard AI ${BANNER} Report ${reportId} Patient ID ${patientId} Generated ` +
          `${BANNER} Page 1 of ${pages.length} GlucoGuard AI v1.0.0`,
      ).length + 40;
    pages.forEach((text, i) => {
      const where = `page ${i + 1} of ${pages.length}`;
      expect(text, where).toContain(squash(`Page ${i + 1} of ${pages.length}`));
      expect(text, where).toContain("GlucoGuardAI");
      expect(count(text, BANNER), `${where}: notice in header and footer only`).toBe(2);
      expect(text, where).toContain(squash(`Report ${reportId}`));
      expect(text, where).toContain(squash(`Patient ID ${patientId}`));
      expect(text, where).toContain("Generated");
      expect(text, where).toContain("v1.0.0");
      // no empty page: text beyond the running header and footer
      expect(text.length - chrome, `${where} is empty`).toBeGreaterThan(150);
    });
    const all = pages.join("");
    const order = [
      "Ataglance",
      "Datacompleteness",
      "Informationprovided",
      "Moduledetails",
      "Howtoreadthisreport",
      "Modelversions",
    ];
    const at = order.map((h) => all.indexOf(h));
    expect(at, `sections ${order.join(", ")}`).not.toContain(-1);
    expect([...at].sort((a, b) => a - b)).toEqual(at);
    expect(pages[0]).toContain("Ataglance");
  });
}

test("prints in the light theme from dark mode", async ({ page }) => {
  await openReport(page, "P4");
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  const vars = () =>
    page.evaluate(() => {
      const s = getComputedStyle(document.documentElement);
      return ["--surface", "--text", "--primary", "--neutral-mark", "--critical-bg"].map((v) =>
        s.getPropertyValue(v).trim(),
      );
    });
  const dark = await vars();
  await page.emulateMedia({ media: "print" });
  const printed = await vars();
  await page.evaluate(() => document.documentElement.classList.remove("dark"));
  const light = await vars();
  expect(printed).toEqual(light);
  expect(printed).not.toEqual(dark);
});

test("Download PDF suggests GlucoGuard_Report_<PatientID>_<date>.pdf and sends nothing", async ({
  page,
}) => {
  await openReport(page, "P4");
  const requests: string[] = [];
  page.on("request", (r) => requests.push(`${r.url()} ${r.postData() ?? ""}`));
  await page.getByLabel("Prepared for").fill("Ward 7 review (fictional)");
  await page.evaluate(() => {
    const w = window as unknown as { __titles: string[] };
    w.__titles = [];
    window.print = () => void w.__titles.push(document.title);
  });
  const before = await page.title();
  await page.getByRole("button", { name: "Download PDF" }).click();
  const titles = await page.evaluate(() => (window as unknown as { __titles: string[] }).__titles);
  expect(titles).toHaveLength(1);
  expect(titles[0]).toMatch(/^GlucoGuard_Report_demo-P4_\d{4}-\d{2}-\d{2}$/);
  expect(await page.title()).toBe(before);
  expect(requests.filter((r) => r.includes("Ward 7"))).toEqual([]);
  await expect(page.getByTestId("prepared-for-print")).toHaveText("Ward 7 review (fictional)");
});

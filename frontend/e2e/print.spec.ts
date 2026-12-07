/**
 * Print / Save as PDF: the report prints without blank pages. The report is printed to PDF by
 * the browser (Chromium's print path, as "Save as PDF" does); every page but the last must draw
 * at least 40 % of the median page's text (the old layout left a page holding only a card
 * header: 11 text operations against about 120). The PDFs are kept under var/e2e/ for a look
 * by eye.
 */
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import { expect, test, type Page } from "@playwright/test";

const OUT = path.resolve(import.meta.dirname, "..", "..", "var", "e2e");

/** Text-drawing operators per page, from the PDF's page objects and their content streams. */
function textOpsPerPage(pdf: Buffer): number[] {
  const raw = pdf.toString("latin1");
  const objects = new Map<string, string>();
  for (const m of raw.matchAll(/(\d+) 0 obj([\s\S]*?)endobj/g)) objects.set(m[1]!, m[2]!);
  const pages = [...objects.values()].filter((o) => /\/Type\s*\/Page\b(?!s)/.test(o));
  return pages.map((page) => {
    const refs = /\/Contents\s*(\[[^\]]*\]|\d+ 0 R)/.exec(page)?.[1] ?? "";
    let ops = 0;
    for (const ref of refs.matchAll(/(\d+) 0 R/g)) {
      const obj = objects.get(ref[1]!) ?? "";
      const start = obj.indexOf("stream");
      const end = obj.lastIndexOf("endstream");
      if (start < 0 || end < 0) continue;
      let data = Buffer.from(obj.slice(start + 6, end).replace(/^\r?\n/, ""), "latin1");
      if (/\/FlateDecode/.test(obj)) data = zlib.inflateSync(data);
      ops += (data.toString("latin1").match(/\b(Tj|TJ)\b/g) ?? []).length;
    }
    return ops;
  });
}

async function openReport(page: Page, example: RegExp) {
  await page.goto("/assess");
  await page.getByRole("button", { name: example }).click();
  await page
    .getByRole("navigation", { name: "Form steps" })
    .getByRole("button", { name: /Review/ })
    .click();
  await page.getByRole("button", { name: /Get report/ }).click();
  await expect(page).toHaveURL(/\/report$/);
  await expect(page.getByTestId("module-card-C")).toBeVisible();
}

for (const [name, example, research] of [
  ["discharge", /Hospital discharge/, false],
  ["discharge-research", /Hospital discharge/, true],
] as const) {
  test(`printed report has no blank pages (${name})`, async ({ page }) => {
    await openReport(page, example);
    if (research) {
      await page.getByLabel("Research view").click();
      await expect(page.getByTestId("research-view").first()).toBeVisible();
    }
    await page.emulateMedia({ media: "print" });
    const pdf = await page.pdf({ preferCSSPageSize: true, printBackground: true });
    fs.mkdirSync(OUT, { recursive: true });
    fs.writeFileSync(path.join(OUT, `report-${name}.pdf`), pdf);
    const ops = textOpsPerPage(pdf);
    expect(ops.length).toBeGreaterThan(0);
    // a blank or nearly blank page (a card pushed whole to the next page, leaving only a header
    // behind) draws far less text than a full one; the last page may be short
    const median = [...ops].sort((a, b) => a - b)[Math.floor(ops.length / 2)]!;
    ops
      .slice(0, -1)
      .forEach((n, i) =>
        expect(
          n,
          `page ${i + 1} of ${ops.length} is nearly empty (${ops.join(", ")})`,
        ).toBeGreaterThanOrEqual(0.4 * median),
      );
    expect(ops.at(-1)!, "last page draws no text").toBeGreaterThan(0);
  });
}

/**
 * documentation/testing/manual_test_sheet.md (scripts/build_manual_test_sheet.py) says what a
 * tester should see: its input rows must be the report's "Information provided" rows (label,
 * value, unit, order) and its probabilities and categories the report's "At a glance" table.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CombinedInput, CombinedResult } from "@/api/types";
import { ITEM_OF } from "@/lib/layout";
import { SUPER_CASES } from "@/lib/payload";
import results from "@/test/fixtures/super_case_results.json";
import { renderAt } from "@/test/render";

const RESULTS = (results as unknown as { cases: Record<string, CombinedResult> }).cases;
const SHEET = readFileSync(
  resolve(__dirname, "../../../documentation/testing/manual_test_sheet.md"),
  "utf-8",
);

const cells = (line: string) =>
  line
    .slice(1, -1)
    .split(/(?<!\\)\|/)
    .map((c) => c.trim().replace(/\\\|/g, "|"));

function tableAfter(heading: string): string[][] {
  const lines = SHEET.split("\n");
  const start = lines.indexOf(heading);
  expect(start, heading).toBeGreaterThan(-1);
  const rows: string[][] = [];
  for (const line of lines.slice(start + 1)) {
    if (line.startsWith("#")) break;
    if (line.startsWith("| ") && !line.startsWith("| #") && !line.startsWith("| Model")) {
      rows.push(cells(line));
    }
  }
  return rows;
}

const GLANCE_KEYS = [
  "a_elevated",
  "a_lab_test",
  "b_kidney",
  "b_cardiovascular",
  "b_eye",
  "b_neuropathy",
  "c_readmission",
];

describe.each(SUPER_CASES.map((c) => c.key))("manual test sheet %s", (key) => {
  it("lists the inputs as the report's Information provided page shows them", async () => {
    const c = SUPER_CASES.find((x) => x.key === key)!;
    renderAt("/report", { request: c.request as unknown as CombinedInput, result: RESULTS[key]! });
    const info = await screen.findByTestId("information-provided");
    const shown = [...info.querySelectorAll<HTMLElement>("tr[data-input]")]
      .filter(
        (r) => !r.dataset.input!.startsWith("auto.") && r.dataset.input !== "medications.others",
      )
      .map((r) => {
        const [label, value] = [...r.querySelectorAll("th, td")].map((x) =>
          (x.textContent ?? "").replace(/\s+/g, " ").trim(),
        );
        return [r.dataset.input!, label!, value!, r.dataset.unit ?? ""];
      });
    // Research-view-only inputs have their own table (the default report does not list them)
    const sent = Object.keys(c.input).filter((id) => !ITEM_OF[id]?.research);
    const sheet = tableAfter(`### ${key} inputs (${sent.length}, in form order)`)
      // | # | Section | Field | Id | * | Value | Unit | Actual | Pass? |
      .map((r) => [r[3]!.replace(/`/g, ""), r[2]!, r[5]!, r[6]!]);
    expect(sheet).toEqual(shown);
  });

  it("expects the report's at-a-glance probabilities and categories", async () => {
    const c = SUPER_CASES.find((x) => x.key === key)!;
    renderAt("/report", { request: c.request as unknown as CombinedInput, result: RESULTS[key]! });
    await screen.findByTestId("at-a-glance");
    const sheet = tableAfter(`### ${key} expected outputs`);
    expect(sheet).toHaveLength(GLANCE_KEYS.length);
    GLANCE_KEYS.forEach((k, i) => {
      const row = screen.getByTestId(`glance-${k}`);
      const [, status, prob, category] = sheet[i]!;
      if (row.dataset.status === "ok") {
        expect(row.textContent, k).toContain(prob);
        expect(row.dataset.category, k).toBe(category);
      } else {
        expect([prob, category], k).toEqual(["—", "—"]);
        expect(status).not.toBe("OK");
      }
    });
  });
});

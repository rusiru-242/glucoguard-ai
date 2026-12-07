/**
 * The printable patient report for the example patients P1-P5 (demo_data/super_cases.json):
 * the API responses are the real models' combined responses recorded by
 * scripts/build_super_cases.py (test/fixtures/super_case_results.json).
 */
import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CombinedInput, CombinedResult } from "@/api/types";
import featureDisplay from "@/generated/feature_display.json";
import { FIELD_BY_ID } from "@/lib/fields";
import { ITEM_OF, STEPS } from "@/lib/layout";
import { SUPER_CASES } from "@/lib/payload";
import { COMPLICATIONS, notProvided } from "@/lib/report";
import { fromCombinedInput } from "@/lib/payload";
import results from "@/test/fixtures/super_case_results.json";
import { renderAt } from "@/test/render";

const RESULTS = (results as unknown as { cases: Record<string, CombinedResult> }).cases;

type Expected = {
  status: string;
  probability?: number | null;
  risk_category?: string | null;
  recommend_lab_test?: boolean;
  undiagnosed_diabetes_probability?: number | null;
  complications?: Record<string, Expected>;
};

async function renderCase(key: string) {
  const c = SUPER_CASES.find((x) => x.key === key)!;
  const utils = renderAt("/report", {
    request: c.request as unknown as CombinedInput,
    result: RESULTS[key]!,
  });
  await screen.findByRole("heading", { name: "Patient report" });
  return { c, ...utils };
}

const row = (key: string) => screen.getByTestId(`glance-${key}`);
const prob = (el: HTMLElement) => {
  const v = el.getAttribute("data-probability");
  return v ? Number(v) : null;
};
const round4 = (x: number | null) => (x === null ? null : Math.round(x * 1e4) / 1e4);

describe.each(SUPER_CASES.map((c) => c.key))("printable report %s", (key) => {
  it("has one at-a-glance row per model matching the API response", async () => {
    const { c } = await renderCase(key);
    const exp = c.expected as Record<string, Expected>;
    const table = screen.getByTestId("at-a-glance");
    expect(
      within(table)
        .getAllByTestId(/^glance-/)
        .map((r) => r.dataset.testid),
    ).toEqual([
      "glance-a_elevated",
      "glance-a_lab_test",
      ...COMPLICATIONS.map((n) => `glance-b_${n}`),
      "glance-c_readmission",
    ]);

    const a = exp.early_detection!;
    for (const k of ["a_elevated", "a_lab_test"]) {
      expect(row(k)).toHaveAttribute("data-status", a.status);
    }
    if (a.status === "ok") {
      expect(round4(prob(row("a_elevated")))).toBe(a.probability);
      expect(row("a_elevated")).toHaveAttribute("data-category", a.risk_category!);
      expect(round4(prob(row("a_lab_test")))).toBe(a.undiagnosed_diabetes_probability);
      expect(row("a_lab_test")).toHaveAttribute(
        "data-category",
        a.recommend_lab_test ? "Prompt shown" : "No prompt",
      );
    } else {
      expect(prob(row("a_elevated"))).toBeNull();
      expect(row("a_elevated")).toHaveAttribute("data-category", "");
    }

    const b = exp.complications!;
    for (const n of COMPLICATIONS) {
      const e = b.status === "ok" ? b.complications![n]! : b;
      expect(row(`b_${n}`)).toHaveAttribute("data-status", e.status);
      expect(round4(prob(row(`b_${n}`)))).toBe(e.status === "ok" ? e.probability : null);
      expect(row(`b_${n}`)).toHaveAttribute(
        "data-category",
        e.status === "ok" ? e.risk_category! : "",
      );
    }

    const cc = exp.readmission!;
    expect(row("c_readmission")).toHaveAttribute("data-status", cc.status);
    expect(round4(prob(row("c_readmission")))).toBe(cc.status === "ok" ? cc.probability : null);
    expect(row("c_readmission")).toHaveAttribute(
      "data-category",
      cc.status === "ok" ? cc.risk_category! : "",
    );
    // a module that did not run says why, in words
    for (const r of within(table).getAllByTestId(/^glance-/)) {
      if (r.getAttribute("data-status") !== "ok") expect(r.textContent).toMatch(/\w{8,}/);
    }
  });

  it("lists every entered input in form order with its unit, and flags calculated values", async () => {
    const { c } = await renderCase(key);
    const info = screen.getByTestId("information-provided");
    const rows = [...info.querySelectorAll<HTMLElement>("tr[data-input]")];
    const entered = rows
      .map((r) => r.dataset.input!)
      .filter((id) => !id.startsWith("auto.") && id !== "medications.others");
    // the default request carries no Research-view-only inputs
    expect(entered).toEqual(Object.keys(c.input).filter((id) => !ITEM_OF[id]?.research));

    for (const r of rows) {
      const id = r.dataset.input!;
      if (id.startsWith("auto.")) {
        // calculated values carry the chip and a numbered footnote
        expect(within(r).getByText("calculated")).toBeInTheDocument();
        continue;
      }
      const f = FIELD_BY_ID[id];
      if (!f) continue; // patient ID, drug summary
      expect(r.dataset.unit, id).toBe(f.unit ?? "");
      if (f.unit) expect(r).toHaveTextContent(f.unit);
      expect(r).toHaveTextContent(f.label);
      expect(within(r).queryByText("calculated")).toBeNull();
    }
    // the units are feature_display.yaml's where it names one
    const features = (featureDisplay as unknown as { features: Record<string, { unit?: string }> })
      .features;
    const unitOf = (id: string) => rows.find((r) => r.dataset.input === id)?.dataset.unit;
    expect(unitOf("measurements.systolic_bp")).toBe("mmHg");
    expect(unitOf("measurements.weight_kg")).toBe("kg");
    expect(unitOf("demographics.age_years")).toBe(features.RIDAGEYR!.unit);

    const calculated = rows.filter((r) => r.dataset.input!.startsWith("auto."));
    expect(calculated.length).toBeGreaterThan(0);
    const notes = screen.getByTestId("calculated-notes");
    expect(within(notes).getAllByRole("listitem")).toHaveLength(calculated.length);

    // sections follow form_layout.yaml; the hospital step only when an encounter was entered
    const steps = [...info.querySelectorAll<HTMLElement>("[data-step]")].map((s) => s.dataset.step);
    const order = STEPS.map((s) => s.key);
    expect(steps).toEqual(order.filter((k) => steps.includes(k)));
    const hasEncounter = Object.keys(c.input).some((id) => id.startsWith("hospital_encounter."));
    expect(steps.includes(STEPS.at(-1)!.key)).toBe(hasEncounter);
  });

  it("lists, per module that ran, the inputs that were not provided", async () => {
    const { c } = await renderCase(key);
    const values = fromCombinedInput(c.request as unknown as CombinedInput);
    const result = RESULTS[key]!;
    const ran = {
      A: result.modules.early_detection.status === "ok",
      B: result.modules.complications.status === "ok",
      C: result.modules.readmission.status === "ok",
    };
    const enteredLabels = new Set(
      Object.keys(c.input)
        .filter((id) => ITEM_OF[id])
        .map((id) => FIELD_BY_ID[id]?.label),
    );
    for (const m of ["A", "B", "C"] as const) {
      const li = screen.queryByTestId(`not-provided-${m}`);
      if (!ran[m]) {
        expect(li).toBeNull();
        continue;
      }
      const missing = notProvided(m, values, false);
      expect(li).not.toBeNull();
      for (const x of missing) {
        expect(li!.textContent).toContain(x.label);
        expect(enteredLabels.has(x.label)).toBe(false);
      }
      // every required input of the examples is filled: nothing is "not provided"
      expect(missing).toEqual([]);
      expect(li).toHaveTextContent("every input was provided");
    }
    // and no estimate carries the note of missing values (configs/feature_display.yaml)
    expect(screen.getByRole("article").textContent).not.toMatch(
      /Some values were not provided|The model filled these in/,
    );
    expect(screen.queryByText(/Values not provided/)).toBeNull();
  });
});

describe("not provided list", () => {
  it("names a left-out input with the complications that need it", async () => {
    const c = SUPER_CASES.find((x) => x.key === "P4")!;
    const request = JSON.parse(JSON.stringify(c.request)) as {
      labs: Record<string, unknown>;
      diabetes: Record<string, unknown>;
    };
    delete request.labs.hdl_cholesterol;
    delete request.labs.hba1c;
    renderAt("/report", {
      request: request as unknown as CombinedInput,
      result: RESULTS.P4!,
    });
    const b = await screen.findByTestId("not-provided-B");
    expect(b).toHaveTextContent("HDL cholesterol");
    expect(b).toHaveTextContent(/HbA1c[^;]*\(needed for kidney, eye and neuropathy\)/);
    expect(b).not.toHaveTextContent(/Systolic blood pressure/);
    expect(screen.getByTestId("information-provided")).toHaveTextContent(
      /filled these in from its training data/,
    );
    const info = screen.getByTestId("information-provided");
    expect(info.querySelector('[data-input="labs.hdl_cholesterol"]')).toBeNull();
  });
});

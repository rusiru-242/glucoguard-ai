/**
 * One order for every list of patient inputs (configs/form_layout.yaml). The DOM order of the
 * form and of the report's "Information provided" page is checked in Assess.test.tsx and
 * Report.test.tsx; demo_data/super_cases.json, the manual test sheet and form_fields.md in
 * tests/backend/test_form_order.py.
 */
import { describe, expect, it } from "vitest";
import layoutJson from "@/generated/form_layout.json";
import { describeCode } from "./icd9";
import { INPUT_ORDER, ITEM_OF, ITEMS, providedRows, STEPS } from "./layout";
import {
  EXAMPLES,
  emptyValues,
  fromCaseInput,
  fromCombinedInput,
  SUPER_CASES,
  toCombinedInput,
} from "./payload";

/** True when `ids` appear in INPUT_ORDER and in the same order. */
function inFormOrder(ids: string[]): boolean {
  const pos = ids.map((id) => INPUT_ORDER.indexOf(id));
  return pos.every((p) => p >= 0) && pos.every((p, i) => i === 0 || p > pos[i - 1]!);
}

describe("form layout", () => {
  it("has the steps of configs/form_layout.yaml in order", () => {
    expect(STEPS.map((s) => s.title)).toEqual([
      "Patient & demographics",
      "Body measurements",
      "Blood pressure",
      "Lab results",
      "Lifestyle & history",
      "Diabetes",
      "Hospital encounter",
    ]);
    expect(STEPS.at(-1)!.groups.map((g) => g.title)).toEqual([
      "Admission",
      "This stay",
      "Prior visits (past year)",
      "Diagnoses",
      "Labs & medications during the stay",
    ]);
  });

  it("lists every input once, in the order of the items", () => {
    expect(new Set(INPUT_ORDER).size).toBe(INPUT_ORDER.length);
    const fromItems = ITEMS.filter((i) => i.kind !== "auto" && i.kind !== "medications").map(
      (i) => i.id,
    );
    expect(inFormOrder(fromItems)).toBe(true);
    expect(INPUT_ORDER).toEqual(layoutJson.input_order);
  });

  it("no longer asks for the Module C age band (computed from age)", () => {
    expect(INPUT_ORDER).not.toContain("hospital_encounter.age_band");
    expect(ITEMS.some((i) => i.kind === "auto" && i.id === "age_band")).toBe(true);
  });
});

describe("example patients P1-P5 (demo_data/super_cases.json)", () => {
  it("are the Load-example buttons, in file order", () => {
    expect(EXAMPLES.map((e) => e.key)).toEqual(["P1", "P2", "P3", "P4", "P5"]);
    expect(EXAMPLES.map((e) => e.key)).toEqual(SUPER_CASES.map((c) => c.key));
  });

  it.each(SUPER_CASES.map((c) => [c.key, c] as const))(
    "%s lists its inputs in form order",
    (_, c) => {
      expect(inFormOrder(Object.keys(c.input))).toBe(true);
    },
  );

  it.each(SUPER_CASES.map((c) => [c.key, c] as const))(
    "%s: the form sends exactly the request whose outputs were verified",
    (_, c) => {
      expect(toCombinedInput(fromCaseInput(c.input))).toEqual(c.request);
    },
  );

  it.each(SUPER_CASES.map((c) => [c.key, c] as const))(
    "%s: the report's copy of the request lists the same inputs, in form order",
    (_, c) => {
      const values = fromCombinedInput(c.request);
      expect(toCombinedInput(values, true)).toEqual(c.request);
      const ids = providedRows(values, true)
        .flatMap((s) => s.groups.flatMap((g) => g.rows))
        .filter((r) => !r.computed && r.id !== "medications.others")
        .map((r) => r.id);
      expect(inFormOrder(ids)).toBe(true);
      // Research-view-only inputs of the example are not sent without Research view
      expect(ids).toEqual(Object.keys(c.input).filter((id) => !ITEM_OF[id]?.research));
    },
  );
});

describe("what the form shows is what it sends", () => {
  const p3 = () => fromCaseInput(SUPER_CASES.find((c) => c.key === "P3")!.input);

  it("never sends HbA1c when not diagnosed (Module A label variable)", () => {
    const v = { ...p3(), "diabetes.diagnosed_diabetes": "false" };
    const body = toCombinedInput(v);
    expect(body.labs?.hba1c).toBeUndefined();
    expect(body.diabetes?.age_at_diagnosis).toBeUndefined();
    expect(toCombinedInput(p3()).labs?.hba1c).toBe(8.2);
  });

  it("asks about pregnancy only when sex is female", () => {
    const v = { ...emptyValues(), "demographics.pregnant": "true" };
    expect(toCombinedInput({ ...v, "demographics.sex": "female" }).demographics?.pregnant).toBe(
      true,
    );
    expect(
      toCombinedInput({ ...v, "demographics.sex": "male" }).demographics?.pregnant,
    ).toBeUndefined();
  });

  it("sends research-only inputs (BUN) only with Research view on", () => {
    const v = { ...emptyValues(), "labs.bun": "18" };
    expect(toCombinedInput(v).labs?.bun).toBeUndefined();
    expect(toCombinedInput(v, true).labs?.bun).toBe(18);
  });

  it("sends no encounter when the switch is off, even with values entered", () => {
    const v = fromCaseInput(SUPER_CASES.find((c) => c.key === "P4")!.input);
    expect(toCombinedInput(v).hospital_encounter).toBeDefined();
    expect(toCombinedInput({ ...v, encounter: "" }).hospital_encounter).toBeUndefined();
  });

  it("sends an ICD-9 code as diag_N and an ICD-10 code as diag_N_icd10", () => {
    const v = { ...emptyValues(), encounter: "true" };
    const enc = (code: string) =>
      toCombinedInput({ ...v, "hospital_encounter.diag_1": code }).hospital_encounter as Record<
        string,
        unknown
      >;
    expect(enc("428")).toMatchObject({ diag_1: "428" });
    expect(enc("v57")).toMatchObject({ diag_1: "V57" });
    expect(enc("I50.9")).toMatchObject({ diag_1_icd10: "I50.9" });
    expect(enc("I50.9").diag_1).toBeUndefined();
  });

  it("names ICD-9 codes from the official titles", () => {
    expect(describeCode("428")).toBe("ICD-9 428 · Heart failure");
    expect(describeCode("008")).toMatch(/Intestinal infections due to other organisms/);
    expect(describeCode("I50.9")).toMatch(/^ICD-10 I50\.9/);
    expect(describeCode("xyz")).toBeNull();
  });
});

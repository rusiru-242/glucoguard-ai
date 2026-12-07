import { describe, expect, it } from "vitest";
import requiredJson from "@/generated/required_fields.json";
import { FIELD_BY_ID } from "./fields";
import { INPUT_ORDER } from "./layout";
import { EXAMPLES, emptyValues, ENCOUNTER, type FormValues } from "./payload";
import {
  MODULE_REQUIRED,
  missingRequired,
  requiredFields,
  RESEARCH_REQUIRED,
  ROUTING_REQUIRED,
} from "./required";
import { moduleRuns } from "./routing";

const ids = (v: FormValues, research = false) =>
  requiredFields(v, research, moduleRuns(v, research)).map((f) => f.id);
const moduleInputs = (m: "A" | "B" | "C") => MODULE_REQUIRED[m].inputs.map((i) => i.id);
const example = (key: string) => EXAMPLES.find((e) => e.key === key)!.values;

describe("required inputs (configs/required_fields.yaml)", () => {
  it("names only form inputs, and every module input is one", () => {
    const json = requiredJson as unknown as { source: string };
    expect(json.source).toBe("configs/required_fields.yaml");
    for (const m of ["A", "B", "C"] as const) {
      for (const id of moduleInputs(m)) {
        expect(INPUT_ORDER).toContain(id);
        expect(FIELD_BY_ID[id], id).toBeDefined();
      }
    }
    for (const r of ROUTING_REQUIRED) expect(INPUT_ORDER).toContain(r.field);
    expect(RESEARCH_REQUIRED.B!.inputs.map((i) => i.id)).toEqual(
      expect.arrayContaining(["labs.bun", "history.history_of_cvd", "labs.uric_acid"]),
    );
  });

  it("requires every Module A input on an empty form (A runs until a diagnosis is entered)", () => {
    const v = emptyValues();
    expect(moduleRuns(v)).toEqual({ A: true, B: false, C: false });
    const req = ids(v);
    for (const id of moduleInputs("A")) expect(req).toContain(id);
    expect(req).toContain("diabetes.diagnosed_diabetes");
    expect(req).toContain("diabetes.taking_insulin");
    expect(req).not.toContain("labs.hba1c"); // hidden until diagnosed
    expect(req.filter((id) => id.startsWith("hospital_encounter."))).toEqual([]);
  });

  it("switches to the Module B inputs when diagnosed, and back", () => {
    const v = { ...emptyValues(), "diabetes.diagnosed_diabetes": "true" };
    const req = ids(v);
    for (const id of moduleInputs("B")) expect(req).toContain(id);
    // Module A only: no longer required
    for (const id of ["demographics.education", "labs.creatinine", "history.told_high_cholesterol"])
      expect(req).not.toContain(id);
    expect(req).toContain("labs.hba1c");
    expect(req).toContain("diabetes.age_at_diagnosis");
    expect(ids({ ...v, "diabetes.diagnosed_diabetes": "false" })).toContain("labs.creatinine");
  });

  it("adds the Module C inputs only while the discharge switch is on", () => {
    const off = { ...emptyValues(), "diabetes.diagnosed_diabetes": "true" };
    const on = { ...off, [ENCOUNTER]: "true" };
    for (const id of moduleInputs("C")) {
      expect(ids(on)).toContain(id);
      if (id.startsWith("hospital_encounter.")) expect(ids(off)).not.toContain(id);
    }
    // the drug list keeps its default "No": never listed as missing
    expect(ids(on).some((id) => id.startsWith("hospital_encounter.med_"))).toBe(false);
  });

  it("asks pregnancy only for women who could be screened", () => {
    const woman = { ...emptyValues(), "demographics.sex": "female" };
    expect(ids(woman)).toContain("demographics.pregnant");
    expect(ids({ ...woman, "demographics.sex": "male" })).not.toContain("demographics.pregnant");
    expect(ids({ ...woman, "diabetes.diagnosed_diabetes": "true" })).not.toContain(
      "demographics.pregnant",
    );
  });

  it("follows the skip rules: no drinks per day without alcohol, no BP medication if never told", () => {
    const v = emptyValues();
    expect(ids(v)).toContain("history.drinks_per_day");
    expect(ids(v)).toContain("history.on_bp_medication");
    const skip = {
      ...v,
      "history.drank_alcohol_past_year": "false",
      "history.told_high_bp": "false",
    };
    expect(ids(skip)).not.toContain("history.drinks_per_day");
    expect(ids(skip)).not.toContain("history.on_bp_medication");
  });

  it("adds the research models' inputs only in Research view, and only when Module B runs", () => {
    const b = { ...emptyValues(), "diabetes.diagnosed_diabetes": "true" };
    expect(ids(b)).not.toContain("labs.bun");
    expect(ids(b, true)).toEqual(
      expect.arrayContaining(["labs.bun", "history.history_of_cvd", "labs.uric_acid"]),
    );
    expect(ids(emptyValues(), true)).not.toContain("labs.bun"); // Module A runs, not B
  });

  it("fills every required input in the examples P1-P5, with and without Research view", () => {
    for (const e of EXAMPLES) {
      for (const research of [false, true]) {
        const gaps = missingRequired(e.values, research, moduleRuns(e.values, research));
        expect(
          gaps.map((g) => g.id),
          `${e.key} research=${research}`,
        ).toEqual([]);
      }
    }
    expect(ids(example("P4")).length).toBeGreaterThan(ids(example("P3")).length);
  });
});

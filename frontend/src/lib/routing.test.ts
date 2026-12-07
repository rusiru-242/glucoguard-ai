import { describe, expect, it } from "vitest";
import { formSchema, toKey } from "./validation";
import { EXAMPLES, emptyValues, toCombinedInput } from "./payload";
import { previewModules } from "./routing";

const example = (key: string) => EXAMPLES.find((e) => e.key === key)!.values;
const runs = (values: Record<string, string>) =>
  Object.fromEntries(previewModules(values).map((p) => [p.module, p.willRun]));

describe("module routing preview", () => {
  it("runs Module A only for the undiagnosed examples", () => {
    expect(runs(example("P1"))).toEqual({ A: true, B: false, C: false });
    expect(runs(example("P2"))).toEqual({ A: true, B: false, C: false });
  });

  it("runs Module B only for the diagnosed example", () => {
    expect(runs(example("P3"))).toEqual({ A: false, B: true, C: false });
  });

  it("adds Module C for the hospital discharge examples", () => {
    expect(runs(example("P4"))).toEqual({ A: false, B: true, C: true });
    expect(runs(example("P5"))).toEqual({ A: false, B: true, C: true });
  });

  it("excludes Module A for people on diabetes medication, under 20 or pregnant", () => {
    const base = example("P1");
    expect(runs({ ...base, "diabetes.taking_insulin": "true" }).A).toBe(false);
    expect(runs({ ...base, "demographics.age_years": "19" }).A).toBe(false);
    expect(runs({ ...base, "demographics.pregnant": "true" }).A).toBe(false);
  });

  it("lists the missing core fields that would give insufficient_data", () => {
    const a = previewModules(emptyValues()).find((p) => p.module === "A")!;
    expect(a.willRun).toBe(true);
    const labels = a.missing.map((m) => m.label.toLowerCase()).join(" | ");
    expect(labels).toMatch(/age/);
    expect(labels).toMatch(/bmi|waist/);
  });

  it("asks for the age at diagnosis for Module B (years since diagnosis is computed)", () => {
    const v = example("P3");
    const missing = (vals: Record<string, string>) =>
      previewModules(vals)
        .find((p) => p.module === "B")!
        .missing.map((m) => m.label.toLowerCase())
        .join(" | ");
    expect(missing(v)).not.toMatch(/diabetes/);
    expect(missing({ ...v, "diabetes.age_at_diagnosis": "" })).toMatch(/told they had diabetes/);
  });

  it("asks for height + weight or waist for Module A, not BMI (computed)", () => {
    const a = previewModules(emptyValues()).find((p) => p.module === "A")!;
    const body = a.missing.map((m) => m.label).join(" | ");
    expect(body).not.toMatch(/BMI/);
    expect(body).toMatch(/height/i);
  });

  it("names the Module C core fields, with age taken from demographics", () => {
    const v = {
      ...emptyValues(),
      encounter: "true",
      "hospital_encounter.time_in_hospital": "3",
    };
    const c = previewModules(v).find((p) => p.module === "C")!;
    expect(c.willRun).toBe(true);
    const labels = c.missing.map((m) => m.ids.join("+")).join(" | ");
    expect(labels).toMatch(/number_inpatient/);
    expect(labels).toMatch(/diag_1/);
    expect(labels).toMatch(/demographics\.age_years/);
    expect(labels).not.toMatch(/time_in_hospital/);
  });

  it("runs Module C only when the hospital-encounter switch is on", () => {
    expect(runs(emptyValues()).C).toBe(false);
    expect(runs({ ...emptyValues(), "hospital_encounter.med_insulin": "Up" }).C).toBe(false);
    expect(runs({ ...emptyValues(), encounter: "true" }).C).toBe(true);
  });
});

describe("form validation", () => {
  const values = (patch: Record<string, string>) => {
    const v: Record<string, string> = { patient_id: "" };
    for (const [k, val] of Object.entries(emptyValues())) v[toKey(k)] = val;
    for (const [k, val] of Object.entries(patch)) v[toKey(k)] = val;
    return v;
  };

  it("accepts an empty form (every field is optional for the API)", () => {
    expect(formSchema.safeParse(values({})).success).toBe(true);
  });

  it("rejects values outside the API schema ranges", () => {
    const r = formSchema.safeParse(values({ "demographics.age_years": "300" }));
    expect(r.success).toBe(false);
    expect(r.error!.issues[0]!.message).toMatch(/at most 120/);
  });

  it("rejects an age at diagnosis above the age", () => {
    const r = formSchema.safeParse(
      values({ "demographics.age_years": "40", "diabetes.age_at_diagnosis": "45" }),
    );
    expect(r.success).toBe(false);
    expect(r.error!.issues[0]!.message).toMatch(/greater than the age/);
  });

  it("rejects text in number fields", () => {
    const r = formSchema.safeParse(values({ "measurements.height_cm": "abc" }));
    expect(r.success).toBe(false);
  });

  it("sends only provided fields and omits an empty encounter", () => {
    const body = toCombinedInput(example("P3"));
    expect(body.hospital_encounter).toBeUndefined();
    expect(body.diabetes?.diagnosed_diabetes).toBe(true);
    expect(Object.values(body.demographics ?? {})).not.toContain("");
  });
});

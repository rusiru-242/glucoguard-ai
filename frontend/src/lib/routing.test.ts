import { describe, expect, it } from "vitest";
import { formSchema, toKey } from "./validation";
import { EXAMPLES, emptyValues, fromCombinedInput, toCombinedInput } from "./payload";
import { previewModules } from "./routing";

const example = (key: string) => fromCombinedInput(EXAMPLES.find((e) => e.key === key)!.body);
const runs = (values: Record<string, string>) =>
  Object.fromEntries(previewModules(values).map((p) => [p.module, p.willRun]));

describe("module routing preview", () => {
  it("runs Module A only for the undiagnosed example", () => {
    expect(runs(example("undiagnosed"))).toEqual({ A: true, B: false, C: false });
  });

  it("runs Module B only for the diagnosed example", () => {
    expect(runs(example("diagnosed"))).toEqual({ A: false, B: true, C: false });
  });

  it("adds Module C when a hospital encounter is entered", () => {
    expect(runs(example("discharge"))).toEqual({ A: false, B: true, C: true });
  });

  it("excludes Module A for people on diabetes medication, under 20 or pregnant", () => {
    const base = example("undiagnosed");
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

  it("accepts the age at diagnosis or the duration for Module B", () => {
    const v = example("diagnosed");
    const missing = (vals: Record<string, string>) =>
      previewModules(vals)
        .find((p) => p.module === "B")!
        .missing.map((m) => m.label.toLowerCase())
        .join(" | ");
    expect(missing(v)).not.toMatch(/diagnosis|duration/);
    expect(missing({ ...v, "diabetes.age_at_diagnosis": "" })).toMatch(/diagnosis|duration/);
    expect(
      missing({ ...v, "diabetes.age_at_diagnosis": "", "diabetes.diabetes_duration_years": "12" }),
    ).not.toMatch(/diagnosis|duration/);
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

  it("rejects text in number fields", () => {
    const r = formSchema.safeParse(values({ "measurements.bmi": "abc" }));
    expect(r.success).toBe(false);
  });

  it("sends only provided fields and omits an empty encounter", () => {
    const body = toCombinedInput(example("diagnosed"));
    expect(body.hospital_encounter).toBeUndefined();
    expect(body.diabetes?.diagnosed_diabetes).toBe(true);
    expect(Object.values(body.demographics ?? {})).not.toContain("");
  });
});

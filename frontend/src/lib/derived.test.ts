import { describe, expect, it } from "vitest";
import meta from "@/generated/form_meta.json";
import {
  ageGroup,
  bmi,
  encounterAgeBand,
  encounterGender,
  encounterRace,
  hypertension,
  medicationSummary,
  medId,
  nonHdl,
  takingDiabetesMedication,
  totalPriorVisits,
  waistHeightRatio,
  yearsSinceDiagnosis,
} from "./derived";
import { FORM_FIELDS } from "./fields";
import { EXAMPLES, fromCombinedInput, toCombinedInput } from "./payload";

/** Python case (flat friendly names) -> form values keyed by section.field. */
const SECTION_OF: Record<string, string> = Object.fromEntries(
  Object.entries(FORM_FIELDS).flatMap(([s, fields]) => fields.map((f) => [f.name, s])),
);
const toValues = (input: Record<string, unknown>) =>
  Object.fromEntries(
    Object.entries(input).map(([k, v]) => [`${SECTION_OF[k] ?? "unknown"}.${k}`, String(v)]),
  );
const yn = (x: number | null) => (x === null ? null : x === 1);

const { patients, encounters } = (
  meta as unknown as {
    examples: {
      patients: { input: Record<string, unknown>; expected: Record<string, unknown> }[];
      encounters: {
        input: Record<string, unknown> & { medications: Record<string, string> };
        expected: Record<string, unknown>;
      }[];
    };
  }
).examples;

describe("read-only derived values equal the predictors' code (form_meta.json examples)", () => {
  it.each(patients.map((p, i) => [i, p] as const))("patient case %i", (_, { input, expected }) => {
    const v = toValues(input);
    expect(bmi(v)).toBe(expected.bmi);
    const whr = waistHeightRatio(v);
    if (expected.waist_height_ratio === null) expect(whr).toBeNull();
    else expect(whr).toBeCloseTo(expected.waist_height_ratio as number, 12);
    expect(nonHdl(v)).toBe(expected.non_hdl);
    expect(ageGroup(v)).toBe(expected.age_group);
    expect(hypertension(v)).toBe(yn(expected.hypertension as number | null));
    expect(yearsSinceDiagnosis(v)).toBe(expected.diabetes_duration_years);
    expect(takingDiabetesMedication(v)).toBe(expected.taking_diabetes_medication);
    expect(encounterAgeBand(v)).toBe(expected.encounter_age_band);
    expect(encounterGender(v)).toBe(expected.encounter_gender);
    expect(encounterRace(v)).toBe(expected.encounter_race);
  });

  it.each(encounters.map((e, i) => [i, e] as const))(
    "encounter case %i",
    (_, { input, expected }) => {
      const { medications, ...counts } = input;
      const v: Record<string, string> = {};
      for (const [k, x] of Object.entries(counts)) v[`hospital_encounter.${k}`] = String(x);
      for (const [d, s] of Object.entries(medications)) v[medId(d)] = s;
      const { total_prior_visits, ...meds } = expected;
      expect(medicationSummary(v)).toEqual(meds);
      expect(totalPriorVisits(v)).toBe(total_prior_visits);
    },
  );
});

describe("examples survive the form", () => {
  it.each(EXAMPLES.map((e) => [e.key, e] as const))(
    "%s: the request equals the API example apart from derived fields",
    (_, e) => {
      const body = toCombinedInput(fromCombinedInput(e.body)) as Record<string, unknown>;
      const derived = new Set(Object.keys((meta as { derived: Record<string, string> }).derived));
      for (const [section, fields] of Object.entries(e.body)) {
        if (section === "patient_id") continue;
        for (const [name, value] of Object.entries(fields as Record<string, unknown>)) {
          const got = (body[section] as Record<string, unknown>)[name];
          // derived fields the form does not ask are either recomputed (medication summary)
          // or left to the API (BMI from height and weight, encounter age from demographics)
          if (derived.has(`${section}.${name}`) && got === undefined) continue;
          expect(got, `${section}.${name}`).toEqual(value);
        }
      }
    },
  );
});

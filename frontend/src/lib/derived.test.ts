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
import { ALL_FIELDS } from "./fields";

/** Python case (flat friendly names) -> form values keyed by section.field. */
const SECTION_OF: Record<string, string> = Object.fromEntries(
  ALL_FIELDS.filter((f) => f.section !== "hospital_encounter").map((f) => [f.name, f.section]),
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

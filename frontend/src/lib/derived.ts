/**
 * Read-only values the form computes from other answers (configs/form_layout.yaml, exported to
 * generated/form_meta.json). They are shown to the user; the models' own copies are computed
 * by the API and predictors. The parameters (age-group bins, blood-pressure cut-offs, drug list,
 * race / sex mapping) come from the generated file, and derived.test.ts checks every formula
 * against values computed by the predictors' code (form_meta.json "examples").
 */
import meta from "@/generated/form_meta.json";

export interface FormMeta {
  routing: string[];
  eligibility: string[];
  derived: Record<string, string>;
  medications: string[];
  medication_statuses: string[];
  medication_default: string;
  sex_to_uci: Record<string, string>;
  race_to_uci: Record<string, string>;
  age_bands: string[];
  age_group: { bins: number[]; labels: string[] };
  hypertension: { sbp_min: number; dbp_min: number };
  form: Record<string, "required" | "more" | "derived" | "unused">;
}
export const FORM_META = meta as unknown as FormMeta;

type Values = Record<string, string | undefined>;

const num = (v: string | undefined): number | null => {
  if (v === undefined || v.trim() === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
};
const bool = (v: string | undefined): boolean | null =>
  v === "true" ? true : v === "false" ? false : null;

/** Python's round(x, 1) for the values a form produces (half-even only matters on exact ties). */
const round1 = (x: number) => Math.round(x * 10) / 10;

export function bmi(v: Values): number | null {
  const h = num(v["measurements.height_cm"]);
  const w = num(v["measurements.weight_kg"]);
  return h && w ? round1(w / (h / 100) ** 2) : null;
}

export function waistHeightRatio(v: Values): number | null {
  const waist = num(v["measurements.waist_cm"]);
  const h = num(v["measurements.height_cm"]);
  return waist !== null && h ? waist / h : null;
}

export function nonHdl(v: Values): number | null {
  const tc = num(v["labs.total_cholesterol"]);
  const hdl = num(v["labs.hdl_cholesterol"]);
  return tc !== null && hdl !== null ? tc - hdl : null;
}

/** NHANES age group (left-closed bins); the models cap age at their top-code first. */
export function ageGroup(v: Values): string | null {
  const age = num(v["demographics.age_years"]);
  if (age === null) return null;
  const { bins, labels } = FORM_META.age_group;
  let out: string | null = null;
  bins.forEach((lo, i) => {
    if (age >= lo) out = labels[i] ?? null;
  });
  return out;
}

/**
 * High blood pressure, measured or treated: measured mean SBP / DBP at or above the cut-offs,
 * told of high blood pressure, or on blood-pressure medication; "no" needs both pressures
 * measured below the cut-offs and "not told". Otherwise unknown.
 */
export function hypertension(v: Values): boolean | null {
  const sbp = num(v["measurements.systolic_bp"]);
  const dbp = num(v["measurements.diastolic_bp"]);
  const { sbp_min, dbp_min } = FORM_META.hypertension;
  const high = (sbp !== null && sbp >= sbp_min) || (dbp !== null && dbp >= dbp_min);
  const told = bool(v["history.told_high_bp"]);
  const meds = bool(v["history.on_bp_medication"]);
  if (high || told === true || meds === true) return true;
  if (sbp !== null && dbp !== null && told === false) return false;
  return null;
}

/** Years since diagnosis (age − age at diagnosis, not below 0); only when diagnosed. */
export function yearsSinceDiagnosis(v: Values): number | null {
  if (bool(v["diabetes.diagnosed_diabetes"]) !== true) return null;
  const age = num(v["demographics.age_years"]);
  const at = num(v["diabetes.age_at_diagnosis"]);
  return age !== null && at !== null ? Math.max(age - at, 0) : null;
}

/** Module A's "taking diabetes medication": insulin or pills (combined request mapping). */
export function takingDiabetesMedication(v: Values): boolean | null {
  const ins = bool(v["diabetes.taking_insulin"]);
  const pills = bool(v["diabetes.taking_diabetes_pills"]);
  if (ins === true || pills === true) return true;
  if (ins === false && pills === false) return false;
  return null;
}

/** Module C age band from the demographics age ("[70-80)"). */
export function encounterAgeBand(v: Values): string | null {
  const age = num(v["demographics.age_years"]);
  if (age === null) return null;
  return FORM_META.age_bands[Math.min(Math.floor(age / 10), 9)] ?? null;
}

export function encounterGender(v: Values): string | null {
  const sex = v["demographics.sex"];
  return sex ? (FORM_META.sex_to_uci[sex] ?? null) : null;
}

export function encounterRace(v: Values): string | null {
  const r = v["demographics.race_ethnicity"];
  return r ? (FORM_META.race_to_uci[r] ?? null) : null;
}

/* ----------------------------------------------------------------- Module C medications */
export const MED_PREFIX = "hospital_encounter.med_";
export const medId = (drug: string) => `${MED_PREFIX}${drug}`;

export interface MedicationSummary {
  n_meds_used: number;
  n_meds_changed: number;
  n_meds_up: number;
  n_meds_down: number;
  insulin: string;
  metformin: string;
  on_diabetes_medication: boolean;
}

/** The training-data summary of the 23 drug columns (preprocessing/build.py). */
export function medicationSummary(v: Values): MedicationSummary {
  const status = (d: string) => v[medId(d)] || FORM_META.medication_default;
  const all = FORM_META.medications.map(status);
  const used = all.filter((s) => s !== "No").length;
  const up = all.filter((s) => s === "Up").length;
  const down = all.filter((s) => s === "Down").length;
  return {
    n_meds_used: used,
    n_meds_changed: up + down,
    n_meds_up: up,
    n_meds_down: down,
    insulin: status("insulin"),
    metformin: status("metformin"),
    on_diabetes_medication: used > 0,
  };
}

/** Any drug not at its default ("No"): the medication list counts as entered. */
export function medicationsEntered(v: Values): boolean {
  return FORM_META.medications.some(
    (d) => (v[medId(d)] || FORM_META.medication_default) !== FORM_META.medication_default,
  );
}

export function totalPriorVisits(v: Values): number | null {
  const parts = ["number_outpatient", "number_emergency", "number_inpatient"].map((k) =>
    num(v[`hospital_encounter.${k}`]),
  );
  return parts.some((p) => p === null) ? null : parts.reduce((a, b) => a! + b!, 0);
}

/* --------------------------------------------------------------- read-only display rows */
export interface DerivedRow {
  id: string;
  label: string;
  value: string | null;
  note: string;
}

const yn = (b: boolean | null) => (b === null ? null : b ? "Yes" : "No");
const fixed = (n: number | null, d: number) => (n === null ? null : n.toFixed(d));

/** The computed values shown read-only in each section. */
export function derivedRows(section: string, v: Values): DerivedRow[] {
  switch (section) {
    case "demographics":
      return [
        {
          id: "age_group",
          label: "Age group",
          value: ageGroup(v),
          note: "From age (Module A)",
        },
      ];
    case "measurements":
      return [
        {
          id: "bmi",
          label: "BMI (kg/m²)",
          value: fixed(bmi(v), 1),
          note: "Weight ÷ height²",
        },
        {
          id: "waist_height_ratio",
          label: "Waist-to-height ratio",
          value: fixed(waistHeightRatio(v), 2),
          note: "Waist ÷ height",
        },
      ];
    case "labs":
      return [
        {
          id: "non_hdl",
          label: "Non-HDL cholesterol (mg/dL)",
          value: fixed(nonHdl(v), 0),
          note: "Total − HDL cholesterol",
        },
      ];
    case "diabetes":
      return [
        {
          id: "diabetes_duration_years",
          label: "Years since diagnosis",
          value: fixed(yearsSinceDiagnosis(v), 0),
          note: "Age − age at diagnosis",
        },
        {
          id: "taking_diabetes_medication",
          label: "Taking diabetes medication",
          value: yn(takingDiabetesMedication(v)),
          note: "Insulin or diabetes pills",
        },
      ];
    case "history":
      return [
        {
          id: "hypertension",
          label: "High blood pressure, measured or treated",
          value: yn(hypertension(v)),
          note: `Systolic ≥ ${FORM_META.hypertension.sbp_min} or diastolic ≥ ${FORM_META.hypertension.dbp_min} mmHg, told of high blood pressure, or on medication`,
        },
      ];
    case "hospital_encounter": {
      const m = medicationSummary(v);
      return [
        {
          id: "age_band",
          label: "Age band",
          value: encounterAgeBand(v),
          note: "From the age in Demographics",
        },
        {
          id: "gender",
          label: "Gender",
          value: encounterGender(v),
          note: "From sex in Demographics",
        },
        {
          id: "race",
          label: "Race",
          value: encounterRace(v),
          note: "From race/ethnicity in Demographics",
        },
        {
          id: "total_prior_visits",
          label: "Prior visits, total",
          value: fixed(totalPriorVisits(v), 0),
          note: "Outpatient + emergency + inpatient",
        },
        {
          id: "n_meds",
          label: "Diabetes drugs used / increased / decreased",
          value: `${m.n_meds_used} / ${m.n_meds_up} / ${m.n_meds_down}`,
          note: "From the diabetes medication list",
        },
        {
          id: "on_diabetes_medication",
          label: "On diabetes medication",
          value: yn(m.on_diabetes_medication),
          note: "Any drug in the list not “No”",
        },
      ];
    }
    default:
      return [];
  }
}

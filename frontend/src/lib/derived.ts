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
  form: Record<string, "asked" | "research" | "derived" | "removed" | "unused">;
  /** field -> module -> role from the field audit (core…, optional = research only, eligibility, …) */
  roles: Record<string, Partial<Record<"A" | "B" | "C", string>>>;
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
  /** unit of the value, if any (shown after it; a separate column in the report) */
  unit: string | null;
  /** how it is worked out (the report prints it as a footnote) */
  note: string;
}

const yn = (b: boolean | null) => (b === null ? null : b ? "Yes" : "No");
const fixed = (n: number | null, d: number) => (n === null ? null : n.toFixed(d));

/**
 * The computed value an `auto` item of configs/form_layout.yaml shows read-only, or null for an
 * unknown key. `value` is null while its inputs are missing.
 */
export function autoRow(key: string, v: Values): DerivedRow | null {
  switch (key) {
    case "bmi":
      return {
        id: key,
        label: "BMI",
        value: fixed(bmi(v), 1),
        unit: "kg/m²",
        note: "Weight ÷ height²",
      };
    case "waist_height_ratio":
      return {
        id: key,
        label: "Waist-to-height ratio",
        value: fixed(waistHeightRatio(v), 2),
        unit: null,
        note: "Waist ÷ height",
      };
    case "hypertension":
      return {
        id: key,
        label: "High blood pressure, measured or treated",
        value: yn(hypertension(v)),
        unit: null,
        note: `Systolic ≥ ${FORM_META.hypertension.sbp_min} or diastolic ≥ ${FORM_META.hypertension.dbp_min} mmHg, told of high blood pressure, or on medication`,
      };
    case "non_hdl":
      return {
        id: key,
        label: "Non-HDL cholesterol",
        value: fixed(nonHdl(v), 0),
        unit: "mg/dL",
        note: "Total − HDL cholesterol",
      };
    case "diabetes_duration_years":
      return {
        id: key,
        label: "Years since diagnosis",
        value: fixed(yearsSinceDiagnosis(v), 0),
        unit: "years",
        note: "Age − age at diagnosis",
      };
    case "age_band":
      return {
        id: key,
        label: "Age band",
        value: encounterAgeBand(v),
        unit: null,
        note: "From the age in Patient & demographics",
      };
    case "on_diabetes_medication":
      return {
        id: key,
        label: "Diabetes medication",
        value: yn(medicationSummary(v).on_diabetes_medication),
        unit: null,
        note: "Yes when a drug in the medication list is not “No”",
      };
    default:
      return null;
  }
}

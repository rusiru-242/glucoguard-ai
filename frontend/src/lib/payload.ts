/**
 * Form values (strings, keyed by input id) <-> the combined request body. Field selection and
 * type conversion, plus the fields the form computes instead of asking (configs/form_layout.yaml):
 * the Module C medication summary is computed from the drug list exactly as the training data
 * was (derived.ts). Inputs the form hides (layout.ts isVisible) are not sent. The API validates
 * everything again.
 */
import superCases from "@/generated/super_cases.json";
import type { CombinedInput } from "@/api/types";
import { FORM_META, medicationSummary, medId, type MedicationSummary } from "./derived";
import { ALL_FORM_FIELDS, FIELD_BY_ID, MODULE_B_FIELDS, SECTIONS } from "./fields";
import { codeSystem } from "./icd9";
import { INPUT_OF_FIELD, inputVisible, TOGGLES } from "./layout";

export type FormValues = Record<string, string>;
export const PATIENT_ID = "patient_id";
/** The Hospital encounter step's switch ("Patient is being discharged from hospital"). */
export const ENCOUNTER = "encounter";

export function emptyValues(): FormValues {
  return Object.fromEntries([
    [PATIENT_ID, ""],
    ...TOGGLES.map((t) => [t, ""]),
    ...ALL_FORM_FIELDS.map((f) => [
      f.id,
      f.form === "medication" ? FORM_META.medication_default : "",
    ]),
  ]);
}

export function isProvided(v: string | undefined): boolean {
  return v !== undefined && v.trim() !== "";
}

function convert(id: string, raw: string): unknown {
  const f = FIELD_BY_ID[id];
  const v = raw.trim();
  if (!f) return v;
  switch (f.kind) {
    case "number":
      return Number(v);
    case "integer":
      return Number.parseInt(v, 10);
    case "boolean":
      return v === "true";
    case "coded":
      return /^\d+$/.test(v) ? Number(v) : v;
    default:
      return v;
  }
}

/** A hospital encounter is sent when the step's switch is on. */
export function encounterEntered(values: FormValues): boolean {
  return values[ENCOUNTER] === "true";
}

/** "Medication changed" is necessarily yes when a drug's dose went up or down. */
export function medicationChangeForced(values: FormValues): boolean {
  return medicationSummary(values).n_meds_changed > 0;
}

/**
 * Build the combined request: provided inputs the form shows (Research-view-only inputs only
 * when `research` is on); no encounter section when its switch is off. A diagnosis is sent as
 * diag_N (ICD-9) or diag_N_icd10 (ICD-10).
 */
export function toCombinedInput(values: FormValues, research = false): CombinedInput {
  const body: Record<string, unknown> = {};
  if (isProvided(values[PATIENT_ID])) body.patient_id = values[PATIENT_ID]!.trim();
  for (const { key } of SECTIONS) {
    const section: Record<string, unknown> = {};
    for (const f of ALL_FORM_FIELDS.filter((x) => x.section === key && x.form !== "medication")) {
      const raw = values[f.id];
      if (!isProvided(raw) || !inputVisible(f.id, values, research)) continue;
      if (/^diag_\d$/.test(f.name) && codeSystem(raw!) === "icd10") {
        section[`${f.name}_icd10`] = raw!.trim().toUpperCase();
      } else if (/^diag_\d$/.test(f.name)) {
        section[f.name] = raw!.trim().toUpperCase();
      } else {
        section[f.name] = convert(f.id, raw!);
      }
    }
    if (key === "hospital_encounter") {
      if (encounterEntered(values)) {
        const meds: MedicationSummary = medicationSummary(values);
        Object.assign(section, meds);
        if (meds.n_meds_changed > 0) section.medication_changed = true;
        body[key] = section;
      }
    } else {
      body[key] = section;
    }
  }
  return body as CombinedInput;
}

/** The Module B request for the Research view: the same values, flattened, B fields only. */
export function toModuleBInput(body: CombinedInput): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  const flat: Record<string, unknown> = { patient_id: body.patient_id };
  for (const { key } of SECTIONS) {
    if (key === "hospital_encounter") continue;
    Object.assign(flat, (body as Record<string, unknown>)[key] ?? {});
  }
  for (const name of MODULE_B_FIELDS) if (flat[name] !== undefined) out[name] = flat[name];
  return out;
}

const count = (v: unknown) => (typeof v === "number" && Number.isInteger(v) && v >= 0 ? v : 0);

/**
 * Medication summary (API fields) -> one status per drug. Insulin and metformin are given by
 * name; the remaining counts are placed on the other drugs in list order (Up, then Down, then
 * Steady), which reproduces the same summary and so the same request.
 */
function drugsFromSummary(enc: Record<string, unknown>, values: FormValues): void {
  const named = { insulin: enc.insulin, metformin: enc.metformin };
  const statuses = FORM_META.medication_statuses;
  let used = count(enc.n_meds_used);
  let up = count(enc.n_meds_up);
  let down = count(enc.n_meds_down);
  for (const [drug, s] of Object.entries(named)) {
    if (typeof s !== "string" || !statuses.includes(s)) continue;
    values[medId(drug)] = s;
    if (s !== "No") used -= 1;
    if (s === "Up") up -= 1;
    if (s === "Down") down -= 1;
  }
  if (used < 0 || up < 0 || down < 0 || up + down > used) return; // inconsistent: keep "No"
  const others = FORM_META.medications.filter((d) => !(d in named));
  const fill = [
    ...Array<string>(up).fill("Up"),
    ...Array<string>(down).fill("Down"),
    ...Array<string>(used - up - down).fill("Steady"),
  ];
  fill.forEach((s, i) => {
    if (others[i]) values[medId(others[i])] = s;
  });
}

/**
 * Combined request -> form values (load-example buttons). Fields the form computes are mapped
 * back to what it asks: years since diagnosis -> age at diagnosis; encounter age -> demographics
 * age when that is empty; the medication summary -> the drug list. BMI given without height
 * and weight cannot be shown (the form asks for height and weight).
 */
export function fromCombinedInput(body: Record<string, unknown>): FormValues {
  const values = emptyValues();
  if (typeof body.patient_id === "string") values[PATIENT_ID] = body.patient_id;
  for (const { key } of SECTIONS) {
    const section = (body[key] ?? {}) as Record<string, unknown>;
    for (const [name, v] of Object.entries(section)) {
      const id = INPUT_OF_FIELD[`${key}.${name}`] ?? `${key}.${name}`;
      if (id in values && v !== null && v !== undefined) values[id] = String(v);
    }
  }
  const diabetes = (body.diabetes ?? {}) as Record<string, unknown>;
  const age = (body.demographics as Record<string, unknown> | undefined)?.age_years;
  if (
    !isProvided(values["diabetes.age_at_diagnosis"]) &&
    typeof diabetes.diabetes_duration_years === "number" &&
    typeof age === "number"
  ) {
    values["diabetes.age_at_diagnosis"] = String(
      Math.max(age - diabetes.diabetes_duration_years, 0),
    );
  }
  const enc = body.hospital_encounter as Record<string, unknown> | undefined | null;
  if (enc) {
    values[ENCOUNTER] = "true";
    if (!isProvided(values["demographics.age_years"]) && typeof enc.age_years === "number") {
      values["demographics.age_years"] = String(enc.age_years);
    }
    drugsFromSummary(enc, values);
  }
  return values;
}

/* --------------------------------------------- example patients (demo_data/super_cases.json) */
export interface SuperCase {
  key: string;
  label: string;
  description: string;
  /** form values in form order */
  input: Record<string, string | number | boolean>;
  /** the combined request the form sends for them */
  request: Record<string, unknown>;
  /** the real models' outputs for that request (scripts/build_super_cases.py) */
  expected: Record<string, unknown>;
}
export const SUPER_CASES: SuperCase[] = (superCases as unknown as { cases: SuperCase[] }).cases;

/** Example input -> form values (the step switch is on when an encounter value is given). */
export function fromCaseInput(input: SuperCase["input"]): FormValues {
  const values = emptyValues();
  for (const [id, v] of Object.entries(input)) values[id] = String(v);
  if (Object.keys(input).some((id) => id.startsWith("hospital_encounter."))) {
    values[ENCOUNTER] = "true";
  }
  return values;
}

/** The fictional example patients P1-P5 (Load-example buttons). */
export const EXAMPLES: {
  key: string;
  label: string;
  description: string;
  values: FormValues;
}[] = SUPER_CASES.map((c) => ({
  key: c.key,
  label: `${c.key} ${c.label}`,
  description: c.description,
  values: fromCaseInput(c.input),
}));

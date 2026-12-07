/**
 * Form values (strings, keyed by field id) <-> the combined request body. Field selection and
 * type conversion, plus the fields the form computes instead of asking (configs/form_layout.yaml):
 * the Module C medication summary is computed from the drug list exactly as the training data
 * was (derived.ts). The API validates everything again.
 */
import openapi from "../../openapi.json";
import type { CombinedInput } from "@/api/types";
import {
  FORM_META,
  medicationsEntered,
  medicationSummary,
  medId,
  type MedicationSummary,
} from "./derived";
import { ALL_FORM_FIELDS, FIELD_BY_ID, MODULE_B_FIELDS, SECTIONS, type SectionKey } from "./fields";

export type FormValues = Record<string, string>;
export const PATIENT_ID = "patient_id";

export function emptyValues(): FormValues {
  return Object.fromEntries([
    [PATIENT_ID, ""],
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

/** A hospital encounter is entered when any encounter answer is given (drugs: not "No"). */
export function encounterEntered(values: FormValues): boolean {
  return (
    ALL_FORM_FIELDS.some(
      (f) =>
        f.section === "hospital_encounter" && f.form !== "medication" && isProvided(values[f.id]),
    ) || medicationsEntered(values)
  );
}

/** "Medication changed" is necessarily yes when a drug's dose went up or down. */
export function medicationChangeForced(values: FormValues): boolean {
  return medicationSummary(values).n_meds_changed > 0;
}

/** Build the combined request: only provided fields; no encounter section when it is empty. */
export function toCombinedInput(values: FormValues): CombinedInput {
  const body: Record<string, unknown> = {};
  if (isProvided(values[PATIENT_ID])) body.patient_id = values[PATIENT_ID]!.trim();
  for (const { key } of SECTIONS) {
    const section: Record<string, unknown> = {};
    for (const f of ALL_FORM_FIELDS.filter((x) => x.section === key && x.form !== "medication")) {
      const raw = values[f.id];
      if (isProvided(raw)) section[f.name] = convert(f.id, raw!);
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
      const id = `${key}.${name}`;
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
    if (!isProvided(values["demographics.age_years"]) && typeof enc.age_years === "number") {
      values["demographics.age_years"] = String(enc.age_years);
    }
    drugsFromSummary(enc, values);
  }
  return values;
}

/* ------------------------------------------------------------ examples (from the API docs) */
type OpenApiExamples = Record<string, { summary?: string; value: Record<string, unknown> }>;
const combinedExamples = (
  openapi as unknown as {
    paths: Record<
      string,
      { post: { requestBody: { content: { "application/json": { examples: OpenApiExamples } } } } }
    >;
  }
).paths["/api/v1/predict/combined"]!.post.requestBody.content["application/json"].examples;

const withEncounter = combinedExamples.diagnosed_with_encounter!.value;
const { hospital_encounter: _omit, ...diagnosedOnly } = withEncounter;
void _omit;

/** The fictional request examples published in the API's OpenAPI document. */
export const EXAMPLES: {
  key: string;
  label: string;
  description: string;
  body: Record<string, unknown>;
}[] = [
  {
    key: "undiagnosed",
    label: "Undiagnosed adult",
    description: "Runs Module A (early detection)",
    body: combinedExamples.undiagnosed!.value,
  },
  {
    key: "diagnosed",
    label: "Diagnosed patient",
    description: "Runs Module B (complications)",
    body: { ...diagnosedOnly, patient_id: "demo-diagnosed" },
  },
  {
    key: "discharge",
    label: "Hospital discharge",
    description: "Runs Modules B and C (complications + readmission)",
    body: withEncounter,
  },
];

export const SECTION_TITLES: Record<SectionKey, string> = Object.fromEntries(
  SECTIONS.map((s) => [s.key, s.title]),
) as Record<SectionKey, string>;

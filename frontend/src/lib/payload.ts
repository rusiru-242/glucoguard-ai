/**
 * Form values (strings, keyed by field id) <-> the combined request body. Field selection and
 * type conversion only; the API validates everything again.
 */
import openapi from "../../openapi.json";
import type { CombinedInput } from "@/api/types";
import { ALL_FIELDS, FIELD_BY_ID, MODULE_B_FIELDS, SECTIONS, type SectionKey } from "./fields";

export type FormValues = Record<string, string>;
export const PATIENT_ID = "patient_id";

export function emptyValues(): FormValues {
  return Object.fromEntries([[PATIENT_ID, ""], ...ALL_FIELDS.map((f) => [f.id, ""])]);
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

export function encounterEntered(values: FormValues): boolean {
  return ALL_FIELDS.some((f) => f.section === "hospital_encounter" && isProvided(values[f.id]));
}

/** Build the combined request: only provided fields; no encounter section when it is empty. */
export function toCombinedInput(values: FormValues): CombinedInput {
  const body: Record<string, unknown> = {};
  if (isProvided(values[PATIENT_ID])) body.patient_id = values[PATIENT_ID]!.trim();
  for (const { key } of SECTIONS) {
    const section: Record<string, unknown> = {};
    for (const f of ALL_FIELDS.filter((x) => x.section === key)) {
      const raw = values[f.id];
      if (isProvided(raw)) section[f.name] = convert(f.id, raw!);
    }
    if (key === "hospital_encounter") {
      if (Object.keys(section).length) body[key] = section;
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

/** Combined request -> form values (used by the load-example buttons). */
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

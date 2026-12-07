/**
 * Form fields for the individual assessment, built from generated files only:
 * - openapi.json (backend schema): types, ranges, enums, units, descriptions;
 * - generated/feature_display.json (configs/feature_display.yaml): friendly labels and units;
 * - generated/data_dictionary.json (backend template dictionary): coded values for Module C
 *   and which module needs each field ("used_for").
 * Nothing here predicts anything: it only describes the inputs the API accepts.
 */
import openapi from "../../openapi.json";
import dictionary from "@/generated/data_dictionary.json";
import display from "@/generated/feature_display.json";
import layout from "@/generated/form_layout.json";
import { FORM_META, medId } from "./derived";

export type ModuleCode = "A" | "B" | "C";
/** Sections of the combined request (API structure; the form's steps are in layout.ts). */
export type SectionKey =
  "demographics" | "measurements" | "labs" | "diabetes" | "history" | "hospital_encounter";

export const SECTIONS: { key: SectionKey }[] = [
  { key: "demographics" },
  { key: "measurements" },
  { key: "labs" },
  { key: "diabetes" },
  { key: "history" },
  { key: "hospital_encounter" },
];

export type FieldKind = "number" | "integer" | "boolean" | "enum" | "coded" | "text";

export interface FieldOption {
  value: string;
  label: string;
}

export interface FieldDef {
  /** `${section}.${name}` */
  id: string;
  section: SectionKey;
  name: string;
  label: string;
  unit: string | null;
  kind: FieldKind;
  min: number | null;
  max: number | null;
  options: FieldOption[];
  description: string | null;
  /** modules that read this field, from the API schemas */
  modules: ModuleCode[];
  /** "used_for" text from the backend data dictionary, e.g. "A: core; B: optional" */
  usedFor: string;
  /**
   * Place on the form (configs/form_layout.yaml via form_meta.json): "asked", "research" (asked
   * only with Research view on), "medication" (Module C drug list); "derived" fields are
   * computed, "removed" ones no longer asked (the API still accepts both).
   */
  form: "asked" | "research" | "derived" | "removed" | "unused" | "medication";
}

type Json = Record<string, unknown>;
interface Prop {
  anyOf?: Json[];
  type?: string;
  enum?: string[];
  minimum?: number;
  maximum?: number;
  unit?: string;
  nhanes?: string;
  column?: string;
  description?: string;
  title?: string;
}
interface DisplayFeature {
  name: string;
  kind: string;
  unit?: string;
  values?: Record<string, string>;
}

const schemas = (
  openapi as { components: { schemas: Record<string, { properties: Record<string, Prop> }> } }
).components.schemas;
const features = (display as unknown as { features: Record<string, DisplayFeature> }).features;
const dict = dictionary as unknown as Record<
  string,
  { column: string; used_for: string | null; allowed_values: string | null; type: string }[]
>;

const SCHEMA_OF: Record<ModuleCode, string> = {
  A: "ModuleAInput",
  B: "ModuleBInput",
  C: "ModuleCInput",
};
const SECTION_SCHEMA: Record<SectionKey, string> = {
  demographics: "Demographics",
  measurements: "Measurements",
  labs: "Labs",
  diabetes: "Diabetes",
  history: "History",
  hospital_encounter: "HospitalEncounter",
};

function flat(p: Prop): Prop {
  const out: Prop = { ...p };
  for (const alt of p.anyOf ?? []) {
    const a = alt as Prop;
    if (a.type && a.type !== "null" && !out.type) out.type = a.type;
    if (a.enum && !out.enum) out.enum = a.enum;
    if (a.minimum !== undefined && out.minimum === undefined) out.minimum = a.minimum;
    if (a.maximum !== undefined && out.maximum === undefined) out.maximum = a.maximum;
  }
  return out;
}

function types(p: Prop): string[] {
  return (p.anyOf ?? [p]).map((a) => (a as Prop).type ?? "").filter((t) => t && t !== "null");
}

const PRETTY_UNIT: Record<string, string> = { "kg/m2": "kg/m²" };
const NO_UNIT = new Set(["category", "yes/no", "band", "group", "ID or description", "ratio"]);

/** Parse "1 = Emergency, 2 = Urgent, ..." (descriptions may contain commas). */
function parseCoded(allowed: string): FieldOption[] {
  const out: FieldOption[] = [];
  const re = /(\d+) = (.*?)(?=, \d+ = |$)/g;
  for (const m of allowed.matchAll(re)) out.push({ value: m[1]!, label: `${m[2]} (${m[1]})` });
  return out;
}

function labelFor(name: string, p: Prop): string {
  const key = p.nhanes ?? p.column;
  const f = key ? features[key] : undefined;
  if (f?.name) return f.name;
  if (p.description) return p.description;
  return name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

function optionLabel(p: Prop, value: string): string {
  const key = p.nhanes ?? p.column;
  const phrase = key ? features[key]?.values?.[value] : undefined;
  if (phrase) return phrase.charAt(0).toUpperCase() + phrase.slice(1);
  return value.replace(/_/g, " ");
}

function buildField(section: SectionKey, name: string): FieldDef {
  const encounter = section === "hospital_encounter";
  const modules: ModuleCode[] = (["A", "B", "C"] as const).filter((m) =>
    m === "C" ? encounter : !encounter && name in schemas[SCHEMA_OF[m]]!.properties,
  );
  // ranges and units: the module schema(s) that read the field (identical where shared)
  const src = flat(
    (modules.length ? schemas[SCHEMA_OF[modules[0]!]]!.properties[name] : undefined) ??
      schemas[SECTION_SCHEMA[section]]!.properties[name]!,
  );
  const column = encounter ? `encounter_${name}` : name;
  const row = dict.combined?.find((r) => r.column === column);
  const t = types(schemas[SECTION_SCHEMA[section]]!.properties[name]!);
  let kind: FieldKind = "text";
  let options: FieldOption[] = [];
  if (t.includes("integer") && t.includes("string")) {
    kind = "coded";
    options = parseCoded(row?.allowed_values ?? "");
  } else if (src.enum) {
    kind = "enum";
    options = src.enum.map((v) => ({ value: v, label: optionLabel(src, v) }));
  } else if (t.includes("boolean")) kind = "boolean";
  else if (t.includes("integer")) kind = "integer";
  else if (t.includes("number")) kind = "number";
  else if (row?.allowed_values) {
    kind = "enum";
    options = row.allowed_values.split(", ").map((v) => ({ value: v, label: optionLabel(src, v) }));
  }
  const key = src.nhanes ?? src.column;
  const displayUnit = key ? features[key]?.unit : undefined;
  const rawUnit = src.unit && !NO_UNIT.has(src.unit) ? (PRETTY_UNIT[src.unit] ?? src.unit) : null;
  return {
    id: `${section}.${name}`,
    section,
    name,
    label: labelFor(name, src),
    unit: kind === "number" || kind === "integer" ? displayUnit || rawUnit : null,
    kind,
    min: src.minimum ?? null,
    max: src.maximum ?? null,
    options,
    description: src.description ?? null,
    modules,
    usedFor: row?.used_for ?? "",
    form: FORM_META.form[`${section}.${name}`] ?? "asked",
  };
}

const capitalise = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** One No / Steady / Up / Down choice per Module C diabetes drug (not an API field). */
function medicationField(drug: string): FieldDef {
  return {
    id: medId(drug),
    section: "hospital_encounter",
    name: `med_${drug}`,
    label: capitalise(drug),
    unit: null,
    kind: "enum",
    min: null,
    max: null,
    options: FORM_META.medication_statuses.map((s) => ({ value: s, label: s })),
    description: null,
    modules: ["C"],
    usedFor: "C: optional",
    form: "medication",
  };
}

/** API fields per section, in API order (every field the API accepts). patient_id is separate. */
export const FIELDS: Record<SectionKey, FieldDef[]> = Object.fromEntries(
  SECTIONS.map(({ key }) => [
    key,
    Object.keys(schemas[SECTION_SCHEMA[key]]!.properties)
      .filter((n) => n !== "patient_id")
      .map((n) => buildField(key, n)),
  ]),
) as Record<SectionKey, FieldDef[]>;

export const ALL_FIELDS: FieldDef[] = SECTIONS.flatMap(({ key }) => FIELDS[key]);

export const MEDICATION_FIELDS: FieldDef[] = FORM_META.medications.map(medicationField);

export const FIELD_BY_ID: Record<string, FieldDef> = Object.fromEntries(
  [...ALL_FIELDS, ...MEDICATION_FIELDS].map((f) => [f.id, f]),
);

const LAYOUT = layout as unknown as {
  input_order: string[];
  removed: Record<string, string>;
  steps: { groups: { items: { id: string; fields: string[] }[] }[] }[];
};
/** Every input the form asks, in form order (configs/form_layout.yaml); patient_id apart. */
export const ALL_FORM_FIELDS: FieldDef[] = LAYOUT.input_order
  .filter((id) => id !== "patient_id")
  .map((id) => FIELD_BY_ID[id]!);

/** Field names of the Module B request (used only for the Research view call). */
export const MODULE_B_FIELDS: string[] = Object.keys(schemas.ModuleBInput!.properties);

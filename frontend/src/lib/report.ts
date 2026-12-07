/**
 * The printable patient report, built only from what is already in memory: the form values the
 * report was made from (the request, read back with fromCombinedInput) and the API response.
 * Nothing here calls the API or predicts anything; it arranges and labels.
 *
 * - glanceRows: one row per model for the "At a glance" table (statuses, categories and
 *   probabilities straight from the response);
 * - completeness / notProvided: per module, which of its inputs (configs/form_layout.yaml items
 *   whose fields the module's served models read, form_meta.json "roles") were provided;
 * - newReportId / pdfFileName / generatedText: header and file-name helpers.
 */
import type { CombinedResult, Status } from "@/api/types";
import { FORM_META } from "./derived";
import { ALL_FIELDS, FIELD_BY_ID } from "./fields";
import { isVisible, ITEMS, type LayoutItem } from "./layout";
import { COMPLICATION_TITLE, modelIdFromVersion, outcomeText } from "./models";

export type ModuleCode = "A" | "B" | "C";

export const MODULE_TITLE: Record<ModuleCode, string> = {
  A: "Early detection",
  B: "Complication risk",
  C: "30-day readmission",
};

/* ------------------------------------------------------------------------ report header */
const ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"; // no 0 / O / 1 / I

/** A random report reference made in the browser ("GG-7KQ4-M2XD"); not stored anywhere. */
export function newReportId(): string {
  const bytes = new Uint8Array(8);
  crypto.getRandomValues(bytes);
  const chars = [...bytes].map((b) => ID_ALPHABET[b % ID_ALPHABET.length]).join("");
  return `GG-${chars.slice(0, 4)}-${chars.slice(4)}`;
}

const pad = (n: number) => String(n).padStart(2, "0");
const localDate = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

/** "2026-12-07 14:03 (Asia/Colombo, GMT+5:30)": local time and its time zone. */
export function generatedText(d: Date): string {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const offset =
    new Intl.DateTimeFormat("en-GB", { timeZoneName: "shortOffset" })
      .formatToParts(d)
      .find((p) => p.type === "timeZoneName")?.value ?? "";
  const where = [zone, offset].filter(Boolean).join(", ");
  return `${localDate(d)} ${pad(d.getHours())}:${pad(d.getMinutes())}${where ? ` (${where})` : ""}`;
}

/** Suggested PDF name (the print dialog uses the document title): no path or odd characters. */
export function pdfFileName(patientId: string | null | undefined, d: Date): string {
  const id = (patientId ?? "")
    .trim()
    .replace(/[^A-Za-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return `GlucoGuard_Report_${id || "NoID"}_${localDate(d)}`;
}

/* ------------------------------------------------------------------- inputs per module */
type Values = Record<string, string | undefined>;

const roleOf = (field: string, m: ModuleCode): string | undefined => FORM_META.roles[field]?.[m];

/**
 * A role that makes a field an input of the module's report models: every role from the field
 * audit except eligibility questions, and except research-only ("optional") inputs unless
 * Research view is on.
 */
function counts(role: string | undefined, research: boolean): boolean {
  if (!role || role === "eligibility") return false;
  return research || role !== "optional";
}

/** The role the item has for the module (the strongest of its fields), or null. */
function itemRole(it: LayoutItem, m: ModuleCode, research: boolean): string | null {
  // the drug list is a Module C input summarised into several features
  if (it.kind === "medications") return m === "C" ? "drug list" : null;
  const roles = it.fields.map((f) => roleOf(f, m)).filter((r) => counts(r, research));
  return roles.find((r) => r!.startsWith("core")) ?? roles[0] ?? null;
}

export interface ModuleInput {
  item: LayoutItem;
  label: string;
  role: string;
  provided: boolean;
}

function itemLabel(it: LayoutItem): string {
  if (it.kind === "medications") return "Individual diabetes drugs";
  return FIELD_BY_ID[it.id]?.label ?? it.id;
}

/** The module's inputs on the form as it was filled in (hidden ones are not counted). */
export function moduleInputs(m: ModuleCode, values: Values, research: boolean): ModuleInput[] {
  return ITEMS.filter((it) => ["field", "diagnosis", "medications"].includes(it.kind))
    .filter((it) => isVisible(it, values, research))
    .flatMap((it) => {
      const role = itemRole(it, m, research);
      if (!role) return [];
      // the drug list always sends a status per drug ("No" by default)
      const provided = it.kind === "medications" || (values[it.id] ?? "").trim() !== "";
      return [{ item: it, label: itemLabel(it), role, provided }];
    });
}

export interface Completeness {
  module: ModuleCode;
  provided: number;
  total: number;
}

export function completeness(m: ModuleCode, values: Values, research: boolean): Completeness {
  const inputs = moduleInputs(m, values, research);
  return { module: m, provided: inputs.filter((i) => i.provided).length, total: inputs.length };
}

/** "core for kidney, eye, neuropathy" -> "needed for kidney, eye and neuropathy". */
function roleNote(role: string): string | null {
  const m = /^core for (.*)$/.exec(role);
  if (!m) return null;
  const parts = m[1]!.split(", ");
  const list = parts.length > 1 ? `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}` : parts[0];
  return `needed for ${list}`;
}

export interface NotProvided {
  label: string;
  note: string | null;
}

/** Inputs of the module that were left empty (the model filled them in from its training data). */
export function notProvided(m: ModuleCode, values: Values, research: boolean): NotProvided[] {
  return moduleInputs(m, values, research)
    .filter((i) => !i.provided)
    .map((i) => ({ label: i.label, note: roleNote(i.role) }));
}

/* ---------------------------------------------------------------------- reasons, labels */
const LABEL_OF_NAME: Record<string, string> = Object.fromEntries(
  [...ALL_FIELDS]
    .reverse() // demographics etc. win over the encounter's copies of age / sex / race
    .map((f) => [f.name, f.label]),
);
const ENCOUNTER_LABEL: Record<string, string> = Object.fromEntries(
  ALL_FIELDS.filter((f) => f.section === "hospital_encounter").map((f) => [f.name, f.label]),
);

/**
 * An API reason in words: "missing core field: diag_1" -> "Missing required input: Primary
 * diagnosis". Other reasons are the predictors' own sentences.
 */
export function reasonText(reason: string, module?: ModuleCode): string {
  const m = /^missing core field: (.*)$/.exec(reason);
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
  if (!m) return cap(reason);
  const names = module === "C" ? { ...LABEL_OF_NAME, ...ENCOUNTER_LABEL } : LABEL_OF_NAME;
  const text = m[1]!.replace(/[a-z][a-z0-9_]*/gi, (w) => names[w] ?? w);
  return `Missing required input: ${text}`;
}

/* ------------------------------------------------------------------------- at a glance */
export interface GlanceRow {
  key: string;
  module: ModuleCode;
  title: string;
  /** model id for the population baseline (/models validation prevalence) */
  modelId: string;
  status: Status;
  /** risk category, or the lab-test prompt's yes / no */
  category: string | null;
  /** the lab-test prompt row shows a flag, not a risk category */
  flag?: boolean | null;
  probability: number | null;
  meaning: string;
  reasons: string[];
}

export const COMPLICATIONS = ["kidney", "cardiovascular", "eye", "neuropathy"] as const;
const COMPLICATION_MODEL: Record<string, string> = {
  kidney: "module_b.kidney_reduced",
  cardiovascular: "module_b.cardiovascular",
  eye: "module_b.eye",
  neuropathy: "module_b.neuropathy",
};

/** One row per model of the standard report, in the order A, A lab-test prompt, B x4, C. */
export function glanceRows(result: CombinedResult): GlanceRow[] {
  const { early_detection: a, complications: b, readmission: c } = result.modules;
  const ok = (s: Status) => s === "ok";
  const rows: GlanceRow[] = [
    {
      key: "a_elevated",
      module: "A",
      title: "Elevated risk (HbA1c ≥ 5.7%)",
      modelId: modelIdFromVersion(a.model_version) ?? "module_a.elevated_risk",
      status: a.status,
      category: ok(a.status) ? a.risk_category : null,
      probability: ok(a.status) ? a.probability : null,
      meaning: `Estimated chance of ${outcomeText("elevated_risk")}.`,
      reasons: a.reasons.map((r) => reasonText(r, "A")),
    },
    {
      key: "a_lab_test",
      module: "A",
      title: "Lab-test prompt (HbA1c ≥ 6.5%)",
      modelId: modelIdFromVersion(a.secondary_model_version) ?? "module_a.undiagnosed_diabetes",
      status: a.status,
      category: ok(a.status) ? (a.recommend_lab_test ? "Prompt shown" : "No prompt") : null,
      flag: ok(a.status) ? a.recommend_lab_test : null,
      probability: ok(a.status) ? a.undiagnosed_diabetes_probability : null,
      meaning: a.recommend_lab_test
        ? `${a.recommend_lab_test_text ?? "Lab test prompt"}: a prompt to test, not a diabetes prediction.`
        : `Estimated chance of ${outcomeText("undiagnosed_diabetes")}; below the prompt threshold.`,
      reasons: a.reasons.map((r) => reasonText(r, "A")),
    },
  ];
  for (const name of COMPLICATIONS) {
    const comp = b.complications?.[name];
    const status = ok(b.status) && comp ? comp.status : b.status;
    const reasons = ok(b.status) && comp ? comp.reasons : b.reasons;
    rows.push({
      key: `b_${name}`,
      module: "B",
      title: COMPLICATION_TITLE[name] ?? name,
      modelId: modelIdFromVersion(comp?.model_version) ?? COMPLICATION_MODEL[name]!,
      status,
      category: ok(status) && comp ? comp.risk_category : null,
      probability: ok(status) && comp ? comp.probability : null,
      meaning: `Estimated chance of ${outcomeText(comp?.label ?? name)} (an association, not a forecast).`,
      reasons: reasons.map((r) => reasonText(r, "B")),
    });
  }
  rows.push({
    key: "c_readmission",
    module: "C",
    title: "30-day readmission",
    modelId:
      modelIdFromVersion("model_version" in c ? c.model_version : null) ?? "module_c.readmit_30d",
    status: c.status,
    category: ok(c.status) ? c.risk_category : null,
    probability: ok(c.status) ? c.probability : null,
    meaning: `Estimated chance of ${outcomeText("readmit_30d")}.`,
    reasons: c.reasons.map((r) => reasonText(r, "C")),
  });
  return rows;
}

/** Validation-sample prevalence of a model's outcome (/models), the "population baseline". */
export function baselineOf(
  models: { id: string; validation?: unknown }[] | undefined,
  id: string,
): number | null {
  const v = models?.find((m) => m.id === id)?.validation as Record<string, unknown> | undefined;
  return typeof v?.prevalence === "number" ? v.prevalence : null;
}

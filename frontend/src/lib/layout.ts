/**
 * The assessment form layout (configs/form_layout.yaml, exported to generated/form_layout.json):
 * steps, sub-sections and items in the one order every list of patient inputs uses: the form,
 * its Review step and the report's "Information provided" page (providedRows below), and the
 * example patients (generated/super_cases.json). layout.test.ts checks them against it.
 */
import layout from "@/generated/form_layout.json";
import { autoRow, FORM_META, medId } from "./derived";
import { FIELD_BY_ID, type FieldDef } from "./fields";
import { describeCode } from "./icd9";

export type ItemKind = "patient_id" | "field" | "auto" | "diagnosis" | "medications";

export interface LayoutItem {
  step: string;
  group: string;
  kind: ItemKind;
  /** form value id (diagnosis: "hospital_encounter.diag_N"; auto: the derived key) */
  id: string;
  /** combined-request fields it fills (diagnosis: diag_N and diag_N_icd10) */
  fields: string[];
  required: boolean;
  research: boolean;
  show_if: { field: string; equals: string | boolean } | null;
  /** the step's switch: shown and sent only when it is on */
  toggle: string | null;
  slot: number | null;
}
export interface LayoutGroup {
  key: string;
  title: string | null;
  items: LayoutItem[];
}
export interface LayoutStep {
  key: string;
  title: string;
  description: string;
  toggle: { key: string; label: string } | null;
  groups: LayoutGroup[];
}

const L = layout as unknown as {
  steps: LayoutStep[];
  input_order: string[];
  removed: Record<string, string>;
};
export const STEPS: LayoutStep[] = L.steps;
/** Form value ids of every input in form order (drug list expanded to its drugs). */
export const INPUT_ORDER: string[] = L.input_order;
export const REMOVED: Record<string, string> = L.removed;
export const ITEMS: LayoutItem[] = STEPS.flatMap((s) => s.groups.flatMap((g) => g.items));
/** The step switches' value keys (e.g. "encounter"); "true" when on. */
export const TOGGLES: string[] = STEPS.flatMap((s) => (s.toggle ? [s.toggle.key] : []));

const MEDS_ITEM = ITEMS.find((i) => i.kind === "medications");
/** Input id -> its layout item (each drug -> the medication list). */
export const ITEM_OF: Record<string, LayoutItem> = Object.fromEntries(
  INPUT_ORDER.map((id) => [
    id,
    ITEMS.find((i) => i.id === id && i.kind !== "auto") ?? (MEDS_ITEM as LayoutItem),
  ]),
);
/** Combined-request field -> the input that fills it (diag_1_icd10 -> diag_1). */
export const INPUT_OF_FIELD: Record<string, string> = Object.fromEntries(
  ITEMS.flatMap((i) => i.fields.map((f) => [f, i.id])),
);
export const STEP_OF_INPUT: Record<string, string> = Object.fromEntries(
  INPUT_ORDER.map((id) => [id, ITEM_OF[id]!.step]),
);

type Values = Record<string, string | undefined>;

/** Shown on the form, and therefore sent: Research view, the step switch and show_if. */
export function isVisible(item: LayoutItem, values: Values, research: boolean): boolean {
  if (item.research && !research) return false;
  if (item.toggle && values[item.toggle] !== "true") return false;
  if (item.show_if) return values[item.show_if.field] === String(item.show_if.equals);
  return true;
}

export const inputVisible = (id: string, values: Values, research: boolean) =>
  ITEM_OF[id] ? isVisible(ITEM_OF[id], values, research) : true;

/** The values the API receives: hidden inputs are blanked (drugs back to "No"). */
export function sentValues(values: Values, research: boolean): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(values)) out[k] = v ?? "";
  for (const id of INPUT_ORDER) {
    if (inputVisible(id, values, research)) continue;
    out[id] = FIELD_BY_ID[id]?.form === "medication" ? FORM_META.medication_default : "";
  }
  return out;
}

/* --------------------------------------------------- "what was entered", in form order */
export interface ProvidedRow {
  id: string;
  label: string;
  value: string;
  /** computed from other answers (read-only on the form) */
  computed?: boolean;
}
export interface ProvidedGroup {
  title: string | null;
  rows: ProvidedRow[];
}
export interface ProvidedStep {
  key: string;
  title: string;
  groups: ProvidedGroup[];
}

export function displayValue(f: FieldDef, raw: string): string {
  const shown =
    f.kind === "boolean"
      ? raw === "true"
        ? "Yes"
        : "No"
      : (f.options.find((o) => o.value === raw)?.label ?? raw);
  return f.unit ? `${shown} ${f.unit}` : shown;
}

const has = (v: string | undefined): v is string => v !== undefined && v.trim() !== "";

/**
 * Every provided input and computed value, step by step in form order (Review step and the
 * report's "Information provided" page). Hidden inputs are left out, as they are not sent.
 */
export function providedRows(values: Values, research: boolean): ProvidedStep[] {
  return STEPS.filter((s) => !s.toggle || values[s.toggle.key] === "true").map((s) => ({
    key: s.key,
    title: s.title,
    groups: s.groups
      .map((g) => ({
        title: g.title,
        rows: g.items
          .filter((it) => isVisible(it, values, research))
          .flatMap((it): ProvidedRow[] => {
            switch (it.kind) {
              case "patient_id":
                return has(values[it.id])
                  ? [{ id: it.id, label: "Patient ID", value: values[it.id]!.trim() }]
                  : [];
              case "auto": {
                const r = autoRow(it.id, values);
                return r && r.value !== null
                  ? [{ id: `auto.${it.id}`, label: r.label, value: r.value, computed: true }]
                  : [];
              }
              case "diagnosis": {
                const raw = values[it.id];
                const f = FIELD_BY_ID[it.id]!;
                return has(raw)
                  ? [{ id: it.id, label: f.label, value: describeCode(raw) ?? raw.trim() }]
                  : [];
              }
              case "medications":
                return FORM_META.medications
                  .filter((d) => (values[medId(d)] || FORM_META.medication_default) !== "No")
                  .map((d) => ({
                    id: medId(d),
                    label: FIELD_BY_ID[medId(d)]!.label,
                    value: values[medId(d)]!,
                  }));
              default: {
                const raw = values[it.id];
                const f = FIELD_BY_ID[it.id]!;
                return has(raw) ? [{ id: it.id, label: f.label, value: displayValue(f, raw) }] : [];
              }
            }
          }),
      }))
      .filter((g) => g.rows.length > 0),
  }));
}

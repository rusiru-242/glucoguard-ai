/**
 * Which inputs are required right now (configs/required_fields.yaml, exported to
 * generated/required_fields.json by scripts/export_frontend_meta.py).
 *
 * - The questions that decide which modules run are always required (pregnancy only while
 *   Module A could apply).
 * - Every input of a module that will run is required: every feature of its served models,
 *   derived features through their source inputs (BMI -> height + weight).
 * - Research-only models (full kidney model, cardiovascular survival) add their inputs only
 *   with Research view on.
 * - A hidden input is never required (it is not sent), and the predictors' skip rules apply:
 *   "drinks per day" is not needed after "no alcohol in the past year", "on blood-pressure
 *   medication" not after "never told of high blood pressure".
 * - The drug list is not listed: every drug defaults to "No", which counts as an answer.
 */
import data from "@/generated/required_fields.json";
import { FIELD_BY_ID, type ModuleCode } from "./fields";
import { INPUT_ORDER, inputVisible, sentValues } from "./layout";

type Values = Record<string, string | undefined>;
interface Skip {
  field: string;
  equals: boolean;
}
interface Input {
  id: string;
  models: string[];
  skip_if: Skip | null;
}
const D = data as unknown as {
  modules: Record<ModuleCode, { title: string; runs_when: string; inputs: Input[] }>;
  research: Record<string, { models: string[]; inputs: Input[] }>;
  routing: { field: string; skip_if?: Skip | null }[];
};

export const MODULE_REQUIRED = D.modules;
export const RESEARCH_REQUIRED = D.research;
export const ROUTING_REQUIRED = D.routing;

/** "routing" = decides which modules run */
export type RequiredFor = ModuleCode | "routing";

export interface RequiredField {
  id: string;
  label: string;
  /** what needs it: "routing" and / or the modules that will run */
  for: RequiredFor[];
  /** the models that read it (Module B: the complications) */
  models: string[];
}

const provided = (v: string | undefined) => v !== undefined && v.trim() !== "";
const skipped = (skip: Skip | null | undefined, sent: Record<string, string>) =>
  !!skip && sent[skip.field] === String(skip.equals);
const ORDER = Object.fromEntries(INPUT_ORDER.map((id, i) => [id, i]));

/**
 * Inputs required now, in form order. `runs`: the modules that will run (routing.ts
 * previewModules); `shown`: the form values (hidden inputs are judged as not sent).
 */
export function requiredFields(
  shown: Values,
  research: boolean,
  runs: Record<ModuleCode, boolean>,
): RequiredField[] {
  const sent = sentValues(shown, research);
  const out = new Map<string, RequiredField>();
  const add = (id: string, by: RequiredFor, models: string[], skip?: Skip | null) => {
    if (!inputVisible(id, shown, research) || skipped(skip, sent)) return;
    const e = out.get(id) ?? { id, label: FIELD_BY_ID[id]?.label ?? id, for: [], models: [] };
    if (!e.for.includes(by)) e.for.push(by);
    for (const m of models) if (!e.models.includes(m)) e.models.push(m);
    out.set(id, e);
  };
  for (const r of ROUTING_REQUIRED) add(r.field, "routing", [], r.skip_if);
  for (const m of ["A", "B", "C"] as ModuleCode[]) {
    if (!runs[m]) continue;
    for (const i of MODULE_REQUIRED[m].inputs) add(i.id, m, i.models, i.skip_if);
    const extra = RESEARCH_REQUIRED[m];
    if (extra && research) for (const i of extra.inputs) add(i.id, m, i.models, i.skip_if);
  }
  return [...out.values()].sort((a, b) => (ORDER[a.id] ?? 0) - (ORDER[b.id] ?? 0));
}

/** The required inputs that are still empty. */
export function missingRequired(
  shown: Values,
  research: boolean,
  runs: Record<ModuleCode, boolean>,
): RequiredField[] {
  const sent = sentValues(shown, research);
  return requiredFields(shown, research, runs).filter((f) => !provided(sent[f.id]));
}

/** Modules (any state) whose models read an input: "Used by A, B" hints next to the label. */
export function usedBy(id: string): ModuleCode[] {
  return (["A", "B", "C"] as ModuleCode[]).filter(
    (m) =>
      MODULE_REQUIRED[m].inputs.some((i) => i.id === id) ||
      (RESEARCH_REQUIRED[m]?.inputs ?? []).some((i) => i.id === id),
  );
}

export const isRouting = (id: string) => ROUTING_REQUIRED.some((r) => r.field === id);

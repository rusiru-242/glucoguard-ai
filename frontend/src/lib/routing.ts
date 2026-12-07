/**
 * Live preview of which modules will run, mirroring the routing documented in
 * documentation/api/combined.md and the predictors' eligibility rules, and of the required
 * inputs each still lacks (required.ts). It is a preview only: the API's response is what the
 * report shows.
 */
import type { ModuleCode } from "./fields";
import { sentValues } from "./layout";
import { encounterEntered, isProvided, type FormValues } from "./payload";
import { missingRequired, type RequiredField } from "./required";

export interface ModulePreview {
  module: ModuleCode;
  title: string;
  willRun: boolean;
  reason: string;
  /** required inputs still empty (configs/required_fields.yaml); Module B: per complication */
  missing: { label: string; scope: string[]; ids: string[] }[];
}

const yes = (v: string | undefined) => v === "true";

/** Which modules will run (the same rules as the API's routing and the predictors). */
export function moduleRuns(shown: FormValues, research = false): Record<ModuleCode, boolean> {
  return Object.fromEntries(
    previewModules(shown, research).map((p) => [p.module, p.willRun]),
  ) as Record<ModuleCode, boolean>;
}

const asMissing = (f: RequiredField, module: ModuleCode) => ({
  label: f.label,
  scope: module === "B" ? f.models : [],
  ids: [f.id],
});

/** Judged on what the API will receive: inputs the form hides are not sent. */
export function previewModules(shown: FormValues, research = false): ModulePreview[] {
  const values = sentValues(shown, research);
  const diagnosed = yes(values["diabetes.diagnosed_diabetes"]);
  const onMeds =
    yes(values["diabetes.taking_insulin"]) || yes(values["diabetes.taking_diabetes_pills"]);
  const age = Number(values["demographics.age_years"]);
  const under20 = isProvided(values["demographics.age_years"]) && age < 20;
  const pregnant = yes(values["demographics.pregnant"]);
  const encounter = encounterEntered(values);

  let aReason = "Not diagnosed with diabetes: early-detection screening applies.";
  let aRuns = true;
  if (diagnosed) [aRuns, aReason] = [false, "Diagnosed with diabetes: screening does not apply."];
  else if (onMeds)
    [aRuns, aReason] = [false, "Taking diabetes medication: screening does not apply."];
  else if (under20)
    [aRuns, aReason] = [false, "Under 20: screening covers adults aged 20 and over."];
  else if (pregnant) [aRuns, aReason] = [false, "Pregnant: screening does not apply."];

  const bRuns = diagnosed && !under20;
  const runs = { A: aRuns, B: bRuns, C: encounter };
  const gaps = missingRequired(shown, research, runs);
  const missingFor = (m: ModuleCode) =>
    runs[m] ? gaps.filter((f) => f.for.includes(m)).map((f) => asMissing(f, m)) : [];
  return [
    {
      module: "A",
      title: "Early detection",
      willRun: aRuns,
      reason: aReason,
      missing: missingFor("A"),
    },
    {
      module: "B",
      title: "Complication risk",
      willRun: bRuns,
      reason: bRuns
        ? "Diagnosed with diabetes: complication models apply."
        : diagnosed
          ? "Under 20: complication models cover adults."
          : "Only for people diagnosed with diabetes.",
      missing: missingFor("B"),
    },
    {
      module: "C",
      title: "30-day readmission",
      willRun: encounter,
      reason: encounter
        ? "A hospital encounter was entered."
        : "Runs only when hospital encounter details are entered.",
      missing: missingFor("C"),
    },
  ];
}

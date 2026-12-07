/**
 * Live preview of which modules will run, mirroring the routing documented in
 * documentation/api/combined.md and the predictors' eligibility rules. It is a preview only:
 * the API's response is what the report shows.
 */
import { FIELD_BY_ID, REQUIREMENTS, type ModuleCode } from "./fields";
import { sentValues } from "./layout";
import { encounterEntered, isProvided, type FormValues } from "./payload";

export interface ModulePreview {
  module: ModuleCode;
  title: string;
  willRun: boolean;
  reason: string;
  /** requirement descriptions not satisfied -> insufficient_data (Module B: per complication) */
  missing: { label: string; scope: string[]; ids: string[] }[];
}

const yes = (v: string | undefined) => v === "true";

function unmet(values: FormValues, module: ModuleCode) {
  return REQUIREMENTS.filter((r) => r.module === module).filter(
    (r) => !r.alternatives.some((alt) => alt.every((id) => isProvided(values[id]))),
  );
}

function missingFor(values: FormValues, module: ModuleCode) {
  return unmet(values, module).map((r) => ({
    scope: r.scope,
    ids: r.alternatives.flat(),
    label: r.alternatives
      .map((alt) => alt.map((id) => FIELD_BY_ID[id]?.label ?? id).join(" + "))
      .join(" or "),
  }));
}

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
  return [
    {
      module: "A",
      title: "Early detection",
      willRun: aRuns,
      reason: aReason,
      missing: aRuns ? missingFor(values, "A") : [],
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
      missing: bRuns ? missingFor(values, "B") : [],
    },
    {
      module: "C",
      title: "30-day readmission",
      willRun: encounter,
      reason: encounter
        ? "A hospital encounter was entered."
        : "Runs only when hospital encounter details are entered.",
      missing: encounter ? missingFor(values, "C") : [],
    },
  ];
}

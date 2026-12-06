import display from "@/generated/feature_display.json";

const outcomes = (display as unknown as { outcomes: Record<string, string> }).outcomes;

/** "of an HbA1c of 5.7% or higher" -> "an HbA1c of 5.7% or higher". */
export function outcomeText(label: string): string {
  return (outcomes[label] ?? label).replace(/^of /, "");
}

/** "module_b-kidney_reduced-logistic_regression-bb00641fc1" -> "module_b.kidney_reduced". */
export function modelIdFromVersion(version: string | null | undefined): string | null {
  if (!version) return null;
  const [mod, name] = version.split("-");
  return mod && name ? `${mod}.${name}` : null;
}

export const COMPLICATION_TITLE: Record<string, string> = {
  kidney: "Kidney disease",
  cardiovascular: "Cardiovascular disease",
  eye: "Eye (retinopathy)",
  neuropathy: "Nerve damage (neuropathy)",
  kidney_full: "Kidney disease — full model (research)",
};

const MODEL_TITLE: Record<string, string> = {
  "module_a.elevated_risk": "A · Elevated risk (HbA1c ≥ 5.7%)",
  "module_a.undiagnosed_diabetes": "A · Lab-test prompt (HbA1c ≥ 6.5%)",
  "module_b.kidney_reduced": "B · Kidney (primary)",
  "module_b.kidney": "B · Kidney, full (research)",
  "module_b.cardiovascular": "B · Cardiovascular",
  "module_b.eye": "B · Eye",
  "module_b.neuropathy": "B · Neuropathy",
  "module_b.cardiovascular_survival": "B · CV mortality (exploratory)",
  "module_c.readmit_30d": "C · 30-day readmission",
};
export const modelTitle = (id: string) => MODEL_TITLE[id] ?? id;

export const GROUP_LABEL: Record<string, string> = {
  nh_white: "Non-Hispanic White",
  nh_black: "Non-Hispanic Black",
  nh_asian: "Non-Hispanic Asian",
  mexican_american: "Mexican American",
  other_hispanic: "Other Hispanic",
  other_multi: "Other / multiracial",
  AfricanAmerican: "African American",
};
export const VARIABLE_LABEL: Record<string, string> = {
  RIAGENDR: "Sex",
  RIDRETH3: "Race/ethnicity",
  RIDRETH1: "Race/ethnicity",
  age_group: "Age group",
  bp_method: "BP method",
  race: "Race",
  gender: "Gender",
  age_band: "Age band",
  admission_type: "Admission type",
};

/** "race=nh_black" -> "Race/ethnicity: Non-Hispanic Black". */
export function subgroupLabel(flag: string): string {
  const [v = "", g = ""] = flag.split("=");
  return `${VARIABLE_LABEL[v] ?? v.replace(/_/g, " ")}: ${GROUP_LABEL[g] ?? g.replace(/_/g, " ")}`;
}

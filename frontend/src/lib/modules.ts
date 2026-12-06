/** Static descriptions of the three modules (wording only; no numbers). */
export const MODULE_INFO = [
  {
    code: "A",
    step: "Detect",
    title: "Early detection",
    who: "Adults aged 20+ without diagnosed diabetes who take no diabetes medication.",
    what: "Screening estimate of an HbA1c of 5.7% or higher, and a prompt to consider an HbA1c or fasting glucose test.",
    data: "NHANES 2011–2018 (training), 2021–2023 cycle held out for testing.",
  },
  {
    code: "B",
    step: "Protect",
    title: "Complication risk",
    who: "Adults with diagnosed diabetes.",
    what: "How strongly a profile is associated with kidney, cardiovascular, eye and nerve (neuropathy) complication indicators.",
    data: "NHANES cross-sectional data: associations at the survey visit, not forecasts.",
  },
  {
    code: "C",
    step: "Predict",
    title: "30-day readmission",
    who: "Hospitalised patients with diabetes, at discharge.",
    what: "Estimated chance of readmission within 30 days, in three tiers (Lower / Average / High).",
    data: "UCI Diabetes 130-US hospitals (1999–2008, ICD-9 era).",
  },
] as const;

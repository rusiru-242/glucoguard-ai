/**
 * Types for API payloads the OpenAPI schema leaves open (`extra="allow"` / file responses).
 * They mirror documentation/api/explanation_schema.md, the predictors' outputs and the
 * Phase 07 dashboard JSON (reports/evaluation/dashboard/*.json). Generated types are in
 * ./schema.d.ts (`npm run gen:api`).
 */
import type { components } from "./schema";

export type Schemas = components["schemas"];
export type CombinedInput = Schemas["CombinedInput"];
export type ModelInfo = Schemas["ModelInfo"];
export type ModelList = Schemas["ModelList"];
export type Ready = Schemas["Ready"];
export type Limits = Schemas["Limits"];
export type Job = Schemas["Job"];
export type JobAccepted = Schemas["JobAccepted"];
export type JobSummary = Schemas["JobSummary"];

export type Status = "ok" | "not_applicable" | "insufficient_data" | "invalid";
export type Direction = "higher" | "lower";

/* ---------------------------------------------------------------- explanations (schema 1.1) */
export interface ExplanationMember {
  feature: string;
  name: string;
  value: number | string | null;
  value_display: string;
}
export interface ExplanationItem {
  kind: "feature" | "group";
  feature: string;
  name: string;
  value: number | string | null;
  value_display: string;
  unit: string | null;
  phrase: string;
  direction: Direction;
  share: number;
  /** SHAP value on the model's explained scale. Never displayed (see explanation_schema.md). */
  contribution: number;
  members: ExplanationMember[];
}
export interface NotProvided {
  features: string[];
  direction: Direction | "none";
  share: number;
  contribution: number;
}
export interface WaterfallStep {
  feature: string | null;
  name: string;
  value_display: string | null;
  direction: Direction;
  share: number;
  contribution: number;
}
export interface Explanation {
  schema_version: string;
  model_id: string;
  model_version: string;
  method: string;
  explained_output: "log_odds" | "probability";
  probability: number;
  top_increasing: ExplanationItem[];
  top_decreasing: ExplanationItem[];
  not_provided: NotProvided;
  text: string;
  waterfall: { steps: WaterfallStep[]; output_space: string };
  notes: string[];
}

/* ---------------------------------------------------------------- module outputs */
export interface FieldError {
  loc: (string | number)[];
  msg: string;
  type: string;
}
interface Base {
  status: Status;
  reasons: string[];
  notes?: string[];
  missing_optional_fields?: string[];
  disclaimer?: string;
  field_errors?: FieldError[];
}
export interface EarlyDetection extends Base {
  probability: number | null;
  risk_category: string | null;
  threshold: number | null;
  model_version: string | null;
  recommend_lab_test: boolean | null;
  recommend_lab_test_text: string | null;
  undiagnosed_diabetes_probability: number | null;
  undiagnosed_diabetes_threshold: number | null;
  secondary_model_version: string | null;
  explanation?: Explanation;
  lab_test_explanation?: Explanation;
}
export interface Complication {
  status: Status;
  label: string;
  probability: number | null;
  risk_category: string | null;
  threshold: number | null;
  validation_sensitivity: number | null;
  validation_ppv: number | null;
  model_version: string | null;
  reasons: string[];
  notes?: string[];
  research_model?: boolean;
  explanation?: Explanation;
}
export interface ExploratoryMortality {
  status: Status;
  exploratory: true;
  outcome: string;
  horizon_months: number;
  probability: number | null;
  model_version: string;
  events: { train: number; val: number };
  reasons: string[];
  notes: string[];
}
export interface Complications extends Base {
  complications: Record<string, Complication>;
  exploratory?: { cardiovascular_mortality?: ExploratoryMortality };
}
export interface Readmission extends Base {
  probability: number | null;
  risk_category: string | null;
  risk_tier_validation_rate?: number | null;
  in_top_20_percent: boolean | null;
  primary_threshold: number | null;
  capacity_threshold: number | null;
  primary_validation_sensitivity: number | null;
  primary_validation_ppv: number | null;
  capacity_validation_sensitivity: number | null;
  capacity_validation_ppv: number | null;
  model_version: string | null;
  explanation?: Explanation;
}
export interface CombinedResult {
  patient_id: string | null;
  disclaimer: string;
  model_versions: Record<string, string>;
  modules: {
    early_detection: EarlyDetection;
    complications: Complications;
    readmission: Readmission;
  };
}
export type ComplicationsResponse = Complications & { model_versions: Record<string, string> };

/* ---------------------------------------------------------------- evaluation dashboard */
export interface Ci {
  estimate: number;
  low: number;
  high: number;
}
export interface OperatingPoint {
  threshold: number;
  sensitivity: number;
  specificity: number;
  ppv: number;
  npv: number;
  f1: number;
  accuracy: number;
  flagged_share: number;
  lift: number;
  ci: Record<"sensitivity" | "specificity" | "ppv" | "npv", Ci>;
}
export interface ValVsTestMetric {
  validation: number;
  test: number;
  drop: number;
  low: number;
  high: number;
}
export interface Subgroup {
  variable: string;
  group: string;
  n: number;
  positives: number;
  prevalence: number;
  roc_auc: number | null;
  pr_auc: number | null;
  mean_predicted: number;
  observed: number;
  sensitivity: number | null;
  ppv: number | null;
  gap_to_overall: number | null;
  below_gap: boolean;
  flagged: boolean;
  too_few_positives: boolean;
}
export interface Candidate {
  model: string;
  selected: boolean;
  cv_mean_primary_train: number | null;
  validation_roc_auc: number | null;
  validation_reproduced?: boolean;
  test_roc_auc: Ci;
  test_pr_auc: Ci;
  test_brier: number | null;
}
export interface TierRow {
  tier: string;
  name: string;
  n: number;
  share: number;
  positives: number;
  observed_rate: number;
}
export interface Evaluation {
  id: string;
  module: string;
  name: string;
  label: string;
  role: string;
  selected_model: string;
  calibration_method: string;
  version: string;
  disclaimer: string;
  thresholds: Record<string, number>;
  summary: {
    n: number;
    positives: number;
    prevalence: number;
    patients?: number;
    roc_auc: Ci;
    pr_auc: Ci;
    brier: number;
  };
  calibration: {
    observed: number;
    expected: number;
    observed_expected_ratio: number;
    intercept: number;
    slope: number;
    max_bin_error: number;
    flags: string[];
  };
  operating_points: Record<string, OperatingPoint>;
  confusion_matrices: Record<string, { tp: number; fp: number; tn: number; fn: number }>;
  curves: {
    roc: { fpr: number[]; tpr: number[] };
    pr: { recall: number[]; precision: number[]; prevalence: number };
    calibration: {
      bin_low: number;
      bin_high: number;
      n: number;
      mean_predicted: number;
      observed: number;
    }[];
    decision_curve: { threshold: number; model: number; treat_all: number; treat_none: number }[];
  };
  val_vs_test: {
    threshold: number;
    metrics: Record<string, ValVsTestMetric>;
    roc_auc_drop_flagged: boolean;
    flag_limit: number;
  };
  subgroups: Subgroup[];
  flagged_subgroups: string[];
  candidates: Candidate[];
  tiers?: { names: Record<string, string>; validation: TierRow[]; test: TierRow[] };
}

export interface GlobalFeature {
  feature: string;
  name: string;
  mean_abs_shap: number;
  rank: number;
  permutation_mean: number | null;
  permutation_std: number | null;
  permutation_rank: number | null;
}
export interface GlobalExplanation {
  model_id: string;
  explainer: string;
  explained_output: string;
  validation_rows: number;
  shap_rows: number;
  features: GlobalFeature[];
}

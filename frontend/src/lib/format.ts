import type { Ci } from "@/api/types";

export function pct(x: number | null | undefined, digits = 1): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return `${(x * 100).toFixed(digits)}%`;
}

export function num(x: number | null | undefined, digits = 3): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return x.toFixed(digits);
}

export function ci(c: Ci | null | undefined, digits = 3): string {
  if (!c) return "—";
  return `${c.estimate.toFixed(digits)} (${c.low.toFixed(digits)}–${c.high.toFixed(digits)})`;
}

export function pctCi(c: Ci | null | undefined, digits = 1): string {
  if (!c) return "—";
  return `${pct(c.estimate, digits)} (${pct(c.low, digits)}–${pct(c.high, digits)})`;
}

export function humanize(s: string): string {
  return s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

export const MODEL_TYPE: Record<string, string> = {
  logistic_regression: "Logistic regression",
  random_forest: "Random forest",
  lightgbm: "LightGBM",
  xgboost: "XGBoost",
  catboost: "CatBoost",
  cox_ph_ridge: "Cox proportional hazards (ridge)",
};

/**
 * Batch results table model: which columns hold each module's status, risk tiers and
 * probabilities. Column names come from the predictors' batch output (plain for one module,
 * `a_` / `b_` / `c_` prefixed for combined jobs). Filtering and sorting only.
 */
import type { BatchModule } from "@/api/hooks";
import type { Row } from "./csv";

export type ModuleCode = "A" | "B" | "C";

export interface ModuleColumns {
  code: ModuleCode;
  title: string;
  status: string;
  tiers: string[];
  probabilities: string[];
}

const TITLES: Record<ModuleCode, string> = {
  A: "Early detection",
  B: "Complications",
  C: "Readmission",
};
const SINGLE: Record<Exclude<BatchModule, "combined">, ModuleCode> = {
  "early-detection": "A",
  complications: "B",
  readmission: "C",
};

export function moduleColumns(module: BatchModule, columns: string[]): ModuleColumns[] {
  const codes: [ModuleCode, string][] =
    module === "combined"
      ? [
          ["A", "a_"],
          ["B", "b_"],
          ["C", "c_"],
        ]
      : [[SINGLE[module], ""]];
  return codes
    .filter(([, p]) => columns.includes(`${p}status`))
    .map(([code, p]) => ({
      code,
      title: TITLES[code],
      status: `${p}status`,
      tiers: columns.filter(
        (c) => c.startsWith(p) && c.endsWith("risk_category") && (p !== "" || !/^[abc]_/.test(c)),
      ),
      probabilities: columns.filter(
        (c) =>
          c.startsWith(p) &&
          c.endsWith("probability") &&
          !c.includes("undiagnosed") &&
          (p !== "" || !/^[abc]_/.test(c)),
      ),
    }));
}

export interface Filters {
  module: ModuleCode | "all";
  status: string;
  tier: string;
  search: string;
}

export type SortKey = "row" | "patient_id" | "status" | "probability";

export function filterRows(rows: Row[], mods: ModuleColumns[], f: Filters): Row[] {
  const scope = f.module === "all" ? mods : mods.filter((m) => m.code === f.module);
  const q = f.search.trim().toLowerCase();
  return rows.filter((r) => {
    if (q && !(r.patient_id ?? "").toLowerCase().includes(q)) return false;
    if (f.status && !scope.some((m) => r[m.status] === f.status)) return false;
    if (f.tier && !scope.some((m) => m.tiers.some((t) => r[t] === f.tier))) return false;
    return true;
  });
}

export function sortRows(
  rows: Row[],
  mods: ModuleColumns[],
  key: SortKey,
  dir: "asc" | "desc",
): Row[] {
  const first = mods[0];
  const value = (r: Row): string | number => {
    switch (key) {
      case "row":
        return Number(r.row);
      case "patient_id":
        return r.patient_id ?? "";
      case "status":
        return first ? (r[first.status] ?? "") : "";
      case "probability": {
        const col = first?.probabilities[0];
        const v = col ? Number.parseFloat(r[col] ?? "") : Number.NaN;
        return Number.isNaN(v) ? -1 : v;
      }
    }
  };
  const sign = dir === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const va = value(a);
    const vb = value(b);
    if (typeof va === "number" && typeof vb === "number") return (va - vb) * sign;
    return String(va).localeCompare(String(vb)) * sign;
  });
}

export function distinct(rows: Row[], cols: string[]): string[] {
  const s = new Set<string>();
  for (const r of rows) for (const c of cols) if (r[c]) s.add(r[c]!);
  return [...s].sort();
}

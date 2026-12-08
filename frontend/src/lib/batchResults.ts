/**
 * Batch results table model: which columns hold each module's status, risk tiers and
 * probabilities. Column names come from the predictors' batch output (plain for one module,
 * `a_` / `b_` / `c_` prefixed for combined jobs). Filtering, disorder/metric selection and sorting.
 */
import type { BatchModule } from "@/api/hooks";
import type { Row } from "./csv";
import { humanize } from "./format";

export type ModuleCode = "A" | "B" | "C";

export interface ModuleColumns {
  code: ModuleCode;
  title: string;
  status: string;
  tiers: string[];
  probabilities: string[];
}

export interface ProbabilityMetric {
  id: string;
  label: string;
  shortLabel: string;
  module: ModuleCode | "all";
  columns: string[];
  tierColumn?: string;
}

export interface RowProbabilityItem {
  column: string;
  module: ModuleCode;
  label: string;
  probability: number | null;
  tier?: string;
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

const DISORDER_LABEL: Record<string, string> = {
  kidney_reduced: "Kidney",
  kidney_full: "Kidney (full)",
  kidney: "Kidney",
  cardiovascular: "Cardiovascular",
  eye: "Eye (Retinopathy)",
  neuropathy: "Neuropathy",
  cv_survival: "CV survival",
};

export function probabilityColumnName(col: string, code: ModuleCode): string {
  const stem = col.replace(/^[abc]_/, "").replace(/_?probability$/, "");
  if (!stem) return TITLES[code];
  return DISORDER_LABEL[stem] ?? humanize(stem);
}

export function tierColumnFor(probCol: string, tiers: string[]): string | undefined {
  const direct = probCol.replace(/probability$/, "risk_category");
  if (tiers.includes(direct)) return direct;
  return tiers.length === 1 ? tiers[0] : undefined;
}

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

export function probabilityMetrics(
  mods: ModuleColumns[],
  moduleFilter: ModuleCode | "all" = "all",
): ProbabilityMetric[] {
  const scope = moduleFilter === "all" ? mods : mods.filter((m) => m.code === moduleFilter);
  const allCols = scope.flatMap((m) => m.probabilities);
  if (!allCols.length) return [];

  const out: ProbabilityMetric[] = [];
  const multiModule = scope.length > 1;

  if (allCols.length > 1) {
    out.push({
      id: "overall",
      label: multiModule
        ? "Overall (highest risk % across all)"
        : "Overall (highest complication %)",
      shortLabel: "Overall highest",
      module: multiModule ? "all" : scope[0]!.code,
      columns: allCols,
    });
  }

  for (const m of scope) {
    if (multiModule && m.probabilities.length > 1) {
      out.push({
        id: `${m.code}_overall`,
        label: `Module ${m.code} · Overall ${m.title.toLowerCase()} (highest %)`,
        shortLabel: `Module ${m.code} highest`,
        module: m.code,
        columns: m.probabilities,
      });
    }
    for (const col of m.probabilities) {
      const short = probabilityColumnName(col, m.code);
      out.push({
        id: col,
        label: multiModule ? `Module ${m.code} · ${short}` : short,
        shortLabel: short,
        module: m.code,
        columns: [col],
        tierColumn: tierColumnFor(col, m.tiers),
      });
    }
  }
  return out;
}

export function metricValues(
  row: Row,
  metric: ProbabilityMetric | undefined,
  mods: ModuleColumns[],
): { column: string; label: string; value: number; tier?: string }[] {
  if (!metric) return [];
  const items: { column: string; label: string; value: number; tier?: string }[] = [];
  for (const col of metric.columns) {
    const v = Number.parseFloat(row[col] ?? "");
    if (Number.isNaN(v)) continue;
    const mod = mods.find((m) => m.probabilities.includes(col));
    const tierCol = mod ? tierColumnFor(col, mod.tiers) : undefined;
    items.push({
      column: col,
      label: probabilityColumnName(col, mod?.code ?? "B"),
      value: v,
      tier: tierCol ? row[tierCol] || undefined : undefined,
    });
  }
  return items;
}

export function metricValue(
  row: Row,
  metric: ProbabilityMetric | undefined,
  mods: ModuleColumns[],
): { value: number; column: string; sourceLabel: string } | null {
  const items = metricValues(row, metric, mods);
  if (!items.length) return null;
  let best = items[0]!;
  for (const it of items) {
    if (it.value > best.value) best = it;
  }
  return { value: best.value, column: best.column, sourceLabel: best.label };
}

export function rowProbabilityBreakdown(row: Row, mods: ModuleColumns[]): RowProbabilityItem[] {
  const items: RowProbabilityItem[] = [];
  for (const m of mods) {
    for (const col of m.probabilities) {
      const parsed = Number.parseFloat(row[col] ?? "");
      const tierCol = tierColumnFor(col, m.tiers);
      items.push({
        column: col,
        module: m.code,
        label: probabilityColumnName(col, m.code),
        probability: Number.isNaN(parsed) ? null : parsed,
        tier: tierCol ? row[tierCol] || undefined : undefined,
      });
    }
  }
  return items;
}

export interface Filters {
  module: ModuleCode | "all";
  status: string;
  tier: string;
  search: string;
}

export type SortKey = "row" | "patient_id" | "status" | "probability";

export function filterRows(
  rows: Row[],
  mods: ModuleColumns[],
  f: Filters,
  activeMetric?: ProbabilityMetric,
): Row[] {
  const scope = f.module === "all" ? mods : mods.filter((m) => m.code === f.module);
  const q = f.search.trim().toLowerCase();
  return rows.filter((r) => {
    if (q && !(r.patient_id ?? "").toLowerCase().includes(q)) return false;
    if (f.status && !scope.some((m) => r[m.status] === f.status)) return false;
    if (f.tier) {
      if (activeMetric?.tierColumn) {
        if (r[activeMetric.tierColumn] !== f.tier) return false;
      } else if (!scope.some((m) => m.tiers.some((t) => r[t] === f.tier))) {
        return false;
      }
    }
    return true;
  });
}

export function sortRows(
  rows: Row[],
  mods: ModuleColumns[],
  key: SortKey,
  dir: "asc" | "desc",
  activeMetric?: ProbabilityMetric,
): Row[] {
  const first = mods[0];
  const sign = dir === "asc" ? 1 : -1;

  if (key === "probability") {
    const probOf = (r: Row): number | null => {
      if (activeMetric) return metricValue(r, activeMetric, mods)?.value ?? null;
      const col = first?.probabilities[0];
      const v = col ? Number.parseFloat(r[col] ?? "") : Number.NaN;
      return Number.isNaN(v) ? null : v;
    };
    return [...rows].sort((a, b) => {
      const va = probOf(a);
      const vb = probOf(b);
      if (va === null && vb === null) return Number(a.row) - Number(b.row);
      if (va === null) return 1; // keep unscored rows at the bottom in both asc and desc
      if (vb === null) return -1;
      return (va - vb) * sign;
    });
  }

  const value = (r: Row): string | number => {
    switch (key) {
      case "row":
        return Number(r.row);
      case "patient_id":
        return r.patient_id ?? "";
      case "status":
        return first ? (r[first.status] ?? "") : "";
    }
  };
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

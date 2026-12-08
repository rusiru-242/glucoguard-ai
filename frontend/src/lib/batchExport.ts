/**
 * Export the current filtered/sorted Batch Results table as a clean, formula-safe CSV.
 * Matches the columns and percentages shown in the Results table for all 4 batch modes
 * (Combined A+B+C, Module A, Module B, Module C).
 */
import type { BatchModule } from "@/api/hooks";
import type { Status } from "@/api/types";
import {
  metricValue,
  metricValues,
  type ModuleColumns,
  type ProbabilityMetric,
} from "./batchResults";
import type { Row } from "./csv";
import { humanize, pct } from "./format";
import { STATUS_LABEL } from "./status";

const FORMULA_PREFIX = /^[=+\-@\t\r]/;

function csvCell(raw: string): string {
  const safe = FORMULA_PREFIX.test(raw) ? `'${raw}` : raw;
  return /[",\r\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}

export function buildTableReportCsv(
  rows: Row[],
  mods: ModuleColumns[],
  activeMetric: ProbabilityMetric | undefined,
): string {
  const isMulti = Boolean(activeMetric && activeMetric.columns.length > 1);
  const selectedTierCol = activeMetric?.tierColumn;

  const headers: string[] = ["Row", "Patient ID"];
  for (const m of mods) {
    headers.push(`Module ${m.code} Status`);
    if (m.tiers.length === 1 || (selectedTierCol && m.tiers.includes(selectedTierCol))) {
      headers.push(`Module ${m.code} Risk Tier`);
    }
  }
  if (isMulti && activeMetric) {
    headers.push("Highest Risk %", "Highest Risk Source");
    for (const col of activeMetric.columns) {
      const mod = mods.find((m) => m.probabilities.includes(col));
      const stem = col.replace(/^[abc]_/, "").replace(/_?probability$/, "");
      const label = stem ? humanize(stem) : (mod?.title ?? "Probability");
      headers.push(mods.length > 1 && mod ? `Module ${mod.code} ${label} %` : `${label} %`);
    }
  } else if (activeMetric) {
    headers.push(`${activeMetric.shortLabel} %`);
  }

  const lines: string[] = [headers.map(csvCell).join(",")];
  for (const r of rows) {
    const line: string[] = [r.row ?? "", r.patient_id ?? ""];
    for (const m of mods) {
      const rawStatus = (r[m.status] || "invalid") as Status;
      line.push(STATUS_LABEL[rawStatus] ?? humanize(rawStatus));
      const hasTierCol =
        m.tiers.length === 1 || (selectedTierCol && m.tiers.includes(selectedTierCol));
      if (hasTierCol) {
        const tierCol =
          selectedTierCol && m.tiers.includes(selectedTierCol) ? selectedTierCol : m.tiers[0]!;
        line.push(r[tierCol] ?? "");
      }
    }
    if (isMulti && activeMetric) {
      const top = metricValue(r, activeMetric, mods);
      line.push(top ? pct(top.value) : "");
      line.push(top ? top.sourceLabel : "");
      const vals = metricValues(r, activeMetric, mods);
      const byCol = new Map(vals.map((v) => [v.column, v.value]));
      for (const col of activeMetric.columns) {
        const v = byCol.get(col);
        line.push(v !== undefined ? pct(v) : "");
      }
    } else if (activeMetric) {
      const top = metricValue(r, activeMetric, mods);
      line.push(top ? pct(top.value) : "");
    }
    lines.push(line.map(csvCell).join(","));
  }
  return `\uFEFF${lines.join("\r\n")}\r\n`;
}

export function downloadTableReportCsv(
  module: BatchModule,
  rows: Row[],
  mods: ModuleColumns[],
  activeMetric: ProbabilityMetric | undefined,
): void {
  const csv = buildTableReportCsv(rows, mods, activeMetric);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = `glucoguard_${module}_table_report.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(href);
}

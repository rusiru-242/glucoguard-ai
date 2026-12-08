import { useMutation } from "@tanstack/react-query";
import {
  ArrowDownUp,
  BookmarkCheck,
  BookmarkPlus,
  Download,
  FileSpreadsheet,
  Loader2,
  Printer,
  RotateCcw,
  Upload,
  UploadCloud,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import {
  BATCH_MODULES,
  resultsUrl,
  templateUrl,
  uploadBatch,
  useJob,
  useJobResults,
  useJobSummary,
  useLimits,
  type BatchModule,
  type ExplainMode,
} from "@/api/hooks";
import type { Limits, Status } from "@/api/types";
import { CountBars, type CountDatum } from "@/components/charts/CountBars";
import { SummaryPieCard, type SummaryPieModule } from "@/components/charts/SummaryPieCard";
import { LoginCard } from "@/components/LoginCard";
import { ProblemAlert } from "@/components/ProblemAlert";
import { DEMO_TEXT } from "@/components/ResearchBanner";
import { RiskBadge } from "@/components/RiskBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/input";
import { Sheet } from "@/components/ui/sheet";
import { Table, Td, Th } from "@/components/ui/table";
import { buildTableReportCsv, downloadTableReportCsv } from "@/lib/batchExport";
import {
  distinct,
  filterRows,
  metricValue,
  metricValues,
  moduleColumns,
  probabilityMetrics,
  rowProbabilityBreakdown,
  sortRows,
  type Filters,
  type ModuleColumns,
  type ProbabilityMetric,
  type SortKey,
} from "@/lib/batchResults";
import { parseCsv, parseExplanationCell, type Row } from "@/lib/csv";
import { humanize, pct } from "@/lib/format";
import { riskLevel } from "@/lib/risk";
import { STATUS_LABEL } from "@/lib/status";
import { checkFile, MAX_UPLOAD_MB } from "@/lib/upload";
import { cn } from "@/lib/utils";
import { useAuth } from "@/state/auth";
import { computeBatchStats, useSavedReports } from "@/state/savedReports";

const PAGE_SIZE = 25;

const MODULE_LABEL: Record<BatchModule, string> = {
  combined: "Combined A+B+C",
  "early-detection": "Module A · Early detection",
  complications: "Module B · Complications",
  readmission: "Module C · Readmission",
};
const EXPLAIN_ORDER: ExplainMode[] = ["high_risk", "none", "all"];
const C_MODULES: BatchModule[] = ["readmission", "combined"];
const fmt = (n: number) => n.toLocaleString("en-US");

/** Option text, from the deployment's limits (GET /limits) when they have loaded. */
function explainLabel(mode: ExplainMode, limits: Limits | undefined): string {
  const fallbackDefault = "high_risk";
  const isDefault = mode === (limits?.batch_explain_default ?? fallbackDefault);
  const base =
    mode === "none"
      ? "None (fastest)"
      : mode === "high_risk"
        ? limits?.explain_high_risk_max_rows != null
          ? `High-risk rows only (files up to ${fmt(limits.explain_high_risk_max_rows)} rows)`
          : "High-risk rows only"
        : limits && !limits.explain_all_c_enabled
          ? "All rows (not for readmission rows on this server)"
          : `All rows (Module C: at most ${fmt(limits?.explain_all_max_rows_c ?? 1000)} rows)`;
  return isDefault ? `${base} (default)` : base;
}

/** "all" is refused for files with Module C rows when the server disables it. */
function explainAllowed(mode: ExplainMode, module: BatchModule, limits: Limits | undefined) {
  return !(mode === "all" && limits && !limits.explain_all_c_enabled && C_MODULES.includes(module));
}

function Dropzone({ onFile, file }: { onFile: (f: File) => void; file: File | null }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const f = e.dataTransfer.files[0];
        if (f) onFile(f);
      }}
      className={cn(
        "flex flex-col items-center gap-2 rounded-xl border-2 border-dashed p-8 text-center transition-colors duration-150 ease-out",
        over ? "border-primary bg-primary-container" : "border-primary/40 bg-surface-muted",
      )}
      data-testid="dropzone"
    >
      <UploadCloud className="size-9 text-primary" aria-hidden />
      <p className="text-body-md">
        Drag and drop a CSV or Excel file here, or{" "}
        <button
          type="button"
          className="font-medium text-primary underline"
          onClick={() => input.current?.click()}
        >
          choose a file
        </button>
        .
      </p>
      <p className="text-body-sm text-muted">
        .csv or .xlsx · up to {MAX_UPLOAD_MB} MB · one row per person
      </p>
      {file ? (
        <p className="flex items-center gap-2 text-label-lg">
          <FileSpreadsheet className="size-4" aria-hidden /> {file.name} (
          {(file.size / 1024).toFixed(1)} KB)
        </p>
      ) : null}
      <input
        ref={input}
        type="file"
        accept=".csv,.xlsx"
        className="sr-only"
        aria-label="Upload file"
        data-testid="file-input"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onFile(f);
          e.target.value = "";
        }}
      />
    </div>
  );
}

function Progress({ value }: { value: number }) {
  return (
    <div
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(value)}
      aria-label="Job progress"
      className="h-2.5 w-full overflow-hidden rounded-full bg-surface-container"
    >
      <div
        className="h-full rounded-full bg-primary transition-[width]"
        style={{ width: `${value}%` }}
      />
    </div>
  );
}

const toData = (counts: Record<string, number> | undefined): CountDatum[] =>
  Object.entries(counts ?? {}).map(([label, count]) => ({
    label: STATUS_LABEL[label as Status] ?? humanize(label),
    count,
  }));
const toTierData = (counts: Record<string, number> | undefined): CountDatum[] => {
  const order = ["Lower risk", "Average risk", "Elevated risk", "High risk"];
  return Object.entries(counts ?? {})
    .map(([label, count]) => ({ label, count }))
    .sort((a, b) => order.indexOf(a.label) - order.indexOf(b.label));
};

type SummaryModule = {
  status?: Record<string, number>;
  risk_category?: Record<string, number>;
  recommend_lab_test?: number;
  in_top_20_percent?: number;
  /** rows the module scored although a required input was empty (less certain) */
  rows_missing_required?: number;
  complications?: Record<
    string,
    { status: Record<string, number>; risk_category: Record<string, number> }
  >;
};
const SUMMARY_TITLES: Record<string, string> = {
  early_detection: "Module A · Early detection",
  complications: "Module B · Complications",
  readmission: "Module C · Readmission",
};

function toPieModule(key: string, m: SummaryModule): SummaryPieModule {
  return {
    key,
    title: SUMMARY_TITLES[key] ?? key,
    statusData: toData(m.status),
    riskData: toTierData(m.risk_category),
    complications: m.complications
      ? Object.entries(m.complications).map(([c, v]) => ({
          key: c,
          label: humanize(c),
          riskData: toTierData(v.risk_category),
        }))
      : undefined,
    recommendLabTest: m.recommend_lab_test,
    inTop20Percent: m.in_top_20_percent,
    rowsMissingRequired: m.rows_missing_required,
  };
}

function SummaryCharts({ summary }: { summary: Record<string, unknown> }) {
  const modules = (summary.modules ?? {}) as Record<string, SummaryModule>;
  const entries = Object.entries(modules);
  const pieModules = entries.map(([key, m]) => toPieModule(key, m));
  const isSingle = entries.length === 1;

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-3">
        {entries.map(([key, m]) => (
          <Card key={key}>
            <CardHeader>
              <CardTitle as="h3" className="text-title-md">
                {SUMMARY_TITLES[key] ?? key}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <CountBars title="Rows by status" data={toData(m.status)} />
              {m.risk_category && Object.keys(m.risk_category).length ? (
                <CountBars title="Rows by risk tier" data={toTierData(m.risk_category)} tiers />
              ) : null}
              {m.complications
                ? Object.entries(m.complications).map(([c, v]) => (
                    <CountBars
                      key={c}
                      title={`${humanize(c)}: risk tier`}
                      data={toTierData(v.risk_category)}
                      tiers
                    />
                  ))
                : null}
              {typeof m.recommend_lab_test === "number" ? (
                <p className="text-body-md">
                  “Consider an HbA1c or fasting glucose test”:{" "}
                  <strong>{m.recommend_lab_test}</strong> rows
                </p>
              ) : null}
              {typeof m.in_top_20_percent === "number" ? (
                <p className="text-body-md">
                  Top 20% flag: <strong>{m.in_top_20_percent}</strong> rows
                </p>
              ) : null}
              {typeof m.rows_missing_required === "number" ? (
                <p className="text-body-md" data-testid={`missing-required-${key}`}>
                  Rows missing required inputs: <strong>{m.rows_missing_required}</strong>
                  <span className="block text-body-sm text-muted">
                    Scored anyway; those estimates are less certain.
                  </span>
                </p>
              ) : null}
            </CardContent>
          </Card>
        ))}
        {isSingle && pieModules[0] ? (
          <SummaryPieCard module={pieModules[0]} mode="expanded" />
        ) : null}
      </div>

      {!isSingle && pieModules.length > 1 ? (
        <div className="space-y-3" data-testid="combined-pie-charts">
          <h3 className="text-title-md">Distribution pie charts</h3>
          <div className="grid gap-6 lg:grid-cols-3">
            {pieModules.map((pm) => (
              <SummaryPieCard key={pm.key} module={pm} mode="compact" />
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

function ExplanationCell({ cell }: { cell: string }) {
  const items = parseExplanationCell(cell);
  if (!items.length) return <p className="text-body-md">{cell}</p>;
  return (
    <ul className="space-y-1">
      {items.map((it) => (
        <li key={it.name} className="text-body-md">
          <span className="font-medium">{it.name}</span>{" "}
          <span className="text-muted">({it.value})</span>{" "}
          <span className={it.direction === "higher" ? "text-higher" : "text-primary"}>
            {it.direction === "higher" ? "↑ raised" : "↓ lowered"} the estimate — {it.share}% of
            this explanation
          </span>
        </li>
      ))}
    </ul>
  );
}

function RowDetail({
  row,
  mods,
  onPrint,
}: {
  row: Row;
  mods: ModuleColumns[];
  onPrint?: () => void;
}) {
  const entries = Object.entries(row).filter(([, v]) => v !== "");
  const isExplanation = (k: string) => k.endsWith("top_increasing") || k.endsWith("top_decreasing");
  const breakdown = rowProbabilityBreakdown(row, mods);
  const bItems = breakdown.filter((i) => i.module === "B");
  const otherItems = breakdown.filter((i) => i.module !== "B" && i.probability !== null);

  return (
    <div className="space-y-5">
      {onPrint ? (
        <div className="flex justify-end no-print">
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={onPrint}
            data-testid="print-patient-report"
          >
            <Printer aria-hidden /> Print / PDF patient
          </Button>
        </div>
      ) : null}
      {mods.map((m) => (
        <div key={m.code} className="flex flex-wrap items-center gap-2">
          <span className="text-label-lg">
            Module {m.code} · {m.title}
          </span>
          <StatusBadge status={(row[m.status] || "invalid") as Status} />
          {m.tiers.length === 1 && row[m.tiers[0]!] ? (
            <RiskBadge category={row[m.tiers[0]!]!} />
          ) : null}
        </div>
      ))}

      {bItems.length > 0 ? (
        <section
          className="space-y-3 rounded-xl border border-border bg-surface-muted/40 p-4"
          data-testid="row-complication-breakdown"
        >
          <div>
            <h3 className="text-label-lg">Complication probabilities (all disorders)</h3>
            <p className="text-xs text-muted">
              Estimated probability for each diabetes complication for this patient.
            </p>
          </div>
          <ul className="space-y-3">
            {bItems.map((it) => {
              const lvl = it.tier ? riskLevel(it.tier) : null;
              const barColor = lvl ? `var(--tier-${lvl})` : "var(--series-1)";
              const widthPct =
                it.probability !== null ? Math.min(100, Math.max(2, it.probability * 100)) : 0;
              return (
                <li key={it.column} className="space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-body-sm">
                    <span className="font-medium">{it.label}</span>
                    <div className="flex items-center gap-2">
                      {it.tier ? <RiskBadge category={it.tier} /> : null}
                      <span className="tabular-nums font-semibold">
                        {it.probability !== null ? pct(it.probability) : "—"}
                      </span>
                    </div>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-surface-container">
                    <div
                      className="h-full rounded-full"
                      style={{ width: `${widthPct}%`, backgroundColor: barColor }}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      {otherItems.length > 0 ? (
        <section className="space-y-2 rounded-xl border border-border bg-surface-muted/30 p-4">
          <h3 className="text-label-lg">Other module probabilities</h3>
          <ul className="space-y-2">
            {otherItems.map((it) => {
              const lvl = it.tier ? riskLevel(it.tier) : null;
              const barColor = lvl ? `var(--tier-${lvl})` : "var(--series-1)";
              const widthPct =
                it.probability !== null ? Math.min(100, Math.max(2, it.probability * 100)) : 0;
              return (
                <li key={it.column} className="space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-body-sm">
                    <span className="font-medium">
                      Module {it.module} · {it.label}
                    </span>
                    <div className="flex items-center gap-2">
                      {it.tier ? <RiskBadge category={it.tier} /> : null}
                      <span className="tabular-nums font-semibold">
                        {it.probability !== null ? pct(it.probability) : "—"}
                      </span>
                    </div>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-surface-container">
                    <div
                      className="h-full rounded-full"
                      style={{ width: `${widthPct}%`, backgroundColor: barColor }}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      {entries.some(([k]) => isExplanation(k)) ? (
        <section className="space-y-3">
          <h3 className="text-label-lg">Explanations (top factors)</h3>
          {entries
            .filter(([k]) => isExplanation(k))
            .map(([k, v]) => (
              <div key={k}>
                <p className="text-body-sm text-muted">{humanize(k)}</p>
                <ExplanationCell cell={v} />
              </div>
            ))}
        </section>
      ) : (
        <p className="text-body-md text-muted">
          No explanation columns for this row (only “ok” high-risk rows are explained by default).
        </p>
      )}
      <section>
        <h3 className="mb-2 text-label-lg">All values</h3>
        <dl className="grid grid-cols-[minmax(0,12rem)_1fr] gap-x-3 gap-y-1 text-body-md">
          {entries
            .filter(([k]) => !isExplanation(k))
            .map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="break-all text-muted">{k}</dt>
                <dd className="break-words">{v}</dd>
              </div>
            ))}
        </dl>
      </section>
    </div>
  );
}

function probabilityHeaderLabel(
  metric: ProbabilityMetric | undefined,
  mods: ModuleColumns[],
): string {
  if (metric) {
    if (metric.columns.length > 1) return `${metric.shortLabel} %`;
    const m = mods.find((x) => x.code === metric.module);
    if (mods.length > 1 && m) return `Probability (Module ${m.code} · ${metric.shortLabel})`;
    return `${metric.shortLabel} %`;
  }
  const m = mods[0];
  const col = m?.probabilities[0];
  if (!m || !col) return "Probability";
  const what = col.replace(/^[abc]_/, "").replace(/_?probability$/, "");
  return `Probability (Module ${m.code}${what ? ` ${humanize(what).toLowerCase()}` : ""})`;
}

function ResultsTable({
  module,
  csv,
  datasetName,
  jobId,
}: {
  module: BatchModule;
  csv: string;
  datasetName: string;
  jobId: string;
}) {
  const { user } = useAuth();
  const { recordHistory, saveReport } = useSavedReports();
  const { columns, rows } = useMemo(() => parseCsv(csv), [csv]);
  const mods = useMemo(() => moduleColumns(module, columns), [module, columns]);
  const [filters, setFilters] = useState<Filters>({
    module: "all",
    status: "",
    tier: "",
    search: "",
  });
  const [metricId, setMetricId] = useState<string>("");
  const [sort, setSort] = useState<{ key: SortKey; dir: "asc" | "desc" }>({
    key: "row",
    dir: "asc",
  });
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState<Row | null>(null);
  const [printTarget, setPrintTarget] = useState<"table" | "patient">("table");
  const [savedNotice, setSavedNotice] = useState(false);

  const triggerPrint = (target: "table" | "patient") => {
    setPrintTarget(target);
    window.setTimeout(() => window.print(), 0);
  };

  const scope = filters.module === "all" ? mods : mods.filter((m) => m.code === filters.module);
  const metrics = useMemo(() => probabilityMetrics(mods, filters.module), [mods, filters.module]);
  const activeMetric = useMemo(
    () => metrics.find((m) => m.id === metricId) ?? metrics[0],
    [metrics, metricId],
  );
  const statuses = distinct(
    rows,
    scope.map((m) => m.status),
  );
  const tierCols = activeMetric?.tierColumn
    ? [activeMetric.tierColumn]
    : scope.flatMap((m) => m.tiers);
  const tiers = distinct(rows, tierCols);
  const filtered = useMemo(
    () =>
      sortRows(
        filterRows(rows, mods, filters, activeMetric),
        mods,
        sort.key,
        sort.dir,
        activeMetric,
      ),
    [rows, mods, filters, activeMetric, sort],
  );
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const current = Math.min(page, pages - 1);
  const shown = filtered.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE);
  const update = (patch: Partial<Filters>) => {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(0);
  };
  const sortBy = (key: SortKey) =>
    setSort((s) => ({
      key,
      dir:
        s.key === key ? (s.dir === "asc" ? "desc" : "asc") : key === "probability" ? "desc" : "asc",
    }));
  const sortSelectValue = sort.key === "probability" ? `probability:${sort.dir}` : "row:asc";
  const onSortSelect = (val: string) => {
    if (val === "probability:desc") setSort({ key: "probability", dir: "desc" });
    else if (val === "probability:asc") setSort({ key: "probability", dir: "asc" });
    else setSort({ key: "row", dir: "asc" });
    setPage(0);
  };
  const sortHeader = (key: SortKey, label: string) => (
    <Th aria-sort={sort.key === key ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" onClick={() => sortBy(key)} className="inline-flex items-center gap-1">
        {label} <ArrowDownUp className="size-3.5" aria-hidden />
      </button>
    </Th>
  );

  const datasetStats = useMemo(
    () =>
      computeBatchStats(
        rows,
        mods.map((m) => m.status),
        filtered.length,
      ),
    [rows, mods, filtered.length],
  );

  const filterParts: string[] = [];
  if (mods.length > 1 && filters.module !== "all") filterParts.push(`Module ${filters.module}`);
  if (filters.status) {
    filterParts.push(`Status: ${STATUS_LABEL[filters.status as Status] ?? filters.status}`);
  }
  if (activeMetric && metrics.length > 1) filterParts.push(`Metric: ${activeMetric.label}`);
  if (filters.tier) filterParts.push(`Risk tier: ${filters.tier}`);
  if (sort.key === "probability") {
    filterParts.push(
      `Sort: ${sort.dir === "desc" ? "Highest % first (Descending)" : "Lowest % first (Ascending)"}`,
    );
  }
  if (filters.search.trim()) filterParts.push(`Search: "${filters.search.trim()}"`);

  const buildSnapshot = () => {
    const tableHeaders = [
      "Row",
      "Patient ID",
      ...mods.map((m) => `Module ${m.code}`),
      probabilityHeaderLabel(activeMetric, mods),
    ];
    const selectedTierCol = activeMetric?.tierColumn;
    const tableRows = filtered.map((r) => {
      const mVal = metricValue(r, activeMetric, mods);
      const allVals =
        activeMetric && activeMetric.columns.length > 1 ? metricValues(r, activeMetric, mods) : [];
      return [
        r.row ?? "",
        r.patient_id || "—",
        ...mods.map((m) => {
          const rawStatus = (r[m.status] || "invalid") as Status;
          const tierVal =
            selectedTierCol && m.tiers.includes(selectedTierCol)
              ? r[selectedTierCol]
              : m.tiers.length === 1
                ? r[m.tiers[0]!]
                : undefined;
          return `${STATUS_LABEL[rawStatus] ?? humanize(rawStatus)}${tierVal ? ` · ${tierVal}` : ""}`;
        }),
        allVals.length > 1
          ? allVals.map((it) => `${it.label}: ${pct(it.value)}`).join(" | ")
          : mVal
            ? pct(mVal.value)
            : "—",
      ];
    });
    return {
      jobId,
      savedBy: user ?? "Admin",
      datasetName,
      module,
      categoryLabel: MODULE_LABEL[module],
      metricLabel: activeMetric?.label ?? probabilityHeaderLabel(activeMetric, mods),
      filterSummary: filterParts,
      stats: datasetStats,
      csvText: buildTableReportCsv(filtered, mods, activeMetric),
      tableHeaders,
      tableRows,
    };
  };

  // Automatically store every completed batch analysis in history (in memory only)
  const recordedJobRef = useRef<string | null>(null);
  useEffect(() => {
    if (!jobId || rows.length === 0 || recordedJobRef.current === jobId) return;
    recordedJobRef.current = jobId;
    recordHistory(buildSnapshot());
  });

  const handleSaveReport = () => {
    saveReport(buildSnapshot());
    setSavedNotice(true);
  };

  return (
    <section aria-labelledby="results-h" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
        <h2 id="results-h" className="text-title-lg">
          Results
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={filtered.length === 0}
            onClick={handleSaveReport}
            data-testid="save-to-reports"
          >
            {savedNotice ? (
              <>
                <BookmarkCheck aria-hidden /> Saved to Reports
              </>
            ) : (
              <>
                <BookmarkPlus aria-hidden /> Save to Reports
              </>
            )}
          </Button>
          {savedNotice ? (
            <Link
              to="/report"
              className="text-xs font-medium text-primary underline"
              data-testid="view-saved-reports-link"
            >
              View in Reports →
            </Link>
          ) : null}
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={filtered.length === 0}
            onClick={() => downloadTableReportCsv(module, filtered, mods, activeMetric)}
            data-testid="export-table-csv"
          >
            <Download aria-hidden /> Export table CSV
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={filtered.length === 0}
            onClick={() => triggerPrint("table")}
            data-testid="print-table-report"
          >
            <Printer aria-hidden /> Print / PDF report
          </Button>
        </div>
      </div>
      <div
        className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 print:hidden"
        role="search"
      >
        {mods.length > 1 ? (
          <div className="space-y-1">
            <Label htmlFor="f-module">Module</Label>
            <Select
              id="f-module"
              value={filters.module}
              onChange={(e) => {
                setMetricId("");
                update({ module: e.target.value as Filters["module"], status: "", tier: "" });
              }}
            >
              <option value="all">All modules</option>
              {mods.map((m) => (
                <option key={m.code} value={m.code}>
                  Module {m.code} · {m.title}
                </option>
              ))}
            </Select>
          </div>
        ) : null}
        <div className="space-y-1">
          <Label htmlFor="f-status">Status</Label>
          <Select
            id="f-status"
            value={filters.status}
            onChange={(e) => update({ status: e.target.value })}
          >
            <option value="">Any status</option>
            {statuses.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABEL[s as Status] ?? humanize(s)}
              </option>
            ))}
          </Select>
        </div>
        {metrics.length > 1 ? (
          <div className="space-y-1">
            <Label htmlFor="f-metric">Disorder / Risk metric</Label>
            <Select
              id="f-metric"
              value={activeMetric?.id ?? ""}
              onChange={(e) => {
                setMetricId(e.target.value);
                update({ tier: "" });
              }}
            >
              {metrics.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </Select>
          </div>
        ) : null}
        <div className="space-y-1">
          <Label htmlFor="f-tier">Risk tier</Label>
          <Select
            id="f-tier"
            value={filters.tier}
            onChange={(e) => update({ tier: e.target.value })}
          >
            <option value="">Any tier</option>
            {tiers.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </Select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="f-sort">Sort by %</Label>
          <Select
            id="f-sort"
            value={sortSelectValue}
            onChange={(e) => onSortSelect(e.target.value)}
          >
            <option value="row:asc">Row order</option>
            <option value="probability:desc">Highest % first (Descending)</option>
            <option value="probability:asc">Lowest % first (Ascending)</option>
          </Select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="f-search">Search patient ID</Label>
          <Input
            id="f-search"
            value={filters.search}
            onChange={(e) => update({ search: e.target.value })}
            placeholder="e.g. demo-001"
          />
        </div>
      </div>
      <p
        className="text-body-md text-muted print:hidden"
        aria-live="polite"
        data-testid="results-count"
      >
        {filtered.length} of {rows.length} rows
      </p>
      <div className="print:hidden">
        <Table>
          <caption className="sr-only">Batch results, {filtered.length} rows</caption>
          <thead>
            <tr>
              {sortHeader("row", "Row")}
              {sortHeader("patient_id", "Patient ID")}
              {mods.map((m) => (
                <Th key={m.code}>Module {m.code}</Th>
              ))}
              {sortHeader("probability", probabilityHeaderLabel(activeMetric, mods))}
              <Th>
                <span className="sr-only">Details</span>
              </Th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => {
              const mVal = metricValue(r, activeMetric, mods);
              const allVals =
                activeMetric && activeMetric.columns.length > 1
                  ? metricValues(r, activeMetric, mods)
                  : [];
              const selectedTierCol = activeMetric?.tierColumn;
              return (
                <tr key={r.row} data-testid="result-row">
                  <Td className="tabular-nums">{r.row}</Td>
                  <Td className="font-mono text-body-sm">{r.patient_id || "—"}</Td>
                  {mods.map((m) => {
                    const tierVal =
                      selectedTierCol && m.tiers.includes(selectedTierCol)
                        ? r[selectedTierCol]
                        : m.tiers.length === 1
                          ? r[m.tiers[0]!]
                          : undefined;
                    return (
                      <Td key={m.code}>
                        <div className="flex flex-wrap gap-1">
                          <StatusBadge status={(r[m.status] || "invalid") as Status} />
                          {tierVal ? <RiskBadge category={tierVal} /> : null}
                        </div>
                      </Td>
                    );
                  })}
                  <Td className="tabular-nums">
                    {allVals.length > 1 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {allVals.map((it) => {
                          const isTop = mVal?.column === it.column;
                          return (
                            <span
                              key={it.column}
                              className={cn(
                                "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs",
                                isTop
                                  ? "border-primary/40 bg-primary-container font-semibold text-on-primary-container"
                                  : "border-border bg-surface-muted text-text",
                              )}
                            >
                              <span className={isTop ? "" : "text-muted"}>{it.label}:</span>
                              <span>{pct(it.value)}</span>
                            </span>
                          );
                        })}
                      </div>
                    ) : mVal ? (
                      <span className="font-medium">{pct(mVal.value)}</span>
                    ) : (
                      "—"
                    )}
                  </Td>
                  <Td>
                    <Button
                      variant="link"
                      size="sm"
                      onClick={() => setOpen(r)}
                      aria-label={`Details for row ${r.row}`}
                    >
                      Details
                    </Button>
                  </Td>
                </tr>
              );
            })}
          </tbody>
        </Table>
      </div>
      <div className="flex items-center justify-between gap-2 print:hidden">
        <Button
          variant="outline"
          size="sm"
          disabled={current === 0}
          onClick={() => setPage(current - 1)}
        >
          Previous
        </Button>
        <span className="text-body-md text-muted">
          Page {current + 1} of {pages}
        </span>
        <Button
          variant="outline"
          size="sm"
          disabled={current >= pages - 1}
          onClick={() => setPage(current + 1)}
        >
          Next
        </Button>
      </div>

      {/* Print / PDF report: either the full filtered/sorted table or the selected patient */}
      {printTarget === "patient" && open ? (
        <div className="hidden space-y-5 print-only" data-testid="printable-patient-report">
          <header className="space-y-1 border-b border-border pb-3">
            <h2 className="text-title-lg">
              GlucoGuard AI · Patient Batch Report (Row {open.row}
              {open.patient_id ? ` · ${open.patient_id}` : ""})
            </h2>
            <p className="text-xs text-muted">
              {MODULE_LABEL[module]} · Research prototype — not a clinical diagnosis tool.{" "}
              {DEMO_TEXT}
            </p>
          </header>
          <RowDetail row={open} mods={mods} />
        </div>
      ) : (
        <div className="hidden space-y-4 print-only" data-testid="printable-table-report">
          <header className="space-y-2 border-b border-border pb-3">
            <h2 className="text-title-lg">
              GlucoGuard AI · Batch Results Report ({MODULE_LABEL[module]})
            </h2>
            <p className="text-xs text-muted">
              Research prototype — not a clinical diagnosis tool. {DEMO_TEXT}
            </p>
            <dl className="grid grid-cols-2 gap-2 rounded-lg border border-border bg-surface-muted/40 p-3 text-xs sm:grid-cols-4">
              <div>
                <dt className="text-muted">Dataset</dt>
                <dd className="font-mono font-semibold break-all">{datasetName}</dd>
              </div>
              <div>
                <dt className="text-muted">Total rows</dt>
                <dd className="font-semibold tabular-nums">
                  {datasetStats.totalRows.toLocaleString("en-US")} (showing{" "}
                  {datasetStats.filteredRows.toLocaleString("en-US")})
                </dd>
              </div>
              <div>
                <dt className="text-muted">Valid (scored)</dt>
                <dd className="font-semibold tabular-nums">
                  {datasetStats.validRows.toLocaleString("en-US")} ({datasetStats.validPct})
                </dd>
              </div>
              <div>
                <dt className="text-muted">Invalid / Other</dt>
                <dd className="font-semibold tabular-nums">
                  {datasetStats.invalidRows.toLocaleString("en-US")} ({datasetStats.invalidPct}) ·{" "}
                  {datasetStats.otherRows.toLocaleString("en-US")} ({datasetStats.otherPct})
                </dd>
              </div>
            </dl>
            {filterParts.length ? (
              <p className="text-xs text-muted">Active filters: {filterParts.join(" · ")}</p>
            ) : null}
          </header>
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b-2 border-border bg-surface-muted">
                <th className="border border-border px-2 py-1.5 font-semibold">Row</th>
                <th className="border border-border px-2 py-1.5 font-semibold">Patient ID</th>
                {mods.map((m) => (
                  <th key={m.code} className="border border-border px-2 py-1.5 font-semibold">
                    Module {m.code}
                  </th>
                ))}
                <th className="border border-border px-2 py-1.5 font-semibold">
                  {probabilityHeaderLabel(activeMetric, mods)}
                </th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => {
                const mVal = metricValue(r, activeMetric, mods);
                const allVals =
                  activeMetric && activeMetric.columns.length > 1
                    ? metricValues(r, activeMetric, mods)
                    : [];
                const selectedTierCol = activeMetric?.tierColumn;
                return (
                  <tr key={`print-${r.row}`} className="border-b border-border">
                    <td className="border border-border px-2 py-1.5 tabular-nums">{r.row}</td>
                    <td className="border border-border px-2 py-1.5 font-mono">
                      {r.patient_id || "—"}
                    </td>
                    {mods.map((m) => {
                      const rawStatus = (r[m.status] || "invalid") as Status;
                      const tierVal =
                        selectedTierCol && m.tiers.includes(selectedTierCol)
                          ? r[selectedTierCol]
                          : m.tiers.length === 1
                            ? r[m.tiers[0]!]
                            : undefined;
                      return (
                        <td key={m.code} className="border border-border px-2 py-1.5">
                          {STATUS_LABEL[rawStatus] ?? humanize(rawStatus)}
                          {tierVal ? ` · ${tierVal}` : ""}
                        </td>
                      );
                    })}
                    <td className="border border-border px-2 py-1.5 tabular-nums">
                      {allVals.length > 1
                        ? allVals.map((it) => `${it.label}: ${pct(it.value)}`).join(" | ")
                        : mVal
                          ? pct(mVal.value)
                          : "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <Sheet
        open={open !== null}
        onOpenChange={(o) => {
          if (!o) {
            setOpen(null);
            setPrintTarget("table");
          }
        }}
        title={open ? `Row ${open.row}${open.patient_id ? ` · ${open.patient_id}` : ""}` : "Row"}
        description="Results and top factors for this row"
      >
        {open ? <RowDetail row={open} mods={mods} onPrint={() => triggerPrint("patient")} /> : null}
      </Sheet>
    </section>
  );
}

export function BatchPage() {
  const { user } = useAuth();
  const { activeBatch, setActiveBatch, resumeTarget, setResumeTarget } = useSavedReports();
  const initialBatch = resumeTarget ?? activeBatch;
  const [module, setModule] = useState<BatchModule>(initialBatch?.module ?? "combined");
  const limits = useLimits().data;
  // null: the server's default (GET /limits), "high_risk" until it has answered
  const [explainChoice, setExplain] = useState<ExplainMode | null>(null);
  const serverDefault = limits?.batch_explain_default ?? "high_risk";
  const explain =
    explainChoice && explainAllowed(explainChoice, module, limits) ? explainChoice : serverDefault;
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(initialBatch?.jobId ?? null);
  const [jobModule, setJobModule] = useState<BatchModule>(initialBatch?.module ?? "combined");
  const [jobFileName, setJobFileName] = useState<string>(
    initialBatch?.datasetName ?? "uploaded_dataset.csv",
  );
  useEffect(() => {
    if (resumeTarget) {
      setActiveBatch(resumeTarget);
      setResumeTarget(null);
    }
  }, [resumeTarget, setActiveBatch, setResumeTarget]);
  const upload = useMutation({
    mutationFn: () => uploadBatch(module, file!, explain),
    onSuccess: (r) => {
      const name = file?.name ?? "uploaded_dataset.csv";
      setJobId(r.job_id);
      setJobModule(module);
      setJobFileName(name);
      setActiveBatch({ jobId: r.job_id, module, datasetName: name });
    },
  });
  const job = useJob(jobId);
  const done = job.data?.status === "done";
  const summary = useJobSummary(jobId, done);
  const results = useJobResults(jobId, done);

  if (!user) {
    return (
      <div className="py-6">
        <LoginCard
          title="Sign in to use Batch analysis"
          description="Batch CSV/Excel upload and patient-level dataset inspection are restricted to authorised users."
        />
      </div>
    );
  }

  const choose = (f: File) => {
    setFileError(checkFile(f));
    setFile(f);
    upload.reset();
  };
  const reset = () => {
    setFile(null);
    setFileError(null);
    setJobId(null);
    setActiveBatch(null);
    upload.reset();
  };

  return (
    <div className="space-y-8">
      <header className="space-y-2 rounded-2xl border border-outline-variant bg-surface p-6 shadow-soft print:hidden">
        <h1 className="text-headline-md md:text-headline-lg">Batch analysis</h1>
        <p className="max-w-3xl text-body-md text-muted">
          Score a file of people at once. Each row is scored independently: a row with a problem is
          marked “invalid” and the rest still run. Results files are deleted from the server after
          the retention period.
        </p>
      </header>

      <div className="grid gap-gutter-lg lg:grid-cols-2 print:hidden">
        <Card>
          <CardHeader>
            <p className="eyebrow">Step 1 · Template</p>
            <CardTitle as="h2">1. Choose a module and get the template</CardTitle>
            <CardDescription>
              Templates list every column; the Excel version has a data dictionary sheet.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <fieldset className="space-y-2">
              <legend className="mb-2 text-label-lg">Module</legend>
              <div className="grid gap-1.5 rounded-xl border border-outline-variant bg-surface-muted p-1.5 sm:grid-cols-2">
                {BATCH_MODULES.map((m) => (
                  <label
                    key={m}
                    className="flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 text-label-lg text-fg transition-colors duration-150 ease-out hover:bg-surface has-[:checked]:bg-primary has-[:checked]:text-primary-fg has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-focus"
                  >
                    <input
                      type="radio"
                      name="module"
                      value={m}
                      checked={module === m}
                      onChange={() => setModule(m)}
                      className="size-4 accent-[var(--primary)]"
                    />
                    {MODULE_LABEL[m]}
                  </label>
                ))}
              </div>
            </fieldset>
            <div className="flex flex-wrap gap-2">
              <Button asChild variant="outline" size="sm">
                <a href={templateUrl(module, "csv")} download>
                  <Download aria-hidden /> CSV template
                </a>
              </Button>
              <Button asChild variant="outline" size="sm">
                <a href={templateUrl(module, "xlsx")} download>
                  <Download aria-hidden /> Excel template
                </a>
              </Button>
            </div>
            <p className="text-body-sm text-muted" data-testid="template-required-note">
              Columns marked * are used by the models of the modules that run (“required_for” in the
              Excel data dictionary). Uploads stay lenient: an empty one is allowed, the row is
              scored and its estimate is less certain; the job summary counts those rows.
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <p className="eyebrow">Step 2 · Upload</p>
            <CardTitle as="h2">2. Upload the file</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <Alert tone="warning" title={DEMO_TEXT}>
              Upload only fictional or synthetic rows, such as the template&apos;s example. Result
              files repeat this notice.
            </Alert>
            <Dropzone onFile={choose} file={file} />
            <div className="space-y-1">
              <Label htmlFor="explain">Explanations (top-3 factor columns)</Label>
              <Select
                id="explain"
                value={explain}
                onChange={(e) => setExplain(e.target.value as ExplainMode)}
              >
                {EXPLAIN_ORDER.map((k) => (
                  <option key={k} value={k} disabled={!explainAllowed(k, module, limits)}>
                    {explainLabel(k, limits)}
                  </option>
                ))}
              </Select>
              {limits ? (
                <p className="text-body-sm text-muted" data-testid="batch-limits">
                  This server accepts files of up to {fmt(limits.max_batch_rows)} rows and{" "}
                  {fmt(limits.max_upload_mb)} MB.
                </p>
              ) : null}
            </div>
            {fileError ? (
              <Alert tone="error" title="This file cannot be uploaded">
                {fileError}
              </Alert>
            ) : null}
            {upload.isError ? <ProblemAlert error={upload.error} /> : null}
            <div className="flex gap-2">
              <Button
                onClick={() => upload.mutate()}
                disabled={!file || Boolean(fileError) || upload.isPending}
              >
                {upload.isPending ? (
                  <Loader2 className="animate-spin" aria-hidden />
                ) : (
                  <Upload aria-hidden />
                )}
                Upload and run
              </Button>
              {jobId || file ? (
                <Button variant="ghost" onClick={reset}>
                  <RotateCcw aria-hidden /> Start over
                </Button>
              ) : null}
            </div>
          </CardContent>
        </Card>
      </div>

      {jobId ? (
        <Card className="print:hidden">
          <CardHeader>
            <p className="eyebrow">Step 3 · Progress</p>
            <CardTitle as="h2">3. Job progress</CardTitle>
            <CardDescription>
              {MODULE_LABEL[jobModule]} · job {jobId.slice(0, 8)}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {job.data ? (
              <>
                <p className="text-label-lg" role="status" data-testid="job-status">
                  Status: {humanize(job.data.status)} · {job.data.rows_done} of{" "}
                  {job.data.rows_total} rows ({job.data.progress.toFixed(0)}%)
                </p>
                <Progress value={job.data.progress} />
                {job.data.status === "failed" ? (
                  <Alert tone="error" title="The job failed">
                    {job.data.failure_reason}
                  </Alert>
                ) : null}
                {done ? (
                  <div className="flex flex-wrap gap-2">
                    <Button asChild size="sm">
                      <a href={resultsUrl(jobId, "csv")} download data-testid="download-csv">
                        <Download aria-hidden /> Download CSV
                      </a>
                    </Button>
                    <Button asChild size="sm" variant="outline">
                      <a href={resultsUrl(jobId, "xlsx")} download>
                        <Download aria-hidden /> Download Excel
                      </a>
                    </Button>
                  </div>
                ) : null}
                {done &&
                job.data.errors_summary &&
                (job.data.errors_summary as { invalid_rows?: number }).invalid_rows ? (
                  <InvalidRows summary={job.data.errors_summary as ErrorsSummary} />
                ) : null}
              </>
            ) : job.isError ? (
              <ProblemAlert error={job.error} />
            ) : (
              <p className="text-body-md text-muted">Waiting for the job…</p>
            )}
          </CardContent>
        </Card>
      ) : null}

      {done && summary.data ? (
        <section aria-labelledby="summary-h" className="space-y-4 print:hidden">
          <h2 id="summary-h" className="text-title-lg">
            Summary
          </h2>
          <SummaryCharts summary={summary.data.summary as Record<string, unknown>} />
        </section>
      ) : null}
      {done && results.data && jobId ? (
        <ResultsTable
          module={jobModule}
          csv={results.data}
          datasetName={jobFileName}
          jobId={jobId}
        />
      ) : null}
      {results.isError ? <ProblemAlert error={results.error} /> : null}
    </div>
  );
}

type ErrorsSummary = {
  invalid_rows: number;
  first: { row: number; errors: string[]; module?: string }[];
  truncated: boolean;
};

function InvalidRows({ summary }: { summary: ErrorsSummary }) {
  return (
    <Alert tone="warning" title={`${summary.invalid_rows} row(s) had invalid values`}>
      <ul className="list-disc pl-5">
        {summary.first.map((e, i) => (
          <li key={`${e.row}-${e.module ?? ""}-${i}`}>
            Row {e.row}
            {e.module ? ` (Module ${e.module})` : ""}: {e.errors.join("; ")}
          </li>
        ))}
      </ul>
      {summary.truncated ? <p>Only the first rows are listed.</p> : null}
    </Alert>
  );
}

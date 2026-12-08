/**
 * Batch summary donut/pie chart cards with counts, percentages, and plain-language explanations.
 * - "expanded" mode fills the right-hand space next to a single-module summary card (A, B, or C).
 * - "compact" mode renders one card per module in a 3-column row below the combined A+B+C cards.
 */
import { useState } from "react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import type { CountDatum } from "@/components/charts/CountBars";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { humanize } from "@/lib/format";
import { riskLevel } from "@/lib/risk";
import { cn } from "@/lib/utils";

export interface SummaryPieModule {
  key: string;
  title: string;
  statusData: CountDatum[];
  riskData: CountDatum[];
  complications?: { key: string; label: string; riskData: CountDatum[] }[];
  recommendLabTest?: number;
  inTop20Percent?: number;
  rowsMissingRequired?: number;
}

const STATUS_COLOR: Record<string, string> = {
  "Estimate available": "var(--series-1)",
  "Insufficient data": "var(--series-2)",
  "Invalid input": "var(--series-3)",
  "Not applicable": "var(--neutral-mark)",
};

const STATUS_EXPLAIN: Record<string, string> = {
  "Estimate available": "Eligible rows that received a calibrated risk estimate.",
  "Insufficient data": "Eligible rows missing core required inputs; not scored.",
  "Invalid input": "Rows with out-of-range or unreadable field values.",
  "Not applicable": "Rows outside this module's eligibility criteria.",
};

const TIER_EXPLAIN: Record<string, string> = {
  "Lower risk": "Below the module's primary screening or alert threshold.",
  "Average risk": "Between the primary sensitivity threshold and the top-20% capacity threshold.",
  "Elevated risk": "At or above the module's screening threshold.",
  "High risk": "In the highest risk tier (top-20% capacity threshold for readmission).",
};

const FALLBACK_COLORS = [
  "var(--series-1)",
  "var(--series-2)",
  "var(--series-3)",
  "var(--neutral-mark)",
];

function sliceColor(label: string, index: number, tiers: boolean): string {
  if (tiers) {
    const lvl = riskLevel(label);
    if (lvl) return `var(--tier-${lvl})`;
  }
  return STATUS_COLOR[label] ?? FALLBACK_COLORS[index % FALLBACK_COLORS.length]!;
}

function pctText(count: number, total: number): string {
  if (!total) return "0.0%";
  return `${((count / total) * 100).toFixed(1)}%`;
}

function DonutChart({
  data,
  tiers,
  centerLabel,
  height,
}: {
  data: CountDatum[];
  tiers: boolean;
  centerLabel: string;
  height: number;
}) {
  const total = data.reduce((s, d) => s + d.count, 0);
  if (!data.length || total === 0) {
    return (
      <div
        className="flex items-center justify-center rounded-xl border border-dashed border-border bg-surface-muted/40 text-body-sm text-muted"
        style={{ height }}
      >
        No rows to display
      </div>
    );
  }
  return (
    <div className="relative" style={{ height }} aria-hidden>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={data}
            dataKey="count"
            nameKey="label"
            cx="50%"
            cy="50%"
            innerRadius="54%"
            outerRadius="84%"
            paddingAngle={data.length > 1 ? 2 : 0}
            isAnimationActive={false}
          >
            {data.map((d, i) => (
              <Cell
                key={d.label}
                fill={sliceColor(d.label, i, tiers)}
                stroke="var(--surface)"
                strokeWidth={2}
              />
            ))}
          </Pie>
          <Tooltip
            contentStyle={{
              background: "var(--surface)",
              border: "1px solid var(--border)",
              borderRadius: "0.5rem",
              color: "var(--text)",
              fontSize: "0.875rem",
            }}
            itemStyle={{ color: "var(--text)" }}
            formatter={(v, name) => [
              `${Number(v).toLocaleString("en-US")} (${pctText(Number(v), total)})`,
              String(name),
            ]}
          />
        </PieChart>
      </ResponsiveContainer>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="text-title-lg font-semibold tabular-nums leading-tight">
          {total.toLocaleString("en-US")}
        </span>
        <span className="text-xs text-muted">{centerLabel}</span>
      </div>
    </div>
  );
}

function SliceLegend({
  data,
  tiers,
  showExplain,
}: {
  data: CountDatum[];
  tiers: boolean;
  showExplain: boolean;
}) {
  const total = data.reduce((s, d) => s + d.count, 0);
  if (!data.length) return null;
  const explainMap = tiers ? TIER_EXPLAIN : STATUS_EXPLAIN;
  return (
    <ul className="space-y-2.5" aria-label={tiers ? "Risk tier breakdown" : "Status breakdown"}>
      {data.map((d, i) => (
        <li key={d.label} className="space-y-0.5">
          <div className="flex items-center justify-between gap-2 text-body-sm">
            <span className="flex items-center gap-2 font-medium">
              <span
                className="inline-block size-3 shrink-0 rounded-full"
                style={{ backgroundColor: sliceColor(d.label, i, tiers) }}
                aria-hidden
              />
              {d.label}
            </span>
            <span className="shrink-0 tabular-nums font-semibold">
              {d.count.toLocaleString("en-US")}{" "}
              <span className="font-normal text-muted">({pctText(d.count, total)})</span>
            </span>
          </div>
          {showExplain && explainMap[d.label] ? (
            <p className="pl-5 text-xs text-muted">{explainMap[d.label]}</p>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

function moduleHeadline(mod: SummaryPieModule, activeRiskData: CountDatum[], activeComp?: string) {
  const total = mod.statusData.reduce((s, d) => s + d.count, 0);
  const scored = mod.statusData.find((d) => d.label === "Estimate available")?.count ?? 0;
  const flagged = activeRiskData
    .filter((d) => d.label === "Elevated risk" || d.label === "High risk")
    .reduce((s, d) => s + d.count, 0);
  const riskTotal = activeRiskData.reduce((s, d) => s + d.count, 0);

  if (!total) return "No rows were processed for this module.";
  const scoredPart = `${scored.toLocaleString("en-US")} of ${total.toLocaleString("en-US")} rows (${pctText(scored, total)}) received an estimate`;
  if (!riskTotal) return `${scoredPart}.`;
  const scope = activeComp ? ` for ${humanize(activeComp).toLowerCase()}` : "";
  return `${scoredPart}; ${flagged.toLocaleString("en-US")} (${pctText(flagged, riskTotal)} of scored) in the elevated/high-risk tier${scope}.`;
}

export function SummaryPieCard({
  module: mod,
  mode,
}: {
  module: SummaryPieModule;
  mode: "expanded" | "compact";
}) {
  const comps = mod.complications ?? [];
  const [selectedComp, setSelectedComp] = useState(comps[0]?.key ?? "");
  const activeComp = comps.find((c) => c.key === selectedComp) ?? comps[0];
  const activeRiskData = comps.length ? (activeComp?.riskData ?? []) : mod.riskData;
  const hasRisk = activeRiskData.some((d) => d.count > 0);
  const [compactTab, setCompactTab] = useState<"risk" | "status">(hasRisk ? "risk" : "status");

  if (mode === "expanded") {
    return (
      <Card className="lg:col-span-2" data-testid={`summary-pie-${mod.key}`}>
        <CardHeader>
          <CardTitle as="h3" className="text-title-md">
            {mod.title} · Distribution &amp; explanation
          </CardTitle>
          <CardDescription>{moduleHeadline(mod, activeRiskData, activeComp?.key)}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="grid gap-6 md:grid-cols-2">
            <section className="space-y-4 rounded-xl border border-border/70 bg-surface-muted/30 p-4">
              <div>
                <h4 className="text-sm font-semibold">Rows by status</h4>
                <p className="text-xs text-muted">
                  Share of uploaded rows that were eligible and scored vs. excluded or invalid.
                </p>
              </div>
              <DonutChart
                data={mod.statusData}
                tiers={false}
                centerLabel="total rows"
                height={220}
              />
              <SliceLegend data={mod.statusData} tiers={false} showExplain />
            </section>

            <section className="space-y-4 rounded-xl border border-border/70 bg-surface-muted/30 p-4">
              <div className="space-y-2">
                <div>
                  <h4 className="text-sm font-semibold">
                    {activeComp ? `${activeComp.label}: risk tier` : "Rows by risk tier"}
                  </h4>
                  <p className="text-xs text-muted">
                    Breakdown of scored rows across calibrated risk categories.
                  </p>
                </div>
                {comps.length > 1 ? (
                  <div className="flex flex-wrap gap-1.5" role="group" aria-label="Complication">
                    {comps.map((c) => (
                      <button
                        key={c.key}
                        type="button"
                        onClick={() => setSelectedComp(c.key)}
                        aria-pressed={c.key === activeComp?.key}
                        className={cn(
                          "rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors",
                          c.key === activeComp?.key
                            ? "border-primary bg-primary text-primary-fg"
                            : "border-border bg-surface text-muted hover:text-text",
                        )}
                      >
                        {c.label}
                      </button>
                    ))}
                  </div>
                ) : null}
              </div>
              <DonutChart data={activeRiskData} tiers centerLabel="scored rows" height={220} />
              <SliceLegend data={activeRiskData} tiers showExplain />
            </section>
          </div>

          {typeof mod.recommendLabTest === "number" ||
          typeof mod.inTop20Percent === "number" ||
          typeof mod.rowsMissingRequired === "number" ? (
            <div className="flex flex-wrap gap-3 border-t border-border pt-4 text-body-sm">
              {typeof mod.recommendLabTest === "number" ? (
                <div className="rounded-lg bg-surface-muted px-3 py-2">
                  <span className="text-muted">Lab-test prompt (“Consider HbA1c / FPG”): </span>
                  <strong className="tabular-nums">
                    {mod.recommendLabTest.toLocaleString("en-US")} rows
                  </strong>
                </div>
              ) : null}
              {typeof mod.inTop20Percent === "number" ? (
                <div className="rounded-lg bg-surface-muted px-3 py-2">
                  <span className="text-muted">Top 20% readmission capacity flag: </span>
                  <strong className="tabular-nums">
                    {mod.inTop20Percent.toLocaleString("en-US")} rows
                  </strong>
                </div>
              ) : null}
              {typeof mod.rowsMissingRequired === "number" ? (
                <div className="rounded-lg bg-surface-muted px-3 py-2">
                  <span className="text-muted">Scored with missing required inputs: </span>
                  <strong className="tabular-nums">
                    {mod.rowsMissingRequired.toLocaleString("en-US")} rows
                  </strong>
                </div>
              ) : null}
            </div>
          ) : null}
        </CardContent>
      </Card>
    );
  }

  const showingRisk = compactTab === "risk" && hasRisk;
  const chartData = showingRisk ? activeRiskData : mod.statusData;

  return (
    <Card data-testid={`summary-pie-${mod.key}`}>
      <CardHeader className="space-y-2">
        <div className="flex items-start justify-between gap-2">
          <CardTitle as="h3" className="text-title-md">
            {mod.title}
          </CardTitle>
          {hasRisk ? (
            <div className="flex shrink-0 rounded-lg border border-border bg-surface-muted p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setCompactTab("risk")}
                aria-pressed={showingRisk}
                className={cn(
                  "rounded-md px-2 py-0.5 font-medium transition-colors",
                  showingRisk ? "bg-surface text-text shadow-xs" : "text-muted hover:text-text",
                )}
              >
                Risk
              </button>
              <button
                type="button"
                onClick={() => setCompactTab("status")}
                aria-pressed={!showingRisk}
                className={cn(
                  "rounded-md px-2 py-0.5 font-medium transition-colors",
                  !showingRisk ? "bg-surface text-text shadow-xs" : "text-muted hover:text-text",
                )}
              >
                Status
              </button>
            </div>
          ) : null}
        </div>
        <CardDescription>{moduleHeadline(mod, activeRiskData, activeComp?.key)}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {showingRisk && comps.length > 1 ? (
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Complication">
            {comps.map((c) => (
              <button
                key={c.key}
                type="button"
                onClick={() => setSelectedComp(c.key)}
                aria-pressed={c.key === activeComp?.key}
                className={cn(
                  "rounded-full border px-2 py-0.5 text-xs font-medium transition-colors",
                  c.key === activeComp?.key
                    ? "border-primary bg-primary text-primary-fg"
                    : "border-border bg-surface text-muted hover:text-text",
                )}
              >
                {c.label}
              </button>
            ))}
          </div>
        ) : null}
        <DonutChart
          data={chartData}
          tiers={showingRisk}
          centerLabel={showingRisk ? "scored rows" : "total rows"}
          height={200}
        />
        <SliceLegend data={chartData} tiers={showingRisk} showExplain />
      </CardContent>
    </Card>
  );
}

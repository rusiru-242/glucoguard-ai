/**
 * Evaluation curves from the Phase 07 dashboard JSON (held-out TEST split). Every chart has a
 * single y-axis, a legend when it shows more than one series, a hover tooltip and a table view.
 * Nothing is recomputed here: the points are the ones the evaluation pipeline wrote.
 */
import type { ReactNode } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import type { Evaluation } from "@/api/types";
import { num, pct } from "@/lib/format";
import { thin } from "@/lib/series";

const axis = { stroke: "var(--text-muted)", fontSize: 12 } as const;
const tooltipStyle = {
  background: "var(--surface)",
  border: "1px solid var(--border)",
  color: "var(--text)",
} as const;

function Figure({
  title,
  caption,
  table,
  children,
  testId,
}: {
  title: string;
  caption: string;
  table: ReactNode;
  children: ReactNode;
  testId: string;
}) {
  return (
    <figure className="space-y-2" data-testid={testId} aria-label={title}>
      <figcaption>
        <span className="block text-sm font-semibold">{title}</span>
        <span className="block text-xs text-muted">{caption}</span>
      </figcaption>
      {/* charts are mouse-only visuals; the table below is the accessible version. `inert`
          also removes the focusable Recharts surface from the tab order */}
      <div className="h-64" aria-hidden inert>
        {children}
      </div>
      <details className="text-xs">
        <summary className="cursor-pointer text-muted">Show as table</summary>
        <div className="mt-1 max-h-56 overflow-auto">{table}</div>
      </details>
    </figure>
  );
}

function PointsTable({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <table className="text-xs tabular-nums">
      <thead>
        <tr>
          {head.map((h) => (
            <th key={h} scope="col" className="pr-4 text-left font-semibold">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>
            {r.map((c, j) => (
              <td key={j} className="pr-4">
                {c}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const unit = {
  type: "number" as const,
  domain: [0, 1] as [number, number],
  ticks: [0, 0.2, 0.4, 0.6, 0.8, 1],
  ...axis,
};

export function RocChart({ ev }: { ev: Evaluation }) {
  const pts = thin(ev.curves.roc.fpr.map((fpr, i) => ({ fpr, tpr: ev.curves.roc.tpr[i] ?? 0 })));
  return (
    <Figure
      testId="chart-roc"
      title="ROC curve"
      caption={`Test ROC-AUC ${num(ev.summary.roc_auc.estimate, 3)}; dashed line = no discrimination`}
      table={
        <PointsTable
          head={["1 − specificity", "Sensitivity"]}
          rows={pts.map((p) => [num(p.fpr, 3), num(p.tpr, 3)])}
        />
      }
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={pts} margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
          <CartesianGrid stroke="var(--grid)" />
          <XAxis
            dataKey="fpr"
            {...unit}
            tickFormatter={(v) => num(v, 1)}
            label={{
              value: "1 − specificity",
              position: "insideBottom",
              offset: -8,
              fill: "var(--text-muted)",
              fontSize: 12,
            }}
          />
          <YAxis {...unit} tickFormatter={(v) => num(v, 1)} width={36} />
          <ReferenceLine
            segment={[
              { x: 0, y: 0 },
              { x: 1, y: 1 },
            ]}
            stroke="var(--text-muted)"
            strokeDasharray="4 4"
          />
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(v) => num(Number(v), 3)}
            labelFormatter={(v) => `1 − specificity ${num(Number(v), 3)}`}
          />
          <Line
            dataKey="tpr"
            name="Sensitivity"
            stroke="var(--series-1)"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </Figure>
  );
}

export function PrChart({ ev }: { ev: Evaluation }) {
  const { recall, precision, prevalence } = ev.curves.pr;
  const pts = thin(recall.map((r, i) => ({ recall: r, precision: precision[i] ?? 0 })));
  return (
    <Figure
      testId="chart-pr"
      title="Precision–recall curve"
      caption={`Test PR-AUC ${num(ev.summary.pr_auc.estimate, 3)}; dashed line = prevalence (${pct(prevalence)})`}
      table={
        <PointsTable
          head={["Recall", "Precision"]}
          rows={pts.map((p) => [num(p.recall, 3), num(p.precision, 3)])}
        />
      }
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={pts} margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
          <CartesianGrid stroke="var(--grid)" />
          <XAxis
            dataKey="recall"
            {...unit}
            tickFormatter={(v) => num(v, 1)}
            label={{
              value: "Recall (sensitivity)",
              position: "insideBottom",
              offset: -8,
              fill: "var(--text-muted)",
              fontSize: 12,
            }}
          />
          <YAxis {...unit} tickFormatter={(v) => num(v, 1)} width={36} />
          <ReferenceLine y={prevalence} stroke="var(--text-muted)" strokeDasharray="4 4" />
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(v) => num(Number(v), 3)}
            labelFormatter={(v) => `Recall ${num(Number(v), 3)}`}
          />
          <Line
            dataKey="precision"
            name="Precision"
            stroke="var(--series-1)"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </Figure>
  );
}

export function CalibrationChart({ ev }: { ev: Evaluation }) {
  const bins = ev.curves.calibration.filter((b) => b.n > 0);
  const c = ev.calibration;
  return (
    <Figure
      testId="chart-calibration"
      title="Calibration"
      caption={`Observed/expected ${num(c.observed_expected_ratio, 2)}, slope ${num(c.slope, 2)}; dot size = rows in the bin; dashed line = perfect calibration`}
      table={
        <PointsTable
          head={["Bin", "Rows", "Mean predicted", "Observed"]}
          rows={bins.map((b) => [
            `${num(b.bin_low, 2)}–${num(b.bin_high, 2)}`,
            b.n,
            pct(b.mean_predicted),
            pct(b.observed),
          ])}
        />
      }
    >
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
          <CartesianGrid stroke="var(--grid)" />
          <XAxis
            dataKey="mean_predicted"
            name="Mean predicted"
            {...unit}
            tickFormatter={(v) => num(v, 1)}
            label={{
              value: "Mean predicted probability",
              position: "insideBottom",
              offset: -8,
              fill: "var(--text-muted)",
              fontSize: 12,
            }}
          />
          <YAxis
            dataKey="observed"
            name="Observed"
            {...unit}
            tickFormatter={(v) => num(v, 1)}
            width={36}
          />
          <ZAxis dataKey="n" range={[64, 400]} name="Rows" />
          <ReferenceLine
            segment={[
              { x: 0, y: 0 },
              { x: 1, y: 1 },
            ]}
            stroke="var(--text-muted)"
            strokeDasharray="4 4"
          />
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(v, name) => (name === "Rows" ? String(v) : pct(Number(v)))}
          />
          <Scatter
            data={bins}
            fill="var(--series-1)"
            stroke="var(--surface)"
            strokeWidth={2}
            isAnimationActive={false}
          />
        </ScatterChart>
      </ResponsiveContainer>
    </Figure>
  );
}

export function DecisionCurveChart({ ev }: { ev: Evaluation }) {
  const pts = ev.curves.decision_curve;
  return (
    <Figure
      testId="chart-decision"
      title="Decision curve (net benefit)"
      caption="Net benefit across threshold probabilities: the model vs flagging everyone or no one"
      table={
        <PointsTable
          head={["Threshold", "Model", "Treat all", "Treat none"]}
          rows={pts.map((p) => [
            num(p.threshold, 2),
            num(p.model, 4),
            num(p.treat_all, 4),
            num(p.treat_none, 4),
          ])}
        />
      }
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={pts} margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
          <CartesianGrid stroke="var(--grid)" />
          <XAxis
            dataKey="threshold"
            type="number"
            domain={["dataMin", "dataMax"]}
            {...axis}
            tickFormatter={(v) => num(v, 2)}
            label={{
              value: "Threshold probability",
              position: "insideBottom",
              offset: -8,
              fill: "var(--text-muted)",
              fontSize: 12,
            }}
          />
          <YAxis {...axis} width={48} tickFormatter={(v) => num(v, 2)} />
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(v) => num(Number(v), 4)}
            labelFormatter={(v) => `Threshold ${num(Number(v), 2)}`}
          />
          <Legend verticalAlign="top" height={24} wrapperStyle={{ fontSize: 12 }} />
          <Line
            dataKey="model"
            name="Model"
            stroke="var(--series-1)"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
          <Line
            dataKey="treat_all"
            name="Flag everyone"
            stroke="var(--series-2)"
            strokeWidth={2}
            strokeDasharray="6 3"
            dot={false}
            isAnimationActive={false}
          />
          <Line
            dataKey="treat_none"
            name="Flag no one"
            stroke="var(--series-3)"
            strokeWidth={2}
            strokeDasharray="2 3"
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </Figure>
  );
}

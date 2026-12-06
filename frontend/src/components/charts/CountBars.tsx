/**
 * Horizontal count bars (one series): direct value labels, a hover tooltip and a table view.
 * Colours: one series hue, or the validated ordinal tier ramp for risk tiers.
 */
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { riskLevel } from "@/lib/risk";

export interface CountDatum {
  label: string;
  count: number;
}

export function CountBars({
  title,
  data,
  tiers = false,
}: {
  title: string;
  data: CountDatum[];
  tiers?: boolean;
}) {
  const total = data.reduce((s, d) => s + d.count, 0);
  const height = Math.max(90, data.length * 36 + 30);
  const fill = (d: CountDatum) => {
    const lvl = tiers ? riskLevel(d.label) : null;
    return lvl ? `var(--tier-${lvl})` : "var(--series-1)";
  };
  return (
    <figure className="space-y-2" aria-label={title} data-testid="count-chart">
      <figcaption className="text-sm font-semibold">{title}</figcaption>
      {data.length ? (
        <div style={{ height }} aria-hidden inert>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={data}
              layout="vertical"
              margin={{ left: 8, right: 48, top: 4, bottom: 4 }}
            >
              <CartesianGrid horizontal={false} stroke="var(--grid)" />
              <XAxis type="number" allowDecimals={false} stroke="var(--text-muted)" fontSize={12} />
              <YAxis
                type="category"
                dataKey="label"
                width={130}
                stroke="var(--text-muted)"
                fontSize={12}
              />
              <Tooltip
                cursor={{ fill: "var(--surface-muted)" }}
                contentStyle={{
                  background: "var(--surface)",
                  border: "1px solid var(--border)",
                  color: "var(--text)",
                }}
                formatter={(v) => [
                  `${v} of ${total} (${((Number(v) / (total || 1)) * 100).toFixed(1)}%)`,
                  "Rows",
                ]}
              />
              <Bar dataKey="count" radius={[0, 4, 4, 0]} maxBarSize={22} isAnimationActive={false}>
                {data.map((d) => (
                  <Cell key={d.label} fill={fill(d)} stroke="var(--surface)" strokeWidth={2} />
                ))}
                <LabelList dataKey="count" position="right" fill="var(--text)" fontSize={12} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="text-sm text-muted">No rows.</p>
      )}
      <details className="text-xs">
        <summary className="cursor-pointer text-muted">Show as table</summary>
        <table className="mt-1 text-sm">
          <tbody>
            {data.map((d) => (
              <tr key={d.label}>
                <th scope="row" className="pr-4 text-left font-normal">
                  {d.label}
                </th>
                <td className="text-right tabular-nums">{d.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}

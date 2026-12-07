/**
 * Page 1 of the report: "At a glance" (one row per model, straight from the API response) and
 * data completeness per module (how many of the module's form inputs were provided).
 */
import { CircleCheck, CircleMinus, FlaskConical } from "lucide-react";
import { useModels } from "@/api/hooks";
import type { CombinedResult, Status } from "@/api/types";
import { RiskBadge } from "@/components/RiskBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { pct } from "@/lib/format";
import type { FormValues } from "@/lib/payload";
import {
  baselineOf,
  completeness,
  glanceRows,
  MODULE_TITLE,
  type GlanceRow,
  type ModuleCode,
} from "@/lib/report";

/** The lab-test prompt is a yes / no flag, not a risk category: its own chip, icon + text. */
function FlagBadge({ on }: { on: boolean }) {
  const Icon = on ? FlaskConical : CircleMinus;
  return (
    <Badge
      className={
        on
          ? "border-warning-border bg-warning-bg text-warning"
          : "border-outline-variant bg-surface text-muted"
      }
      data-flag={on ? "yes" : "no"}
    >
      <Icon aria-hidden />
      {on ? "Prompt shown" : "No prompt"}
    </Badge>
  );
}

function Result({ row }: { row: GlanceRow }) {
  if (row.status !== "ok" || !row.category) return <span className="text-muted">—</span>;
  if (row.flag !== undefined) return <FlagBadge on={Boolean(row.flag)} />;
  return <RiskBadge category={row.category} />;
}

export function AtAGlance({ result }: { result: CombinedResult }) {
  const models = useModels();
  const rows = glanceRows(result);
  return (
    <section aria-labelledby="glance-h" className="space-y-3">
      <h2 id="glance-h" className="text-title-lg text-fg">
        At a glance
      </h2>
      {/* phones: one card per model; tablets, desktops and print: the table */}
      <ul className="space-y-3 md:hidden print:hidden" aria-labelledby="glance-h">
        {rows.map((r) => (
          <li
            key={r.key}
            className="space-y-2 rounded-xl border border-border bg-surface p-4"
            data-testid={`glance-card-${r.key}`}
          >
            <p className="text-label-lg text-fg">
              <span className="text-muted">Module {r.module} · </span>
              {r.title}
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={r.status} />
              <Result row={r} />
            </div>
            {r.status === "ok" ? (
              <dl className="grid grid-cols-2 gap-2 text-body-sm">
                <div>
                  <dt className="text-label-sm text-muted">Probability</dt>
                  <dd className="text-title-md tabular-nums">{pct(r.probability)}</dd>
                </div>
                <div>
                  <dt className="text-label-sm text-muted">Baseline</dt>
                  <dd className="text-title-md tabular-nums text-muted">
                    {pct(baselineOf(models.data?.models, r.modelId))}
                  </dd>
                </div>
              </dl>
            ) : null}
            {r.status === "ok" ? (
              <p className="text-body-sm text-muted">{r.meaning}</p>
            ) : (
              <ul className="space-y-0.5 text-body-sm text-muted" aria-label="Reasons">
                {r.reasons.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
      <div
        className="relative hidden overflow-x-auto rounded-xl border border-border md:block print:block"
        tabIndex={0}
        role="region"
        aria-labelledby="glance-h"
      >
        <table
          className="report-table w-full table-fixed border-collapse text-body-sm"
          data-testid="at-a-glance"
        >
          <colgroup>
            <col className="w-[19%]" />
            <col className="w-[17%]" />
            <col className="w-[15%]" />
            <col className="w-[9%]" />
            <col className="w-[9%]" />
            <col />
          </colgroup>
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col">Status</th>
              <th scope="col">Result</th>
              <th scope="col" className="text-right">
                Probability
              </th>
              <th scope="col" className="text-right">
                Baseline
              </th>
              <th scope="col">What it means</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr
                key={r.key}
                data-testid={`glance-${r.key}`}
                data-status={r.status}
                data-category={r.status === "ok" ? (r.category ?? "") : ""}
                data-probability={r.probability ?? ""}
              >
                <th scope="row" className="font-semibold">
                  <span className="text-muted">Module {r.module} · </span>
                  {r.title}
                </th>
                <td>
                  <StatusBadge status={r.status} />
                </td>
                <td>
                  <Result row={r} />
                </td>
                <td className="text-right font-semibold tabular-nums">
                  {r.status === "ok" ? pct(r.probability) : "—"}
                </td>
                <td className="text-right tabular-nums text-muted">
                  {r.status === "ok" ? pct(baselineOf(models.data?.models, r.modelId)) : "—"}
                </td>
                <td>
                  {r.status === "ok" ? (
                    r.meaning
                  ) : (
                    <ul className="space-y-0.5" aria-label="Reasons">
                      {r.reasons.map((x) => (
                        <li key={x}>{x}</li>
                      ))}
                    </ul>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-body-sm text-muted">
        Probability: the model’s estimate for these inputs. Baseline: share of the validation sample
        who had the outcome. Explained on the last page.
      </p>
    </section>
  );
}

const MODULE_STATUS: Record<ModuleCode, (r: CombinedResult) => Status> = {
  A: (r) => r.modules.early_detection.status,
  B: (r) => r.modules.complications.status,
  C: (r) => r.modules.readmission.status,
};

export function Completeness({
  result,
  values,
  research,
}: {
  result: CombinedResult;
  values: FormValues;
  research: boolean;
}) {
  return (
    <section aria-labelledby="completeness-h" className="space-y-3 print-avoid-break">
      <h2 id="completeness-h" className="text-title-lg text-fg">
        Data completeness
      </h2>
      <ul className="grid gap-3 md:grid-cols-3 print:grid-cols-3">
        {(["A", "B", "C"] as const).map((m) => {
          const status = MODULE_STATUS[m](result);
          const ran = status === "ok" || status === "insufficient_data";
          const c = completeness(m, values, research);
          const share = c.total ? c.provided / c.total : 0;
          return (
            <li
              key={m}
              className="space-y-2 rounded-xl border border-outline-variant bg-surface p-3"
              data-testid={`completeness-${m}`}
              data-provided={ran ? c.provided : ""}
              data-total={ran ? c.total : ""}
            >
              <p className="text-label-lg">
                Module {m} · {MODULE_TITLE[m]}
              </p>
              {ran ? (
                <>
                  <p className="flex items-center gap-1.5 text-body-md">
                    <CircleCheck className="size-4 text-primary" aria-hidden />
                    <span>
                      <strong className="tabular-nums">
                        {c.provided} of {c.total}
                      </strong>{" "}
                      inputs provided
                    </span>
                  </p>
                  <div
                    aria-hidden
                    className="h-2.5 overflow-hidden rounded-full border border-border bg-surface-container"
                  >
                    <div
                      className="h-full rounded-full bg-primary"
                      style={{ width: `${share * 100}%` }}
                    />
                  </div>
                </>
              ) : (
                <p className="flex items-center gap-1.5 text-body-md text-muted">
                  <CircleMinus className="size-4" aria-hidden /> Not run (
                  {status === "invalid" ? "invalid input" : "not applicable"})
                </p>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/**
 * Threshold and population context for one model as a 2x2 grid (population baseline,
 * threshold, sensitivity, PPV), from /models and /models/{id}/evaluation. Every number is read
 * from the API (Phase 07 evaluation files); nothing is computed here beyond formatting. The
 * report's "How to read this report" page explains each term.
 */
import { useEvaluation, useModels } from "@/api/hooks";
import { pct, pctCi } from "@/lib/format";
import { baselineOf } from "@/lib/report";

function Cell({ term, value, detail }: { term: string; value: string; detail: string }) {
  return (
    <div className="rounded-lg border border-outline-variant bg-surface px-3 py-2">
      <dt className="text-label-sm text-muted">{term}</dt>
      <dd>
        <span className="text-title-md tabular-nums">{value}</span>
        <span className="block text-body-sm text-muted">{detail}</span>
      </dd>
    </div>
  );
}

export function ModelContext({
  modelId,
  threshold,
  point = "primary",
}: {
  modelId: string;
  threshold: number | null;
  point?: "primary" | "capacity";
}) {
  const models = useModels();
  const evaluation = useEvaluation(modelId);
  const baseline = baselineOf(models.data?.models, modelId);
  const ev = evaluation.data;
  const op = ev?.operating_points[point];
  const vt = point === "primary" ? ev?.val_vs_test.metrics : undefined;
  return (
    <dl
      className="report-context grid grid-cols-2 gap-2 text-body-md"
      data-testid={`context-${modelId}`}
    >
      <Cell
        term="Population baseline"
        value={pct(baseline)}
        detail={`validation; test ${ev ? pct(ev.summary.prevalence) : "—"}`}
      />
      <Cell
        term={point === "primary" ? "Threshold" : "Top-20% threshold"}
        value={pct(threshold)}
        detail={
          point === "primary"
            ? `flags ${op ? pct(op.flagged_share) : "—"} of the test sample`
            : "top 20% of estimated risk"
        }
      />
      <Cell
        term="Sensitivity"
        value={
          vt?.sensitivity
            ? pct(vt.sensitivity.validation)
            : op
              ? pct(op.ci.sensitivity.estimate)
              : "—"
        }
        detail={`${vt?.sensitivity ? "validation; " : ""}test ${op ? pctCi(op.ci.sensitivity) : "—"}`}
      />
      <Cell
        term="PPV"
        value={vt?.ppv ? pct(vt.ppv.validation) : op ? pct(op.ci.ppv.estimate) : "—"}
        detail={`${vt?.ppv ? "validation; " : ""}test ${op ? pctCi(op.ci.ppv) : "—"}`}
      />
    </dl>
  );
}

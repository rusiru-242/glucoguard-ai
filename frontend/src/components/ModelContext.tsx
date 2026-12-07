/**
 * Threshold and population context for one model, from /models and /models/{id}/evaluation.
 * Every number is read from the API (Phase 07 evaluation files); nothing is computed here
 * beyond formatting.
 */
import { useEvaluation, useModels } from "@/api/hooks";
import { pct, pctCi } from "@/lib/format";
import { outcomeText } from "@/lib/models";

export function ModelContext({
  modelId,
  label,
  threshold,
  point = "primary",
}: {
  modelId: string;
  label: string;
  threshold: number | null;
  point?: "primary" | "capacity";
}) {
  const models = useModels();
  const evaluation = useEvaluation(modelId);
  const info = models.data?.models.find((m) => m.id === modelId);
  const validation = (info?.validation ?? {}) as Record<string, unknown>;
  const valPrev = typeof validation.prevalence === "number" ? validation.prevalence : null;
  const ev = evaluation.data;
  const op = ev?.operating_points[point];
  const vt = ev?.val_vs_test.metrics;
  const outcome = outcomeText(label);
  return (
    <dl
      className="grid gap-x-6 gap-y-2 text-body-md sm:grid-cols-2"
      data-testid={`context-${modelId}`}
    >
      <div>
        <dt className="text-muted">Population baseline</dt>
        <dd>
          {valPrev !== null ? `${pct(valPrev)} of the validation sample` : "—"}
          {ev ? ` · ${pct(ev.summary.prevalence)} of the test sample` : ""} had {outcome}.
        </dd>
      </div>
      <div>
        <dt className="text-muted">Threshold</dt>
        <dd>
          {threshold !== null ? pct(threshold) : "—"}
          {point === "primary" ? (
            <>
              {" "}
              — chosen on validation data to catch at least 80% of people with {outcome}, so many
              people are flagged
              {op ? ` (${pct(op.flagged_share)} of the test sample)` : ""}.
            </>
          ) : (
            <> — the top 20% of estimated risk.</>
          )}
        </dd>
      </div>
      <div>
        <dt className="text-muted">Sensitivity at this threshold</dt>
        <dd>
          {point === "primary" && vt?.sensitivity
            ? `validation ${pct(vt.sensitivity.validation)} · `
            : ""}
          test {op ? pctCi(op.ci.sensitivity) : "—"}
        </dd>
      </div>
      <div>
        <dt className="text-muted">PPV (flagged who had {outcome})</dt>
        <dd>
          {point === "primary" && vt?.ppv ? `validation ${pct(vt.ppv.validation)} · ` : ""}
          test {op ? pctCi(op.ci.ppv) : "—"}
        </dd>
      </div>
    </dl>
  );
}

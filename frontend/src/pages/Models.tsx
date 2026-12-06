/**
 * Model performance dashboard. Every number comes from the API (/models and the Phase 07
 * dashboard JSON it serves); model cards are the generated markdown files bundled at build time.
 */
import { AlertTriangle, Flag } from "lucide-react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useMemo, useState } from "react";
import { useEvaluation, useGlobalExplanation, useModels } from "@/api/hooks";
import type { Ci, Evaluation, GlobalExplanation, ModelInfo } from "@/api/types";
import {
  CalibrationChart,
  DecisionCurveChart,
  PrChart,
  RocChart,
} from "@/components/charts/Curves";
import { ProblemAlert } from "@/components/ProblemAlert";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, Td, Th } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import cards from "@/generated/model_cards.json";
import { ci, humanize, MODEL_TYPE, num, pct, pctCi } from "@/lib/format";
import { GROUP_LABEL, modelTitle, outcomeText, VARIABLE_LABEL } from "@/lib/models";

const MODEL_CARDS = (cards as { cards: Record<string, string> }).cards;

const METRIC_LABEL: Record<string, string> = {
  roc_auc: "ROC-AUC",
  pr_auc: "PR-AUC",
  brier: "Brier score (lower is better)",
  sensitivity: "Sensitivity",
  specificity: "Specificity",
  ppv: "PPV",
  npv: "NPV",
};

function ValVsTest({ ev }: { ev: Evaluation }) {
  const m = ev.val_vs_test.metrics;
  const testCi: Record<string, Ci | undefined> = {
    roc_auc: ev.summary.roc_auc,
    pr_auc: ev.summary.pr_auc,
    ...Object.fromEntries(
      Object.entries(ev.operating_points.primary?.ci ?? {}).map(([k, v]) => [k, v]),
    ),
  };
  return (
    <Table data-testid="val-vs-test">
      <caption className="mb-2 text-left text-sm text-muted">
        Validation vs held-out test at the validation threshold ({num(ev.val_vs_test.threshold, 4)}
        ). Test values carry 95% bootstrap intervals; “Drop” is validation − test with its interval.
      </caption>
      <thead>
        <tr>
          <Th>Metric</Th>
          <Th>Validation</Th>
          <Th>Test (95% CI)</Th>
          <Th>Drop (95% CI)</Th>
        </tr>
      </thead>
      <tbody>
        {Object.entries(m).map(([k, v]) => (
          <tr key={k}>
            <Td>{METRIC_LABEL[k] ?? humanize(k)}</Td>
            <Td className="tabular-nums">{num(v.validation)}</Td>
            <Td className="tabular-nums">{testCi[k] ? ci(testCi[k]) : num(v.test)}</Td>
            <Td className="tabular-nums">
              {num(v.drop)} ({num(v.low)} to {num(v.high)})
              {k === "roc_auc" && ev.val_vs_test.roc_auc_drop_flagged ? (
                <Badge className="ml-2" data-flag="drop">
                  <Flag className="size-3" aria-hidden /> flagged
                </Badge>
              ) : null}
            </Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

function Confusion({ ev }: { ev: Evaluation }) {
  const op = ev.operating_points.primary;
  const cm = ev.confusion_matrices.primary;
  if (!op || !cm) return null;
  const cell = (label: string, n: number, kind: string) => (
    <td className="border border-border p-3 text-center" data-cell={kind}>
      <span className="block text-xs text-muted">{label}</span>
      <span className="text-lg font-semibold tabular-nums">{n.toLocaleString()}</span>
    </td>
  );
  return (
    <div className="space-y-2" data-testid="confusion">
      <table className="border-collapse text-sm">
        <caption className="mb-2 text-left text-sm font-semibold">
          Confusion matrix at the primary threshold ({num(op.threshold, 4)}), test split
        </caption>
        <thead>
          <tr>
            <td />
            <th scope="col" className="p-2 text-xs font-medium">
              Outcome present
            </th>
            <th scope="col" className="p-2 text-xs font-medium">
              Outcome absent
            </th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row" className="p-2 text-left text-xs font-medium">
              Flagged
            </th>
            {cell("True positives", cm.tp, "tp")}
            {cell("False positives", cm.fp, "fp")}
          </tr>
          <tr>
            <th scope="row" className="p-2 text-left text-xs font-medium">
              Not flagged
            </th>
            {cell("False negatives", cm.fn, "fn")}
            {cell("True negatives", cm.tn, "tn")}
          </tr>
        </tbody>
      </table>
      <p className="text-sm text-muted">
        Sensitivity {pctCi(op.ci.sensitivity)}, PPV {pctCi(op.ci.ppv)}, specificity{" "}
        {pctCi(op.ci.specificity)}. {pct(op.flagged_share)} of the test sample is flagged.
      </p>
      {ev.operating_points.capacity ? (
        <p className="text-sm text-muted">
          Capacity point (top 20% of predicted risk, threshold{" "}
          {num(ev.operating_points.capacity.threshold, 4)}): sensitivity{" "}
          {pctCi(ev.operating_points.capacity.ci.sensitivity)}, PPV{" "}
          {pctCi(ev.operating_points.capacity.ci.ppv)}.
        </p>
      ) : null}
    </div>
  );
}

function Subgroups({ ev }: { ev: Evaluation }) {
  return (
    <div className="space-y-2">
      <p className="text-sm text-muted">
        Rows are flagged when ROC-AUC is more than 0.05 below the overall value with at least 30
        positives. Small groups have wide uncertainty.
      </p>
      <Table data-testid="subgroups">
        <thead>
          <tr>
            <Th>Variable</Th>
            <Th>Group</Th>
            <Th>Rows</Th>
            <Th>Positives</Th>
            <Th>ROC-AUC</Th>
            <Th>Gap to overall</Th>
            <Th>Mean predicted / observed</Th>
            <Th>Flag</Th>
          </tr>
        </thead>
        <tbody>
          {ev.subgroups.map((s) => (
            <tr
              key={`${s.variable}=${s.group}`}
              data-flagged={s.flagged}
              className={
                s.flagged ? "bg-[color-mix(in_oklab,var(--status-warning)_12%,transparent)]" : ""
              }
            >
              <Td>{VARIABLE_LABEL[s.variable] ?? humanize(s.variable)}</Td>
              <Td>{GROUP_LABEL[s.group] ?? humanize(s.group)}</Td>
              <Td className="tabular-nums">{s.n.toLocaleString()}</Td>
              <Td className="tabular-nums">{s.positives.toLocaleString()}</Td>
              <Td className="tabular-nums">{num(s.roc_auc)}</Td>
              <Td className="tabular-nums">{num(s.gap_to_overall)}</Td>
              <Td className="tabular-nums">
                {pct(s.mean_predicted)} / {pct(s.observed)}
              </Td>
              <Td>
                {s.flagged ? (
                  <span className="inline-flex items-center gap-1 font-medium">
                    <AlertTriangle className="size-4 text-warning" aria-hidden /> Flagged
                  </span>
                ) : s.too_few_positives ? (
                  <span className="text-muted">Too few positives</span>
                ) : (
                  <span className="text-muted">—</span>
                )}
              </Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}

function Candidates({ ev }: { ev: Evaluation }) {
  return (
    <div className="space-y-2">
      <p className="text-sm text-muted">
        Every pre-registered candidate, refitted and scored once on the test split. The selection
        was made on training cross-validation before any test result was seen; test results did not
        change it.
      </p>
      <Table data-testid="candidates">
        <thead>
          <tr>
            <Th>Candidate</Th>
            <Th>CV mean (train)</Th>
            <Th>Validation ROC-AUC</Th>
            <Th>Test ROC-AUC (95% CI)</Th>
            <Th>Test PR-AUC (95% CI)</Th>
            <Th>Test Brier</Th>
          </tr>
        </thead>
        <tbody>
          {ev.candidates.map((c) => (
            <tr key={c.model} data-selected={c.selected}>
              <Td>
                {MODEL_TYPE[c.model] ?? c.model}
                {c.selected ? <Badge className="ml-2">Selected</Badge> : null}
              </Td>
              <Td className="tabular-nums">{num(c.cv_mean_primary_train)}</Td>
              <Td className="tabular-nums">{num(c.validation_roc_auc)}</Td>
              <Td className="tabular-nums">{ci(c.test_roc_auc)}</Td>
              <Td className="tabular-nums">{ci(c.test_pr_auc)}</Td>
              <Td className="tabular-nums">{num(c.test_brier, 4)}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}

function Tiers({ ev }: { ev: Evaluation }) {
  if (!ev.tiers) return null;
  return (
    <Table data-testid="tiers">
      <caption className="mb-2 text-left text-sm font-semibold">Risk tiers</caption>
      <thead>
        <tr>
          <Th>Tier</Th>
          <Th>Validation share</Th>
          <Th>Validation observed rate</Th>
          <Th>Test share</Th>
          <Th>Test observed rate</Th>
        </tr>
      </thead>
      <tbody>
        {ev.tiers.validation.map((v) => {
          const t = ev.tiers!.test.find((x) => x.tier === v.tier);
          return (
            <tr key={v.tier}>
              <Td>{v.name}</Td>
              <Td className="tabular-nums">{pct(v.share)}</Td>
              <Td className="tabular-nums">{pct(v.observed_rate)}</Td>
              <Td className="tabular-nums">{pct(t?.share)}</Td>
              <Td className="tabular-nums">{pct(t?.observed_rate)}</Td>
            </tr>
          );
        })}
      </tbody>
    </Table>
  );
}

/** Relative importance (% of the total mean |SHAP|), never the raw SHAP scale. */
export function GlobalImportance({ data, top = 12 }: { data: GlobalExplanation; top?: number }) {
  const total = data.features.reduce((s, f) => s + f.mean_abs_shap, 0) || 1;
  const rows = [...data.features].sort((a, b) => a.rank - b.rank).slice(0, top);
  const max = Math.max(...rows.map((f) => f.mean_abs_shap / total), 0.0001);
  return (
    <div className="space-y-2" data-testid="global-importance">
      <p className="text-sm text-muted">
        Share of the average absolute contribution across {data.shap_rows.toLocaleString()}{" "}
        validation rows (relative, so scales are comparable). Permutation rank = ROC-AUC drop when
        the feature is shuffled.
      </p>
      <ol className="space-y-1.5">
        {rows.map((f) => {
          const share = (f.mean_abs_shap / total) * 100;
          return (
            <li
              key={f.feature}
              className="grid grid-cols-[minmax(0,14rem)_1fr_auto] items-center gap-3 text-sm"
            >
              <span className="truncate" title={f.name}>
                {f.rank}. {f.name}
              </span>
              <span className="h-3 rounded-r bg-surface-muted" aria-hidden>
                <span
                  className="block h-3 rounded-r bg-[var(--series-1)]"
                  style={{ width: `${(share / 100 / max) * 100}%` }}
                />
              </span>
              <span className="tabular-nums text-muted" data-share={share.toFixed(1)}>
                {share.toFixed(1)}%{f.permutation_rank ? ` · perm. #${f.permutation_rank}` : ""}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function KidneyComparison({ models }: { models: ModelInfo[] }) {
  const reduced = models.find((m) => m.id === "module_b.kidney_reduced");
  const full = models.find((m) => m.id === "module_b.kidney");
  if (!reduced || !full) return null;
  const t = (m: ModelInfo, k: string) => (m.test as Record<string, Ci> | null)?.[k];
  return (
    <Card data-testid="kidney-comparison">
      <CardHeader>
        <CardTitle as="h3">Kidney: reduced (primary) vs full (research)</CardTitle>
        <CardDescription>
          The full model adds blood urea nitrogen (BUN) and uric acid. BUN is itself a marker of
          kidney function, so part of the full model’s higher score is measuring kidney function
          rather than predicting it from risk factors. The reduced model was named the primary
          kidney result before the test split was opened; the full model is shown for research only.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="grid gap-4 sm:grid-cols-2">
          {[reduced, full].map((m) => (
            <dl key={m.id} className="rounded-md border border-border p-4 text-sm">
              <dt className="font-semibold">{modelTitle(m.id)}</dt>
              <dd className="mt-2">Test ROC-AUC {ci(t(m, "roc_auc"))}</dd>
              <dd>Test PR-AUC {ci(t(m, "pr_auc"))}</dd>
              <dd className="text-muted">
                Served by default: {m.served_by_default ? "yes" : "no"}
              </dd>
            </dl>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function SurvivalCard({ model }: { model: ModelInfo }) {
  const v = (model.validation as { c_index?: Ci }).c_index;
  const t = (
    model.test as {
      exploratory?: { c_index?: Ci; events?: number; n?: number; horizon_calibration?: string };
    } | null
  )?.exploratory;
  return (
    <div data-testid="survival-card">
      <Alert tone="warning" title="Exploratory — not used for any claim">
        <p>
          Cardiovascular-death Cox model: few events, short follow-up on the test cycle. Validation
          C-index {ci(v)}; test C-index {ci(t?.c_index)} on {t?.events ?? "—"} deaths among{" "}
          {t?.n?.toLocaleString() ?? "—"} people.
        </p>
        {t?.horizon_calibration ? <p>Calibration: {t.horizon_calibration}.</p> : null}
        <p>Its estimates appear only in the report’s Research view.</p>
      </Alert>
    </div>
  );
}

function ModelPanel({ model, models }: { model: ModelInfo; models: ModelInfo[] }) {
  const ev = useEvaluation(model.evaluation_available ? model.id : null);
  const gl = useGlobalExplanation(model.global_explanation_available ? model.id : null);
  const card = MODEL_CARDS[model.id];
  if (ev.isError) return <ProblemAlert error={ev.error} />;
  if (!ev.data) return <p className="text-sm text-muted">Loading evaluation…</p>;
  const e = ev.data;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge>{humanize(model.role)}</Badge>
        <span>{MODEL_TYPE[e.selected_model] ?? e.selected_model}</span>
        <span className="text-muted">· {e.calibration_method} calibration</span>
        <span className="text-muted">
          · test n {e.summary.n.toLocaleString()}, {e.summary.positives.toLocaleString()} with{" "}
          {outcomeText(e.label)} (prevalence {pct(e.summary.prevalence)})
        </span>
      </div>
      {e.calibration.flags.length ? (
        <Alert tone="warning" title="Calibration flags">
          <ul className="list-disc pl-5">
            {e.calibration.flags.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        </Alert>
      ) : null}
      {model.id === "module_b.kidney_reduced" || model.id === "module_b.kidney" ? (
        <KidneyComparison models={models} />
      ) : null}
      <Card>
        <CardHeader>
          <CardTitle as="h3">Validation vs test</CardTitle>
        </CardHeader>
        <CardContent>
          <ValVsTest ev={e} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle as="h3">Curves (test split)</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-6 md:grid-cols-2">
          <RocChart ev={e} />
          <PrChart ev={e} />
          <CalibrationChart ev={e} />
          <DecisionCurveChart ev={e} />
        </CardContent>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle as="h3">Operating point</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <Confusion ev={e} />
            <Tiers ev={e} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle as="h3">Global feature importance</CardTitle>
          </CardHeader>
          <CardContent>
            {gl.data ? (
              <GlobalImportance data={gl.data} />
            ) : gl.isError ? (
              <ProblemAlert error={gl.error} />
            ) : (
              <p className="text-sm text-muted">Loading…</p>
            )}
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle as="h3">Subgroups (test split)</CardTitle>
        </CardHeader>
        <CardContent>
          <Subgroups ev={e} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle as="h3">All candidates</CardTitle>
        </CardHeader>
        <CardContent>
          <Candidates ev={e} />
        </CardContent>
      </Card>
      {card ? (
        <Card>
          <CardHeader>
            <CardTitle as="h3">Model card</CardTitle>
          </CardHeader>
          <CardContent>
            <details>
              <summary className="cursor-pointer text-sm font-medium">Show the model card</summary>
              <div className="prose-card mt-3 space-y-2 text-sm" data-testid="model-card">
                <Markdown remarkPlugins={[remarkGfm]}>{card}</Markdown>
              </div>
            </details>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

export function ModelsPage() {
  const models = useModels();
  const list = useMemo(() => models.data?.models ?? [], [models.data]);
  const tabs = list.filter((m) => m.evaluation_available);
  const survival = list.find((m) => m.role === "exploratory");
  const [tab, setTab] = useState<string | null>(null);
  const active = tab ?? tabs[0]?.id ?? "";

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-bold">Model performance</h1>
        <p className="max-w-3xl text-muted">
          Results on held-out test data that was opened once, after every model, threshold and
          analysis plan was fixed. These describe how the models ranked people in research data;
          they are not diagnostic accuracy.
        </p>
      </header>
      {models.isError ? <ProblemAlert error={models.error} /> : null}
      {!models.data && !models.isError ? <p className="text-muted">Loading models…</p> : null}
      {tabs.length ? (
        <Tabs value={active} onValueChange={setTab}>
          <TabsList aria-label="Models" className="flex-wrap">
            {tabs.map((m) => (
              <TabsTrigger key={m.id} value={m.id}>
                {modelTitle(m.id)}
              </TabsTrigger>
            ))}
          </TabsList>
          {tabs.map((m) => (
            <TabsContent key={m.id} value={m.id} className="mt-6">
              {m.id === active ? <ModelPanel model={m} models={list} /> : null}
            </TabsContent>
          ))}
        </Tabs>
      ) : null}
      {survival ? <SurvivalCard model={survival} /> : null}
    </div>
  );
}

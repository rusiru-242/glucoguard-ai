import { FlaskConical, Printer, Stethoscope, TestTube2 } from "lucide-react";
import { Link } from "react-router";
import { useEvaluation, useResearchComplications } from "@/api/hooks";
import type {
  Complication,
  Complications,
  EarlyDetection,
  ExploratoryMortality,
  Readmission,
  Status,
} from "@/api/types";
import { ExplanationPanel } from "@/components/ExplanationPanel";
import { ModelContext } from "@/components/ModelContext";
import { ProblemAlert } from "@/components/ProblemAlert";
import { BANNER_TEXT, DEMO_TEXT } from "@/components/ResearchBanner";
import { RiskBadge } from "@/components/RiskBadge";
import { riskLevel } from "@/lib/risk";
import { StatusBadge } from "@/components/StatusBadge";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { pct, withoutPrototypeNotice } from "@/lib/format";
import { COMPLICATION_TITLE, modelIdFromVersion, outcomeText } from "@/lib/models";
import { toModuleBInput } from "@/lib/payload";
import { useAssessment } from "@/state/assessment";
import { useState } from "react";

function Reasons({ status, reasons }: { status: Status; reasons: string[] }) {
  if (status === "ok" || !reasons.length) return null;
  return (
    <ul className="list-disc space-y-1 pl-5 text-sm text-muted" aria-label="Reasons">
      {reasons.map((r) => (
        <li key={r}>{r}</li>
      ))}
    </ul>
  );
}

function Estimate({ probability, category }: { probability: number; category: string }) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <RiskBadge category={category} size="lg" />
      <p className="text-sm">
        Estimated probability <strong className="text-base">{pct(probability)}</strong>
      </p>
    </div>
  );
}

function ModuleCard({
  code,
  title,
  status,
  disclaimer,
  icon: Icon,
  children,
}: {
  code: string;
  title: string;
  status: Status;
  disclaimer?: string | undefined;
  icon: typeof Stethoscope;
  children?: React.ReactNode;
}) {
  return (
    <Card data-testid={`module-card-${code}`}>
      <CardHeader className="print-keep-with-next">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-2">
            <Icon className="size-5 text-primary" aria-hidden />
            <CardTitle as="h2">
              Module {code} · {title}
            </CardTitle>
          </div>
          <StatusBadge status={status} />
        </div>
        {disclaimer ? (
          <CardDescription>
            <span className="no-print">{disclaimer}</span>
            <span className="print-only-inline">{withoutPrototypeNotice(disclaimer)}</span>
          </CardDescription>
        ) : null}
      </CardHeader>
      <CardContent className="space-y-5">{children}</CardContent>
    </Card>
  );
}

function EarlyDetectionCard({ r }: { r: EarlyDetection }) {
  const modelId = modelIdFromVersion(r.model_version) ?? "module_a.elevated_risk";
  return (
    <ModuleCard
      code="A"
      title="Early detection"
      status={r.status}
      disclaimer={r.disclaimer}
      icon={Stethoscope}
    >
      <Reasons status={r.status} reasons={r.reasons} />
      {r.status === "ok" && r.probability !== null && r.risk_category ? (
        <>
          <Estimate probability={r.probability} category={r.risk_category} />
          <p className="text-sm">Estimated chance of {outcomeText("elevated_risk")}.</p>
          <ModelContext modelId={modelId} label="elevated_risk" threshold={r.threshold} />
          {r.recommend_lab_test ? (
            <Alert
              tone="info"
              title={r.recommend_lab_test_text ?? "Consider an HbA1c or fasting glucose test"}
            >
              Shown because the lab-test prompt model’s estimated chance of{" "}
              {outcomeText("undiagnosed_diabetes")} ({pct(r.undiagnosed_diabetes_probability)}) is
              at or above its threshold ({pct(r.undiagnosed_diabetes_threshold)}). It is a prompt to
              test, not a diabetes prediction.
            </Alert>
          ) : null}
          {r.explanation ? <ExplanationPanel explanation={r.explanation} /> : null}
          {r.lab_test_explanation ? (
            <details className="no-print">
              <summary className="cursor-pointer text-sm font-medium">
                Factors behind the lab-test prompt
              </summary>
              <div className="mt-3">
                <ExplanationPanel
                  explanation={r.lab_test_explanation}
                  title="Lab-test prompt model"
                />
              </div>
            </details>
          ) : null}
        </>
      ) : null}
    </ModuleCard>
  );
}

function ComplicationBlock({ name, c }: { name: string; c: Complication }) {
  const modelId = modelIdFromVersion(c.model_version);
  const ok = c.status === "ok" && c.probability !== null && c.risk_category;
  return (
    <section
      className="space-y-4 rounded-md border border-border p-4"
      data-testid={`complication-${name}`}
      aria-label={COMPLICATION_TITLE[name] ?? name}
    >
      {/* printed together: the sub-card header and its first lines */}
      <div className="space-y-4 print-avoid-break">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">
            {COMPLICATION_TITLE[name] ?? name}
            {c.research_model ? (
              <Badge className="ml-2 border-warning/60 text-warning">
                <FlaskConical aria-hidden /> Research model
              </Badge>
            ) : null}
          </h3>
          <StatusBadge status={c.status} />
        </div>
        <Reasons status={c.status} reasons={c.reasons} />
        {c.notes?.length ? <p className="text-xs text-muted">{c.notes.join(" ")}</p> : null}
        {ok ? (
          <>
            <Estimate probability={c.probability!} category={c.risk_category!} />
            <p className="text-sm">
              Estimated chance of {outcomeText(c.label)} (an association at the survey visit, not a
              forecast).
            </p>
          </>
        ) : null}
      </div>
      {ok && modelId ? (
        <ModelContext modelId={modelId} label={c.label} threshold={c.threshold} />
      ) : null}
      {ok && c.explanation ? <ExplanationPanel explanation={c.explanation} /> : null}
    </section>
  );
}

function ComplicationsCard({ r, research }: { r: Complications; research: Complications | null }) {
  const comps = Object.entries(r.complications);
  return (
    <ModuleCard
      code="B"
      title="Complication risk"
      status={r.status}
      disclaimer={r.disclaimer}
      icon={TestTube2}
    >
      <Reasons status={r.status} reasons={r.reasons} />
      {comps.map(([name, c]) => (
        <ComplicationBlock key={name} name={name} c={c} />
      ))}
      {research ? <ResearchBlock research={research} /> : null}
    </ModuleCard>
  );
}

function ResearchBlock({ research }: { research: Complications }) {
  const full = research.complications.kidney_full;
  const mortality: ExploratoryMortality | undefined =
    research.exploratory?.cardiovascular_mortality;
  return (
    <div
      className="space-y-4 rounded-md border-2 border-dashed border-warning/60 p-4"
      data-testid="research-view"
    >
      <p className="flex items-center gap-2 text-sm font-semibold">
        <FlaskConical className="size-4 text-warning" aria-hidden /> Research view — exploratory and
        research models (not part of the standard report)
      </p>
      {full ? <ComplicationBlock name="kidney_full" c={full} /> : null}
      {mortality ? (
        <section
          className="space-y-2 rounded-md border border-border p-4"
          data-testid="exploratory-mortality"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold">
              Cardiovascular death within {mortality.horizon_months / 12} years{" "}
              <Badge className="ml-1 border-warning/60 text-warning">EXPLORATORY</Badge>
            </h3>
            <StatusBadge status={mortality.status} />
          </div>
          {mortality.status === "ok" && mortality.probability !== null ? (
            <p className="text-sm">
              Estimated probability <strong>{pct(mortality.probability)}</strong> (Cox model;
              trained on {mortality.events.train} cardiovascular deaths).
            </p>
          ) : (
            <Reasons status={mortality.status} reasons={mortality.reasons} />
          )}
          {mortality.notes.map((n) => (
            <p key={n} className="text-xs text-muted">
              {n}
            </p>
          ))}
        </section>
      ) : null}
    </div>
  );
}

const TIERS = ["Lower risk", "Average risk", "High risk"] as const;

function ReadmissionCard({ r }: { r: Readmission }) {
  const modelId = modelIdFromVersion(r.model_version) ?? "module_c.readmit_30d";
  const ev = useEvaluation(r.status === "ok" ? modelId : null);
  const valTiers = ev.data?.tiers?.validation;
  return (
    <ModuleCard
      code="C"
      title="30-day readmission"
      status={r.status}
      disclaimer={r.disclaimer}
      icon={Stethoscope}
    >
      <Reasons status={r.status} reasons={r.reasons} />
      {r.status === "ok" && r.probability !== null && r.risk_category ? (
        <>
          <Estimate probability={r.probability} category={r.risk_category} />
          <ol className="grid gap-2 sm:grid-cols-3" aria-label="Risk tiers">
            {TIERS.map((t) => {
              const current = t === r.risk_category;
              const row = valTiers?.find((x) => x.name === t);
              return (
                <li
                  key={t}
                  aria-current={current ? "true" : undefined}
                  className={`rounded-md border p-3 text-sm ${current ? "border-2 border-fg" : "border-border opacity-80"}`}
                >
                  <RiskBadge category={t} />
                  {current ? (
                    <span className="ml-2 text-xs font-semibold">← this patient</span>
                  ) : null}
                  <p className="mt-2 text-xs text-muted">
                    {row
                      ? `${pct(row.share)} of validation encounters; ${pct(row.observed_rate)} were readmitted.`
                      : riskLevel(t) === 1
                        ? "Below the primary threshold."
                        : riskLevel(t) === 2
                          ? "Between the primary threshold and the top 20%."
                          : "Top 20% of estimated risk."}
                  </p>
                </li>
              );
            })}
          </ol>
          <p className="text-sm">
            <strong>Top 20% flag:</strong>{" "}
            {r.in_top_20_percent
              ? "Yes — this estimate is in the top 20% of estimated readmission risk."
              : "No — this estimate is not in the top 20%."}
          </p>
          <ModelContext modelId={modelId} label="readmit_30d" threshold={r.primary_threshold} />
          <details>
            <summary className="cursor-pointer text-sm font-medium">
              Top-20% (capacity) operating point
            </summary>
            <div className="mt-3">
              <ModelContext
                modelId={modelId}
                label="readmit_30d"
                threshold={r.capacity_threshold}
                point="capacity"
              />
            </div>
          </details>
          {r.notes?.length ? <p className="text-xs text-muted">{r.notes.join(" ")}</p> : null}
          {r.explanation ? <ExplanationPanel explanation={r.explanation} /> : null}
        </>
      ) : null}
    </ModuleCard>
  );
}

export function ReportPage() {
  const { result, request, receivedAt } = useAssessment();
  const [researchView, setResearchView] = useState(false);
  const bDiagnosed = result?.modules.complications.status === "ok";
  const research = useResearchComplications(
    request ? toModuleBInput(request) : null,
    researchView && bDiagnosed,
  );

  if (!result) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">Patient report</h1>
        <Alert tone="info" title="No report yet">
          Reports are kept in this tab’s memory only.{" "}
          <Link to="/assess" className="text-primary underline">
            Start an assessment
          </Link>{" "}
          to create one.
        </Alert>
      </div>
    );
  }

  const m = result.modules;
  return (
    <article className="space-y-6" aria-labelledby="report-h">
      <div className="print-only space-y-1 border-b border-border pb-2 text-sm">
        <p className="font-semibold">
          GlucoGuard AI · {BANNER_TEXT} {DEMO_TEXT}
        </p>
        <p className="text-xs">{withoutPrototypeNotice(result.disclaimer)}</p>
      </div>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 id="report-h" className="text-2xl font-bold">
            Patient report
          </h1>
          <p className="text-sm text-muted">
            {result.patient_id ? `Patient ID ${result.patient_id} · ` : ""}
            Generated {receivedAt?.toLocaleString() ?? ""}
          </p>
        </div>
        <div className="no-print flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 text-sm" htmlFor="research-toggle">
            <Switch id="research-toggle" checked={researchView} onCheckedChange={setResearchView} />
            Research view
          </label>
          <Button variant="outline" onClick={() => window.print()}>
            <Printer aria-hidden /> Print / Save as PDF
          </Button>
        </div>
      </header>

      <Alert tone="warning" title={BANNER_TEXT} className="no-print">
        {result.disclaimer}
      </Alert>

      {researchView && !bDiagnosed ? (
        <p className="text-sm text-muted no-print">
          The research models (full kidney model, exploratory cardiovascular-mortality model) apply
          only when Module B ran.
        </p>
      ) : null}
      {researchView && research.isError ? <ProblemAlert error={research.error} /> : null}

      <EarlyDetectionCard r={m.early_detection} />
      <ComplicationsCard
        r={m.complications}
        research={researchView && research.data ? research.data : null}
      />
      <ReadmissionCard r={m.readmission} />

      <footer className="space-y-2 border-t border-border pt-4 text-xs text-muted print-avoid-break">
        <p className="font-semibold">Model versions</p>
        <ul className="grid gap-x-6 sm:grid-cols-2">
          {Object.entries(result.model_versions).map(([k, v]) => (
            <li key={k} className="font-mono">
              {k}: {v}
            </li>
          ))}
        </ul>
        <p>
          Explanations show how much of each model’s estimate a factor accounts for (its share), not
          a change in risk, and not the cause of any condition. {BANNER_TEXT}
        </p>
      </footer>
    </article>
  );
}

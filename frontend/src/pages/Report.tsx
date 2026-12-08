/**
 * The patient report: on screen and as a printed A4 report (Download PDF -> the browser's print
 * dialog). Built only from what is in memory: the form values the report was made from (the
 * request) and the API response. Printing sends nothing; the "Prepared for" label and the report
 * ID never leave the browser.
 *
 * Printed layout: running header / footer on every page (components/report/PrintPageStyle),
 * page 1 summary (at a glance, data completeness), information provided, module details, and
 * "How to read this report" last.
 */
import {
  Bookmark,
  BookmarkCheck,
  Download,
  FilePlus2,
  FlaskConical,
  History,
  Pencil,
  Stethoscope,
  TestTube2,
  Trash2,
} from "lucide-react";
import { useEffect, useId } from "react";
import { Link, useNavigate } from "react-router";
import { useEvaluation, useModels, useResearchComplications } from "@/api/hooks";
import type {
  Complication,
  Complications,
  EarlyDetection,
  ExploratoryMortality,
  Readmission,
  Status,
} from "@/api/types";
import { ExplanationPanel } from "@/components/ExplanationPanel";
import { Logo } from "@/components/Logo";
import { ModelContext } from "@/components/ModelContext";
import { ProblemAlert } from "@/components/ProblemAlert";
import { DEMO_TEXT } from "@/components/ResearchBanner";
import { RiskBadge } from "@/components/RiskBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { HowToRead } from "@/components/report/HowToRead";
import { InformationProvided } from "@/components/report/InformationProvided";
import { PatientHistorySection } from "@/components/report/PatientHistorySection";
import { PrintPageStyle } from "@/components/report/PrintPageStyle";
import { SavedBatchReports } from "@/components/report/SavedBatchReports";
import { AtAGlance, Completeness } from "@/components/report/Summary";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { pct, withoutPrototypeNotice } from "@/lib/format";
import { COMPLICATION_TITLE, modelIdFromVersion, outcomeText } from "@/lib/models";
import { fromCombinedInput, toModuleBInput } from "@/lib/payload";
import { missingRequired, RESEARCH_REQUIRED, type RequiredField } from "@/lib/required";
import { baselineOf, COMPLICATIONS, generatedText, pdfFileName, reasonText } from "@/lib/report";
import { riskLevel } from "@/lib/risk";
import { useAssessment } from "@/state/assessment";

function Reasons({
  status,
  reasons,
  module,
}: {
  status: Status;
  reasons: string[];
  module?: "A" | "B" | "C";
}) {
  if (status === "ok" || !reasons.length) return null;
  return (
    <ul className="list-disc space-y-1 pl-5 text-body-md text-muted" aria-label="Reasons">
      {reasons.map((r) => (
        <li key={r} title={r}>
          {reasonText(r, module)}
        </li>
      ))}
    </ul>
  );
}

/**
 * Probability on a 0-100 % track: the estimate as a filled bar, the threshold as a solid mark
 * (label above) and the population baseline as a dashed mark (label below). Decorative: the
 * numbers are written next to it and in the context grid.
 */
function Gauge({
  probability,
  threshold,
  baseline,
}: {
  probability: number;
  threshold?: number | null;
  baseline?: number | null;
}) {
  const pos = (v: number) => `${Math.max(0, Math.min(100, v * 100))}%`;
  return (
    <div aria-hidden className="pt-5 pb-5" data-testid="gauge">
      <div className="relative">
        {threshold != null ? (
          <span
            className="absolute -top-5 -translate-x-1/2 text-label-sm whitespace-nowrap text-fg tabular-nums"
            style={{ left: pos(threshold) }}
          >
            Threshold {pct(threshold)}
          </span>
        ) : null}
        <div className="relative h-3 rounded-full border border-border bg-surface-container">
          <div
            className="absolute inset-y-0 left-0 rounded-full bg-primary"
            style={{ width: pos(probability) }}
          />
          {baseline != null ? (
            <div
              className="absolute -top-1.5 -bottom-1.5 w-0 border-l-2 border-dashed border-fg"
              style={{ left: pos(baseline) }}
              data-marker="baseline"
            />
          ) : null}
          {threshold != null ? (
            <div
              className="absolute -top-1.5 -bottom-1.5 w-[3px] -translate-x-1/2 rounded-full bg-fg"
              style={{ left: pos(threshold) }}
              data-marker="threshold"
            />
          ) : null}
        </div>
        {baseline != null ? (
          <span
            className="absolute top-5 -translate-x-1/2 text-label-sm whitespace-nowrap text-muted tabular-nums"
            style={{ left: pos(baseline) }}
          >
            Baseline {pct(baseline)}
          </span>
        ) : null}
      </div>
    </div>
  );
}

function Estimate({
  probability,
  category,
  threshold,
  modelId,
}: {
  probability: number;
  category: string;
  threshold?: number | null;
  modelId: string | null;
}) {
  const models = useModels();
  const baseline = modelId ? baselineOf(models.data?.models, modelId) : null;
  return (
    <div className="space-y-2 rounded-xl bg-surface-muted p-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <RiskBadge category={category} size="lg" />
        <p className="text-body-md text-muted">
          Estimated probability{" "}
          <strong className="text-headline-md text-fg tabular-nums">{pct(probability)}</strong>
        </p>
      </div>
      <Gauge probability={probability} threshold={threshold} baseline={baseline} />
    </div>
  );
}

const MODULE_STEP = { A: "Detect", B: "Protect", C: "Predict" } as const;

function ModuleCard({
  code,
  title,
  status,
  disclaimer,
  icon: Icon,
  children,
}: {
  code: "A" | "B" | "C";
  title: string;
  status: Status;
  disclaimer?: string | undefined;
  icon: typeof Stethoscope;
  children?: React.ReactNode;
}) {
  return (
    // a card without an estimate is short: printed whole
    <Card
      data-testid={`module-card-${code}`}
      className={status === "ok" ? "report-card" : "report-card print-avoid-break"}
    >
      <CardHeader className="print-keep-with-next">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="flex size-11 items-center justify-center rounded-xl bg-primary-container text-on-primary-container">
              <Icon className="size-5" aria-hidden />
            </span>
            <div>
              <p className="eyebrow">{MODULE_STEP[code]}</p>
              <CardTitle as="h3" className="text-headline-sm">
                Module {code} · {title}
              </CardTitle>
            </div>
          </div>
          <StatusBadge status={status} />
        </div>
        {disclaimer ? (
          <CardDescription>{withoutPrototypeNotice(disclaimer)}</CardDescription>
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
      <Reasons status={r.status} reasons={r.reasons} module="A" />
      {r.status === "ok" && r.probability !== null && r.risk_category ? (
        <>
          <div className="space-y-3 print-avoid-break">
            <Estimate
              probability={r.probability}
              category={r.risk_category}
              threshold={r.threshold}
              modelId={modelId}
            />
            <p className="text-body-md">Estimated chance of {outcomeText("elevated_risk")}.</p>
          </div>
          <ModelContext modelId={modelId} threshold={r.threshold} />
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
              <summary className="cursor-pointer text-label-lg text-primary">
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
      className="report-subcard space-y-4 rounded-xl border border-outline-variant bg-surface p-4"
      data-testid={`complication-${name}`}
      aria-label={COMPLICATION_TITLE[name] ?? name}
    >
      {/* printed together: the sub-card header and its first lines */}
      <div className="space-y-3 print-avoid-break">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-title-lg">
            {COMPLICATION_TITLE[name] ?? name}
            {c.research_model ? (
              <Badge className="ml-2 border-warning-border bg-warning-bg text-warning">
                <FlaskConical aria-hidden /> Research model
              </Badge>
            ) : null}
          </h4>
          <StatusBadge status={c.status} />
        </div>
        <Reasons status={c.status} reasons={c.reasons} module="B" />
        {c.notes?.length ? <p className="text-body-sm text-muted">{c.notes.join(" ")}</p> : null}
        {ok ? (
          <>
            <Estimate
              probability={c.probability!}
              category={c.risk_category!}
              threshold={c.threshold}
              modelId={modelId}
            />
            <p className="text-body-md">
              Estimated chance of {outcomeText(c.label)} (an association at the survey visit, not a
              forecast).
            </p>
          </>
        ) : null}
      </div>
      {ok && modelId ? <ModelContext modelId={modelId} threshold={c.threshold} /> : null}
      {ok && c.explanation ? <ExplanationPanel explanation={c.explanation} compact /> : null}
    </section>
  );
}

function ComplicationsCard({ r, research }: { r: Complications; research: Complications | null }) {
  const order = [...COMPLICATIONS] as string[];
  const comps = Object.entries(r.complications).sort(
    ([a], [b]) => order.indexOf(a) - order.indexOf(b),
  );
  return (
    <ModuleCard
      code="B"
      title="Complication risk"
      status={r.status}
      disclaimer={r.disclaimer}
      icon={TestTube2}
    >
      <Reasons status={r.status} reasons={r.reasons} module="B" />
      {comps.length ? (
        <div className="report-grid grid gap-4 xl:grid-cols-2">
          {comps.map(([name, c]) => (
            <ComplicationBlock key={name} name={name} c={c} />
          ))}
        </div>
      ) : null}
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
      className="space-y-4 rounded-xl border-2 border-dashed border-warning-border bg-warning-bg/40 p-4"
      data-testid="research-view"
    >
      <p className="flex items-center gap-2 text-label-lg">
        <FlaskConical className="size-4 text-warning" aria-hidden /> Research view — exploratory and
        research models (not part of the standard report)
      </p>
      {full ? <ComplicationBlock name="kidney_full" c={full} /> : null}
      {mortality ? (
        <section
          className="space-y-2 rounded-xl border border-outline-variant bg-surface p-4"
          data-testid="exploratory-mortality"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-title-lg">
              Cardiovascular death within {mortality.horizon_months / 12} years{" "}
              <Badge className="ml-1 border-warning-border bg-warning-bg text-warning">
                EXPLORATORY
              </Badge>
            </h4>
            <StatusBadge status={mortality.status} />
          </div>
          {mortality.status === "ok" && mortality.probability !== null ? (
            <p className="text-body-md">
              Estimated probability <strong>{pct(mortality.probability)}</strong> (Cox model;
              trained on {mortality.events.train} cardiovascular deaths).
            </p>
          ) : (
            <Reasons status={mortality.status} reasons={mortality.reasons} module="B" />
          )}
          {mortality.notes.map((n) => (
            <p key={n} className="text-body-sm text-muted">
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
      <Reasons status={r.status} reasons={r.reasons} module="C" />
      {r.status === "ok" && r.probability !== null && r.risk_category ? (
        <>
          <div className="space-y-3 print-avoid-break">
            <Estimate
              probability={r.probability}
              category={r.risk_category}
              threshold={r.primary_threshold}
              modelId={modelId}
            />
            <ol className="grid gap-2 sm:grid-cols-3 print:grid-cols-3" aria-label="Risk tiers">
              {TIERS.map((t) => {
                const current = t === r.risk_category;
                const row = valTiers?.find((x) => x.name === t);
                return (
                  <li
                    key={t}
                    aria-current={current ? "true" : undefined}
                    data-current={current ? "true" : undefined}
                    className={`rounded-xl p-3 text-body-md ${current ? "border-[3px] border-fg bg-primary-container" : "border border-dashed border-outline-variant bg-surface"}`}
                  >
                    <RiskBadge category={t} />
                    {current ? (
                      <span className="ml-2 text-label-md text-on-primary-container">
                        ← this patient
                      </span>
                    ) : null}
                    <p
                      className={`mt-2 text-body-sm ${current ? "text-on-primary-container" : "text-muted"}`}
                    >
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
          </div>
          <p className="text-body-md">
            <strong>Top 20% flag:</strong>{" "}
            {r.in_top_20_percent
              ? "Yes — this estimate is in the top 20% of estimated readmission risk."
              : "No — this estimate is not in the top 20%."}
          </p>
          <ModelContext modelId={modelId} threshold={r.primary_threshold} />
          <details className="no-print">
            <summary className="cursor-pointer text-label-lg text-primary">
              Top-20% (capacity) operating point
            </summary>
            <div className="mt-3">
              <ModelContext modelId={modelId} threshold={r.capacity_threshold} point="capacity" />
            </div>
          </details>
          {r.notes?.length ? <p className="text-body-sm text-muted">{r.notes.join(" ")}</p> : null}
          {r.explanation ? <ExplanationPanel explanation={r.explanation} /> : null}
        </>
      ) : null}
    </ModuleCard>
  );
}

/** Download PDF: the browser's print dialog, with the document title as the suggested name. */
function printReport(fileName: string) {
  const previous = document.title;
  const restore = () => {
    document.title = previous;
    window.removeEventListener("afterprint", restore);
  };
  window.addEventListener("afterprint", restore);
  document.title = fileName;
  window.print(); // blocks until the dialog closes in Chromium; afterprint covers the others
  restore();
}

export function ReportPage() {
  const {
    result,
    request,
    receivedAt,
    reportId,
    preparedFor,
    setPreparedFor,
    researchView,
    setResearchView,
    history,
    closeActiveReport,
    loadForEdit,
    toggleSaveHistory,
    deleteHistoryEntry,
  } = useAssessment();
  const navigate = useNavigate();
  const currentEntry = history.find((e) => e.id === reportId);
  const preparedId = useId();
  const bDiagnosed = result?.modules.complications.status === "ok";
  // the research models' own inputs are asked only in Research view on the form: without
  // them the (strict) research call would be refused, so it is not made
  const researchGaps = request && researchView && bDiagnosed ? researchMissing(request) : [];
  const research = useResearchComplications(
    request ? toModuleBInput(request) : null,
    researchView && bDiagnosed && researchGaps.length === 0,
  );
  // the browser's print menu (Ctrl+P) gets the same suggested file name as the button
  const fileName = pdfFileName(result?.patient_id, receivedAt ?? new Date());
  useEffect(() => {
    if (!result) return;
    const onBefore = () => {
      if (!document.title.startsWith("GlucoGuard_Report_")) {
        const previous = document.title;
        document.title = fileName;
        window.addEventListener("afterprint", () => (document.title = previous), { once: true });
      }
    };
    window.addEventListener("beforeprint", onBefore);
    return () => window.removeEventListener("beforeprint", onBefore);
  }, [result, fileName]);

  if (!result) {
    return (
      <div className="space-y-8">
        <div className="no-print space-y-4">
          <h1 className="text-headline-lg">Reports</h1>
          {history.length === 0 ? (
            <Alert tone="info" title="No report yet">
              Patient reports and batch reports saved to your account appear here.{" "}
              <Link to="/assess" className="text-primary underline">
                Start an assessment
              </Link>{" "}
              to create a patient report.
            </Alert>
          ) : null}
        </div>
        <PatientHistorySection />
        <SavedBatchReports />
      </div>
    );
  }

  const m = result.modules;
  const generated = generatedText(receivedAt ?? new Date());
  const values = request ? fromCombinedInput(request) : null;
  const meta = [
    ["Report ID", reportId ?? "—"],
    ["Patient ID", result.patient_id ?? "not given"],
    ["Generated", generated],
  ] as const;
  return (
    <article className="report space-y-6" aria-labelledby="report-h">
      <PrintPageStyle
        reportId={reportId ?? "—"}
        patientId={result.patient_id ?? null}
        generated={generated}
      />
      <header className="space-y-4 rounded-2xl border border-outline-variant bg-surface p-6 shadow-soft print:border-0 print:p-0">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <Logo className="no-print" />
            <div>
              <h1 id="report-h" className="text-headline-md md:text-headline-lg">
                Patient report
              </h1>
              <p className="text-body-md text-muted">
                Early detection · complications · readmission
              </p>
            </div>
          </div>
          <div className="no-print flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-label-lg" htmlFor="research-toggle">
              <Switch
                id="research-toggle"
                checked={researchView}
                onCheckedChange={setResearchView}
              />
              Research view
            </label>
            <Button
              type="button"
              variant="outline"
              onClick={closeActiveReport}
              data-testid="active-report-history"
            >
              <History aria-hidden /> All reports ({history.length})
            </Button>
            <Button variant="outline" onClick={() => printReport(fileName)}>
              <Download aria-hidden /> Download PDF
            </Button>
            {reportId ? (
              <Button
                type="button"
                variant={currentEntry?.saved ? "default" : "outline"}
                onClick={() => toggleSaveHistory(reportId)}
                data-testid="active-report-save"
              >
                {currentEntry?.saved ? (
                  <>
                    <BookmarkCheck aria-hidden /> Saved
                  </>
                ) : (
                  <>
                    <Bookmark aria-hidden /> Save
                  </>
                )}
              </Button>
            ) : null}
            {reportId ? (
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  loadForEdit(reportId);
                  navigate("/assess");
                }}
                data-testid="active-report-edit"
              >
                <Pencil aria-hidden /> Edit / Continue
              </Button>
            ) : null}
            <Button asChild>
              <Link to="/assess">
                <FilePlus2 aria-hidden /> Back to the form
              </Link>
            </Button>
            {reportId ? (
              <Button
                type="button"
                variant="ghost"
                aria-label="Delete this report"
                onClick={() => deleteHistoryEntry(reportId)}
                data-testid="active-report-delete"
              >
                <Trash2 aria-hidden />
              </Button>
            ) : null}
          </div>
        </div>
        <dl className="grid gap-x-6 gap-y-1 text-body-md sm:grid-cols-2 lg:grid-cols-4 print:grid-cols-4">
          {meta.map(([k, v]) => (
            <div key={k}>
              <dt className="text-label-sm text-muted">{k}</dt>
              <dd
                className={
                  k === "Generated" ? "text-body-md" : "font-mono text-mono-sm break-words"
                }
                data-testid={`meta-${k}`}
              >
                {v}
              </dd>
            </div>
          ))}
          <div>
            <dt className="text-label-sm text-muted">
              <label htmlFor={preparedId}>Prepared for</label>
              <span className="no-print"> (printed only, never sent)</span>
            </dt>
            <dd>
              <Input
                id={preparedId}
                className="no-print h-8"
                value={preparedFor}
                maxLength={80}
                autoComplete="off"
                placeholder="Optional label"
                onChange={(e) => setPreparedFor(e.target.value)}
              />
              <span className="print-only-inline" data-testid="prepared-for-print">
                {preparedFor.trim() || "—"}
              </span>
            </dd>
          </div>
        </dl>
        <p className="text-body-sm text-warning" data-testid="report-demo-notice">
          {DEMO_TEXT}
        </p>
      </header>

      <section aria-label="Summary" className="space-y-6" data-testid="report-summary">
        <AtAGlance result={result} />
        {values ? <Completeness result={result} values={values} research={researchView} /> : null}
      </section>

      {values ? (
        <InformationProvided values={values} result={result} research={researchView} />
      ) : null}

      <section aria-labelledby="details-h" className="space-y-6">
        <h2 id="details-h" className="text-headline-sm text-fg">
          Module details
        </h2>
        {researchView && !bDiagnosed ? (
          <p className="text-body-md text-muted no-print">
            The research models (full kidney model, exploratory cardiovascular-mortality model)
            apply only when Module B ran.
          </p>
        ) : null}
        {researchGaps.length ? (
          <div className="no-print" data-testid="research-missing">
            <Alert tone="warning" title="Research models not run">
              They need {researchGaps.map((f) => f.label).join(", ")}, which were not entered. Turn
              on Research view on the{" "}
              <Link to="/assess" className="underline">
                assessment form
              </Link>
              , fill them in and generate the report again.
            </Alert>
          </div>
        ) : null}
        {researchView && research.isError ? <ProblemAlert error={research.error} /> : null}
        <EarlyDetectionCard r={m.early_detection} />
        <ComplicationsCard
          r={m.complications}
          research={researchView && research.data ? research.data : null}
        />
        <ReadmissionCard r={m.readmission} />
      </section>

      <HowToRead versions={result.model_versions} />

      <div className="no-print space-y-8 border-t border-border pt-6">
        <PatientHistorySection />
        <SavedBatchReports />
      </div>
    </article>
  );
}

/** Research-model inputs the report's request lacks (Module B research extras). */
function researchMissing(request: Record<string, unknown>): RequiredField[] {
  const extra = new Set((RESEARCH_REQUIRED.B?.inputs ?? []).map((i) => i.id));
  return missingRequired(fromCombinedInput(request), true, { A: false, B: true, C: false }).filter(
    (f) => extra.has(f.id),
  );
}

/**
 * Methods and limitations. Definitions and design choices are fixed text (they are decisions,
 * not results); every metric and every fairness flag is read live from /models.
 */
import { AlertTriangle } from "lucide-react";
import Markdown from "react-markdown";
import { useModels } from "@/api/hooks";
import { ProblemAlert } from "@/components/ProblemAlert";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, Td, Th } from "@/components/ui/table";
import { modelTitle, subgroupLabel } from "@/lib/models";
// single source: documentation/references.md (the list only, without its heading and note)
import referencesMd from "../../../documentation/references.md?raw";

const REFERENCES = referencesMd.slice(referencesMd.indexOf("\n- ") + 1);

function Section({
  id,
  title,
  children,
}: {
  id: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <Card id={id} className="scroll-mt-4">
      <CardHeader>
        <CardTitle as="h2" className="text-headline-sm text-primary">
          {title}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-body-md">{children}</CardContent>
    </Card>
  );
}

function FairnessFlags() {
  const models = useModels();
  if (models.isError) return <ProblemAlert error={models.error} />;
  if (!models.data) return <p className="text-muted">Loading flags…</p>;
  const rows = models.data.models.flatMap((m) => {
    const t = m.test as { flagged_subgroups?: string[]; roc_auc_drop_flagged?: boolean } | null;
    return [
      ...(t?.flagged_subgroups ?? []).map((g) => ({
        id: m.id,
        flag: `Subgroup ${subgroupLabel(g)}`,
      })),
      ...(t?.roc_auc_drop_flagged ? [{ id: m.id, flag: "Validation → test ROC-AUC drop" }] : []),
    ];
  });
  return (
    <Table data-testid="fairness-flags">
      <caption className="mb-2 text-left text-muted">
        Flags written by the evaluation pipeline on the held-out test split (subgroup ROC-AUC more
        than 0.05 below overall with at least 30 positives). Details are on the Model performance
        page.
      </caption>
      <thead>
        <tr>
          <Th>Model</Th>
          <Th>Flag</Th>
        </tr>
      </thead>
      <tbody>
        {rows.length ? (
          rows.map((r) => (
            <tr key={`${r.id}-${r.flag}`}>
              <Td>{modelTitle(r.id)}</Td>
              <Td>
                <span className="inline-flex items-center gap-1">
                  <AlertTriangle className="size-4 text-warning" aria-hidden />
                  {r.flag}
                </span>
              </Td>
            </tr>
          ))
        ) : (
          <tr>
            <Td colSpan={2}>No flags.</Td>
          </tr>
        )}
      </tbody>
    </Table>
  );
}

export function AboutPage() {
  return (
    <div className="grid items-start gap-gutter-lg lg:grid-cols-[14rem_minmax(0,1fr)]">
      <nav
        aria-label="On this page"
        className="rounded-2xl border border-outline-variant bg-surface p-5 shadow-soft lg:sticky lg:top-4"
      >
        <p className="eyebrow mb-2">Contents</p>
        <ol className="flex flex-wrap gap-x-4 gap-y-1 text-body-md lg:flex-col">
          {[
            ["datasets", "Datasets"],
            ["labels", "Labels"],
            ["splits", "Splits & pre-registration"],
            ["limitations", "Limitations & fairness"],
            ["privacy", "Privacy"],
            ["citations", "Citations"],
          ].map(([id, t], i) => (
            <li key={id}>
              <a className="block rounded-md py-1 text-primary hover:underline" href={`#${id}`}>
                {i + 1}. {t}
              </a>
            </li>
          ))}
        </ol>
      </nav>

      <div className="min-w-0 space-y-gutter-lg">
        <header className="space-y-2 rounded-2xl border border-outline-variant bg-surface p-8 shadow-soft">
          <h1 className="text-headline-md md:text-headline-lg">Methods &amp; limitations</h1>
          <p className="max-w-3xl text-body-lg text-muted">
            GlucoGuard AI is a research prototype for studying decision support in diabetes. It is
            not a medical device and must not be used to diagnose, treat or triage anyone.
          </p>
        </header>

        <Section id="datasets" title="Datasets">
          <ul className="list-disc space-y-2 pl-5">
            <li>
              <strong>Module A (early detection):</strong> CDC NHANES 2011–2018 for training and
              validation; the 2021–2023 cycle is the held-out test set. Adults aged 20+, not
              pregnant, without diagnosed diabetes or diabetes medication. The Pima Indians Diabetes
              dataset is a small external sanity check on three shared features.
            </li>
            <li>
              <strong>Module B (complications):</strong> NHANES adults with diagnosed diabetes.
              Kidney, cardiovascular and eye indicators from 2011–2018 (2017–2018 is the test
              cycle); neuropathy from the 1999–2004 monofilament exam, with a stratified random test
              split. The cardiovascular-mortality model uses the NHANES Linked Mortality Files and
              is exploratory.
            </li>
            <li>
              <strong>Module C (readmission):</strong> UCI Diabetes 130-US Hospitals (1999–2008).
              Encounters discharged to death or hospice are excluded; splits group by patient.
            </li>
          </ul>
          <p>
            NHANES is cross-sectional survey data. Module A and Module B outputs describe
            associations with a condition measured at the same visit; they do not forecast future
            disease.
          </p>
        </Section>

        <Section id="labels" title="Labels">
          <ul className="list-disc space-y-2 pl-5">
            <li>
              <strong>Module A:</strong> “elevated risk” = HbA1c ≥ 5.7%; the lab-test prompt model
              uses HbA1c ≥ 6.5%. HbA1c, glucose, insulin and every diabetes question are never model
              inputs, to avoid leakage.
            </li>
            <li>
              <strong>Module B:</strong> kidney = urine albumin-to-creatinine ratio ≥ 30 mg/g or
              eGFR (CKD-EPI 2021, race-free) &lt; 60; cardiovascular = any self-reported CHD,
              angina, heart attack, heart failure or stroke; eye = self-reported diabetic
              retinopathy; neuropathy = at least one insensate monofilament site.
            </li>
            <li>
              <strong>Module C:</strong> readmitted within 30 days (“&lt;30”) vs everything else.
            </li>
          </ul>
        </Section>

        <Section id="splits" title="Splits, pre-registration and the test lock">
          <ul className="list-disc space-y-2 pl-5">
            <li>
              Preprocessing is fitted on training data only. Module C splits are grouped by patient
              so no patient appears in two splits.
            </li>
            <li>
              Candidate models, the selection rule (cross-validation on training data, with a tie
              rule that prefers the simpler model), calibration and threshold rules were written
              into configuration files before training.
            </li>
            <li>
              Thresholds were chosen on validation data: the primary threshold is the highest one
              that catches at least 80% of validation cases, so many people are flagged. Module C
              also has a capacity point at the top 20% of predicted risk.
            </li>
            <li>
              The evaluation plan was committed before any test split was loaded, and the test
              splits were scored exactly once. No model, threshold or plan item changed afterwards.
              All pre-registered candidates are reported, not just the selected ones.
            </li>
          </ul>
        </Section>

        <Section id="limitations" title="Limitations and fairness">
          <ul className="list-disc space-y-2 pl-5">
            <li>Performance figures describe ranking in research data, not diagnostic accuracy.</li>
            <li>
              NHANES switched blood-pressure measurement from auscultation to an oscillometric
              device in 2017–2018, so both test cycles (2021–2023 for Module A, 2017–2018 for Module
              B) use a different method from most training data.
            </li>
            <li>
              Ages above 80 (85 for neuropathy) are top-coded in NHANES and scored as the top code.
            </li>
            <li>
              Missing laboratory values can move estimates sharply because missingness itself was a
              pattern in the training data; the report says when an estimate is less certain.
            </li>
            <li>
              Module C was trained on ICD-9 diagnosis groups; ICD-10 codes are mapped at chapter
              level, an approximation. Hospital data from 1999–2008 may not reflect current
              practice.
            </li>
            <li>
              The eye model is a weak signal, and the neuropathy model is based on a small sample
              from 1999–2004.
            </li>
          </ul>
          <FairnessFlags />
        </Section>

        <Section id="privacy" title="Privacy">
          <ul className="list-disc space-y-2 pl-5">
            <li>
              This web app keeps form values and results in memory only. Nothing is written to
              localStorage, sessionStorage, cookies or IndexedDB; reloading the page clears it.
            </li>
            <li>
              The frontend holds no API key or secret. By default the API stores outputs, model
              versions and your pseudonymous patient ID, not the input values; uploaded files are
              deleted after processing and results files expire.
            </li>
            <li>Use pseudonymous IDs. Do not enter names, dates of birth or record numbers.</li>
          </ul>
        </Section>

        <Section id="citations" title="Citations">
          <div className="prose-card" data-testid="references">
            <Markdown
              components={{
                a: ({ href, children }) => (
                  <a
                    href={href}
                    className="text-primary underline"
                    target="_blank"
                    rel="noreferrer"
                  >
                    {children}
                  </a>
                ),
              }}
            >
              {REFERENCES}
            </Markdown>
          </div>
        </Section>
      </div>
    </div>
  );
}

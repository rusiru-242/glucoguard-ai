/**
 * Last page of the report: how to read it, short methods and limitations, model versions and
 * where to find the methods, model cards and evaluation. Text only: every number in the report
 * comes from the API.
 */
import { Link } from "react-router";
import { modelIdFromVersion, modelTitle } from "@/lib/models";

const TERMS: { term: string; text: string }[] = [
  {
    term: "Risk category",
    text:
      "Modules A and B: “Lower risk” below the model’s threshold, “Elevated risk” at or above it. " +
      "Module C: “Lower risk” below its threshold, “Average risk” between the threshold and the " +
      "top 20% of estimates, “High risk” in the top 20%. A category is a research grouping of " +
      "the estimate, not a diagnosis.",
  },
  {
    term: "Probability and population baseline",
    text:
      "The probability is the model’s calibrated estimate for someone with these inputs. The " +
      "baseline is the share of people in the model’s validation sample who had the outcome. An " +
      "estimate above the baseline is higher than the average in that data, not a finding about " +
      "this person.",
  },
  {
    term: "Threshold",
    text:
      "Set on validation data so that the model flags at least 80% of the people who had the " +
      "outcome. Many people are flagged as a result, including many who did not have it. On the " +
      "gauge, the solid mark is the threshold and the dashed mark the baseline.",
  },
  {
    term: "Sensitivity and PPV",
    text:
      "Sensitivity: of the people who had the outcome, the share the model flagged. PPV (positive " +
      "predictive value): of the people flagged, the share who had the outcome. Both are shown " +
      "for the validation sample and the held-out test sample (95% interval in brackets).",
  },
  {
    term: "“Associated with”",
    text:
      "The factor bars show how much each input accounts for in this estimate (its share) and " +
      "whether it raised or lowered it. They describe patterns in the training data: a factor is " +
      "associated with the estimate, not the cause of any condition, and changing it may not " +
      "change anyone’s risk.",
  },
  {
    term: "Not applicable, insufficient data, invalid input",
    text:
      "Not applicable: the module does not cover this person (for example screening after a " +
      "diabetes diagnosis, or no hospital stay). Insufficient data: a required input (marked * on " +
      "the form) is missing, so no estimate was made rather than a guessed one. Invalid input: a " +
      "value was outside the accepted range. Inputs that are not required may be left empty: the " +
      "model fills them in from its training data and the estimate is less certain.",
  },
];

const LIMITS = [
  "Module A (early detection) was trained on US NHANES survey data of adults without diagnosed " +
    "diabetes. Its outcome is an HbA1c measured at the same visit, so it estimates the chance of " +
    "an elevated HbA1c now, not of diabetes in the future.",
  "Module B (complications) uses NHANES adults with diagnosed diabetes. Complications were " +
    "measured or reported at the same visit: the estimates are associations, not forecasts. The " +
    "eye model is a weak signal.",
  "Module C (readmission) was trained on US hospital encounters from 1999–2008 (UCI Diabetes " +
    "130-US Hospitals). Coding and care have changed since; ICD-10 codes are mapped to the " +
    "model’s ICD-9 groups approximately.",
  "Each model was evaluated once on held-out test data. Performance differs between groups of " +
    "people (age, ethnicity); see Model performance for the figures and the flagged subgroups.",
  "GlucoGuard AI is not a medical device and has not been clinically validated.",
];

export function HowToRead({ versions }: { versions: Record<string, string> }) {
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  return (
    <section
      aria-labelledby="how-h"
      className="print-page-before space-y-5"
      data-testid="how-to-read"
    >
      <h2 id="how-h" className="text-headline-sm text-fg">
        How to read this report
      </h2>
      <dl className="grid gap-x-6 gap-y-3 text-body-md md:grid-cols-2 print:grid-cols-2">
        {TERMS.map((t) => (
          <div key={t.term} className="print-avoid-break">
            <dt className="text-label-lg text-fg">{t.term}</dt>
            <dd className="text-muted">{t.text}</dd>
          </div>
        ))}
      </dl>
      <section aria-labelledby="limits-h" className="print-avoid-break space-y-2">
        <h3 id="limits-h" className="text-title-md text-fg">
          Methods and limitations
        </h3>
        <ul className="list-disc space-y-1 pl-5 text-body-md text-muted">
          {LIMITS.map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="versions-h" className="print-avoid-break space-y-2">
        <h3 id="versions-h" className="text-title-md text-fg">
          Model versions
        </h3>
        <table
          className="report-table w-full border-collapse text-body-sm"
          data-testid="model-versions"
        >
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col">Version</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(versions).map(([k, v]) => {
              const id = modelIdFromVersion(v);
              return (
                <tr key={k}>
                  <th scope="row" className="font-normal">
                    {id ? modelTitle(id) : k}
                  </th>
                  <td className="font-mono text-mono-sm break-all">{v}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
      <p className="text-body-md">
        <strong>References.</strong> Methods, data sources and limitations:{" "}
        <Link className="text-primary underline" to="/about">
          {origin}/about
        </Link>
        . Model cards, test results and subgroup performance:{" "}
        <Link className="text-primary underline" to="/models">
          {origin}/models
        </Link>
        .
      </p>
    </section>
  );
}

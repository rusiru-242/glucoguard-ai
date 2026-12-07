/**
 * Page 2 of the report: every input that was sent, in the order of the form
 * (configs/form_layout.yaml through providedRows), one table per step with label, value and
 * unit; computed values flagged "calculated" with their formula as a footnote; then, per module
 * that ran, the inputs left empty.
 */
import { Calculator, CircleHelp } from "lucide-react";
import type { CombinedResult, Status } from "@/api/types";
import { STEPS, providedRows, type ProvidedRow } from "@/lib/layout";
import type { FormValues } from "@/lib/payload";
import { MODULE_TITLE, notProvided, type ModuleCode } from "@/lib/report";

export const FILLED_IN_NOTE =
  "The model filled these in from its training data, so its estimate is less certain.";

/** "1", "2" ... for steps and "7a", "7b" ... for sub-sections: the numbers of the form. */
const STEP_NUMBER: Record<string, number> = Object.fromEntries(STEPS.map((s, i) => [s.key, i + 1]));
function groupNumber(stepKey: string, title: string | null): string {
  const step = STEPS.find((s) => s.key === stepKey)!;
  const titled = step.groups.filter((g) => g.title);
  const i = titled.findIndex((g) => g.title === title);
  return i < 0 ? "" : `${STEP_NUMBER[stepKey]}${String.fromCharCode(97 + i)}`;
}

function Row({ r, footnote }: { r: ProvidedRow; footnote: number | null }) {
  return (
    <tr data-input={r.id} data-unit={r.unit ?? ""}>
      <th scope="row" className="font-normal">
        {r.label}
        {r.computed ? (
          <span className="ml-2 inline-flex items-center gap-1 rounded-md border border-outline-variant px-1.5 text-label-sm text-on-primary-container">
            <Calculator className="size-3" aria-hidden />
            calculated
            {footnote !== null ? <sup aria-label={`note ${footnote}`}>{footnote}</sup> : null}
          </span>
        ) : null}
      </th>
      <td className="font-semibold">{r.value}</td>
      <td className="text-muted">{r.unit ?? ""}</td>
    </tr>
  );
}

const STATUS: Record<ModuleCode, (r: CombinedResult) => Status> = {
  A: (r) => r.modules.early_detection.status,
  B: (r) => r.modules.complications.status,
  C: (r) => r.modules.readmission.status,
};

export function InformationProvided({
  values,
  result,
  research,
}: {
  values: FormValues;
  result: CombinedResult;
  research: boolean;
}) {
  // every input that was sent (the request holds only those), research inputs included
  const steps = providedRows(values, true);
  const notes: { n: number; label: string; note: string }[] = [];
  const footnoteOf = (r: ProvidedRow) => {
    if (!r.computed || !r.note) return null;
    notes.push({ n: notes.length + 1, label: r.label, note: r.note });
    return notes.length;
  };
  const ran = (["A", "B", "C"] as const).filter((m) => STATUS[m](result) === "ok");
  const missing = ran.map((m) => ({ m, items: notProvided(m, values, research) }));
  return (
    <section
      aria-labelledby="provided-h"
      className="print-page-before space-y-5"
      data-testid="information-provided"
    >
      <div>
        <h2 id="provided-h" className="text-headline-sm text-fg">
          Information provided
        </h2>
        <p className="text-body-md text-muted">
          What was sent for this report, in the order of the form. Sections that were not used are
          left out.
        </p>
      </div>
      <div className="space-y-4" data-testid="provided-list">
        {steps.map((s) => (
          <section key={s.key} data-step={s.key} className="space-y-2" aria-label={s.title}>
            <h3 className="print-keep-with-next text-title-md text-primary">
              {STEP_NUMBER[s.key]} {s.title}
            </h3>
            {s.groups.map((g, i) => (
              <div key={g.title ?? i} className="print-avoid-break">
                {g.title ? (
                  <h4 className="print-keep-with-next mb-1 text-label-lg text-muted">
                    {groupNumber(s.key, g.title)} {g.title}
                  </h4>
                ) : null}
                <table className="report-table report-table-info w-full border-collapse text-body-sm">
                  <thead className="sr-only">
                    <tr>
                      <th scope="col">Field</th>
                      <th scope="col">Value</th>
                      <th scope="col">Unit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {g.rows.map((r) => (
                      <Row key={r.id} r={r} footnote={footnoteOf(r)} />
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </section>
        ))}
      </div>
      {notes.length ? (
        <section aria-label="Calculated values">
          <h3 className="print-keep-with-next text-label-lg text-fg">Calculated values</h3>
          <ol className="mt-1 space-y-0.5 text-body-sm text-muted" data-testid="calculated-notes">
            {notes.map((x) => (
              <li key={x.n}>
                <sup>{x.n}</sup> {x.label}: {x.note}
              </li>
            ))}
          </ol>
        </section>
      ) : null}
      {ran.length ? (
        <section aria-labelledby="not-provided-h" className="space-y-2">
          <h3 id="not-provided-h" className="print-keep-with-next text-title-md text-fg">
            Not provided
          </h3>
          <div className="print-avoid-break space-y-2">
            <ul className="space-y-2 text-body-md">
              {missing.map(({ m, items }) => (
                <li key={m} data-testid={`not-provided-${m}`}>
                  <strong>
                    Module {m} · {MODULE_TITLE[m]}:
                  </strong>{" "}
                  {items.length
                    ? items.map((x) => (x.note ? `${x.label} (${x.note})` : x.label)).join("; ")
                    : "every input was provided."}
                </li>
              ))}
            </ul>
            {missing.some((x) => x.items.length) ? (
              <p className="flex items-start gap-2 text-body-sm text-muted">
                <CircleHelp className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                <span>{FILLED_IN_NOTE}</span>
              </p>
            ) : null}
          </div>
        </section>
      ) : null}
    </section>
  );
}

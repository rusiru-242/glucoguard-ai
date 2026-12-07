import { providedRows } from "@/lib/layout";
import type { FormValues } from "@/lib/payload";

/** The provided values in form order (the same list as the report's "Information provided"). */
export function ProvidedList({
  values,
  research,
  headingLevel = 3,
}: {
  values: FormValues;
  research: boolean;
  headingLevel?: 3 | 4;
}) {
  const H = headingLevel === 3 ? "h3" : "h4";
  const G = headingLevel === 3 ? "h4" : "h5";
  return (
    <div className="space-y-4" data-testid="provided-list">
      {providedRows(values, research).map((s) => (
        <div key={s.key} data-step={s.key}>
          <H className="text-label-lg text-primary">{s.title}</H>
          {s.groups.length ? (
            s.groups.map((g, i) => (
              <div key={g.title ?? i} className="mt-1">
                {g.title ? <G className="text-label-md text-muted">{g.title}</G> : null}
                <dl className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-x-4 gap-y-0.5 text-body-md">
                  {g.rows.map((r) => (
                    <div key={r.id} className="contents" data-input={r.id}>
                      <dt className="text-muted">
                        {r.label}
                        {r.computed ? " (computed)" : ""}
                      </dt>
                      <dd>{r.value}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            ))
          ) : (
            <p className="text-sm text-muted">Nothing entered.</p>
          )}
        </div>
      ))}
    </div>
  );
}

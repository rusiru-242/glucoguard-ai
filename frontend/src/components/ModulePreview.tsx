import { CheckCircle2, CircleSlash, HelpCircle } from "lucide-react";
import type { ModulePreview as Preview } from "@/lib/routing";

/**
 * "Modules that will run" panel (preview only; the API decides), with the required fields
 * each module still lacks; each opens its step and focuses the field.
 */
export function ModulePreview({
  previews,
  onGo,
}: {
  previews: Preview[];
  onGo?: (id: string) => void;
}) {
  return (
    <section aria-labelledby="preview-h" aria-live="polite" className="space-y-3">
      <h2 id="preview-h" className="text-title-md">
        Modules that will run
      </h2>
      <ul className="space-y-3">
        {previews.map((p) => {
          const incomplete = p.willRun && p.missing.length > 0;
          const Icon = !p.willRun ? CircleSlash : incomplete ? HelpCircle : CheckCircle2;
          const tone = !p.willRun ? "text-neutral" : incomplete ? "text-warning" : "text-ok";
          return (
            <li
              key={p.module}
              className={
                !p.willRun
                  ? "rounded-xl bg-neutral-bg p-3"
                  : incomplete
                    ? "rounded-xl border border-warning-border bg-warning-bg p-3"
                    : "rounded-xl bg-secondary-container p-3"
              }
              data-testid={`preview-${p.module}`}
              data-will-run={p.willRun}
            >
              <p className="text-label-lg">
                <Icon className={`mr-1.5 inline size-4 align-[-3px] ${tone}`} aria-hidden />
                Module {p.module} · {p.title}:{" "}
                <span className={tone}>{p.willRun ? "will run" : "will not run"}</span>
              </p>
              <p className="mt-1 text-body-sm text-muted">{p.reason}</p>
              {incomplete ? (
                <div className="mt-2 text-body-sm text-warning">
                  <p className="font-medium">
                    {p.missing.length} required field{p.missing.length === 1 ? "" : "s"} missing:
                  </p>
                  <ul className="mt-1 list-disc pl-5">
                    {p.missing.map((m) => (
                      <li key={m.ids.join()}>
                        {onGo ? (
                          <button
                            type="button"
                            onClick={() => onGo(m.ids[0]!)}
                            className="inline-flex min-h-6 items-center rounded-sm text-left underline underline-offset-2 hover:text-fg"
                          >
                            {m.label}
                          </button>
                        ) : (
                          m.label
                        )}
                        {m.scope.length ? <span> ({m.scope.join(", ")})</span> : null}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

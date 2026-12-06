import { CheckCircle2, CircleSlash, HelpCircle } from "lucide-react";
import type { ModulePreview as Preview } from "@/lib/routing";

/** "Modules that will run" panel (preview only; the API decides). */
export function ModulePreview({ previews }: { previews: Preview[] }) {
  return (
    <section aria-labelledby="preview-h" aria-live="polite" className="space-y-3">
      <h2 id="preview-h" className="text-base font-semibold">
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
              className="rounded-md border border-border p-3"
              data-testid={`preview-${p.module}`}
              data-will-run={p.willRun}
            >
              <p className="flex items-center gap-2 text-sm font-semibold">
                <Icon className={`size-4 ${tone}`} aria-hidden />
                Module {p.module} · {p.title}:{" "}
                <span className={tone}>{p.willRun ? "will run" : "will not run"}</span>
              </p>
              <p className="mt-1 text-xs text-muted">{p.reason}</p>
              {incomplete ? (
                <div className="mt-2 text-xs">
                  <p className="font-medium">Missing — would give “insufficient data”:</p>
                  <ul className="mt-1 list-disc pl-5">
                    {p.missing.map((m) => (
                      <li key={m.label + m.scope.join()}>
                        {m.label}
                        {m.scope.length ? (
                          <span className="text-muted"> (needed for {m.scope.join(", ")})</span>
                        ) : null}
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

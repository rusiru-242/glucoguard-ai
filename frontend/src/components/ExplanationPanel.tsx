/**
 * Patient-level explanation: top factors as horizontal bars sized by `share` and placed by
 * `direction` only. Raw SHAP values (`contribution`, `base_value`, `model_output`) are never
 * read here: their scales differ between models (documentation/api/explanation_schema.md,
 * "UI-safe fields").
 */
import { withoutPrototypeNotice } from "@/lib/format";
import { ArrowDown, ArrowUp, CircleHelp } from "lucide-react";
import type { Explanation, ExplanationItem } from "@/api/types";
import { cn } from "@/lib/utils";

export const LESS_CERTAIN = "Some values were not provided, so this estimate is less certain.";

function Track({ item, up, width }: { item: ExplanationItem; up: boolean; width: string }) {
  return (
    <div className="grid grid-cols-2 items-center" aria-hidden>
      <div className="flex justify-end border-r-2 border-neutral/60 pr-px">
        {!up ? (
          <div
            className="h-3 rounded-l-[4px]"
            style={{ width, background: "var(--dir-lower)" }}
            data-share={item.share}
          />
        ) : null}
      </div>
      <div className="flex pl-px">
        {up ? (
          <div
            className="h-3 rounded-r-[4px]"
            style={{ width, background: "var(--dir-higher)" }}
            data-share={item.share}
          />
        ) : null}
      </div>
    </div>
  );
}

/** One factor on one line: name and value, a small bar, the direction in words and its share. */
function CompactBar({ item }: { item: ExplanationItem }) {
  const up = item.direction === "higher";
  const Icon = up ? ArrowUp : ArrowDown;
  const width = `${Math.max(4, Math.min(100, item.share))}%`;
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_4.5rem_6.5rem] items-center gap-2 py-1">
      <div className="min-w-0">
        <p className="truncate text-label-md" title={item.name}>
          {item.name}
        </p>
        <p className="truncate text-body-sm text-muted" title={item.value_display}>
          {item.value_display}
        </p>
      </div>
      <Track item={item} up={up} width={width} />
      <p
        className={cn(
          "flex items-center gap-1 text-label-sm whitespace-nowrap",
          up ? "text-higher" : "text-primary",
        )}
      >
        <Icon className="size-3 shrink-0" aria-hidden />
        <span>
          {up ? "raised" : "lowered"}{" "}
          <span className="font-mono tabular-nums">{item.share.toFixed(1)}%</span>
        </span>
      </p>
    </li>
  );
}

function Bar({ item }: { item: ExplanationItem }) {
  const up = item.direction === "higher";
  const Icon = up ? ArrowUp : ArrowDown;
  const verb = up ? "raised the estimate" : "lowered the estimate";
  const width = `${Math.max(2, Math.min(100, item.share))}%`;
  return (
    <li className="grid grid-cols-[minmax(0,14rem)_1fr] items-center gap-3 py-1.5 max-md:grid-cols-1">
      <div className="min-w-0">
        <p className="truncate text-label-lg" title={item.name}>
          {item.name}
        </p>
        <p className="truncate text-body-sm text-muted" title={item.value_display}>
          {item.value_display}
        </p>
      </div>
      <div>
        <div className="grid grid-cols-2 items-center" aria-hidden>
          <div className="flex justify-end border-r-2 border-neutral/60 pr-px">
            {!up ? (
              <div
                className="h-4 rounded-l-[4px]"
                style={{ width, background: "var(--dir-lower)" }}
                data-share={item.share}
              />
            ) : null}
          </div>
          <div className="flex pl-px">
            {up ? (
              <div
                className="h-4 rounded-r-[4px]"
                style={{ width, background: "var(--dir-higher)" }}
                data-share={item.share}
              />
            ) : null}
          </div>
        </div>
        <p
          className={cn(
            "mt-1 flex items-center gap-1 text-label-md",
            up ? "text-higher" : "text-primary",
          )}
        >
          <Icon className="size-3.5" aria-hidden />
          <span>
            {verb} — <span className="font-mono tabular-nums">{item.share.toFixed(1)}%</span> of
            this explanation
          </span>
        </p>
        {item.kind === "group" && item.members.length ? (
          <details className="no-print mt-1 text-body-sm text-muted">
            <summary className="cursor-pointer">What is included</summary>
            <ul className="mt-1 list-disc pl-5">
              {item.members.map((m) => (
                <li key={m.feature}>
                  {m.name}: {m.value_display}
                </li>
              ))}
            </ul>
          </details>
        ) : null}
      </div>
    </li>
  );
}

export function ExplanationPanel({
  explanation,
  title = "What the estimate was associated with",
  compact = false,
}: {
  explanation: Explanation;
  title?: string;
  /** one line per factor (narrow cards: Module B's 2x2 grid) */
  compact?: boolean;
}) {
  const items = [...explanation.top_increasing, ...explanation.top_decreasing];
  const np = explanation.not_provided;
  const lessCertain =
    explanation.notes.includes(LESS_CERTAIN) || explanation.text.includes(LESS_CERTAIN);
  return (
    <section
      aria-label={title}
      className={cn("space-y-3 rounded-xl border border-outline-variant", compact ? "p-3" : "p-4")}
    >
      <h4 className="print-keep-with-next text-title-md">{title}</h4>
      <div
        className="print-keep-with-next flex flex-wrap gap-4 text-body-sm text-muted"
        aria-hidden
      >
        <span className="flex items-center gap-1">
          <span
            className="inline-block h-3 w-5 rounded-sm"
            style={{ background: "var(--dir-higher)" }}
          />
          <ArrowUp className="size-3" /> raised the estimate
        </span>
        <span className="flex items-center gap-1">
          <span
            className="inline-block h-3 w-5 rounded-sm"
            style={{ background: "var(--dir-lower)" }}
          />
          <ArrowDown className="size-3" /> lowered the estimate
        </span>
        <span>
          {compact ? "Bar length = share" : "Bar length = share of this explanation"} (not a change
          in risk)
        </span>
      </div>
      {items.length ? (
        <ul className="divide-y divide-outline-variant">
          {items.map((it) =>
            compact ? (
              <CompactBar key={`${it.direction}-${it.feature}`} item={it} />
            ) : (
              <Bar key={`${it.direction}-${it.feature}`} item={it} />
            ),
          )}
        </ul>
      ) : (
        <p className="text-body-md text-muted">No single factor stood out.</p>
      )}
      {np.features.length ? (
        <p className="flex items-start gap-2 text-body-sm text-muted">
          <CircleHelp className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <span>
            Values not provided ({np.features.join(", ")}): {np.share.toFixed(1)}% of this
            explanation. The model filled these in from its training data.
          </span>
        </p>
      ) : null}
      {lessCertain ? (
        <p
          className="rounded-xl border border-warning-border bg-warning-bg p-3 text-body-md text-warning"
          role="note"
        >
          <strong>Less certain:</strong> {LESS_CERTAIN}
        </p>
      ) : null}
      <p className="text-body-md">
        <span className="no-print">{explanation.text}</span>
        <span className="print-only-inline">{withoutPrototypeNotice(explanation.text)}</span>
      </p>
    </section>
  );
}

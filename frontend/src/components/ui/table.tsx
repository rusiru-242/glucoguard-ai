import * as React from "react";
import { cn } from "@/lib/utils";

export function Table({ className, ...props }: React.TableHTMLAttributes<HTMLTableElement>) {
  return (
    // focusable so keyboard users can scroll a wide table (WCAG 2.1.1, axe scrollable-region)
    <div
      className="relative w-full overflow-x-auto rounded-xl border border-border bg-surface"
      tabIndex={0}
      role="region"
      aria-label="Scrollable table"
    >
      <table
        className={cn("w-full border-collapse text-body-md tabular-nums", className)}
        {...props}
      />
    </div>
  );
}
export function Th({ className, ...props }: React.ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      className={cn(
        "border-b border-border bg-surface-container px-3 py-2 text-left text-label-md whitespace-nowrap text-fg",
        className,
      )}
      {...props}
    />
  );
}
export function Td({ className, ...props }: React.TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn("border-b border-border px-3 py-2 align-top", className)} {...props} />;
}

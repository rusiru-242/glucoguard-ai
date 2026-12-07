import { AlertTriangle, Info, XOctagon } from "lucide-react";
import * as React from "react";
import { cn } from "@/lib/utils";

const ICONS = { info: Info, warning: AlertTriangle, error: XOctagon } as const;
const TONES = {
  info: "border-primary/25 bg-secondary-container text-fg",
  warning: "border-warning-border bg-warning-bg text-fg",
  error: "border-critical/50 bg-critical-bg text-fg",
} as const;
const ICON_TONES = {
  info: "text-primary",
  warning: "text-warning-icon",
  error: "text-critical",
} as const;

export function Alert({
  tone = "info",
  title,
  children,
  className,
}: {
  tone?: keyof typeof ICONS;
  title: string;
  children?: React.ReactNode;
  className?: string;
}) {
  const Icon = ICONS[tone];
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn("flex gap-3 rounded-xl border p-4", TONES[tone], className)}
    >
      <Icon className={cn("mt-0.5 size-5 shrink-0", ICON_TONES[tone])} aria-hidden />
      <div className="space-y-1 text-body-md">
        <p className="font-semibold">{title}</p>
        {children ? <div className="text-muted">{children}</div> : null}
      </div>
    </div>
  );
}

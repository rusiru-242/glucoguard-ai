import { CheckCircle2, CircleSlash, HelpCircle, XOctagon } from "lucide-react";
import type { Status } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { STATUS_LABEL } from "@/lib/status";

const STYLE: Record<Status, { icon: typeof CheckCircle2; cls: string }> = {
  ok: { icon: CheckCircle2, cls: "border-transparent bg-ok-bg text-on-primary-container" },
  not_applicable: { icon: CircleSlash, cls: "border-transparent bg-neutral-bg text-neutral" },
  insufficient_data: {
    icon: HelpCircle,
    cls: "border-warning-border bg-warning-bg text-warning",
  },
  invalid: { icon: XOctagon, cls: "border-transparent bg-invalid-bg text-invalid" },
};

/** Status with icon + text (colour never carries the meaning alone). */
export function StatusBadge({ status }: { status: Status }) {
  const s = STYLE[status] ?? STYLE.invalid;
  const Icon = s.icon;
  return (
    <Badge className={s.cls} data-status={status}>
      <Icon aria-hidden />
      {STATUS_LABEL[status] ?? status}
    </Badge>
  );
}

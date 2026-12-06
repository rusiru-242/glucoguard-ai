import { CheckCircle2, CircleSlash, HelpCircle, XOctagon } from "lucide-react";
import type { Status } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { STATUS_LABEL } from "@/lib/status";

const STYLE: Record<Status, { icon: typeof CheckCircle2; cls: string }> = {
  ok: { icon: CheckCircle2, cls: "border-ok/50 text-ok" },
  not_applicable: { icon: CircleSlash, cls: "border-neutral/50 text-neutral" },
  insufficient_data: { icon: HelpCircle, cls: "border-warning/60 text-warning" },
  invalid: { icon: XOctagon, cls: "border-critical/60 text-critical" },
};

/** Status with icon + text (colour never carries the meaning alone). */
export function StatusBadge({ status }: { status: Status }) {
  const s = STYLE[status] ?? STYLE.invalid;
  const Icon = s.icon;
  return (
    <Badge className={`bg-surface ${s.cls}`} data-status={status}>
      <Icon aria-hidden />
      {STATUS_LABEL[status] ?? status}
    </Badge>
  );
}

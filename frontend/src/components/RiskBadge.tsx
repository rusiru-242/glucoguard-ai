import { SignalHigh, SignalLow, SignalMedium } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { riskLevel } from "@/lib/risk";

/**
 * Risk categories as an ordinal blue ramp (validated, colour-blind safe), always with a
 * level icon and the category text. Two-level models (A, B) use the ramp's ends.
 */
const ICON = { 1: SignalLow, 2: SignalMedium, 3: SignalHigh } as const;

export function RiskBadge({ category, size = "md" }: { category: string; size?: "md" | "lg" }) {
  const level = riskLevel(category) ?? 2;
  const Icon = ICON[level];
  return (
    <Badge
      data-level={level}
      className={size === "lg" ? "px-3 py-1 text-sm [&_svg]:size-4" : undefined}
      style={{
        background: `var(--tier-${level})`,
        color: `var(--tier-fg-${level})`,
        borderColor: `var(--tier-${level})`,
      }}
    >
      <Icon aria-hidden />
      {category}
    </Badge>
  );
}

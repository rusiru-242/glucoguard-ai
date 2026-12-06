/** Ordinal level of a risk category (1 lowest .. 3 highest) for the tier colour ramp. */
const LEVEL: Record<string, 1 | 2 | 3> = {
  "Lower risk": 1,
  "Average risk": 2,
  "Elevated risk": 3,
  "High risk": 3,
};
export function riskLevel(category: string | null | undefined): 1 | 2 | 3 | null {
  return category ? (LEVEL[category] ?? null) : null;
}

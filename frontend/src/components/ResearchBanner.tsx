import { TriangleAlert } from "lucide-react";

export const BANNER_TEXT = "Research prototype — not for clinical diagnosis.";

/** Persistent banner on every page (also printed on the report). */
export function ResearchBanner() {
  return (
    <div
      role="note"
      aria-label="Research prototype notice"
      className="border-b px-4 py-2 text-center text-sm font-semibold"
      style={{
        background: "var(--banner-bg)",
        color: "var(--banner-fg)",
        borderColor: "var(--banner-border)",
      }}
    >
      <TriangleAlert className="mr-2 inline size-4 align-[-2px]" aria-hidden />
      {BANNER_TEXT}
    </div>
  );
}

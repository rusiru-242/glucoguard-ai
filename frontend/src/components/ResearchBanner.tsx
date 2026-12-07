import { TriangleAlert } from "lucide-react";

export const BANNER_TEXT = "Research prototype — not for clinical diagnosis.";
/** The deployment is public: shown on every page, the form, the batch upload and in exports. */
export const DEMO_TEXT = "Public research demo — do not enter real patient information.";

/** Persistent banner on every page (the printed report has its own header with both notices). */
export function ResearchBanner() {
  return (
    <div
      role="note"
      aria-label="Research prototype and public demo notice"
      className="no-print border-b px-4 py-2 text-center text-sm font-semibold"
      style={{
        background: "var(--banner-bg)",
        color: "var(--banner-fg)",
        borderColor: "var(--banner-border)",
      }}
    >
      <p>
        <TriangleAlert className="mr-2 inline size-4 align-[-2px]" aria-hidden />
        {BANNER_TEXT}
      </p>
      <p data-testid="demo-warning">{DEMO_TEXT}</p>
    </div>
  );
}

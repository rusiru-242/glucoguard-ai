/** The printed report's running header and footer (CSS from lib/printPage.ts). */
import { pageCss } from "@/lib/printPage";

export function PrintPageStyle(props: {
  reportId: string;
  patientId: string | null;
  generated: string;
}) {
  return <style data-testid="print-page-style">{pageCss(props)}</style>;
}

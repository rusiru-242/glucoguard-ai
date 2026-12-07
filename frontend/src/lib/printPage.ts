/**
 * CSS for the printed report's running header and footer, drawn by the browser in the @page margin
 * boxes on every page: logo, name and the research-prototype notice; report ID, patient ID and
 * generated time; app version, "Page X of Y" and one short disclaimer line. The values are
 * already in memory (the report ID is made in the browser); nothing is sent anywhere.
 */
import { BANNER_TEXT } from "@/components/ResearchBanner";
import { APP_VERSION } from "@/lib/version";

/** The droplet mark (components/Logo.tsx) in the light theme's colours, as an image. */
const LOGO =
  "data:image/svg+xml," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="14" height="14">' +
      '<rect width="32" height="32" rx="8" fill="#1d4ed8"/>' +
      '<path d="M16 6c4 5 7 9 7 13a7 7 0 0 1-14 0c0-4 3-8 7-13z" fill="#ffffff"/>' +
      '<path d="M12.5 19.5a3.5 3.5 0 0 0 3.5 3.5" fill="none" stroke="#1d4ed8" ' +
      'stroke-opacity="0.55" stroke-width="1.8" stroke-linecap="round"/></svg>',
  );

/** The one disclaimer line printed in the footer (and once in the header). */
export const FOOTER_DISCLAIMER = BANNER_TEXT;

/** A CSS string literal: quotes and backslashes escaped, control characters dropped. */
export function cssString(text: string): string {
  const clean = [...text]
    .filter((ch) => ch >= " " && ch !== "\u007f")
    .join("")
    .slice(0, 120);
  return `"${clean.replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
}

const NEWLINE = '"\\A"';

export function pageCss({
  reportId,
  patientId,
  generated,
}: {
  reportId: string;
  patientId: string | null;
  generated: string;
}): string {
  const box = "font-family: 'Plus Jakarta Sans Variable', system-ui, sans-serif;";
  const right = [
    cssString(`Report ${reportId}`),
    cssString(patientId ? `Patient ID ${patientId}` : "Patient ID not given"),
    cssString(`Generated ${generated}`),
  ].join(` ${NEWLINE} `);
  return `@page {
  size: A4;
  margin: 24mm 13mm 17mm 13mm;
  @top-left {
    content: url("${LOGO}") "  GlucoGuard AI";
    ${box} font-size: 10pt; font-weight: 700; color: #1d4ed8; vertical-align: bottom;
    padding-bottom: 3mm;
  }
  @top-center {
    content: ${cssString(BANNER_TEXT)};
    ${box} font-size: 8pt; font-weight: 600; color: #92400e; vertical-align: bottom;
    padding-bottom: 3mm;
  }
  @top-right {
    content: ${right};
    white-space: pre-wrap; text-align: right;
    ${box} font-size: 7pt; color: #374151; vertical-align: bottom; padding-bottom: 3mm;
  }
  @bottom-left {
    content: ${cssString(`GlucoGuard AI v${APP_VERSION}`)};
    ${box} font-size: 7pt; color: #4b5563; vertical-align: top; padding-top: 3mm;
  }
  @bottom-center {
    content: "Page " counter(page) " of " counter(pages);
    ${box} font-size: 8pt; color: #1f2937; vertical-align: top; padding-top: 3mm;
  }
  @bottom-right {
    content: ${cssString(FOOTER_DISCLAIMER)};
    ${box} font-size: 7pt; color: #4b5563; vertical-align: top; padding-top: 3mm;
  }
}`;
}

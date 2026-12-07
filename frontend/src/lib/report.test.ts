import { describe, expect, it } from "vitest";
import { BANNER_TEXT } from "@/components/ResearchBanner";
import { cssString, pageCss } from "./printPage";
import { generatedText, newReportId, pdfFileName, reasonText } from "./report";
import { APP_VERSION } from "./version";

describe("report header helpers", () => {
  it("makes random report IDs without look-alike characters", () => {
    const ids = new Set(Array.from({ length: 200 }, newReportId));
    expect(ids.size).toBe(200);
    for (const id of ids) expect(id).toMatch(/^GG-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$/);
  });

  it("suggests GlucoGuard_Report_<PatientID>_<date> as the PDF name", () => {
    const d = new Date(2026, 11, 7, 9, 5);
    expect(pdfFileName("demo-P4", d)).toBe("GlucoGuard_Report_demo-P4_2026-12-07");
    expect(pdfFileName(" ../a b/c ", d)).toBe("GlucoGuard_Report_a-b-c_2026-12-07");
    expect(pdfFileName(null, d)).toBe("GlucoGuard_Report_NoID_2026-12-07");
  });

  it("gives the generated time in local time with its zone", () => {
    expect(generatedText(new Date(2026, 11, 7, 9, 5))).toMatch(/^2026-12-07 09:05 \(.+\)$/);
  });

  it("turns missing-field reasons into labels", () => {
    expect(reasonText("missing core field: systolic_bp", "A")).toBe(
      "Missing required input: Systolic blood pressure",
    );
    expect(reasonText("already diagnosed")).toBe("Already diagnosed");
  });
});

describe("running header and footer", () => {
  it("escapes values put into CSS strings", () => {
    expect(cssString('a"b\\c')).toBe('"a\\"b\\\\c"');
    expect(cssString("x\ny}\u0000")).toBe('"xy}"');
    expect(cssString("z".repeat(500))).toHaveLength(122);
  });

  it("prints the notice in the header and footer, page numbers and the version", () => {
    const css = pageCss({ reportId: "GG-AAAA-BBBB", patientId: "p1", generated: "now" });
    expect(css).toMatch(/@page\s*\{[^@]*size:\s*A4/);
    expect(css.split(BANNER_TEXT)).toHaveLength(3);
    expect(css).toContain("counter(page)");
    expect(css).toContain("counter(pages)");
    expect(css).toContain(APP_VERSION);
    expect(css).toContain("GG-AAAA-BBBB");
    // a patient ID cannot close the string and add CSS of its own
    const evil = pageCss({ reportId: "x", patientId: '"} body{display:none} "', generated: "" });
    expect(evil).not.toMatch(/[^\\]"} body\{display:none\}/);
  });
});

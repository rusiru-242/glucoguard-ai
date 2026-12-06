import { describe, expect, it } from "vitest";
import { parseCsv, unescapeCell } from "@/lib/csv";

describe("csv", () => {
  it("undoes the API's formula-injection prefix for display only", () => {
    expect(unescapeCell("'=HYPERLINK(1)")).toBe("=HYPERLINK(1)");
    expect(unescapeCell("'-3")).toBe("-3");
    expect(unescapeCell("'plain")).toBe("'plain");
    expect(unescapeCell("O'Brien")).toBe("O'Brien");
    const { rows } = parseCsv("patient_id,x\n'@p1,1\n");
    expect(rows[0]).toEqual({ patient_id: "@p1", x: "1" });
  });
});

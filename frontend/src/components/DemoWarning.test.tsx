import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CombinedInput, CombinedResult } from "@/api/types";
import { DEMO_TEXT } from "@/components/ResearchBanner";
import { EXAMPLES, toCombinedInput } from "@/lib/payload";
import { renderAt } from "@/test/render";
import { fixtures } from "@/test/server";

describe("public demo warning", () => {
  it.each(["/", "/assess", "/report", "/batch", "/models", "/about", "/no-such-page"])(
    "the research-prototype notice is in the footer on %s, with no top banner",
    async (path) => {
      renderAt(path);
      const footer = await screen.findByRole("contentinfo");
      expect(footer).toHaveTextContent("GlucoGuard AI is a research prototype");
      expect(screen.queryByRole("note", { name: /notice/i })).toBeNull();
    },
  );

  it("is on the assessment form", async () => {
    renderAt("/assess");
    const form = (await screen.findByRole("button", { name: /Review/ })).closest("form")!;
    expect(within(form).getByText(DEMO_TEXT)).toBeInTheDocument();
  });

  it("is on the batch upload card", async () => {
    renderAt("/batch");
    // the card that holds the "2. Upload the file" heading
    const card = (await screen.findByText("2. Upload the file")).closest("div")!.parentElement!;
    expect(within(card).getByText(DEMO_TEXT)).toBeInTheDocument();
    expect(within(card).getByText(/Result files repeat this notice/)).toBeInTheDocument();
  });

  it("is in the printed report header (Print / Save as PDF)", async () => {
    const request: CombinedInput = toCombinedInput(EXAMPLES.find((e) => e.key === "P4")!.values);
    renderAt("/report", { request, result: fixtures.combined as unknown as CombinedResult });
    await screen.findByRole("heading", { name: "Patient report" });
    const printed = screen.getByTestId("report-demo-notice");
    expect(printed.closest(".no-print")).toBeNull();
    expect(printed).toHaveTextContent(DEMO_TEXT);
  });
});

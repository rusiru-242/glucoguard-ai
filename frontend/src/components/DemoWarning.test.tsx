import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CombinedInput, CombinedResult } from "@/api/types";
import { DEMO_TEXT } from "@/components/ResearchBanner";
import { EXAMPLES, fromCombinedInput, toCombinedInput } from "@/lib/payload";
import { renderAt } from "@/test/render";
import { fixtures } from "@/test/server";

describe("public demo warning", () => {
  it.each(["/", "/assess", "/report", "/batch", "/models", "/about", "/no-such-page"])(
    "is in the banner on %s",
    async (path) => {
      renderAt(path);
      const banner = await screen.findByRole("note", {
        name: "Research prototype and public demo notice",
      });
      expect(within(banner).getByTestId("demo-warning")).toHaveTextContent(DEMO_TEXT);
    },
  );

  it("is repeated on the assessment form", async () => {
    renderAt("/assess");
    const form = (await screen.findByRole("button", { name: /Review/ })).closest("form")!;
    expect(within(form).getByText(DEMO_TEXT)).toBeInTheDocument();
  });

  it("is repeated on the batch upload card", async () => {
    renderAt("/batch");
    // the card that holds the "2. Upload the file" heading
    const card = (await screen.findByText("2. Upload the file")).closest("div")!.parentElement!;
    expect(within(card).getByText(DEMO_TEXT)).toBeInTheDocument();
    expect(within(card).getByText(/Result files repeat this notice/)).toBeInTheDocument();
  });

  it("is in the printed report header (Print / Save as PDF)", async () => {
    const request: CombinedInput = toCombinedInput(
      fromCombinedInput(EXAMPLES.find((e) => e.key === "discharge")!.body),
    );
    renderAt("/report", { request, result: fixtures.combined as unknown as CombinedResult });
    await screen.findByRole("heading", { name: "Patient report" });
    const printed = document.querySelector(".print-only");
    expect(printed?.textContent).toContain(DEMO_TEXT);
  });
});

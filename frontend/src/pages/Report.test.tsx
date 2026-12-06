import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { describe, expect, it, vi } from "vitest";
import type { CombinedInput, CombinedResult } from "@/api/types";
import { EXAMPLES, toCombinedInput, fromCombinedInput } from "@/lib/payload";
import { STATUS_LABEL } from "@/lib/status";
import undiagnosed from "@/test/fixtures/combined_undiagnosed.json";
import { renderAt } from "@/test/render";
import { fixtures, server, url } from "@/test/server";

const discharge = toCombinedInput(
  fromCombinedInput(EXAMPLES.find((e) => e.key === "discharge")!.body),
);
const combined = fixtures.combined as unknown as CombinedResult;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;

function renderReport(result: CombinedResult, request: CombinedInput = discharge) {
  return renderAt("/report", { request, result });
}
const card = (code: string) => screen.getByTestId(`module-card-${code}`);
const statusOf = (el: HTMLElement) =>
  el.querySelector("[data-status]")?.getAttribute("data-status");

describe("report", () => {
  it("shows a status badge per module and the reason for non-ok statuses", async () => {
    renderReport(combined);
    await screen.findByRole("heading", { name: "Patient report" });
    expect(statusOf(card("A"))).toBe("not_applicable");
    expect(within(card("A")).getByText(STATUS_LABEL.not_applicable)).toBeInTheDocument();
    expect(within(card("A")).getByText(/already diagnosed with diabetes/)).toBeInTheDocument();
    expect(statusOf(card("B"))).toBe("ok");
    expect(statusOf(card("C"))).toBe("ok");
  });

  it("renders Module A ok with the lab-test prompt worded as a suggestion", async () => {
    renderReport(undiagnosed as unknown as CombinedResult);
    await screen.findByRole("heading", { name: "Patient report" });
    expect(statusOf(card("A"))).toBe("ok");
    expect(
      within(card("A")).getAllByText(/Consider an HbA1c or fasting glucose test/).length,
    ).toBeGreaterThan(0);
    expect(statusOf(card("B"))).toBe("not_applicable");
    expect(within(card("C")).getByText(/no hospital_encounter given/)).toBeInTheDocument();
  });

  it("renders insufficient_data and invalid statuses with their reasons", async () => {
    const r = clone(combined);
    r.modules.early_detection = {
      ...r.modules.early_detection,
      status: "insufficient_data",
      probability: null,
      risk_category: null,
      reasons: ["missing core field: systolic_bp"],
    };
    r.modules.complications = {
      ...r.modules.complications,
      status: "invalid",
      complications: {},
      reasons: ["invalid input"],
      field_errors: [
        { loc: ["age_years"], msg: "Input should be less than or equal to 120", type: "x" },
      ],
    };
    renderReport(r);
    await screen.findByRole("heading", { name: "Patient report" });
    expect(statusOf(card("A"))).toBe("insufficient_data");
    expect(within(card("A")).getByText(/missing core field: systolic_bp/)).toBeInTheDocument();
    expect(statusOf(card("B"))).toBe("invalid");
    expect(within(card("B")).getByText(/invalid input/)).toBeInTheDocument();
  });

  it("shows Module C's three tiers and the top-20% flag", async () => {
    renderReport(combined);
    await screen.findByRole("heading", { name: "Patient report" });
    const tiers = within(card("C")).getByRole("list", { name: "Risk tiers" });
    expect(within(tiers).getAllByRole("listitem")).toHaveLength(3);
    expect(within(card("C")).getAllByText(/Average risk/).length).toBeGreaterThan(0);
    expect(within(card("C")).getAllByText(/top 20%/i).length).toBeGreaterThan(0);
  });

  it("adds threshold context and validation/test performance from the API", async () => {
    renderReport(combined);
    await screen.findByRole("heading", { name: "Patient report" });
    const ctx = await screen.findByTestId("context-module_b.kidney_reduced");
    await waitFor(() => expect(ctx).toHaveTextContent(/catch at least 80%/));
    expect(ctx).toHaveTextContent(/Sensitivity/i);
    expect(ctx).toHaveTextContent(/PPV/);
  });

  it("hides research and exploratory models until Research view is switched on", async () => {
    const calls = vi.fn();
    server.events.on("request:start", ({ request }) => {
      if (request.url.includes("/predict/complications")) calls();
    });
    const user = userEvent.setup();
    renderReport(combined);
    await screen.findByRole("heading", { name: "Patient report" });
    expect(screen.queryByTestId("research-view")).not.toBeInTheDocument();
    expect(screen.queryByTestId("exploratory-mortality")).not.toBeInTheDocument();
    expect(screen.queryByTestId("complication-kidney_full")).not.toBeInTheDocument();
    expect(calls).not.toHaveBeenCalled();

    await user.click(screen.getByRole("switch", { name: /Research view/ }));
    expect(await screen.findByTestId("research-view")).toBeInTheDocument();
    expect(screen.getByTestId("exploratory-mortality")).toBeInTheDocument();
    expect(calls).toHaveBeenCalledTimes(1);
    server.events.removeAllListeners();
  });

  it("shows an error from the research call without hiding the report", async () => {
    server.use(
      http.post(url("/predict/complications"), () =>
        Response.json({ title: "Service unavailable", status: 503 }, { status: 503 }),
      ),
    );
    const user = userEvent.setup();
    renderReport(combined);
    await user.click(await screen.findByRole("switch", { name: /Research view/ }));
    expect(await screen.findByText(/Models not loaded/)).toBeInTheDocument();
    expect(card("B")).toBeInTheDocument();
  });

  it("asks for an assessment when there is no report in memory", async () => {
    renderAt("/report");
    expect(await screen.findByText("No report yet")).toBeInTheDocument();
  });
});

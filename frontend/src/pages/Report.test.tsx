import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { describe, expect, it, vi } from "vitest";
import type { CombinedInput, CombinedResult } from "@/api/types";
import { ITEM_OF } from "@/lib/layout";
import { EXAMPLES, SUPER_CASES, toCombinedInput } from "@/lib/payload";
import { STATUS_LABEL } from "@/lib/status";
import undiagnosed from "@/test/fixtures/combined_undiagnosed.json";
import { renderAt } from "@/test/render";
import { fixtures, server, url } from "@/test/server";

const discharge = toCombinedInput(EXAMPLES.find((e) => e.key === "P4")!.values);
/** the same patient sent from the form in Research view (BUN, uric acid, history of CVD) */
const dischargeResearch = toCombinedInput(EXAMPLES.find((e) => e.key === "P4")!.values, true);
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
    expect(within(card("A")).getByText(/already diagnosed with diabetes/i)).toBeInTheDocument();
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
    expect(within(card("C")).getByText(/no hospital_encounter given/i)).toBeInTheDocument();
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
    // API reasons are shown in words; the raw reason stays in the title attribute
    const reason = within(card("A")).getByText(/Missing required input: Systolic blood pressure/);
    expect(reason.closest("[title]")).toHaveAttribute("title", "missing core field: systolic_bp");
    expect(statusOf(card("B"))).toBe("invalid");
    expect(within(card("B")).getAllByText(/invalid input/i).length).toBeGreaterThan(0);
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
    await waitFor(() => expect(ctx).toHaveTextContent(/Population baseline\d+\.\d%/));
    expect(ctx).toHaveTextContent(/Threshold31\.\d%/);
    expect(ctx).toHaveTextContent(/Sensitivity/i);
    expect(ctx).toHaveTextContent(/PPV/);
  });

  it("hides research and exploratory models until Research view is switched on", async () => {
    const calls = vi.fn();
    server.events.on("request:start", ({ request }) => {
      if (request.url.includes("/predict/complications")) calls();
    });
    const user = userEvent.setup();
    renderReport(combined, dischargeResearch);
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

  it("does not call the research models when their inputs were not entered", async () => {
    const calls = vi.fn();
    server.events.on("request:start", ({ request }) => {
      if (request.url.includes("/predict/complications")) calls();
    });
    const request = clone(dischargeResearch) as unknown as Record<string, Record<string, unknown>>;
    delete request.labs!.bun;
    delete request.labs!.uric_acid;
    delete request.history!.history_of_cvd;
    const user = userEvent.setup();
    renderReport(combined, request as unknown as CombinedInput);
    await user.click(await screen.findByRole("switch", { name: /Research view/ }));
    const note = await screen.findByTestId("research-missing");
    expect(note).toHaveTextContent(/Research models not run/);
    expect(note).toHaveTextContent(/Blood urea nitrogen|BUN/);
    expect(screen.queryByTestId("research-view")).not.toBeInTheDocument();
    expect(calls).not.toHaveBeenCalled();
    server.events.removeAllListeners();
  });

  it("shows an error from the research call without hiding the report", async () => {
    server.use(
      http.post(url("/predict/complications"), () =>
        Response.json({ title: "Service unavailable", status: 503 }, { status: 503 }),
      ),
    );
    const user = userEvent.setup();
    renderReport(combined, dischargeResearch);
    await user.click(await screen.findByRole("switch", { name: /Research view/ }));
    expect(await screen.findByText(/Models not loaded/)).toBeInTheDocument();
    expect(card("B")).toBeInTheDocument();
  });

  it("asks for an assessment when there is no report in memory", async () => {
    renderAt("/report");
    expect(await screen.findByText("No report yet")).toBeInTheDocument();
  });

  it("shows and prints the report without the research-prototype notice box", async () => {
    renderReport(combined);
    await screen.findByRole("heading", { name: "Patient report" });
    // neither the running header and footer (@page margin boxes) nor the report itself
    const css = screen.getByTestId("print-page-style").textContent ?? "";
    expect(css).not.toMatch(/Research prototype/i);
    const report = screen.getByRole("article");
    const text = report.textContent ?? "";
    expect(text).not.toMatch(/Research prototype/i);
    // the limitations page still says it is not a medical device; module caveats are still printed
    expect(text).toMatch(/not a medical device and has not been clinically validated/);
    expect(text).toMatch(/not a forecast|predict whether one will develop/);
    expect(text).toMatch(/1999-2008 US hospital data/);
  });

  it("lets module cards break across printed pages", async () => {
    renderReport(combined);
    await screen.findByRole("heading", { name: "Patient report" });
    for (const code of ["A", "B", "C"]) {
      expect(card(code).className).not.toMatch(/break-inside-avoid/);
    }
    for (const el of screen.getAllByTestId(/^complication-/)) {
      expect(el.className).not.toMatch(/print-avoid-break/);
    }
  });

  it("lists the information provided in form order, on its own printed page", async () => {
    renderReport(combined);
    const info = await screen.findByTestId("information-provided");
    expect(info).toHaveClass("print-page-before");
    const ids = [...info.querySelectorAll("[data-input]")]
      .map((el) => el.getAttribute("data-input")!)
      .filter((id) => !id.startsWith("auto.") && id !== "medications.others");
    // the request of P4, so exactly P4's inputs in the order of demo_data/super_cases.json
    // (without its Research-view-only inputs, which the default request does not carry)
    expect(ids).toEqual(
      Object.keys(SUPER_CASES.find((c) => c.key === "P4")!.input).filter(
        (id) => !ITEM_OF[id]?.research,
      ),
    );
    expect(within(info).getByRole("heading", { name: /Body measurements/ })).toBeInTheDocument();
    expect(within(info).getByText(/^428 – Heart failure \(circulatory\)$/)).toBeInTheDocument();
  });
});

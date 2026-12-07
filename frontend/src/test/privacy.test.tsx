/**
 * Privacy rule: patient data lives in memory only. Run the full individual and batch flows and
 * check that nothing reaches localStorage, sessionStorage, cookies or the URL.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "./render";
import { server } from "./server";

describe("no patient data in web storage", () => {
  let setItem: ReturnType<typeof vi.spyOn>;
  let cookie: ReturnType<typeof vi.fn<(v: string) => void>>;

  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    setItem = vi.spyOn(Storage.prototype, "setItem");
    cookie = vi.fn<(v: string) => void>();
    Object.defineProperty(document, "cookie", { configurable: true, get: () => "", set: cookie });
  });
  afterEach(() => {
    setItem.mockRestore();
    Reflect.deleteProperty(document, "cookie");
  });

  it("keeps the individual assessment and report in memory", async () => {
    const user = userEvent.setup();
    const { router } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    await user.click(screen.getByRole("button", { name: /Hospital discharge/ }));
    // Research view on the form asks the research models' inputs, so the report can run them
    await user.click(screen.getByRole("switch", { name: /Research view/ }));
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Review/ }));
    await user.click(screen.getByRole("button", { name: /Get report/ }));
    await screen.findByTestId("module-card-B");
    await user.type(screen.getByLabelText("Prepared for"), "Ward 7 handover");
    const print = vi.spyOn(window, "print").mockImplementation(() => {});
    await user.click(screen.getByRole("button", { name: /Download PDF/ }));
    expect(print).toHaveBeenCalledTimes(1);
    print.mockRestore();
    await screen.findByTestId("research-view");

    expect(setItem).not.toHaveBeenCalled();
    expect(cookie).not.toHaveBeenCalled();
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
    expect(router.state.location.search).toBe("");
    expect(router.state.location.pathname).toBe("/report");
  });

  it("keeps batch results in memory", async () => {
    const user = userEvent.setup({ applyAccept: false });
    renderAt("/batch");
    await screen.findByRole("heading", { name: "Batch analysis" });
    await user.upload(
      screen.getByTestId("file-input"),
      new File(["patient_id\ndemo\n"], "p.csv", { type: "text/csv" }),
    );
    await user.click(screen.getByRole("button", { name: /Upload and run/ }));
    await waitFor(() => expect(screen.getByTestId("results-count")).toBeInTheDocument());

    expect(setItem).not.toHaveBeenCalled();
    expect(cookie).not.toHaveBeenCalled();
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("never sends the report's Prepared-for label to the server", async () => {
    const sent: string[] = [];
    server.events.on("request:start", ({ request }) => {
      sent.push(request.url);
      void request
        .clone()
        .text()
        .then((body) => sent.push(body));
    });
    const user = userEvent.setup();
    renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    await user.click(screen.getByRole("button", { name: /Hospital discharge/ }));
    // Research view on the form asks the research models' inputs, so the report can run them
    await user.click(screen.getByRole("switch", { name: /Research view/ }));
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Review/ }));
    await user.click(screen.getByRole("button", { name: /Get report/ }));
    await screen.findByTestId("module-card-B");
    await user.type(screen.getByLabelText("Prepared for"), "Ward 7 handover");
    expect(screen.getByTestId("prepared-for-print")).toHaveTextContent("Ward 7 handover");
    const print = vi.spyOn(window, "print").mockImplementation(() => {});
    await user.click(screen.getByRole("button", { name: /Download PDF/ }));
    print.mockRestore();
    // the research call (Research view is on) is the one request the report itself makes
    await screen.findByTestId("research-view");
    await waitFor(() => expect(sent.some((x) => x.includes("/predict/complications"))).toBe(true));
    await new Promise((r) => setTimeout(r, 50));
    server.events.removeAllListeners();

    expect(sent.some((x) => x.includes("/predict/combined"))).toBe(true);
    expect(sent.filter((x) => /Ward 7|handover/.test(x))).toEqual([]);
  });
});

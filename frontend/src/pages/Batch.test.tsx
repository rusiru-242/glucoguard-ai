import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { describe, expect, it, vi } from "vitest";
import type { CombinedResult } from "@/api/types";
import { buildTableReportCsv } from "@/lib/batchExport";
import { moduleColumns, probabilityMetrics } from "@/lib/batchResults";
import { parseCsv } from "@/lib/csv";
import { checkFile } from "@/lib/upload";
import { renderAt } from "@/test/render";
import { fixtures, JOB_ID, problem, server, url } from "@/test/server";

const csv = (name = "people.csv", body = "patient_id,age_years\ndemo,50\n") =>
  new File([body], name, { type: "text/csv" });

async function setup() {
  const user = userEvent.setup({ applyAccept: false });
  const utils = renderAt("/batch");
  await screen.findByRole("heading", { name: "Batch analysis" });
  return { user, ...utils };
}
const upload = async (user: ReturnType<typeof userEvent.setup>, file: File) => {
  await user.upload(screen.getByTestId("file-input"), file);
  await user.click(screen.getByRole("button", { name: /Upload and run/ }));
};

describe("client-side file checks", () => {
  it("accepts CSV and XLSX only, non-empty and within the size limit", () => {
    expect(checkFile(csv())).toBeNull();
    expect(checkFile(csv("people.xlsx"))).toBeNull();
    expect(checkFile(csv("people.txt"))).toMatch(/not a CSV or Excel/);
    expect(checkFile(csv("empty.csv", ""))).toMatch(/empty/);
    expect(checkFile(csv("big.csv", "x".repeat(2 * 1024 * 1024)), 1)).toMatch(/limit is 1 MB/);
  });
});

describe("batch page", () => {
  it("links the CSV and Excel templates for the chosen module", async () => {
    const { user } = await setup();
    await user.click(screen.getByRole("radio", { name: /Module C/ }));
    expect(screen.getByRole("link", { name: /CSV template/ })).toHaveAttribute(
      "href",
      expect.stringMatching(/\/templates\/readmission\.csv$/),
    );
    expect(screen.getByRole("link", { name: /Excel template/ })).toHaveAttribute(
      "href",
      expect.stringMatching(/\/templates\/readmission\.xlsx$/),
    );
  });

  it("refuses a wrong file type before uploading", async () => {
    const { user } = await setup();
    await user.upload(screen.getByTestId("file-input"), csv("notes.txt"));
    expect(screen.getByText("This file cannot be uploaded")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload and run/ })).toBeDisabled();
  });

  it.each([
    [413, "Payload too large", "The file is larger than 10 MB.", "File too large"],
    [415, "Unsupported media type", "The content is not CSV or XLSX.", "File type not accepted"],
    [
      422,
      "Too many rows to explain",
      "explain=all is limited to 1000 Module C rows; use explain=high_risk or none.",
      "Too many rows to explain",
    ],
  ])("explains a %i response", async (status, title, detail, shown) => {
    server.use(http.post(url("/batch/:module"), () => problem(status, title, detail)));
    const { user } = await setup();
    await upload(user, csv());
    expect(await screen.findByText(shown)).toBeInTheDocument();
    expect(screen.getByText(detail)).toBeInTheDocument();
  });

  it("polls the job, shows summary charts and a filterable results table", async () => {
    const { user } = await setup();
    await upload(user, csv());
    expect(await screen.findByTestId("job-status")).toHaveTextContent(/Done · 5 of 5 rows/);
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100");
    expect(screen.getByTestId("download-csv")).toHaveAttribute(
      "href",
      expect.stringMatching(/results\?format=csv$/),
    );
    await waitFor(() => expect(screen.getAllByTestId("count-chart").length).toBeGreaterThan(2));
    expect(screen.getByText(/2 row\(s\) had invalid values/)).toBeInTheDocument();

    const count = await screen.findByTestId("results-count");
    expect(count).toHaveTextContent("5 of 5 rows");

    await user.selectOptions(screen.getByLabelText("Module"), "A");
    await user.selectOptions(screen.getByLabelText("Status"), "invalid");
    expect(count).toHaveTextContent("1 of 5 rows");

    await user.selectOptions(screen.getByLabelText("Status"), "");
    await user.selectOptions(screen.getByLabelText("Module"), "all");
    await user.type(screen.getByLabelText("Search patient ID"), "demo-003");
    expect(count).toHaveTextContent("1 of 5 rows");
    expect(screen.getAllByTestId("result-row")).toHaveLength(1);
  });

  it("filters by risk tier and opens a row drawer with its explanations", async () => {
    const { user } = await setup();
    await upload(user, csv());
    const count = await screen.findByTestId("results-count");
    await user.selectOptions(screen.getByLabelText("Risk tier"), "Average risk");
    expect(count).toHaveTextContent("1 of 5 rows");

    await user.click(screen.getByRole("button", { name: /Details for row 1/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/Explanations \(top factors\)/)).toBeInTheDocument();
    expect(within(dialog).getAllByText(/raised the estimate/).length).toBeGreaterThan(0);
    expect(within(dialog).getAllByText(/% of this explanation/).length).toBeGreaterThan(0);
  });

  it("sorts by patient ID", async () => {
    const { user } = await setup();
    await upload(user, csv());
    await screen.findByTestId("results-count");
    const ids = () =>
      screen
        .getAllByTestId("result-row")
        .map((r) => within(r).getAllByRole("cell")[1]!.textContent);
    await user.click(screen.getByRole("button", { name: /Patient ID/ }));
    expect(ids()[0]).toBe("demo-001");
    await user.click(screen.getByRole("button", { name: /Patient ID/ }));
    expect(ids()[0]).toBe("demo-005");
  });

  it("shows three pie chart cards below combined summary and an expanded pie card for a single module", async () => {
    const { user } = await setup();
    await upload(user, csv());
    const combinedPies = await screen.findByTestId("combined-pie-charts");
    expect(within(combinedPies).getByTestId("summary-pie-early_detection")).toBeInTheDocument();
    expect(within(combinedPies).getByTestId("summary-pie-complications")).toBeInTheDocument();
    expect(within(combinedPies).getByTestId("summary-pie-readmission")).toBeInTheDocument();
  });

  it("renders an expanded pie chart with explanations and counts for single-module batch", async () => {
    server.use(
      http.get(url(`/batch/jobs/${JOB_ID}/summary`), () =>
        Response.json({
          job_id: JOB_ID,
          module: "A",
          summary: {
            modules: {
              early_detection: {
                status: { ok: 27, invalid: 16, not_applicable: 7 },
                risk_category: { "Lower risk": 10, "Elevated risk": 17 },
                recommend_lab_test: 12,
                rows_missing_required: 0,
              },
            },
          },
        }),
      ),
    );
    const { user } = await setup();
    await user.click(screen.getByRole("radio", { name: /Module A/ }));
    await upload(user, csv());
    const pieCard = await screen.findByTestId("summary-pie-early_detection");
    expect(screen.queryByTestId("combined-pie-charts")).not.toBeInTheDocument();
    expect(within(pieCard).getByText(/27 of 50 rows \(54\.0%\)/)).toBeInTheDocument();
    expect(
      within(pieCard).getByText(/Eligible rows that received a calibrated risk estimate/),
    ).toBeInTheDocument();
  });

  it("sorts by percentage ascending/descending, selects individual disorders, and shows all 4 disorders in Details", async () => {
    const bCsv = [
      "row,patient_id,status,kidney_reduced_probability,kidney_reduced_risk_category,cardiovascular_probability,cardiovascular_risk_category,eye_probability,eye_risk_category,neuropathy_probability,neuropathy_risk_category",
      "1,pat-low,ok,0.12,Lower risk,0.15,Lower risk,0.08,Lower risk,0.10,Lower risk",
      "2,pat-neuro,ok,0.22,Lower risk,0.28,Elevated risk,0.19,Elevated risk,0.74,Elevated risk",
      "3,pat-kidney,ok,0.81,Elevated risk,0.45,Elevated risk,0.31,Elevated risk,0.35,Elevated risk",
      "4,pat-na,not_applicable,,,,,,,,",
    ].join("\n");
    server.use(
      http.get(url(`/batch/jobs/${JOB_ID}`), () =>
        Response.json({
          job_id: JOB_ID,
          module: "B",
          status: "done",
          explain: "high_risk",
          rows_total: 4,
          rows_done: 4,
          progress: 100,
          counts: { ok: 3, not_applicable: 1 },
          errors_summary: {},
          model_versions: {},
          links: {
            results_csv: `/api/v1/batch/jobs/${JOB_ID}/results?format=csv`,
            results_xlsx: `/api/v1/batch/jobs/${JOB_ID}/results?format=xlsx`,
          },
        }),
      ),
      http.get(url(`/batch/jobs/${JOB_ID}/summary`), () =>
        Response.json({
          job_id: JOB_ID,
          module: "B",
          summary: {
            modules: {
              complications: {
                status: { ok: 3, not_applicable: 1 },
                complications: {
                  kidney_reduced: {
                    status: { ok: 3 },
                    risk_category: { "Lower risk": 2, "Elevated risk": 1 },
                  },
                  cardiovascular: {
                    status: { ok: 3 },
                    risk_category: { "Lower risk": 1, "Elevated risk": 2 },
                  },
                  eye: {
                    status: { ok: 3 },
                    risk_category: { "Lower risk": 1, "Elevated risk": 2 },
                  },
                  neuropathy: {
                    status: { ok: 3 },
                    risk_category: { "Lower risk": 1, "Elevated risk": 2 },
                  },
                },
              },
            },
          },
        }),
      ),
      http.get(url(`/batch/jobs/${JOB_ID}/results`), () => new Response(bCsv)),
    );

    const { user } = await setup();
    await user.click(screen.getByRole("radio", { name: /Module B/ }));
    await upload(user, csv());
    await screen.findByTestId("results-count");

    const ids = () =>
      screen
        .getAllByTestId("result-row")
        .map((r) => within(r).getAllByRole("cell")[1]!.textContent);

    // Overall descending: pat-kidney (81%) -> pat-neuro (74%) -> pat-low (15%) -> pat-na (bottom)
    await user.selectOptions(screen.getByLabelText("Sort by %"), "probability:desc");
    expect(ids()).toEqual(["pat-kidney", "pat-neuro", "pat-low", "pat-na"]);

    // In Overall mode, all 4 disorders' percentages are shown directly in the row
    const topRow = screen.getAllByTestId("result-row")[0]!;
    expect(within(topRow).getByText("81.0%")).toBeInTheDocument();
    expect(within(topRow).getByText("45.0%")).toBeInTheDocument();
    expect(within(topRow).getByText("31.0%")).toBeInTheDocument();
    expect(within(topRow).getByText("35.0%")).toBeInTheDocument();

    // Overall ascending: pat-low (15%) -> pat-neuro (74%) -> pat-kidney (81%) -> pat-na (still bottom)
    await user.selectOptions(screen.getByLabelText("Sort by %"), "probability:asc");
    expect(ids()).toEqual(["pat-low", "pat-neuro", "pat-kidney", "pat-na"]);

    // Select Neuropathy disorder + descending: pat-neuro (74%) comes first!
    await user.selectOptions(
      screen.getByLabelText("Disorder / Risk metric"),
      "neuropathy_probability",
    );
    await user.selectOptions(screen.getByLabelText("Sort by %"), "probability:desc");
    expect(ids()[0]).toBe("pat-neuro");

    // Open Details drawer for pat-kidney (row 3) and verify all 4 disorders + percentages are shown
    await user.click(screen.getByRole("button", { name: /Details for row 3/ }));
    const dialog = await screen.findByRole("dialog");
    const box = within(dialog).getByTestId("row-complication-breakdown");
    expect(within(box).getByText("Kidney")).toBeInTheDocument();
    expect(within(box).getByText("81.0%")).toBeInTheDocument();
    expect(within(box).getByText("Cardiovascular")).toBeInTheDocument();
    expect(within(box).getByText("45.0%")).toBeInTheDocument();
    expect(within(box).getByText("Eye (Retinopathy)")).toBeInTheDocument();
    expect(within(box).getByText("31.0%")).toBeInTheDocument();
    expect(within(box).getByText("Neuropathy")).toBeInTheDocument();
    expect(within(box).getByText("35.0%")).toBeInTheDocument();

    // Print / PDF patient button inside Details drawer works
    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});
    await user.click(within(dialog).getByTestId("print-patient-report"));
    await waitFor(() => expect(printSpy).toHaveBeenCalledTimes(1));

    // Close the Details drawer, then test Print / PDF report & Export table CSV
    await user.keyboard("{Escape}");
    expect(screen.getByTestId("export-table-csv")).toBeEnabled();
    await user.click(screen.getByTestId("print-table-report"));
    await waitFor(() => expect(printSpy).toHaveBeenCalledTimes(2));
    printSpy.mockRestore();

    // Verify table report CSV builder outputs clean columns + all disorder percentages
    const parsed = parseCsv(bCsv);
    const bMods = moduleColumns("complications", parsed.columns);
    const overall = probabilityMetrics(bMods)[0];
    const exported = buildTableReportCsv(parsed.rows, bMods, overall);
    expect(exported).toContain("Highest Risk %,Highest Risk Source");
    expect(exported).toContain("pat-kidney,Estimate available,81.0%,Kidney");

    // Verify PDF header includes dataset name and valid/invalid counts & percentages
    const printable = screen.getByTestId("printable-table-report");
    expect(within(printable).getByText("people.csv")).toBeInTheDocument();
    expect(within(printable).getByText(/3 \(75\.0%\)/)).toBeInTheDocument();

    // Save to Reports and verify it appears on /report with category, saved, and delete controls
    await user.click(screen.getByTestId("save-to-reports"));
    await user.click(screen.getByTestId("view-saved-reports-link"));
    await screen.findByTestId("saved-batch-reports");
    expect(screen.getByTestId("saved-reports-count")).toHaveTextContent("1 of 1 saved report(s)");
    await user.selectOptions(screen.getByLabelText("Saved filter"), "saved");
    expect(screen.getByTestId("saved-reports-count")).toHaveTextContent("1 of 1 saved report(s)");
    await user.selectOptions(screen.getByLabelText("Category"), "early-detection");
    expect(screen.getByTestId("saved-reports-count")).toHaveTextContent("0 of 1 saved report(s)");
    await user.selectOptions(screen.getByLabelText("Category"), "complications");
    expect(screen.getByTestId("saved-reports-count")).toHaveTextContent("1 of 1 saved report(s)");

    // Delete batch report removes it from history
    await user.click(screen.getByRole("button", { name: /Delete saved report people\.csv/ }));
    expect(await screen.findByText(/No batch analyses yet/)).toBeInTheDocument();
  });

  it("supports filtering, editing/continuing, and deleting patient assessment history on /report", async () => {
    const user = userEvent.setup();
    renderAt("/report", {
      request: {
        patient_id: "demo-hist-1",
        demographics: { age_years: 45, sex: "female" },
        diabetes: { diagnosed_diabetes: false },
      },
      result: fixtures.combined as unknown as CombinedResult,
    });
    const hist = await screen.findByTestId("patient-history-section");
    expect(within(hist).getByTestId("patient-history-count")).toHaveTextContent(
      "1 of 1 patient assessment(s)",
    );

    // Filter by Saved only -> 0 until saved, then 1 after saving
    await user.selectOptions(within(hist).getByLabelText("Saved filter"), "saved");
    expect(within(hist).getByTestId("patient-history-count")).toHaveTextContent(
      "0 of 1 patient assessment(s)",
    );
    await user.selectOptions(within(hist).getByLabelText("Saved filter"), "all");
    await user.click(within(hist).getByRole("button", { name: /^Save$/ }));
    await user.selectOptions(within(hist).getByLabelText("Saved filter"), "saved");
    expect(within(hist).getByTestId("patient-history-count")).toHaveTextContent(
      "1 of 1 patient assessment(s)",
    );

    // Delete patient assessment removes it from history and clears active report
    await user.click(within(hist).getByRole("button", { name: /Delete patient assessment/ }));
    expect(await screen.findByText("No report yet")).toBeInTheDocument();
  });

  it("requires username and password sign in before entering the app", async () => {
    const user = userEvent.setup();
    renderAt("/", undefined, { user: null });
    expect(await screen.findByTestId("login-card")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Primary" })).not.toBeInTheDocument();

    await user.type(screen.getByLabelText("Username"), "Rusiru");
    await user.type(screen.getByLabelText("Password"), "wrong");
    await user.click(screen.getByTestId("login-submit"));
    expect(await screen.findByText("Invalid username or password.")).toBeInTheDocument();

    await user.clear(screen.getByLabelText("Password"));
    await user.type(screen.getByLabelText("Password"), "Rusiru@123");
    await user.click(screen.getByTestId("login-submit"));
    expect(await screen.findByTestId("nav-user")).toHaveTextContent("Rusiru");
  });
});

describe("deployment limits (GET /limits)", () => {
  it("uses the server's defaults and caps on the free plan", async () => {
    let sent = "";
    server.use(
      http.get(url("/limits"), () => Response.json(fixtures.limitsRenderFree)),
      http.post(url("/batch/:module"), ({ request }) => {
        sent = new URL(request.url).searchParams.get("explain") ?? "";
        return Response.json(
          { job_id: JOB_ID, module: "combined", status: "queued", rows: 1, links: {} },
          { status: 202 },
        );
      }),
    );
    const { user } = await setup();
    expect(await screen.findByTestId("batch-limits")).toHaveTextContent(
      "This server accepts files of up to 1,000 rows and 10 MB.",
    );
    const select = screen.getByLabelText(/Explanations/) as HTMLSelectElement;
    await waitFor(() => expect(select.value).toBe("none"));
    const option = (v: string) => within(select).getByRole("option", { name: new RegExp(v) });
    expect(option("None").textContent).toBe("None (fastest) (default)");
    expect(option("High-risk").textContent).toBe("High-risk rows only (files up to 200 rows)");
    // combined files carry readmission rows: explain=all is refused by this server
    expect((option("All rows") as HTMLOptionElement).disabled).toBe(true);
    await upload(user, csv());
    await waitFor(() => expect(sent).toBe("none"));
  });

  it("keeps high-risk explanations as the default elsewhere", async () => {
    await setup();
    const select = screen.getByLabelText(/Explanations/) as HTMLSelectElement;
    await screen.findByTestId("batch-limits");
    expect(select.value).toBe("high_risk");
    const all = within(select).getByRole("option", { name: /All rows/ }) as HTMLOptionElement;
    expect(all.disabled).toBe(false);
    expect(all.textContent).toBe("All rows (Module C: at most 1,000 rows)");
  });
});

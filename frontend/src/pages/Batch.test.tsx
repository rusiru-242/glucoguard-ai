import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { describe, expect, it } from "vitest";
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

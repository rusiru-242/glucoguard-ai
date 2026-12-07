import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Evaluation } from "@/api/types";
import { renderAt } from "@/test/render";
import { EVALUATIONS } from "@/test/server";

const ev = (id: string) => EVALUATIONS[id] as Evaluation;

describe("model performance dashboard", () => {
  it("renders the curves, tables and global importance from the dashboard JSON", async () => {
    renderAt("/models");
    // first render of the lazy /models route (charts): its cold module load can pass 5 s on a fresh clone
    expect(await screen.findByTestId("val-vs-test", {}, { timeout: 12000 })).toBeInTheDocument();
    for (const id of ["chart-roc", "chart-pr", "chart-calibration", "chart-decision"]) {
      expect(screen.getByTestId(id)).toBeInTheDocument();
    }
    const e = ev("module_a.elevated_risk");
    expect(screen.getByTestId("chart-roc")).toHaveTextContent(
      e.summary.roc_auc.estimate.toFixed(3),
    );
    const rows = within(screen.getByTestId("val-vs-test")).getAllByRole("row");
    expect(rows.length - 1).toBe(Object.keys(e.val_vs_test.metrics).length);

    const cm = e.confusion_matrices.primary!;
    expect(screen.getByTestId("confusion")).toHaveTextContent(cm.tp.toLocaleString());
    const candidates = within(screen.getByTestId("candidates")).getAllByRole("row");
    expect(candidates.length - 1).toBe(e.candidates.length);
    expect(await screen.findByTestId("global-importance")).toBeInTheDocument();
  });

  it("highlights flagged subgroups", async () => {
    renderAt("/models");
    const table = await screen.findByTestId("subgroups");
    const flagged = ev("module_a.elevated_risk").subgroups.filter((s) => s.flagged).length;
    expect(table.querySelectorAll('tr[data-flagged="true"]')).toHaveLength(flagged);
    expect(flagged).toBeGreaterThan(0);
    expect(within(table).getAllByText("Flagged")).toHaveLength(flagged);
  });

  it("shows kidney reduced (primary) and full side by side, and Module C tiers", async () => {
    const user = userEvent.setup();
    renderAt("/models");
    await user.click(await screen.findByRole("tab", { name: /Kidney \(primary\)/ }));
    const cmp = await screen.findByTestId("kidney-comparison");
    expect(cmp).toHaveTextContent(/BUN/);
    expect(cmp).toHaveTextContent(
      ev("module_b.kidney_reduced").summary.roc_auc.estimate.toFixed(3),
    );
    expect(cmp).toHaveTextContent(ev("module_b.kidney").summary.roc_auc.estimate.toFixed(3));

    await user.click(screen.getByRole("tab", { name: /readmission/ }));
    expect(await screen.findByTestId("tiers")).toBeInTheDocument();
  });

  it("keeps the survival model marked exploratory", async () => {
    renderAt("/models");
    expect(await screen.findByTestId("survival-card")).toHaveTextContent(
      /Exploratory — not used for any claim/,
    );
  });
});

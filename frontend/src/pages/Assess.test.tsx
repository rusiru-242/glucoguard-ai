import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderAt } from "@/test/render";

const preview = (m: string) => screen.getByTestId(`preview-${m}`);

describe("assessment form", () => {
  it("updates the modules-that-will-run preview from the example buttons", async () => {
    const user = userEvent.setup();
    renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });

    await user.click(screen.getByRole("button", { name: /Undiagnosed adult/ }));
    expect(preview("A")).toHaveAttribute("data-will-run", "true");
    expect(preview("B")).toHaveAttribute("data-will-run", "false");

    await user.click(screen.getByRole("button", { name: /Diagnosed patient/ }));
    expect(preview("A")).toHaveAttribute("data-will-run", "false");
    expect(preview("B")).toHaveAttribute("data-will-run", "true");
    expect(preview("C")).toHaveAttribute("data-will-run", "false");

    await user.click(screen.getByRole("button", { name: /Hospital discharge/ }));
    expect(preview("C")).toHaveAttribute("data-will-run", "true");
  });

  it("marks needed fields and shows a range error before moving on", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });

    expect(screen.getByTestId("need-demographics.age_years")).toHaveTextContent(/Needed/);
    expect(screen.getByTestId("need-demographics.income_poverty_ratio")).toHaveTextContent(
      "Optional",
    );
    const age = container.querySelector<HTMLInputElement>("#demographics__age_years")!;
    await user.type(age, "300");
    await user.click(screen.getByRole("button", { name: /Next/ }));
    expect(await screen.findByText(/Must be at most 120/)).toBeInTheDocument();
    expect(age).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("heading", { name: "Demographics" })).toBeInTheDocument();
  });

  it("submits the example diagnosed patient and opens the report with three module cards", async () => {
    const user = userEvent.setup();
    renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    await user.click(screen.getByRole("button", { name: /Hospital discharge/ }));
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Review/ }));
    await user.click(screen.getByRole("button", { name: /Get report/ }));
    await waitFor(() => expect(screen.getByTestId("module-card-A")).toBeInTheDocument());
    expect(screen.getByTestId("module-card-B")).toBeInTheDocument();
    expect(screen.getByTestId("module-card-C")).toBeInTheDocument();
  });

  it("puts required fields first, collapses the rest and shows computed values read-only", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Measurements/ }));

    // BMI is computed, not asked
    expect(container.querySelector("#measurements__bmi")).toBeNull();
    const more = screen.getByTestId("more-details");
    expect(more).not.toHaveAttribute("open");
    expect(within(more).getByLabelText(/diastolic/i)).toBeInTheDocument();

    await user.type(container.querySelector("#measurements__height_cm")!, "162");
    await user.type(container.querySelector("#measurements__weight_kg")!, "82.4");
    expect(screen.getByTestId("derived-bmi")).toHaveTextContent("31.4");
  });

  it("collapses the Module C drug list with every drug at No", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Hospital encounter/ }));
    const list = screen.getByTestId("medication-list");
    expect(list).not.toHaveAttribute("open");
    expect(list).toHaveTextContent(/all “No”/);
    const insulin = container.querySelector<HTMLSelectElement>("#hospital_encounter__med_insulin")!;
    expect(insulin.value).toBe("No");
    expect(screen.getByRole("group", { name: /Primary diagnosis/ })).toBeInTheDocument();
  });

  it("lists what each module is missing before submit", async () => {
    const user = userEvent.setup();
    renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    await user.click(screen.getByRole("button", { name: /Hospital discharge/ }));
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Hospital encounter/ }));
    const container = document.body;
    await user.clear(container.querySelector("#hospital_encounter__number_inpatient")!);
    await user.clear(container.querySelector("#hospital_encounter__diag_1")!);
    expect(screen.getByTestId("step-missing-hospital_encounter")).toHaveTextContent("2 missing");
    await user.click(within(steps).getByRole("button", { name: /Review/ }));
    const c = screen.getByTestId("checklist-C");
    expect(c).toHaveAttribute("data-state", "missing");
    expect(c).toHaveTextContent(/inpatient/i);
    expect(c).toHaveTextContent(/diagnosis/i);
    expect(screen.getByTestId("checklist-B")).toHaveAttribute("data-state", "ready");
    expect(screen.getByTestId("checklist-A")).toHaveAttribute("data-state", "not-applicable");
  });
});

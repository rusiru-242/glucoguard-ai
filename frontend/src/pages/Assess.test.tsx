import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { INPUT_ORDER, STEPS } from "@/lib/layout";
import { toKey } from "@/lib/validation";
import { renderAt } from "@/test/render";

const preview = (m: string) => screen.getByTestId(`preview-${m}`);

describe("assessment form", () => {
  it("updates the modules-that-will-run preview from the example buttons", async () => {
    const user = userEvent.setup();
    renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });

    await user.click(screen.getByRole("button", { name: /P1 Healthy adult/ }));
    expect(preview("A")).toHaveAttribute("data-will-run", "true");
    expect(preview("B")).toHaveAttribute("data-will-run", "false");

    await user.click(screen.getByRole("button", { name: /P3 Diagnosed patient/ }));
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

    // an empty form: not diagnosed, so Module A will run and needs every input its models use
    expect(screen.getByTestId("need-demographics.age_years")).toHaveTextContent(
      "Required for Module A",
    );
    expect(screen.getByTestId("need-demographics.income_poverty_ratio")).toHaveTextContent(
      "Required for Module A",
    );
    const age = container.querySelector<HTMLInputElement>("#demographics__age_years")!;
    await user.type(age, "300");
    await user.click(screen.getByRole("button", { name: /Next/ }));
    expect(await screen.findByText(/Must be at most 120/)).toBeInTheDocument();
    expect(age).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("heading", { name: "Patient & demographics" })).toBeInTheDocument();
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

  it("shows computed values read-only in their place", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Body measurements/ }));

    // BMI is computed, not asked, and shown between weight and waist
    expect(container.querySelector("#measurements__bmi")).toBeNull();
    await user.type(container.querySelector("#measurements__height_cm")!, "162");
    await user.type(container.querySelector("#measurements__weight_kg")!, "82.4");
    const bmi = screen.getByTestId("derived-bmi");
    expect(bmi).toHaveTextContent("31.4");
    const weight = container.querySelector("#measurements__weight_kg")!;
    const waist = container.querySelector("#measurements__waist_cm")!;
    expect(weight.compareDocumentPosition(bmi) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(bmi.compareDocumentPosition(waist) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("moves the keyboard focus through the inputs in visual order", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Body measurements/ }));
    container.querySelector<HTMLInputElement>("#measurements__height_cm")!.focus();
    await user.tab();
    expect(document.activeElement?.id).toBe("measurements__weight_kg");
    await user.tab();
    expect(document.activeElement?.id).toBe("measurements__waist_cm");
  });

  it("renders every input in configs/form_layout.yaml order", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    // make every conditional input visible
    await user.click(screen.getByRole("button", { name: /P4 Hospital discharge/ }));
    await user.click(screen.getByRole("switch", { name: /Research view/ }));
    await user.selectOptions(container.querySelector("#demographics__sex")!, "female");
    const nav = screen.getByRole("navigation", { name: "Form steps" });
    const seen: string[] = [];
    for (const step of STEPS) {
      await user.click(within(nav).getByRole("button", { name: new RegExp(step.title) }));
      const card = screen
        .getByRole("heading", { level: 2, name: step.title })
        .closest("div")!.parentElement!;
      card
        // Radix switches add a hidden, untabbable checkbox inside forms: not an input
        .querySelectorAll<HTMLElement>("input:not([aria-hidden=true]), select")
        .forEach((el) => seen.push(el.id));
    }
    expect(seen).toEqual(INPUT_ORDER.map((id) => (id.includes(".") ? toKey(id) : id)));
  });

  it("shows HbA1c and age at diagnosis only when diagnosed, pregnancy only for women", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    expect(container.querySelector("#demographics__pregnant")).toBeNull();
    await user.selectOptions(container.querySelector("#demographics__sex")!, "female");
    expect(container.querySelector("#demographics__pregnant")).not.toBeNull();

    const nav = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(nav).getByRole("button", { name: /Diabetes/ }));
    expect(container.querySelector("#labs__hba1c")).toBeNull();
    expect(container.querySelector("#diabetes__age_at_diagnosis")).toBeNull();
    expect(container.querySelector("#diabetes__taking_insulin")).not.toBeNull();
    await user.selectOptions(container.querySelector("#diabetes__diagnosed_diabetes")!, "true");
    expect(container.querySelector("#labs__hba1c")).not.toBeNull();
    expect(container.querySelector("#diabetes__age_at_diagnosis")).not.toBeNull();
  });

  it("asks for BUN only in Research view", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    const nav = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(nav).getByRole("button", { name: /Lab results/ }));
    expect(container.querySelector("#labs__bun")).toBeNull();
    await user.click(screen.getByRole("switch", { name: /Research view/ }));
    expect(container.querySelector("#labs__bun")).not.toBeNull();
  });

  it("shows the hospital encounter only when the discharge switch is on", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    const nav = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(nav).getByRole("button", { name: /Hospital encounter/ }));
    expect(container.querySelector("#hospital_encounter__admission_type")).toBeNull();
    await user.click(screen.getByRole("switch", { name: /being discharged from hospital/ }));
    for (const title of ["Admission", "This stay", "Prior visits (past year)", "Diagnoses"]) {
      expect(screen.getByRole("heading", { level: 3, name: title })).toBeInTheDocument();
    }
    expect(container.querySelector("#hospital_encounter__age_band")).toBeNull();
    expect(screen.getByTestId("derived-age_band")).toBeInTheDocument();
    const list = screen.getByTestId("medication-list");
    expect(list).not.toHaveAttribute("open");
    expect(list).toHaveTextContent(/all “No”/);
    const insulin = container.querySelector<HTMLSelectElement>("#hospital_encounter__med_insulin")!;
    expect(insulin.value).toBe("No");
    const diag = container.querySelector<HTMLInputElement>("#hospital_encounter__diag_1")!;
    expect(diag).toHaveAttribute("list", "icd9-codes");
    await user.type(diag, "428");
    expect(screen.getByText("ICD-9 428 · Heart failure")).toBeInTheDocument();
  });

  it("lists what each module is missing before submit", async () => {
    const user = userEvent.setup();
    renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    await user.click(screen.getByRole("button", { name: /P4 Hospital discharge/ }));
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

describe("required fields", () => {
  it("marks required inputs with * and updates them when the diagnosis changes", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    expect(screen.getByTestId("required-legend")).toHaveTextContent(
      "required for the modules that will run",
    );
    const education = container.querySelector("#demographics__education")!;
    expect(education).toHaveAttribute("aria-required", "true");

    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Diabetes/ }));
    await user.selectOptions(container.querySelector("#diabetes__diagnosed_diabetes")!, "true");
    const hba1c = container.querySelector("#labs__hba1c")!;
    expect(hba1c).toHaveAttribute("aria-required", "true");
    expect(screen.getByTestId("need-labs.hba1c")).toHaveTextContent("Required for Module B");
    await user.click(within(steps).getByRole("button", { name: /Patient & demographics/ }));
    expect(container.querySelector("#demographics__education")).not.toHaveAttribute(
      "aria-required",
    );
    expect(screen.getByTestId("need-demographics.education")).toHaveTextContent("Used by Module A");
  });

  it("shows an inline message on an empty required input, linked by aria-describedby", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    const age = container.querySelector<HTMLInputElement>("#demographics__age_years")!;
    await user.click(age);
    await user.tab();
    await waitFor(() => expect(age).toHaveAttribute("aria-invalid", "true"));
    const msg = container.querySelector("#demographics__age_years-err")!;
    expect(msg).toHaveTextContent("Required for Module A");
    expect(age.getAttribute("aria-describedby")).toContain(msg.id);
    // an empty required input does not stop "Next"; a value out of range does
    await user.click(screen.getByRole("button", { name: /Next/ }));
    expect(screen.getByRole("heading", { name: "Body measurements" })).toBeInTheDocument();
  });

  it("keeps Get report disabled until every required field is filled, with linked gaps", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    await user.click(screen.getByRole("button", { name: /P3 Diagnosed patient/ }));
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Blood pressure/ }));
    await user.clear(container.querySelector("#measurements__diastolic_bp")!);
    expect(screen.getByTestId("step-missing-blood_pressure")).toHaveTextContent("1 missing");
    expect(screen.getByTestId("step-complete-patient")).toHaveTextContent("Complete");

    await user.click(within(steps).getByRole("button", { name: /Review/ }));
    const submit = screen.getByTestId("submit-report");
    expect(submit).toBeDisabled();
    const summary = screen.getByTestId("missing-summary");
    expect(summary).toHaveTextContent("1 required field missing");
    await user.click(within(summary).getByRole("button", { name: /Diastolic/ }));
    const dbp = container.querySelector<HTMLInputElement>("#measurements__diastolic_bp")!;
    await waitFor(() => expect(dbp).toHaveFocus());
    await user.type(dbp, "78");
    await user.click(within(steps).getByRole("button", { name: /Review/ }));
    expect(screen.queryByTestId("missing-summary")).toBeNull();
    expect(screen.getByTestId("submit-report")).toBeEnabled();
  });

  it("lists the missing fields per module in the preview, as links", async () => {
    const user = userEvent.setup();
    const { container } = renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    await user.click(screen.getByRole("button", { name: /P4 Hospital discharge/ }));
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Hospital encounter/ }));
    await user.selectOptions(container.querySelector("#hospital_encounter__payer_code")!, "");
    const c = preview("C");
    expect(c).toHaveTextContent("1 required field missing");
    await user.click(within(c).getByRole("button", { name: /payer/i }));
    await waitFor(() =>
      expect(container.querySelector("#hospital_encounter__payer_code")).toHaveFocus(),
    );
  });

  it("sends strict=true with the complete example", async () => {
    const { server, url } = await import("@/test/server");
    const { http, HttpResponse } = await import("msw");
    const combined = (await import("@examples/combined.json")).default;
    const seen: string[] = [];
    server.use(
      http.post(url("/predict/combined"), ({ request }) => {
        seen.push(new URL(request.url).search);
        return HttpResponse.json(combined);
      }),
    );
    const user = userEvent.setup();
    renderAt("/assess");
    await screen.findByRole("heading", { name: "Individual assessment" });
    await user.click(screen.getByRole("button", { name: /P2 High-risk adult/ }));
    const steps = screen.getByRole("navigation", { name: "Form steps" });
    await user.click(within(steps).getByRole("button", { name: /Review/ }));
    await user.click(screen.getByTestId("submit-report"));
    await waitFor(() => expect(seen).toHaveLength(1));
    expect(new URLSearchParams(seen[0]).get("strict")).toBe("true");
  });
});

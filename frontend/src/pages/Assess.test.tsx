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
});

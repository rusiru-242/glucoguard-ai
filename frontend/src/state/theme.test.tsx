import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { makeQueryClient, routes } from "@/App";
import { AssessmentProvider } from "@/state/assessment";
import { ThemeProvider } from "@/state/theme";

describe("theme", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.documentElement.classList.remove("dark");
  });

  it("starts light even when the system prefers dark, and switches on request", async () => {
    vi.spyOn(window, "matchMedia").mockImplementation(
      (query: string) =>
        ({
          matches: query.includes("dark"),
          media: query,
          onchange: null,
          addListener: () => {},
          removeListener: () => {},
          addEventListener: () => {},
          removeEventListener: () => {},
          dispatchEvent: () => false,
        }) as MediaQueryList,
    );
    render(
      <QueryClientProvider client={makeQueryClient()}>
        <ThemeProvider>
          <AssessmentProvider>
            <RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/about"] })} />
          </AssessmentProvider>
        </ThemeProvider>
      </QueryClientProvider>,
    );
    const toggle = await screen.findByRole("button", { name: "Switch to dark mode" });
    expect(document.documentElement).not.toHaveClass("dark");
    await userEvent.setup().click(toggle);
    expect(document.documentElement).toHaveClass("dark");
    expect(screen.getByRole("button", { name: "Switch to light mode" })).toBeInTheDocument();
  });
});

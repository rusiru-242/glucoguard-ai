import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { CombinedInput, CombinedResult } from "@/api/types";
import { makeQueryClient, routes } from "@/App";
import { AssessmentProvider } from "@/state/assessment";
import { ThemeProvider } from "@/state/theme";

/** Render the real route tree at `path` with fresh in-memory providers. */
export function renderAt(
  path: string,
  initial?: { request: CombinedInput; result: CombinedResult },
) {
  const client = makeQueryClient();
  client.setDefaultOptions({ queries: { retry: false, refetchOnWindowFocus: false } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const utils = render(
    <QueryClientProvider client={client}>
      <ThemeProvider initial="light">
        <AssessmentProvider initial={initial}>
          <RouterProvider router={router} />
        </AssessmentProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
  return { ...utils, router, client };
}

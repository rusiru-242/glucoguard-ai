import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { CombinedInput, CombinedResult } from "@/api/types";
import { makeQueryClient, routes } from "@/App";
import { AssessmentProvider } from "@/state/assessment";
import { AuthProvider } from "@/state/auth";
import { SavedReportsProvider, type SavedBatchReport } from "@/state/savedReports";
import { ThemeProvider } from "@/state/theme";

/** Render the real route tree at `path` with fresh in-memory providers. */
export function renderAt(
  path: string,
  initial?: { request: CombinedInput; result: CombinedResult },
  options?: { user?: string | null; savedReports?: SavedBatchReport[] },
) {
  const client = makeQueryClient();
  client.setDefaultOptions({ queries: { retry: false, refetchOnWindowFocus: false } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const initialUser = options && "user" in options ? (options.user ?? null) : "Rusiru";
  const utils = render(
    <QueryClientProvider client={client}>
      <ThemeProvider initial="light">
        <AuthProvider initialUser={initialUser}>
          <SavedReportsProvider initial={options?.savedReports ?? []}>
            <AssessmentProvider initial={initial}>
              <RouterProvider router={router} />
            </AssessmentProvider>
          </SavedReportsProvider>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
  return { ...utils, router, client };
}

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { createBrowserRouter, RouterProvider, type RouteObject } from "react-router";
import { Layout } from "@/components/Layout";
import { HomePage } from "@/pages/Home";
import { NotFoundPage } from "@/pages/NotFound";
import { AssessmentProvider } from "@/state/assessment";
import { AuthProvider } from "@/state/auth";
import { SavedReportsProvider } from "@/state/savedReports";
import { ThemeProvider } from "@/state/theme";

export const routes: RouteObject[] = [
  {
    path: "/",
    element: <Layout />,
    children: [
      { index: true, element: <HomePage /> },
      {
        path: "assess",
        lazy: () => import("@/pages/Assess").then((m) => ({ Component: m.AssessPage })),
      },
      // chart-heavy pages load on demand (code splitting)
      {
        path: "report",
        lazy: () => import("@/pages/Report").then((m) => ({ Component: m.ReportPage })),
      },
      {
        path: "batch",
        lazy: () => import("@/pages/Batch").then((m) => ({ Component: m.BatchPage })),
      },
      {
        path: "models",
        lazy: () => import("@/pages/Models").then((m) => ({ Component: m.ModelsPage })),
      },
      {
        path: "about",
        lazy: () => import("@/pages/About").then((m) => ({ Component: m.AboutPage })),
      },
      {
        path: "login",
        lazy: () => import("@/pages/Login").then((m) => ({ Component: m.LoginPage })),
      },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];

export function makeQueryClient(): QueryClient {
  // In-memory cache only; nothing is persisted.
  return new QueryClient({
    defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
  });
}

export function App() {
  const [client] = useState(makeQueryClient);
  const [router] = useState(() => createBrowserRouter(routes));
  return (
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <AuthProvider>
          <SavedReportsProvider>
            <AssessmentProvider>
              <RouterProvider router={router} />
            </AssessmentProvider>
          </SavedReportsProvider>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}

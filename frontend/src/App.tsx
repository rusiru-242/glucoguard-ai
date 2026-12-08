import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { createBrowserRouter, RouterProvider, type RouteObject } from "react-router";
import { Layout } from "@/components/Layout";
import { HomePage } from "@/pages/Home";
import { NotFoundPage } from "@/pages/NotFound";
import { AssessmentProvider } from "@/state/assessment";
import { AuthProvider, useAuth } from "@/state/auth";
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

/** Remounts per-account providers on sign-in / sign-out so one account never sees another's state. */
function AccountScopedProviders({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const scopeKey = user ?? "__signed_out__";
  return (
    <SavedReportsProvider key={`sr-${scopeKey}`}>
      <AssessmentProvider key={`as-${scopeKey}`}>{children}</AssessmentProvider>
    </SavedReportsProvider>
  );
}

export function App() {
  const [client] = useState(makeQueryClient);
  const [router] = useState(() => createBrowserRouter(routes));
  return (
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <AuthProvider>
          <AccountScopedProviders>
            <RouterProvider router={router} />
          </AccountScopedProviders>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}

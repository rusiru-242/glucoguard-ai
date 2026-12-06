import { Activity, FlaskConical, Moon, Sun } from "lucide-react";
import { NavLink, Outlet } from "react-router";
import { ResearchBanner } from "@/components/ResearchBanner";
import { cn } from "@/lib/utils";
import { useTheme } from "@/state/theme";

const NAV = [
  { to: "/", label: "Home", end: true },
  { to: "/assess", label: "Assessment" },
  { to: "/report", label: "Report" },
  { to: "/batch", label: "Batch" },
  { to: "/models", label: "Model performance" },
  { to: "/about", label: "Methods & limitations" },
];

export function Layout() {
  const { theme, toggle } = useTheme();
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <ResearchBanner />
      <header className="no-print border-b border-border bg-surface">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <NavLink to="/" className="flex items-center gap-2" aria-label="GlucoGuard AI home">
            <span className="flex size-9 items-center justify-center rounded-lg bg-primary text-primary-fg">
              <Activity className="size-5" aria-hidden />
            </span>
            <span className="leading-tight">
              <span className="block font-bold">GlucoGuard AI</span>
              <span className="block text-xs text-muted">Detect → Protect → Predict</span>
            </span>
          </NavLink>
          <nav aria-label="Main" className="flex flex-1 flex-wrap gap-1">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                className={({ isActive }) =>
                  cn(
                    "rounded-md px-3 py-2 text-sm font-medium",
                    isActive ? "bg-surface-muted text-fg" : "text-muted hover:text-fg",
                  )
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
          <button
            type="button"
            onClick={toggle}
            className="rounded-md p-2 text-muted hover:bg-surface-muted hover:text-fg"
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          >
            {theme === "dark" ? <Sun className="size-5" /> : <Moon className="size-5" />}
          </button>
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-7xl flex-1 px-4 py-8">
        <Outlet />
      </main>
      <footer className="no-print border-t border-border bg-surface">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-2 px-4 py-4 text-xs text-muted">
          <FlaskConical className="size-4" aria-hidden />
          <span>
            GlucoGuard AI is a research prototype. It is not a medical device and does not diagnose,
            screen for or predict disease for individual care.
          </span>
        </div>
      </footer>
    </div>
  );
}

import { ClipboardList, LogIn, LogOut, Menu, Moon, Sun, User, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { APP_VERSION } from "@/lib/version";
import { LoginCard } from "@/components/LoginCard";
import { Logo } from "@/components/Logo";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useOptionalAssessment } from "@/state/assessment";
import { useAuth } from "@/state/auth";
import { useTheme } from "@/state/theme";
import { ServerWake } from "@/components/ServerWake";

const NAV = [
  { to: "/", label: "Home", end: true },
  { to: "/assess", label: "Assessment" },
  { to: "/report", label: "Reports" },
  { to: "/batch", label: "Batch" },
  { to: "/models", label: "Model performance" },
  { to: "/about", label: "Methods & limitations" },
];

function ThemeToggle() {
  const { theme, toggle } = useTheme();
  return (
    <button
      type="button"
      onClick={toggle}
      className="inline-flex size-10 items-center justify-center rounded-md border border-primary/20 bg-surface/70 text-primary transition-colors duration-150 ease-out hover:bg-primary-container"
      aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
    >
      {theme === "dark" ? <Sun className="size-5" /> : <Moon className="size-5" />}
    </button>
  );
}

function Brand() {
  return (
    <NavLink to="/" className="flex items-center gap-3 rounded-md">
      <Logo />
      <span className="leading-tight">
        <span className="block text-title-lg text-fg">GlucoGuard AI</span>
        <span className="block text-label-sm text-muted">Detect → Protect → Predict</span>
      </span>
    </NavLink>
  );
}

/** Below md the main navigation is a drawer behind a menu button (new_design mobile header). */
function useMenu() {
  const { pathname } = useLocation();
  // open on the page it was opened on: navigating closes it
  const [openAt, setOpenAt] = useState<string | null>(null);
  const open = openAt === pathname;
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpenAt(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);
  return { open, toggle: () => setOpenAt(open ? null : pathname) };
}

function AuthControls() {
  const { user, logout } = useAuth();
  if (!user) {
    return (
      <Link
        to="/login"
        className={buttonVariants({ variant: "outline", size: "sm" })}
        data-testid="nav-login"
      >
        <LogIn className="size-4" aria-hidden />
        <span className="hidden sm:inline">Sign in</span>
      </Link>
    );
  }
  return (
    <div className="flex items-center gap-1.5">
      <span
        className="hidden items-center gap-1 rounded-md bg-primary-container px-2.5 py-1 text-xs font-semibold text-on-primary-container sm:inline-flex"
        data-testid="nav-user"
      >
        <User className="size-3.5" aria-hidden />
        {user}
      </span>
      <button
        type="button"
        onClick={logout}
        className={buttonVariants({ variant: "ghost", size: "sm" })}
        aria-label="Sign out"
        data-testid="nav-logout"
      >
        <LogOut className="size-4" aria-hidden />
        <span className="hidden sm:inline">Sign out</span>
      </button>
    </div>
  );
}

export function Layout() {
  const menu = useMenu();
  const { user, requireAuth } = useAuth();
  const assessment = useOptionalAssessment();
  const { pathname } = useLocation();
  const prevPathRef = useRef(pathname);

  // Leaving /report to another navbar route closes the open report view while keeping it in history
  useEffect(() => {
    if (prevPathRef.current === "/report" && pathname !== "/report") {
      assessment?.closeActiveReport();
    }
    prevPathRef.current = pathname;
  }, [pathname, assessment]);

  if (requireAuth && !user) {
    return (
      <div className="flex min-h-screen flex-col">
        <header className="no-print mx-auto flex w-full max-w-6xl items-center justify-between px-4 pt-6 md:px-6">
          <div className="flex items-center gap-3">
            <Logo />
            <span className="leading-tight">
              <span className="block text-title-lg text-fg">GlucoGuard AI</span>
              <span className="block text-label-sm text-muted">Detect → Protect → Predict</span>
            </span>
          </div>
          <ThemeToggle />
        </header>
        <main
          id="main"
          className="mx-auto flex w-full max-w-6xl flex-1 items-center justify-center px-4 py-10 md:px-6"
        >
          <LoginCard
            title="Sign in to GlucoGuard AI"
            description="Enter your authorised username and password to access the platform."
          />
        </main>
        <footer className="no-print border-t border-border/60 py-4 text-center text-xs text-muted">
          GlucoGuard AI v{APP_VERSION} · Research prototype — not a clinical diagnosis tool.
        </footer>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <header className="no-print sticky top-0 z-30 mx-auto w-full max-w-6xl px-4 pt-3 pb-2 md:px-6">
        <div className="chrome-panel px-4 py-3 backdrop-blur-md md:px-6">
          <div className="grid grid-cols-[1fr_auto] items-center gap-3 md:grid-cols-[1fr_auto_1fr]">
            <div className="hidden md:block">
              <Link to="/assess" className={buttonVariants({ size: "sm" })}>
                <ClipboardList aria-hidden />
                Start assessment
              </Link>
            </div>
            <div className="justify-self-start md:justify-self-center">
              <Brand />
            </div>
            <div className="flex items-center gap-2 justify-self-end">
              <AuthControls />
              <ThemeToggle />
              <button
                type="button"
                onClick={menu.toggle}
                aria-expanded={menu.open}
                aria-controls="main-nav"
                aria-label={menu.open ? "Close navigation menu" : "Open navigation menu"}
                className="inline-flex size-10 items-center justify-center rounded-md border border-primary/20 bg-surface/70 text-primary transition-colors duration-150 ease-out hover:bg-primary-container md:hidden"
              >
                {menu.open ? (
                  <X className="size-5" aria-hidden />
                ) : (
                  <Menu className="size-5" aria-hidden />
                )}
              </button>
            </div>
          </div>
          <div
            className={cn(
              "mt-3 border-t border-primary/15 pt-2 md:block",
              menu.open ? "block" : "hidden",
            )}
          >
            <nav
              id="main-nav"
              aria-label="Main"
              className="flex flex-col gap-1 md:flex-row md:flex-wrap md:justify-center md:gap-x-4"
            >
              {NAV.map((n) => (
                <NavLink
                  key={n.to}
                  to={n.to}
                  end={n.end}
                  className={({ isActive }) =>
                    cn(
                      "rounded-md px-3 py-2.5 text-label-lg transition-colors duration-150 ease-out md:rounded-none md:border-b-2 md:px-2 md:py-1.5",
                      isActive
                        ? "bg-primary-container text-on-primary-container md:border-primary md:bg-transparent md:text-primary"
                        : "text-muted hover:text-primary md:border-transparent",
                    )
                  }
                >
                  {n.label}
                </NavLink>
              ))}
            </nav>
          </div>
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 md:px-6">
        <ServerWake />
        <Outlet />
      </main>
      <footer className="no-print mx-auto w-full max-w-6xl px-4 pb-6 md:px-6">
        <div className="chrome-panel flex flex-col items-center gap-4 px-6 py-6 text-center">
          <div className="flex items-center gap-3">
            <Logo className="size-8" />
            <span className="text-title-md text-fg">GlucoGuard AI</span>
          </div>
          <p className="max-w-2xl text-body-sm text-muted">
            GlucoGuard AI is a research prototype. It is not a medical device and does not diagnose,
            screen for or predict disease for individual care.
          </p>
          <nav
            aria-label="Footer"
            className="flex w-full flex-wrap items-center justify-center gap-x-5 gap-y-2 border-y border-primary/15 py-2"
          >
            {NAV.filter((n) => n.to !== "/").map((n) => (
              // min 24 px tall targets (WCAG 2.2 target size) when the links wrap on a phone
              <Link
                key={n.to}
                to={n.to}
                className="inline-flex min-h-6 items-center text-label-md text-primary hover:underline"
              >
                {n.label}
              </Link>
            ))}
          </nav>
          <p className="font-mono text-mono-sm text-muted">GlucoGuard AI · v{APP_VERSION}</p>
        </div>
      </footer>
    </div>
  );
}

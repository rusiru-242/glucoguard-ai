/**
 * Playwright e2e tests (smoke, accessibility, CSP) against the real API and the BUILT frontend
 * served by `vite preview`, so the production Content-Security-Policy applies. E2E_DEV=1 uses
 * the dev server instead (faster to iterate; no CSP).
 *
 * The API runs on a throw-away SQLite file (DATABASE_URL and DATABASE_URL_DIRECT are overridden,
 * so an external database configured in .env is never used), with no API key and the thread job
 * executor. Run with `npm run e2e`; the models and processed TRAIN splits must be present.
 */
import fs from "node:fs";
import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

const ROOT = path.resolve(import.meta.dirname, "..");
const PYTHON =
  process.env.E2E_PYTHON ??
  path.join(ROOT, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
// dedicated ports, and servers are never reused, so e2e can never reach an API you already run
// (which might use another database)
const API_PORT = Number(process.env.E2E_API_PORT ?? 8765);
const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 5190);
const WEB = `http://localhost:${WEB_PORT}`;
const E2E_DIR = path.join(ROOT, "var", "e2e"); // git-ignored
fs.mkdirSync(path.join(E2E_DIR, "jobs"), { recursive: true });
const DB = path.join(E2E_DIR, "e2e.db").replace(/\\/g, "/");

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 30_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: WEB,
    trace: "retain-on-failure",
    acceptDownloads: true,
  },
  // E2E_CHANNEL=msedge (or chrome) uses an installed browser instead of Playwright's Chromium
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], channel: process.env.E2E_CHANNEL || undefined },
    },
  ],
  webServer: [
    {
      command: `"${PYTHON}" scripts/run_api.py --no-reload --port ${API_PORT}`,
      cwd: ROOT,
      url: `http://127.0.0.1:${API_PORT}/api/v1/ready`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: {
        DATABASE_URL: `sqlite:///${DB}`,
        DATABASE_URL_DIRECT: "",
        AUTO_MIGRATE: "true",
        API_KEY: "",
        CORS_ORIGINS: WEB,
        JOB_EXECUTOR: "thread",
        JOBS_DIR: path.join(E2E_DIR, "jobs"),
        GLUCOGUARD_ENV: "development",
      },
    },
    {
      command: process.env.E2E_DEV
        ? `npm run dev -- --port ${WEB_PORT}`
        : `npm run build && npm run preview -- --port ${WEB_PORT} --strictPort`,
      url: WEB,
      timeout: 180_000,
      reuseExistingServer: false,
      env: { VITE_API_BASE_URL: `http://127.0.0.1:${API_PORT}/api/v1` },
    },
  ],
});

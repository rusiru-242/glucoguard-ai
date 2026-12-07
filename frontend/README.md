# GlucoGuard AI — frontend

React + TypeScript dashboard for the GlucoGuard AI API (Phase 10). **Research prototype — not for
clinical diagnosis.** The footer of every page says so. The app opens in the light theme; the
dark theme is a toggle in the header.

The frontend only calls the API. It holds no model logic: every probability, category, threshold,
explanation and metric on screen comes from an API response or from a file the backend pipeline
generated.

## Pages

| Route     | What it does                                                                                                                                               |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/`       | Modules, who each is for, how to use, live API status (`/ready`, `/models`)                                                                                |
| `/assess` | Multi-step form (demographics, measurements, labs, diabetes, history, hospital encounter) with a live "Modules that will run" preview and example patients |
| `/report` | Combined A+B+C report from `POST /predict/combined`: status per module, risk tier, threshold context, explanations, Research view, print / save as PDF     |
| `/batch`  | Templates, CSV/XLSX upload, job progress, summary charts, filterable results table, downloads                                                              |
| `/models` | Validation vs test metrics, ROC / PR / calibration / decision curves, confusion matrix, subgroups, all candidates, global importance, model cards          |
| `/about`  | Datasets, labels, splits, pre-registration, test lock, limitations, fairness flags, privacy, citations                                                     |

## Running the frontend

Requires Node 20+ (developed on Node 24) and the API running locally
(`python scripts/run_api.py` from the repository root).

```bash
cd frontend
npm install
cp .env.example .env.local   # optional: change the API URL
npm run dev                  # http://localhost:5180
```

The dev server always uses port 5180 (`strictPort`): if the port is taken it stops with an error
instead of moving to another port that the API's CORS setting would not allow.

The API's `CORS_ORIGINS` must include the frontend's origin (default `http://localhost:5180`), and
`API_KEY` must be unset for the browser to call it (see "No API key" below).

### Environment variables

| Variable             | Default                        | Meaning                                                                                       |
| -------------------- | ------------------------------ | --------------------------------------------------------------------------------------------- |
| `VITE_API_BASE_URL`  | `http://127.0.0.1:8000/api/v1` | API base URL                                                                                  |
| `VITE_MAX_UPLOAD_MB` | `10`                           | Client-side upload size check; keep equal to the API's `MAX_UPLOAD_MB` (the API checks again) |

`VITE_*` variables are compiled into the public JavaScript bundle. Never put a secret in them.

### Scripts

| Script                                     | What it does                                                                                   |
| ------------------------------------------ | ---------------------------------------------------------------------------------------------- |
| `npm run dev` / `build` / `preview`        | Vite dev server, production build (`dist/`), preview of the build                              |
| `npm run gen:meta`                         | Re-export build-time data from the backend (below); needs the Python environment and `models/` |
| `npm run gen:api`                          | Regenerate `src/api/schema.d.ts` from `openapi.json` (openapi-typescript)                      |
| `npm run typecheck`                        | `tsc --noEmit` (strict)                                                                        |
| `npm run lint` / `format` / `format:check` | ESLint, Prettier                                                                               |
| `npm test`                                 | Vitest + Testing Library + MSW (no API needed)                                                 |
| `npm run e2e`                              | Playwright smoke test against the real API and dev server (below)                              |

### Generated files

Nothing in these files is written by hand; regenerate them after any backend schema, model or
display-config change:

```bash
npm run gen:meta   # python ../scripts/export_frontend_meta.py
npm run gen:api
python ../scripts/export_frontend_fixtures.py   # test fixtures (runs the API in-process on SQLite)
```

- `openapi.json`: the API's OpenAPI document; `npm run gen:api` turns it into TypeScript types.
- `src/generated/data_dictionary.json`: per-field type, unit, allowed values, range and which
  module needs it (the same data as the Excel template's dictionary sheet). The form's labels,
  units and ranges come from here and from the OpenAPI schema; the required fields per
  module come from `src/generated/required_fields.json` (configs/required_fields.yaml).
- `src/generated/form_meta.json`: where each field goes on the form (required, more details,
  derived), the Module C drug list and the parameters of the read-only computed values
  (`configs/form_layout.yaml`, `backend/app/services/form_fields.py`), with expected values
  computed by the predictors' code that `src/lib/derived.test.ts` checks the formulas against.
- `src/generated/feature_display.json`: `configs/feature_display.yaml` (friendly names, outcomes).
- `src/generated/model_cards.json`: the Phase 07 model cards, which the API does not serve.
- `src/test/fixtures/`: `GET /models`, batch job / summary / results and two prediction responses,
  produced by the real API.

## Privacy

- **In memory only.** Form values, reports and batch results live in React state and the TanStack
  Query cache. Nothing is written to `localStorage`, `sessionStorage`, cookies, IndexedDB or the
  URL; reloading the page clears everything. ESLint forbids the web-storage globals, and
  `src/test/privacy.test.tsx` runs the individual and batch flows and checks that storage and
  cookies stay empty.
- **No API key.** The frontend never embeds an API key: anything in a browser bundle is public.
  For a shared deployment, put the API behind an authenticating gateway or reverse proxy instead
  of setting `API_KEY` for browser use.
- **Pseudonymous IDs.** The form asks for a pseudonymous patient ID only. By default the API stores
  outputs, model versions and that ID, not the inputs (`STORE_INPUTS=false`); see
  [documentation/api/privacy.md](../documentation/api/privacy.md).

## Design notes

- **Theme.** Tokens (colours, radii, spacing, type scale, shadow, motion) live in
  `src/index.css` as CSS variables for light and dark plus Tailwind `@theme` entries; type-scale
  classes such as `text-title-lg` are registered with tailwind-merge in `src/lib/utils.ts`. Fonts
  (Plus Jakarta Sans, JetBrains Mono; OFL) are self-hosted through `@fontsource-variable`, so the
  CSP keeps `font-src 'self'`. The logo is our own droplet mark (`src/components/Logo.tsx`,
  `public/favicon.svg`).
- **Colour.** Deep teal primary on mint surfaces. Risk tiers use one ordinal teal ramp; explanation
  directions use orange (raised) and teal (lowered); chart series use three colour-blind-safe slots
  (teal, orange, violet). All were checked with a palette validator for both light and dark
  surfaces, and text tokens meet WCAG AA on the surfaces they are used on. Colour is never the only cue: tiers carry a level
  icon and text, directions carry arrows and words, statuses carry icons and labels, and every
  chart has a table view.
- **Explanations** show each factor's direction and share of the explanation only, never raw SHAP
  values (their scales differ between models; see
  [explanation_schema.md](../documentation/api/explanation_schema.md)).
- **Research view.** The full kidney model and the exploratory cardiovascular-mortality model are
  hidden until the report's Research view switch is on; it then calls
  `POST /predict/complications` with `include_research_models` and `include_exploratory`.
- **Print.** The report has an A4 print stylesheet with the date, model versions and disclaimer.

## Tests

```bash
npm test        # unit and component tests (MSW mocks built from generated API output)
npm run e2e     # starts the API on a throw-away SQLite file + the dev server, then runs e2e/smoke.spec.ts
```

The e2e config overrides `DATABASE_URL` / `DATABASE_URL_DIRECT` (SQLite under `var/e2e/`),
`API_KEY` and `JOB_EXECUTOR`, so a database configured in `.env` is never used. The first run
needs `npx playwright install chromium`. `SCREENSHOTS=1 npx playwright test e2e/screenshots.spec.ts`
refreshes `documentation/screenshots/`. The e2e servers use their own ports (API 8765, frontend 5190) and are never reused, so an API you already run is never touched. Set
`E2E_CHANNEL=msedge` or `chrome` to use an installed browser instead of Playwright's Chromium.

### CI job

A frontend CI job (to be wired in Phase 11 with the backend jobs) runs, in `frontend/`:

```bash
npm ci
npm run lint
npm run format:check
npm run typecheck
npm test
npm run build
```

The Playwright smoke test needs the models and processed TRAIN splits, which are not in the
repository, so it runs locally (or in a job that has those artefacts).

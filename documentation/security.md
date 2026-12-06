# Security

GlucoGuard AI is a **research prototype**, not a medical device and not a clinical diagnosis
tool. This page describes its threat model, what the code protects against, what it deliberately
does not, and how to report a problem. It reflects the state after Phase 11; deployment hardening
(TLS, gateway, secrets store) belongs to Phase 12.

## What there is to protect

| Asset | Where | Notes |
|---|---|---|
| Patient-level inputs (individual and batch) | request bodies, uploaded files | Not stored by default (`STORE_INPUTS=false`); uploads deleted after processing ([privacy.md](api/privacy.md)) |
| Prediction outputs and explanations | database records, batch results files | Explanation blocks quote feature values; results files expire after `RESULTS_TTL_HOURS` (410 afterwards) |
| Model binaries and metadata | `models/` (git-ignored) | SHA-256 checked against metadata at load; a mismatch stops startup |
| Database credentials | `.env` only (git-ignored) | Never logged, printed or committed (tests and gitleaks enforce) |
| Integrity of results | API responses, downloads | Golden tests pin outputs; formula injection neutralised in downloads |

## Trust boundaries

```
browser (static React app) --HTTPS--> API (FastAPI) ---> PostgreSQL (Neon) / SQLite
                                         |
                                         +--> job workers (process pool) ---> local jobs dir
```

The frontend holds patient data in memory only (no localStorage, sessionStorage, cookies,
IndexedDB or URL parameters; enforced by an ESLint rule and a test). The API makes **no outbound
requests** besides the database.

## OWASP API Security Top 10 (2023) walk-through

| # | Risk | Status in GlucoGuard AI |
|---|---|---|
| API1 | Broken object-level authorisation | **Partly protected.** Batch jobs are addressed by random UUID4 hex IDs (122 random bits; unguessable), but a job is not bound to a caller: anyone who holds a job ID (and the API key, if one is set) can read its status and results until they expire. Individual predictions are not retrievable through the API at all. A multi-user deployment must add per-user ownership (Phase 12 / gateway). |
| API2 | Broken authentication | **Minimal by design.** One optional shared key (`API_KEY`, `X-API-Key` header, constant-time comparison) protects every `/api/v1` route except health, readiness and docs. There are no user accounts, sessions or cookies. The key must never be put in the frontend bundle; a shared deployment needs an authenticating gateway in front of the API. |
| API3 | Broken object property-level authorisation | **Protected.** Every request schema is Pydantic with `extra="forbid"` and explicit ranges; responses are built by the predictors, never by echoing input objects. Validation errors list field locations and messages, never the submitted values. |
| API4 | Unrestricted resource consumption | **Protected (per process).** Per-client token-bucket rate limits (`RATE_LIMIT_PER_MINUTE`, default 120; batch uploads `RATE_LIMIT_BATCH_PER_MINUTE`, default 10) answer 429 with `Retry-After`. Uploads: size limit (413), row limit, column limit, XLSX unpacked-size, entry-count, compression-ratio (zip bomb) and cell-count limits, all checked before pandas parses the file. `explain=all` is capped for Module C. Jobs run in a bounded worker pool. Buckets are in memory and per process, so N API processes allow N times the rate: limit at the gateway as well. |
| API5 | Broken function-level authorisation | **Not applicable / minimal.** There are no admin functions over HTTP; migrations and maintenance are CLI-only. |
| API6 | Unrestricted access to sensitive business flows | **Low risk.** The sensitive flow is bulk scoring; it is throttled by the stricter batch bucket and the row cap. |
| API7 | Server-side request forgery | **Not applicable.** No endpoint fetches a URL or file named by the caller. |
| API8 | Security misconfiguration | **Protected, with deployment caveats.** Security headers on every response: `Content-Security-Policy` (`default-src 'none'; frame-ancestors 'none'` for JSON; a policy that admits the Swagger UI and ReDoc bundles on the docs pages only), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `Cross-Origin-Opener-Policy`, `Permissions-Policy`, `Cache-Control: no-store`; HSTS when `HSTS=true` (HTTPS only). CORS allows only `CORS_ORIGINS`. Errors, including unhandled 500s, are RFC 9457 problem+json with the same headers and without stack traces, paths, SQL or settings (tested). The built frontend ships a CSP (see below). |
| API9 | Improper inventory management | **Protected.** One versioned prefix (`/api/v1`), a generated OpenAPI document checked in CI against the committed frontend types, and model versions in every response. |
| API10 | Unsafe consumption of APIs | **Not applicable.** The API consumes no third-party APIs at run time. |

## Input and file handling

- **Type by extension and content.** `.csv` or `.xlsx` only (`.xlsm`, `.xls`, `.xlsb` and
  anything else get 415). XLSX must be a ZIP containing `xl/workbook.xml`; CSV must not look like
  a ZIP, must contain no NUL bytes and must decode as UTF-8 **in full** (a UTF-8 BOM is fine).
- **Macros and active content.** Workbooks with `xl/vbaProject.bin`, a macro-enabled content
  type, embedded OLE objects, ActiveX or external links are refused (415).
- **Zip bombs.** Total unpacked size (`MAX_XLSX_UNPACKED_MB`, default 100), at most 1,000 entries
  and a per-entry compression ratio of at most 200:1 (413).
- **Size.** `MAX_UPLOAD_MB` (default 10, streamed; 413), `MAX_BATCH_ROWS` (default 50,000),
  `MAX_UPLOAD_COLUMNS` (default 300; 422), `MAX_XLSX_CELLS` (default 5,000,000; 413, counted in
  streaming mode before pandas loads the sheet).
- **Formula injection.** In downloaded CSV and XLSX results, text cells starting with `=`, `+`,
  `-`, `@`, tab or carriage return get a leading `'` so spreadsheet programs do not execute them
  (for example a `patient_id` of `=HYPERLINK(...)`). Numbers are untouched, the stored parquet
  keeps the raw values, and the web UI removes the prefix for display.
- **Fuzzing.** Hypothesis generates mutated and arbitrary JSON for all four request schemas
  (A, B, C, combined): the API must answer 200 with a known status or 422, never 500
  (`tests/backend/test_fuzz.py`).

## Frontend Content-Security-Policy

`vite build` writes this policy into `index.html` (and `vite preview` sends it as a header,
adding `frame-ancestors 'none'` and the headers above):

```
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' <API origin>;
object-src 'none'; base-uri 'self'; form-action 'self'; worker-src 'self' blob:
```

- Scripts: own origin only, no inline script, no `eval` (zod runs `jitless`).
- `style-src 'unsafe-inline'` is needed by the dialog's scroll lock, which injects a small
  `<style>` element; a static site cannot issue per-request nonces. Inline styles cannot run code.
- A `<meta>` CSP cannot carry `frame-ancestors`; **the production host must send the policy as
  an HTTP header**, together with `X-Content-Type-Options`, `Referrer-Policy` and HSTS
  (Phase 12). `frontend/csp.ts` builds both forms.
- The Playwright suite runs against the built app and fails on any CSP violation.

## Secrets and supply chain

- `.env` (database URLs, API key) is git-ignored. Every commit made during development was
  checked by a staged-diff scanner; **gitleaks** scans the full history in CI and runs as a
  pre-commit hook. At the end of Phase 11 gitleaks found no leaks in 140 commits.
- Python dependencies are pinned in `requirements-lock.txt`; **pip-audit** checks it in CI.
  **npm audit** (`--audit-level=high`) checks the frontend lock file.
- Phase 11 audit results: pip-audit found 9 advisories, all in the virtual environment's
  `setuptools` 65.5.0 (a packaging tool, not an application dependency); it was upgraded and the
  re-run found none. npm audit found no vulnerabilities.
- Model binaries are verified by SHA-256 before unpickling. Joblib/pickle files can execute code
  when loaded: **only load model files you built or obtained from a trusted source**. The
  committed synthetic fixture models are built by `scripts/build_test_fixtures.py`.

## What is not protected (known limitations)

- No per-user authentication or authorisation; job results are readable by anyone with the job
  ID (and API key, if set) until they expire.
- Rate limits are per API process and in memory; restarts reset them, and several processes
  multiply the limit. Behind a proxy, set `TRUST_PROXY_HEADERS=true` and `TRUSTED_PROXY_HOPS` to
  the number of proxies that append to `X-Forwarded-For` (default 1). The client key is the
  entry the outermost trusted proxy appended, counted from the right, so entries a client
  sends itself are ignored. Too small a hop count keys every client by a proxy address (one
  shared bucket); too large lets a client choose its key. Never enable it without a proxy.
- No TLS termination in the app; HSTS is off by default. Deploy behind HTTPS.
- The API docs pages (`/api/v1/docs`, `/api/v1/redoc`) load Swagger UI / ReDoc from jsDelivr;
  disable or self-host them in a hardened deployment.
- No audit of the database at rest (Neon manages encryption at rest); records hold outputs and
  pseudonymous IDs, plus inputs only if `STORE_INPUTS=true`.
- No malware scanning of uploads beyond the structural checks above; files are parsed as data
  only and never executed or served back.

## Reporting a security issue

Please **do not open a public issue** for a vulnerability. Use GitHub's private vulnerability
reporting on the repository (Security tab → "Report a vulnerability"), with steps to reproduce
and the affected version or commit. Do not include real patient data in a report. As a research
project there is no bug bounty and no guaranteed response time; reports are acknowledged as soon
as practical.

# Deploying GlucoGuard AI

GlucoGuard AI is a research prototype, not a clinical diagnosis tool. A public deployment is a
**demo for fictional data**: every page, the form, the batch upload and every downloaded result
file say "Public research demo — do not enter real patient information."

One Docker image serves both the API (`/api/v1`) and the built React app (`/`) from the same
origin, so CORS is off. The image holds no model binaries: at start,
`scripts/fetch_models.py` downloads the release bundle, checks the zip's SHA-256 against
`configs/release.yaml`, checks every model against its committed metadata and refuses to start on
any mismatch.

- [1. What the image needs](#1-what-the-image-needs)
- [2. Hugging Face Spaces (primary)](#2-hugging-face-spaces-primary)
- [3. Render and Railway (alternatives)](#3-render-and-railway-alternatives)
- [4. Production settings](#4-production-settings)
- [5. Local container (and demo backup)](#5-local-container-and-demo-backup)
- [6. Verify a deployment](#6-verify-a-deployment)
- [7. Resource use](#7-resource-use)
- [8. Updating and rolling back](#8-updating-and-rolling-back)

## 1. What the image needs

| Item | Where it comes from |
|---|---|
| Code, configs, committed model metadata and SHAP background records, served reports | the repository (Docker build context = the `.dockerignore` whitelist) |
| Model binaries (38 files, 20.2 MB) | GitHub release asset `glucoguard-models-v1.0.0.zip`, verified at start |
| Database | `DATABASE_URL`: PostgreSQL (Neon) where outbound port 5432 is open, else SQLite inside the container |
| Secrets | the host's secret store, as environment variables; never in the image or the repository |

The release must exist before the first deployment (the maintainer creates it; see
CHANGELOG.md and the release command in the Phase 12 pull request). Until then, a mirror URL can
be given in `MODELS_RELEASE_URL`; the pinned checksum still applies, so only the same bundle is
accepted. The release asset must be downloadable without signing in (public repository).

## 2. Hugging Face Spaces (primary)

Facts from the Hugging Face documentation (read 2026-12-06):

- **Plan.** "Gradio and Docker Spaces run on compute and require a paid plan to create: PRO for
  personal accounts." The free CPU Basic hardware is 2 vCPU, 16 GB RAM and 50 GB of
  non-persistent disk.
- **Network.** "you can make requests through the standard HTTP and HTTPS ports (80 and 443)
  along with port 8080. Any requests going to other ports will be blocked." A PostgreSQL
  connection to Neon (port 5432) is therefore blocked, so **the Space uses SQLite inside the
  container**.
- **Disk.** The disk is not persistent, so the SQLite database (prediction records, job
  metadata) and batch result files are lost when the Space restarts or sleeps. That is
  acceptable for a public demo: inputs are never stored (`STORE_INPUTS=false`) and result files
  expire after 24 h anyway.
- **Sleep.** Free hardware "will go to sleep and stop executing after a period of time if
  unused". No duration is given. The first visit afterwards waits for a cold start (section 7).
- **Container.** Containers run as uid 1000 (the image's `user`), on port `app_port` (7860, the
  image's default).

### Steps

1. **Create the Space.** On huggingface.co: New Space. Choose an owner and the name
   `glucoguard-ai`, SDK **Docker** ("Blank" template), hardware **CPU Basic**, visibility
   Public. This needs a PRO account (see above).
2. **Set variables and secrets** (Space → Settings → Variables and secrets). These are runtime
   environment variables. The image already sets `PORT=7860`, `PUBLIC_DEMO=true`,
   `STORE_INPUTS=false`, `RESULTS_TTL_HOURS=24`, `RATE_LIMIT_ENABLED=true`, `JOB_WORKERS=1`,
   `EXPLAIN_WORKERS=1` and `AUTO_MIGRATE=false`.

   | Name | Value | Kind |
   |---|---|---|
   | `DATABASE_URL` | `sqlite:////home/user/app/var/glucoguard.db` | variable |
   | `AUTO_MIGRATE` | `true` (the SQLite file is new after every restart, so it must be migrated at start; see the note below) | variable |
   | `TRUST_PROXY_HEADERS` | `true` (the Space is behind Hugging Face's proxy) | variable |
   | `TRUSTED_PROXY_HOPS` | `1` (check it, section 6) | variable |
   | `RATE_LIMIT_PER_MINUTE` | `120` | variable |
   | `RATE_LIMIT_BATCH_PER_MINUTE` | `10` | variable |
   | `HSTS` | `true` (served over HTTPS) | variable |
   | `MODELS_RELEASE_URL` | only for a mirror of the release asset | secret |

   No database password is needed on the Space. Do not copy a Neon URL into it: the connection
   would be blocked.

   **Migration note.** Elsewhere the migration is a one-off step and `AUTO_MIGRATE` stays
   `false`. On the Space the database is a new, empty SQLite file on every start, so migrating
   at start is the only option. It touches only that file.
3. **Push the code.** Build a history-free snapshot of the release tag. It holds the Docker build
   context only, with `deploy/hf-space/README.md` as the Space README; the Space reads its
   settings from that front matter. Then push it. Use a Hugging Face access token with write
   access as the password when git asks.

   ```bash
   bash deploy/hf-space/make_snapshot.sh v1.0.0 ../glucoguard-space
   cd ../glucoguard-space
   git remote add space https://huggingface.co/spaces/<owner>/glucoguard-ai
   git push --force space main
   ```

   The script stops if the snapshot holds a binary file: the Hub refuses those without Xet / LFS.
4. **Wait for the build** (Space → Logs → Build). After the build, the container log shows
   `fetching models v1.0.0 from https://github.com` and then
   `installed 38 files (20.2 MB) ...; every hash verified`. A checksum failure stops the
   container. The log never prints a full URL.
5. **Verify** (section 6):

   ```bash
   python scripts/smoke_test_deploy.py https://<owner>-glucoguard-ai.hf.space --wait-ready 600 --expect-demo-notice
   ```

   Then put the Space URL in the README's "Live demo" line.

## 3. Render and Railway (alternatives)

Both run the same image from the repository's `Dockerfile`, and both allow outbound PostgreSQL,
so they can use Neon. Facts from their documentation (read 2026-12-06):

| | Render | Railway |
|---|---|---|
| Free tier | 512 MB RAM, 0.1 CPU; spins down after 15 min idle, about 1 min to spin up; 750 instance hours a month | 0.5 GB RAM, 1 vCPU, $5 credit a month (trial: 1 GB, 2 vCPU) |
| Port | `PORT` is set by the platform (default 10000); the image binds `$PORT` | detects a root `Dockerfile`; how it sets `PORT` was not confirmed, so set `PORT=7860` explicitly |
| Health check | Settings → Health Check Path `/api/v1/health` | service settings, `/api/v1/health` |

**Memory.** With the default settings the measured idle RSS with the real models is 366 MiB,
and 750-792 MiB once a batch job has started the batch worker (section 7). That does not fit
512 MB. For Render's free plan use `RUNTIME_PROFILE=render-free` (batch jobs in a thread,
smaller batches, lazy research models): the step-by-step guide with its Blueprint
(`render.yaml`), the Vercel frontend, the measured memory and the CI memory ceiling is
[deployment_render_vercel.md](deployment_render_vercel.md). On other 512 MB instances
(Railway) the same profile applies.

**Steps (either platform).**

1. Create a Web Service from the GitHub repository, using the Docker runtime and the root
   `Dockerfile`.
2. Set the environment:

   | Name | Value |
   |---|---|
   | `DATABASE_URL` | the Neon **pooled** URL (secret) |
   | `DATABASE_URL_DIRECT` | the Neon **direct** URL (secret) |
   | `AUTO_MIGRATE` | `false` |
   | `TRUST_PROXY_HEADERS` | `true` |
   | `TRUSTED_PROXY_HOPS` | `1` (check it, section 6) |
   | `HSTS` | `true` |
   | `RATE_LIMIT_PER_MINUTE` | `120` |
   | `RATE_LIMIT_BATCH_PER_MINUTE` | `10` |

   The image provides the other production settings.
3. **Run the migration once, before the first start and after any release that adds a
   migration.** From a machine with the repository and the Neon URLs in `.env`:

   ```bash
   alembic -c backend/alembic.ini upgrade head
   ```

   It uses `DATABASE_URL_DIRECT`. It refuses a direct URL that names a different database from
   `DATABASE_URL`. Neon is already at revision `0001_initial`, and v1.0.0 adds no migration.
4. Deploy, then verify (section 6).

## 4. Production settings

| Setting | Production value | Why |
|---|---|---|
| `PUBLIC_DEMO` | `true` (image) | demo notice in batch downloads (CSV column, XLSX about sheet) |
| `STORE_INPUTS` | `false` (image) | records keep outputs, model versions and the caller's pseudonymous ID only |
| `RESULTS_TTL_HOURS` | `24` (image) | batch result files are deleted after a day (HTTP 410 afterwards) |
| `AUTO_MIGRATE` | `false` (image); `true` only for the Space's SQLite file | migrations are a deliberate, one-off step |
| `RATE_LIMIT_ENABLED` | `true` (image), 120 requests / min, 10 uploads / min per client | limits per process; add a gateway limit for real traffic |
| `TRUST_PROXY_HEADERS`, `TRUSTED_PROXY_HOPS` | `true`, `1` behind a platform proxy | otherwise every visitor shares the proxy's address and one rate-limit bucket |
| `WEB_CONCURRENCY` / `JOB_WORKERS` / `EXPLAIN_WORKERS` | `1` / `1` / `1` (image) | one API worker, one batch process, serial explanations: memory (section 7) |
| `FAIL_FAST` | `true` (image) | the container stops if a model fails to load |
| `API_KEY` | empty | the browser app cannot keep a key; protect a shared deployment at a gateway |
| `CORS_ORIGINS` | empty (image) | same origin |
| OpenAPI docs | enabled at `/api/v1/docs` and `/api/v1/redoc` | |
| Logs | JSON lines: method, route, status, duration, request ID; never field values | documentation/api/privacy.md |

## 5. Local container (and demo backup)

```bash
python scripts/package_models.py                 # dist/glucoguard-models-v1.0.0.zip (needs models/)
echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)" >> .env    # local database only
echo "MODELS_RELEASE_URL=file:///bundle/glucoguard-models-v1.0.0.zip" >> .env
docker compose up --build                         # db, one-off migrate, app
python scripts/smoke_test_deploy.py http://127.0.0.1:7860 --wait-ready 300 --expect-demo-notice
```

The compose stack always uses its own PostgreSQL container: the database URLs in `.env` (for
example Neon) are overridden. `docker compose --profile pgadmin up` adds pgAdmin on port 5050.
`docker compose down -v` deletes the local database volume.

## 6. Verify a deployment

`scripts/smoke_test_deploy.py <base_url>` checks, in order:

1. `/api/v1/health`, `/api/v1/ready` (all models loaded and hash-checked) and `/api/v1/models`;
2. the frontend root and an SPA route (frontend CSP);
3. the API security headers;
4. one combined prediction with the OpenAPI example patient;
5. one batch job end to end (`--expect-demo-notice` requires the notice column);
6. last, a 429 with `Retry-After` under a short burst.

The burst uses up this client's budget for about a minute. CI runs the same script against the
image built with fixture models (documentation/testing/ci_scope.md).

**Rate-limit key behind a proxy.** `TRUSTED_PROXY_HOPS` must equal the number of proxies that
append to `X-Forwarded-For`. The platforms do not document that count, so check it after
deploying:

1. Run the smoke test (its burst ends in a 429).
2. Within a minute, open `/api/v1/models` from a **different network**, for example a phone off
   Wi-Fi.
3. It must answer 200. A 429 means every visitor shares one bucket: raise or lower
   `TRUSTED_PROXY_HOPS` by one and check again.

## 7. Resource use

Measured with the real models by `scripts/measure_runtime.py`, using the image's file set
without datasets, the release bundle and the image's settings on one uvicorn worker. The
results are in `reports/deploy/runtime_local.json`. They come from the development machine
(Windows, 12 CPUs); RSS is the operating system's figure and will differ in a Linux container.

| Measure | Value |
|---|---|
| Install the bundle (local file, 38 files, 20.2 MB) | 0.61 s; re-check of an installed bundle 0.34 s |
| Cold start to `/ready` | 4.47 s |
| Idle memory after start | 366 MiB |
| 1,000-row combined batch, `explain=high_risk` | 5.8 s, peak 792 MiB |
| 1,000-row Module C batch, `explain=all` (the slowest job) | 123.3 s, peak 791 MiB |
| Idle after batches (API + batch worker) | 750 MiB, 3 processes |

On a deployment the download time depends on the network, and the image build (frontend and
Python dependencies) comes before the first start. The CI container job reports the image
size, its time to ready and `docker stats` memory for the fixture models as job notices.

Before `EXPLAIN_WORKERS` existed, the Module C explanation spread over min(8, CPUs - 1) worker
processes, each with its own copy of the forest. The same `explain=all` job then peaked at
3.1 GB with 13 processes, but finished in 36 s. In a container, `os.cpu_count()` reports the
host's CPUs, so the image sets 1. Raise it only where the memory allows: each extra worker adds
about 240 MiB.

## 8. Updating and rolling back

- **Code only** (no model change): tag a release, rebuild the snapshot from the new tag
  (section 2, step 3) and push it. On Render or Railway, redeploy.
- **Models.** Models are final for v1.0.0. A new model set needs:
  - a new bundle (`scripts/package_models.py`);
  - a new release asset;
  - a new `configs/release.yaml` pin (URL and SHA-256), committed;
  - a logged decision in CLAUDE.md.

  The container refuses a bundle whose checksum differs from the pin, so the image and the
  models always change together.
- **Rollback.** Push the previous tag's snapshot to the Space, or redeploy the previous commit.
  Each tag pins its own bundle.

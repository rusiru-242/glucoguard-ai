# Deploying for free: API on Render, frontend on Vercel, database on Neon

> **Research prototype — not a medical device.** The public demo is for fictional data only: do
> not enter real patient information.

This guide deploys GlucoGuard AI on three free plans:

| Part | Host | What runs there |
|---|---|---|
| API | Render, free web service (Docker) | the image from `Dockerfile`, API only, `RUNTIME_PROFILE=render-free` |
| Frontend | Vercel, Hobby plan | the static build of `frontend/` |
| Database | Neon, free plan | PostgreSQL for prediction records, batch jobs and the audit log |

Models, thresholds and predictions are the same as in every other deployment. The low-memory
profile changes only how the API runs: batch jobs run in a thread, batches are smaller, and the
research models load on first use. It does not change what the API predicts
(`tests/backend/test_render_profile.py` compares the outputs).

Other targets (Hugging Face Spaces, Railway, a local container) are in
[deployment.md](deployment.md).

## Contents

1. [What the free plans allow](#1-what-the-free-plans-allow)
2. [Before you start](#2-before-you-start)
3. [Publish the models](#3-publish-the-models)
4. [Migrate the Neon database once](#4-migrate-the-neon-database-once)
5. [Create the API on Render](#5-create-the-api-on-render)
6. [Create the frontend on Vercel](#6-create-the-frontend-on-vercel)
7. [Allow the Vercel URL (CORS)](#7-allow-the-vercel-url-cors)
8. [Check the live deployment](#8-check-the-live-deployment)
9. [Memory and the render-free profile](#9-memory-and-the-render-free-profile)
10. [If the API runs out of memory](#10-if-the-api-runs-out-of-memory)
11. [Updating](#11-updating)

## 1. What the free plans allow

These facts come from the providers' documentation, read on 2026-12-07. Check again before you
rely on them, since free plans change.

**Render free web service** ([render.com/docs/free](https://render.com/docs/free)):

- **Size.** 512 MB RAM and 0.1 CPU.
- **Sleep.** The service spins down after 15 minutes without traffic. The next request waits
  while it starts again, which takes about a minute. The frontend shows "Waking up the server"
  meanwhile and polls `/api/v1/ready`.
- **Hours.** 750 free instance hours per workspace per month. A sleeping service uses none.
- **Disk.** The filesystem is lost on every restart. That is fine here: records live in Neon,
  and batch result files are temporary anyway. A job that is running when the service
  restarts fails with a "please upload again" reason.
- **Not on free.** Pre-deploy commands, shell access, one-off jobs and persistent disks. This
  is why the database migration runs from your machine (step 4).
- **Outbound traffic.** Render may suspend a free service with unusually high outbound
  traffic, for example to an external database. The demo's traffic to Neon is small.

**Render Docker builds** ([render.com/docs/docker-secrets](https://render.com/docs/docker-secrets)):

- **Build args.** The service's environment variables are passed to the build as build args.
  The Dockerfile reads only `FETCH_MODELS_AT_BUILD` and `MODELS_RELEASE_URL`.
- **Secrets.** Secret files reach the build as BuildKit secrets
  (`RUN --mount=type=secret,id=...`). A private models release uses this for its token.

**Render Blueprints** ([render.com/docs/blueprint-spec](https://render.com/docs/blueprint-spec)):
`render.yaml` uses `runtime: docker`, `plan: free`, `healthCheckPath` and `autoDeployTrigger`.

**Vercel Hobby** ([vercel.com/docs/plans/hobby](https://vercel.com/docs/plans/hobby)):

- **Static site.** A static site with up to 100 deployments a day. HSTS is sent by default.
- **Root Directory.** This is a project setting, not a `vercel.json` key. `frontend/vercel.json`
  holds everything else.
- **Generated URLs.** Production `<project>-<scope>.vercel.app`. Previews
  `<project>-<hash>-<scope>.vercel.app` and `<project>-git-<branch>-<scope>.vercel.app`
  ([generated URLs](https://vercel.com/docs/deployments/generated-urls)).

## 2. Before you start

You need:

- accounts on GitHub, Render, Vercel and Neon (all free plans);
- a Neon project. Its **pooled** and **direct** connection strings go in your local `.env`, as
  in the Phase 09 setup. Never commit them;
- this repository on your machine, with `.venv`, and `dist/glucoguard-models-v1.0.0.zip`
  (`python scripts/package_models.py` writes it from `models/`).

## 3. Publish the models

The image never copies model files from your working tree. It downloads the release bundle
named in `configs/release.yaml` **while Render builds the image**, and checks its SHA-256 and
every model hash. A cold start then only re-checks the installed files.

**The release asset is not published yet.** Its URL returns 404, so a Render build fails until
you do one of the following.

**Option A: public release (the repository is public).**

```bash
gh release create v1.0.0 dist/glucoguard-models-v1.0.0.zip dist/SHA256SUMS \
  --title "GlucoGuard AI models v1.0.0" --notes-file dist/RELEASE_NOTES.md
```

The bundle includes TRAIN rows (the SHAP backgrounds), so the dataset terms in
[DATA_LICENSES.md](../DATA_LICENSES.md) apply to it. Read them before you publish.
Leave `MODELS_RELEASE_URL` empty on Render.

**Option B: private repository or private release.**

1. Create the release in the private repository, with the same command.
2. Find the asset's API URL:
   `gh api repos/<owner>/<repo>/releases/tags/v1.0.0 --jq '.assets[] | select(.name|endswith(".zip")) | .url'`.
   It looks like `https://api.github.com/repos/<owner>/<repo>/releases/assets/<id>`.
3. Create a fine-grained GitHub token with read-only access to that repository's **Contents**.
4. On Render (step 5), set `MODELS_RELEASE_URL` to the asset's API URL. Then add a **Secret
   File** named `MODELS_RELEASE_TOKEN` whose content is the token: Service → Environment →
   Secret Files.
   - The token reaches the build as a BuildKit secret. It is never a build arg, never written
     to an image layer, and never printed.
   - `scripts/fetch_models.py` sends it only to `api.github.com`, never to the storage URL
     GitHub redirects to.

The SHA-256 in `configs/release.yaml` cannot be overridden, so either option installs exactly
the committed bundle.

## 4. Migrate the Neon database once

Production keeps `AUTO_MIGRATE=false`. Render's free plan has no pre-deploy command, so run the
migration from your machine **before the first deploy**, and again after any release that adds
a migration:

```bash
# .env holds DATABASE_URL (Neon pooled) and DATABASE_URL_DIRECT (Neon direct)
.venv/Scripts/python scripts/check_db.py                 # connection check, prints no secrets
.venv/Scripts/alembic -c backend/alembic.ini upgrade head
```

Alembic uses the **direct** URL. It refuses a direct URL that names a different database from
`DATABASE_URL`. Neon is already at `0001_initial`, and this release adds no migration, so the
command reports that the database is at head.

## 5. Create the API on Render

1. Merge the deployment PR into `main`. The Blueprint deploys `main`; change `branch:` in
   `render.yaml` to deploy another branch.
2. Optional: set `region:` in `render.yaml` to the region nearest your Neon project. The
   default is `oregon`; Frankfurt, Ohio, Singapore and Virginia also exist.
3. In Render: **New → Blueprint**, connect the GitHub repository, and select `render.yaml`.
4. Render asks for the values marked `sync: false`:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | Neon **pooled** connection string (its host contains `-pooler`) |
   | `DATABASE_URL_DIRECT` | Neon **direct** connection string |
   | `MODELS_RELEASE_URL` | empty (public release); asset API URL for option B |
   | `CORS_ORIGINS` | empty for now (step 7 fills it in) |
   | `CORS_ORIGIN_REGEX` | empty for now (step 7) |

   Everything else comes from `render.yaml`:
   - **Profile:** `RUNTIME_PROFILE=render-free`, `PORT=10000`, one worker.
   - **Production behaviour:** `AUTO_MIGRATE=false`, `STORE_INPUTS=false`, `PUBLIC_DEMO=true`,
     rate limits on, `TRUST_PROXY_HEADERS=true` with `TRUSTED_PROXY_HOPS=1`, `HSTS=true`, and
     `FRONTEND_DIST` empty (API only).
   - **Do not add** `JOB_EXECUTOR`, `MAX_BATCH_ROWS` or the other batch settings from
     `.env.example`: a value set explicitly overrides the profile.
5. For option B, add the `MODELS_RELEASE_TOKEN` secret file now (step 3).
6. **Apply.**
   - **Build.** The log shows `fetching models v1.0.0 ...` and
     `installed 38 files ...; every hash verified`.
   - **Start.** Model loading takes tens of seconds on 0.1 CPU, which is why
     `GUNICORN_TIMEOUT=300` is set.
   - **Live.** Render marks the service live once `/api/v1/health` answers.
7. Note the service URL. With the Blueprint's name it is `https://glucoguard-ai-api.onrender.com`
   if that name was free. Otherwise Render adds a suffix, and you must update the frontend's
   CSP (step 6.4).
8. Check the API on its own:

   ```bash
   python scripts/smoke_test_deploy.py https://glucoguard-ai-api.onrender.com \
       --api-only --wait-ready 180 --expect-demo-notice
   ```

   The first request may wait about a minute while the service starts. The last check (a burst
   that ends in 429) uses up your request budget for about a minute.

## 6. Create the frontend on Vercel

1. In Vercel: **Add New → Project**, then import the GitHub repository.
2. **Root Directory:** `frontend`. Keep **"Include files outside the root directory in the
   Build Step"** enabled: the build type-checks against `../backend/app/schemas/example_responses`
   and `../reports`, and reads `../documentation/references.md`.
   - `frontend/vercel.json` sets the framework (Vite), `npm ci`, `npm run build` and `dist`.
   - The SPA fallback to `index.html` applies to everything except `/assets/`, so a missing
     asset is a 404, not the app.
   - **Security headers:** the CSP with `frame-ancestors 'none'`, nosniff, `no-referrer`,
     `DENY` and COOP.
   - **Caching:** hashed `/assets/*` for a year (`immutable`); everything else revalidates.
3. **Environment variable** (Production and Preview):

   | Name | Value |
   |---|---|
   | `VITE_API_BASE_URL` | `https://glucoguard-ai-api.onrender.com/api/v1` (your Render URL + `/api/v1`) |

4. **If your Render URL is different,** edit the `Content-Security-Policy` value in
   `frontend/vercel.json`: `connect-src 'self' https://<your-service>.onrender.com`. Then commit.
   - The Vercel build checks this. When `VITE_API_BASE_URL` and the `vercel.json` header
     disagree, it fails and prints the exact value to paste.
   - The build also writes the same policy into `index.html` as a `<meta>` tag, so the page can
     connect only to that API.
5. **Deploy.** Note the production domain, under Project → Domains, for example
   `https://glucoguard-ai.vercel.app`. Also note your **scope slug**, the account or team slug
   that appears in generated URLs.

## 7. Allow the Vercel URL (CORS)

The API answers cross-origin requests only from origins you list. In Render → the service →
**Environment**:

| Variable | Value |
|---|---|
| `CORS_ORIGINS` | the production URL(s), comma-separated, e.g. `https://glucoguard-ai.vercel.app,https://glucoguard-ai-<scope>.vercel.app` |
| `CORS_ORIGIN_REGEX` | optional, for preview deployments: `^https://glucoguard-ai-[a-z0-9-]+-<scope>\.vercel\.app$` |

Save. Render redeploys.

- **Validation.** The regex must start with `^https://` and end with `$`, or the API refuses
  to start.
- **What it matches.** It allows any deployment in **your** scope whose project name starts
  with `glucoguard-ai-`. Leave it empty if you do not need previews.
- **Fixed limits of the pattern.** Vercel may shorten very long preview host names, so some
  previews may not match. The documentation gives no way to scope a pattern to one project
  more tightly.

## 8. Check the live deployment

```bash
python scripts/smoke_test_deploy.py https://glucoguard-ai-api.onrender.com \
    --frontend-url https://glucoguard-ai.vercel.app --wait-ready 180 --expect-demo-notice
```

Every line must say PASS:

- health, ready and the model list;
- the frontend on Vercel: `/` and `/assess` serve the app, a missing asset gives 404, and the
  header CSP and the `<meta>` CSP both allow the API;
- CORS: your Vercel origin is allowed (simple request and preflight), any other origin is
  refused;
- the API security headers;
- one combined prediction;
- one batch job;
- a 429 with `Retry-After` under a burst.

Then:

1. **Rate-limit key behind Render's proxy.** Render does not document how it writes
   `X-Forwarded-For`, so check it:
   1. Run the smoke test. Its burst ends in a 429.
   2. Within a minute, open `https://<render>/api/v1/models` from a **different network**, for
      example a phone off Wi-Fi.
   3. It must answer 200. A 429 means every visitor shares one bucket: set
      `TRUSTED_PROXY_HOPS=2` and check again.
2. **Open the site in a browser.** After 15 idle minutes the first visit shows "Waking up the
   server — this can take up to a minute on the free plan" with a progress bar. It disappears
   when the API answers.
3. **Fill in README.md's "Live demo" section** with the two URLs.

## 9. Memory and the render-free profile

`RUNTIME_PROFILE=render-free` (backend/app/config.py `RENDER_FREE`) keeps the API well under
512 MB:

| Setting | Profile value | Why |
|---|---|---|
| Batch jobs | in a thread of the API process | no second process with its own copy of the models |
| Explanations | in-process (one worker) | the Module C forest is never copied into SHAP worker processes |
| Rows per file | 1,000 | bounded result frames |
| `explain` default | `none` | the cheapest default |
| `explain=high_risk` | files of up to 200 rows | bounded SHAP work; larger files get a 422 that says so |
| `explain=all` with Module C rows | disabled (422 with a clear message) | the forest SHAP over many rows is the heaviest job |
| Research / exploratory Module B models | loaded on first use | not in memory unless someone asks for them |
| After each batch job | `gc.collect()` and `malloc_trim` | returns freed memory to the OS |

- **Overrides.** A value set explicitly in the environment wins over the profile.
- **`GET /api/v1/limits`** reports the values in effect. The Batch page reads it to set its
  default and to disable the options this server refuses.

**Measured locally with the real models** (`scripts/measure_runtime.py --profile render-free`,
written to `reports/deploy/runtime_render_free.json`):
- **Platform.** Windows development machine; RSS is summed over the API processes and is the
  operating system's figure.
- **What ran.** The smoke test's combined prediction with explanations, a 1,000-row combined
  batch and three 200-row `high_risk` batches. The last is the worst case: 200 copies of
  example patient P4, high risk in every model, so every row is explained.

<!-- numbers: reports/deploy/runtime_render_free.json -->
| Measure | Value |
|---|---|
| Idle after start | 360.0 MiB |
| 1,000-row combined batch, `explain=none` | 1.6 s, peak 403.8 MiB |
| 200 rows of P4, `explain=high_risk` (worst case) | 32.7 s, peak 398.5 MiB |
| Peak over the whole run | 403.8 MiB |
| Idle after the batches | 381.8 MiB |
<!-- numbers: off -->

- **Comparison.** With the default profile the same machine peaked at about 790 MiB during a
  batch (`reports/deploy/runtime_local.json`), because a second process loaded the models
  again.
- **Linux check.** A Linux container's figure differs from Windows RSS. The CI job "Render
  free profile" runs the image with `--memory=512m` and the profile through the smoke test, a
  1,000-row batch and the P4 worst case. It **fails above 450 MiB** working set, or if the
  container is OOM-killed.
- **Fixture models until the release is published.** CI uses the real models only once the
  release asset exists (step 3). Until then it measures the small fixture models and says so
  in a warning.
- **CPU.** Render's 0.1 CPU makes everything about ten times slower than these figures. The
  worst-case batch takes minutes there, and the job runs in the background while the API keeps
  answering.

## 10. If the API runs out of memory

**Signs.** Render's **Events** or **Logs** show the instance restarting or "out of memory". The
frontend shows "Waking up the server" in the middle of a session. A batch job fails with "the
server restarted before this job finished".

**What to do, in order:**

1. **Check the profile.** In Render → Environment, `RUNTIME_PROFILE` must be `render-free`.
   Make sure none of `JOB_EXECUTOR`, `JOB_WORKERS`, `MAX_BATCH_ROWS`, `BATCH_EXPLAIN_DEFAULT`
   or `EXPLAIN_ALL_C_ENABLED` is set: an explicit value overrides the profile. Open
   `https://<render>/api/v1/limits` to see what is in effect.
2. **Shrink the batch limits.** Set `MAX_BATCH_ROWS=500` and `EXPLAIN_HIGH_RISK_MAX_ROWS=100`,
   or `BATCH_EXPLAIN_DEFAULT=none` with `EXPLAIN_HIGH_RISK_MAX_ROWS=0`, which effectively turns
   off batch explanations. Individual predictions are unaffected.
3. **Find the trigger.** Look at what ran just before the restart in the logs: the job module
   and row count, never field values. Reproduce it locally with
   `scripts/measure_runtime.py --profile render-free`.
4. **Move to a bigger instance.** If the free instance is still too small, use a paid Render
   instance with more memory, or the Hugging Face Space in [deployment.md](deployment.md).
   No code change is needed: set `RUNTIME_PROFILE=default` there.

## 11. Updating

- **Code.** Merge to `main`. Render rebuilds the image (fetching and verifying the models
  again) and Vercel rebuilds the site.
- **New models.** Package a new bundle, commit its SHA-256 in `configs/release.yaml`, then
  publish the release (step 3). A build with a bundle that does not match the committed hash
  fails.
- **New migration.** Run step 4 **before** merging.
- **Rolling back.** Render keeps the two most recent previous deploys for rollback on free.
  Vercel can promote any earlier deployment.

# syntax=docker/dockerfile:1.7
# GlucoGuard AI: one image serving the API (/api/v1) and the built React app (/).
# Research prototype - not for clinical diagnosis. See documentation/deployment.md.
#
#   docker build -t glucoguard-ai .
#   docker run -p 7860:7860 --env-file .env glucoguard-ai
#
# Model binaries are never copied from the working tree. scripts/fetch_models.py downloads the
# release bundle (configs/release.yaml, or MODELS_RELEASE_URL), verifies every hash and refuses
# on any mismatch:
#   - at BUILD time with --build-arg FETCH_MODELS_AT_BUILD=true (Render sets it: cold starts then
#     only re-check the installed files). A private release needs a token, given as the BuildKit
#     secret MODELS_RELEASE_TOKEN (a Render secret file of that name), never as a build arg:
#       docker build --build-arg FETCH_MODELS_AT_BUILD=true \
#         --secret id=MODELS_RELEASE_TOKEN,src=token.txt -t glucoguard-ai .
#   - otherwise at container start (the entrypoint), as before.
# The entrypoint always re-verifies the installed models before serving.
# Only committed text files (metadata, SHAP background records) are copied.

ARG PYTHON_VERSION=3.11
ARG NODE_VERSION=22

# ---------------------------------------------------------------- 1. frontend build
FROM node:${NODE_VERSION}-bookworm-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# read at build time: the About page's reference list and, for `tsc -b` over the test files,
# the API examples and report JSON the test mocks import
COPY documentation/references.md /src/documentation/references.md
COPY backend/app/schemas/example_responses/ /src/backend/app/schemas/example_responses/
COPY reports/ /src/reports/
# same origin: the browser calls /api/v1 on the host that served the page
ENV VITE_API_BASE_URL=/api/v1
RUN npm run build

# ---------------------------------------------------------------- 2. runtime
FROM python:${PYTHON_VERSION}-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# libgomp: OpenMP runtime for the scientific wheels
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces runs containers as uid 1000; other hosts accept it too
RUN useradd --create-home --uid 1000 user
WORKDIR /home/user/app

# runtime packages only, at the reference versions of the lock file
COPY requirements-runtime.txt requirements-lock.txt ./
RUN pip install -r requirements-runtime.txt -c requirements-lock.txt

COPY --chown=user backend/ backend/
COPY --chown=user modules/ modules/
COPY --chown=user shared/ shared/
COPY --chown=user configs/ configs/
COPY --chown=user models/ models/
COPY --chown=user reports/ reports/
COPY --chown=user scripts/fetch_models.py scripts/fetch_models.py
COPY --chown=user --chmod=755 deploy/docker/entrypoint.sh /home/user/entrypoint.sh
COPY --chown=user --from=frontend /src/frontend/dist frontend/dist
RUN mkdir -p var/jobs && chown user:user var var/jobs

USER user

# Build-time model fetch (see the header). Hosts that pass their environment as build args
# (Render) set FETCH_MODELS_AT_BUILD and, for a mirror or a private asset, MODELS_RELEASE_URL.
ARG FETCH_MODELS_AT_BUILD=false
ARG MODELS_RELEASE_URL=""
RUN --mount=type=secret,id=MODELS_RELEASE_TOKEN,uid=1000,required=false \
    if [ "$FETCH_MODELS_AT_BUILD" = "true" ]; then \
        python scripts/fetch_models.py; \
    else \
        echo "models are fetched when the container starts (FETCH_MODELS_AT_BUILD=false)"; \
    fi

# Production defaults (documentation/deployment.md); secrets such as DATABASE_URL come from the
# host's environment, never from the image.
ENV GLUCOGUARD_ENV=production \
    RUNTIME_PROFILE=default \
    PORT=7860 \
    WEB_CONCURRENCY=1 \
    JOB_WORKERS=1 \
    EXPLAIN_WORKERS=1 \
    FRONTEND_DIST=/home/user/app/frontend/dist \
    CORS_ORIGINS="" \
    AUTO_MIGRATE=false \
    STORE_INPUTS=false \
    PUBLIC_DEMO=true \
    RESULTS_TTL_HOURS=24 \
    RATE_LIMIT_ENABLED=true \
    FAIL_FAST=true

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/v1/health' % os.environ.get('PORT', '7860'), timeout=4)"

ENTRYPOINT ["/home/user/entrypoint.sh"]

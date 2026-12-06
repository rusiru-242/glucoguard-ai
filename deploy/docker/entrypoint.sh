#!/bin/sh
# Container start: fetch and verify the models, then serve API + frontend (one process).
# Research prototype - not for clinical diagnosis.
set -eu

# Downloads the release bundle only if the installed models are missing or fail a check; exits
# non-zero on any mismatch, which stops the container instead of serving unverified models.
python scripts/fetch_models.py

# One web worker (memory: each worker loads every model); batch jobs run in a separate process
# pool of JOB_WORKERS processes. No gunicorn access log: the API logs structured request events
# itself, with route templates and no field values.
exec gunicorn "backend.app.main:create_app()" \
    --worker-class uvicorn_worker.UvicornWorker \
    --workers "${WEB_CONCURRENCY:-1}" \
    --bind "0.0.0.0:${PORT:-7860}" \
    --timeout "${GUNICORN_TIMEOUT:-120}" \
    --graceful-timeout 30 \
    --keep-alive 5

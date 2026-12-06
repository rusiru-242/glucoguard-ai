# backend/

FastAPI service (Phase 09) exposing individual (form) and batch (CSV/Excel) prediction endpoints
for Modules A, B and C, plus the combined A+B+C patient report. Uses Pydantic v2 for validation
and SQLAlchemy for persistence (PostgreSQL; SQLite for local development).

Database: SQLite locally; Neon PostgreSQL via `DATABASE_URL` (pooled, app) and
`DATABASE_URL_DIRECT` (direct, migrations); see [Database (Neon)](../README.md#database-neon).
Check with `python scripts/check_db.py`.

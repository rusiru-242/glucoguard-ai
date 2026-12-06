"""Check the database connection (research prototype - not for clinical diagnosis).

    python scripts/check_db.py            # DATABASE_URL (Neon: pooled)
    python scripts/check_db.py --direct   # DATABASE_URL_DIRECT (Neon: direct), else DATABASE_URL

Prints the dialect, the server version, the Alembic revision and "OK". The URL is never
printed; on failure only the error type is shown.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402

from sqlalchemy import inspect, text  # noqa: E402

from backend.app.config import Settings  # noqa: E402
from backend.app.db.session import make_engine  # noqa: E402
from backend.app.db.url import migration_url  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--direct", action="store_true", help="use the direct (migration) URL")
    args = ap.parse_args()
    try:
        settings = Settings()
    except Exception as exc:  # pydantic errors can echo input values: show the type only
        print(f"FAILED: settings could not be loaded ({type(exc).__name__})")
        return 1
    url = migration_url(settings) if args.direct else settings.database_url
    engine = make_engine(url, null_pool=True)
    try:
        with engine.connect() as conn:
            dialect = engine.dialect.name
            if dialect == "postgresql":
                version = conn.execute(text("SHOW server_version")).scalar_one()
            elif dialect == "sqlite":
                version = conn.execute(text("SELECT sqlite_version()")).scalar_one()
            else:
                version = "unknown"
            revision: object = "none (not migrated)"
            if inspect(conn).has_table("alembic_version"):
                revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception as exc:  # the message may contain the host; show the type only
        print(f"FAILED: could not connect ({type(exc).__name__})")
        return 1
    finally:
        engine.dispose()
    print(f"Connection: {'direct' if args.direct else 'app'} URL")
    print(f"Dialect: {dialect}")
    print(f"Server version: {version}")
    print(f"Alembic revision: {revision}")
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

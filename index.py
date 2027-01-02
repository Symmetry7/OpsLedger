"""Vercel ASGI entrypoint; no migration, seeding, indexing or request-time downloads."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("EMBEDDING_MODEL_DIR", str(ROOT / "backend/.cache/minilm-model"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")

if os.environ.get("VERCEL"):
    sys.dont_write_bytecode = True
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import ArgumentError

    try:
        database = make_url(os.environ.get("DATABASE_URL", ""))
        valid = database.drivername == "postgresql+psycopg" and database.query.get("sslmode") in {
            "require",
            "verify-ca",
            "verify-full",
        }
        if os.environ.get("VERCEL_ENV") == "preview":
            valid = valid and (database.database or "").endswith("_test")
    except (ArgumentError, TypeError, ValueError):
        valid = False
    if not valid:
        raise RuntimeError(
            "Vercel requires PostgreSQL; Preview requires an isolated *_test database"
        )

from app.main import app  # noqa: E402, F401

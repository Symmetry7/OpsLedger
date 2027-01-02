"""Vercel runtime configuration shared by supported ASGI entrypoints."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def configure_runtime():
    os.environ.setdefault("EMBEDDING_MODEL_DIR", str(ROOT / ".cache/minilm-model"))
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

    if os.environ.get("VERCEL"):
        sys.dont_write_bytecode = True
        from sqlalchemy.engine import make_url
        from sqlalchemy.exc import ArgumentError

        try:
            database = make_url(os.environ.get("DATABASE_URL", ""))
            valid = database.drivername == "postgresql+psycopg" and database.query.get(
                "sslmode"
            ) in {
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


def runtime_metadata():
    import re

    revision = os.getenv("OPSLEDGER_REVISION") or os.getenv("VERCEL_GIT_COMMIT_SHA", "")
    revision = revision if re.fullmatch(r"[a-f0-9]{40}", revision) else "development"
    environment = os.getenv("VERCEL_ENV", "local")
    if environment not in {"local", "preview", "production", "development"}:
        environment = "unknown"
    return {"revision": revision, "environment": environment}


def record_resource_sample():
    """Server-only readiness measurement; never reads request or credential data."""
    if not os.getenv("VERCEL"):
        return
    try:
        import json
        import resource

        # Vercel Python runs on Linux, where ru_maxrss is measured in KiB.
        print(
            json.dumps(
                {
                    "event": "opsledger.runtime_resources",
                    "pid": os.getpid(),
                    "peak_rss_bytes": int(
                        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
                    ),
                }
            ),
            flush=True,
        )
    except (ImportError, OSError):
        pass  # Diagnostics must not change health or financial outcomes.

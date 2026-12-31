"""Fail-closed Render startup and read-only deployment checks. Never migrates/seeds."""

import argparse
import json
import os
import sys
from urllib.parse import urlparse

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.config import Settings


def database_error(value: str) -> str | None:
    try:
        url = make_url(value)
    except Exception:
        return "DATABASE_URL must be a valid PostgreSQL connection URL."
    if url.drivername != "postgresql+psycopg" or not url.host or not url.database:
        return "Render requires a persistent PostgreSQL database using postgresql+psycopg."
    if url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
        return "DATABASE_URL must require TLS with sslmode=require or certificate verification."
    return None


def configuration_errors(settings: Settings) -> list[str]:
    errors = []
    if error := database_error(settings.database_url):
        errors.append(error)
    if not settings.cors_origins:
        errors.append("CORS_ORIGINS must contain the approved frontend HTTPS origin.")
    for origin in settings.cors_origins:
        try:
            parsed = urlparse(origin)
        except ValueError:
            errors.append("CORS_ORIGINS must contain valid public HTTPS origins.")
            break
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or "*" in origin
            or parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            errors.append("CORS_ORIGINS must use exact public HTTPS origins without wildcards.")
            break
        if parsed.path == "/":
            errors.append("CORS_ORIGINS must omit the trailing slash to match browser origins.")
            break
    if not settings.google_api_key or not settings.google_api_key.get_secret_value().strip():
        errors.append("GOOGLE_API_KEY must be configured server-side.")
    if not settings.llm_model:
        errors.append("LLM_MODEL must be an exact previously verified Gemini model ID.")
    if settings.enable_semantic_retrieval or settings.retrieval_mode != "bm25":
        errors.append("The initial free-service runtime uses BM25; semantic hosting needs review.")
    return errors


def verify_database(value: str) -> dict:
    if error := database_error(value):
        return {"status": "blocked", "reason": error}
    # Bound the network check. Never print the URL, exception text, or credentials.
    url = make_url(value).update_query_dict({"connect_timeout": "10"})
    engine = None
    try:
        engine = create_engine(url, pool_pre_ping=True)
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
            if revision != "0003":
                return {"status": "blocked", "reason": "Expected migration revision 0003."}
            seeded = connection.scalar(
                text("SELECT count(*) FROM audit_events WHERE id = 'AUD-SEED-V1'")
            )
            if seeded != 1:
                return {"status": "blocked", "reason": "Synthetic seed marker is missing."}
            counts = {
                table: connection.scalar(text(f"SELECT count(*) FROM {table}"))
                for table in ("accounts", "orders", "shipments", "refunds")
            }
            return {"status": "verified", "revision": revision, "counts": counts}
    except Exception:
        return {
            "status": "blocked",
            "reason": "PostgreSQL connection or schema verification failed; details withheld.",
        }
    finally:
        if engine is not None:
            engine.dispose()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Validate configuration without network")
    mode.add_argument("--check-database", action="store_true", help="Read-only PostgreSQL check")
    args = parser.parse_args(argv)
    try:
        settings = Settings()
    except Exception:
        print(json.dumps({"status": "blocked", "reason": "Invalid environment configuration."}))
        return 2
    if not args.check_database:
        errors = configuration_errors(settings)
        if errors:
            print(json.dumps({"status": "blocked", "configuration_errors": errors}))
            return 2
        if args.check:
            print(json.dumps({"status": "configuration_valid", "network_checked": False}))
            return 0
    report = verify_database(settings.database_url)
    print(json.dumps(report), flush=True)
    if report["status"] != "verified":
        return 2
    if args.check_database:
        return 0
    try:
        port = int(os.environ.get("PORT", "10000"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print(json.dumps({"status": "blocked", "reason": "PORT must be a valid TCP port."}))
        return 2
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(port),
            "--workers",
            "1",
        ],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

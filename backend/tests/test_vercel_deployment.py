"""Deployment guards must fail before opening any database or financial workflow."""

import runpy
import sys
from pathlib import Path
from types import ModuleType

import pytest

from app.db import make_engine

ENTRYPOINT = Path(__file__).resolve().parents[2] / "index.py"


@pytest.mark.parametrize(
    "environment,url",
    [
        ("production", ""),
        ("production", "sqlite:///ephemeral.db"),
        ("production", "postgresql+psycopg://user:synthetic@db.example/ops"),
        ("preview", "postgresql+psycopg://user:synthetic@db.example/ops?sslmode=require"),
    ],
)
def test_vercel_rejects_ephemeral_or_unsafe_database_before_import(monkeypatch, environment, url):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", environment)
    monkeypatch.setenv("DATABASE_URL", url)
    with pytest.raises(RuntimeError, match="Vercel requires PostgreSQL") as error:
        runpy.run_path(str(ENTRYPOINT))
    assert "synthetic" not in str(error.value)


@pytest.mark.parametrize("environment,database", [("preview", "ops_test"), ("production", "ops")])
def test_vercel_exports_the_existing_asgi_app_without_new_authority(
    monkeypatch, environment, database
):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", environment)
    monkeypatch.setenv(
        "DATABASE_URL", f"postgresql+psycopg://user:synthetic@db.example/{database}?sslmode=require"
    )
    module = ModuleType("app.main")
    module.app = object()
    monkeypatch.setitem(sys.modules, "app.main", module)
    assert runpy.run_path(str(ENTRYPOINT))["app"] is module.app


def test_vercel_pool_is_bounded_and_local_sqlite_remains_available(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    engine = make_engine("postgresql+psycopg://user:synthetic@db.example/ops_test?sslmode=require")
    assert engine.pool.size() == 2 and engine.pool.timeout() == 5
    engine.dispose()
    local = make_engine("sqlite://")
    with local.connect() as db:
        assert db.exec_driver_sql("SELECT 1").scalar() == 1
    local.dispose()


def test_entrypoint_preserves_api_paths_and_capability_checks(monkeypatch, client):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+psycopg://user:synthetic@db.example/ops_test?sslmode=require"
    )
    module = ModuleType("app.main")
    module.app = client.app
    monkeypatch.setitem(sys.modules, "app.main", module)
    assert runpy.run_path(str(ENTRYPOINT))["app"] is client.app
    assert client.get("/health/live").json() == {"status": "alive"}
    assert client.get("/health").status_code == 200
    assert "/api/sessions/support" in client.get("/openapi.json").json()["paths"]
    assert client.get("/api/conversations/not-authorized").status_code == 401
    missing = client.get("/api/not-a-route", headers={"Accept": "text/html"})
    assert missing.status_code == 404 and "application/json" in missing.headers["content-type"]


@pytest.mark.real_retrieval
def test_readonly_inventory_and_incremental_sync_on_isolated_postgres(engine, session):
    if engine.dialect.name != "postgresql":
        pytest.skip("Requires the isolated PostgreSQL test database and prepared model")
    from app.config import Settings
    from app.policies.embedding import local_model
    from app.policies.postgres import synchronize
    from app.policies.service import PolicyKnowledgeBase
    from scripts.check_policy_index import inspect_index

    chunks = PolicyKnowledgeBase().chunks
    encoder = local_model(Settings(_env_file=None).embedding_model_dir)
    assert synchronize(engine, chunks, encoder)["indexed"] == 33
    before = inspect_index(engine)
    assert before == {
        "status": "ready",
        "expected_sections": 33,
        "stored_sections": 33,
        "missing": 0,
        "outdated": 0,
        "obsolete": 0,
        "writes": 0,
    }
    assert synchronize(engine, chunks, encoder)["indexed"] == 0
    assert inspect_index(engine) == before


@pytest.mark.parametrize("path", ["/health", "/health/live", "/api/orders", "/api/not-found"])
def test_private_and_health_responses_are_never_cached(client, path):
    response = client.get(path)
    assert response.headers.get("cache-control") == "no-store"
    assert response.headers.get("vercel-cdn-cache-control") == "no-store"


def test_runtime_resource_log_has_no_request_or_secret_data(monkeypatch, capsys):
    import json
    from types import SimpleNamespace

    from app.vercel_runtime import record_resource_sample

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("GOOGLE_API_KEY", "synthetic-do-not-log")
    monkeypatch.setitem(
        sys.modules,
        "resource",
        SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=300000)),
    )
    record_resource_sample()
    output = capsys.readouterr().out
    sample = json.loads(output)
    assert set(sample) == {"event", "pid", "peak_rss_bytes"}
    assert sample["peak_rss_bytes"] == 307200000
    assert "synthetic-do-not-log" not in output
    monkeypatch.delenv("VERCEL")
    record_resource_sample()
    assert capsys.readouterr().out == ""

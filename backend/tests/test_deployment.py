"""Hosting configuration must fail closed without leaking credentials or writing data."""

import runpy
from pathlib import Path

import pytest

from app.config import Settings

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "render_start.py"
deployment = runpy.run_path(str(SCRIPT))


def configured(**changes):
    return Settings(
        _env_file=None,
        **{
            "database_url": "postgresql+psycopg://demo:synthetic@db.example/ops?sslmode=require",
            "cors_origins": ["https://opsledger.example"],
            "google_api_key": "synthetic-test-value",
            "llm_model": "gemini-3.1-flash-lite",
            "retrieval_enabled": True,
            **changes,
        },
    )


def test_valid_hosted_configuration_does_not_call_network():
    assert deployment["configuration_errors"](configured()) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"database_url": "sqlite:///ephemeral.db"},
        {"database_url": "postgresql+psycopg://demo@db.example/ops"},
        {"database_url": "postgresql://demo@db.example/ops?sslmode=require"},
        {"cors_origins": []},
        {"cors_origins": ["*"]},
        {"cors_origins": ["https://*.vercel.app"]},
        {"cors_origins": ["http://localhost:5173"]},
        {"cors_origins": ["https://opsledger.example/"]},
        {"cors_origins": ["https://user:synthetic@opsledger.example"]},
        {"cors_origins": ["https://[malformed"]},
        {"google_api_key": ""},
        {"llm_model": ""},
        {"retrieval_enabled": False},
    ],
)
def test_unsafe_hosting_configuration_is_rejected_without_values(changes):
    errors = deployment["configuration_errors"](configured(**changes))
    assert errors
    assert "synthetic" not in str(errors)


def test_database_check_refuses_sqlite_without_creating_a_file(tmp_path):
    target = tmp_path / "must-not-exist.db"
    assert deployment["verify_database"](f"sqlite:///{target}")["status"] == "blocked"
    assert not target.exists()


def test_database_error_does_not_expose_driver_exception(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("synthetic-secret-which-must-not-appear")

    class Engine:
        connect = fail

        def dispose(self):
            pass

    monkeypatch.setitem(
        deployment["verify_database"].__globals__, "create_engine", lambda *a, **kw: Engine()
    )
    report = deployment["verify_database"](configured().database_url)
    assert report["status"] == "blocked"
    assert "synthetic-secret" not in str(report)

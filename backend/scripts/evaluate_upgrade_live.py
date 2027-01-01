"""Bounded real Gemini checks over disposable local data; no production writes.

Three requests, <=9 model calls, <=250000 conservative token reservation. Stops on
quota/auth failures. Reports provider usage only when available; never substitutes
a scripted provider or a lexical retrieval engine for live inference.
"""

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import make_engine
from app.main import create_app
from app.seed import seed_database


def main():
    settings = Settings(
        agent_max_llm_calls=3,
        agent_max_context_bytes=24000,
        agent_max_output_tokens=256,
        agent_requests_per_minute=30,
    )
    requests = [
        ("ACC-001", "Could you find my mechanicla keyboard?", "clarification"),
        (
            "ACC-004",
            "Kya main ORD0004 ko return kar sakta hoon? Item unused hai.",
            "approval_required",
        ),
        ("ACC-004", "Why would I get less money back?", "answered"),
    ]
    rows = []
    with tempfile.TemporaryDirectory(prefix="opsledger-live-upgrade-") as directory:
        url = "sqlite:///" + (Path(directory) / "isolated.db").as_posix()
        config = Config("backend/alembic.ini")
        config.attributes["database_url"] = url
        command.upgrade(config, "head")
        engine = make_engine(url)
        try:
            with Session(engine) as db, db.begin():
                seed_database(db)
            app = create_app(
                settings, engine, execution_clock=lambda: datetime(2026, 12, 30, 10, tzinfo=UTC)
            )
            with TestClient(app) as client:
                identities = {}
                for account, message, expected in requests:
                    if account not in identities:
                        identities[account] = client.post(
                            "/api/sessions", json={"account_id": account}
                        ).json()
                    owner = identities[account]
                    response = client.post(
                        f"/api/conversations/{owner['conversation_id']}/chat",
                        headers={"Authorization": "Bearer " + owner["session_token"]},
                        json={"message": message, "request_id": uuid4().hex},
                    )
                    body = response.json()
                    usages = body.get("model_usage", [])
                    trace = client.get(
                        body["trace_reference"],
                        headers={"Authorization": "Bearer " + owner["session_token"]},
                    ).json()
                    row = {
                        "query": message,
                        "expected": expected,
                        "status": body.get("status"),
                        "http_status": response.status_code,
                        "passed": body.get("status") == expected,
                        "error_code": body.get("error_code"),
                        "duration_ms": body.get("duration_ms"),
                        "usage": usages,
                        "model_calls": sum(
                            e["type"] == "model.started" for e in trace.get("events", [])
                        ),
                        "citations": [c["citation"] for c in body.get("citations", [])],
                    }
                    rows.append(row)
                    if row["error_code"] in {
                        "provider_quota_exceeded",
                        "provider_authentication_failed",
                        "provider_access_denied",
                        "google_api_key_missing",
                    }:
                        break
        finally:
            engine.dispose()
    report = {
        "source": "live_provider_attempt",
        "model": settings.llm_model,
        "budget": {"requests": 3, "model_calls": 9, "conservative_reserved_tokens": 250000},
        "attempted_requests": len(rows),
        "passed": sum(r["passed"] for r in rows),
        "remaining_not_run": len(requests) - len(rows),
        "cases": rows,
    }
    Path("tmp/upgrade-live-gemini.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()

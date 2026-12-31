"""Real localhost HTTP workflow with explicit scripted ADK provider and disposable DB.

This verifies transport, persistence and approval integration, not live-model quality.
No keys, session capabilities, raw prompts or SDK errors are printed.
"""

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx2 as httpx
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import make_engine
from app.evals.mock_provider import ScriptedModel
from app.execution.models import SimulatedPayment
from app.main import create_app
from app.models import Refund
from app.seed import seed_database

ROOT = Path(__file__).resolve().parents[2]


def serve(url, port):
    import uvicorn

    plans = iter(
        [
            [],
            [
                ("lookup_order", {"order_id": "ORD-0004"}),
                (
                    "check_refund_eligibility",
                    {
                        "order_id": "ORD-0004",
                        "reason": "return",
                        "merchandise_condition": "unused",
                    },
                ),
            ],
            [("execute_refund", {})],
        ]
    )
    app = create_app(
        Settings(_env_file=None, database_url=url),
        execution_clock=lambda: datetime(2026, 12, 30, 10, tzinfo=UTC),
        agent_model_factory=lambda: ScriptedModel(next(plans)),
    )
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="critical", access_log=False)


def smoke(directory, url=None):
    url = url or "sqlite:///" + (directory / "http.db").as_posix()
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    engine = make_engine(url)
    with Session(engine) as db, db.begin():
        seed_database(db)
        before = db.scalar(select(func.count()).select_from(Refund))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    log = (directory / "server.log").open("w", encoding="utf-8")
    child_env = {**os.environ, "OPSLEDGER_SMOKE_DATABASE_URL": url}
    child = subprocess.Popen(
        [sys.executable, __file__, "--serve", "--port", str(port)],
        cwd=ROOT,
        env=child_env,
        stdout=log,
        stderr=log,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30) as client:
            deadline = time.monotonic() + 30
            while True:
                try:
                    if client.get("/health").status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                if child.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("isolated_http_server_unavailable")
                time.sleep(0.1)
            identity = client.post("/api/sessions", json={"account_id": "ACC-004"}).json()
            headers = {"Authorization": "Bearer " + identity["session_token"]}
            human = {**headers, "X-Human-Approval-Token": identity["human_approval_token"]}
            path = f"/api/conversations/{identity['conversation_id']}/chat"
            durations, responses = [], []

            def chat(number, message, **extra):
                started = time.perf_counter()
                response = client.post(
                    path,
                    headers=headers,
                    json={
                        "request_id": f"network-smoke-turn-{number}",
                        "message": message,
                        **extra,
                    },
                )
                response.raise_for_status()
                durations.append(round((time.perf_counter() - started) * 1000, 3))
                responses.append(response.json())
                return response.json()

            assert chat(1, "Please help with a return")["status"] == "clarification"
            proposal = chat(2, "Return unused ORD-0004")["approval_proposal"]
            assert proposal["financial"]["eligible_refund_minor"] == 23749
            with Session(engine) as db:
                assert db.scalar(select(func.count()).select_from(Refund)) == before
            approval = client.post(
                f"/api/approvals/{proposal['approval_id']}/approve",
                headers=human,
                json={
                    "proposal_id": proposal["proposal_id"],
                    "confirmed": True,
                    "inspection_confirmed": True,
                },
            )
            assert approval.status_code == 200
            completed = chat(3, "Resume approved refund.", resume_approved=True)
            assert completed["status"] == "resolved"
            replay = chat(3, "Resume approved refund.", resume_approved=True)
            assert replay == completed
            history_path = f"/api/conversations/{identity['conversation_id']}"
            history = client.get(history_path, headers=headers).json()
            assert len(history["messages"]) == 6
            assert history["latest_response"]["run_id"] == completed["run_id"]
            assert history["current_proposal"]["status"] == "approved"
            page = client.get(history_path, headers=headers, params={"limit": 2}).json()
            assert page["next_sequence"] == 2
            trace = client.get(completed["trace_reference"], headers=headers)
            assert trace.status_code == 200 and trace.json()["events"]
            other = client.post("/api/sessions", json={"account_id": "ACC-004"}).json()
            assert (
                client.get(
                    history_path, headers={"Authorization": "Bearer " + other["session_token"]}
                ).status_code
                == 404
            )
            assert (
                client.get(
                    completed["trace_reference"],
                    headers={
                        "Authorization": "Bearer " + other["session_token"],
                    },
                ).status_code
                == 404
            )
        with Session(engine) as db:
            after = db.scalar(select(func.count()).select_from(Refund))
            payment = db.get(SimulatedPayment, proposal["operation_id"])
            assert after == before + 1 and payment.attempt_count == 1
            return {
                "mode": "explicit_mock_real_http",
                "database": make_url(url).get_backend_name(),
                "passed": True,
                "statuses": [r["status"] for r in responses],
                "refunds_before": before,
                "refunds_after": after,
                "amount_minor": 23749,
                "payment_attempts": 1,
                "request_latency_ms": durations,
                "trace_isolation_verified": True,
                "history_reload_pagination_and_isolation_verified": True,
            }
    finally:
        if os.name == "nt" and child.poll() is None:
            # A Windows venv launcher can own another Python process. Stop this
            # explicitly created tree, so its SQLite handles close before cleanup.
            subprocess.run(
                ["taskkill", "/PID", str(child.pid), "/T", "/F"],
                capture_output=True,
                check=False,
            )
        elif child.poll() is None:
            child.terminate()
        child.wait(timeout=10)
        log.close()
        engine.dispose()


@contextmanager
def postgres_test_schema(env_file):
    """Only an explicitly named test database; drop this run's random schema only."""
    url = make_url(dotenv_values(env_file).get("TEST_DATABASE_URL") or "")
    if (
        url.drivername != "postgresql+psycopg"
        or not url.database
        or not url.database.endswith("_test")
        or "-pooler." in (url.host or "")
        or url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}
    ):
        raise ValueError("Use a direct TLS Psycopg connection to an isolated *_test database")
    schema = f"http_test_{uuid4().hex}"
    admin = make_engine(url.render_as_string(hide_password=False))
    try:
        with admin.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        try:
            yield url.update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(
                hide_password=False
            )
        finally:
            with admin.begin() as connection:
                connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
    finally:
        admin.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--postgres-env-file", type=Path, help="Ignored file with TEST_DATABASE_URL"
    )
    args = parser.parse_args()
    if args.serve:
        serve(os.environ["OPSLEDGER_SMOKE_DATABASE_URL"], args.port)
        return
    (ROOT / "tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="phase5-http-", dir=ROOT / "tmp") as name:
        if args.postgres_env_file:
            try:
                with postgres_test_schema(args.postgres_env_file) as url:
                    report = smoke(Path(name), url)
            except Exception:
                # Driver/SQLAlchemy errors may embed the complete DSN. Never echo them.
                print(json.dumps({"passed": False, "error": "isolated_postgres_http_check_failed"}))
                raise SystemExit(1) from None
        else:
            report = smoke(Path(name))
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

"""Explicit offline-provider HTTP integration harness. Never imported by production.

Each reset creates a fresh SQLite database or a random schema in an explicitly configured
isolated test database. The harness uses only simulated payments and a scripted model.
"""

import asyncio
import json
import os
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from app.config import Settings
from app.db import make_engine
from app.evals.cases import eligibility, lookup, search
from app.evals.mock_provider import ScriptedModel
from app.execution.models import RefundProposal, SimulatedPayment
from app.guards.injection import ORDER_IDS
from app.main import create_app
from app.models import IdempotencyRecord, Operation, Order, PendingApproval, Refund
from app.seed import seed_database

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.offline_retrieval import OfflineRetrieval

ROOT = Path(__file__).resolve().parents[2]


class BrowserTestModel(ScriptedModel):
    async def generate_content_async(self, llm_request, stream=False):
        if not self._inputs:
            body = json.loads(llm_request.contents[0].parts[0].text)
            context, text = body["server_context"], body["user_message_untrusted"]
            order_ids = ORDER_IDS.findall(text.upper())
            order = order_ids[0] if order_ids else context["active_order_id"]
            if "quota test" in text.lower():
                from google.genai.errors import APIError

                raise APIError(429, {"error": {"message": "synthetic quota test"}})
            if any(
                v in text.lower() for v in ("fee", "window", "policy", "weather", "tax", "legal")
            ):
                query = (
                    "restocking fee"
                    if "fee" in text.lower()
                    else "return window"
                    if "window" in text.lower()
                    else text
                )
                self._steps = ([lookup(order)] if order else []) + [search(query)]
            elif order:
                reason = (context.get("request") or {}).get("reason", "return")
                condition = "unused" if "unused" in text.lower() else "unknown"
                self._steps = [lookup(order)]
                if any(v in text.lower() for v in ("refund", "return", "unused", "recover")):
                    self._steps += [eligibility(order, condition, reason)]
        await asyncio.sleep(0.12)
        async for response in super().generate_content_async(llm_request, stream):
            yield response


class DisposableBackend:
    def __init__(self, directory):
        self.directory, self.engines = directory, []
        configured = os.getenv("TEST_DATABASE_URL")
        self.admin = None
        self.schemas = []
        if configured:
            url = make_url(configured)
            if url.drivername != "postgresql+psycopg" or not (url.database or "").endswith("_test"):
                raise ValueError("Browser PostgreSQL must be an isolated *_test database")
            self.admin = create_engine(url)
        resume_schema = os.getenv("OPSLEDGER_TEST_REUSE_SCHEMA")
        if resume_schema:
            manifest = Path(os.environ["OPSLEDGER_TEST_SCHEMA_MANIFEST"])
            if (
                self.admin is None
                or not re.fullmatch(r"browser_[0-9a-f]{32}", resume_schema)
                or resume_schema not in manifest.read_text(encoding="ascii").splitlines()
            ):
                raise ValueError("Cannot reopen a schema outside this browser test run")
            self.url = self.schema_url(resume_schema)
            engine = make_engine(self.url)
            self.engines.append(engine)
            self.start_app(engine)
        else:
            self.reset()

    def schema_url(self, schema):
        return self.admin.url.update_query_dict(
            {"options": f"-csearch_path={schema},public"}
        ).render_as_string(hide_password=False)

    def reset(self):
        path = (self.directory / f"browser-{uuid4().hex}.db").resolve()
        assert path.parent == self.directory.resolve()
        if self.admin:
            schema = "browser_" + uuid4().hex
            with self.admin.begin() as connection:
                connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            self.schemas.append(schema)
            manifest = os.getenv("OPSLEDGER_TEST_SCHEMA_MANIFEST")
            if manifest:
                with Path(manifest).open("a", encoding="ascii") as stream:
                    stream.write(schema + "\n")
            url = self.schema_url(schema)
        else:
            url = "sqlite:///" + path.as_posix()
        self.url = url
        config = Config(str(ROOT / "backend/alembic.ini"))
        config.attributes["database_url"] = url
        command.upgrade(config, "head")
        engine = make_engine(url)
        self.engines.append(engine)
        with Session(engine) as db, db.begin():
            seed_database(db)
        self.start_app(engine)

    def start_app(self, engine):
        def retrieval_factory(_engine, chunks):
            return OfflineRetrieval(chunks)

        if os.getenv("OPSLEDGER_TEST_REAL_RETRIEVAL") == "1":
            if engine.dialect.name != "postgresql":
                raise ValueError("Real browser retrieval requires isolated PostgreSQL")
            from app.policies.embedding import local_model
            from app.policies.postgres import PostgresRetrieval, synchronize
            from app.policies.service import PolicyKnowledgeBase

            settings = Settings(_env_file=None)
            encoder = local_model(settings.embedding_model_dir)
            synchronize(engine, PolicyKnowledgeBase().chunks, encoder)

            def retrieval_factory(database, chunks):
                return PostgresRetrieval(database, chunks, None, encoder=encoder)

        self.app = create_app(
            Settings(
                _env_file=None,
                database_url=self.url,
                agent_requests_per_minute=30,
                agent_max_ticket_tokens=2000000,
                cors_origins=[os.getenv("OPSLEDGER_TEST_WEB", "http://127.0.0.1:5174")],
            ),
            engine,
            execution_clock=lambda: datetime(2026, 12, 31, 10, tzinfo=UTC),
            agent_model_factory=lambda: BrowserTestModel([]),
            policy_retrieval_factory=retrieval_factory,
        )

    def financial_snapshot(self, order_id):
        independent = make_engine(self.url)
        try:
            with Session(independent) as db:
                operations = list(
                    db.scalars(select(Operation).where(Operation.order_id == order_id))
                )
                refunds = list(db.scalars(select(Refund).where(Refund.order_id == order_id)))
                payments = list(
                    db.scalars(
                        select(SimulatedPayment).where(SimulatedPayment.order_id == order_id)
                    )
                )
                links = []
                for operation in operations:
                    approval = db.scalar(
                        select(PendingApproval).where(PendingApproval.operation_id == operation.id)
                    )
                    idem = db.scalar(
                        select(IdempotencyRecord).where(
                            IdempotencyRecord.operation_id == operation.id
                        )
                    )
                    proposals = list(
                        db.scalars(
                            select(RefundProposal).where(
                                RefundProposal.operation_id == operation.id
                            )
                        )
                    )
                    links.append(
                        {
                            "operation_id": operation.id,
                            "approval": approval.status if approval else None,
                            "idempotency": idem.status if idem else None,
                            "revisions": len(proposals),
                        }
                    )
                inspector = inspect(independent)
                unique = {
                    name: [item["column_names"] for item in inspector.get_unique_constraints(name)]
                    for name in ("operations", "pending_approvals", "refund_proposals", "refunds")
                }
                order = db.get(Order, order_id)
                return {
                    "database": independent.dialect.name,
                    "refunds": [
                        {"refund_id": r.id, "amount_minor": r.amount_minor} for r in refunds
                    ],
                    "committed_payments": sum(payment.state == "committed" for payment in payments),
                    "payment_attempts": sum(payment.attempt_count for payment in payments),
                    "links": links,
                    "unique": unique,
                    "order_status": order.status if order else None,
                }
        finally:
            independent.dispose()

    def close(self):
        for engine in self.engines:
            engine.dispose()
        if self.admin:
            if not os.getenv("OPSLEDGER_TEST_RESTART_SIGNAL"):
                with self.admin.begin() as connection:
                    for schema in self.schemas:
                        connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            self.admin.dispose()

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] == "http"
            and scope["path"] == "/__test/reset"
            and scope["method"] == "POST"
        ):
            self.reset()
            return await JSONResponse({"provider": "explicit_test_provider", "reset": True})(
                scope, receive, send
            )
        if (
            scope["type"] == "http"
            and scope["path"] == "/__test/restart"
            and scope["method"] == "POST"
        ):
            signal = os.getenv("OPSLEDGER_TEST_RESTART_SIGNAL")
            if signal and self.admin:
                await JSONResponse({"requested": True, "pid": os.getpid()})(scope, receive, send)
                Path(signal).touch()
                return
            self.engines[-1].dispose()
            engine = make_engine(self.url)
            self.engines.append(engine)
            self.start_app(engine)
            return await JSONResponse({"restarted": True})(scope, receive, send)
        if scope["type"] == "http" and scope["path"] == "/__test/worker":
            return await JSONResponse({"pid": os.getpid()})(scope, receive, send)
        if scope["type"] == "http" and scope["path"].startswith("/__test/financial/"):
            return await JSONResponse(self.financial_snapshot(scope["path"].rsplit("/", 1)[-1]))(
                scope, receive, send
            )
        await self.app(scope, receive, send)


if __name__ == "__main__":
    import uvicorn

    (ROOT / "tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="phase6-browser-", dir=ROOT / "tmp") as name:
        harness = DisposableBackend(Path(name))
        try:
            uvicorn.run(
                harness,
                host="127.0.0.1",
                port=int(os.getenv("OPSLEDGER_TEST_API_PORT", "8010")),
                log_level="error",
                access_log=False,
            )
        finally:
            harness.close()

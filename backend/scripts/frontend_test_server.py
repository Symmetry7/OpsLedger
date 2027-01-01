"""Explicit offline-provider HTTP integration harness. Never imported by production.

Each reset creates a freshly migrated, seeded disposable SQLite database. It cannot
reset the real project database. No environment credentials or live models are loaded.
"""

import asyncio
import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from app.config import Settings
from app.db import make_engine
from app.evals.cases import eligibility, lookup, search
from app.evals.mock_provider import ScriptedModel
from app.guards.injection import ORDER_IDS
from app.main import create_app
from app.seed import seed_database

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.offline_retrieval import OfflineRetrieval

ROOT = Path(__file__).resolve().parents[2]
BACKEND_PORT = int(os.environ.get("OPSLEDGER_TEST_BACKEND_PORT", "8010"))
FRONTEND_PORT = int(os.environ.get("OPSLEDGER_TEST_FRONTEND_PORT", "5174"))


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
        self.reset()

    def reset(self):
        path = (self.directory / f"browser-{uuid4().hex}.db").resolve()
        assert path.parent == self.directory.resolve()
        url = "sqlite:///" + path.as_posix()
        config = Config(str(ROOT / "backend/alembic.ini"))
        config.attributes["database_url"] = url
        command.upgrade(config, "head")
        engine = make_engine(url)
        self.engines.append(engine)
        with Session(engine) as db, db.begin():
            seed_database(db)
        self.app = create_app(
            Settings(
                _env_file=None,
                database_url=url,
                agent_requests_per_minute=30,
                agent_max_ticket_tokens=2000000,
                cors_origins=[f"http://127.0.0.1:{FRONTEND_PORT}"],
            ),
            engine,
            execution_clock=lambda: datetime(2026, 12, 31, 10, tzinfo=UTC),
            agent_model_factory=lambda: BrowserTestModel([]),
            policy_retrieval_factory=lambda _engine, chunks: OfflineRetrieval(chunks),
        )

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
        await self.app(scope, receive, send)


if __name__ == "__main__":
    import uvicorn

    (ROOT / "tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="phase6-browser-", dir=ROOT / "tmp") as name:
        harness = DisposableBackend(Path(name))
        try:
            uvicorn.run(
                harness, host="127.0.0.1", port=BACKEND_PORT, log_level="error", access_log=False
            )
        finally:
            for engine in harness.engines:
                engine.dispose()

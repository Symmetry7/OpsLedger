from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import date, datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.agent.api import router as agent_router
from app.agent.orchestrator import AgentService
from app.api import router
from app.config import Settings
from app.db import make_engine
from app.execution.api import router as execution_router
from app.execution.operations import ExecutionService
from app.execution.runtime import Runtime
from app.execution.schemas import ExecutionError
from app.llm.provider import configure_sdk_logging
from app.models import utcnow
from app.observability.posthog import Telemetry
from app.policies.api import router as policies_router
from app.policies.service import PolicyKnowledgeBase
from app.tools.api import router as tools_router
from app.tools.registry import utc_today
from app.ui import router as ui_router
from app.vercel_runtime import configure_runtime, record_resource_sample, runtime_metadata


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
    *,
    clock: Callable[[], date] = utc_today,
    execution_clock: Callable[[], datetime] = utcnow,
    agent_model_factory=None,
    agent_evaluation_variant=None,
    policy_retrieval_factory=None,
) -> FastAPI:
    configure_sdk_logging()
    settings = settings or Settings()
    policy_kb = PolicyKnowledgeBase(
        min_score=settings.policy_min_score,
        min_query_coverage=settings.policy_min_query_coverage,
    )
    database = engine if engine is not None else make_engine(settings.database_url)
    if policy_retrieval_factory:
        policy_kb.retrieval = policy_retrieval_factory(database, policy_kb.chunks)
    elif settings.retrieval_enabled:
        from app.policies.postgres import PostgresRetrieval

        policy_kb.retrieval = PostgresRetrieval(
            database, policy_kb.chunks, settings.embedding_model_dir
        )
    policy_kb.semantic_min_similarity = settings.semantic_min_similarity

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        app.state.telemetry.close()
        if engine is None:
            database.dispose()

    app = FastAPI(title="OpsLedger", version="0.1.0", lifespan=lifespan)
    app.state.session_factory = sessionmaker(database, expire_on_commit=False)
    app.state.policy_kb = policy_kb
    app.state.evaluation_clock = clock
    app.state.execution_service = ExecutionService(
        Runtime(
            factory=app.state.session_factory,
            kb=policy_kb,
            now=execution_clock,
        )
    )
    app.state.telemetry = Telemetry(settings)
    app.state.agent_service = AgentService(
        app.state.execution_service,
        settings,
        app.state.telemetry,
        agent_model_factory,
        agent_evaluation_variant,
    )

    @app.exception_handler(ExecutionError)
    async def execution_error(_request, error: ExecutionError):
        return JSONResponse(
            status_code=error.status_code,
            content={"detail": {"code": error.code, "message": str(error)}},
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Accept", "Content-Type", "Authorization", "X-Human-Approval-Token"],
    )

    @app.middleware("http")
    async def private_response_headers(request, call_next):
        response = await call_next(request)
        if request.url.path == "/health" or request.url.path.startswith(("/health/", "/api/")):
            response.headers["Cache-Control"] = "no-store"
            response.headers["CDN-Cache-Control"] = "no-store"
            response.headers["Vercel-CDN-Cache-Control"] = "no-store"
            response.headers["X-OpsLedger-Revision"] = runtime_metadata()["revision"]
        if request.url.path == "/health":
            record_resource_sample()
        return response

    app.include_router(router)
    app.include_router(policies_router)
    app.include_router(tools_router)
    app.include_router(execution_router)
    app.include_router(agent_router)
    app.include_router(ui_router)
    return app


configure_runtime()
app = create_app()

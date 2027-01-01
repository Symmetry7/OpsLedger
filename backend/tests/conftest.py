"""Every test uses real Alembic migrations and an isolated database."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.db import make_engine
from app.execution.runtime import Runtime
from app.main import create_app
from app.policies.service import PolicyKnowledgeBase
from app.seed import seed_database

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def explicit_offline_retrieval_double(monkeypatch, request):
    """Business tests keep their original evidence assertions without remote IO.

    Availability and genuine PostgreSQL integration tests explicitly opt out.
    """
    if request.node.get_closest_marker("real_retrieval"):
        return
    from tests.offline_retrieval import OfflineRetrieval

    original = PolicyKnowledgeBase.__init__

    def initialize(kb, *args, **kwargs):
        original(kb, *args, **kwargs)
        kb.retrieval = OfflineRetrieval(kb.chunks)

    monkeypatch.setattr(PolicyKnowledgeBase, "__init__", initialize)


def migration_config(url: str) -> Config:
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["database_url"] = url
    return config


@pytest.fixture
def database_url(tmp_path):
    configured = os.getenv("TEST_DATABASE_URL")
    if not configured:
        yield f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
        return
    url = make_url(configured)
    if url.drivername != "postgresql+psycopg":
        raise ValueError("TEST_DATABASE_URL must use postgresql+psycopg")
    if not (url.database or "").endswith("_test"):
        raise ValueError("TEST_DATABASE_URL must name an isolated *_test database")
    # Only this randomly named schema is created/dropped; no existing tables are touched.
    schema = f"test_{uuid4().hex}"
    admin = create_engine(url)
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    try:
        yield url.update_query_dict({"options": f"-csearch_path={schema},public"}).render_as_string(
            hide_password=False
        )
    finally:
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


@pytest.fixture
def engine(database_url):
    command.upgrade(migration_config(database_url), "head")
    database = make_engine(database_url)
    yield database
    database.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as db, db.begin():
        seed_database(db)
    with Session(engine) as db:
        yield db


@pytest.fixture
def client(engine, session):
    app = create_app(Settings(_env_file=None), engine)
    with TestClient(app) as test_client:
        yield test_client


class FakeTime:
    def __init__(self):
        self.wall = datetime(2026, 12, 30, 10, tzinfo=UTC)
        self.elapsed = 0.0
        self.sleeps = []

    def now(self):
        return self.wall

    def monotonic(self):
        return self.elapsed

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.advance(seconds)

    def advance(self, seconds):
        self.elapsed += seconds
        self.wall += timedelta(seconds=seconds)


@pytest.fixture
def runtime(engine, session):
    time = FakeTime()
    return Runtime(
        sessionmaker(engine, expire_on_commit=False),
        PolicyKnowledgeBase(),
        now=time.now,
        monotonic=time.monotonic,
        sleeper=time.sleep,
    )

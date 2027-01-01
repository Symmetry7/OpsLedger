"""Explicit derived-policy indexing release step. Never migrates or seeds business data."""

import argparse
import json

from sqlalchemy.engine import make_url

from app.config import Settings
from app.db import make_engine
from app.policies.embedding import local_model
from app.policies.postgres import synchronize
from app.policies.service import PolicyKnowledgeBase


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--approved-production",
        action="store_true",
        help="Use only after explicit approval of the reviewed production release",
    )
    args = parser.parse_args()
    engine = None
    try:
        settings = Settings()
        url = make_url(settings.migration_database_url)
        if url.get_backend_name() != "postgresql":
            raise ValueError("PostgreSQL required")
        if not (url.database or "").endswith("_test") and not args.approved_production:
            print(json.dumps({"status": "blocked", "reason": "production_approval_required"}))
            return 2
        engine = make_engine(settings.migration_database_url)
        kb = PolicyKnowledgeBase()
        result = synchronize(engine, kb.chunks, local_model(settings.embedding_model_dir))
        print(json.dumps({"status": "synchronized", **result}))
        return 0
    except Exception as error:
        # Driver/provider errors can embed secrets. Never print their message/URL.
        print(json.dumps({"status": "blocked", "error_type": type(error).__name__}))
        return 2
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())

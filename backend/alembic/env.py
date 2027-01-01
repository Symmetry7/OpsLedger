from alembic import context

from app import models  # noqa: F401 - register every table with Base.metadata
from app.agent import models as agent_models  # noqa: F401
from app.config import Settings
from app.db import Base, make_engine
from app.execution import models as execution_models  # noqa: F401
from app.policies import models as policy_models  # noqa: F401

target_metadata = Base.metadata
url = context.config.attributes.get("database_url") or Settings().migration_database_url

if context.is_offline_mode():
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection, target_metadata=target_metadata, compare_type=True
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()

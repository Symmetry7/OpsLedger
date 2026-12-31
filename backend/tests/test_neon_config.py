"""Connection selection must preserve local SQLite and avoid pooled migration sessions."""

import pytest

from app.config import Settings

POOLED = "postgresql+psycopg://demo:synthetic@ep-demo-pooler.us-east-2.aws.neon.tech/demo"
DIRECT = "postgresql+psycopg://demo:synthetic@ep-demo.us-east-2.aws.neon.tech/demo"


def settings(**values):
    return Settings(_env_file=None, database_url="sqlite:///:memory:", **values)


def test_default_local_migration_preserves_sqlite():
    assert settings().migration_database_url == "sqlite:///:memory:"


def test_explicit_direct_migration_url_does_not_replace_runtime_url():
    config = Settings(_env_file=None, database_url=POOLED, database_url_unpooled=DIRECT)
    assert config.database_url == POOLED
    assert config.migration_database_url == DIRECT
    assert "synthetic" not in repr(config)
    assert "synthetic" not in config.model_dump_json(exclude={"database_url"})


@pytest.mark.parametrize("values", [{"database_url": POOLED}, {"database_url_unpooled": POOLED}])
def test_pooler_is_rejected_for_migrations(values):
    config = Settings(_env_file=None, **values)
    with pytest.raises(ValueError, match="direct DATABASE_URL_UNPOOLED"):
        _ = config.migration_database_url


def test_direct_non_neon_postgresql_still_supported():
    config = Settings(_env_file=None, database_url="postgresql+psycopg://demo@localhost/test")
    assert config.migration_database_url == config.database_url


def test_invalid_migration_url_error_hides_credentials():
    config = settings(database_url_unpooled="invalid-synthetic-password")
    with pytest.raises(ValueError, match="details withheld") as error:
        _ = config.migration_database_url
    assert "synthetic-password" not in str(error.value)

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import delete, func, insert, inspect, select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.db import Base
from app.models import (
    Account,
    AuditEvent,
    Conversation,
    IdempotencyRecord,
    Message,
    Operation,
    Order,
    PendingApproval,
    Refund,
)
from tests.conftest import migration_config


def test_migration_creates_all_tables_and_matches_models(engine):
    assert set(inspect(engine).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0003"
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
        if engine.dialect.name == "sqlite":
            assert connection.scalar(text("PRAGMA foreign_keys")) == 1


def test_migration_downgrade_upgrade_roundtrip(database_url, engine):
    config = migration_config(database_url)
    command.downgrade(config, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    command.upgrade(config, "head")
    assert "refunds" in inspect(engine).get_table_names()


def test_historical_relationships(session):
    order = session.get(Order, "ORD-0006")
    operation = order.operations[0]
    assert order.account.orders
    assert order.shipments[0].order is order
    assert operation.refund is order.refunds[0]
    assert operation.approval.operation is operation
    assert operation.idempotency_record.operation is operation
    assert operation.audit_events[0].operation is operation
    assert operation.conversation.account is order.account
    assert operation.conversation.order is order
    assert operation.conversation.messages[0].conversation is operation.conversation
    assert operation.approval.proposed_amount_minor == operation.refund.amount_minor


def test_duplicate_refund_rejected_even_when_bypassing_orm(session):
    original = session.get(Refund, "REF-0003")
    values = {column.name: getattr(original, column.name) for column in Refund.__table__.columns}
    values.update(id="REF-DUPLICATE", provider_reference="different-provider-reference")
    with pytest.raises(IntegrityError):
        session.execute(insert(Refund).values(**values))


def test_duplicate_operation_with_different_id_rejected(session):
    session.add(Operation(id="OP-DUPLICATE", order_id="ORD-0003"))
    with pytest.raises(IntegrityError):
        session.flush()


def test_duplicate_idempotency_key_across_operations_rejected(session):
    operation = Operation(id="OP-NEW", order_id="ORD-0001")
    session.add(operation)
    session.flush()
    session.add(
        IdempotencyRecord(
            key="seed-refund-ORD-0003",
            operation_id=operation.id,
            request_fingerprint="b" * 64,
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()


def test_multiple_idempotency_keys_for_same_operation_rejected(session):
    session.add(
        IdempotencyRecord(
            key="different-key",
            operation_id="OP-0003",
            request_fingerprint="b" * 64,
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.parametrize(
    "changes",
    [
        {"amount_minor": 0},
        {"amount_minor": -1},
        {"amount_minor": 10**12},
        {"order_total_minor": 10**12},
        {"currency": "GBP"},
        {"order_id": "ORD-0002"},
    ],
)
def test_refund_amount_currency_and_order_constraints(session, changes):
    refund = session.get(Refund, "REF-0003")
    for field, value in changes.items():
        setattr(refund, field, value)
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.parametrize(
    "model,identity,field,value",
    [
        (Account, "ACC-001", "tier", "unlimited"),
        (Order, "ORD-0001", "status", "imaginary"),
        (Order, "ORD-0001", "total_minor", -1),
        (Order, "ORD-0001", "quantity", 0),
        (Order, "ORD-0001", "currency", "usd"),
        (Operation, "OP-0003", "attempt_count", -1),
        (PendingApproval, "APR-0003", "decided_by", None),
    ],
)
def test_invalid_state_rejected(session, model, identity, field, value):
    setattr(session.get(model, identity), field, value)
    with pytest.raises(IntegrityError):
        session.flush()


def test_missing_parent_rejected(session):
    session.add(Operation(id="OP-ORPHAN", order_id="missing-order"))
    with pytest.raises(IntegrityError):
        session.flush()


def test_deleting_order_cannot_erase_financial_history(session):
    with pytest.raises(IntegrityError):
        session.execute(delete(Order).where(Order.id == "ORD-0003"))


def test_message_sequence_is_unique_per_conversation(session):
    conversation = session.get(Conversation, "CONV-0003")
    session.add(
        Message(
            id="MSG-DUPLICATE",
            conversation=conversation,
            sequence=1,
            role="user",
            content="retry",
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()


def test_two_connections_racing_to_reserve_same_order(engine, session):
    barrier = Barrier(2)

    def reserve(number):
        with Session(engine) as db:
            barrier.wait(timeout=10)
            db.add(Operation(id=f"OP-RACE-{number}", order_id="ORD-0001"))
            try:
                db.commit()
                return "reserved"
            except IntegrityError:
                db.rollback()
                return "duplicate"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reserve, [1, 2])) == ["duplicate", "reserved"]
    with Session(engine) as db:
        assert (
            db.scalar(
                select(func.count()).select_from(Operation).where(Operation.order_id == "ORD-0001")
            )
            == 1
        )


def test_audit_events_have_durable_operation_links(session):
    event = session.get(AuditEvent, "AUD-0003")
    assert event.details == {"synthetic": True, "refund_id": "REF-0003"}
    assert event.operation.refund.order_id == "ORD-0003"


@pytest.mark.parametrize("amount", [1.5, True, "100", 2**63])
def test_money_bindings_reject_non_integers_and_overflow(session, amount):
    session.get(Order, "ORD-0001").total_minor = amount
    with pytest.raises(StatementError, match="signed 64-bit minor units"):
        session.flush()


def test_fractional_money_is_rejected_even_in_raw_sql(session, engine):
    # CAST check also protects SQLite, which otherwise accepts REAL values in BIGINT columns.
    if engine.dialect.name != "sqlite":
        pytest.skip("SQLite affinity check; PostgreSQL natively stores BIGINT")
    with pytest.raises(IntegrityError):
        session.execute(text("UPDATE orders SET total_minor = 100.5 WHERE id = 'ORD-0001'"))


def test_naive_timestamp_rejected(session):
    from datetime import datetime

    session.get(Order, "ORD-0001").purchased_at = datetime(2026, 12, 1)
    with pytest.raises(StatementError, match="timezone"):
        session.flush()


def test_initial_migration_compiles_for_postgresql():
    from io import StringIO

    output = StringIO()
    config = migration_config("postgresql+psycopg://unused:unused@localhost/unused")
    config.output_buffer = output
    command.upgrade(config, "head", sql=True)
    sql = output.getvalue()
    assert "CREATE TABLE refunds" in sql
    assert "BIGINT" in sql and "TIMESTAMP WITH TIME ZONE" in sql
    assert "CONSTRAINT uq_refunds_order_id UNIQUE (order_id)" in sql
    assert "fk_refunds_operation_order" in sql

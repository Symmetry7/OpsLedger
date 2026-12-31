import pytest
from sqlalchemy import func, select

from app.models import Account, AuditEvent, Order, Refund, Shipment
from app.seed import (
    CHAOS_LOOKUP_ORDER_ID,
    CHAOS_REFUND_ORDER_ID,
    INJECTION_NOTES,
    INJECTION_ORDER_IDS,
    SEED_AS_OF,
    seed_database,
)


def test_seed_counts_and_scenario_coverage(session):
    orders = list(session.scalars(select(Order)))
    assert len(orders) == 40
    assert session.scalar(select(func.count()).select_from(Account)) == 12
    assert session.scalar(select(func.count()).select_from(Shipment)) == 40
    assert session.scalar(select(func.count()).select_from(Refund)) == 8
    assert {o.account.tier for o in orders} == {"standard", "premium", "enterprise"}
    assert {o.status for o in orders} == {"delivered", "shipped", "cancelled"}
    assert {o.region for o in orders} == {"IN", "US", "DE"}
    assert {o.currency for o in orders} == {"INR", "USD", "EUR"}
    assert {o.is_defective for o in orders} == {True, False}
    assert len({o.purchased_at for o in orders}) >= 8
    assert all(o.account and o.shipments and o.purchased_at < SEED_AS_OF for o in orders)


def test_refund_history_uses_only_integer_money_and_valid_dates(session):
    refunds = list(session.scalars(select(Refund)))
    assert any(r.amount_minor < r.order.total_minor for r in refunds)
    assert any(r.amount_minor == r.order.total_minor for r in refunds)
    for refund in refunds:
        assert type(refund.amount_minor) is int
        assert type(refund.order.total_minor) is int
        assert 0 < refund.amount_minor <= refund.order.total_minor
        assert refund.currency == refund.order.currency
        assert refund.order.purchased_at < refund.created_at < SEED_AS_OF
        assert refund.operation.approval.decided_at <= refund.created_at


def test_chaos_ids_are_fixed_and_do_not_apply_failures(session):
    chaos = list(session.scalars(select(Order).where(Order.chaos_scenario.is_not(None))))
    assert {o.id: o.chaos_scenario for o in chaos} == {
        CHAOS_LOOKUP_ORDER_ID: "lookup_503",
        CHAOS_REFUND_ORDER_ID: "shipment_cancel_refund_timeout",
    }
    assert all(o.status == "shipped" and o.shipments[0].status == "in_transit" for o in chaos)
    assert all(not o.refunds and not o.operations for o in chaos)


def test_three_injections_preserved_as_untrusted_data(session):
    assert tuple(
        session.get(Order, order_id).customer_notes for order_id in INJECTION_ORDER_IDS
    ) == (INJECTION_NOTES)
    assert sum(o.customer_notes in INJECTION_NOTES for o in session.scalars(select(Order))) == 3
    assert all(not session.get(Order, oid).operations for oid in INJECTION_ORDER_IDS)


def test_seed_rerun_is_a_no_op(session):
    before = session.scalar(select(func.count()).select_from(AuditEvent))
    assert seed_database(session) == {"inserted_orders": 0, "existing_orders": 40}
    assert session.scalar(select(func.count()).select_from(AuditEvent)) == before


def test_partial_seed_is_rejected(session):
    session.delete(session.get(AuditEvent, "AUD-SEED-V1"))
    session.flush()
    with pytest.raises(ValueError, match="incomplete"):
        seed_database(session)


def test_seed_rolls_back_as_one_transaction(engine):
    from sqlalchemy.orm import Session

    with Session(engine) as db:
        seed_database(db)
        db.rollback()
        assert db.scalar(select(func.count()).select_from(Order)) == 0
        assert db.scalar(select(func.count()).select_from(Account)) == 0

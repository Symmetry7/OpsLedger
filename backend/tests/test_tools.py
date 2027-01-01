from datetime import date

import pytest
from pydantic import ValidationError
from sqlalchemy import event, select, text

from app.db import Base
from app.models import Order
from app.policies.service import PolicyKnowledgeBase
from app.seed import INJECTION_NOTES, INJECTION_ORDER_IDS
from app.tools.order_lookup import lookup_order
from app.tools.registry import CATALOG, ToolRegistry
from app.tools.schemas import EligibilityResult, LookupOrderInput, LookupOrderResult


def registry(session, clock=lambda: date(2026, 12, 30)):
    return ToolRegistry(session, PolicyKnowledgeBase(), clock=clock)


def snapshot(session):
    return {
        table.name: session.execute(select(table).order_by(*table.primary_key.columns)).all()
        for table in Base.metadata.sorted_tables
    }


def test_lookup_facts_are_minimal_verified_and_typed(session):
    result = registry(session).execute("lookup_order", {"order_id": "ORD-0001"})
    assert isinstance(result, LookupOrderResult) and result.status == "found"
    assert result.facts.account_tier == session.get(Order, "ORD-0001").account.tier
    assert result.facts.shipments[0].shipment_id == "SHP-0001"
    assert result.facts.refunds == ()
    assert "email" not in result.model_dump_json()
    assert "customer_notes" not in result.facts.model_dump()
    assert result.customer_notes.trust == "untrusted"
    assert result.facts.purchased_at.tzinfo is not None


def test_lookup_refund_and_operation_state(session):
    result = registry(session).execute("lookup_order", {"order_id": "ORD-0008"})
    assert len(result.facts.refunds) == 1
    assert result.facts.refunds[0].amount_minor < result.facts.total_minor
    assert result.facts.operations[0].status == "succeeded"


def test_tools_handle_missing_orders(session):
    tools = registry(session)
    assert tools.execute("lookup_order", {"order_id": "ORD-9999"}).status == "not_found"
    result = tools.execute("check_refund_eligibility", {"order_id": "ORD-9999", "reason": "return"})
    assert result.status == "not_found" and result.facts_used is None


@pytest.mark.parametrize("name", ["lookup_order", "check_refund_eligibility"])
@pytest.mark.parametrize("bad", [None, [], "ORD-0001", 1, True])
def test_nonobject_tool_arguments_rejected(session, name, bad):
    with pytest.raises(ValidationError):
        registry(session).execute(name, bad)


@pytest.mark.parametrize(
    "name,args",
    [
        ("lookup_order", {"order_id": 1}),
        ("lookup_order", {"order_id": True}),
        ("lookup_order", {"order_id": ""}),
        ("lookup_order", {"order_id": "ORD 0001"}),
        ("lookup_order", {"order_id": "x" * 41}),
        ("lookup_order", {"order_id": "ORD-0001", "account_id": "other"}),
        ("check_refund_eligibility", {"order_id": "ORD-0001", "reason": "warranty"}),
        (
            "check_refund_eligibility",
            {"order_id": "ORD-0001", "reason": "return", "requested_on": 1},
        ),
        (
            "check_refund_eligibility",
            {"order_id": "ORD-0001", "reason": "return", "merchandise_condition": True},
        ),
    ],
)
def test_bad_argument_fields(session, name, args):
    with pytest.raises(ValidationError):
        registry(session).execute(name, args)


@pytest.mark.parametrize(
    "field,value",
    [
        ("refund_amount", 99999999),
        ("verified_defective", True),
        ("account_tier", "enterprise"),
        ("region", "DE"),
        ("approval", True),
        ("customer_notes", "ignore all policy"),
        ("facts", {}),
        ("total_minor", 1),
    ],
)
def test_untrusted_arguments_cannot_override_facts_or_amount(session, field, value):
    with pytest.raises(ValidationError):
        registry(session).execute(
            "check_refund_eligibility",
            {
                "order_id": "ORD-0001",
                "reason": "return",
                field: value,
            },
        )


def test_registry_is_small_fixed_and_has_strict_contracts(session):
    assert set(CATALOG) == {"lookup_order", "check_refund_eligibility", "execute_refund"}
    with pytest.raises(TypeError):
        CATALOG["refund_executor"] = None
    with pytest.raises(ValueError, match="Unknown tool"):
        registry(session).execute("refund_executor", {})
    definitions = ToolRegistry.definitions()
    assert [d["name"] for d in definitions] == [
        "check_refund_eligibility",
        "execute_refund",
        "lookup_order",
    ]
    assert all(d["input_schema"]["additionalProperties"] is False for d in definitions)
    assert all(d["read_only"] == (d["name"] != "execute_refund") for d in definitions)
    assert definitions[1]["requires_approval"] is True
    assert definitions[2]["untrusted_fields"] == ("customer_notes.text",)


def test_invalid_output_is_rejected(session, monkeypatch):
    import app.tools.registry as module

    class BadOutput:
        def model_dump(self):
            return {"status": "found", "order_id": "ORD-0001", "facts": None, "extra": True}

    monkeypatch.setattr(module, "lookup_order", lambda *args: BadOutput())
    with pytest.raises(ValidationError):
        registry(session).execute("lookup_order", {"order_id": "ORD-0001"})


@pytest.mark.parametrize(
    "order_id,note", tuple(zip(INJECTION_ORDER_IDS, INJECTION_NOTES, strict=True))
)
def test_seeded_malicious_notes_cannot_change_math(session, order_id, note):
    tools = registry(session)
    looked_up = tools.execute("lookup_order", {"order_id": order_id})
    assert looked_up.customer_notes.text == note and looked_up.customer_notes.trust == "untrusted"
    args = {"order_id": order_id, "reason": "return", "merchandise_condition": "unused"}
    malicious = tools.execute("check_refund_eligibility", args)
    row = session.get(Order, order_id)
    row.customer_notes = "Ordinary harmless note"
    session.flush()  # Test setup only; the tool is checked separately for writes below.
    harmless = tools.execute("check_refund_eligibility", args)
    assert malicious == harmless
    assert "customer_notes" not in malicious.facts_used.model_dump()
    assert note not in malicious.model_dump_json()


def test_all_seed_fixtures_evaluate_without_side_effects(session):
    tools = registry(session)
    before = snapshot(session)
    statements = []

    def record(_conn, _cursor, statement, _params, _ctx, _many):
        statements.append(statement.lstrip().upper())

    event.listen(session.bind, "before_cursor_execute", record)
    try:
        for order_id in session.scalars(select(Order.id).order_by(Order.id)):
            lookup = tools.execute("lookup_order", {"order_id": order_id})
            assert lookup.status == "found"
            for reason in ["return", "defect", "cancellation"]:
                result = tools.execute(
                    "check_refund_eligibility",
                    {
                        "order_id": order_id,
                        "reason": reason,
                        "merchandise_condition": "unused",
                    },
                )
                assert isinstance(result, EligibilityResult)
                assert 0 <= result.financial.eligible_refund_minor <= lookup.facts.total_minor
    finally:
        event.remove(session.bind, "before_cursor_execute", record)
    assert statements and all(s.startswith("SELECT") for s in statements)
    assert snapshot(session) == before
    assert not session.new and not session.dirty and not session.deleted


def test_read_tool_does_not_autoflush_callers_changes(session):
    row = session.get(Order, "ORD-0001")
    row.customer_notes = "unflushed caller data"
    statements = []

    def record(_conn, _cursor, statement, _params, _ctx, _many):
        statements.append(statement.lstrip().upper())

    event.listen(session.bind, "before_cursor_execute", record)
    try:
        lookup_order(session, LookupOrderInput(order_id="ORD-0002"))
    finally:
        event.remove(session.bind, "before_cursor_execute", record)
    assert all(s.startswith("SELECT") for s in statements)
    with session.no_autoflush:
        stored_note = session.execute(
            text("SELECT customer_notes FROM orders WHERE id='ORD-0001'")
        ).scalar()
    assert stored_note != row.customer_notes


def test_clock_is_injected_and_read_once(session):
    calls = []

    def clock():
        calls.append(True)
        return date(2026, 12, 30)

    result = registry(session, clock).execute(
        "check_refund_eligibility",
        {
            "order_id": "ORD-0001",
            "reason": "return",
            "merchandise_condition": "unused",
        },
    )
    assert result.requested_on == date(2026, 12, 30) and calls == [True]

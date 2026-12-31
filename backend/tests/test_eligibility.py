from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.policies.service import PolicyKnowledgeBase
from app.policies.types import PolicyContext
from app.tools.eligibility import evaluate_eligibility
from app.tools.schemas import (
    EligibilityInput,
    FinancialBreakdown,
    OperationFacts,
    OrderFacts,
    RefundFacts,
    ShipmentFacts,
)


@pytest.fixture(scope="module")
def kb():
    return PolicyKnowledgeBase()


def make_facts(
    *,
    age=15,
    requested=date(2026, 12, 30),
    tier="standard",
    region="US",
    defective=False,
    total=8999,
    status="delivered",
):
    purchased = datetime.combine(requested - timedelta(days=age), datetime.min.time(), UTC)
    return OrderFacts(
        order_id="TEST-ORDER",
        account_id="TEST-ACCOUNT",
        account_tier=tier,
        region=region,
        status=status,
        purchased_at=purchased,
        total_minor=total,
        currency="USD",
        verified_defective=defective,
        shipments=(
            ShipmentFacts(
                shipment_id="TEST-SHIPMENT",
                status="delivered",
                shipped_at=purchased + timedelta(hours=1),
                delivered_at=purchased + timedelta(hours=2),
                cancelled_at=None,
            ),
        ),
        refunds=(),
        operations=(),
    )


def evaluate(kb, facts, *, requested=date(2026, 12, 30), reason="return", condition="unused"):
    return evaluate_eligibility(
        EligibilityInput(
            order_id=facts.order_id,
            reason=reason,
            requested_on=requested,
            merchandise_condition=condition,
        ),
        facts,
        kb,
        today=date(2027, 3, 1),
    )


@pytest.mark.parametrize(
    "tier,region,age,status,rate,net,window_ref",
    [
        ("standard", "US", 0, "eligible", 0, 8999, "POL-REFUND@1.0#RET-01"),
        ("standard", "US", 14, "eligible", 0, 8999, "POL-REFUND@1.0#RET-01"),
        ("standard", "US", 15, "eligible", 500, 8549, "POL-REFUND@1.0#RET-01"),
        ("standard", "US", 30, "eligible", 1000, 8099, "POL-REFUND@1.0#RET-01"),
        ("standard", "US", 31, "ineligible", None, 0, "POL-REFUND@1.0#RET-01"),
        ("premium", "US", 45, "eligible", 1000, 8099, "POL-TIER@1.0#TIER-01"),
        ("premium", "US", 46, "ineligible", None, 0, "POL-TIER@1.0#TIER-01"),
        ("enterprise", "US", 60, "eligible", 0, 8999, "POL-TIER@1.0#TIER-02"),
        ("enterprise", "US", 61, "ineligible", None, 0, "POL-TIER@1.0#TIER-02"),
        ("standard", "DE", 45, "eligible", 1000, 8099, "POL-REGION@1.0#REG-01"),
        ("standard", "DE", 46, "ineligible", None, 0, "POL-REGION@1.0#REG-01"),
        ("enterprise", "DE", 60, "eligible", 0, 8999, "POL-TIER@1.0#TIER-02"),
    ],
)
def test_windows_and_exact_money(kb, tier, region, age, status, rate, net, window_ref):
    result = evaluate(kb, make_facts(tier=tier, region=region, age=age))
    assert result.status == status
    assert result.financial.restocking_rate_bps == rate
    assert result.financial.eligible_refund_minor == net
    if rate is not None:
        assert result.financial.restocking_fee_minor == 8999 - net
    assert window_ref in {c.citation for c in result.citations}


@pytest.mark.parametrize("tier", ["premium", "enterprise"])
@pytest.mark.parametrize(
    "requested,expected", [(date(2026, 10, 31), "ineligible"), (date(2026, 11, 1), "eligible")]
)
def test_tier_effective_boundary(kb, tier, requested, expected):
    result = evaluate(kb, make_facts(tier=tier, age=31, requested=requested), requested=requested)
    assert result.status == expected
    assert all(c.effective_date <= requested for c in result.citations)


@pytest.mark.parametrize(
    "requested,expected", [(date(2026, 10, 31), "ineligible"), (date(2026, 11, 1), "eligible")]
)
def test_region_effective_boundary(kb, requested, expected):
    assert (
        evaluate(
            kb,
            make_facts(region="DE", age=31, requested=requested),
            requested=requested,
        ).status
        == expected
    )


@pytest.mark.parametrize(
    "purchase,requested,tier,region,expected_rate,expected_net,fee_ref",
    [
        ("2026-11-29", "2026-12-14", "standard", "US", 1000, 8099, "POL-REFUND@1.0#RET-02"),
        ("2026-11-30", "2026-12-15", "standard", "US", 1000, 8099, "POL-REFUND@1.0#RET-02"),
        ("2026-12-14", "2026-12-30", "standard", "US", 1000, 8099, "POL-REFUND@1.0#RET-02"),
        ("2026-12-15", "2026-12-29", "standard", "US", 0, 8999, "POL-REFUND@1.0#RET-03"),
        ("2026-12-15", "2026-12-30", "standard", "US", 500, 8549, "POL-ADDENDUM@1.0#ADD-01"),
        ("2026-12-15", "2027-01-14", "premium", "IN", 500, 8549, "POL-ADDENDUM@1.0#ADD-01"),
        ("2026-12-15", "2027-01-15", "premium", "US", 1000, 8099, "POL-REFUND@1.0#RET-02"),
        ("2026-12-15", "2026-12-30", "standard", "DE", 1000, 8099, "POL-REFUND@1.0#RET-02"),
        ("2026-12-15", "2026-12-30", "enterprise", "US", 0, 8999, "POL-TIER@1.0#TIER-03"),
    ],
)
def test_addendum_exact_scope(
    kb, purchase, requested, tier, region, expected_rate, expected_net, fee_ref
):
    day = date.fromisoformat(requested)
    facts = make_facts(
        requested=day,
        age=(day - date.fromisoformat(purchase)).days,
        tier=tier,
        region=region,
    )
    result = evaluate(kb, facts, requested=day)
    assert result.status == "eligible"
    assert result.financial.restocking_rate_bps == expected_rate
    assert result.financial.eligible_refund_minor == expected_net
    fee = next(d for d in result.applied_rules if d.key == "restocking_fee_bps")
    assert fee.citations == (fee_ref,)
    if fee_ref.startswith("POL-ADDENDUM"):
        assert fee.superseded_citations == ("POL-REFUND@1.0#RET-02",)
        assert any(d.key == "return_window_days" for d in result.applied_rules)


@pytest.mark.parametrize("tier", ["standard", "premium", "enterprise"])
@pytest.mark.parametrize(
    "region,age,expected",
    [
        ("US", 30, "eligible"),
        ("US", 31, "ineligible"),
        ("DE", 45, "eligible"),
        ("DE", 46, "ineligible"),
    ],
)
def test_verified_defects_do_not_inherit_ordinary_tier_windows(kb, tier, region, age, expected):
    result = evaluate(
        kb, make_facts(tier=tier, region=region, age=age, defective=True), condition="used"
    )
    assert result.status == expected
    if expected == "eligible":
        assert result.financial.eligible_refund_minor == 8999
        assert result.financial.restocking_rate_bps == 0
        assert result.reason_codes == ("ELIGIBLE_VERIFIED_DEFECT",)
    else:
        assert result.reason_codes == ("OUTSIDE_DEFECT_WINDOW",)
        assert result.next_action == "warranty_review"


@pytest.mark.parametrize("age,next_action", [(365, "warranty_review"), (366, "no_refund")])
def test_warranty_never_becomes_cash_window(kb, age, next_action):
    result = evaluate(
        kb,
        make_facts(age=age, defective=True, requested=date(2027, 2, 1)),
        requested=date(2027, 2, 1),
    )
    assert result.status == "ineligible"
    assert result.financial.eligible_refund_minor == 0
    assert result.next_action == next_action
    assert "POL-WARRANTY@1.0#WAR-02" in {c.citation for c in result.citations}


def test_unverified_defect_claim_cannot_waive_fee(kb):
    result = evaluate(kb, make_facts(), reason="defect")
    assert result.status == "insufficient_evidence"
    assert result.reason_codes == ("DEFECT_VERIFICATION_REQUIRED",)
    assert result.financial.eligible_refund_minor == 0
    assert "staff_verified_defect" in result.missing_evidence


@pytest.mark.parametrize(
    "condition,status,code",
    [
        ("unknown", "insufficient_evidence", "MERCHANDISE_CONDITION_REQUIRED"),
        ("used", "ineligible", "MERCHANDISE_USED"),
        ("unused", "eligible", "ELIGIBLE_RETURN"),
    ],
)
def test_reported_condition_is_provisional(kb, condition, status, code):
    result = evaluate(kb, make_facts(), condition=condition)
    assert result.status == status and result.reason_codes == (code,)
    if status == "eligible":
        assert "Staff must verify" in result.conditions[1]


@pytest.mark.parametrize(
    "status,reason,expected",
    [
        ("shipped", "return", "ORDER_NOT_DELIVERED"),
        ("shipped", "defect", "ORDER_NOT_DELIVERED"),
        ("shipped", "cancellation", "CANCELLATION_UNAVAILABLE"),
        ("delivered", "cancellation", "CANCELLATION_UNAVAILABLE"),
        ("cancelled", "cancellation", "CANCELLED_SETTLEMENT_REVIEW"),
        ("cancelled", "return", "CANCELLED_SETTLEMENT_REVIEW"),
    ],
)
def test_status_and_cancellation(kb, status, reason, expected):
    result = evaluate(kb, make_facts(status=status), reason=reason)
    assert result.reason_codes == (expected,)
    assert result.status != "eligible"
    if status == "cancelled":
        assert next(d.value for d in result.applied_rules if d.key == "restocking_fee_bps") == 0


@pytest.mark.parametrize("amount", [100, 8999])
def test_any_prior_refund_blocks_more_money_even_for_historical_request(kb, amount):
    facts = make_facts().model_copy(
        update={
            "refunds": (
                RefundFacts(
                    refund_id="REF-TEST",
                    amount_minor=amount,
                    currency="USD",
                    created_at=datetime(2027, 1, 1, tzinfo=UTC),
                ),
            )
        }
    )
    result = evaluate(kb, facts)
    assert result.status == "ineligible" and result.reason_codes == ("ALREADY_REFUNDED",)
    assert result.financial.eligible_refund_minor == 0


@pytest.mark.parametrize(
    "status", ["pending_approval", "running", "failed", "escalated", "succeeded"]
)
def test_existing_operation_requires_reconciliation(kb, status):
    facts = make_facts().model_copy(
        update={"operations": (OperationFacts(operation_id="OP-TEST", status=status),)}
    )
    assert evaluate(kb, facts).reason_codes == ("EXISTING_OPERATION",)


@pytest.mark.parametrize(
    "change",
    [
        {"status": "in_transit"},
        {"delivered_at": None},
        {"shipped_at": None},
        {"delivered_at": datetime(2026, 12, 31, tzinfo=UTC)},
        {"shipped_at": datetime(2026, 12, 14, tzinfo=UTC)},
        {"cancelled_at": datetime(2026, 12, 20, tzinfo=UTC)},
    ],
)
def test_inconsistent_delivery_evidence_fails_closed(kb, change):
    facts = make_facts()
    facts = facts.model_copy(update={"shipments": (facts.shipments[0].model_copy(update=change),)})
    assert evaluate(kb, facts).reason_codes == ("SHIPMENT_EVIDENCE_MISSING",)


def test_missing_and_mixed_shipments(kb):
    facts = make_facts()
    for shipments in [
        (),
        (facts.shipments[0], facts.shipments[0].model_copy(update={"status": "in_transit"})),
    ]:
        assert (
            evaluate(kb, facts.model_copy(update={"shipments": shipments})).status
            == "insufficient_evidence"
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("region", "GB"),
        ("account_tier", "vip"),
        ("status", "pending"),
        ("currency", "GBP"),
    ],
)
def test_unsupported_database_facts(kb, field, value):
    assert evaluate(kb, make_facts().model_copy(update={field: value})).reason_codes == (
        "UNSUPPORTED_FACTS",
    )


@pytest.mark.parametrize(
    "amount,age,net,fee",
    [
        (8999, 16, 8099, 900),
        (101, 16, 90, 11),
        (2, 16, 1, 1),
        (19, 15, 18, 1),
        (999, 15, 949, 50),
        (9007199254740993, 16, 8106479329266893, 900719925474100),
    ],
)
def test_integer_rounding_explicit_expected_values(kb, amount, age, net, fee):
    result = evaluate(kb, make_facts(age=age, total=amount))
    assert result.financial.eligible_refund_minor == net
    assert result.financial.restocking_fee_minor == fee
    assert type(result.financial.eligible_refund_minor) is int


def test_zero_rounded_refund_is_rejected(kb):
    assert evaluate(kb, make_facts(age=16, total=1)).reason_codes == ("ZERO_NET_REFUND",)


@pytest.mark.parametrize("bad", [True, 100.0, "100", -1, 2**63])
def test_money_facts_are_strict(kb, bad):
    with pytest.raises(ValidationError):
        OrderFacts.model_validate({**make_facts().model_dump(), "total_minor": bad})


def test_output_financial_invariants():
    with pytest.raises(ValidationError):
        FinancialBreakdown(original_amount_minor=100, currency="USD", eligible_refund_minor=101)
    with pytest.raises(ValidationError):
        FinancialBreakdown(
            original_amount_minor=100,
            currency="USD",
            restocking_rate_bps=1000,
            restocking_fee_minor=9,
            eligible_refund_minor=90,
        )


def test_utc_purchase_day_not_delivery_or_local_date(kb):
    facts = make_facts(age=30)
    # Nov 30 23:30 at UTC-05 is Dec 1 UTC. Its age on Dec 31 is 30, not 31.
    purchased = datetime(2026, 11, 30, 23, 30, tzinfo=timezone(timedelta(hours=-5)))
    facts = facts.model_copy(
        update={
            "purchased_at": purchased,
            "shipments": (
                facts.shipments[0].model_copy(
                    update={
                        "shipped_at": datetime(2026, 12, 2, tzinfo=UTC),
                        "delivered_at": datetime(2026, 12, 20, tzinfo=UTC),
                    }
                ),
            ),
        }
    )
    result = evaluate(kb, facts, requested=date(2026, 12, 31))
    assert result.status == "eligible" and "age 30 days" in result.summary
    assert evaluate(kb, facts, requested=date(2027, 1, 1)).reason_codes == (
        "OUTSIDE_RETURN_WINDOW",
    )


@pytest.mark.parametrize("requested", [date(2026, 12, 14), date(2027, 3, 2)])
def test_invalid_request_date(kb, requested):
    assert evaluate(kb, make_facts(), requested=requested).reason_codes == ("INVALID_REQUEST_DATE",)


def test_missing_order_and_fact_identity(kb):
    request = EligibilityInput(order_id="missing", reason="return")
    assert evaluate_eligibility(request, None, kb, today=date(2026, 12, 30)).status == "not_found"
    with pytest.raises(ValueError, match="belong"):
        evaluate_eligibility(request, make_facts(), kb, today=date(2026, 12, 30))


def test_exact_citations_and_resolver_is_single_source(kb):
    facts = make_facts()
    result = evaluate(kb, facts)
    actual = {c.citation: c for c in kb.chunks}
    assert all(c == actual[c.citation] for c in result.citations)
    context = PolicyContext(
        as_of=date(2026, 12, 30),
        purchased_on=date(2026, 12, 15),
        tier="standard",
        region="US",
        status="delivered",
        defective=False,
    )
    assert all(d == kb.resolver.resolve(d.key, context) for d in result.applied_rules)
    assert {d.key for d in result.applied_rules} == {
        "refund_once",
        "approval_required",
        "return_window_days",
        "restocking_fee_bps",
        "rounding_mode",
    }


def test_policy_absence_and_conflict_cannot_authorize(kb):
    from app.policies.precedence import PolicyResolver

    altered = PolicyKnowledgeBase()
    altered.resolver = PolicyResolver(())
    assert evaluate(altered, make_facts()).reason_codes == ("POLICY_UNRESOLVED",)
    fee = next(c for c in kb.chunks if c.citation == "POL-REFUND@1.0#RET-02")
    competing = fee.model_copy(
        update={
            "citation": "POL-REFUND@1.0#TEST-CONFLICT",
            "rule": fee.rule.model_copy(update={"value": 2000}),
        }
    )
    altered.chunks = (*kb.chunks, competing)
    altered.resolver = PolicyResolver(altered.chunks)
    assert evaluate(altered, make_facts(age=16)).reason_codes == ("POLICY_UNRESOLVED",)


def test_before_first_policy_effective_date_abstains(kb):
    day = date(2025, 12, 30)
    assert evaluate(kb, make_facts(requested=day), requested=day).reason_codes == (
        "POLICY_UNRESOLVED",
    )


@pytest.mark.parametrize(
    "requested,rate,net,fee_ref",
    [
        (date(2026, 10, 31), 1000, 8099, "POL-REFUND@1.0#RET-02"),
        (date(2026, 11, 1), 0, 8999, "POL-TIER@1.0#TIER-03"),
    ],
)
def test_enterprise_fee_effective_date(kb, requested, rate, net, fee_ref):
    result = evaluate(
        kb, make_facts(tier="enterprise", age=15, requested=requested), requested=requested
    )
    assert result.financial.restocking_rate_bps == rate
    assert result.financial.eligible_refund_minor == net
    assert next(d.citations for d in result.applied_rules if d.key == "restocking_fee_bps") == (
        fee_ref,
    )


def test_balanced_but_incorrect_rounding_is_rejected():
    with pytest.raises(ValidationError, match="rounding rule"):
        FinancialBreakdown(
            original_amount_minor=101,
            currency="USD",
            restocking_rate_bps=1000,
            restocking_fee_minor=10,
            eligible_refund_minor=91,
        )

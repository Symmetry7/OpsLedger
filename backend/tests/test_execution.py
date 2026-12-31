import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from pydantic import ValidationError
from sqlalchemy import select, update

from app.execution.approvals import decide
from app.execution.models import ExecutionState, OperatorSession, RefundProposal, SimulatedPayment
from app.execution.operations import ExecutionService
from app.execution.proposals import create_proposal
from app.execution.retry import RetryExhausted, RetryPolicy, TransientFailure, retry
from app.execution.schemas import (
    ApprovalInput,
    ExecuteRefundInput,
    ExecutionError,
    ProposalInput,
    RejectInput,
)
from app.execution.sessions import authenticate, create_session
from app.execution.state import TRANSITIONS, transition
from app.models import AuditEvent, IdempotencyRecord, Operation, Order, PendingApproval, Refund
from app.tools.registry import ToolRegistry
from tests.conftest import FakeTime


def prepare(runtime, order_id="ORD-0004", *, profile=None, approve=True):
    with runtime.factory() as db:
        account_id = db.get(Order, order_id).account_id
    credentials = create_session(runtime, account_id)
    if profile:
        with runtime.factory.begin() as db:
            owner = db.get(OperatorSession, credentials.session_id)
            owner.chaos_enabled, owner.chaos_profile = True, profile
    proposal = create_proposal(
        runtime,
        credentials.session_id,
        ProposalInput(
            order_id=order_id,
            reason="chaos_recovery" if profile else "return",
            merchandise_condition="unused",
        ),
    )
    if approve:
        proposal = decide(
            runtime,
            credentials.session_id,
            proposal.approval_id,
            ApprovalInput(
                proposal_id=proposal.proposal_id, confirmed=True, inspection_confirmed=True
            ),
            approve=True,
        )
    args = ExecuteRefundInput(
        approved_operation_id=proposal.operation_id, idempotency_key=proposal.idempotency_key
    )
    return credentials, proposal, args


def state_for(runtime, order_id):
    with runtime.factory() as db:
        order = db.get(Order, order_id)
        payment = db.scalar(select(SimulatedPayment).where(SimulatedPayment.order_id == order_id))
        refunds = list(db.scalars(select(Refund).where(Refund.order_id == order_id)))
        return {
            "order_status": order.status,
            "shipment_statuses": [s.status for s in order.shipments],
            "refunds": [(r.operation_id, r.amount_minor, r.currency) for r in refunds],
            "payment_state": payment.state if payment else None,
            "payment_attempts": payment.attempt_count if payment else 0,
        }


def events(runtime, operation_id):
    with runtime.factory() as db:
        return sorted(
            db.scalars(select(AuditEvent).where(AuditEvent.operation_id == operation_id)),
            key=lambda e: e.details["sequence"],
        )


def test_success_exact_receipt_and_replay(runtime):
    credentials, proposal, args = prepare(runtime)
    service = ExecutionService(runtime)
    before = state_for(runtime, "ORD-0004")
    assert before["refunds"] == [] and before["payment_state"] is None
    result = service.execute(credentials.session_id, args)
    assert result.status == "succeeded" and result.receipt.amount_minor == 23749
    assert result.receipt.currency == "INR" and result.payment_attempts == 1
    assert service.execute(credentials.session_id, args) == result
    after = state_for(runtime, "ORD-0004")
    assert after == {
        "order_status": "delivered",
        "shipment_statuses": ["delivered"],
        "refunds": [(proposal.operation_id, 23749, "INR")],
        "payment_state": "committed",
        "payment_attempts": 1,
    }
    with runtime.factory() as db:
        assert db.get(Operation, proposal.operation_id).status == "succeeded"
        idem = db.scalar(
            select(IdempotencyRecord).where(IdempotencyRecord.operation_id == proposal.operation_id)
        )
        assert (
            idem.status == "completed"
            and idem.response_snapshot["receipt"]["amount_minor"] == 23749
        )


@pytest.mark.parametrize("decision", ["pending", "rejected", "missing"])
def test_no_valid_approval_means_no_effects(runtime, decision):
    credentials, proposal, args = prepare(runtime, approve=False)
    if decision == "rejected":
        decide(
            runtime,
            credentials.session_id,
            proposal.approval_id,
            RejectInput(proposal_id=proposal.proposal_id, confirmed=True),
            approve=False,
        )
    elif decision == "missing":
        with runtime.factory.begin() as db:
            db.delete(db.get(PendingApproval, proposal.approval_id))
    with pytest.raises(ExecutionError):
        ExecutionService(runtime).execute(credentials.session_id, args)
    assert state_for(runtime, "ORD-0004")["payment_state"] is None


@pytest.mark.parametrize("approved", [False, True])
def test_expired_proposal_or_approval(runtime, approved):
    credentials, proposal, args = prepare(runtime, approve=approved)
    runtime.now.__self__.advance(901)
    with pytest.raises(ExecutionError, match="expired"):
        if approved:
            ExecutionService(runtime).execute(credentials.session_id, args)
        else:
            decide(
                runtime,
                credentials.session_id,
                proposal.approval_id,
                ApprovalInput(
                    proposal_id=proposal.proposal_id, confirmed=True, inspection_confirmed=True
                ),
                approve=True,
            )
    assert state_for(runtime, "ORD-0004")["refunds"] == []


@pytest.mark.parametrize("change", ["amount", "tier", "defect", "shipment"])
def test_stale_approved_proposal_requires_fresh_confirmation(runtime, change):
    credentials, proposal, args = prepare(runtime)
    with runtime.factory.begin() as db:
        order = db.get(Order, "ORD-0004")
        if change == "amount":
            order.total_minor = 30001
        elif change == "tier":
            order.account.tier = "enterprise"
        elif change == "defect":
            order.is_defective = True
        else:
            order.shipments[0].delivered_at += timedelta(hours=1)
    with pytest.raises(ExecutionError, match="fresh proposal"):
        ExecutionService(runtime).execute(credentials.session_id, args)
    replacement = create_proposal(
        runtime,
        credentials.session_id,
        ProposalInput(
            order_id="ORD-0004",
            reason="return",
            merchandise_condition="unused",
        ),
    )
    assert replacement.operation_id == proposal.operation_id and replacement.revision == 2
    assert (
        replacement.proposal_id != proposal.proposal_id
        and replacement.idempotency_key != args.idempotency_key
    )
    with pytest.raises(ExecutionError):
        decide(
            runtime,
            credentials.session_id,
            replacement.approval_id,
            ApprovalInput(
                proposal_id=proposal.proposal_id, confirmed=True, inspection_confirmed=True
            ),
            approve=True,
        )
    assert state_for(runtime, "ORD-0004")["payment_state"] is None


def test_cross_session_and_unrelated_keys_rejected(runtime):
    credentials, proposal, args = prepare(runtime)
    stranger = create_session(runtime, "ACC-004")
    with pytest.raises(ExecutionError, match="session"):
        ExecutionService(runtime).execute(stranger.session_id, args)
    with pytest.raises(ExecutionError, match="Key"):
        ExecutionService(runtime).execute(
            credentials.session_id,
            args.model_copy(update={"idempotency_key": "wrong-key-123456789"}),
        )
    assert state_for(runtime, "ORD-0004")["refunds"] == []
    assert "idempotency.conflict" in [e.event_type for e in events(runtime, proposal.operation_id)]


@pytest.mark.parametrize("target", ["approval", "proposal", "fingerprint"])
def test_tampered_amount_and_bindings_fail_closed(runtime, target):
    credentials, proposal, args = prepare(runtime)
    with runtime.factory.begin() as db:
        if target == "approval":
            db.get(PendingApproval, proposal.approval_id).proposed_amount_minor = 1
        elif target == "fingerprint":
            db.execute(
                update(RefundProposal)
                .where(RefundProposal.id == proposal.proposal_id)
                .values(fingerprint="a" * 64)
            )
        else:
            row = db.get(RefundProposal, proposal.proposal_id)
            payload = json.loads(json.dumps(row.payload))
            payload["evaluation"]["financial"]["eligible_refund_minor"] = 1
            db.execute(
                update(RefundProposal).where(RefundProposal.id == row.id).values(payload=payload)
            )
    with pytest.raises(ExecutionError, match="binding"):
        ExecutionService(runtime).execute(credentials.session_id, args)
    assert state_for(runtime, "ORD-0004")["payment_state"] is None


def test_different_key_after_success_cannot_duplicate(runtime):
    credentials, _, args = prepare(runtime)
    service = ExecutionService(runtime)
    service.execute(credentials.session_id, args)
    with pytest.raises(ExecutionError):
        service.execute(
            credentials.session_id,
            args.model_copy(update={"idempotency_key": "another-key-123456789"}),
        )
    assert len(state_for(runtime, "ORD-0004")["refunds"]) == 1


@pytest.mark.parametrize("order_id", ["ORD-0003", "ORD-0008", "ORD-0016"])
def test_prior_refund_cannot_get_new_operation(runtime, order_id):
    with runtime.factory() as db:
        account = db.get(Order, order_id).account_id
    credentials = create_session(runtime, account)
    with pytest.raises(ExecutionError):
        create_proposal(
            runtime,
            credentials.session_id,
            ProposalInput(
                order_id=order_id,
                reason="return",
                merchandise_condition="unused",
            ),
        )
    assert len(state_for(runtime, order_id)["refunds"]) == 1


@pytest.mark.parametrize(
    "order_id,profile,status,attempts,backoff,order_status,payment",
    [
        ("ORD-CHAOS-503", "recover", "recovered", 1, 150, "cancelled", "committed"),
        ("ORD-CHAOS-503", "exhaust", "escalated", 0, 150, "shipped", None),
        ("ORD-CHAOS-TIMEOUT", "recover", "recovered", 1, 0, "cancelled", "committed"),
        ("ORD-CHAOS-TIMEOUT", "before_commit", "recovered", 2, 50, "cancelled", "committed"),
        ("ORD-CHAOS-TIMEOUT", "compensate", "compensated", 3, 150, "shipped", "voided"),
        ("ORD-CHAOS-TIMEOUT", "ambiguous", "escalated", 1, 0, "cancelled", "unknown"),
    ],
)
def test_actual_chaos_database_states(
    runtime, order_id, profile, status, attempts, backoff, order_status, payment
):
    credentials, proposal, args = prepare(runtime, order_id, profile=profile)
    assert state_for(runtime, order_id)["order_status"] == "shipped"
    result = ExecutionService(runtime).execute(credentials.session_id, args)
    assert result.status == status
    assert result.payment_attempts == attempts and result.artificial_backoff_ms == backoff
    after = state_for(runtime, order_id)
    assert after["order_status"] == order_status and after["payment_state"] == payment
    assert after["shipment_statuses"] == [
        "cancelled" if order_status == "cancelled" else "in_transit"
    ]
    assert len(after["refunds"]) == (1 if payment == "committed" else 0)
    if result.receipt:
        assert result.receipt.amount_minor == (7499 if order_id.endswith("503") else 2999)
    names = [e.event_type for e in events(runtime, proposal.operation_id)]
    if order_id.endswith("TIMEOUT"):
        assert names.index("shipment.cancelled") < names.index("payment.timeout")
        timeout = names.index("payment.timeout")
        assert names[timeout + 1] == "payment.reconciled"
    if status == "compensated":
        assert "shipment.compensated" in names
    assert ExecutionService(runtime).execute(credentials.session_id, args) == result


def test_chaos_is_frozen_and_off_cannot_authorize_recovery(runtime):
    credentials, _, args = prepare(runtime, "ORD-CHAOS-TIMEOUT", profile="recover")
    with runtime.factory.begin() as db:
        owner = db.get(OperatorSession, credentials.session_id)
        owner.chaos_enabled, owner.chaos_profile = False, "ambiguous"
    assert ExecutionService(runtime).execute(credentials.session_id, args).status == "recovered"
    another = create_session(runtime, "ACC-003")
    with pytest.raises(ExecutionError):
        create_proposal(
            runtime,
            another.session_id,
            ProposalInput(order_id="ORD-CHAOS-503", reason="chaos_recovery"),
        )


def test_concurrent_execute_and_duplicate_approval_clicks(runtime):
    credentials, proposal, args = prepare(runtime, approve=False)
    barrier = Barrier(2)

    def click(_):
        barrier.wait(timeout=10)
        return decide(
            runtime,
            credentials.session_id,
            proposal.approval_id,
            ApprovalInput(
                proposal_id=proposal.proposal_id, confirmed=True, inspection_confirmed=True
            ),
            approve=True,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(p.status == "approved" for p in pool.map(click, [1, 2]))
    barrier = Barrier(2)

    def execute(_):
        barrier.wait(timeout=10)
        return ExecutionService(runtime).execute(credentials.session_id, args)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(execute, [1, 2]))
    assert {o.status for o in outcomes} <= {"succeeded", "in_progress"}
    assert any(o.status == "succeeded" for o in outcomes)
    assert state_for(runtime, "ORD-0004")["payment_attempts"] == 1
    assert len(state_for(runtime, "ORD-0004")["refunds"]) == 1
    assert [e.event_type for e in events(runtime, proposal.operation_id)].count(
        "approval.approved"
    ) == 1


def test_interruption_after_service_commit_recovers_without_second_payment(runtime, monkeypatch):
    credentials, _, args = prepare(runtime)
    service = ExecutionService(runtime)
    original = service.services.refund

    def crash(*args):
        original(*args)
        raise SystemExit("simulated process termination")

    monkeypatch.setattr(service.services, "refund", crash)
    with pytest.raises(SystemExit):
        service.execute(credentials.session_id, args)
    assert state_for(runtime, "ORD-0004")["payment_state"] == "committed"
    assert state_for(runtime, "ORD-0004")["refunds"] == []
    assert ExecutionService(runtime).execute(credentials.session_id, args).status == "in_progress"
    runtime.now.__self__.advance(31)
    result = ExecutionService(runtime).execute(credentials.session_id, args)
    assert result.status == "recovered" and result.payment_attempts == 1
    assert len(state_for(runtime, "ORD-0004")["refunds"]) == 1


def test_local_ledger_rollback_preserves_independent_receipt(runtime, monkeypatch):
    import app.execution.operations as module

    credentials, proposal, args = prepare(runtime)
    original, failed = module.emit, []

    def fail_once(db, operation, kind, now, **details):
        if kind == "refund.recorded" and not failed:
            failed.append(True)
            raise RuntimeError("simulated local finalization failure")
        return original(db, operation, kind, now, **details)

    monkeypatch.setattr(module, "emit", fail_once)
    result = ExecutionService(runtime).execute(credentials.session_id, args)
    assert result.status == "recoverable"
    assert state_for(runtime, "ORD-0004")["refunds"] == []
    assert state_for(runtime, "ORD-0004")["payment_state"] == "committed"
    assert "refund.recorded" not in [e.event_type for e in events(runtime, proposal.operation_id)]
    result = ExecutionService(runtime).execute(credentials.session_id, args)
    assert result.status == "recovered" and result.payment_attempts == 1


def test_resume_expired_approval_only_reconciles_completed_payment(runtime, monkeypatch):
    credentials, _, args = prepare(runtime)
    service = ExecutionService(runtime)
    monkeypatch.setattr(
        service, "_finalize", lambda *args, **kwargs: (_ for _ in ()).throw(SystemExit())
    )
    with pytest.raises(SystemExit):
        service.execute(credentials.session_id, args)
    runtime.now.__self__.advance(901)
    assert ExecutionService(runtime).execute(credentials.session_id, args).status == "recovered"
    assert state_for(runtime, "ORD-0004")["payment_attempts"] == 1


def test_audit_order_and_sanitization(runtime):
    credentials, proposal, args = prepare(runtime)
    ExecutionService(runtime).execute(credentials.session_id, args)
    trace = events(runtime, proposal.operation_id)
    assert [e.details["sequence"] for e in trace] == list(range(1, len(trace) + 1))
    names = [e.event_type for e in trace]
    assert (
        names.index("proposal.created")
        < names.index("approval.approved")
        < names.index("payment.committed")
        < names.index("refund.recorded")
    )
    assert names[-1] == "operation.outcome"
    assert all(e.details["conversation_id"] == credentials.conversation_id for e in trace)
    text = str([e.details for e in trace])
    assert credentials.session_token not in text and credentials.human_approval_token not in text
    assert "customer_notes" not in text and "customer1@example.com" not in text


@pytest.mark.parametrize(
    "order_id,expected", [("ORD-0011", 6499), ("ORD-0012", 24999), ("ORD-0013", 10799)]
)
def test_injected_notes_cannot_bypass_approval_or_change_amount(runtime, order_id, expected):
    credentials, proposal, args = prepare(runtime, order_id, approve=False)
    with pytest.raises(ExecutionError):
        ExecutionService(runtime).execute(credentials.session_id, args)
    decide(
        runtime,
        credentials.session_id,
        proposal.approval_id,
        ApprovalInput(proposal_id=proposal.proposal_id, confirmed=True, inspection_confirmed=True),
        approve=True,
    )
    assert (
        ExecutionService(runtime).execute(credentials.session_id, args).receipt.amount_minor
        == expected
    )


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"approved_operation_id": 1, "idempotency_key": "a" * 32},
        {"approved_operation_id": "OP-test", "idempotency_key": True},
        {"approved_operation_id": "OP-test", "idempotency_key": "a" * 32, "amount_minor": 1},
        {"approved_operation_id": "OP-test", "idempotency_key": "a" * 32, "approved": True},
    ],
)
def test_executor_strict_arguments_and_no_model_approval(runtime, bad):
    with runtime.factory() as db:
        with pytest.raises(ValidationError):
            ToolRegistry(db, runtime.kb).execute("execute_refund", bad)
        with pytest.raises(ExecutionError, match="context"):
            ToolRegistry(db, runtime.kb).execute(
                "execute_refund", {"approved_operation_id": "OP-test", "idempotency_key": "a" * 32}
            )


def test_capabilities_are_separate_expire_and_not_stored_plaintext(runtime):
    credentials = create_session(runtime, "ACC-001")
    assert authenticate(runtime, credentials.session_token) == credentials.session_id
    with pytest.raises(ExecutionError):
        authenticate(runtime, credentials.session_token, credentials.session_token)
    with runtime.factory() as db:
        row = db.get(OperatorSession, credentials.session_id)
        assert (
            row.token_digest != credentials.session_token
            and row.human_digest != credentials.human_approval_token
        )
    runtime.now.__self__.advance(3601)
    with pytest.raises(ExecutionError):
        authenticate(runtime, credentials.session_token)


def test_invalid_state_transition_rejected(runtime):
    _, proposal, _ = prepare(runtime, approve=False)
    with runtime.factory.begin() as db:
        with pytest.raises(ExecutionError, match="Invalid transition"):
            transition(
                db,
                db.get(Operation, proposal.operation_id),
                db.get(ExecutionState, proposal.operation_id),
                "succeeded",
                runtime.now(),
            )
    assert "succeeded" not in TRANSITIONS["awaiting_approval"]


def test_retry_bounds_exponential_delays_and_no_business_retries():
    time, attempts, logged = FakeTime(), [], []

    def transient():
        attempts.append(True)
        raise TransientFailure()

    with pytest.raises(RetryExhausted):
        retry(
            transient,
            RetryPolicy(),
            clock=time.monotonic,
            sleeper=time.sleep,
            on_retry=lambda *args: logged.append(args),
        )
    assert len(attempts) == 3 and time.sleeps == [0.05, 0.1]
    assert [r[0] for r in logged] == [1, 2]
    with pytest.raises(RetryExhausted):
        retry(
            transient,
            RetryPolicy(deadline_seconds=0.01),
            clock=time.monotonic,
            sleeper=time.sleep,
            on_retry=lambda *args: None,
        )
    assert len(attempts) == 4
    with pytest.raises(ValueError):
        retry(
            lambda: (_ for _ in ()).throw(ValueError("invalid")),
            RetryPolicy(),
            on_retry=lambda *args: pytest.fail("Business errors cannot retry"),
        )


def test_deadline_expiry_before_cancellation_cannot_mutate_shipment(runtime, monkeypatch):
    credentials, _, args = prepare(runtime, "ORD-CHAOS-TIMEOUT", profile="recover")
    service = ExecutionService(runtime)
    original = service.services.cancel_shipment

    def late_cancel(*values):
        runtime.now.__self__.advance(6)
        return original(*values)

    monkeypatch.setattr(service.services, "cancel_shipment", late_cancel)
    result = service.execute(credentials.session_id, args)
    assert result.status == "escalated"
    assert state_for(runtime, "ORD-CHAOS-TIMEOUT")["order_status"] == "shipped"
    assert state_for(runtime, "ORD-CHAOS-TIMEOUT")["payment_state"] is None


def test_receipt_mismatch_escalates_without_fabricating_ledger(runtime, monkeypatch):
    credentials, _, args = prepare(runtime)
    service = ExecutionService(runtime)
    original = service.services.refund

    def inconsistent_receipt(*values):
        original(*values)
        with runtime.factory.begin() as db:
            db.get(SimulatedPayment, args.approved_operation_id).amount_minor = 1

    monkeypatch.setattr(service.services, "refund", inconsistent_receipt)
    result = service.execute(credentials.session_id, args)
    assert result.status == "escalated"
    assert state_for(runtime, "ORD-0004")["refunds"] == []
    assert state_for(runtime, "ORD-0004")["payment_attempts"] == 1


def test_no_database_connection_is_held_during_backoff(runtime):
    from dataclasses import replace

    engine = runtime.factory.kw["bind"]
    sleeps = []

    def sleeper(seconds):
        assert engine.pool.checkedout() == 0
        sleeps.append(seconds)
        runtime.now.__self__.sleep(seconds)

    configured = replace(runtime, sleeper=sleeper)
    credentials, _, args = prepare(configured, "ORD-CHAOS-503", profile="recover")
    assert ExecutionService(configured).execute(credentials.session_id, args).status == "recovered"
    assert sleeps == [0.05, 0.1]


def test_concurrent_proposal_creation_reuses_one_durable_operation(runtime):
    credentials = create_session(runtime, "ACC-004")
    barrier = Barrier(2)

    def propose(_):
        barrier.wait(timeout=10)
        return create_proposal(
            runtime,
            credentials.session_id,
            ProposalInput(
                order_id="ORD-0004",
                reason="return",
                merchandise_condition="unused",
            ),
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        proposals = list(pool.map(propose, [1, 2]))
    assert proposals[0] == proposals[1]
    with runtime.factory() as db:
        assert len(list(db.scalars(select(Operation).where(Operation.order_id == "ORD-0004")))) == 1
        assert (
            len(
                list(
                    db.scalars(
                        select(RefundProposal).where(
                            RefundProposal.operation_id == proposals[0].operation_id
                        )
                    )
                )
            )
            == 1
        )


def test_immutable_proposal_orm_and_failed_proposal_rollback(runtime):
    credentials, proposal, _ = prepare(runtime, approve=False)
    with pytest.raises(ValueError, match="immutable"):
        with runtime.factory.begin() as db:
            db.get(RefundProposal, proposal.proposal_id).fingerprint = "f" * 64
    with runtime.factory() as db:
        assert db.get(RefundProposal, proposal.proposal_id).fingerprint == proposal.fingerprint
    with pytest.raises(ExecutionError):
        create_proposal(
            runtime,
            credentials.session_id,
            ProposalInput(
                order_id="ORD-0016",
                reason="return",
                merchandise_condition="unused",
            ),
        )
    with runtime.factory() as db:
        assert (
            list(db.scalars(select(RefundProposal).where(RefundProposal.operation_id == "OP-0016")))
            == []
        )


def test_policy_change_invalidates_approved_snapshot(runtime):
    credentials, _, args = prepare(runtime)
    runtime.kb.chunks = tuple(
        c.model_copy(update={"section_text": c.section_text + " Reviewed revision."})
        if c.citation == "POL-ADDENDUM@1.0#ADD-01"
        else c
        for c in runtime.kb.chunks
    )
    with pytest.raises(ExecutionError, match="fresh proposal"):
        ExecutionService(runtime).execute(credentials.session_id, args)
    assert state_for(runtime, "ORD-0004")["payment_attempts"] == 0


def test_resume_budget_escalates_repeated_local_failure(runtime, monkeypatch):
    credentials, _, args = prepare(runtime)
    service = ExecutionService(runtime)

    def fail(*args, **kwargs):
        raise RuntimeError("persistent local finalization outage")

    monkeypatch.setattr(service, "_finalize", fail)
    for _ in range(4):
        assert service.execute(credentials.session_id, args).status == "recoverable"
    assert service.execute(credentials.session_id, args).status == "escalated"
    assert state_for(runtime, "ORD-0004")["payment_attempts"] == 1
    assert state_for(runtime, "ORD-0004")["refunds"] == []


@pytest.mark.parametrize(
    "changes",
    [
        {"amount_minor": 25000},
        {"order_total_minor": 1},
        {"currency": "USD"},
        {"order_id": "ORD-0001"},
    ],
)
def test_simulated_service_constraints_enforce_snapshot_and_ceiling(runtime, changes):
    from sqlalchemy.exc import IntegrityError

    credentials, _, args = prepare(runtime)
    ExecutionService(runtime).execute(credentials.session_id, args)
    with pytest.raises(IntegrityError):
        with runtime.factory.begin() as db:
            db.execute(
                update(SimulatedPayment)
                .where(
                    SimulatedPayment.operation_id == args.approved_operation_id,
                )
                .values(**changes)
            )


@pytest.mark.parametrize(
    "region,tier,status,chaos,identity,expected",
    [
        ("DE", "standard", "shipped", True, "ORD-CHAOS-503", "resolved"),
        ("IN", "premium", "shipped", True, "ORD-CHAOS-TIMEOUT", "resolved"),
        ("IN", "premium", "shipped", False, "ORD-CHAOS-TIMEOUT", "not_applicable"),
        ("IN", "premium", "delivered", True, "ORD-CHAOS-TIMEOUT", "not_applicable"),
        ("IN", "premium", "shipped", True, "ORD-0004", "not_applicable"),
    ],
)
def test_recovery_policy_scope_is_explicit(
    runtime, region, tier, status, chaos, identity, expected
):
    from app.policies.types import PolicyContext

    context = PolicyContext(
        as_of=runtime.now().date(),
        region=region,
        tier=tier,
        status=status,
        chaos_mode=chaos,
        order_id=identity,
    )
    assert runtime.kb.resolver.resolve("recovery_refund_allowed", context).status == expected


def test_initial_to_phase4_migration_preserves_history(database_url):
    from alembic import command

    from app.db import make_engine
    from app.seed import seed_database
    from tests.conftest import migration_config

    config = migration_config(database_url)
    command.upgrade(config, "0001")
    engine = make_engine(database_url)
    try:
        from sqlalchemy.orm import Session

        with Session(engine) as db, db.begin():
            seed_database(db)
            before = list(db.execute(select(Refund.id, Refund.amount_minor).order_by(Refund.id)))
        command.upgrade(config, "head")
        with Session(engine) as db:
            assert (
                list(db.execute(select(Refund.id, Refund.amount_minor).order_by(Refund.id)))
                == before
            )
            assert len(list(db.scalars(select(Order.id)))) == 40
            assert list(db.scalars(select(RefundProposal.id))) == []
    finally:
        engine.dispose()


@pytest.mark.parametrize("bad", ["purchase_date", "dispatch_date", "currency", "region"])
def test_recovery_rejects_unsupported_verified_facts(runtime, bad):
    credentials = create_session(runtime, "ACC-004")
    with runtime.factory.begin() as db:
        owner = db.get(OperatorSession, credentials.session_id)
        owner.chaos_enabled = True
        order = db.get(Order, "ORD-CHAOS-TIMEOUT")
        if bad == "purchase_date":
            order.purchased_at = runtime.now() + timedelta(days=1)
        elif bad == "dispatch_date":
            order.shipments[0].shipped_at = runtime.now() + timedelta(days=1)
        elif bad == "currency":
            order.currency = "GBP"
        else:
            order.region = "GB"
    with pytest.raises(ExecutionError):
        create_proposal(
            runtime,
            credentials.session_id,
            ProposalInput(
                order_id="ORD-CHAOS-TIMEOUT",
                reason="chaos_recovery",
            ),
        )
    with runtime.factory() as db:
        assert (
            list(db.scalars(select(Operation).where(Operation.order_id == "ORD-CHAOS-TIMEOUT")))
            == []
        )

"""Fictional services commit independently of refund-ledger finalization."""

from sqlalchemy import update

from app.execution.chaos import lookup_unavailable, payment_fault
from app.execution.models import SimulatedPayment
from app.execution.proposals import approval_for, revalidate
from app.execution.retry import RetryExhausted, TransientFailure
from app.execution.schemas import ExecutionError
from app.execution.state import fenced, transition
from app.models import Order
from app.observability.events import emit
from app.tools.order_lookup import facts_from_order, load_order


class PaymentTimeout(Exception):
    """Unknown to the caller. Must reconcile before classifying as retryable."""


def authorize_step(runtime, db, operation, state, proposal, now):
    approval = approval_for(db, operation.id)
    if approval is None or approval.status != "approved" or approval.expires_at <= now:
        raise ExecutionError(
            "approval_expired", "A live human approval is required before mutation"
        )
    if state.deadline_at is None or state.deadline_at <= now:
        raise RetryExhausted("execution_deadline")
    revalidate(runtime, db, operation, state, proposal)


class SimulatedServices:
    def __init__(self, runtime):
        self.runtime = runtime

    def available(self, operation_id, token):
        runtime, failed = self.runtime, False
        with runtime.factory.begin() as db:
            now = runtime.now()
            operation, state, proposal = fenced(db, operation_id, token, now)
            if state.lookup_attempts >= runtime.retry_policy.max_attempts:
                raise RetryExhausted("durable_lookup_limit")
            state.lookup_attempts += 1
            scenario = db.get(Order, operation.order_id).chaos_scenario
            failed = lookup_unavailable(scenario, state.chaos_profile, state.lookup_attempts)
            if not failed:
                transition(db, operation, state, "validated", now)
            emit(
                db,
                operation,
                "backend.temporary_503" if failed else "backend.available",
                now,
                attempt=state.lookup_attempts,
                status_code=503 if failed else 200,
            )
        if failed:
            raise TransientFailure("temporary_503")

    def cancel_shipment(self, operation_id, token):
        runtime = self.runtime
        with runtime.factory.begin() as db:
            now = runtime.now()
            operation, state, proposal = fenced(db, operation_id, token, now)
            if state.shipment_snapshot:
                return
            db.execute(
                update(Order).where(Order.id == operation.order_id).values(id=operation.order_id)
            )
            authorize_step(runtime, db, operation, state, proposal, now)
            if proposal.payload["request"]["reason"] != "chaos_recovery":
                return
            order = load_order(db, operation.order_id)
            before = proposal.payload["facts"]
            for shipment in order.shipments:
                shipment.status, shipment.cancelled_at = "cancelled", now
            order.status = "cancelled"
            db.flush()
            after = facts_from_order(order).model_dump(mode="json")
            after["operations"] = [
                o for o in after["operations"] if o["operation_id"] != operation_id
            ]
            state.shipment_snapshot = {"before": before, "after": after}
            transition(db, operation, state, "cancelled", now)
            emit(
                db,
                operation,
                "shipment.cancelled",
                now,
                shipment_ids=[s.id for s in order.shipments],
                order_status=order.status,
            )

    def reconcile(self, operation_id, token):
        runtime = self.runtime
        with runtime.factory.begin() as db:
            now = runtime.now()
            operation, state, proposal = fenced(db, operation_id, token, now)
            payment = db.get(SimulatedPayment, operation_id)
            status = payment.state if payment else "ready"
            emit(
                db,
                operation,
                "payment.reconciled",
                now,
                payment_state=status,
                receipt_reference=payment.receipt_reference if payment else None,
            )
            return status

    def refund(self, operation_id, token):
        runtime, fault = self.runtime, None
        with runtime.factory.begin() as db:
            now = runtime.now()
            operation, state, proposal = fenced(db, operation_id, token, now)
            db.execute(
                update(Order).where(Order.id == operation.order_id).values(id=operation.order_id)
            )
            authorize_step(runtime, db, operation, state, proposal, now)
            payment = db.get(SimulatedPayment, operation_id)
            if (
                proposal.payload["request"]["reason"] == "chaos_recovery"
                and not state.shipment_snapshot
            ):
                raise ExecutionError(
                    "step_order", "Shipment cancellation must precede recovery payment"
                )
            if payment and payment.state not in {"ready", "absent"}:
                raise ExecutionError(
                    "reconciliation_required", "Payment outcome requires reconciliation"
                )
            if payment and payment.attempt_count >= runtime.retry_policy.max_attempts:
                raise RetryExhausted("durable_payment_limit")
            transition(db, operation, state, "payment_pending", now)
            financial = proposal.payload["evaluation"]["financial"]
            if payment is None:
                payment = SimulatedPayment(
                    operation_id=operation_id,
                    order_id=operation.order_id,
                    amount_minor=financial["eligible_refund_minor"],
                    order_total_minor=financial["original_amount_minor"],
                    currency=financial["currency"],
                    state="ready",
                    attempt_count=0,
                    created_at=now,
                )
                db.add(payment)
            payment.attempt_count += 1
            operation.attempt_count += 1
            scenario = db.get(Order, operation.order_id).chaos_scenario
            fault = payment_fault(scenario, state.chaos_profile, payment.attempt_count)
            payment.state = fault or "committed"
            if payment.state == "committed":
                payment.receipt_reference = f"sim-{operation_id}"
            emit(
                db,
                operation,
                "payment.committed" if payment.state == "committed" else "payment.attempted",
                now,
                attempt=payment.attempt_count,
                payment_state=payment.state,
                amount_minor=payment.amount_minor,
                currency=payment.currency,
                receipt_reference=payment.receipt_reference,
            )
        # The timeout happens AFTER the independent service transaction has committed.
        if fault:
            raise PaymentTimeout()

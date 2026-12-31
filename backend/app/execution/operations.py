"""Synchronous coordinator; each checkpoint/service step owns a short transaction."""

import json
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.execution.models import ExecutionState, SimulatedPayment
from app.execution.proposals import revalidate, validate_binding
from app.execution.recovery import compensate
from app.execution.retry import RetryExhausted, TransientFailure, retry
from app.execution.runtime import Runtime
from app.execution.schemas import ExecuteRefundInput, ExecutionError, ExecutionResult, Receipt
from app.execution.services import PaymentTimeout, SimulatedServices
from app.execution.state import TERMINAL, fenced, lock_state, owned_operation, transition
from app.models import IdempotencyRecord, Operation, Refund
from app.observability.events import emit


class ExecutionService:
    def __init__(self, runtime: Runtime, services: SimulatedServices | None = None):
        self.runtime = runtime
        self.services = services or SimulatedServices(runtime)

    def _result(self, db, operation, state, status, summary, receipt=None):
        payment = db.get(SimulatedPayment, operation.id)
        return ExecutionResult(
            operation_id=operation.id,
            conversation_id=operation.conversation_id,
            status=status,
            phase=state.phase,
            summary=summary,
            receipt=receipt,
            lookup_attempts=state.lookup_attempts,
            payment_attempts=payment.attempt_count if payment else 0,
            artificial_backoff_ms=state.backoff_ms,
        )

    def _complete(self, db, operation, state, summary, receipt=None):
        state.lease_token = state.lease_until = None
        result = self._result(db, operation, state, state.phase, summary, receipt)
        idem = db.scalar(
            select(IdempotencyRecord).where(IdempotencyRecord.operation_id == operation.id)
        )
        idem.status, idem.response_snapshot = "completed", result.model_dump(mode="json")
        emit(
            db,
            operation,
            "operation.outcome",
            self.runtime.now(),
            status=result.status,
            receipt=result.receipt.model_dump(mode="json") if result.receipt else None,
            summary=summary,
            lookup_attempts=result.lookup_attempts,
            payment_attempts=result.payment_attempts,
            artificial_backoff_ms=result.artificial_backoff_ms,
            duration_ms=round(
                max(
                    0,
                    (self.runtime.now() - state.deadline_at).total_seconds()
                    + self.runtime.retry_policy.deadline_seconds,
                )
                * 1000,
                3,
            )
            if state.deadline_at
            else 0,
        )
        return result

    def execute(self, session_id: str, arguments: ExecuteRefundInput) -> ExecutionResult:
        runtime, operation_id = self.runtime, arguments.approved_operation_id
        now, token, error, immediate = runtime.now(), f"LK-{uuid4().hex}", None, None
        with runtime.factory.begin() as db:
            lock_state(db, operation_id)
            operation, state, proposal = owned_operation(db, session_id, operation_id, now)
            approval, idem = validate_binding(db, operation, state, proposal)
            if arguments.idempotency_key != idem.key:
                emit(db, operation, "idempotency.conflict", now)
                error = ExecutionError(
                    "idempotency_conflict", "Key does not belong to this operation and proposal"
                )
            elif idem.status == "completed":
                emit(db, operation, "idempotency.hit", now)
                immediate = ExecutionResult.model_validate_json(json.dumps(idem.response_snapshot))
            elif approval.status != "approved":
                error = ExecutionError("approval_required", "A valid human approval is required")
            elif state.phase == "compensated":
                immediate = self._complete(
                    db,
                    operation,
                    state,
                    "Confirmed no refund; recovered the completed shipment "
                    "compensation checkpoint.",
                )
            elif state.phase in TERMINAL:
                error = ExecutionError(
                    "terminal_operation", "Operation cannot be executed in its current state"
                )
            elif state.lease_token and state.lease_until > now:
                immediate = self._result(
                    db, operation, state, "in_progress", "Another request owns the execution lease."
                )
            elif state.phase == "approved":
                if approval.expires_at <= now:
                    transition(db, operation, state, "expired", now)
                    error = ExecutionError("approval_expired", "Approval expired before execution")
                else:
                    try:
                        revalidate(runtime, db, operation, state, proposal)
                    except ExecutionError as exc:
                        transition(db, operation, state, "stale", now)
                        emit(db, operation, "proposal.stale", now, code=exc.code)
                        error = ExecutionError(
                            "stale_proposal", "Create and confirm a fresh proposal"
                        )
                    else:
                        transition(db, operation, state, "validating", now)
                        state.deadline_at = now + timedelta(
                            seconds=runtime.retry_policy.deadline_seconds
                        )
            else:
                state.recovered = True
                state.resume_count += 1
                emit(db, operation, "operation.resumed", now, phase=state.phase)
                if state.resume_count > runtime.retry_policy.max_attempts:
                    transition(db, operation, state, "escalated", now)
                    operation.last_error_code = "resume_limit"
                    immediate = self._complete(
                        db,
                        operation,
                        state,
                        "Resume limit reached; inspect persisted payment and shipment state. "
                        "No further payment write is permitted.",
                    )
            if immediate is None and error is None:
                state.lease_token, state.lease_until = token, now + timedelta(seconds=30)
                emit(
                    db,
                    operation,
                    "operation.claimed",
                    now,
                    lease_expires_at=state.lease_until.isoformat(),
                )
        if error:
            raise error
        if immediate:
            return immediate
        try:
            return self._drive(operation_id, token)
        except RetryExhausted as exc:
            return self._recover_failure(operation_id, token, "retry_exhausted", str(exc))
        except ExecutionError as exc:
            if exc.code == "lease_lost":
                raise
            return self._recover_failure(operation_id, token, exc.code, str(exc))
        except Exception as exc:
            # Preserve a resumable checkpoint; an unknown local failure does not prove no payment.
            with runtime.factory.begin() as db:
                operation, state, _ = fenced(db, operation_id, token, runtime.now())
                state.recovered = True
                state.lease_token = state.lease_until = None
                emit(
                    db,
                    operation,
                    "operation.interrupted",
                    runtime.now(),
                    category=type(exc).__name__,
                )
                return self._result(
                    db,
                    operation,
                    state,
                    "recoverable",
                    "Execution interrupted. Resume this operation with the same key; "
                    "reconcile payment first.",
                )

    def _retry(self, operation_id, token, stage, call):
        runtime = self.runtime
        with runtime.factory() as db:
            state = db.get(ExecutionState, operation_id)
            remaining = (state.deadline_at - runtime.now()).total_seconds()

        def scheduled(attempt, code, delay, duration):
            with runtime.factory.begin() as db:
                operation, state, _ = fenced(db, operation_id, token, runtime.now())
                state.recovered = True
                state.backoff_ms += round(delay * 1000)
                emit(
                    db,
                    operation,
                    "retry.scheduled",
                    runtime.now(),
                    stage=stage,
                    attempt=attempt,
                    code=code,
                    delay_ms=round(delay * 1000),
                    duration_ms=round(duration * 1000, 3),
                )

        return retry(
            call,
            runtime.retry_policy,
            clock=runtime.monotonic,
            sleeper=runtime.sleeper,
            on_retry=scheduled,
            remaining_seconds=remaining,
        )

    def _drive(self, operation_id, token):
        runtime = self.runtime
        status = self.services.reconcile(operation_id, token)
        if status == "committed":
            return self._settle_committed(operation_id, token)
        if status in {"unknown", "voided"}:
            raise ExecutionError(
                "payment_ambiguous", "Payment status is unknown; no new write is allowed"
            )
        with runtime.factory() as db:
            phase = db.get(ExecutionState, operation_id).phase
        if phase == "validating":
            self._retry(
                operation_id,
                token,
                "backend_lookup",
                lambda: self.services.available(operation_id, token),
            )
        with runtime.factory() as db:
            phase = db.get(ExecutionState, operation_id).phase
        if phase == "validated":
            self.services.cancel_shipment(operation_id, token)

        def payment_attempt():
            status = self.services.reconcile(operation_id, token)
            if status == "committed":
                return
            if status not in {"ready", "absent"}:
                raise ExecutionError("payment_ambiguous", "Unknown payment; escalation required")
            try:
                self.services.refund(operation_id, token)
            except PaymentTimeout:
                with runtime.factory.begin() as db:
                    operation, state, _ = fenced(db, operation_id, token, runtime.now())
                    state.recovered = True
                    transition(db, operation, state, "reconciling", runtime.now())
                    emit(db, operation, "payment.timeout", runtime.now())
                status = self.services.reconcile(operation_id, token)
                if status == "committed":
                    return
                if status == "absent":
                    raise TransientFailure("confirmed_no_refund") from None
                raise ExecutionError(
                    "payment_ambiguous",
                    "Shipment cancelled; payment outcome is unknown. No retry or reversal is safe.",
                ) from None

        self._retry(operation_id, token, "payment", payment_attempt)
        return self._finalize(operation_id, token)

    def _finalize(self, operation_id, token, *, recovered=False):
        runtime = self.runtime
        with runtime.factory.begin() as db:
            now = runtime.now()
            operation, state, proposal = fenced(db, operation_id, token, now)
            payment = db.get(SimulatedPayment, operation_id)
            approval, _ = validate_binding(db, operation, state, proposal)
            financial = proposal.payload["evaluation"]["financial"]
            if (
                payment is None
                or payment.state != "committed"
                or payment.amount_minor != approval.proposed_amount_minor
                or payment.currency != approval.currency
                or payment.order_id != operation.order_id
            ):
                raise ExecutionError(
                    "receipt_mismatch", "Persisted receipt does not match the approved proposal"
                )
            refund = db.scalar(select(Refund).where(Refund.order_id == operation.order_id))
            if refund is None:
                refund = Refund(
                    id=f"RF-{operation_id[3:]}",
                    order_id=operation.order_id,
                    operation_id=operation_id,
                    amount_minor=payment.amount_minor,
                    order_total_minor=financial["original_amount_minor"],
                    currency=payment.currency,
                    reason="Approved fictional demo refund",
                    provider_reference=payment.receipt_reference,
                    created_at=now,
                )
                db.add(refund)
                db.flush()
            if refund.operation_id != operation_id or refund.amount_minor != payment.amount_minor:
                raise ExecutionError(
                    "receipt_mismatch", "Existing ledger conflicts with service receipt"
                )
            if state.phase != "payment_pending" and state.phase != "reconciling":
                transition(db, operation, state, "reconciling", now)
            transition(
                db,
                operation,
                state,
                "recovered" if recovered or state.recovered else "succeeded",
                now,
            )
            emit(
                db,
                operation,
                "refund.recorded",
                now,
                refund_id=refund.id,
                amount_minor=refund.amount_minor,
                currency=refund.currency,
            )
            receipt = Receipt(
                refund_id=refund.id,
                order_id=refund.order_id,
                amount_minor=refund.amount_minor,
                currency=refund.currency,
                provider_reference=refund.provider_reference,
                created_at=refund.created_at,
            )
            return self._complete(
                db,
                operation,
                state,
                "Refund recorded exactly once in the simulated service and local ledger.",
                receipt,
            )

    def _recover_failure(self, operation_id, token, code, summary):
        runtime = self.runtime
        status = self.services.reconcile(operation_id, token)
        if status == "committed":
            return self._settle_committed(operation_id, token)
        safe_compensation = status == "absent" and compensate(runtime, operation_id, token)
        with runtime.factory.begin() as db:
            if safe_compensation:
                state = lock_state(db, operation_id)
                operation = db.get(Operation, operation_id)
                summary = (
                    "Confirmed no refund; payment voided and shipment restored. "
                    "No cash refund occurred."
                )
            else:
                operation, state, _ = fenced(db, operation_id, token, runtime.now())
                transition(
                    db,
                    operation,
                    state,
                    "escalated"
                    if status in {"unknown", "ready"} or state.shipment_snapshot
                    else "failed",
                    runtime.now(),
                )
                if state.shipment_snapshot:
                    summary = "Shipment remains cancelled. " + summary
            operation.last_error_code = code
            emit(
                db,
                operation,
                "operation.compensated"
                if safe_compensation
                else "operation.escalated"
                if state.phase == "escalated"
                else "operation.failed",
                runtime.now(),
                code=code,
                payment_state="voided" if safe_compensation else status,
                summary=summary,
            )
            return self._complete(db, operation, state, summary)

    def _settle_committed(self, operation_id, token):
        runtime = self.runtime
        try:
            return self._finalize(operation_id, token, recovered=True)
        except ExecutionError as exc:
            if exc.code == "lease_lost":
                raise
            with runtime.factory.begin() as db:
                operation, state, _ = fenced(db, operation_id, token, runtime.now())
                transition(db, operation, state, "escalated", runtime.now())
                operation.last_error_code = "receipt_mismatch"
                emit(
                    db,
                    operation,
                    "operation.escalated",
                    runtime.now(),
                    code="receipt_mismatch",
                    payment_state="committed",
                )
                return self._complete(
                    db,
                    operation,
                    state,
                    "Service refund is committed but local settlement conflicts. "
                    "Staff must reconcile; never repeat or reverse the payment.",
                )

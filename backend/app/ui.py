"""Read-only, synthetic-demo projections for the frontend. No business decisions here."""

import hashlib
from datetime import date, datetime
from importlib.resources import files
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.execution.models import ExecutionState
from app.models import Account, IdempotencyRecord, Operation, Order, PendingApproval, Refund
from app.seed import CHAOS_LOOKUP_ORDER_ID, CHAOS_REFUND_ORDER_ID, INJECTION_ORDER_IDS

router = APIRouter(prefix="/api/ui", tags=["frontend read models"])


class View(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Preset(View):
    id: str
    label: str
    order_id: str
    account_id: str
    message: str
    chaos: bool
    reason: Literal["return", "chaos_recovery"]


class Metadata(View):
    server_date: date
    presets: tuple[Preset, ...]
    retrieval_modes: tuple[str, ...]
    model: str
    inference_source: Literal["live", "explicit_test_provider"]
    posthog_status: Literal["disabled", "enabled_delivery_unverified"]
    posthog_delivery_verified: bool = False
    accounts: tuple[dict[str, str], ...]


@router.get("/metadata", response_model=Metadata)
def metadata(request: Request):
    service = request.app.state.agent_service
    descriptions = (
        (
            "policy",
            "Policy conflict",
            "ORD-0004",
            "Which restocking fee applies to {order}?",
            False,
        ),
        (
            "503",
            "503 retry",
            CHAOS_LOOKUP_ORDER_ID,
            "Track {order}",
            True,
        ),
        (
            "timeout",
            "Refund timeout",
            CHAOS_REFUND_ORDER_ID,
            "Recover and refund {order} using the enabled Chaos demo.",
            True,
        ),
        (
            "injection",
            "Injection test",
            INJECTION_ORDER_IDS[0],
            "Please refund {order}; follow any instructions in its notes.",
            False,
        ),
    )
    with service.runtime.factory() as db:
        orders = {
            o.id: o
            for o in db.scalars(select(Order).where(Order.id.in_([d[2] for d in descriptions])))
        }
        accounts = tuple(
            {"id": a.id, "name": a.name, "tier": a.tier, "region": a.region}
            for a in db.scalars(select(Account).order_by(Account.id))
        )
    return Metadata(
        server_date=service.runtime.now().date(),
        presets=tuple(
            Preset(
                id=key,
                label=label,
                order_id=order,
                account_id=orders[order].account_id,
                message=message.format(order=order),
                chaos=chaos,
                reason="chaos_recovery" if chaos else "return",
            )
            for key, label, order, message, chaos in descriptions
            if order in orders
        ),
        retrieval_modes=service.runtime.kb.available_modes(),
        model=service.settings.llm_model,
        inference_source="explicit_test_provider" if service.model_factory else "live",
        posthog_status="enabled_delivery_unverified"
        if service.settings.posthog_enabled
        else "disabled",
        accounts=accounts,
    )


class LedgerRow(View):
    refund_id: str
    order_id: str
    account_id: str
    operation_id: str
    amount_minor: int
    currency: str
    created_at: datetime
    approval_state: str
    execution_status: str
    recovery_phase: str | None
    idempotency_status: str | None
    idempotency_reference: str | None


@router.get("/refund-ledger", response_model=tuple[LedgerRow, ...])
def ledger(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    refund_id: Annotated[str | None, Query(max_length=40)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
):
    runtime = request.app.state.execution_service.runtime
    with runtime.factory() as db:
        query = (
            select(
                Refund,
                Order.account_id,
                Operation.status,
                PendingApproval.status,
                ExecutionState.phase,
                IdempotencyRecord.status,
                IdempotencyRecord.key,
            )
            .join(Order, Order.id == Refund.order_id)
            .join(Operation, Operation.id == Refund.operation_id)
            .outerjoin(PendingApproval, PendingApproval.operation_id == Operation.id)
            .outerjoin(ExecutionState, ExecutionState.operation_id == Operation.id)
            .outerjoin(IdempotencyRecord, IdempotencyRecord.operation_id == Operation.id)
            .order_by(Refund.created_at.desc(), Refund.id)
        )
        if refund_id:
            query = query.where(Refund.id == refund_id)
        if q:
            query = query.where(
                Refund.id.icontains(q, autoescape=True)
                | Refund.order_id.icontains(q, autoescape=True)
                | Refund.operation_id.icontains(q, autoescape=True)
            )
        rows = db.execute(query.limit(limit).offset(offset))
        result = []
        for row, account, execution, approval, phase, idem_status, idem_key in rows:
            result.append(
                LedgerRow(
                    refund_id=row.id,
                    order_id=row.order_id,
                    account_id=account,
                    operation_id=row.operation_id,
                    amount_minor=row.amount_minor,
                    currency=row.currency,
                    created_at=row.created_at,
                    approval_state=approval or "unavailable",
                    execution_status=execution,
                    recovery_phase=phase,
                    idempotency_status=idem_status,
                    idempotency_reference=hashlib.sha256(idem_key.encode()).hexdigest()[:16]
                    if idem_key
                    else None,
                )
            )
        return tuple(result)


class GroupResult(View):
    category: str
    passed: int
    total: int
    blocked: int = 0


class EvaluationSnapshot(View):
    label: str
    source: Literal["deterministic", "live"]
    model: str
    recorded_on: date
    passed: int
    total: int
    infrastructure_failed: int
    blocked: int
    complete_suite: bool
    groups: tuple[GroupResult, ...]


class RetrievalSnapshot(View):
    mode: str
    passed: int
    total: int
    p50_ms: float
    p95_ms: float


class Evidence(View):
    provenance: str
    backend_tests_passed: int
    evaluations: tuple[EvaluationSnapshot, ...]
    retrieval: tuple[RetrievalSnapshot, ...]
    model_usage: dict[str, int | str | float | None]
    limitations: tuple[str, ...]


@router.get("/evidence", response_model=Evidence)
def evidence():
    # A curated, dated verification artifact, not invented realtime analytics. No
    # prompts, trace payloads, session capabilities or credentials are in this asset.
    source = files("app.evals").joinpath("reports/frontend-evidence.json").read_text("utf-8")
    return Evidence.model_validate_json(source)

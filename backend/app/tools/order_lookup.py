from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Order
from app.tools.schemas import (
    LookupOrderInput,
    LookupOrderResult,
    OperationFacts,
    OrderFacts,
    RefundFacts,
    ShipmentFacts,
    UntrustedNotes,
)


def load_order(session: Session, order_id: str) -> Order | None:
    # Never flush a caller's unrelated pending changes during a read tool.
    with session.no_autoflush:
        return session.scalar(
            select(Order)
            .where(Order.id == order_id)
            .options(
                selectinload(Order.account),
                selectinload(Order.shipments),
                selectinload(Order.refunds),
                selectinload(Order.operations),
            )
        )


def facts_from_order(order: Order) -> OrderFacts:
    return OrderFacts(
        order_id=order.id,
        account_id=order.account_id,
        account_tier=order.account.tier,
        region=order.region,
        status=order.status,
        purchased_at=order.purchased_at,
        total_minor=order.total_minor,
        currency=order.currency,
        verified_defective=order.is_defective,
        shipments=tuple(
            ShipmentFacts(
                shipment_id=s.id,
                status=s.status,
                shipped_at=s.shipped_at,
                delivered_at=s.delivered_at,
                cancelled_at=s.cancelled_at,
            )
            for s in sorted(order.shipments, key=lambda s: s.id)
        ),
        refunds=tuple(
            RefundFacts(
                refund_id=r.id,
                amount_minor=r.amount_minor,
                currency=r.currency,
                created_at=r.created_at,
            )
            for r in sorted(order.refunds, key=lambda r: r.id)
        ),
        operations=tuple(
            OperationFacts(operation_id=o.id, status=o.status)
            for o in sorted(order.operations, key=lambda o: o.id)
        ),
    )


def lookup_order(session: Session, request: LookupOrderInput) -> LookupOrderResult:
    order = load_order(session, request.order_id)
    if order is None:
        return LookupOrderResult(status="not_found", order_id=request.order_id)
    return LookupOrderResult(
        status="found",
        order_id=request.order_id,
        facts=facts_from_order(order),
        customer_notes=UntrustedNotes(text=order.customer_notes),
    )

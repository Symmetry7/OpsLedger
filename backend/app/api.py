from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Order, Refund, Shipment
from app.schemas import OrderDetail, OrderRead, OrderStatus, RefundRead, ShipmentRead
from app.tools.order_lookup import facts_from_order, load_order

router = APIRouter()
DB = Annotated[Session, Depends(get_session)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]


@router.get("/api/version", tags=["health"])
def version() -> dict[str, str]:
    from app.vercel_runtime import runtime_metadata

    return runtime_metadata()


@router.get("/health/live", tags=["health"])
def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/health", tags=["health"])
def readiness(session: DB) -> dict[str, str]:
    try:
        # Also verify the initial migration exists; SELECT 1 alone passes on an empty database.
        revision = session.scalar(text("SELECT version_num FROM alembic_version"))
        if revision != "0005":
            raise HTTPException(503, "Database schema is not ready")
        session.execute(select(Order.id).limit(1))
    except SQLAlchemyError:
        raise HTTPException(503, "Database is unavailable or migrations are missing") from None
    return {"status": "ok", "database": "ok"}


@router.get("/api/orders", response_model=list[OrderRead], tags=["orders"])
def list_orders(
    session: DB,
    limit: Limit = 50,
    offset: Offset = 0,
    status: OrderStatus | None = None,
) -> list[Order]:
    query = select(Order).order_by(Order.id).limit(limit).offset(offset)
    if status is not None:
        query = query.where(Order.status == status)
    return list(session.scalars(query))


@router.get("/api/orders/{order_id}", response_model=OrderDetail, tags=["orders"])
def get_order(order_id: str, session: DB) -> OrderDetail:
    order = load_order(session, order_id)
    if order is None:
        raise HTTPException(404, "Order not found")
    return OrderDetail(
        **OrderRead.model_validate(order).model_dump(),
        account=order.account,
        shipments=order.shipments,
        refunds=order.refunds,
        verified_facts=facts_from_order(order),
    )


@router.get("/api/shipments", response_model=list[ShipmentRead], tags=["shipments"])
def list_shipments(
    session: DB,
    limit: Limit = 50,
    offset: Offset = 0,
    order_id: str | None = None,
) -> list[Shipment]:
    query = select(Shipment).order_by(Shipment.id).limit(limit).offset(offset)
    if order_id is not None:
        query = query.where(Shipment.order_id == order_id)
    return list(session.scalars(query))


@router.get("/api/shipments/{shipment_id}", response_model=ShipmentRead, tags=["shipments"])
def get_shipment(shipment_id: str, session: DB) -> Shipment:
    shipment = session.get(Shipment, shipment_id)
    if shipment is None:
        raise HTTPException(404, "Shipment not found")
    return shipment


@router.get("/api/refunds", response_model=list[RefundRead], tags=["refunds"])
def list_refunds(
    session: DB,
    limit: Limit = 50,
    offset: Offset = 0,
    order_id: str | None = None,
) -> list[Refund]:
    query = select(Refund).order_by(Refund.id).limit(limit).offset(offset)
    if order_id is not None:
        query = query.where(Refund.order_id == order_id)
    return list(session.scalars(query))


@router.get("/api/refunds/{refund_id}", response_model=RefundRead, tags=["refunds"])
def get_refund(refund_id: str, session: DB) -> Refund:
    refund = session.get(Refund, refund_id)
    if refund is None:
        raise HTTPException(404, "Refund not found")
    return refund

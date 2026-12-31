from datetime import datetime

from app.execution.models import SimulatedPayment
from app.execution.state import fenced, transition
from app.models import Refund
from app.observability.events import emit
from app.tools.order_lookup import facts_from_order, load_order


def compensate(runtime, operation_id, token) -> bool:
    with runtime.factory.begin() as db:
        now = runtime.now()
        operation, state, proposal = fenced(db, operation_id, token, now)
        payment = db.get(SimulatedPayment, operation_id)
        if not state.shipment_snapshot or payment is None or payment.state != "absent":
            return False
        if db.get(Refund, f"RF-{operation_id[3:]}") is not None:
            return False
        order = load_order(db, operation.order_id)
        actual = facts_from_order(order).model_dump(mode="json")
        actual["operations"] = [
            o for o in actual["operations"] if o["operation_id"] != operation_id
        ]
        if actual != state.shipment_snapshot["after"]:
            return False
        # Void payment and restore shipment in one transaction. A stale worker cannot pay later.
        payment.state = "voided"
        previous = state.shipment_snapshot["before"]
        by_id = {s["shipment_id"]: s for s in previous["shipments"]}
        for shipment in order.shipments:
            original = by_id[shipment.id]
            shipment.status = original["status"]
            for field in ("shipped_at", "delivered_at", "cancelled_at"):
                value = original[field]
                setattr(shipment, field, datetime.fromisoformat(value) if value else None)
        order.status = previous["status"]
        transition(db, operation, state, "compensated", now)
        emit(
            db,
            operation,
            "shipment.compensated",
            now,
            payment_state="voided",
            restored_order_status=order.status,
        )
        return True

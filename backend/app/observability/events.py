from datetime import datetime
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditEvent, Operation


def emit(db: Session, operation: Operation, event_type: str, now: datetime, **details) -> None:
    # Only explicit structured fields are supplied by backend code. Never pass raw requests/notes.
    sequence = (
        db.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(
                AuditEvent.operation_id == operation.id,
            )
        )
        + 1
    )
    db.add(
        AuditEvent(
            id=f"EV-{uuid4().hex}",
            operation_id=operation.id,
            event_type=event_type,
            actor="opsledger-backend",
            created_at=now,
            details={"conversation_id": operation.conversation_id, "sequence": sequence, **details},
        )
    )

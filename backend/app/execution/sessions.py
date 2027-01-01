import hashlib
import hmac
import secrets
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.execution.models import OperatorSession
from app.execution.runtime import Runtime
from app.execution.schemas import ExecutionError, SessionCredentials, SessionView
from app.models import Account, AuditEvent, Conversation, Order
from app.seed import CHAOS_LOOKUP_ORDER_ID, CHAOS_REFUND_ORDER_ID


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


SUPPORT_ACCOUNT = "DEMO-UNSCOPED"
DEMO_ORDER_IDS = tuple(f"ORD-{i:04d}" for i in range(1, 39)) + (
    CHAOS_LOOKUP_ORDER_ID,
    CHAOS_REFUND_ORDER_ID,
)


def session_view(row: OperatorSession, account_id: str) -> SessionView:
    return SessionView(
        session_id=row.id,
        conversation_id=row.conversation_id,
        account_id=account_id if account_id != SUPPORT_ACCOUNT else None,
        expires_at=row.expires_at,
        chaos_enabled=row.chaos_enabled,
        chaos_profile=row.chaos_profile,
    )


def create_session(runtime: Runtime, account_id: str | None) -> SessionCredentials:
    now = runtime.now()
    token, human = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    with runtime.factory.begin() as db:
        if account_id is None:
            account_id = SUPPORT_ACCOUNT
            if db.get(Account, account_id) is None:
                try:
                    with db.begin_nested():
                        db.add(
                            Account(
                                id=account_id,
                                name="Demo support",
                                email="unscoped-support@example.invalid",
                                tier="standard",
                                region="IN",
                                created_at=now,
                            )
                        )
                except IntegrityError:
                    if db.get(Account, account_id) is None:
                        raise
        elif account_id == SUPPORT_ACCOUNT or db.get(Account, account_id) is None:
            raise ExecutionError("not_found", "Account not found", 404)
        conversation = Conversation(
            id=f"CV-{uuid4().hex}",
            account_id=account_id,
            status="open",
            created_at=now,
        )
        db.add(conversation)
        db.flush()
        row = OperatorSession(
            id=f"SS-{uuid4().hex}",
            conversation_id=conversation.id,
            token_digest=digest(token),
            human_digest=digest(human),
            chaos_enabled=False,
            chaos_profile="recover",
            created_at=now,
            expires_at=now + timedelta(hours=1),
        )
        db.add(row)
        db.flush()
        return SessionCredentials(
            **session_view(row, account_id).model_dump(),
            session_token=token,
            human_approval_token=human,
        )


def authenticate(runtime: Runtime, token: str, human_token: str | None = None) -> str:
    if not token or len(token) > 128:
        raise ExecutionError("unauthorized", "Valid session capability required", 401)
    with runtime.factory() as db:
        row = db.scalar(
            select(OperatorSession).where(OperatorSession.token_digest == digest(token))
        )
        if row is None or row.expires_at <= runtime.now():
            raise ExecutionError("unauthorized", "Session is invalid or expired", 401)
        if human_token is not None and not hmac.compare_digest(
            row.human_digest, digest(human_token)
        ):
            raise ExecutionError(
                "human_confirmation_required", "Separate human capability required", 403
            )
        return row.id


def require_session(db, session_id, now):
    row = db.get(OperatorSession, session_id)
    if row is None or row.expires_at <= now:
        raise ExecutionError("unauthorized", "Session is invalid or expired", 401)
    return row


def scope_support_session(runtime: Runtime, session_id: str, order_id: str) -> SessionView:
    """Select a public synthetic fixture; this endpoint never reassigns a scoped ticket."""
    with runtime.factory.begin() as db:
        owner = require_session(db, session_id, runtime.now())
        conversation = db.get(Conversation, owner.conversation_id)
        if conversation.account_id != SUPPORT_ACCOUNT:
            raise ExecutionError("already_scoped", "This ticket already has an account.", 409)
        marker = db.get(AuditEvent, "AUD-SEED-V1")
        order = db.get(Order, order_id) if order_id in DEMO_ORDER_IDS else None
        if (
            marker is None
            or marker.event_type != "seed.completed"
            or marker.actor != "seed-v1"
            or order is None
        ):
            raise ExecutionError(
                "not_found", "I couldn't find that demo order. Check the order ID.", 404
            )
        account_number = (DEMO_ORDER_IDS.index(order_id) % 12) + 1
        account = db.get(Account, order.account_id)
        if (
            account.id != f"ACC-{account_number:03d}"
            or account.email != f"customer{account_number}@example.com"
        ):
            raise ExecutionError(
                "not_found", "I couldn't find that demo order. Check the order ID.", 404
            )
        # Serialize with chat reservation on the same conversation row. No client
        # account ID, model call, approval or operation participates in this selection.
        changed = db.execute(
            update(Conversation)
            .where(
                Conversation.id == owner.conversation_id,
                Conversation.account_id == SUPPORT_ACCOUNT,
                Conversation.order_id.is_(None),
            )
            .values(account_id=order.account_id)
        )
        if changed.rowcount != 1:
            raise ExecutionError("already_scoped", "This ticket already has an account.", 409)
        return session_view(owner, order.account_id)

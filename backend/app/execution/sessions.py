import hashlib
import hmac
import secrets
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.execution.models import OperatorSession
from app.execution.runtime import Runtime
from app.execution.schemas import ExecutionError, SessionCredentials, SessionView
from app.models import Account, Conversation


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def session_view(row: OperatorSession) -> SessionView:
    return SessionView(
        session_id=row.id,
        conversation_id=row.conversation_id,
        expires_at=row.expires_at,
        chaos_enabled=row.chaos_enabled,
        chaos_profile=row.chaos_profile,
    )


def create_session(runtime: Runtime, account_id: str) -> SessionCredentials:
    now = runtime.now()
    token, human = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    with runtime.factory.begin() as db:
        if db.get(Account, account_id) is None:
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
            **session_view(row).model_dump(),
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

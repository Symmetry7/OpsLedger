import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from app.execution.retry import RetryPolicy
from app.models import utcnow
from app.policies.service import PolicyKnowledgeBase


@dataclass(frozen=True)
class Runtime:
    factory: sessionmaker[Session]
    kb: PolicyKnowledgeBase
    now: Callable[[], datetime] = utcnow
    monotonic: Callable[[], float] = time.monotonic
    sleeper: Callable[[float], None] = time.sleep
    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)

from collections.abc import Callable
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db import get_session
from app.policies.api import KB
from app.tools.registry import ToolRegistry
from app.tools.schemas import EligibilityInput, EligibilityResult

router = APIRouter(tags=["refund eligibility"])


def get_clock(request: Request) -> Callable[[], date]:
    return request.app.state.evaluation_clock


@router.post("/api/refund-eligibility", response_model=EligibilityResult)
def check_refund_eligibility(
    body: EligibilityInput,
    session: Annotated[Session, Depends(get_session)],
    kb: KB,
    clock: Annotated[Callable[[], date], Depends(get_clock)],
) -> EligibilityResult:
    return ToolRegistry(session, kb, clock=clock).execute(
        "check_refund_eligibility", body.model_dump()
    )

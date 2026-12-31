from app.execution.schemas import ExecuteRefundInput, ExecutionError, ExecutionResult


def execute_refund(service, session_id: str | None, request: ExecuteRefundInput) -> ExecutionResult:
    # Authorization context comes from backend session authentication, never model arguments.
    if service is None or session_id is None:
        raise ExecutionError("unauthorized", "Authorized execution context required", 403)
    return service.execute(session_id, request)

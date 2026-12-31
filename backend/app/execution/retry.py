import time
from collections.abc import Callable
from dataclasses import dataclass


class TransientFailure(Exception):
    def __init__(self, code="temporary_503"):
        super().__init__(code)
        self.code = code


class RetryExhausted(Exception):
    pass


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay: float = 0.05
    max_delay: float = 0.2
    deadline_seconds: float = 5.0

    def __post_init__(self):
        if (
            self.max_attempts < 1
            or min(self.base_delay, self.max_delay) < 0
            or self.deadline_seconds <= 0
        ):
            raise ValueError("Invalid retry limits")


def retry(
    call: Callable,
    policy: RetryPolicy,
    *,
    clock=time.monotonic,
    sleeper=time.sleep,
    on_retry: Callable,
    remaining_seconds: float | None = None,
):
    deadline = clock() + min(
        policy.deadline_seconds,
        remaining_seconds if remaining_seconds is not None else policy.deadline_seconds,
    )
    for attempt in range(1, policy.max_attempts + 1):
        if clock() >= deadline:
            raise RetryExhausted("execution_deadline")
        started = clock()
        try:
            return call()
        except TransientFailure as exc:
            delay = min(policy.max_delay, policy.base_delay * 2 ** (attempt - 1))
            if attempt == policy.max_attempts or clock() + delay >= deadline:
                raise RetryExhausted(exc.code) from exc
            on_retry(attempt, exc.code, delay, max(0, clock() - started))
            sleeper(delay)
    raise RetryExhausted("attempt_limit")

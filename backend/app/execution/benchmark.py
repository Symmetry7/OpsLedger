"""Measure real local simulated execution and replay on disposable migrated SQLite copies."""

import argparse
import json
import platform
import shutil
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean, median

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db import make_engine
from app.execution.approvals import decide
from app.execution.models import ExecutionState, OperatorSession, SimulatedPayment
from app.execution.operations import ExecutionService
from app.execution.proposals import create_proposal
from app.execution.runtime import Runtime
from app.execution.schemas import ApprovalInput, ExecuteRefundInput, ProposalInput
from app.execution.sessions import create_session
from app.models import AuditEvent, Order, Refund
from app.policies.service import PolicyKnowledgeBase
from app.seed import seed_database

SCENARIOS = (
    ("normal", "ORD-0004", None),
    ("temporary_503", "ORD-CHAOS-503", "recover"),
    ("timeout_after_commit", "ORD-CHAOS-TIMEOUT", "recover"),
    ("confirmed_no_refund_retry", "ORD-CHAOS-TIMEOUT", "before_commit"),
    ("safe_compensation", "ORD-CHAOS-TIMEOUT", "compensate"),
    ("ambiguous_escalation", "ORD-CHAOS-TIMEOUT", "ambiguous"),
    ("503_exhaustion", "ORD-CHAOS-503", "exhaust"),
)


def distribution(values):
    ordered = sorted(values)
    return {
        "mean_ms": round(mean(values), 3),
        "p50_ms": round(median(values), 3),
        "p95_ms": round(ordered[(95 * len(values) + 99) // 100 - 1], 3),
    }


def snapshot(factory, order_id, operation_id):
    with factory() as db:
        order, state = db.get(Order, order_id), db.get(ExecutionState, operation_id)
        payment = db.get(SimulatedPayment, operation_id)
        refunds = list(db.scalars(select(Refund).where(Refund.order_id == order_id)))
        return {
            "order_status": order.status,
            "shipment_statuses": [s.status for s in order.shipments],
            "operation_phase": state.phase,
            "payment_state": payment.state if payment else None,
            "payment_attempts": payment.attempt_count if payment else 0,
            "order_refunds": [
                {"amount_minor": r.amount_minor, "currency": r.currency} for r in refunds
            ],
            "total_refund_rows": db.scalar(select(func.count()).select_from(Refund)),
        }


def trial(database_path, kb, order_id, profile):
    engine = make_engine(f"sqlite:///{database_path.as_posix()}")
    factory = sessionmaker(engine, expire_on_commit=False)
    start, sleep_ms = time.monotonic(), []

    def now():
        return datetime(2026, 12, 30, 10, tzinfo=UTC) + timedelta(seconds=time.monotonic() - start)

    def sleeper(seconds):
        begin = time.perf_counter_ns()
        time.sleep(seconds)
        sleep_ms.append((time.perf_counter_ns() - begin) / 1_000_000)

    runtime = Runtime(factory, kb, now=now, sleeper=sleeper)
    try:
        with factory() as db:
            account_id = db.get(Order, order_id).account_id
        credentials = create_session(runtime, account_id)
        if profile:
            with factory.begin() as db:
                owner = db.get(OperatorSession, credentials.session_id)
                owner.chaos_enabled, owner.chaos_profile = True, profile
        proposal = create_proposal(
            runtime,
            credentials.session_id,
            ProposalInput(
                order_id=order_id,
                reason="chaos_recovery" if profile else "return",
                merchandise_condition="unused",
            ),
        )
        decide(
            runtime,
            credentials.session_id,
            proposal.approval_id,
            ApprovalInput(
                proposal_id=proposal.proposal_id,
                confirmed=True,
                inspection_confirmed=True,
            ),
            approve=True,
        )
        before = snapshot(factory, order_id, proposal.operation_id)
        args = ExecuteRefundInput(
            approved_operation_id=proposal.operation_id, idempotency_key=proposal.idempotency_key
        )
        service = ExecutionService(runtime)
        begin = time.perf_counter_ns()
        result = service.execute(credentials.session_id, args)
        elapsed = (time.perf_counter_ns() - begin) / 1_000_000
        after = snapshot(factory, order_id, proposal.operation_id)
        begin = time.perf_counter_ns()
        assert service.execute(credentials.session_id, args) == result
        replay_ms = (time.perf_counter_ns() - begin) / 1_000_000
        assert snapshot(factory, order_id, proposal.operation_id) == after
        with factory() as db:
            events = list(
                db.scalars(
                    select(AuditEvent).where(AuditEvent.operation_id == proposal.operation_id)
                )
            )
            events.sort(key=lambda e: e.details["sequence"])
        return {
            "execution_ms": elapsed,
            "replay_ms": replay_ms,
            "observed_sleep_ms": sum(sleep_ms),
            "without_sleep_ms": elapsed - sum(sleep_ms),
            "example": {
                "order_id": order_id,
                "outcome": result.status,
                "lookup_attempts": result.lookup_attempts,
                "payment_attempts": result.payment_attempts,
                "scheduled_backoff_ms": result.artificial_backoff_ms,
                "before": before,
                "after": after,
                "events": [e.event_type for e in events],
            },
        }
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.trials <= 50:
        parser.error("Use 1 through 50 trials")
    root = Path(__file__).resolve().parents[3]
    temporary_root = root / "tmp"
    temporary_root.mkdir(exist_ok=True)
    kb, results = PolicyKnowledgeBase(), []
    # All generated/copy/cleanup paths are contained within this workspace's tmp directory.
    with tempfile.TemporaryDirectory(prefix="phase4-benchmark-", dir=temporary_root) as name:
        directory = Path(name).resolve()
        assert directory.parent == temporary_root.resolve()
        template = directory / "template.db"
        url = f"sqlite:///{template.as_posix()}"
        config = Config(str(root / "backend/alembic.ini"))
        config.attributes["database_url"] = url
        command.upgrade(config, "head")
        engine = make_engine(url)
        with Session(engine) as db, db.begin():
            seed_database(db)
        engine.dispose()
        for scenario, order_id, profile in SCENARIOS:
            runs = []
            for i in range(args.trials):
                path = directory / f"{scenario}-{i}.db"
                shutil.copyfile(template, path)
                runs.append(trial(path, kb, order_id, profile))
            results.append(
                {
                    "scenario": scenario,
                    "trials": args.trials,
                    "execution": distribution([r["execution_ms"] for r in runs]),
                    "replay": distribution([r["replay_ms"] for r in runs]),
                    "execution_without_sleep": distribution([r["without_sleep_ms"] for r in runs]),
                    "mean_observed_sleep_ms": round(mean(r["observed_sleep_ms"] for r in runs), 3),
                    "example": runs[0]["example"],
                }
            )
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "platform": platform.platform(),
                "database": "SQLite",
                "clock_base": "2026-12-30T10:00:00Z plus real monotonic elapsed time",
                "llm_calls": 0,
                "external_inference_cost_usd": "0.00",
                "results": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

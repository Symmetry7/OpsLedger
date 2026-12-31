"""Reproducible warm-process timings over an initialized synthetic database (SELECT only)."""

import argparse
import json
import platform
from collections import Counter
from datetime import date
from statistics import mean, median
from time import perf_counter_ns

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import make_engine
from app.models import Order
from app.policies.service import PolicyKnowledgeBase
from app.tools.eligibility import evaluate_eligibility
from app.tools.order_lookup import lookup_order
from app.tools.registry import ToolRegistry
from app.tools.schemas import EligibilityInput, LookupOrderInput


def measure(call, iterations: int) -> dict:
    samples = []
    outcomes = Counter()
    for i in range(iterations):
        start = perf_counter_ns()
        result = call(i)
        samples.append((perf_counter_ns() - start) / 1_000_000)
        outcomes[result.status] += 1
    ordered = sorted(samples)
    # Nearest-rank p95; timings are floats, monetary amounts never are.
    p95_index = (95 * iterations + 99) // 100 - 1
    return {
        "iterations": iterations,
        "mean_ms": round(mean(samples), 6),
        "median_ms": round(median(samples), 6),
        "p95_ms": round(ordered[p95_index], 6),
        "min_ms": round(ordered[0], 6),
        "max_ms": round(ordered[-1], 6),
        "outcomes": dict(sorted(outcomes.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 30))
    parser.add_argument("--iterations", type=int, default=10_000)
    parser.add_argument("--tool-iterations", type=int, default=200)
    args = parser.parse_args()
    if args.iterations < 1 or args.tool_iterations < 1:
        parser.error("Iteration counts must be positive")
    kb = PolicyKnowledgeBase()
    engine = make_engine(Settings().database_url)
    try:
        with Session(engine, autoflush=False) as session:
            ids = tuple(session.scalars(select(Order.id).order_by(Order.id)))
            if not ids:
                parser.error("Initialize and seed a synthetic database first")
            cases = [
                (
                    EligibilityInput(
                        order_id=order_id,
                        reason="return",
                        requested_on=args.as_of,
                        merchandise_condition="unused",
                    ),
                    lookup_order(session, LookupOrderInput(order_id=order_id)).facts,
                )
                for order_id in ids
            ]
            tools = ToolRegistry(session, kb, clock=lambda: args.as_of)

            def pure(i):
                request, facts = cases[i % len(cases)]
                return evaluate_eligibility(request, facts, kb, today=args.as_of)

            def tool(i):
                request, _ = cases[i % len(cases)]
                return tools.execute("check_refund_eligibility", request.model_dump())

            for i in range(200):
                pure(i)
            for i in range(40):
                tool(i)
            print(
                json.dumps(
                    {
                        "python": platform.python_version(),
                        "platform": platform.platform(),
                        "database_dialect": engine.dialect.name,
                        "as_of": args.as_of.isoformat(),
                        "case_count": len(cases),
                        "workload": "all orders sorted; ordinary unused return",
                        "warmup_pure": 200,
                        "warmup_tool": 40,
                        "pure_evaluation": measure(pure, args.iterations),
                        "lookup_and_registry": measure(tool, args.tool_iterations),
                        "llm_calls": 0,
                        "external_inference_cost_usd": "0.00",
                    },
                    indent=2,
                )
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

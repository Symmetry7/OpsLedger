"""Paired Gemini ablation on the identical 15-case dataset, with optional PostHog exposure."""

import argparse
import json
from decimal import Decimal
from pathlib import Path
from statistics import mean, median

from app.evals.runner import evaluate


def usage_summary(report):
    """Observed usage is a lower bound when any attempted generation lacks metadata."""
    cases = report["cases"]
    usage = [u for case in cases for u in case.get("usage", [])]
    complete = len(usage) == report.get("llm_calls", 0)
    estimates = [
        Decimal(u["estimated_cost_usd"]) for u in usage if u.get("estimated_cost_usd") is not None
    ]
    resolved = sum(
        case["passed"] and case.get("statuses", [])[-1:] == ["resolved"] for case in cases
    )
    estimated_total = (
        sum(estimates, Decimal(0)) if complete and len(estimates) == len(usage) else None
    )
    return {
        "generations_with_metadata": len(usage),
        "usage_coverage_complete": complete,
        "observed_input_tokens": sum(u.get("input_tokens") or 0 for u in usage),
        "observed_output_tokens": sum(u.get("output_tokens") or 0 for u in usage),
        "observed_total_tokens": sum(u.get("total_tokens") or 0 for u in usage),
        "observed_estimated_cost_usd": str(sum(estimates, Decimal(0))) if estimates else None,
        "complete_estimated_cost_usd": str(estimated_total)
        if estimated_total is not None
        else None,
        "provider_reported_cost_usd": None,
        "correctly_resolved_financial_tickets": resolved,
        "estimated_cost_per_correctly_resolved_ticket_usd": str(estimated_total / resolved)
        if estimated_total is not None and resolved
        else None,
        "cost_basis": "Configured uncached list-price estimate; not an invoice or free-tier charge",
    }


def compare(models, mode="live", limit=15, max_calls=100):
    results = []
    for model, variant in zip(models, ("low_cost", "high_capability"), strict=True):
        report = evaluate(mode, model, limit, max_calls=max_calls, variant=variant)
        report["usage_summary"] = usage_summary(report)
        measured = [case["duration_ms"] for case in report["cases"] if "duration_ms" in case]
        if measured:
            ordered = sorted(measured)
            report["ticket_latency_ms"] = {
                "mean": mean(measured),
                "p50": median(measured),
                "p95": ordered[(95 * len(ordered) + 99) // 100 - 1],
            }
        results.append({"configured_model": model, "variant": variant, **report})
    complete = all(
        not r.get("blocked")
        and len(r["cases"]) == limit
        and not any(c.get("blocked") for c in r["cases"])
        for r in results
    )
    return {
        "mode": mode,
        "paired_dataset": True,
        "complete": complete,
        "same_instructions_and_limits": len({r.get("instruction_sha256") for r in results}) == 1
        and results[0].get("configuration") == results[1].get("configuration"),
        "results": results,
        "interpretation": (
            "Compare executed live cases only; mock runs test plumbing, not model quality. "
            "No LLM judge or invented statistical significance."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs=2, required=True)
    parser.add_argument("--mode", choices=("mock", "live"), default="live")
    parser.add_argument("--limit", type=int, default=15, choices=range(1, 16))
    parser.add_argument("--max-calls", type=int, default=100, choices=range(1, 201))
    parser.add_argument("--output")
    args = parser.parse_args()
    result = compare(args.models, args.mode, args.limit, args.max_calls)
    if args.output:
        Path(args.output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return (
        0
        if result["complete"] and all(r.get("passed") == args.limit for r in result["results"])
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())

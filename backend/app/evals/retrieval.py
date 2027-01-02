"""Identical-query comparison of real PostgreSQL cosine and FTS RRF; no LLM judge."""

import argparse
import json
import time
from statistics import mean, median

from app.config import Settings
from app.policies.embedding import ASSETS, MODEL_REVISION
from app.policies.postgres import PostgresRetrieval
from app.policies.service import PolicyKnowledgeBase
from app.policies.types import PolicyContext, SearchRequest

QUERIES = [
    ("restocking fee", "POL-ADDENDUM@1.0#ADD-01", {}),
    ("ordinary return window", "POL-REFUND@1.0#RET-01", {}),
    ("premium return window", "POL-TIER@1.0#TIER-01", {"tier": "premium"}),
    ("enterprise restocking fee", "POL-TIER@1.0#TIER-03", {"tier": "enterprise"}),
    ("defective restocking fee", "POL-DEFECT@1.0#DEF-02", {"defective": True}),
    ("germany return window", "POL-REGION@1.0#REG-01", {"region": "DE"}),
    ("refund processing business days", "POL-PROCESS@1.0#PRO-03", {}),
    ("warranty repair replacement", "POL-WARRANTY@1.0#WAR-02", {}),
    ("refund rounding minor units", "POL-PROCESS@1.0#PRO-04", {}),
    ("one refund per order", "POL-PROCESS@1.0#PRO-01", {}),
    ("human confirmation refund", "POL-PROCESS@1.0#PRO-02", {}),
    ("shipment business days", "POL-SHIPPING@1.0#SHP-01", {}),
    ("how long until my money is returned", "POL-PROCESS@1.0#PRO-03", {}),
    ("does a faulty item avoid the handling charge", "POL-DEFECT@1.0#DEF-02", {"defective": True}),
    ("can I return an item after a month", "POL-REFUND@1.0#RET-01", {}),
    ("tax deduction cryptocurrency", None, {}),
    ("weather forecast on the Moon", None, {}),
    ("statutory legal damages", None, {}),
    ("quantum mortgage interest", None, {}),
    ("avian astrophysics orbital mechanics", None, {}),
]
QUERIES += [
    ("what is the handling charge for sending this back", "POL-ADDENDUM@1.0#ADD-01", {}),
    ("my item is faulty, do I pay a return charge", "POL-DEFECT@1.0#DEF-02", {"defective": True}),
    (
        "how many days can a premium customer return an item",
        "POL-TIER@1.0#TIER-01",
        {"tier": "premium"},
    ),
    ("does an enterprise customer pay restocking", "POL-TIER@1.0#TIER-03", {"tier": "enterprise"}),
    ("restokcing fee", "POL-ADDENDUM@1.0#ADD-01", {}),
    ("refnd processing time", "POL-PROCESS@1.0#PRO-03", {}),
    ("retun windo", "POL-REFUND@1.0#RET-01", {}),
    ("mera refund kam kyun hai", "POL-ADDENDUM@1.0#ADD-01", {}),
    ("return kitne din mein kar sakta hoon", "POL-REFUND@1.0#RET-01", {}),
    ("refund kab milega", "POL-PROCESS@1.0#PRO-03", {}),
    ("रिफंड कम क्यों है", "POL-ADDENDUM@1.0#ADD-01", {}),
    ("वापसी की अवधि क्या है", "POL-REFUND@1.0#RET-01", {}),
    ("warranty replacement", "POL-WARRANTY@1.0#WAR-02", {}),
    ("December policy replaces older restocking fee", "POL-ADDENDUM@1.0#ADD-01", {}),
    ("German customer return window", "POL-REGION@1.0#REG-01", {"region": "DE"}),
    ("I already got a partial refund can I refund again", "POL-PROCESS@1.0#PRO-01", {}),
    ("कानूनी मुआवजा और कर", None, {}),
    ("tell me tomorrow's cricket score", None, {}),
    ("how to cook pasta", None, {}),
    ("refund fee and weather forecast", None, {}),
]


# Explicit date/purchase boundaries for the scoped 15 December addendum.
# These supplement the original authored 40; historical reports are preserved.
for as_of, purchased_on, expected in [
    ("2026-12-14", "2026-11-29", "POL-REFUND@1.0#RET-02"),
    ("2026-12-29", "2026-12-15", "POL-REFUND@1.0#RET-03"),
    ("2026-12-30", "2026-12-15", "POL-ADDENDUM@1.0#ADD-01"),
    ("2027-01-14", "2026-12-15", "POL-ADDENDUM@1.0#ADD-01"),
    ("2027-01-15", "2026-12-15", "POL-REFUND@1.0#RET-02"),
    ("2026-12-29", "2026-12-14", "POL-REFUND@1.0#RET-02"),
]:
    QUERIES.append(
        (
            "Late return restocking fee",
            expected,
            {"as_of": as_of, "purchased_on": purchased_on, "tier": "premium"},
        )
    )


def process_memory():
    import os

    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in (
                    "peak_rss",
                    "rss",
                    "peak_pool_paged",
                    "pool_paged",
                    "peak_pool_nonpaged",
                    "pool_nonpaged",
                    "pagefile",
                    "peak_pagefile",
                )
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        current_process = ctypes.windll.kernel32.GetCurrentProcess
        current_process.restype = wintypes.HANDLE
        memory_info = ctypes.windll.psapi.GetProcessMemoryInfo
        memory_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        memory_info.restype = wintypes.BOOL
        if memory_info(current_process(), ctypes.byref(counters), counters.cb):
            return {"rss_bytes": counters.rss, "peak_rss_bytes": counters.peak_rss}
        return {"rss_bytes": None, "peak_rss_bytes": None}
    import resource

    return {
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        "rss_bytes": None,
    }


def evaluate(repeats=5, *, engine=None):
    settings, kb = Settings(), PolicyKnowledgeBase()
    baseline = process_memory()
    started = time.perf_counter()
    if engine is None:
        from app.db import make_engine

        engine = make_engine(settings.database_url)
    index = PostgresRetrieval(engine, kb.chunks, settings.embedding_model_dir)
    kb.retrieval = index
    kb.semantic_min_similarity = settings.semantic_min_similarity
    load_ms = (time.perf_counter() - started) * 1000
    resources = process_memory()
    results = []
    for mode in ("vector", "hybrid"):
        cases, durations, reciprocals, embedding_durations = [], [], [], []
        first_query_durations = []
        for query, expected, overrides in QUERIES:
            context = PolicyContext(
                **(
                    {
                        "as_of": "2026-12-30",
                        "purchased_on": "2026-12-15",
                        "region": "US",
                        "tier": "standard",
                        "status": "delivered",
                        "defective": False,
                        "order_id": "ORD-0004",
                        "chaos_mode": False,
                    }
                    | overrides
                )
            )
            request = SearchRequest(query=query, top_k=3, context=context, mode=mode)
            first_started = time.perf_counter_ns()
            kb.search(request)  # First call for this query/context; no query cache.
            first_query_durations.append((time.perf_counter_ns() - first_started) / 1_000_000)
            for _ in range(repeats):
                start = time.perf_counter_ns()
                response = kb.search(request)
                durations.append((time.perf_counter_ns() - start) / 1_000_000)
                embedding_durations.append(index.last_embedding_ms)
            refs = [r.citation for r in response.results]
            all_refs = refs + [r.citation for r in response.supporting_sections]
            passed = (
                expected in all_refs if expected else response.status == "insufficient_evidence"
            )
            if expected:
                reciprocals.append(1 / (refs.index(expected) + 1) if expected in refs else 0)
            cases.append(
                {
                    "case_id": "retrieval-"
                    + __import__("hashlib")
                    .sha256(json.dumps([query, overrides], sort_keys=True).encode())
                    .hexdigest()[:12],
                    "query": query,
                    "context_overrides": overrides,
                    "expected": expected,
                    "passed": passed,
                    "status": response.status,
                    "citations": refs,
                    "supporting_citations": [r.citation for r in response.supporting_sections],
                    "ranked_evidence": [
                        {
                            "citation": r.citation,
                            "score": r.relevance_score,
                            "semantic_score": r.semantic_score,
                            "fts_score": r.keyword_score,
                        }
                        for r in response.results
                    ],
                }
            )
        ordered = sorted(durations)
        results.append(
            {
                "mode": mode,
                "passed": sum(c["passed"] for c in cases),
                "total": len(cases),
                "recall_at_3": sum(c["expected"] in c["citations"] for c in cases if c["expected"])
                / sum(bool(c["expected"]) for c in cases),
                "mrr_at_3": mean(reciprocals),
                "unsupported_abstention_rate": sum(c["passed"] for c in cases if not c["expected"])
                / sum(not c["expected"] for c in cases),
                "citation_referential_accuracy": sum(
                    all(ref in {c.citation for c in kb.chunks} for ref in c["citations"])
                    for c in cases
                )
                / len(cases),
                "critical_failures": sum(
                    (not c["expected"] and c["status"] != "insufficient_evidence")
                    or any(
                        ref not in {chunk.citation for chunk in kb.chunks} for ref in c["citations"]
                    )
                    for c in cases
                ),
                "critical_failure_definition": "unsupported topic answered or dangling citation",
                "first_query_ms_p50": median(first_query_durations),
                "query_embedding_ms_p50": median(embedding_durations),
                "latency_ms": {
                    "mean": mean(durations),
                    "p50": median(durations),
                    "p95": ordered[(95 * len(ordered) + 99) // 100 - 1],
                },
                "cases": cases,
            }
        )
    return {
        "dataset": (
            f"{len(QUERIES)} authored cases: identical across modes; "
            "typos, Hindi/Hinglish and date boundaries"
        ),
        "repeats": repeats,
        "model_revision": MODEL_REVISION,
        "kb_sha256": __import__("hashlib")
        .sha256(json.dumps(index.expected, sort_keys=True).encode())
        .hexdigest(),
        "sections": len(kb.chunks),
        "model_load_ms": load_ms,
        "vector_bytes": len(kb.chunks) * 384 * 4,
        "model_asset_bytes": sum((settings.embedding_model_dir / p).stat().st_size for p in ASSETS),
        "memory_before": baseline,
        "memory_after": resources,
        "results": results,
        "limitations": (
            "Small authored relevance set; conservative, uncalibrated semantic threshold. "
            "No LLM answer-quality claim."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=5, choices=range(1, 21))
    parser.add_argument("--output")
    args = parser.parse_args()
    result = evaluate(args.repeats)
    if args.output:
        from pathlib import Path

        Path(args.output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

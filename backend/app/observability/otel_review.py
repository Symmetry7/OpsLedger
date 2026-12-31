"""Inactive metadata-only OTel branch for review. No transport, keys or startup wiring.

Only a caller-supplied local processor is used in synthetic tests. A reviewed future
activation can put an official batched PostHog exporter downstream of this boundary.
"""

import hashlib
import re

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, SpanProcessor
from opentelemetry.sdk.util.instrumentation import InstrumentationScope
from opentelemetry.trace import SpanContext, TraceState
from opentelemetry.trace.status import Status

MODELS = frozenset({"gemini-3.1-flash-lite", "gemini-3.6-flash"})
TOOLS = frozenset({"lookup_order", "check_refund_eligibility", "execute_refund", "search_policies"})
COUNTS = frozenset(
    {
        "gen_ai.usage.input_tokens",
        "gen_ai.usage.output_tokens",
        "gen_ai.usage.total_tokens",
        "gen_ai.usage.reasoning_tokens",
        "gen_ai.usage.cache_read.input_tokens",
        "gen_ai.request.max_tokens",
        "opsledger.retry_attempts",
        "opsledger.artificial_backoff_ms",
    }
)
ENUMS = {
    "gen_ai.system": {"gemini", "google", "gcp.gen_ai", "gcp.vertex_ai"},
    "gen_ai.provider.name": {"gemini", "google", "gcp.gen_ai", "gcp.vertex_ai"},
    "gen_ai.operation.name": {"chat", "generate_content", "invoke_agent", "execute_tool"},
    "gen_ai.agent.name": {"opsledger"},
    "gen_ai.tool.name": TOOLS,
    "opsledger.retrieval_mode": {"bm25", "vector", "hybrid"},
    "opsledger.source": {"mock", "live"},
    "opsledger.outcome": {
        "answered",
        "refused",
        "resolved",
        "abstained",
        "recovered",
        "compensated",
        "failed",
        "escalated",
        "rejected",
        "pending",
    },
}


def clean_context(context):
    if context is None:
        return None
    # Retain trace topology, never vendor trace-state values or baggage.
    return SpanContext(
        context.trace_id, context.span_id, context.is_remote, context.trace_flags, TraceState()
    )


def metadata_snapshot(span, *, models=MODELS):
    """New ReadableSpan, with no events/links/content/arbitrary resource attributes."""
    original = span.attributes or {}
    if not any(key.startswith(("gen_ai.", "llm.", "ai.", "traceloop.")) for key in original):
        return None
    attributes = {}
    for key, value in original.items():
        if key in COUNTS and type(value) is int and 0 <= value <= 2000000:
            attributes[key] = value
        elif key in ENUMS and isinstance(value, str) and value in ENUMS[key]:
            attributes[key] = value
        elif (
            key in {"gen_ai.request.model", "gen_ai.response.model"}
            and isinstance(value, str)
            and value in models
        ):
            attributes[key] = value
        elif (
            key in {"opsledger.eval.passed", "opsledger.injection_refused"} and type(value) is bool
        ):
            attributes[key] = value
    for source, target, prefix in (
        ("gcp.vertex.agent.session_id", "gen_ai.conversation.id", "CONV"),
        ("gen_ai.conversation.id", "gen_ai.conversation.id", "CONV"),
        ("opsledger.run_id", "opsledger.run_hash", "AR"),
    ):
        value = original.get(source)
        if isinstance(value, str) and re.fullmatch(prefix + r"-[0-9a-f]{32}", value):
            attributes[target] = hashlib.sha256(value.encode()).hexdigest()
    name = "gen_ai.metadata"
    if "gen_ai.request.model" in attributes:
        name = "gen_ai.generate_content"
    elif "gen_ai.tool.name" in attributes:
        name = "gen_ai.execute_tool"
    return ReadableSpan(
        name=name,
        context=clean_context(span.get_span_context()),
        parent=clean_context(span.parent),
        resource=Resource({"service.name": "opsledger"}),
        attributes=attributes,
        events=(),
        links=(),
        kind=span.kind,
        status=Status(span.status.status_code),
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=InstrumentationScope("opsledger.posthog.metadata-review", "1"),
    )


class MetadataOnlyProcessor(SpanProcessor):
    """Copies before downstream batching; never mutates or replaces existing tracing."""

    def __init__(self, downstream):
        self.downstream = downstream
        self.failures = 0

    def on_end(self, span):
        try:
            copied = metadata_snapshot(span)
            if copied is not None:
                self.downstream.on_end(copied)
        except Exception:
            # Fixed counter only: no raw span, exception text or application failure.
            self.failures += 1

    def force_flush(self, timeout_millis=30000):
        try:
            return self.downstream.force_flush(timeout_millis)
        except Exception:
            self.failures += 1
            return False

    def shutdown(self):
        try:
            self.downstream.shutdown()
        except Exception:
            self.failures += 1

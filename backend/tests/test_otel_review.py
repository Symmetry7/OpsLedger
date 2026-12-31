"""Synthetic, local-only review: no provider, PostHog transport or credentials."""

import json
import socket
import subprocess
import sys

import pytest
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace.status import Status, StatusCode

from app.observability.otel_review import MetadataOnlyProcessor, metadata_snapshot


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refused(*_args, **_kwargs):
        raise AssertionError("Synthetic review attempted network access")

    monkeypatch.setattr(socket.socket, "connect", refused)
    monkeypatch.setattr(socket.socket, "connect_ex", refused)


def fixture_provider():
    original, filtered = InMemorySpanExporter(), InMemorySpanExporter()
    provider = TracerProvider(resource=Resource({"host.name": "synthetic-host"}))
    provider.add_span_processor(SimpleSpanProcessor(original))
    processor = MetadataOnlyProcessor(SimpleSpanProcessor(filtered))
    provider.add_span_processor(processor)
    return provider, original, filtered, processor


def test_copy_drops_all_content_without_mutating_existing_trace_or_global_provider():
    before = trace.get_tracer_provider()
    provider, original, filtered, processor = fixture_provider()
    try:
        tracer = provider.get_tracer("synthetic-sdk")
        with tracer.start_as_current_span("synthetic-sensitive-span-name") as span:
            span.set_attributes(
                {
                    "gen_ai.request.model": "gemini-3.1-flash-lite",
                    "gen_ai.usage.input_tokens": 100,
                    "gen_ai.usage.output_tokens": 20,
                    "gen_ai.input.messages": "synthetic-sensitive-input",
                    "gen_ai.output.messages": "synthetic-sensitive-output",
                    "gen_ai.system_instructions": "synthetic-sensitive-instructions",
                    "gcp.vertex.agent.llm_request": "synthetic-sensitive-ADK-request",
                    "gcp.vertex.agent.tool_response": "synthetic-sensitive-result",
                    "api_key": "synthetic-sensitive-marker",
                    "customer_notes": "synthetic-sensitive-notes",
                    "opsledger.amount_minor": 999999,
                    "gen_ai.conversation.id": "CONV-" + "a" * 32,
                    "opsledger.run_id": "AR-" + "b" * 32,
                }
            )
            span.add_event("synthetic-sensitive-event", {"raw": "synthetic-sensitive-data"})
            span.set_status(Status(StatusCode.ERROR, "synthetic-sensitive-error"))
        raw, safe = original.get_finished_spans()[0], filtered.get_finished_spans()[0]
        assert raw.name == "synthetic-sensitive-span-name" and raw.events
        assert raw.attributes["gen_ai.input.messages"] == "synthetic-sensitive-input"
        assert safe.name == "gen_ai.generate_content"
        assert safe.attributes["gen_ai.usage.input_tokens"] == 100
        assert safe.attributes["gen_ai.usage.output_tokens"] == 20
        assert len(safe.attributes["gen_ai.conversation.id"]) == 64
        assert len(safe.attributes["opsledger.run_hash"]) == 64
        assert not safe.events and not safe.links
        assert safe.status.status_code == StatusCode.ERROR and safe.status.description is None
        assert dict(safe.resource.attributes) == {"service.name": "opsledger"}
        assert "synthetic-sensitive" not in safe.to_json()
        assert "CONV-" not in safe.to_json() and "AR-" not in safe.to_json()
        assert safe.context.trace_id == raw.context.trace_id
        assert processor.failures == 0
        assert trace.get_tracer_provider() is before
    finally:
        provider.shutdown()


@pytest.mark.parametrize("value", [-1, True, "100", 2000001, 1.5])
def test_token_attributes_reject_non_counts(value):
    provider, original, filtered, _ = fixture_provider()
    try:
        with provider.get_tracer("synthetic").start_as_current_span("call") as span:
            span.set_attribute("gen_ai.usage.input_tokens", value)
        assert "gen_ai.usage.input_tokens" not in filtered.get_finished_spans()[0].attributes
        assert original.get_finished_spans()
    finally:
        provider.shutdown()


@pytest.mark.parametrize("name", ["http.request", "db.query", "secret-in-span-name"])
def test_non_ai_spans_do_not_enter_the_posthog_branch(name):
    provider, original, filtered, _ = fixture_provider()
    try:
        with provider.get_tracer("synthetic").start_as_current_span(name):
            pass
        assert len(original.get_finished_spans()) == 1
        assert not filtered.get_finished_spans()
    finally:
        provider.shutdown()


def test_tool_and_outcome_allowlist_does_not_accept_free_text_or_identifiers():
    provider, _, filtered, _ = fixture_provider()
    try:
        with provider.get_tracer("synthetic").start_as_current_span("execute") as span:
            span.set_attributes(
                {
                    "gen_ai.tool.name": "execute_refund",
                    "opsledger.outcome": "recovered",
                    "opsledger.eval.passed": True,
                    "opsledger.source": "mock",
                    "gen_ai.response.model": "unreviewed-model",
                    "gen_ai.tool.call.arguments": "synthetic-sensitive-arguments",
                    "gen_ai.conversation.id": "private@example.invalid",
                }
            )
        safe = filtered.get_finished_spans()[0]
        assert safe.name == "gen_ai.execute_tool"
        assert safe.attributes["opsledger.outcome"] == "recovered"
        assert safe.attributes["opsledger.eval.passed"] is True
        assert "gen_ai.response.model" not in safe.attributes
        assert "gen_ai.conversation.id" not in safe.attributes
        assert "synthetic-sensitive" not in safe.to_json()
    finally:
        provider.shutdown()


def test_downstream_outage_does_not_raise_or_log_raw_span(capsys):
    class Broken:
        def on_end(self, _span):
            raise RuntimeError("synthetic-sensitive-outage")

        def force_flush(self, _timeout):
            raise RuntimeError("synthetic-sensitive-outage")

        def shutdown(self):
            raise RuntimeError("synthetic-sensitive-outage")

    provider = TracerProvider()
    processor = MetadataOnlyProcessor(Broken())
    provider.add_span_processor(processor)
    with provider.get_tracer("synthetic").start_as_current_span("call") as span:
        span.set_attribute("gen_ai.request.model", "gemini-3.1-flash-lite")
    assert processor.failures == 1 and not processor.force_flush(1)
    provider.shutdown()
    assert processor.failures == 3
    assert "synthetic-sensitive" not in json.dumps(capsys.readouterr()._asdict())


def test_snapshot_treats_unknown_fields_as_absent():
    provider, original, _, _ = fixture_provider()
    try:
        with provider.get_tracer("synthetic").start_as_current_span("call") as span:
            span.set_attribute("gen_ai.request.model", ("unsupported", "values"))
        safe = metadata_snapshot(original.get_finished_spans()[0])
        assert "gen_ai.request.model" not in safe.attributes
    finally:
        provider.shutdown()


def test_parent_topology_survives_but_vendor_trace_state_does_not():
    from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags, TraceState

    parent = SpanContext(
        1234, 5678, True, TraceFlags(1), TraceState([("vendor", "synthetic-sensitive-context")])
    )
    context = trace.set_span_in_context(NonRecordingSpan(parent))
    provider, _, filtered, _ = fixture_provider()
    try:
        with provider.get_tracer("synthetic").start_as_current_span(
            "call", context=context
        ) as span:
            span.set_attribute("gen_ai.request.model", "gemini-3.1-flash-lite")
        safe = filtered.get_finished_spans()[0]
        assert safe.parent.trace_id == 1234 and safe.parent.span_id == 5678
        assert not safe.parent.trace_state and not safe.context.trace_state
    finally:
        provider.shutdown()


def test_actual_adk_emits_synthetic_spans_without_changing_parent_process_tracing():
    before = trace.get_tracer_provider()
    code = """
import asyncio,json,socket
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from app.observability.otel_review import MetadataOnlyProcessor
from app.llm.provider import configure_sdk_logging
configure_sdk_logging()
# Windows initializes an internal socketpair when creating its event loop.
# Create that local mechanism before forbidding network use by the SDK probe.
loop=asyncio.new_event_loop()
def no_network(*args, **kwargs): raise AssertionError('network forbidden')
socket.socket.connect=no_network
socket.socket.connect_ex=no_network
raw,safe=InMemorySpanExporter(),InMemorySpanExporter()
p=TracerProvider(); p.add_span_processor(SimpleSpanProcessor(raw))
p.add_span_processor(MetadataOnlyProcessor(SimpleSpanProcessor(safe)))
trace.set_tracer_provider(p)
from google.adk.agents import LlmAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from app.evals.mock_provider import ScriptedModel
async def run():
    service=InMemorySessionService()
    await service.create_session(app_name='synthetic',user_id='synthetic',session_id='synthetic')
    agent=LlmAgent(name='opsledger',model=ScriptedModel([]),instruction='Synthetic local review')
    runner=Runner(app_name='synthetic',agent=agent,session_service=service)
    async for event in runner.run_async(user_id='synthetic',session_id='synthetic',
        new_message=types.Content(role='user',parts=[types.Part(text='Synthetic input')])): pass
loop.run_until_complete(run()); loop.close(); p.force_flush()
print(json.dumps({'raw_spans':len(raw.get_finished_spans()),'safe_spans':len(safe.get_finished_spans()),
 'safe_attribute_keys':sorted({k for s in safe.get_finished_spans() for k in s.attributes}),
 'raw_attribute_keys':sorted({k for s in raw.get_finished_spans() for k in s.attributes}),
 'raw_content_attribute_seen':any('gcp.vertex.agent.llm_request' in s.attributes
    for s in raw.get_finished_spans()),
 'all_events_removed':all(not s.events for s in safe.get_finished_spans())}))
p.shutdown()
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, "Synthetic SDK probe failed; no real exporter was used"
    observed = json.loads(result.stdout)
    assert observed["raw_spans"] > 0 and observed["safe_spans"] > 0
    assert observed["all_events_removed"]
    assert "gcp.vertex.agent.llm_request" not in observed["safe_attribute_keys"]
    assert trace.get_tracer_provider() is before

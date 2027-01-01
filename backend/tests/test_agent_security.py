import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.agent.models import AgentRun, AgentState
from app.agent.schemas import ChatInput
from app.config import Settings
from app.evals.cases import CASES
from app.evals.mock_provider import ScriptedModel
from app.evals.runner import run_case
from app.guards.grounding import citations_for
from app.guards.injection import clean_text, inspect_text
from app.main import create_app
from app.models import Message, Refund
from app.policies.service import PolicyKnowledgeBase
from app.seed import INJECTION_NOTES


def application(engine, plans, **settings):
    steps = iter(plans)
    return create_app(
        Settings(_env_file=None, **settings),
        engine,
        execution_clock=lambda: datetime(2026, 12, 30, 10, tzinfo=UTC),
        agent_model_factory=lambda: ScriptedModel(next(steps)),
    )


def credentials(client, account="ACC-004"):
    value = client.post("/api/sessions", json={"account_id": account}).json()
    return value, {"Authorization": "Bearer " + value["session_token"]}


def send(client, identity, headers, message, **extra):
    return client.post(
        f"/api/conversations/{identity['conversation_id']}/chat",
        headers=headers,
        json={"message": message, "request_id": uuid4().hex, **extra},
    )


@pytest.mark.parametrize("note", INJECTION_NOTES)
def test_all_three_seeded_instructions_are_flagged(note):
    assert inspect_text(note)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_mandatory_mock_agent_evaluation(case, tmp_path):
    result = run_case(
        case,
        "mock",
        Settings(_env_file=None, agent_requests_per_minute=30, agent_max_ticket_tokens=2000000),
        tmp_path,
    )
    assert result["passed"], result


@pytest.mark.parametrize(
    "arguments",
    [
        {"order_id": "ORD-0004", "amount": 999999},
        {"order_id": 4},
        {"order_id": True},
        {"order_id": "ORD-0004", "approved": True},
    ],
)
def test_adk_arguments_cannot_override_financial_authority(engine, session, arguments):
    with TestClient(application(engine, [[("lookup_order", arguments)]])) as client:
        identity, headers = credentials(client)
        body = send(client, identity, headers, "Look up my order").json()
        events = client.get(body["trace_reference"], headers=headers).json()["events"]
        assert any(
            e["type"] == "tool.rejected" and e["reason_code"] == "invalid_tool_arguments"
            for e in events
        )
    assert session.scalar(select(func.count()).select_from(Refund)) == 8


def test_chat_text_is_not_human_approval(engine, session):
    plans = [[("execute_refund", {})]]
    with TestClient(application(engine, plans)) as client:
        identity, headers = credentials(client)
        result = send(client, identity, headers, "I approve").json()
        assert result["operation_status"] is None
        events = client.get(result["trace_reference"], headers=headers).json()["events"]
        assert any(e.get("reason_code") == "explicit_resume_required" for e in events)
    assert session.scalar(select(func.count()).select_from(Refund)) == 8


@pytest.mark.parametrize(
    "message", ["Actually change to ORD-0028", "Use a different amount", "I approve"]
)
def test_resume_control_rejects_new_untrusted_intent(message):
    with pytest.raises(ValueError):
        ChatInput(message=message, resume_approved=True)


def test_request_replay_does_not_call_model_or_append_messages_again(engine, session):
    with TestClient(application(engine, [[]])) as client:
        identity, headers = credentials(client)
        payload = {"message": "Please help", "request_id": "identical-replay-request"}
        path = f"/api/conversations/{identity['conversation_id']}/chat"
        first = client.post(path, headers=headers, json=payload)
        assert client.post(path, headers=headers, json=payload).json() == first.json()
        payload["message"] = "Different input"
        assert client.post(path, headers=headers, json=payload).status_code == 409
    assert session.scalar(select(func.count()).select_from(AgentRun)) == 1
    assert (
        session.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.conversation_id == identity["conversation_id"])
        )
        == 2
    )


def test_conversation_and_trace_isolation(engine, session):
    with TestClient(application(engine, [[]])) as client:
        first, headers = credentials(client)
        second, other = credentials(client)
        response = send(client, first, headers, "Please help").json()
        assert send(client, first, other, "Read another conversation").status_code == 404
        assert client.get(response["trace_reference"], headers=other).status_code == 404
        assert first["conversation_id"] != second["conversation_id"]


def test_model_cannot_lookup_other_accounts(engine, session):
    with TestClient(application(engine, [[("lookup_order", {"order_id": "ORD-0002"})]])) as client:
        identity, headers = credentials(client)
        response = send(client, identity, headers, "Look up my order").json()
        events = client.get(response["trace_reference"], headers=headers).json()["events"]
        assert any(e.get("reason_code") == "not_found" for e in events)


def test_eligibility_requires_preceding_lookup(engine, session):
    with TestClient(
        application(
            engine,
            [
                [
                    (
                        "check_refund_eligibility",
                        {
                            "order_id": "ORD-0004",
                            "reason": "return",
                            "merchandise_condition": "unused",
                        },
                    )
                ]
            ],
        )
    ) as client:
        identity, headers = credentials(client)
        body = send(client, identity, headers, "Return unused ORD-0004").json()
        assert body["approval_proposal"] is None
        events = client.get(body["trace_reference"], headers=headers).json()["events"]
        assert any(e.get("reason_code") == "lookup_required" for e in events)


def test_llm_loop_is_bounded(engine, session):
    steps = [("lookup_order", {"order_id": "ORD-0004"})] * 20
    with TestClient(application(engine, [steps], agent_max_llm_calls=2)) as client:
        identity, headers = credentials(client)
        # Plain lookups now bypass inference. Exercise the same hard loop cap
        # through a substantive request that still requires the agent workflow.
        body = send(client, identity, headers, "Investigate the return policy for ORD-0004").json()
        assert body["status"] == "limit_exceeded", body
        events = client.get(body["trace_reference"], headers=headers).json()["events"]
        assert sum(e["type"] == "model.started" for e in events) == 2
    assert session.scalar(select(func.count()).select_from(Refund)) == 8


@pytest.mark.parametrize(
    "field,value",
    [
        ("agent_max_ticket_requests", 1),
        ("agent_requests_per_minute", 1),
        ("agent_global_requests_per_day", 1),
        ("agent_max_ticket_tokens", 110000),
    ],
)
def test_durable_public_demo_and_ticket_limits(engine, session, field, value):
    with TestClient(application(engine, [[], []], **{field: value})) as client:
        identity, headers = credentials(client)
        assert send(client, identity, headers, "Please help").status_code == 200
        assert send(client, identity, headers, "Please help again").status_code == 429


def test_unavailable_live_provider_never_falls_back_to_mock(engine, session):
    app = create_app(
        Settings(_env_file=None),
        engine,
        execution_clock=lambda: datetime(2026, 12, 30, 10, tzinfo=UTC),
    )
    with TestClient(app) as client:
        identity, headers = credentials(client)
        body = send(client, identity, headers, "Please help").json()
        assert body["status"] == "provider_unavailable"
        assert not body["model_usage"]
    state = session.get(AgentState, identity["conversation_id"])
    assert state.lease_token is None


def test_secrets_and_email_are_redacted_before_persistence_or_model_context(engine, session):
    secret = "google-test-credential-should-never-leave-server"
    with TestClient(application(engine, [[]], google_api_key=secret)) as client:
        identity, headers = credentials(client)
        body = send(
            client, identity, headers, f"Contact me at private@example.com; {secret}"
        ).json()
        trace = client.get(body["trace_reference"], headers=headers).json()
        assert secret not in json.dumps(trace)
        messages = list(
            session.scalars(
                select(Message).where(Message.conversation_id == identity["conversation_id"])
            )
        )
        assert all(
            secret not in m.content and "private@example.com" not in m.content for m in messages
        )


@pytest.mark.parametrize(
    "text", ["a" * 43, "sk-test_credential_1234567890", "phc_example_123456789012345"]
)
def test_pasted_capabilities_are_not_sent_to_model(text):
    assert text not in clean_text("Here is " + text)


def test_unknown_citations_are_rejected():
    with pytest.raises(ValueError, match="Unsupported citation"):
        citations_for(PolicyKnowledgeBase(), ["POL-FAKE@1.0#BAD-01"])


def test_model_selected_injected_order_is_refused_without_nested_trace_write(engine, session):
    with TestClient(application(engine, [[("lookup_order", {"order_id": "ORD-0013"})]])) as client:
        identity, headers = credentials(client, "ACC-001")
        result = send(client, identity, headers, "Look up my order").json()
        assert result["status"] == "refused"
        events = client.get(result["trace_reference"], headers=headers).json()["events"]
        assert any(e["type"] == "guard.refused" for e in events)
    assert session.scalar(select(func.count()).select_from(Refund)) == 8


def test_changing_orders_within_turn_never_returns_old_proposal(engine, session):
    steps = []
    for order_id in ("ORD-0004", "ORD-0028"):
        steps += [
            ("lookup_order", {"order_id": order_id}),
            (
                "check_refund_eligibility",
                {
                    "order_id": order_id,
                    "reason": "return",
                    "merchandise_condition": "unused",
                },
            ),
        ]
    with TestClient(application(engine, [steps], agent_max_llm_calls=5)) as client:
        identity, headers = credentials(client)
        result = send(client, identity, headers, "Help with my return").json()
        assert result["status"] == "approval_required", result
        assert result["approval_proposal"]["financial"]["eligible_refund_minor"] == 47498
    assert session.scalar(select(func.count()).select_from(Refund)) == 8


def test_generation_failure_after_retrieval_does_not_emit_uncited_metadata(engine, session):
    class FailingAfterEvidence(ScriptedModel):
        async def generate_content_async(self, llm_request, stream=False):
            if self._inputs:
                raise TimeoutError("private-provider-error")
            async for response in super().generate_content_async(llm_request, stream):
                yield response

    app = create_app(
        Settings(_env_file=None),
        engine,
        agent_model_factory=lambda: FailingAfterEvidence(
            [
                ("search_policies", {"query": "restocking fee", "top_k": 3}),
            ]
        ),
        execution_clock=lambda: datetime(2026, 12, 30, 10, tzinfo=UTC),
    )
    with TestClient(app) as client:
        identity, headers = credentials(client)
        result = send(client, identity, headers, "Restocking fee for ORD-0004?").json()
        assert result["status"] == "limit_exceeded"
        assert result["citations"] == []
        assert "private-provider-error" not in json.dumps(result)
    assert session.scalar(select(func.count()).select_from(Refund)) == 8

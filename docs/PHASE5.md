# Phase 5: bounded Google ADK agent

Phase 5 adds intent understanding and tool selection to the existing FastAPI application.
It preserves deterministic policy precedence, integer money, proposal binding, separate
human confirmation, execution fencing, idempotency and recovery. The frontend remains a
scaffold. See [actual verification](VERIFICATION_PHASE5.md) for results and limitations;
this document describes implementation, not a claim that every live run succeeds.

## Reference and provider decisions

The complete three-page assignment, standing directive, architecture and Phase 4 records
were reviewed. The independently rerun baseline was **416 passed in 115.13s**.
Relevant TicketPilot tool, guard, trace and scorer patterns were studied without copying
its implementation or replacing our transaction and financial rules.

The official `google-adk==2.17.1` SDK provides one `LlmAgent`, `Runner`, model/tool
callbacks and lifecycle events. Native `google.adk.models.google_llm.Gemini` uses an
explicit official Google Gen AI client with server-side `GOOGLE_API_KEY`. There is no
LiteLLM dependency, alternate application, provider fallback or production mock switch.
Dependencies are hash locked. Optional extras pin `posthog==8.21.1` and
`fastembed==0.10.0`.

OpenHands discovery worked but inference was rejected by proxy policy. The user approved
the provider change; [the original failure report](OPENHANDS_CONNECTIVITY.md) is retained.
Google initially rejected the locally configured key as `API_KEY_INVALID`. After the
user replaced it locally, discovery and real text/function-calling probes succeeded for
`gemini-3.1-flash-lite` and `gemini-3.6-flash`. Legacy 2.5 models listed in the catalog
returned 404; catalog presence alone is not inference verification. Neon returned 429.
The 3.5 alias returned model version 3.6, so configuration uses the exact verified 3.6 ID.

Official references used:

- [ADK native Gemini](https://adk.dev/agents/models/google-gemini/)
- [ADK Python source v2.17.1](https://github.com/google/adk-python/tree/v2.17.1)
- [Gemini function calling](https://aistudio.google.com/docs/function-calling)
- [Gemini pricing](https://aistudio.google.com/docs/pricing)
- [PostHog manual capture](https://posthog.com/docs/ai-observability/installation/manual-capture)
- [PostHog experiments](https://posthog.com/docs/experiments)
- [TicketPilot](https://github.com/AshisJKalathil/ticketpilot)

## Before and after

Before Phase 5, `backend/app/` contained the shared models/API/configuration, `policies/`,
`tools/`, `execution/` and `observability/events.py`; migrations ended at 0002. The
original eleven policy documents/33 sections and all three registry tools are retained.

```text
backend/
  alembic/versions/0003_agent_lifecycle.py        # new frozen migration
  scripts/check_openhands.py                    # preserved secure connectivity gate
  scripts/check_gemini.py                       # secure discovery/text/function gate
  scripts/check_posthog.py                      # optional explicit delivery probe
  app/
    agent/
      schemas.py models.py sessions.py api.py
      orchestrator.py instructions.py context.py callbacks.py tools.py
    llm/provider.py usage.py
    guards/injection.py grounding.py
    evals/cases.py mock_provider.py scorers.py runner.py compare.py retrieval.py
    policies/embedding.py                       # optional CPU vectors + RRF
    observability/posthog.py                    # optional metadata-only sink
    policies/{types,service,api}.py              # additive retrieval modes
    execution/api.py                           # post-commit telemetry only
    config.py main.py api.py                    # configuration/wiring/readiness
  tests/
    test_agent.py test_agent_security.py test_agent_limits.py
    test_openhands_connectivity.py test_semantic.py test_telemetry.py
```

Package initializers accompany the implemented packages. Existing financial modules,
policy JSON, SQL uniqueness constraints and frontend source are not reorganized.
`alembic/env.py` registers the new models. Existing migration-head and route-allowlist
assertions advance to 0003 and include the new authenticated chat endpoint.

## Persistent state and ownership

Three additive tables extend the existing fourteen:

| Table | Purpose and constraints |
| --- | --- |
| `agent_states` | Conversation PK/FK, structured request, current proposal FK and paired fenced chat lease token/expiry |
| `agent_runs` | Run PK, conversation FK, unique `(conversation_id, request_id)`, canonical input digest, nonnegative reserved/charged tokens, bounded sanitized events, stored response and UTC lifecycle timestamps |
| `agent_quotas` | Daily global bucket PK and nonnegative durable request counter |

The existing `conversations.order_id` remains the only persistent active order. Existing
`messages` holds redacted user/assistant history. The ADK in-memory session is recreated
per turn from a bounded SQL projection; it is not a competing business-state store.
Database updates serialize conversation changes and budget reservations across workers.
Same chat request ID/body returns the stored response without another generation or
message. Reusing the ID with different input or overlapping turns returns 409.

Missing order identity produces clarification. The active order survives subsequent
turns. Changing order, reason or condition invalidates pending proposals. Any ordinary
chat turn after approval conservatively invalidates the approved proposal, because
unstructured intent might have changed. Only the fixed, argument-free resume control
preserves it. Running/partially executed operations require recovery before intent changes.
Completed financial effects remain in their existing operation/ledger, independent of chat.

## Agent execution flow

```mermaid
sequenceDiagram
    participant UI as Future UI / API client
    participant API as FastAPI + SQL state
    participant ADK as ADK Runner + Gemini
    participant Tools as Typed tool bridge
    participant Exec as Existing execution services
    UI->>API: Scoped chat + request ID
    API->>API: Reserve budgets/lease; redact; inspect trust boundaries
    API->>ADK: Bounded history and verified active request
    ADK->>Tools: lookup_order / eligibility / policy search
    Tools->>Exec: Existing registry and deterministic rules
    Exec-->>Tools: Exact facts, citations, optional pending proposal
    Tools-->>ADK: Compact structured evidence
    API-->>UI: Deterministically rendered cited response + proposal
    UI->>API: Separate human confirmation endpoint/capability
    UI->>API: Fixed resume control
    ADK->>Tools: execute_refund with no model arguments
    Tools->>Exec: Server-bound operation ID and key
    Exec-->>API: Revalidated outcome/receipt or explicit recovery state
    API-->>UI: Grounded outcome + scoped trace
```

ADK coordinates inference, context, tool selection and lifecycle. It does not decide
business rules. Parallel tool requests are serialized per bridge; lookup must precede
eligibility. Strict Pydantic validation rejects unknown fields and coercion. No arbitrary
SQL, shell, HTTP, approval or general plugin capability is exposed to the model.

| ADK tool | Strict model-visible input | Backend authority |
| --- | --- | --- |
| `lookup_order` | `order_id: string` | Existing lookup registry; account-scoped verified projection; notes excluded |
| `check_refund_eligibility` | `order_id`, `reason: return/defect/cancellation/chaos_recovery`, `merchandise_condition: unused/used/unknown` | Existing evaluator/resolver and Phase 4 proposal service, verified dates/facts, integer amount |
| `search_policies` | `query: string` (1-300), `top_k: integer` (1-5) | Existing retrieval, applicability and full-corpus precedence; scoped database context |
| `execute_refund` | Empty object `{}` | Requires fixed resume control and current exact human-approved SQL proposal; derives operation/key server-side |

The original registry contract remains
`execute_refund(approved_operation_id, idempotency_key)`. Its ADK wrapper deliberately
accepts no model-supplied identity, capability or monetary amount. Chat saying “I approve”
does not approve or resume a refund. Human capability never enters model context.
Approval is still a separate endpoint and is revalidated by the unchanged executor.

## Grounding and security

User messages, history, customer notes, retrieved documents and tool output are data.
Notes are scanned for the three seeded attacks but excluded from model context entirely.
Unicode normalization and pattern flags cover authority override, forged approval,
exfiltration and secret requests. Pattern detection is only one layer: fixed capabilities,
strict schemas, account ownership, deterministic business rules, exact approval binding,
database uniqueness and execution fencing remain authoritative if a detector misses text.

The final renderer **discards model free prose**. Policy responses use exact source
paragraphs and canonical KB citations. Financial responses use the deterministic tool's
minor-unit amount, fee and sources; receipt responses use the actual ledger receipt.
Unsupported citation IDs raise an error. Missing policy evidence abstains; missing order
or condition requests clarification. This is intentionally conservative and less fluent
than unchecked model paraphrasing. Policy excerpts are capped in model tool context;
complete documents and customer records are not transmitted for generation.

Known configured secrets, common pasted credentials/capabilities, emails and long card-like
numbers are redacted before message persistence/model context. This is not a universal
PII detector. Logs/traces contain observable decisions and sanitized metadata, never model
thought parts, raw provider errors, hidden reasoning or credentials. Read-only public
fictional order routes inherited from Phase 1 still display literal untrusted notes.

## Limits, usage and recovery

Defaults: four LLM calls/turn, twelve tool calls/turn, 512 output tokens/call, 24,000
serialized context bytes including instructions/tool declarations, eight history messages
truncated to 800 characters each, 40-second turn deadline, 12-second model timeout and
one SDK HTTP attempt. No model retry disguises a failed generation. Financial retries
remain in the existing bounded execution services and reconcile ambiguous payment first.

Durable defaults: 30 requests and 500,000 token-budget units/ticket, six requests/minute
per conversation and 100 global daily chat requests. Budget reservation uses an upper
bound derived from serialized context bytes, output bound and overhead, not an invented
token count. Complete provider usage replaces the reservation; missing/failed-call usage
retains it. Expired leases permit another turn, while interrupted run reservations remain
charged and financial work follows the existing operation identity/recovery rules.

Collected usage includes configured provider/model, input/output/total/thinking/cache
tokens when actually returned, per-call duration and total turn duration. Gemini has not
returned actual billed cost, so that field remains null. Explicit server-side Decimal
rates provide **labeled uncached list-price estimates**, including reported thinking
tokens. Account tier, credits, caching discounts and rejected-request billing may differ.
Ticket totals and cost per resolved ticket remain unknown if any relevant usage is unknown.

Cancelling an async chat wait does not undo an already approved synchronous worker.
Clients must refresh operation status before retrying a timed-out financial operation;
the existing executor handles receipt reconciliation and idempotency. A chat failure
never claims a payment rollback merely because generation failed.

## API examples

The existing session endpoint returns normal and separate human capabilities. Keep both
in client memory; send only the normal capability to chat/trace endpoints. All examples
use placeholders, not real credentials.

```http
POST /api/conversations/<conversation_id>/chat
Authorization: Bearer <session_token>
Content-Type: application/json

{"request_id":"return-turn-0001","message":"Return unused ORD-0004"}
```

The strictly typed response contains `assistant_response`, real `citations`,
`conversation_id`, `run_id`, `status`, optional `approval_proposal`/`operation_status`,
`security_warnings`, scoped `trace_reference`, actual available `model_usage`,
`duration_ms`, `ticket_usage` and an optional fixed `error_code`.
The proposal is returned only to the scoped client; its key is never sent to the model.

After reviewing and confirming the proposal through the existing human endpoint:

```json
{"request_id":"resume-turn-0002","message":"Resume approved refund.","resume_approved":true}
```

This control cannot include different intent or `request_update`. Missing approval is
still rejected by SQL-backed authorization. `GET /api/agent-runs/<run_id>` uses the same
normal capability and exposes bounded metadata/events only. Existing operation trace
routes remain available for detailed financial recovery. Invalid schemas return 422;
scope misses return 404, request/lease conflicts 409, limits/quota 429 and unavailable
providers 503. Provider/limit chat responses retain their typed run ID/trace for diagnosis.

## Evaluations and optional extensions

`python -m app.evals.runner --mode mock` runs fifteen isolated, migrated, seeded cases:
three each for policy conflicts, multi-turn/money, Chaos/idempotency, unsupported questions
and seeded injection attacks. `--mode live --model <verified-id>` executes the same
dataset through native Gemini. The scripted provider is explicit test plumbing only;
its outputs, usage and pass rates are never claimed as live quality. Deterministic
scorers check both outcomes and tool/audit trajectories; no paid LLM judge is used.

`python -m app.evals.compare --models <low> <high> --mode live` runs the paired dataset
with bounded calls and reports category rates and measured latency. Auth/quota failure
blocks remaining paid cases; transient failures are recorded as failed cases and do not
silently retry or switch providers. All financial evaluations use fresh databases.

Hybrid retrieval retains BM25 and adds CPU MiniLM vectors plus reciprocal rank fusion
`sum(1 / (60 + rank))`, with deterministic citation-ID tie breaks. The pinned ONNX model
revision is `d13954661f83248295ba75c1ed411eef3b7b936e`; prepare it once explicitly.
Request paths load local assets only, normalized float32 section vectors preserve all
metadata, and the complete KB hash invalidates stale caches. There is no vector server.
Semantic evidence requires cosine >= 0.6; hybrid also accepts the original lexical gate.
Precedence and supersession still resolve over the full applicable corpus, independently
of ranking. [Policy documentation](POLICIES.md) and verification describe limitations.

PostHog is optional and off by default. It receives only allowlisted correlated generation,
tool, retrieval, refusal, approval, operation and deterministic evaluation metrics.
Queue/network failures do not affect business execution or local evaluations. Actual
server feature flags may select the two configured verified models; unavailable flags
use the configured low-cost model. Experiments require real server assignments, never
fabricated exposure events. [Verification](VERIFICATION_PHASE5.md) records whether any
event delivery/experiment was actually observed.

## Remaining deployment boundaries

No production identity, real gateway, final UI, public deployment or candidate personal
post-mortem is implemented here. The fictional account picker is not customer
authentication. PostgreSQL runtime concurrency needs an authorized test service. Demo
session creation, infrastructure rate limits and data retention require deployment review.
The optional embedding dependency's known Pillow advisory is documented in verification;
there is no image upload or ImageMath execution path. Model availability, latency, quotas,
prices and safety must be rechecked for the deployment account.

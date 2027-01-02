# Frontend API integration contract

2027-01-02 upgrade candidate: user-entered ID variants normalize through the shared
contract; typed request fields and database lookups remain canonical/scoped. Switching
an existing demo account requires confirmation and creates new capabilities. The client
stores an optional account selection hint; it never establishes backend authorization.
Readiness requires migration 0005. Retrieval modes are exactly `vector` and `hybrid`;
`GET /api/policies/retrieval-status` reports availability and default, and search returns
`retrieval_source` (`postgresql_pgvector`, `offline_test_double`, `not_executed` or
`unknown`). Missing/stale infrastructure returns 503; the Ledger disables unavailable
modes. Legacy phase descriptions below retain their historical context.

Backend OpenAPI at `/openapi.json` and interactive `/docs` are the executable schemas.
The functional implementation is described in [PHASE6.md](PHASE6.md); the newer 4K
design matching request was canceled and no changes from that archive were applied.

## Same-origin deployment contract

Vercel Services sends API/health requests to the existing ASGI application before
frontend routes. Production and Preview use an empty API base; local development
retains the Vite proxy. Responses from API/health prohibit browser/CDN caching.
`GET /api/version` reports sanitized revision/environment metadata. The client rejects
HTML/invalid JSON and mismatched known revisions without retrying financial writes.
The separate human capability header and scoped authorization contract are unchanged.
Part 4 owns visual finishing/video introduction; no guided-tour overlay is permitted.

## Session and trust boundary

First-contact chat creates an unscoped ticket with `POST /api/sessions/support`.
It has no order access until the capability-authenticated
`POST /api/sessions/support/order` receives one canonical, verified synthetic order.
The same conversation is scoped once; the endpoint rejects reassignment of a scoped
ticket. A cross-account change requires a separately confirmed ticket. Conversation
GET returns scoped `active_order`, account ID and per-message citations; stale browser
refreshes cannot overwrite a newer ticket/turn. Unresolved approved refunds block new
substantive chat until execution or reconciliation.

Explicit account-based demos can still create a session with `POST /api/sessions` and
`{"account_id":"ACC-004"}`. The response contains `conversation_id`, expiry, a
`session_token` and a **separate** `human_approval_token`. Existing public order records
provide the synthetic account IDs for an account picker; there is no account login API.
Send `Authorization: Bearer <session_token>` on scoped requests. Human approve/reject and
Chaos configuration additionally require `X-Human-Approval-Token`.

Keep capabilities out of URLs, analytics, model context and console logs. Use a
session-lifetime store, clear on account change/expiry, and never share conversations
between account tabs. These demo capabilities are not production identity verification.
Render all messages and notes as text; do not inject HTML. Customer notes are untrusted.

## Routes available for the required screen

| Need | Endpoint | Contract |
| --- | --- | --- |
| Readiness / liveness | `GET /health`, `GET /health/live` | Readiness checks migration 0005 and DB access; neither promises provider availability. |
| Current session / toggle | `GET /api/sessions/current`, `PUT /api/sessions/chaos` | Toggle body: `{"enabled":true,"profile":"recover","confirmed":true}`; human capability required. |
| Chat | `POST /api/conversations/{conversation_id}/chat` | `ChatInput` to `ChatResponse`; bearer required. |
| Reload history and current proposal | `GET /api/conversations/{conversation_id}?after_sequence=0&limit=50` | `ConversationView`; bearer and originating conversation required, otherwise 404. Limit 1–100. |
| Agent tool/retrieval/model trace | `GET /api/agent-runs/{run_id}` | Use `trace_reference` from a chat response; bearer scoped to the conversation. |
| Approval details | `GET /api/approvals/{approval_id}` | Authoritative proposal and pending/approved/rejected/expired status. |
| Human approval | `POST /api/approvals/{approval_id}/approve` | Proposal ID, `confirmed:true`, and actual `inspection_confirmed` when required. Human capability required. |
| Human rejection | `POST /api/approvals/{approval_id}/reject` | `{"proposal_id":"…","confirmed":true}`; human capability required. |
| Operation / receipt | `GET /api/operations/{operation_id}` | Authoritative phase, approval status, persisted outcome/receipt when available. |
| Financial audit | `GET /api/operations/{operation_id}/trace?after_sequence=0&limit=100` | Ordered audit events; paginate using `next_sequence` (limit 1–200). |
| Orders | `GET /api/orders?limit=50&offset=0`, `GET /api/orders/{order_id}` | Public synthetic data. Detail includes account, shipments, refunds and verified facts. Optional list status filter. |
| Shipments / refunds | `GET /api/shipments?order_id=…`, `GET /api/refunds?order_id=…` | Also support limit/offset and individual ID detail routes. |
| Policy sources | `GET /api/policies`, `GET /api/policies/{document_id}`, `POST /api/policies/search` | Real versioned section IDs; retrieval is not policy precedence. |
| Deterministic eligibility | `POST /api/refund-eligibility` | Existing typed read-only API; see OpenAPI for its request, including order ID. |
| Presets / capabilities | `GET /api/ui/metadata` | Server date, verified fixture/account IDs, configured retrieval modes and model, explicit test-provider label and disabled/unverified PostHog status. No keys. |
| Financial ledger projection | `GET /api/ui/refund-ledger?limit=50&offset=0` | Persisted refund/approval/execution/recovery state; SHA256 key reference only. Historical imports have no inferred recovery phase. |
| Evaluation snapshot | `GET /api/ui/evidence` | Strict typed packaged snapshot, dated and attributed. Not live analytics or a live-model quality claim. |

The conversation reload returns ordered `messages` (ID, sequence, role, text, UTC creation
time), `next_sequence` only when another page exists, optional `active_run` when its
lease is still valid, active order, conversation status,
`current_proposal` from current SQL agent state, and `latest_response` from the last
completed turn. The latter is a **historical snapshot**, including citation/trace/usage
metadata. Always refresh approval/operation endpoints before enabling an action; never
infer approval from old text. A rejected/expired proposal may remain visible for status
display. No GET endpoint creates an approval, charges inference, or executes money.

## Chat and confirmation sequence

1. Send `{"request_id":"ui-turn-0001","message":"Return unused ORD-0004"}`.
   Reuse this exact request ID and body for transport retries. Same-ID changed input is
   rejected; a new intent gets a new ID. Optional `request_update` is a strict
   `{order_id, reason, merchandise_condition}` object. It never accepts refund money.
2. Display `assistant_response`, its inline `[document@version#section]` references and
   structured `citations` (source text, document/section IDs, title, version/date).
   All financial values are integers in currency minor units. Display the backend's
   proposal breakdown; do not recalculate eligibility or fees in the browser.
3. For `approval_required`, load approval details and display exact amount, currency,
   inspection requirement, conditions, expiry and citations. An explicit click submits
   approval with the separate human capability. Chat text `I approve` never approves.
4. The implemented UI executes the approved operation directly through
   `POST /api/refund-executions` with only `approved_operation_id` and the proposal's
   exact bound `idempotency_key`. The backend revalidates approval, authorization,
   eligibility and identity. This uses zero additional LLM calls and accepts no amount.
   The existing ADK resume API also remains supported: a **new** chat request with
   `{"request_id":"ui-resume-0001","message":"Resume approved refund.","resume_approved":true}`.
   Its fixed resume control accepts no changed request details.
5. Poll the operation endpoint when in progress/recoverable or after a network/provider
   error. Refresh order detail, shipments and refunds after any operation outcome.
   Preserve the original operation identity on recovery; never create another refund
   to repair an uncertain result. Direct `/api/refund-executions` remains available to
   the explicit backend client using the proposal's bound operation/key.

Changing order/reason/condition invalidates a pending proposal. An ordinary new chat turn
after approval conservatively invalidates the approved proposal; use the fixed resume
control immediately after confirmation, not another conversational confirmation.

## UI state and errors

`ChatResponse.status`: answered, clarification, approval_required, resolved, abstained,
refused, escalated, provider_unavailable, limit_exceeded or in_progress. Use structured
proposal/operation fields as well as status; a provider failure after a tool can still
carry a persisted proposal/outcome. `model_usage` and `ticket_usage` distinguish unknown
metrics from zero; costs labeled estimated are not a provider bill.

Chat provider/budget failures return typed `ChatResponse` with HTTP 429 or 503 and an
`error_code`/trace reference. Other execution errors use
`{"detail":{"code":"…","message":"…"}}`; validation uses FastAPI's 422 detail list.
401 requires a fresh session; 403 requires the human action capability; 404 hides unknown
or unrelated scoped records; 409 covers stale proposals, incompatible replay and busy
turns. Preserve sanitization: do not display raw SDK errors or automatically retry a
quota/auth failure. CORS permits the configured origins and the two capability headers.

## Preset scenarios and implementation boundary

Use the existing 15 cases in `app/evals/cases.py` as preset data: `ORD-0003`/`ACC-003`
regional conflict; `ORD-0004`/`ACC-004` dated fee and multi-turn return; `ORD-CHAOS-503`/`ACC-003`
and `ORD-CHAOS-TIMEOUT`/`ACC-004` for controlled failure recovery;
`ORD-0011`/`ACC-011`, `ORD-0012`/`ACC-012`, `ORD-0013`/`ACC-001` for note attacks.
Enable Chaos before creating its proposal; the chosen profile is frozen into the operation.
Ordinary returns use reason `return`; the two enabled fixtures alone permit `chaos_recovery`.

Phase 6 can build against these contracts. Public deployment still requires the separate
[deployment gate](DEPLOYMENT.md), browser interaction tests and honest live-model results.

The functional Phase 6 frontend now uses these contracts. Session restoration always
refreshes current SQL proposal/operation state; the historical assistant text cannot
authorize an action. A lost execution response refreshes the existing receipt instead
of issuing a replacement refund. New-ticket confirmation rejects a pending proposal
explicitly; an unresolved approved operation blocks switching tickets.
The proposed 40-case evaluation extension is deferred until after mandatory delivery.

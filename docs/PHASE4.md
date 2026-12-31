# Phase 4: approval-bound execution and recovery

This phase implements the third mandatory tool and fictional service execution with zero
LLM calls. All three assignment pages, architecture, PHASE3.md, VERIFICATION_PHASE3.md,
existing policy/database/tool contracts and relevant TicketPilot sources were reviewed.
The independently rerun baseline was **330 passed in 33.23s**. Existing tests remain;
inventory, schema-head, tool-count and route allowlist assertions were extended for the
new versioned policy, migration and explicitly authorized endpoints.

## Decisions and boundaries

- Keep the existing eligibility engine, integer rounding, relational models and all
  original uniqueness constraints. Normal proposals use the Phase 3 evaluator. The only
  excluded operation during revalidation is the proposal's own durable refund operation.
- Add a fixed-fixture recovery policy explicitly. Both Chaos fixtures are shipped, so
  ordinary eligibility correctly rejects them. Silently bypassing that decision would
  violate the trust boundary. `POL-RECOVERY@1.0`, effective 2026-12-30, authorizes only
  those two shipped IDs with Chaos enabled, verified in-transit evidence and human approval.
  REC-01 authorizes the two-step recovery; REC-02 sets a zero fee and defines safe
  compensation/escalation. Original ten documents and their semantics are unchanged.
  The corpus now has **11 documents and 33 sections**. Scope matching adds `order_id`
  and `chaos_mode`; the existing resolver remains the authority for applicability.
- Store immutable proposal revisions separately from the current approval head. Preserve
  one operation, one current approval, one idempotency record and one ledger refund per
  order. Changing an unexecuted proposal creates a new revision and key, requiring a new
  human decision; it never edits an approved amount silently.
- Use separate ordinary-session and human-approval capabilities. Neither human approval,
  proposal creation nor Chaos configuration is an LLM tool. Executor context is supplied
  by authenticated backend code, never a tool argument. The future UI must keep the human
  capability outside model inputs and tool context.
- Separate service commits from local ledger finalization. This creates a real persisted
  partial-state boundary: the simulated provider may have committed while no refund
  ledger row exists. Reconciliation reads that service journal before any payment retry.
  A success response without corresponding persisted state is never used as recovery.
- Use database row locks, conditional updates, unique constraints and a fenced execution
  lease. No in-memory lock is required for correctness. Transactions close before sleeps;
  a regression test checks that no database connection is checked out during backoff.

The reference study used TicketPilot commit
[`4e79978ae58fbe245f10c3f0c716d857030bcb89`](https://github.com/AshisJKalathil/ticketpilot/tree/4e79978ae58fbe245f10c3f0c716d857030bcb89).
Useful ideas from approvals.py, checkpoint.py, retry.py and tools/registry.py were explicit
approval previews, durable per-step checkpoints, bounded classified retries and validated
tool boundaries. OpsLedger's implementation is independently written; no source was copied.
Its integer arithmetic, full-corpus precedence and stronger database uniqueness remain.
The reference's [MIT license](https://github.com/AshisJKalathil/ticketpilot/blob/4e79978ae58fbe245f10c3f0c716d857030bcb89/LICENSE)
was examined; no copied source requiring additional attribution was introduced.

## Updated structure

Before Phase 4, the relevant backend structure was:

```text
backend/
  alembic/versions/0001_initial_relational_foundation.py
  app/
    api.py / main.py / models.py / schemas.py / db.py / config.py / seed.py
    policies/ (ingestion, BM25, resolver, API, ten documents)
    tools/ (schemas, registry, order lookup, eligibility, API, benchmark)
  tests/ (database, seed, API, policies, policy API, eligibility, tools, eligibility API)
```

Existing Phase 1-3 modules, migration 0001 and tests remain. New application files:

```text
backend/
  alembic/versions/0002_approval_execution.py
  app/
    execution/
      __init__.py
      schemas.py       strict HTTP, proposal, execution, receipt and trace contracts
      models.py        four new relational tables
      sessions.py      bounded demo sessions and separate human capability
      proposals.py     eligibility binding, immutable revisions, fingerprints, previews
      approvals.py     atomic human approval/rejection
      state.py         explicit transitions, database locking and lease fencing
      operations.py    execution coordinator and ledger finalization
      idempotency.py   canonical proposal fingerprint
      services.py      separately committed simulated lookup/shipment/refund services
      retry.py         classified bounded retry, deadline, injected clocks/sleeper
      chaos.py         deterministic fault profiles for fixed fixtures
      recovery.py      confirmed-safe payment void and shipment restoration
      runtime.py       explicit database, policy and clock dependencies
      api.py           capability-scoped endpoints
      benchmark.py     disposable-database scenarios and measured timings
    observability/
      __init__.py
      events.py        sanitized, ordered operation events
    tools/refund_executor.py
  tests/
    test_execution.py
    test_execution_api.py
docs/PHASE4.md
docs/VERIFICATION_PHASE4.md
```

Modified application files: `main.py` (runtime/router/error handler/CORS headers), `api.py`
(readiness requires migration 0002), `tools/registry.py` (third tool and backend authority),
`policies/types.py` and `precedence.py` (new explicitly scoped recovery keys). Added
`policies/documents/POL-RECOVERY.json`. Alembic env registers new metadata. Conftest adds
an isolated fixed-clock execution fixture. Existing test assertions change only for the
new schema, inventory, catalog and exact route allowlist. README, architecture, policies,
checklist and verification index are updated. Dependencies, locks, `.env.example`, seed
data and frontend source are unchanged. No empty future-phase packages were created.

## Persistence and proposal immutability

Migration 0002 adds these tables without modifying the ten existing table definitions:

| Table | Purpose and principal constraints |
| --- | --- |
| `operator_sessions` | Conversation FK/UQ; unique session/human capability digests; creation/expiry; Chaos setting |
| `refund_proposals` | Operation/session FKs; `UNIQUE(operation_id, revision)`; exact JSON payload, fingerprint, creation/expiry |
| `execution_states` | Operation PK/FK; current proposal FK/UQ; constrained phase; frozen Chaos profile; paired lease token/expiry; original deadline; durable lookup/resume counters; backoff total; before/after shipment snapshot |
| `simulated_payments` | Operation PK/FK; order UQ; composite operation/order FK; composite order/paid-total/currency FK; positive integer amount bounded by original total; constrained service state/receipt consistency; durable attempts and receipt reference |

The proposal fingerprint covers order facts, conversation/session, operation/proposal ID,
revision, exact amount/currency, UTC evaluation date, policy citations/rules/content digest,
required conditions/inspection flag, Chaos profile, creation and expiration. Proposal
payloads omit customer notes and unnecessary personal data. ORM updates to proposal rows
are refused; new versions append rows. Fingerprints and bindings detect drift or direct
database tampering before execution. This is application immutability, not protection
against an administrator who can rewrite every table and digest.

`PendingApproval` remains the current approval head. `policy_reference` binds the exact
proposal ID and digest; amount, currency and expiry must also match. Older proposal rows
and audit decisions remain when the head changes. Approve/reject requests must identify
the current proposal ID, preventing an old confirmation click from approving a revised
amount. Server-generated keys rotate only before any service attempt. Executed or partial
operations cannot be replaced with a fresh operation or proposal to bypass recovery.

## Approval and authorization

`POST /api/sessions` creates a fictional operator session and an open conversation for a
seeded account. It returns two random capabilities once: `session_token` and
`human_approval_token`. Only SHA-256 digests are stored. Sessions last one hour; proposals
last fifteen minutes. Tokens are redacted from model reprs and omitted from traces.
The normal capability uses `Authorization: Bearer ...`; human endpoints additionally
require `X-Human-Approval-Token`. Capability comparison is constant-time where applicable.

The account selected at session creation is not real identity verification. This is an
unauthenticated fictional demo, not authorization for real customer data. Nevertheless,
an operation belongs to its exact originating session/conversation: another session,
including one selecting the same account, cannot approve, inspect its trace or execute it.

Approval requires a pending, unexpired, intact current proposal and explicit
`confirmed: true`. Ordinary unused returns also require the human's
`inspection_confirmed: true`; `requires_inspection` is a structured backend field, not a
decision parsed from English text. It records a demo operator's attestation, not an
independent warehouse inspection integration. Verified defects need no ordinary-unused
inspection. Rejection requires separate confirmation and never executes a business change.
Duplicate current approval clicks return the same approval; atomic state transition and
database locking prevent two decisions. Expired/stale approvals require a fresh proposal.

Before claiming execution and again immediately before either business side effect,
revalidate current facts, eligibility, policy contents, exact financial proposal, live
approval and deadline. A UTC day change conservatively invalidates an unexecuted proposal.
Once a provider receipt exists, recording that already-approved payment is reconciliation,
not a new payment: it may finish after proposal expiry without changing its amount.

Control-plane records (session, proposal, decision, execution checkpoint and audit) are
written by their explicit capability-scoped endpoints. Business shipment/payment changes
require the separately recorded human approval; creating an approval record does not
recursively require another approval record.

## Third typed tool

```text
execute_refund(
    approved_operation_id: nonempty str, max 40,
    idempotency_key: str, length 16..128
) -> ExecutionResult
```

Extra fields and coercion are forbidden. There is no amount, currency, approval flag,
policy override or database command argument. The fixed catalog marks this tool
`read_only=false, requires_approval=true`; lookup and eligibility remain read-only.
Registry output is revalidated. Approval functions are absent from the catalog.

`ExecutionResult` supplies operation/conversation IDs, status, phase, summary, optional
typed receipt, durable lookup/payment attempts and artificial backoff milliseconds.
Statuses are `succeeded`, `recovered`, `compensated`, `failed`, `escalated`, `in_progress`,
and `recoverable`. Only succeeded/recovered results have a receipt. Receipts contain
refund/order IDs, integer amount, currency, simulated provider reference and ledger
creation timestamp. Terminal results are durably stored in the idempotency record.

## State machine and transaction boundaries

```mermaid
stateDiagram-v2
    [*] --> awaiting_approval
    awaiting_approval --> approved: human confirmation
    awaiting_approval --> rejected
    awaiting_approval --> expired
    awaiting_approval --> stale
    approved --> validating: claim lease and revalidate
    approved --> stale
    approved --> expired
    validating --> validated: backend available
    validating --> escalated: retry/deadline exhausted
    validated --> cancelled: approved fixed-fixture recovery
    validated --> payment_pending: ordinary return
    cancelled --> payment_pending
    payment_pending --> succeeded: receipt and ledger
    payment_pending --> reconciling: timeout
    reconciling --> recovered: committed receipt finalized
    reconciling --> payment_pending: confirmed absent, bounded retry
    reconciling --> compensated: absent, void payment and restore shipment
    reconciling --> escalated: unknown/conflicting outcome
    payment_pending --> failed: confirmed failure without partial shipment change
```

`state.py` defines all legal transitions, including failure exits omitted from the diagram
for readability. Terminal states do not restart automatically. A new unexecuted revision
can reset rejected/expired/stale state to awaiting approval only while no provider intent
exists. The original `operations.status` remains its coarse five-state contract; for
example recovered maps to succeeded, compensated maps to failed. `execution_states.phase`
is the detailed source of execution progress.

1. Reserve proposal, approval head, operation identity, key and audit atomically.
2. Record the separate human decision atomically.
3. Lock and claim the execution row with a random lease token and 30-second expiry.
   A concurrent caller receives `in_progress`; it does not call services. Every service
   mutation locks/checks the current token, lease and phase. A stale worker cannot mutate
   after another worker claims the operation.
4. Commit availability/cancellation/payment checkpoints in separate short transactions.
   Payment intent/receipt and attempts live in the simulated service journal. Shipment
   cancellation records exact verified before/after facts. No transaction spans a sleep.
5. Reconcile provider state before every new payment attempt. A committed receipt is
   finalized; unknown stops; only ready/confirmed-absent may reach another approved write.
6. Atomically insert one refund ledger row, finalize operation state, record audit and
   save the terminal response. If local finalization rolls back, the separate provider
   receipt survives; replay reconciles it without paying again.

The same valid key returns the stored terminal result. Another key is rejected and audited.
A key belonging to another operation cannot authorize this one. Existing order/operation/
refund uniqueness and new provider order uniqueness protect against different-ID races.
Fencing and local service journaling protect multiple threads/processes through database
state; no in-memory lock is the correctness boundary. Live PostgreSQL remains unverified.

## Chaos and recovery

Chaos is frozen into a proposal/operation; later session toggle changes affect future
proposals only. Ordinary lookup/eligibility endpoints retain their prior behavior. The
temporary 503 is in the execution backend lookup/availability stage, recorded as service
status 503; the execution HTTP request returns the eventual structured outcome.

| Fixture/profile | Actual behavior |
| --- | --- |
| ORD-CHAOS-503 / recover | First two backend checks fail 503, third succeeds; approved cancellation/refund settles once |
| ORD-CHAOS-503 / exhaust | Three backend 503 failures; escalate before cancellation/payment |
| ORD-CHAOS-TIMEOUT / recover | Cancel shipment; provider commits refund then times out; reconcile committed receipt, finalize one ledger row |
| ORD-CHAOS-TIMEOUT / before_commit | Cancel shipment; first attempt confirms absent after timeout; reconcile, back off and retry once with the same operation |
| ORD-CHAOS-TIMEOUT / compensate | Three confirmed-absent attempts; atomically void payment and restore original shipment/order state |
| ORD-CHAOS-TIMEOUT / ambiguous | Cancel shipment; provider outcome remains unknown; no retry/reversal, explicit partial-state escalation |

Retries handle only classified transient failures. There are at most three durable backend
checks and three durable payment attempts, exponential waits of 50 then 100 ms (cap 200
ms), and a five-second original execution budget. The budget gates new business work at
step boundaries and before sleeps; reconciliation/local ledger recording may still be
needed after it expires. It is cooperative, not OS preemption of an in-flight database
driver call. No remote network service exists in this phase. Clocks and sleeper are injected.
Persisted counts and the original deadline do not reset after interruption. Three resumed
runs are allowed; further unresolved local failures escalate instead of looping forever.

Hard interruption leaves a durable checkpoint and lease. After lease expiry, the original
session can retry the same operation/key. Recoverable local exceptions release the lease
and return `recoverable`. Compensation is permitted only after authoritative absence,
with exact unchanged cancellation state and an atomic provider void preventing late
payment. A completed refund is never reversed. A mismatching committed receipt escalates
without inventing a ledger refund. Artificial backoff and actual processing are measured
separately in VERIFICATION_PHASE4.md.

## Endpoint contracts and UI integration

All models forbid unknown request fields. Validation errors are 422. Execution errors use
`{detail: {code, message}}`, normally 409 for business conflicts, 401 for invalid/expired
session, 403 for missing human capability, and 404 for unknown/unrelated resources.

| Endpoint | Capability | Behavior |
| --- | --- | --- |
| POST /api/sessions | none, synthetic demo | `{account_id}` creates scoped session/conversation, returns credentials (201) |
| GET /api/sessions/current | session | Expiry and current Chaos settings |
| PUT /api/sessions/chaos | session + human | `{enabled, profile, confirmed:true}`; typed deterministic profile |
| POST /api/refund-proposals | session | `{order_id, reason, merchandise_condition}`; exact backend proposal (201) |
| GET /api/approvals/{id} | originating session | Current pending/decided proposal details, exact money, citations, expiry, conditions and key |
| POST /api/approvals/{id}/approve | session + human | `{proposal_id, confirmed:true, inspection_confirmed}`; decision only, no payment |
| POST /api/approvals/{id}/reject | session + human | `{proposal_id, confirmed:true}`; rejection only |
| POST /api/refund-executions | session | Exact two-field executor input; execute/resume/replay |
| GET /api/operations/{id} | originating session | Phase, approval status, current proposal and stored outcome/receipt |
| GET /api/operations/{id}/trace | originating session | Ordered sanitized events; `after_sequence` and `limit` (1-200), `next_sequence` cursor |

Reasons are `return`, `defect`, `cancellation`, or explicit `chaos_recovery`; an ordinary
shipped cancellation stays denied. No client request can set refund amount, tier, verified
defect, policy, timestamps or an approved flag. Existing GET orders/refunds endpoints
show committed changes, so the future UI can refresh them after execution. No frontend
design or approval button was implemented.

## Events and security limits

Events include proposal fingerprint/revision, exact amount/currency, applied policies and
rules, human decisions, idempotency hits/conflicts, state transitions, claim expiry,
service 503/availability, shipment cancellation, payment attempts/commit/timeout,
reconciliation, retry stage/count/delay/duration, compensation/escalation, ledger receipt
and final outcome/duration. All correlate through operation and conversation. Per-operation
sequence numbers preserve order even with a fixed test clock. No raw capabilities,
idempotency keys, customer notes, emails, model prompts or private reasoning are logged.

Limits: fictional internal services share a database but commit separately; this is not
proof of real-provider exactly-once behavior. No production identity, tenant login,
warehouse verification, background recovery worker, secret rotation, immutable audit sink,
public rate limits or deployment exists. Expired/lost session capabilities require server
operator assistance for outstanding work; there is no administrative recovery UI. Database
outages can prevent recording a new audit event; persisted checkpoints must be inspected
and resumed after service restoration. SQLite-only concurrency checks do not establish
PostgreSQL runtime correctness or production throughput. A dedicated authorized PostgreSQL
test database was not available. Only synthetic data should be exposed.

## Recommended LLM integration phase

After separate authorization, add a bounded multi-turn orchestrator over the three fixed
tool schemas. Let the model select intent/tools; keep all rules, amounts, approvals and
recovery in these services. Supply only the normal scoped execution capability through
backend context, never human-approval capability. Pause for a real UI confirmation and
resume the exact operation after a human decision. Keep notes/tool text untrusted and
retrieve only relevant policy sections. Bound iterations, tokens, context, timeouts and
retries; collect provider-reported usage and label estimated cost. Add sanitized traces
and separate outcome/trajectory evaluations, including approval-before-mutation and
reconciliation-before-retry. Implement the mandatory 15-case agent evaluation, approved
UI and public deployment in their requested phases. Do not start them automatically.

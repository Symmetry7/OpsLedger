# Architecture

## Updated hosting target after the production hold

One existing free Vercel project will serve React through the CDN and FastAPI through
Python 3.12 using Vercel Services (frontend/ and backend/), with same-origin API calls in Singapore near Neon. Relational state,
pgvector, Vector Search and Hybrid RRF stay in the existing Neon database. Render is
an untouched temporary rollback service. This preparation is separate from preserved
`7bae5a7`; Part 2 is integrated on `release/final-vercel`. Part 4 `fbd367a` is integrated; combined verified Preview remains a release gate. See the
[current deployment direction](DEPLOYMENT.md) and [actual results](VERIFICATION.md).

## Current upgrade candidate — 2027-01-02

Implemented locally; production migration/deployment remain gated by explicit approval.
See [current verification](VERIFICATION.md) for actual results and release limitations.

```mermaid
flowchart LR
    UI[React CDN and conversation workspace on Vercel] --> API[FastAPI Python on Vercel Singapore]
    API --> GUARD[Session ownership and injection checks]
    GUARD --> ROUTE[Normalized IDs and high-confidence intent]
    ROUTE --> DIRECT[Verified status and stateless social replies]
    ROUTE --> ADK[Bounded Gemini ADK structured interpretation]
    ADK --> TOOLS[Six strictly typed adapters]
    TOOLS --> RULES[Deterministic policy and money]
    TOOLS --> RETRIEVE[Vector Search or Hybrid RRF]
    RETRIEVE --> DB[(Neon relational data and pgvector)]
    CORPUS[Authoritative packaged JSON sections] --> INDEX[Explicit incremental embedding ingestion]
    INDEX --> DB
    RULES --> APPROVE[Exact proposal and separate human approval]
    APPROVE --> EXEC[Durable idempotent execution and recovery]
    EXEC --> DB
    DIRECT --> DB
    RULES --> GROUND[Typed evidence and cited template renderer]
    RETRIEVE --> GROUND
```

### Input, interpretation and memory

`app/order_ids.py` and `frontend/src/orderIds.ts` share JSON contract cases. User text
accepts `ORD0009`, `ORD 0009`, `ORD - 0009` and case variants, canonically `ORD-0009`.
Four ASCII digits are required; suffixes, guessed digits and multiple distinct orders
are rejected/clarified. Exact Chaos IDs remain supported. Typed tools require canonical
IDs. Recognition is not ownership evidence: every tool checks the SQL session/account.
The browser prompts before switching an existing demo session to another account,
creating a separate capability; approvals never transfer.

Integrated Part 1 adds `POST /api/sessions/support` for first contact with **no order
authority**. `POST /api/sessions/support/order` atomically scopes that ticket once to
an explicitly supplied canonical synthetic order. It requires the existing capability,
the verified seed marker and expected synthetic account identity. A scoped ticket
cannot select a different account. The original conversation and capabilities survive
first selection; later account changes require a separately confirmed ticket.

High-confidence status/ID requests and social replies avoid inference. Product hints
use bounded token similarity against authorized SQL product names and SKUs; repeated
matching products remain separate order choices. Unknown requests use the existing
bounded ADK/Gemini agent and closed `classify_request` schema. Classification cannot
supply account authority, arbitrary order IDs or approval. `explain_refund` re-evaluates
the saved request without creating proposals or executing money.

`conversations`, bounded `messages` history and existing `agent_states` remain the only
durable conversation store. Migration 0004 adds `agent_states.last_intent`; active order
and original request conditions stay scoped to the conversation. Bare IDs continue a
verified prior policy/return intent when unambiguous, otherwise return a useful summary.
Material changes retain the original stale-proposal invalidation mechanism.
Migration **0005**, directly after 0004, adds nullable JSON `agent_states.pending` for
the outstanding intent, language, condition and order slot. Deterministic support routes
continue missing-ID and condition clarification without another model call. Eligibility
explanations are read-only; only an explicit review/request prepares a proposal, and
human inspection/approval still gates execution. An unresolved approved operation
blocks substantive new chat and remains available for execution/reconciliation.
Conversation responses project scoped order facts without notes; persisted assistant
sequence numbers restore citations. Frontend ticket/turn/refresh revisions discard
stale async results. Readiness/startup require the integrated revision **0005**.

### PostgreSQL policy retrieval

Migration **0004** enables `vector` and adds `policy_embeddings`: stable citation PK,
document/section IDs, policy version/effective date, exact section content, content hash,
model ID/revision, `VECTOR(384)` and indexed timestamp. The pinned ONNX output was
measured as 384 dimensions before defining the migration. SQLite uses JSON storage
for lifecycle tests; it cannot advertise genuine semantic retrieval. No business data
is reset. PostgreSQL unifies relational and vector storage without another service.

Index ingestion is explicit, atomic and idempotent. It accepts only the authoritative
packaged JSON corpus, re-embeds changed content/model revisions and removes only obsolete
derived policy rows. Requests validate corpus hashes/revisions; stale indexes fail closed.
Query and document embeddings share the same pinned MiniLM revision. The assignment,
customer notes and external webpages are never ingested as business policy.

Exact cosine search uses the official pgvector SQLAlchemy integration and parameterized
Psycopg queries. Hybrid executes an independent PostgreSQL `websearch_to_tsquery` /
`ts_rank_cd` ranking and fuses cosine/FTS ranks using `sum(1/(60 + rank))`. Each list
has at most 50 candidates; stable citations deduplicate and break score ties. No ANN
index is justified for 33 sections. FTS is internal to Hybrid, not a third selectable
mode. Modes are exactly `vector` and `hybrid`; Hybrid is the default.

The candidate semantic gate is 0.4, an authored-set heuristic, not a calibrated
confidence probability. Small explicit typo/phrase rewrites help the English model
with supported Hindi/Hinglish questions; unknown/mixed topics remain present. ADK
handles other paraphrases through bounded search-tool inputs. Applicability,
supersession, region, tier and effective dates still resolve against the full corpus,
independently of ranking/top-k. Citations map to preserved authoritative source text.

Natural policy templates consume typed resolver decisions; validated financial
breakdowns supply every amount. Unsupported/unresolved evidence abstains or clarifies.
Unrestricted model prose is discarded. Responses identify PostgreSQL, explicit offline
fixtures or non-execution. `/api/policies/retrieval-status` reports actual readiness;
unavailable retrieval is not advertised and returns an honest 503.

### Ledger and resource boundaries

Only Ledger views receive compact original product photos, clearer headings and
responsive table/detail improvements. Eight 384px WebPs total 43,882 bytes and map to
existing fixture types. They are illustrative, not branded inventory photos. Homepage,
orb rendering, branding and chat layout remain intact. Inactive PostHog UI is removed;
local audit traces and historical evidence remain. External telemetry remains disabled.

The embedding runtime uses one CPU thread and a bounded inference lock. Artifacts are
prepared during build at an explicit relative path, verified before serving and never
downloaded on requests. Full Windows application/model memory measured about 259 MiB
resident and 291 MiB peak; hosted Linux startup/runtime memory remain release checks.

## Historical pre-upgrade system

The remaining sections preserve earlier phase design and verification scope. BM25
references below describe historical implementation, not the active retrieval contract.

```mermaid
flowchart LR
    UI[React + TypeScript workspace on Vercel] -->|HTTPS workflows and read projections| API[FastAPI on Render]
    API --> GUARD[Session authorization and injection checks]
    GUARD --> AGENT[Bounded ADK agent and deterministic conversation routing]
    AGENT --> TOOLS[Four registered agent tools]
    API --> S[SQLAlchemy session per request]
    API --> KB[BM25 retrieval and deterministic policy resolver]
    API --> HUMAN[Separate human capability and exact proposal approval]
    TOOLS --> EXEC[Durable execution and reconciliation]
    HUMAN --> EXEC
    EXEC --> SIM[Separately committed simulated services]
    EXEC --> DB
    SIM --> DB
    TOOLS --> S
    TOOLS --> E[Pure eligibility evaluator]
    E --> KB
    CORPUS[11 packaged fictional JSON policies; 33 sections] --> VALIDATE[Validate and section-split]
    VALIDATE --> KB
    S --> DB[(Neon PostgreSQL; SQLite locally)]
    A[Alembic release step] --> DB
    SEED[Explicit synthetic seed CLI] --> DB
```

The deployed workspace uses Vercel, a free Render web service in Singapore and the
existing Neon database. Order-status and exact-match social replies have deterministic
paths; substantive model-assisted requests use the bounded ADK workflow. The sections
below include historical phase decisions and retain their original verification scope;
the latest regression evidence is in [CHAT_FIXES_VERIFICATION.md](CHAT_FIXES_VERIFICATION.md).

This is an npm-workspace monorepo with an independently packaged Python backend. There
is no shared JavaScript/Python runtime or monorepo framework to maintain. Pydantic
response models establish a typed API contract; OpenAPI can support client generation
when the UI needs a larger API surface.

## Decisions and reasons

| Decision | Reason and tradeoff |
| --- | --- |
| FastAPI with synchronous SQLAlchemy 2 sessions | Clear transaction boundaries and fewer concurrency concepts to explain. Sync route handlers execute in FastAPI's thread pool; this is sufficient for this dataset. |
| PostgreSQL in hosted environments; SQLite in tests/local development | One relational model, no required local service. SQLite foreign keys must explicitly be enabled per connection; tests exercise that setup. |
| Explicit, frozen Alembic migration | Avoids runtime schema creation and preserves reviewable schema history. The migration imports SQLAlchemy types, not evolving application models. |
| Request-scoped sessions for existing reads; explicit short workflow transactions | Simple selects stay simple. Phase 4 commits proposal/approval/checkpoints and service effects at deliberate boundaries, never across backoff. |
| BIGINT minor units plus strict Python bindings | Refund maths cannot accidentally use floating point. The binding rejects bool, float, string and signed-64-bit overflow. SQLite CAST checks reject fractional money even through raw SQL. |
| Explicit currency alongside every monetary amount | Prevents ambiguous amounts. The fixture uses INR, USD and EUR, each with two minor-unit digits; future currency support must define its own exponent. |
| UTC timestamps via a small SQLAlchemy type | Rejects naive datetimes and restores timezone information lost by SQLite. PostgreSQL emits TIMESTAMP WITH TIME ZONE. |
| Durable operation identity separate from idempotency key | The business uniqueness boundary is the order. A caller cannot bypass it by generating a new retry key. |
| Completed refunds in a separate ledger | Failed/unknown/pending outcomes belong in operations, not in rows that could be mistaken for actual refunds. |
| Strings with named CHECK constraints for states | Portable across SQLite/PostgreSQL, readable in migrations; new states require an explicit migration. |
| Synthetic fixed-clock seed, explicit scenario IDs | Repeatable demonstrations and future eval references; operational policy still needs an injected clock. |
| Bounded, sorted collections and exact CORS origins | Predictable reads and a small public-demo surface. CORS is not an authorization boundary. |

SQLite's dynamic typing differs from PostgreSQL. The custom monetary binding enforces
integer-only application writes on both. PostgreSQL can coerce some raw SQL numeric
literals to BIGINT; application code must continue using strict bindings and typed inputs.

## Database schema

All IDs are bounded strings with explicit values in fixtures and random runtime workflow
identities. All columns are required unless marked `?`. `PK` means
primary key; `FK` means foreign key; `UQ` means unique. Monetary columns use BIGINT;
quantity/sequence/attempt counts use INTEGER. Details and response snapshots use portable
JSON. Timestamps use UTC. The original DDL lives in migration 0001; migration 0002 adds
four execution tables without changing the original ten definitions.

| Table | Columns |
| --- | --- |
| `accounts` | `id PK`, `name`, `email UQ`, `tier`, `region`, `created_at` |
| `orders` | `id PK`, `account_id FK`, `product_name`, `sku`, `quantity`, `total_minor`, `currency`, `status`, `purchased_at`, `region`, `is_defective`, `customer_notes`, `chaos_scenario?` |
| `shipments` | `id PK`, `order_id FK`, `carrier`, `tracking_number UQ`, `status`, `shipped_at?`, `delivered_at?`, `cancelled_at?` |
| `conversations` | `id PK`, `account_id FK`, `order_id? FK`, `status`, `created_at` |
| `messages` | `id PK`, `conversation_id FK`, `sequence`, `role`, `content`, `created_at` |
| `operations` | `id PK`, `order_id FK`, `conversation_id? FK`, `kind`, `status`, `attempt_count`, `last_error_code?`, `created_at`, `updated_at` |
| `pending_approvals` | `id PK`, `operation_id FK UQ`, `proposed_amount_minor`, `currency`, `policy_reference`, `status`, `created_at`, `expires_at`, `decided_at?`, `decided_by?` |
| `idempotency_records` | `key PK`, `operation_id FK UQ`, `request_fingerprint`, `status`, `response_snapshot?`, `created_at` |
| `refunds` | `id PK`, `order_id FK UQ`, `operation_id FK UQ`, `amount_minor`, `order_total_minor`, `currency`, `reason`, `provider_reference UQ`, `created_at` |
| `audit_events` | `id PK`, `operation_id? FK`, `event_type`, `actor`, `details`, `created_at` |
| `operator_sessions` | `id PK`, `conversation_id FK UQ`, `token_digest UQ`, `human_digest UQ`, `chaos_enabled`, `chaos_profile`, `created_at`, `expires_at` |
| `refund_proposals` | `id PK`, `operation_id FK`, `session_id FK`, `revision`, `payload JSON`, `fingerprint`, `created_at`, `expires_at`; UQ(operation_id, revision) |
| `execution_states` | `operation_id PK FK`, `proposal_id FK UQ`, `phase`, `chaos_profile`, `lease_token?`, `lease_until?`, `deadline_at?`, `lookup_attempts`, `recovered`, `backoff_ms`, `resume_count`, `shipment_snapshot?` |
| `simulated_payments` | `operation_id PK FK`, `order_id FK UQ`, `amount_minor`, `order_total_minor`, `currency`, `state`, `attempt_count`, `receipt_reference? UQ`, `created_at`; composite operation/order and order/total/currency FKs |

```mermaid
erDiagram
    accounts ||--o{ orders : owns
    accounts ||--o{ conversations : opens
    orders o|--o{ conversations : concerns
    orders ||--o{ shipments : ships
    conversations ||--o{ messages : contains
    conversations o|--o{ operations : requests
    orders ||--o| operations : reserves
    operations ||--o| pending_approvals : proposes
    operations ||--o| idempotency_records : identifies
    operations ||--o| refunds : records
    orders ||--o| refunds : permits_once
    operations o|--o{ audit_events : traces
    conversations ||--o| operator_sessions : scopes
    operator_sessions ||--o{ refund_proposals : owns
    operations ||--o{ refund_proposals : revises
    operations ||--o| execution_states : checkpoints
    refund_proposals ||--o| execution_states : current
    operations ||--o| simulated_payments : reconciles
    orders ||--o| simulated_payments : permits_once
```

An order can have multiple shipments. It can have at most one refund operation in this
phase because the only valid operation kind is `refund`. Multiple attempts reuse that
operation. A conversation may start without an order ID and gain context later; ordered
messages support future multi-turn use. The account and order ownership relationship
must be checked at future input/authorization boundaries; it is not enforced by a
composite conversation FK today.

## Database guarantees

1. `operations UNIQUE(order_id, kind)` reserves the business operation even if retries use
   different operation IDs. Two concurrent independent connections are tested: one wins,
   one receives an integrity error.
2. `idempotency_records.key` is a global primary key; its `operation_id` is also unique.
   The fingerprint stores a 64-character canonical proposal digest; Phase 4 checks its
   binding before execution and stores the terminal response for exact replay.
3. `refunds UNIQUE(order_id)` enforces the assignment's refund-once rule, including after a
   partial refund. `operation_id` and the external provider reference are also unique.
4. A composite FK from `(refund.operation_id, refund.order_id)` to the operation ensures
   that a refund cannot attach to an operation for another order.
5. A composite FK from `(refund.order_id, refund.order_total_minor, refund.currency)` to the
   order makes the refund snapshot match its source. The local CHECK enforces
   `0 < amount_minor <= order_total_minor`. This small deliberate duplication permits a
   portable database-level ceiling without a trigger or cross-row CHECK. It also prevents
   later changes to the referenced order amount/currency while its refund exists.
6. Foreign keys have no cascading deletes. Parent deletion cannot silently erase financial
   history. This does not make rows or audit events immutable to privileged SQL users.
7. State checks reject invalid statuses/tiers, quantities and negative attempt counters.
   Message sequence is unique within a conversation. Approval decisions require a timestamp
   and actor, and expiry must follow creation.

The ORM writes `refund.order_id` through the order relationship and `refund.operation_id`
through the operation relationship. Limiting the latter's writable FK avoids two
relationships competing to write the same column. The composite database FK still checks
that they refer to the same order.

These guarantees prevent duplicate local records. Phase 4 adds the simulated executor,
exact approval binding, stable service operation identity, fenced leases and reconciliation
before payment retries. Separate service commits make a committed payment with missing
local ledger observable and recoverable. This does not establish real-provider exactly-once
effects. Do not hold a DB transaction open across backoff, an LLM call or a remote request.

## Scope of approval and audit storage

`pending_approvals` retains historical decisions and the current approval head. Immutable
`refund_proposals` retain revisions; the head binds one exact proposal ID/fingerprint,
amount, currency, conditions, policy and expiry. A new unexecuted revision requires fresh
confirmation and a new server key. Executed/partial operations must resume their original
identity. Approval is atomically decided by a separate human capability; the executor
revalidates immediately before business writes. Direct privileged SQL is not governed by
these application checks. Append-only database permissions/audit storage remain future work.

Sanitized audit records have per-operation sequence and conversation correlation. Traces
contain business decisions and service/recovery results, never secrets, customer notes,
unnecessary personal data or hidden model reasoning.

## Trust boundaries and deployment

Customer notes, user messages and future tool results are untrusted text. No code in this
phase executes them or puts them into instructions. Reading notes literally is not a test
of LLM injection resistance. Later orchestration must separate them from system messages,
limit tools and loops, and keep policy/approval enforcement in backend code.

The public demo may expose only seeded synthetic accounts. Before ingesting real data,
add authentication, tenant ownership enforcement, access controls and appropriate data
retention. Keep the database private, use TLS and platform secret storage, run Alembic as
a controlled release step, and use PostgreSQL rather than a disposable deployment disk.
No public deployment is part of Phase 1.

## Phase 2: policy knowledge base

This section records Phase 2's original ten-document/31-section design. Phase 4 adds the
explicit recovery exception described below; the original documents and rules remain intact.

`app/policies/documents/` contains ten fictional JSON documents. They are application
package data, so the corpus is available in an installed wheel as well as an editable
checkout. The operational database, migrations, seed rows and monetary bindings are
unchanged. No external search service or new dependency was added.

At `create_app`, `ingest.py` validates required metadata, duplicate identities, typed
rules, scope bounds and cross-document supersession references. It creates one immutable
chunk per meaningful section, retaining the exact section text and source identifiers.
`bm25.py` builds a local index; the resulting `PolicyKnowledgeBase` is reused by requests.
Invalid corpus data fails application construction before a database engine is allocated.

`policies/api.py` exposes typed inventory/detail responses and a read-only search POST.
These routes do not request a SQLAlchemy session. Search has bounded query length and
top-k, closed context enums, strict booleans/integers and forbidden extra fields. The
Phase 2 no-mutation OpenAPI assertion permitted this query POST; Phase 3 adds only the
eligibility query POST, preserving the rejection of refund mutation. CORS allows POST
for the configured frontend origins.

The resolver handles applicability and precedence using structured rule metadata across
the **entire** active corpus. Its order is: effective date and matching scope; explicit
scoped supersession; authored exception priority; then effective date for priority ties.
Disagreeing equal-authority ties escalate. Missing facts that could enable a competing
exception produce `needs_context`, never an assumed baseline. Search filters and top-k
cannot suppress a winning exception; additional resolution sources are returned in
`supporting_sections` with complete citation metadata and scores, even if they did not
match the query or its document filter. Those sources are dependency evidence, not BM25
ranked hits.

Priority values are explicit business decisions, not guessed from document titles or
retrieval scores. The current priorities are base 10, addendum 20, Premium 40, DE 50,
defect waiver 80, Enterprise 90 and cancellation/processing safeguards 100. Each rule key
is resolved independently. Resolving a fee or window does not establish full refund
eligibility; the Phase 3 engine combines applicable rules with verified database facts,
prior refunds, status and a requirement for future explicit approval before mutation.

Evidence gates combine score, distinct query-term coverage, broad-query title anchoring,
explicit unsupported-domain guards and exclusion of escalation-only prose. Insufficient
evidence returns no source sections and recommends escalation. These lexical heuristics
are not an entailment proof or calibrated confidence score. No generated policy answer,
agent escalation action or payment workflow is implemented.

See [POLICIES.md](POLICIES.md) for the inventory, exact fictional rules, conflicts,
algorithm, request/response contract and limitations. Actual results are in
[VERIFICATION_PHASE2.md](VERIFICATION_PHASE2.md).

Primary implementation references:
[SQLAlchemy SQLite foreign keys](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html#foreign-key-support),
[Alembic migration tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html), and
[FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/).

## Phase 3: deterministic refund proposals

This section records the read-only Phase 3 boundary; execution is now implemented as
the separate Phase 4 service below.

`app/tools/` adds only the two implemented responsibilities: database lookup and pure
eligibility. The fixed registry validates arguments and outputs, advertises input/output
JSON schemas, and labels notes as untrusted. It has no dynamic loading, model-provider
integration, retry framework or side-effecting handler. No new dependency was required.

The shared lookup eagerly reads account, shipment, refund and operation relationships,
projects compact verified facts, and returns notes separately. The existing order-detail
GET reuses this projection through additive `verified_facts` and `customer_notes_trust`
fields; original fields and errors remain. `POST /api/refund-eligibility` is the second
explicitly allowed read-only POST, alongside search. The no-mutation method test still
rejects payment endpoints. Tests compare all ten tables and observe SELECT-only tool SQL.

The evaluator accepts typed requests and trusted facts with an explicit evaluation date.
`create_app(..., clock=...)` injects the clock; it is sampled once per eligibility call.
PolicyContext is built from database facts, never search context supplied by a caller.
The existing full-corpus resolver owns each rule's applicability, priority, effective date
and partial supersession. Rule outputs supply every window, fee and rounding choice;
versioned source chunks and decisions are returned alongside stable reason codes.

The evaluator combines status/delivery evidence, previous refunds/operations, defect or
ordinary windows and condition evidence, then integer fees. All refunded orders are
ineligible, even partial settlements. Existing unresolved operations require reconciliation.
A customer-reported unused item permits only a conditional proposal pending staff
inspection; verified defects require the stored flag. Cancellation's zero-fee rule alone
does not authorize settlement, so already-cancelled orders require review. Future execution
must enforce conditions and revalidate current facts/policy under transactional guards.

Money is `net = paid * (10000 - bps) // 10000`, with `fee = paid - net`. Output validators
check the formula, ceiling, positive eligible amount, matching order/currency and balanced
breakdown. No float enters refund arithmetic. An ineligible/insufficient result proposes
zero money and leaves an unproposed fee unknown rather than implying settlement authority.

No database migration is needed: the schema and duplicate-operation guarantees remain
unchanged. There is no authorization, inspection evidence table, approval enforcement,
executor, Chaos behavior or durable decision tracing yet. Tool metadata and structured
decisions are interfaces for future orchestration, not evidence that it exists.

See [PHASE3.md](PHASE3.md) for full contracts, explicit policy bindings/ambiguities,
date semantics, reference-study decisions and Phase 4 plan; see
[VERIFICATION_PHASE3.md](VERIFICATION_PHASE3.md) for actual checks and measurements.
The persistent project requirements are in [ENGINEERING_DIRECTIVE.md](ENGINEERING_DIRECTIVE.md).

## Phase 4: approval-bound execution

The fixed catalog adds `execute_refund(approved_operation_id, idempotency_key)`. Amounts,
policy, verified facts and approval cannot be supplied as tool authority. Demo sessions
have separate normal and human capabilities; only the human endpoint may approve/reject.
Execution and traces are restricted to the exact originating conversation/session.
Synthetic account selection is deliberately not production identity verification.

`execution/` separates session authority, immutable proposals, decisions, legal state
transitions, coordination, short simulated-service commits, retries and safe compensation.
`observability/events.py` centralizes sanitized correlated events. Existing lookup,
eligibility and read routes are reused. No framework, new dependency, LLM call or empty
future package is introduced.

The state machine progresses through awaiting approval, approved, validating, validated,
optional shipment cancellation, payment pending and reconciliation to a clear settled,
compensated, failed or escalated outcome. A committed receipt always reconciles before
another write; an unknown payment escalates. Confirmed absence allows bounded retry, or
atomic provider void plus exact shipment restoration. A completed payment is never reversed.
Durable counters, an original five-second deadline and fenced 30-second leases survive
interruption. Database transactions close before backoff. PostgreSQL runtime concurrency
has not been verified.

The seeded Chaos orders are shipped and ordinary policy correctly rejects cancellation.
`POL-RECOVERY@1.0` adds a fictional, explicit, effective-2026-12-30 exception scoped to
the two exact order IDs, shipped state and enabled Chaos session. Its independent keys
permit full paid-amount recovery with zero fee without overriding ordinary cancellation,
return windows or the December addendum. Human confirmation and refund-once checks still
apply. This is a documented policy addition, not an executor bypass.

See [PHASE4.md](PHASE4.md) for before/after structure, exact schema/typed contracts,
state machine, API table, recovery guarantees and security limitations. Actual 416-test,
benchmark, packaging and HTTP evidence is in [VERIFICATION_PHASE4.md](VERIFICATION_PHASE4.md).

## Phase 5: agent orchestration and trust boundaries

The preceding phase sections are historical. Current startup requires Alembic 0003 and
the schema has seventeen tables: the original fourteen plus `agent_states`, `agent_runs`
and `agent_quotas`. The additive tables store a canonical request/current proposal and
fenced conversation lease, idempotent chat input/response and bounded sanitized events,
and a durable daily request budget. Existing conversations/messages remain authoritative;
ADK's per-turn in-memory session is only a bounded SQL projection.

One official Google ADK LlmAgent/Runner uses native Gemini, strict tool adapters and
callbacks for context/call limits, lifecycle and actual available usage. It delegates to
the unchanged policy/financial/execution services. The model sees no notes, approval
capability, arbitrary SQL or executor key. The ADK executor takes `{}` and derives the
approved operation/key from scoped SQL state. Approval remains outside chat authority.

The final renderer uses exact policy sections and deterministic amounts/receipts, discarding
unchecked model prose. Request changes invalidate old unexecuted proposals. Request IDs,
leases and budgets persist across workers. Unknown usage retains a conservative token
reservation, and cost estimates are explicitly distinguished from provider-reported cost.
Model failures do not imply rollback of an already approved execution; clients refresh the
existing operation/recovery API before retrying.

BM25 remains unchanged and default. Optional normalized CPU vectors and RRF ranking retain
all metadata, full-KB hash invalidation and deterministic precedence. No external vector
service or request-time model download is introduced. Optional metadata-only PostHog
capture remains disabled/unconfigured; the separately requested Python ADK/OpenTelemetry
preparation does not authorize real trace export.

See [PHASE5.md](PHASE5.md) for before/after structure, new relational constraints, typed
tools, endpoint examples, limits and security decisions. [VERIFICATION_PHASE5.md](VERIFICATION_PHASE5.md)
records 514 passing backend tests, 15/15 deterministic agent cases, actual live failures,
quota-limited ablation, retrieval/resource measurements and remaining deployment limits.

The later [PostHog ADK review](POSTHOG_ADK_REVIEW.md) adds only an inactive metadata-copy
processor and synthetic tests. It neither attaches to the existing provider nor changes
application startup, credentials, exports, SQL tracing or financial execution. Its strict
allowlist removes content before any future batched PostHog branch, while original
processors receive the untouched spans. Missing HTTP transport packages are proposed for
review, not installed. Real ingestion and ongoing activation remain unverified and deferred.

## Phase 5 stabilization

The fixed 15-case dataset and deterministic financial/execution components are unchanged.
ADK instructions now distinguish policy-only lookup/search from refund actions and make
the fresh-per-turn lookup prerequisite explicit. Evaluation selection and sanitized
event artifacts support economical diagnosis; infrastructure failures still fail all
unmet original assertions. No mock fallback or weaker scorer was introduced.

`GET /api/conversations/{conversation_id}` fills the frontend reload gap using existing
SQL storage: bounded sequence pagination, current proposal and last completed typed
response. A session can read only its own conversation. Reads do not call the model,
refresh approvals or execute operations. Historical responses are snapshots; current
financial state stays authoritative in the original approval/operation endpoints.

See [stabilization](STABILIZATION_PHASE5.md), [frontend integration](FRONTEND_API.md) and
[deployment review](DEPLOYMENT.md). Phase 6 is unblocked at the API-contract level;
PostgreSQL, hosted deployment and quota-limited live quality remain release gates.

## Phase 6 frontend and Render preparation

The existing React/Vite app now has a tab-scoped typed HTTP client, conversation restore,
exact policy-source disclosure, explicit human confirmation, deterministic execution
and recovery refresh, plus orders/refunds/policies/traces/evidence views. Financial
authority stays in the existing backend. Human capability headers are used only for
explicit confirmation/rejection/Chaos actions; neither messages nor model output approve.
Money display uses integer BigInt formatting and never derives a financial decision.

Three strict read-only `/api/ui` projections supply real fixture identities, joined
financial records and a provenance-labeled historical evidence snapshot. Conversation
GET optionally returns current leased agent progress using existing SQL state. No
business-rule, prompt, retrieval or financial-execution logic was replaced.

Render + Neon + Vercel is the active hosting plan. A reviewed-only free-service Blueprint
uses a 58-package runtime lock at existing versions and one worker with BM25. A separate
startup script refuses ephemeral SQLite/insecure CORS and checks PostgreSQL read-only;
migration and idempotent seed remain explicit release steps. No resource/deployment or
PostHog export was activated. Render MCP verification is blocked by unavailable tools,
not an observed OAuth error. See [implementation](PHASE6.md), [onboarding](RENDER_SETUP.md)
and [deployment/rollback plan](DEPLOYMENT.md). Matching the new 4K design ZIP was canceled;
the existing visual design was retained.

## Phase 7 PostgreSQL integration

SQLite remains the default local configuration. Ignored `.env.neon` supplies the
existing SQLAlchemy/Psycopg stack with a pooled runtime `DATABASE_URL` and a secret
direct `DATABASE_URL_UNPOOLED`. Alembic prefers the direct connection and rejects a
Neon pooler when no direct connection is supplied. Explicit isolated test overrides
still take priority. No ORM, driver, model, migration or financial service was replaced.

The authorized production branch was empty before migrations 0001–0003 and the
synthetic seed. A separate `opsledger_phase7_test` database uses the existing free
compute; regression fixtures and the real-HTTP smoke create/drop only their random
schemas there. Production is never a destructive test target. The HTTP smoke passes
database credentials through its child process environment, never command arguments.
Render is pinned to Singapore to colocate with Neon `aws-ap-southeast-1` as closely as
the providers permit. See [actual verification and remaining gates](PHASE7_NEON.md).

## Grounded status and stateless social replies

Status/delivery requests use the existing scoped order lookup and a deterministic
renderer for shipment state and recorded timestamps, with explicit unknown ETA.
Exact-match social messages take an authenticated, injection-checked, SELECT-only
path and return `response_source=conversation` without model calls or SQL writes.
Those turns live only in bounded tab session storage; substantive history remains
authoritative in SQL. Existing financial, policy, approval and recovery services
are unchanged. See [implementation and verification](CHAT_FIXES_VERIFICATION.md).

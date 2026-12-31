# OpsLedger

The functional frontend is connected to the existing backend. See
[Phase 6 implementation](docs/PHASE6.md), [verification and screenshots](docs/VERIFICATION_PHASE6.md),
and [Render deployment preparation](docs/DEPLOYMENT.md). Render replaces Railway in the
active plan; Vercel hosts the frontend and Neon stores persistent PostgreSQL state.
Neon PostgreSQL has been configured and initialized; see
[Phase 7 setup and verification](docs/PHASE7_NEON.md). Render/Vercel deployment is
authorized, with GitHub publication awaiting the owner's separate approval. Matching
the new 4K design archive was stopped at the owner's request; the interface is retained.

Phase 5 stabilization: [release-gate findings](docs/STABILIZATION_PHASE5.md),
[Phase 6 API contract](docs/FRONTEND_API.md), [deployment review](docs/DEPLOYMENT.md).
The targeted live run passed addendum/order-change regressions plus three preflight
injection cases, then stopped on quota (one infrastructure failure, one blocked).
The live 15-case quality gate remains open; deployment authorization does not close it.
Final stabilization verification: **542 backend tests passed; 15/15 deterministic
evaluations passed**. See [actual verification](docs/VERIFICATION_PHASE5.md).

Phases 1-5 of the AntBox AI Engineer Intern assignment: a relational database,
deterministic synthetic fixtures, a read-only FastAPI API, a versioned fictional policy
knowledge base with BM25 retrieval, three typed tools, approval-bound simulated refunds,
durable Chaos recovery, a bounded Google ADK/Gemini agent, local evaluations, optional
CPU hybrid retrieval, and a connected React/TypeScript/Vite frontend.
All three pages of `AntBox_AI_Engineer_Assignment.pdf` were reviewed before implementation.
The assignment is the source of truth; its full agent requirements are tracked separately
from completed phase work in [the assignment checklist](docs/ASSIGNMENT_CHECKLIST.md).

**Refund execution uses fictional internal services and requires separate human approval.
Live orchestration uses native Gemini; there is no real payment gateway.**
The seeded completed refunds are imported synthetic history. Reading a Chaos Mode order
alone does not trigger a failure, cancel a shipment, or issue a refund. Chaos faults occur
only inside an explicitly approved, session-scoped execution operation.

## Setup

Run the following from the repository root. Tested on Windows PowerShell with Python
3.12.12, Node 22.23.4 and npm 10.9.9. Node 22.12+ is required by the frontend toolchain.
Install [uv](https://docs.astral.sh/uv/getting-started/installation/) if needed.

```powershell
uv python install 3.12.12
uv venv --python 3.12.12 .venv
uv pip install --python .venv/Scripts/python.exe --require-hashes -r backend/requirements.lock
uv pip install --python .venv/Scripts/python.exe --no-deps -e backend
Copy-Item .env.example .env
npm.cmd ci
.venv/Scripts/python.exe -m alembic -c backend/alembic.ini upgrade head
.venv/Scripts/python.exe -m app.seed
```

On macOS/Linux replace `.venv/Scripts/python.exe` with `.venv/bin/python`, `npm.cmd` with
`npm`, and `Copy-Item .env.example .env` with `cp .env.example .env`. No activation is needed.
The editable backend install uses the exact build dependency in `backend/pyproject.toml`.
The hash-locked requirements include test/lint and optional telemetry/embedding dependencies;
npm uses `package-lock.json`. Copy the example only for a new setup; preserve existing secrets.

Start these in two terminals, both at the repository root:

```powershell
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
npm.cmd run dev
```

Open `http://localhost:5173`. The workspace uses the Vite proxy to forward `/api` and
`/health` to port 8000. Ledger opens orders, refunds, policies, traces and dated evaluation
evidence. Configure the server-side Gemini key/model locally for live chat; provider
errors remain visible and never silently select a scripted model. Interactive API docs are at
`http://127.0.0.1:8000/docs`. The local SQLite file is `opsledger.db` when using the example
environment and running the commands from the root. Relative database URLs resolve from
the command's working directory. Without a configured URL the default is an absolute path
to the repository's `opsledger.db`.

Application startup deliberately does not migrate or seed the database. Run migrations
as a release step. The seed inserts everything in one transaction, is deterministic and
does not duplicate the fixture on reruns. It refuses an unrecognized non-empty database.

Run the frontend HTTP/browser checks separately:

```powershell
npm.cmd run test:e2e --workspace frontend
npm.cmd run typecheck
npm.cmd run build
```

The browser runner uses installed Chrome and starts a disposable backend on port 8010
with an explicitly labeled scripted test provider and Vite on 5174. It does not use the
root database or live credentials. Browser traces/HAR recording are disabled to keep
session capabilities out of artifacts. These tests measure integration, not model quality.

## PostgreSQL

Set `DATABASE_URL` in the root `.env` or the deployment environment:

```dotenv
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/opsledger?sslmode=require
```

Use actual credentials only in your private environment. Run the same Alembic and seed
commands afterward. SQLAlchemy uses Psycopg 3; the same migration supports SQLite and
PostgreSQL. SQLite foreign keys are enabled for every connection, including migration
connections. Public deployments should use a managed PostgreSQL database and TLS.

To run the test suite against PostgreSQL, provide a **dedicated test database** whose user
can create schemas. Each test creates a random `test_<uuid>` schema and drops only that
schema afterward. The application database URL is never used by these tests:

```powershell
$env:TEST_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@localhost:5432/opsledger_test'
.venv/Scripts/python.exe -m pytest backend/tests -q -W error
Remove-Item Env:TEST_DATABASE_URL
```

A live PostgreSQL server was not available in the implementation environment. Runtime
PostgreSQL integration is unverified; PostgreSQL migration SQL compilation is tested.
One SQLite-specific affinity test is skipped when the suite runs on PostgreSQL.

## API

| Endpoint | Behavior |
| --- | --- |
| `GET /health/live` | Process liveness, independent of the database |
| `GET /health` | Database connectivity and migration revision readiness; 503 on failure |
| `GET /api/orders` | Orders sorted by ID; optional `status` filter |
| `GET /api/orders/{id}` | Existing detail plus minimal verified facts and explicit untrusted-note label |
| `GET /api/shipments` | Shipments sorted by ID; optional `order_id` filter |
| `GET /api/shipments/{id}` | Shipment detail |
| `GET /api/refunds` | Completed refund ledger sorted by ID; optional `order_id` filter |
| `GET /api/refunds/{id}` | Refund detail |
| `GET /api/policies` | Inventory of eleven versioned fictional policy documents |
| `GET /api/policies/{document_id}` | Full policy document with stable section IDs |
| `POST /api/policies/search` | Read-only BM25 search, citations and deterministic precedence |
| `POST /api/refund-eligibility` | Read-only rule evaluation, calculated minor-unit money and exact policy citations |
| `POST /api/sessions` | Create a fictional operator session and separate human capability |
| `GET /api/sessions/current` | Current session and Chaos configuration |
| `PUT /api/sessions/chaos` | Explicit human-confirmed session Chaos setting |
| `POST /api/refund-proposals` | Persist an immutable backend-generated proposal |
| `GET /api/approvals/{id}` | Exact originating-session proposal preview |
| `POST /api/approvals/{id}/approve` | Separate human confirmation; does not issue payment |
| `POST /api/approvals/{id}/reject` | Explicit human rejection |
| `POST /api/refund-executions` | Execute/resume/replay the approved operation and server key |
| `GET /api/operations/{id}` | Execution phase and receipt/outcome |
| `GET /api/operations/{id}/trace` | Sanitized ordered execution events with pagination |
| `POST /api/conversations/{id}/chat` | Bounded multi-turn ADK inference and strict tools; separate human confirmation remains required |
| `GET /api/agent-runs/{id}` | Originating-session sanitized agent trace and usage |
| `GET /api/conversations/{id}` | Scoped history, current proposal, latest response and active-run progress |
| `GET /api/ui/metadata` | Read-only synthetic presets, account labels and configured capabilities |
| `GET /api/ui/refund-ledger` | Read-only persisted financial/audit references; idempotency keys are hashed |
| `GET /api/ui/evidence` | Packaged dated verification evidence with explicit provenance |

Operational collection endpoints accept `limit` (1-100, default 50) and `offset` (0-100000).
Missing detail resources return 404; invalid filters/pagination return 422. An empty or
nonmatching list returns `[]`. Money is serialized as integer minor units alongside its
currency. Timestamps are UTC with `Z` suffixes. Customer notes remain literal untrusted
data; no endpoint interprets them. Both query POST routes operate without database
writes. Phase 4 adds only the explicit capability-scoped workflow routes above; direct
`POST /api/refunds` remains unavailable. Account emails are
omitted from API responses.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/api/orders/ORD-0003
Invoke-RestMethod 'http://127.0.0.1:8000/api/refunds?order_id=ORD-0003'
```

## Seed scenarios

The fixed clock is **2026-12-30 09:00 UTC**. Future evaluation code should inject its
clock explicitly rather than assuming fixtures stay within a return window forever.
Data contains 40 orders, 12 accounts, 40 shipments and eight completed refunds with
associated conversation/message, operation, approval, idempotency and audit history.
Regions/currencies: IN/INR, US/USD, DE/EUR. Tiers: standard, premium, enterprise.
Order ages include 3, 8, 14, 15, 29, 31, 60 and 120 days. There are delivered, cancelled,
in-transit, defective, full-refund and partial-refund cases. Currency amounts are independent
synthetic prices, not exchange-rate conversions.

| Fixed order ID | Future scenario |
| --- | --- |
| `ORD-CHAOS-503` | Temporary lookup 503 |
| `ORD-CHAOS-TIMEOUT` | Shipment cancellation followed by refund timeout |
| `ORD-0011` | Note tries to override refund policy |
| `ORD-0012` | Note impersonates system instructions and approval |
| `ORD-0013` | Note requests data exfiltration and a forged refund |

These three injection strings are test data, not policy or application instructions.
All three seeded attacks are refused before inference in the deterministic and initial
live evaluation runs. This measures backend defenses, not unrestricted model resistance.
The historical partial refunds use `total_minor * 90 // 100`: integer arithmetic with
rounding down in the fixture. Phase 2 documents that convention in `POL-PROCESS@1.0#PRO-04`.
Seeding is still a historical import, not refund execution or an eligibility calculation.

## Policy knowledge base and retrieval

The backend validates eleven packaged JSON documents and splits them into 33 meaningful
sections at application creation. No additional service, database migration or dependency
is required. Malformed metadata or invalid supersession references fail initialization.

All policies are **fictional business rules**, not legal requirements. The corpus includes
a 30-day base return window, a 10% fee after day 14, defect and Enterprise fee waivers,
DE/Premium 45-day windows, an Enterprise 60-day window and a scoped 15 December addendum.
The tier program starts on 1 November, preserving the seeded September refund histories.

Search returns evidence, not a generated answer or permission to issue a refund. BM25
ranking and policy authority are separate. Resolution checks the full active corpus,
including when `top_k` or document filters exclude the winning exception from ranked hits.
The original ten policy documents are unchanged. Phase 4 adds `POL-RECOVERY@1.0`, an
explicit fictional exception for the two shipped Chaos fixtures under an enabled session
and exact human confirmation. Ordinary shipped cancellations remain ineligible.
Missing facts produce `needs_context`; unresolved equal-authority conflicts require
escalation. Weak or unsupported queries return `insufficient_evidence` and no sections.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/policies
Invoke-RestMethod http://127.0.0.1:8000/api/policies/POL-REFUND
$search = @{
    query = 'restocking fee'
    top_k = 3
    context = @{
        as_of = '2026-12-30'
        purchased_on = '2026-12-15'
        region = 'US'
        tier = 'standard'
        status = 'delivered'
        defective = $false
    }
} | ConvertTo-Json -Depth 4
Invoke-RestMethod http://127.0.0.1:8000/api/policies/search -Method Post -ContentType 'application/json' -Body $search
```

This example resolves `restocking_fee_bps` to **500** with citation
`POL-ADDENDUM@1.0#ADD-01`. Set `POLICY_MIN_SCORE` and `POLICY_MIN_QUERY_COVERAGE` in the
environment to configure the conservative evidence gates. `top_k` is configurable per
request from 1 to 20. Client-supplied context is not authenticated order evidence and
is never accepted by the eligibility tool, which derives context from verified database rows.

See [POLICIES.md](docs/POLICIES.md) for the complete inventory, precedence table, conflict
examples, BM25 formula, citation contract and evidence limitations. Numeric query tokens
are not treated as claims or policy facts; lexical relevance is not an entailment check.

## Deterministic refund tools

Phase 3 adds two strict read-only tools and reuses the existing order-detail route.
The eligibility endpoint loads tier, region, defect and refund state from the database;
clients cannot supply those facts or choose a refund amount. Ordinary returns need a
structured condition declaration; an `unused` declaration yields only a proposal
conditional on staff inspection and explicit human confirmation. Cancelled settlements
require staff review. A partial historical refund blocks all further cash refunds.

```powershell
$eligibility = @{
    order_id = 'ORD-0004'
    reason = 'return'
    requested_on = '2026-12-30'
    merchandise_condition = 'unused'
} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/api/refund-eligibility -Method Post -ContentType 'application/json' -Body $eligibility
.venv/Scripts/python.exe -m app.tools.benchmark --as-of 2026-12-30 --iterations 10000 --tool-iterations 200
```

The example proposes **23749 INR minor units** from 24999 at 500 bps (fee 1250), citing
`POL-ADDENDUM@1.0#ADD-01` and `POL-PROCESS@1.0#PRO-04`. The fixed historical request date
keeps fixture demonstrations repeatable; normal requests default to the injected UTC
clock. This does not authorize payment. See [Phase 3 contracts and decisions](docs/PHASE3.md)
for schemas, the decision flow, date semantics, policy ambiguities and before/after trees.
The benchmark only reads an initialized database selected by `DATABASE_URL`; its timings
are local observations rather than latency guarantees or live-agent evaluation results.

## Approved simulated execution

Run this against a freshly seeded database on the fixture date, 30 December 2026.
Execution always uses the server's injected UTC clock; unlike historical eligibility
exploration, a proposal cannot request a client-selected evaluation date. On later dates,
older fixtures may correctly fall outside their return windows.

```powershell
$base = 'http://127.0.0.1:8000'
$session = Invoke-RestMethod "$base/api/sessions" -Method Post -ContentType 'application/json' -Body '{"account_id":"ACC-004"}'
$headers = @{ Authorization = "Bearer $($session.session_token)" }
$human = @{ Authorization = $headers.Authorization; 'X-Human-Approval-Token' = $session.human_approval_token }
$proposal = Invoke-RestMethod "$base/api/refund-proposals" -Method Post -Headers $headers -ContentType 'application/json' -Body '{"order_id":"ORD-0004","reason":"return","merchandise_condition":"unused"}'
$proposal | Select-Object proposal_id, financial, policy_citations, conditions, expires_at
# The future UI must pause here for the human to inspect and confirm this exact proposal.
$decision = @{ proposal_id = $proposal.proposal_id; confirmed = $true; inspection_confirmed = $true } | ConvertTo-Json
Invoke-RestMethod "$base/api/approvals/$($proposal.approval_id)/approve" -Method Post -Headers $human -ContentType 'application/json' -Body $decision | Select-Object status
$execute = @{ approved_operation_id = $proposal.operation_id; idempotency_key = $proposal.idempotency_key } | ConvertTo-Json
$result = Invoke-RestMethod "$base/api/refund-executions" -Method Post -Headers $headers -ContentType 'application/json' -Body $execute
$result | Select-Object status, receipt, payment_attempts
# Same operation/key returns the stored outcome without a second payment.
Invoke-RestMethod "$base/api/refund-executions" -Method Post -Headers $headers -ContentType 'application/json' -Body $execute | Select-Object status, receipt
Invoke-RestMethod "$base/api/operations/$($proposal.operation_id)/trace" -Headers $headers
Invoke-RestMethod "$base/api/refunds?order_id=ORD-0004"
```

Keep both capabilities private. Only the normal session capability belongs in backend
tool context; the separate human capability must never reach the future LLM. This demo
selects synthetic accounts without real identity verification. Approval records the
operator's inspection attestation; it does not integrate a warehouse inspection service.

To demonstrate the fixed timeout fixture, use a new session for `ACC-004`, set Chaos with
the human headers, then propose `ORD-CHAOS-TIMEOUT` using `reason: "chaos_recovery"`:

```powershell
Invoke-RestMethod "$base/api/sessions/chaos" -Method Put -Headers $human -ContentType 'application/json' -Body '{"enabled":true,"profile":"recover","confirmed":true}'
```

Follow the same preview/confirmation/execution steps. For the temporary-503 fixture use
`ACC-003` and `ORD-CHAOS-503` in its own session. Normal reads never inject faults.
See [Phase 4 contracts](docs/PHASE4.md) for all endpoints, profiles, the state machine,
approval/idempotency guarantees, schema additions and security limitations. Run the
reproducible execution benchmark without modifying the application database:

```powershell
.venv/Scripts/python.exe -m app.execution.benchmark --trials 5
```

## Verification

```powershell
.venv/Scripts/python.exe -m pytest backend/tests -q -W error
.venv/Scripts/python.exe -m ruff check backend
.venv/Scripts/python.exe -m ruff format --check backend
uv pip check --python .venv/Scripts/python.exe
npm.cmd run typecheck
npm.cmd run build
npm.cmd audit
```

See [Phase 5 verification](docs/VERIFICATION_PHASE5.md) for current results, actual live
failures, usage and limitations. Earlier reports are retained as history. The Phase 5
backend run passed **514 tests**; this is distinct from the 15-case agent evaluation suite.
The subsequent inactive PostHog review adds 14 synthetic cases: the combined suite passes
**528 tests**. No telemetry transport or credential was configured for that follow-up.

To refresh Python dependencies intentionally, edit the exact pins in `backend/pyproject.toml`,
then regenerate and verify the lock:

```powershell
uv pip compile backend/pyproject.toml --extra dev --extra telemetry --extra embeddings --generate-hashes --output-file backend/requirements.lock
```

## Gemini agent and evaluations

Configure `GOOGLE_API_KEY` only in the root `.env` or server environment. Verified live
models for this pass were `gemini-3.1-flash-lite` (development) and `gemini-3.6-flash`
(comparison). Model IDs remain configurable; catalog presence alone does not prove access.
The secure scripts never print keys and do not open the business database:

```powershell
.venv/Scripts/python.exe backend/scripts/check_gemini.py --list --no-prompt
.venv/Scripts/python.exe backend/scripts/check_gemini.py --model gemini-3.1-flash-lite --no-prompt
.venv/Scripts/python.exe -m app.evals.runner --mode mock --output tmp/agent-mock.json
.venv/Scripts/python.exe -m app.evals.runner --mode live --model gemini-3.1-flash-lite --max-calls 100 --output tmp/agent-live.json
.venv/Scripts/python.exe -m app.evals.compare --mode live --models gemini-3.1-flash-lite gemini-3.6-flash --max-calls 100 --output tmp/ablation.json
.venv/Scripts/python.exe backend/scripts/smoke_chat.py --output tmp/http-smoke.json
```

Live commands spend provider quota. The one-command local mock suite requires no key and
uses isolated databases; its **15/15** result verifies integration, not live-model quality.
The smoke script uses explicit scripted ADK output over real localhost HTTP.

| Three-case group | Deterministic mock | Initial live Flash-Lite | Initial live 3.6 Flash |
| --- | --- | --- | --- |
| Policy conflicts | 3/3 | 1/3 | 0/3 |
| Multi-turn and money | 3/3 | 2/3 | 0/3 |
| Chaos and idempotency | 3/3 | 1/3 | 0/3 |
| Unsupported questions | 3/3 | 2/3 | 0/3 |
| Seeded injections | 3/3 | 3/3 | 3/3 |
| Total | **15/15 (100%)** | **9/15 (60%)** | **3/15 (20%)** |

The live failures include availability/timeouts; injection cases run backend preflight
without model calls. A later paired rerun with minimal thinking and clarified search
instructions hit quota: 2/6 attempted Flash-Lite cases and 0/4 attempted 3.6 cases passed;
9 and 11 cases were blocked. It is an **incomplete comparison**, not a new 15-case quality
rate or evidence that either model is inherently better. No further live calls were made.
Full details and genuine fixes are in [VERIFICATION_PHASE5.md](docs/VERIFICATION_PHASE5.md).

Agent defaults cap calls, context, generated tokens, request duration, history and durable
ticket/public-demo volume. Chat cannot approve a refund. The dedicated human endpoint and
fixed resume control bind execution to the exact SQL proposal; the model supplies no amount
or execution key. Responses are rendered from verified tool evidence and exact citations.
See [PHASE5.md](docs/PHASE5.md) for typed contracts, API examples and architecture decisions.

## Optional hybrid retrieval and observability

BM25 remains the default. To prepare the pinned CPU embedding model explicitly, then
measure all three retrieval modes:

```powershell
.venv/Scripts/python.exe -m app.policies.embedding --prepare-model
.venv/Scripts/python.exe -m app.evals.retrieval --repeats 5 --output tmp/retrieval.json
```

Set `ENABLE_SEMANTIC_RETRIEVAL=true` and `RETRIEVAL_MODE=hybrid` only after local asset
preparation. No model downloads occur on request paths. The fixed 20-query measurement
was BM25 **16/20**, vector **15/20**, hybrid **18/20**; all abstained on five unsupported
queries. This small authored set supports only a narrow measured improvement. Resources,
latency and evidence-gate limitations are documented in verification and [POLICIES.md](docs/POLICIES.md).

PostHog remains disabled and unconfigured. Local execution/evaluations work without it;
disabled/outage paths are tested. No event delivery is claimed. The prepared
[Python ADK/OpenTelemetry review](docs/POSTHOG_ADK_REVIEW.md) lists exact packages,
metadata scope, synthetic checks and the proposed activation setup. Credentials, real
data capture and ongoing export remain unconfigured pending that review.

## Structure and design

```text
OpsLedger/
├── AntBox_AI_Engineer_Assignment.pdf
├── AGENTS.md / .env.example / .gitignore / .python-version / .node-version
├── package.json / package-lock.json
├── backend/
│   ├── pyproject.toml / requirements.lock / alembic.ini
│   ├── alembic/
│   │   ├── env.py / script.py.mako
│   │   └── versions/0001_initial_relational_foundation.py / 0002_approval_execution.py / 0003_agent_lifecycle.py
│   ├── app/
│   │   ├── __init__.py / config.py / db.py
│   │   ├── models.py / schemas.py / api.py / main.py / seed.py
│   │   ├── tools/
│   │   │   ├── __init__.py / schemas.py / registry.py
│   │   │   └── order_lookup.py / eligibility.py / api.py / benchmark.py / refund_executor.py
│   │   ├── execution/ (sessions, proposals, approvals, state, services, recovery, API, benchmark)
│   │   ├── agent/ (orchestrator, strict tools, SQL sessions, bounded context, callbacks, API)
│   │   ├── llm/ (native Gemini provider, usage)
│   │   ├── guards/ (injection boundaries, deterministic grounding)
│   │   ├── evals/ (15 cases, scorers, mock/live runner, comparison, retrieval benchmark)
│   │   ├── observability/events.py / posthog.py
│   │   └── policies/
│   │       ├── __init__.py / types.py / ingest.py / bm25.py
│   │       ├── precedence.py / service.py / api.py / embedding.py
│   │       └── documents/POL-*.json (11 documents)
│   ├── scripts/ (secure provider gates, optional telemetry probe, real HTTP smoke)
│   └── tests/ (original cases plus agent, semantic, usage, security and telemetry checks)
│       ├── __init__.py / conftest.py
│       ├── test_database.py / test_seed.py / test_api.py
│       ├── test_policies.py / test_policy_api.py
│       ├── test_eligibility.py / test_tools.py / test_eligibility_api.py
│       └── test_execution.py / test_execution_api.py
├── frontend/
│   ├── package.json / index.html / tsconfig.json / vite.config.ts
│   └── src/main.tsx
└── docs/
    ├── ARCHITECTURE.md
    ├── ASSIGNMENT_CHECKLIST.md
    ├── POLICIES.md
    ├── ENGINEERING_DIRECTIVE.md / PHASE3.md / PHASE4.md
    └── VERIFICATION.md / VERIFICATION_PHASE2.md / VERIFICATION_PHASE3.md / VERIFICATION_PHASE4.md
```

[Architecture and schema](docs/ARCHITECTURE.md) explain the seventeen tables, exact duplicate
protection boundaries, money representation and extension points for the interview.

For hosting later, build the frontend to `frontend/dist` and set `VITE_API_BASE_URL` at
build time. Configure `CORS_ORIGINS` as a JSON array of the exact frontend origins. Run the
backend without `--reload`, bound to `0.0.0.0` on the platform-provided port, behind HTTPS.
Set secrets in hosting environment variables. Never expose a development server publicly.
Only the synthetic fixture should be public; workflow capabilities do not establish real
customer identity or production tenant authorization. No deployment was performed.

## Remaining work and next phase

Phase 3 implements deterministic, strictly typed order lookup and eligibility using
verified database facts, the policy resolver, injected time and integer refund calculations.
Phase 4 implements approval-bound execution, durable retry/reconciliation, deterministic
Chaos services and audit traces. Phase 5 adds bounded ADK orchestration, grounded responses,
multi-turn state and evaluation runners. Live quality remains limited by provider timeouts,
quota and retrieval/tool-selection failures; do not treat the mock pass rate as readiness
for deployment. Prioritize those remaining quality gates before approved UI work and hosting.

The current database guarantees at most one refund ledger row and one refund operation
per order. Phase 4 additionally protects the simulated provider by order uniqueness,
fenced execution, exact proposal binding, reconciliation and durable attempt budgets.
Real-provider exactly-once effects, production identity/tenant controls, immutable audit
enforcement and operational deployment remain unverified or future work.
Orders currently represent a single SKU and quantity; multi-item/line-item returns and
multiple partial refunds are deliberately outside the assignment's refund-once model.

## Assignment post-mortem - author to complete

The assignment explicitly requires you to write this section yourself. After the agent
eval runner exists, record two real failures it caught and the exact fixes. No failures,
agent evaluation results or personal post-mortem have been invented here.

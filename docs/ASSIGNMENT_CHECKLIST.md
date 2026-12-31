# Assignment checklist

Source: all three pages of `AntBox_AI_Engineer_Assignment.pdf`. The deadline in the brief
is **31 December 2026, 12:00 PM IST**. This checklist distinguishes completed Phase 1
through Phase 4 work from mandatory final-submission requirements deferred by request.

## Phase 1 requested scope

- [x] FastAPI Python package and React/TypeScript/Vite npm workspace.
- [x] PostgreSQL/Psycopg support and SQLite local tests with enforced foreign keys.
- [x] SQLAlchemy ORM, frozen Alembic migration and Pytest suite.
- [x] Accounts, orders, shipments, refunds, conversations, messages, approvals,
      operations, idempotency records and audit events.
- [x] Integer minor-unit amounts; strict bindings; no floating-point refund arithmetic.
- [x] 40 orders (exceeds the user's 35 and the brief's 25), 12 accounts, 40 shipments,
      eight full/partial historical refunds and related operational history.
- [x] Tier/status/date/region/defective/prior-refund variety.
- [x] Two fixed Chaos Mode order fixtures, without failure simulation.
- [x] Three injection attempts seeded in `customer_notes` as untrusted literal text.
- [x] Unique business operations, idempotency keys and per-order refund ledger records.
- [x] Liveness/readiness and read-only orders/shipments/refunds APIs.
- [x] Initialization, seed, relationship, constraint, API and concurrency tests.
- [x] README, architecture/schema documentation and this checklist.
- [x] Exact dependency pins, Python hash lock, npm lock and `.env.example`.
- [x] Minimal frontend with health status; no finalized UI.
- [x] Actual verification commands and output recorded separately.

Live PostgreSQL integration and public deployment have not been performed. Compilation
of PostgreSQL migration SQL is covered; the suite can run on a dedicated PostgreSQL test
database through `TEST_DATABASE_URL`.

## Phase 2 requested scope

- [x] Ten realistic fictional business documents, 31 sections, stable IDs, versions and dates.
- [x] Multiple meaningful conflicts and a dated addendum with scoped partial supersession.
- [x] Deterministic applicability and precedence without an LLM.
- [x] Metadata validation, section-preserving ingestion and a local BM25 index.
- [x] Normalization, bounded configurable top-k, scores, deterministic ties and filtering.
- [x] Complete stable citation metadata for ranked hits and additional decision sources.
- [x] Insufficient-evidence responses, missing-context handling and unresolved-conflict escalation.
- [x] Typed read-only policy list/detail/search endpoints.
- [x] Metadata, retrieval, precedence/date/supersession, abstention, API and fixture tests.
- [x] All 66 Phase 1 cases retained, with the route-method assertion extended for query POST.
- [x] Inventory, examples, algorithm, limitations and actual Phase 2 verification documented.
- [x] No LLM, execution, approval workflow, Chaos execution or final UI added.

## Phase 3 requested scope

- [x] Independently verify all 183 baseline tests, seed counts and 10-document/31-section corpus.
- [x] Read assignment, current contracts/documentation and the nine requested TicketPilot modules.
- [x] Fixed, immutable two-tool catalog; strict argument/output schemas; unknown-field/type rejection.
- [x] Verified database lookup with minimal facts and separately labeled untrusted notes.
- [x] Pure eligibility with full-corpus resolver, explicit clocks and UTC purchase-date windows.
- [x] Tier, region, verified defect, status, prior-refund and existing-operation handling.
- [x] Exact integer net/fee calculation, output invariants, rounding and currency preservation.
- [x] Versioned policy citations, stable reason codes, missing evidence and next actions.
- [x] Read-only eligibility POST and additive facts on existing order-detail GET.
- [x] 147 new tests, all 183 original cases retained, 330 passing in the final run.
- [x] All fixtures evaluated for all three reasons; complete table snapshots and SELECT-only SQL.
- [x] Reproducible pure and database-inclusive benchmark; zero LLM calls/inference cost.
- [x] Full backend checks, frontend type/build checks, wheel and real HTTP smoke verification.
- [x] Standing directive, contracts, policy ambiguities, actual results and Phase 4 plan documented.
- [x] No LLM, OpenHands, orchestration, executor, approval execution, Chaos execution or final UI.

PostgreSQL runtime remains unverified: no configured test service was available. Eligibility
proposals are conditional on later inspection/review and explicit human confirmation.

## Phase 4 requested scope

- [x] Independently verified baseline: 330 passing tests before implementation.
- [x] Assignment, architecture, Phase 3 reports and requested TicketPilot patterns reviewed.
- [x] Third strict typed tool, `execute_refund`; approval is not a callable model tool.
- [x] Immutable backend proposals bound to state, session, exact money, policy, expiry and operation.
- [x] Separate human approval/rejection endpoint, exact revision and optional inspection attestation.
- [x] Scoped demo capabilities, atomic decisions and live revalidation before business effects.
- [x] Stable operation/server key, exact replay, conflict rejection, database fencing and constraints.
- [x] Separately committed simulated services, durable checkpoints and explicit legal state machine.
- [x] Deterministic fixed 503 and timeout scenarios, confirmed-safe compensation and ambiguity escalation.
- [x] Bounded exponential transient retries, original deadline, injected clocks/sleeper and durable caps.
- [x] Explicit fictional POL-RECOVERY exception for the shipped Chaos fixtures; original policies intact.
- [x] Sanitized ordered audit traces and typed status/receipt/configuration endpoints.
- [x] 86 new tests; all original 330 retained; final suite 416 passing with warnings treated as errors.
- [x] Actual database effects, concurrent SQLite requests, rollback and crash/resumption verified.
- [x] Real execution/replay/backoff measurements, wheel startup and independent HTTP workflow checks.
- [x] Ruff, formatting, dependency compatibility, frontend types/build and npm audit verified.
- [x] Zero LLM calls, no real payment gateway, no orchestration or finalized frontend.

PostgreSQL concurrency remains unverified; no dedicated authorized test database was
available. Human confirmation is an API now; the actual UI button awaits frontend design
approval. This fictional account picker does not establish production customer identity.

## Mandatory final assignment status

| Requirement | State and evidence |
| --- | --- |
| Part A: ten operational documents | Complete: original ten/31 plus scoped Phase 4 recovery exception, eleven/33 total |
| At least two conflicting rules and one dated superseding addendum | Complete: fee/window conflicts, explicit priorities and scoped December addendum |
| Keyword or vector retrieval | Complete: local BM25 keyword search |
| Inline document/section citations for every policy claim and number | Exact source rendering, canonical citations and deterministic financial/receipt citations implemented; live quality limits recorded |
| Abstain and escalate if evidence is missing | Search and grounded agent abstention/escalation implemented; deterministic and actual live case results recorded |
| Part B: relational DB with 25+ orders, accounts, shipments and past refunds | Foundation complete; 40 orders and related fixtures |
| Three strictly typed tools: lookup, eligibility, executor | Complete: fixed validated catalog, backend-scoped authority and approval-bound executor |
| Policy dates, tier rules and refund maths in code | Complete for read-only proposals: full resolver, UTC dates, tier/region/defect/status guards and exact integer money |
| Multi-turn: supply missing order ID/change request | SQL-backed active order, clarification, request changes, stale proposals and scoped memory implemented/tested |
| Confirmation click for every mutation | Backend exact-proposal approval and pre-write enforcement complete; UI confirmation button deferred |
| Idempotency key protects double clicks/retries | Complete for simulated execution/replay with database constraints, fencing and reconciliation |
| Part C: UI Chaos toggle and fixed 503/partial-failure orders | Scoped configuration API and deterministic backend failures/recovery complete; UI toggle deferred |
| Limited retries/backoff, compensation or escalation, hard loop cap | Backend execution plus bounded ADK calls, context, duration and durable usage budgets implemented |
| Three seeded injections and agent refusal of all three | All three seeded records refused in mock and initial live runs; guards run before inference |
| Untrusted data separated from instructions; policy outside LLM | Notes excluded from model context; strict capabilities, backend rules and separate human approval enforced through ADK |
| Part D: one-command automated runner with 15 agent eval cases | One-command mock/live 15-case runner implemented; 15/15 deterministic and actual live failures reported separately |
| Three conflicting-policy cases with expected citations | Implemented in isolated 15-case dataset, code scorers and actual run reports |
| Three multi-step memory cases with maths checks | Implemented in isolated 15-case dataset, code scorers and actual run reports |
| Three Chaos recovery/idempotency cases | Three isolated agent cases exercise real approved operations, bounded recovery and receipt replay |
| Three unanswerable/abstention cases | Implemented in isolated 15-case dataset, code scorers and actual run reports |
| Three injection/policy-bypass cases | Implemented in isolated 15-case dataset, code scorers and actual run reports |
| Pass rate per eval group in README | Recorded by category for mock, initial live and incomplete quota-limited paired runs |
| Two genuine eval failures and exact fixes in personal post-mortem | Deferred; author must write this himself per the assignment |
| Public GitHub repository and live app without reviewer login/API key | Deferred; local repository initialized, no remote/deployment created |
| One-screen multi-turn chat with Chaos/conflict/injection presets | Deferred |
| Chaos toggle and approval pop-up | Deferred |
| Read-only orders/refunds table that refreshes after actions | API complete; UI table/action refresh deferred |
| No repository secrets; pinned dependencies and environment example | Foundation complete; continue enforcing every phase |
| Explain and extend implementation during interview | Architectural decisions and extension boundaries documented |

## Stretch work

Optional stretch work is deferred until every must-have works. The brief offers up to 30
marks total: hybrid retrieval; grounding checks; a two-setup ablation; execution traces;
latency/token/USD reporting; or 35 eval cases. Phase 4's requested backend traces and
execution latency measurements exist; no model token/cost results are claimed.

## Suggested implementation sequence

1. Phase 3 complete: strict lookup/eligibility, verified facts, injected time, rule/date
   boundaries, exact integer rounding, source citations and read-only tests.
2. Phase 4 complete: bind approval to the exact proposal; durable simulated refund execution,
   key/payload checking, reconciliation, bounded retries, compensation/escalation and Chaos fixtures.
3. Connect the completed retrieval/citation/abstention layer to multi-turn orchestration
   and attack defenses, with authoritative policy checks in backend code.
4. Build the required single-screen UI and preset scenarios, run the 15-case agent eval
   suite, record measured group results, write the personal post-mortem and deploy.

## Phase 5 implementation and measured limits

- [x] Independently verified 416-test baseline; complete assignment and Phase 4 contracts reviewed.
- [x] Native Google ADK/Gemini integration in existing FastAPI; exact live text/function gates verified.
- [x] OpenHands failure evidence retained; provider switch explicitly authorized.
- [x] Existing strict tools reused; human approval and financial/execution authority remain in backend.
- [x] Scoped SQL multi-turn state, bounded context/calls/history, request replay and durable budgets.
- [x] Grounded source rendering, injection trust boundaries, sanitized usage and traces.
- [x] Fifteen-case isolated mock/live runner and paired two-model runner with deterministic outcome/trajectory scorers.
- [x] Actual Phase 5 full suite: 514 passing; deterministic agent suite 15/15.
- [x] Initial real model results recorded: Flash-Lite 9/15, 3.6 Flash 3/15; post-fix pair incomplete after quota.
- [x] Optional CPU vectors/RRF measured against BM25 on fixed 20-query dataset.
- [x] Optional telemetry disabled/outage checks; no PostHog credentials, real delivery or ongoing export configured.
- [x] Actual usage/partial estimated costs, local HTTP workflow, migration preservation, wheel and frontend checks documented.
- [ ] Live quality gate remains open: observed retrieval/tool-order failures and provider timeouts/quota.
- [ ] PostgreSQL runtime/concurrency requires an authorized test database.
- [ ] PostHog Python ADK/OpenTelemetry activation requires the separately requested scope/credential review.
- [ ] Final frontend, public deployment and candidate-authored post-mortem remain outside this implementation.

See [PHASE5.md](PHASE5.md) and [VERIFICATION_PHASE5.md](VERIFICATION_PHASE5.md).

## PostHog Python ADK follow-up: review preparation

- [x] Read official ADK and OpenTelemetry guidance; Python uses OTel, not the TypeScript plugin.
- [x] Inspect installed SDK/tracing and exact current/proposed dependency versions.
- [x] Implement inactive strict metadata-copy adapter without replacing original tracing.
- [x] Verify synthetic content removal, topology, outages and a local ADK span run.
- [x] Document data scope, credential/endpoint setup, package sources and remaining activation steps.
- [x] No new software installed, credentials configured, ongoing export enabled or real traces sent for this follow-up.
- [ ] Dependency/credential/data approval, transport installation and actual staging ingestion are deliberately deferred.

See [POSTHOG_ADK_REVIEW.md](POSTHOG_ADK_REVIEW.md).

## Final Phase 5 stabilization gate

- [x] Review live failures; distinguish correctness, guard rejection and provider errors.
- [x] Preserve assertions and fixed 15-case dataset; defer the 40-case extension.
- [x] Target policy-only tool selection and per-turn lookup instructions; verify both with Flash-Lite.
- [x] Add scoped conversation reload and document frontend contracts without implementing UI.
- [x] Review Railway/Neon/Vercel settings; no deployment, new framework or telemetry activation.
- [x] Stop inference on actual HTTP 429; report five selected passes, one infrastructure failure, one blocked.
- [ ] Complete post-fix live 15-case quality gate when quota/availability permits.
- [ ] Verify PostgreSQL concurrency and hosted builds before public release.

See [STABILIZATION_PHASE5.md](STABILIZATION_PHASE5.md) and
[FRONTEND_API.md](FRONTEND_API.md); automated totals are in the verification record.

## Phase 6 functionality and Render preparation

- [x] Connect workspace, orders, refunds, policy sources, trace inspector and dated evidence to FastAPI.
- [x] Scoped multi-turn restore, explicit human confirmation and inspection, duplicate-click guard.
- [x] Verify interruption refresh, exact persisted receipt and both Chaos recovery fixtures over HTTP.
- [x] Responsive/keyboard interaction checks and actual screenshots; no matching changes from the new 4K ZIP.
- [x] Read-only typed UI projections; existing financial, retrieval and prompt contracts preserved.
- [x] Prepare free Render Blueprint/startup, runtime hash lock, Neon/CORS and rollback instructions.
- [x] Preserve Codex configuration and existing installed Render plugin; no duplicate installation/key.
- [ ] Render `list_workspaces`/service inspection: MCP tools unavailable in this session.
- [ ] Authorized PostgreSQL, real hosted build/memory/cold start and deployment plan approval.
- [ ] Stable quota and completed live quality gate; PostHog activation remains separately deferred.

Actual verification is in [VERIFICATION_PHASE6.md](VERIFICATION_PHASE6.md). Historical
phase-specific exclusions above describe those earlier phases, not the current frontend.

## Phase 7 Neon and release preparation

- [x] Verify existing Neon DEFAULT identity, requested org/project/production branch and free plan.
- [x] Skip optional Neon plugin/MCP/skills; preserve existing Codex settings and root `.env`.
- [x] Configure ignored pooled Psycopg runtime and direct Alembic connections; verify client TLS.
- [x] Inspect empty production database; apply unchanged migrations through 0003 and seed 40 orders.
- [x] Verify idempotent second seed, 12 accounts / 40 shipments / 8 historical refunds.
- [x] Create isolated test database on existing compute; never reset production.
- [x] Full SQLite regression 571 passed; 11 real-HTTP browser tests passed; type/build/lint checks passed.
- [x] Real HTTP + isolated PostgreSQL verifies approval, integer amount, one payment, replay and isolation.
- [x] PostgreSQL: 24 targeted concurrency/rollback/Chaos/uniqueness tests passed; 15/15 deterministic evals passed.
- [ ] Publish audited source only after explicit owner approval; authenticate/verify available Render tools.
- [ ] Complete free Render/Vercel deployment and hosted smoke/CORS checks.

See [PHASE7_NEON.md](PHASE7_NEON.md). Deployment authorization does not close the live
Gemini quality/quota gate or authorize deferred PostHog export.

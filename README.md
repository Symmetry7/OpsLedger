<div align="center">

<a href="https://opsledger-ai.vercel.app">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/brand/SVG/OpsLedger-Wordmark-White.svg">
    <img src="frontend/public/brand/SVG/OpsLedger-Wordmark.svg" alt="OpsLedger" width="380">
  </picture>
</a>

### Support conversations. Grounded decisions. Human-approved refunds.

An AI support workspace connecting order facts, policy evidence and safe execution.

**[Live workspace](https://opsledger-ai.vercel.app)** · **[Watch the walkthrough](docs/media/opsledger-walkthrough.mp4)** · **[API reference](https://opsledger-api-1471.onrender.com/docs)**

[Overview](#what-opsledger-does) · [Showcase](#walkthrough--feature-showcase) · [Architecture](#architecture) · [Quick start](#run-locally) · [Repository](#repository-map) · [Verification](#verification)

</div>

![The deployed OpsLedger workspace with its orb, centered heading and ticket composer](docs/media/current-workspace.png)

## What OpsLedger does

OpsLedger helps a support operator understand an order, find the applicable policy and review a proposed refund in one workspace. A bounded Google ADK agent interprets substantive requests and selects tools; deterministic Python services decide authorization, policy precedence, eligibility, exact amounts and execution.

The demo contains **40 synthetic orders across 12 accounts**, shipment records, eight historical refunds, and **11 versioned policy documents with 33 sections**. It supports grounded order-status answers, policy citations, explicit approval, duplicate protection and recovery from simulated service failures.

> **Demo boundary:** all customers, orders and policies are fictional. Refund and shipment services are internal simulations; no real money moves. The public demo uses free hosting and can take time to wake up.

> **Production release held:** `release/final-vercel` integrates Part 1, Part 2 and the existing Vercel preparation. Part 4 `fbd367a` is integrated; combined hosted verification is required before release. Both React and FastAPI target one free Vercel project with existing Neon/pgvector. Render remains untouched for rollback. The owner authorized only the release-branch push and isolated Preview. Production migration and promotion require separate authorization. See [deployment](docs/DEPLOYMENT.md) and [actual evidence](docs/VERIFICATION.md).

| Capability | How it works |
| --- | --- |
| Grounded order status | Reads authorized order/shipment facts. Handles missing IDs, invalid formats and unavailable orders; explicitly states when an estimated delivery date is unknown. |
| Policy-backed answers | Neon pgvector cosine search or PostgreSQL full-text + vector Hybrid RRF. Deterministic rules resolve applicability and scoped addenda; grounded explanations carry citations. |
| Refund decisions | Calculates amounts in integer minor units, checks prior refunds and policy constraints, and prepares an exact proposal. |
| Human approval | Requires a separate human capability bound to the proposal, amount, currency and session before execution. |
| Durable recovery | Persists operation state, checkpoints and idempotency records. Reconciles uncertain payment outcomes before retrying. |
| Natural conversation | Exact-match English, Hindi and Hinglish greetings use an authenticated path with no model calls or database writes. Mixed substantive requests continue through the agent. |
| Flexible order requests | Shared ID normalization, account-scoped product typo suggestions, bounded intent classification and SQL-backed follow-up context. |
| Product Ledger | Compact product photos, searchable orders, shipment states, tier/region filters and linked refund history. |
| Responsive workspace | Thinking feedback, a short complete-response reveal, interruptible smooth scrolling and reduced-motion support. |

## Walkthrough & feature showcase

**90 seconds · 1080p · audio and captions included**

[![Watch the OpsLedger concept walkthrough](docs/media/frames/workspace.jpg)](https://github.com/Symmetry7/OpsLedger/blob/main/docs/media/opsledger-walkthrough.mp4)

**[Play or download the walkthrough](https://github.com/Symmetry7/OpsLedger/raw/refs/heads/main/docs/media/opsledger-walkthrough.mp4)**

The video is an **animated interface concept with illustrative orders**. These frames explain the workflows; their sample names, order IDs and visual details are not evidence of the deployed interface. The opening screenshot above shows the actual deployed workspace.

| Find the evidence | Review the decision |
| :---: | :---: |
| ![Concept frame: verified order and shipment timeline](docs/media/frames/order-context.jpg) | ![Concept frame: cited refund policy and addendum](docs/media/frames/policy-evidence.jpg) |
| **Order context** — inspect the facts behind a support request. | **Policy evidence** — connect a decision to its source. |
| ![Concept frame: explicit approval and refund amount](docs/media/frames/human-approval.jpg) | ![Concept frame: read-only order ledger](docs/media/frames/order-ledger.jpg) |
| **Human approval** — review the amount before execution. | **Order ledger** — browse synthetic orders and their states. |
| ![Concept frame: reconciliation after an uncertain payment response](docs/media/frames/payment-recovery.jpg) | ![Concept frame: untrusted customer instructions](docs/media/frames/untrusted-input.jpg) |
| **Failure recovery** — reconcile uncertain outcomes before retrying. | **Untrusted input** — customer text cannot establish refund policy. |

## Architecture

```mermaid
flowchart TB
    UI["React + TypeScript workspace · Vercel"] -->|HTTPS| API["FastAPI API · Render"]
    API --> AUTH["Session authorization + injection checks"]
    AUTH --> ROUTE{"Request routing"}
    ROUTE --> SOCIAL["Exact-match greetings · no model or writes"]
    ROUTE --> STATUS["Grounded order-status renderer"]
    ROUTE --> AGENT["Bounded Google ADK agent · Gemini"]
    AGENT --> TOOLS["Typed tool registry"]
    STATUS --> LOOKUP["Authorized order lookup"]
    TOOLS --> LOOKUP
    TOOLS --> POLICY["Policy retrieval + deterministic eligibility"]
    CORPUS["11 JSON policy documents ? 33 sections"] --> POLICY
    POLICY --> VECTOR["Neon pgvector cosine + native FTS ? RRF"]
    TOOLS --> EXEC["Durable refund execution"]
    HUMAN["Separate human approval"] --> EXEC
    EXEC --> SIM["Simulated shipment + payment services"]
    LOOKUP --> DB[("Neon PostgreSQL")]
    EXEC --> DB
    SIM --> DB
    POLICY --> SOURCES["Citations + deterministic response grounding"]
    AGENT --> SOURCES
```

### From request to safe execution

1. **Authorize and inspect.** Validate the session/account boundary and check untrusted input before routing.
2. **Look up and resolve.** Read order facts, retrieve evidence and compute eligibility using backend rules.
3. **Propose and approve.** Persist an exact refund proposal. The operator separately approves it through the human capability.
4. **Execute and reconcile.** Acquire the operation lease, checkpoint steps and call simulated services. An ambiguous outcome triggers reconciliation before a payment retry.
5. **Return a grounded result.** Show verified facts, citations, approval state and the receipt or explicit failure state.

### Guarantees enforced in code

- **Financial correctness:** integer minor units, explicit currency, deterministic calculations and no model-supplied amounts.
- **Account isolation:** scoped lookups and non-disclosing responses for orders outside the authorized account.
- **Approval integrity:** separate human authorization and exact proposal validation before mutation.
- **Duplicate prevention:** stable operation identity, idempotency, a unique refund per order and fenced leases.
- **Bounded execution:** limits on model calls, output, context, time, retries and demo usage.
- **Grounded output:** typed tool facts and controlled rendering; customer notes and unrestricted model prose cannot authorize actions.
- **Auditability:** sanitized traces record tools, decisions and state transitions without secrets or private model reasoning.

See [architecture and schema](docs/ARCHITECTURE.md), [policy resolution](docs/POLICIES.md) and the [API contract](docs/FRONTEND_API.md) for detailed contracts.

## Technology

| Layer | Implementation |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, custom CSS, Playwright |
| API | Python 3.12, FastAPI, Pydantic |
| Data | SQLAlchemy 2, Alembic, PostgreSQL/Psycopg; SQLite for local development/tests |
| Agent | Google ADK with native Gemini function calling |
| Knowledge | Versioned JSON policies; pinned MiniLM ONNX; Neon pgvector cosine and PostgreSQL FTS Hybrid RRF |
| Execution | Transactional state, approval capabilities, idempotency, checkpoints and recovery |
| Hosting | Vercel Services target, existing Neon PostgreSQL; untouched Render rollback |
| Verification | Pytest, deterministic outcome/trajectory evaluations, Playwright, Ruff, TypeScript |

## Run locally

Requires **Python 3.12**, **Node 22.12+**, npm 10+ and [uv](https://docs.astral.sh/uv/getting-started/installation/). Dependencies are pinned in Python hash locks and the npm lockfile.

### 1. Install and initialize

From PowerShell:

```powershell
git clone https://github.com/Symmetry7/OpsLedger.git
cd OpsLedger
uv python install 3.12.12
uv venv --python 3.12.12 .venv
uv pip install --python .venv/Scripts/python.exe --require-hashes -r backend/requirements.lock
uv pip install --python .venv/Scripts/python.exe --no-deps -e backend
Copy-Item .env.example .env
npm.cmd ci
.venv/Scripts/python.exe -m alembic -c backend/alembic.ini upgrade head
.venv/Scripts/python.exe -m app.seed
```

On macOS/Linux use `.venv/bin/python`, `npm` and `cp .env.example .env`. Initialize a fresh local database; the seed command refuses to reset an unrecognized nonempty database. Migrations and seeding are explicit operations, not startup side effects.

### 2. Configure your environment

Edit the private `.env` file. Set `GOOGLE_API_KEY` for substantive model-assisted requests. Keep service credentials on the backend.

| Variable | Purpose / local value |
| --- | --- |
| `DATABASE_URL` | Default: `sqlite:///./opsledger.db`; use a private TLS PostgreSQL URL for Neon. |
| `DATABASE_URL_UNPOOLED` | Direct Neon connection for migration commands; see the [Neon guide](docs/PHASE7_NEON.md). |
| `GOOGLE_API_KEY` | Server-only Gemini credential; never a `VITE_` variable. |
| `LLM_MODEL` | Verified configuration: `gemini-3.1-flash-lite`; availability/quota depend on the provider. |
| `CORS_ORIGINS` | Exact-origin JSON array; local: `["http://localhost:5173"]`. |
| `RETRIEVAL_MODE` | `hybrid` (default) or `vector`; both require prepared assets and PostgreSQL. |
| `RETRIEVAL_ENABLED` | `false` for offline SQLite development, `true` for verified PostgreSQL retrieval. No silent fallback. |
| `POSTHOG_ENABLED` | `false` by default; telemetry is optional. |
| `VITE_API_BASE_URL` | Empty for same-origin Vercel builds; local development retains Vite's proxy. |

Examples contain placeholders only. Never commit `.env`, connection credentials, API keys or session capabilities.

### 3. Start API and workspace

In one terminal:

```powershell
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In another:

```powershell
npm.cmd run dev
```

Open **[localhost:5173](http://localhost:5173)**. API documentation is at **[localhost:8000/docs](http://localhost:8000/docs)**. The workspace supplies account/order context for scoped conversations and approval workflows.

## Repository map

```text
OpsLedger/
├── backend/
│   ├── alembic/versions/       # Explicit schema migrations
│   ├── app/
│   │   ├── agent/             # ADK orchestration, tools, intents and conversations
│   │   ├── execution/         # Proposals, approvals, leases, idempotency and recovery
│   │   ├── guards/            # Injection checks and grounded rendering
│   │   ├── policies/          # Corpus, retrieval, precedence and ingestion
│   │   │   ├── postgres.py   # Exact pgvector cosine + independent native FTS
│   │   │   ├── models.py     # Derived policy embedding schema
│   │   │   ├── index.py      # Explicit idempotent indexing release CLI
│   │   │   └── query.py      # Bounded multilingual/typo retrieval hints
│   │   ├── tools/             # Authorized lookup, eligibility and execution
│   │   ├── llm/               # Provider integration and usage accounting
│   │   ├── evals/             # Cases, outcome/trajectory scorers and runners
│   │   ├── observability/     # Sanitized events and optional telemetry
│   │   ├── main.py            # FastAPI application and health routes
│   │   ├── models.py          # Relational data model
│   │   ├── order_ids.py       # Strict user-input normalization contract
│   │   └── seed.py            # Explicit synthetic fixtures
│   ├── scripts/               # Startup and verification utilities
│   ├── tests/                 # Backend regression suite
│   ├── alembic.ini
│   ├── pyproject.toml
│   ├── requirements.lock      # Hash-locked development dependencies
│   └── requirements-runtime.lock
├── frontend/
│   ├── public/brand/          # OpsLedger logo and brand assets
│   ├── public/products/       # Eight optimized original catalog images
│   ├── src/
│   │   ├── main.tsx           # Workspace and conversation interactions
│   │   ├── components.tsx     # Shared components
│   │   ├── Library.tsx        # Policy and ledger views
│   │   ├── ProductImage.tsx   # Verified product mapping and image fallback
│   │   ├── orderIds.ts        # Browser normalization, shared contract fixtures
│   │   ├── api.ts             # Typed API client
│   │   ├── orb.ts             # Ribbon-sphere shader and rendering lifecycle
│   │   └── styles/            # Reference and application styling
│   ├── tests/                 # Workspace, hero and interaction browser tests
│   └── playwright.config.ts
├── docs/
│   ├── ARCHITECTURE.md        # System design, schema and engineering decisions
│   ├── FRONTEND_API.md        # Frontend/backend contract
│   ├── POLICIES.md            # Precedence and citation behavior
│   ├── CHAT_FIXES_VERIFICATION.md
│   ├── PHASE7_NEON.md         # PostgreSQL setup and verification
│   ├── evidence/              # Recorded verification artifacts
│   ├── screenshots/           # Implementation evidence
│   └── media/                 # Walkthrough and selected video frames
├── .env.example               # Local configuration template
├── .env.neon.example          # Placeholder-only Neon configuration
├── render.yaml                # Render Blueprint
├── package.json               # npm workspace commands
├── package-lock.json
└── README.md
```

This map highlights maintained source and documentation, omitting generated output, local databases, caches and private environment files.

## Verification

Current upgrade verification recorded **2 January 2027**; see [complete evidence and
limitations](docs/VERIFICATION.md). The homepage's historical release has a separate
[record](docs/ORB_VERIFICATION.md).

| Check | Recorded result | Evidence / boundary |
| --- | --- | --- |
| Backend regressions | **734 passed, 2 skipped** | Complete combined local suite, warnings as errors. Two remote PostgreSQL requirements run separately. |
| Browser regressions | **116 passed, 1 skipped** | Actual local Chromium, scripted provider; PostgreSQL case executed separately. |
| PostgreSQL safety batch | **105 passed, zero skips** | Real isolated Neon migration, retrieval, authorization, approval, execution, recovery and idempotency. |
| PostgreSQL browser | **1 passed** | Real isolated Neon, both retrieval paths, two reviewers, one payment, independent receipt reads and API process restart. Provider is scripted. |
| Deterministic evaluations | **15/15 passed** | Original dataset unchanged; 60 scripted calls, not live-model quality. |
| Additional regression IDs | **43 distinct functions** | New backend function IDs against original main; no parametrization double counting. [Inventory](docs/evidence/final-integration/final-additional-regression-inventory.json). |
| Selected actual live Gemini | **2/3 expected states** | 5 genuine calls, 9,799 tokens, $0.00275725 configured-price estimate. Hinglish failure repaired and tested deterministically; hosted recheck pending. |
| Retrieval benchmark | **Vector 43/46; Hybrid 46/46** | Same authored dataset, two repeats. Recall@3 91.89% / 100%; not held out. [Raw report](docs/evidence/final-integration/final-retrieval-synonym-benchmark.json). |
| Static checks | **Passed** | TypeScript, production build, Ruff lint/format, frontend formatting and model-only build (384 dimensions, zero DB operations). |
| Hosted Vercel Preview | **Core journey verified** | [Isolated Preview](https://opsledger-73x0iewi1-symmetry7s-projects.vercel.app): both modes, one confirmation, persisted receipt, account isolation and mobile video. Resource/restart/Chaos gates pending. |

See [current verification](docs/VERIFICATION.md). Earlier [chat](docs/CHAT_FIXES_VERIFICATION.md),
[Neon](docs/PHASE7_NEON.md) and [Phase 5](docs/VERIFICATION_PHASE5.md) records retain their historical scope.

Run local checks:

```powershell
.venv/Scripts/python.exe -m pytest backend/tests -W error
.venv/Scripts/python.exe -m app.evals.runner --mode mock --output tmp/evaluations.json
npm.cmd run typecheck
npm.cmd run build
npm.cmd run test:e2e --workspace frontend
```

Create `tmp` before saving reports. Browser tests use disposable infrastructure; see [frontend verification](docs/VERIFICATION_PHASE6.md). Live evaluations consume provider quota and are separate from deterministic tests.

## Deployment

| Component | Live endpoint / configuration |
| --- | --- |
| Workspace | [opsledger-ai.vercel.app](https://opsledger-ai.vercel.app) |
| Backend | [opsledger-api-1471.onrender.com](https://opsledger-api-1471.onrender.com) |
| API reference | [Swagger UI](https://opsledger-api-1471.onrender.com/docs) · [OpenAPI](https://opsledger-api-1471.onrender.com/openapi.json) |
| Health | [Readiness](https://opsledger-api-1471.onrender.com/health) · [Liveness](https://opsledger-api-1471.onrender.com/health/live) |
| Backend hosting | FastAPI on the existing Vercel project; hosted Preview verification pending. Render is temporary rollback only. |
| Database | Existing Neon PostgreSQL with TLS; server-side credentials. |
| Production CORS | `["https://opsledger-ai.vercel.app"]` |

The incumbent deployed runtime uses BM25 until the reviewed upgrade is approved and
released. The candidate removes active BM25 and defaults to PostgreSQL Hybrid RRF.
Telemetry remains disabled. See the [migration, rollout and rollback procedure](docs/DEPLOYMENT.md).

### Current limits

The complete **live Gemini 15-case quality gate remains open**; the new selected live
check does not close it. The latest authored benchmark still has three Vector ranking misses; the
English MiniLM model and explicit phrase translations do not cover every language or
paraphrase. Free hosting can cold-start. Upgraded hosted memory/startup and production
Vector/Hybrid behavior remain post-approval gates. The walkthrough remains a concept
presentation; Ledger screenshots below are actual local implementation captures.

| Desktop Ledger | Mobile Ledger |
| :---: | :---: |
| ![Actual desktop Ledger](docs/screenshots/upgrade-ledger-desktop.png) | ![Actual mobile Ledger](docs/screenshots/upgrade-ledger-mobile.png) |

## Documentation

| Read next | Contents |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Components, schema, invariants and implementation history |
| [Policies](docs/POLICIES.md) | Fictional documents, conflicting rules and citations |
| [API contract](docs/FRONTEND_API.md) | Sessions, capabilities, proposals and execution |
| [Latest verification](docs/VERIFICATION.md) | Three rounds, PostgreSQL, live-model budgets, retrieval benchmarks and limitations |
| [Assignment checklist](docs/ASSIGNMENT_CHECKLIST.md) | Phase tracking; historical sections retain their original verification status |
| [Engineering directive](docs/ENGINEERING_DIRECTIVE.md) | Safety boundaries and development constraints |
| [Third-party notices](docs/THIRD_PARTY_NOTICES.md) | Attribution for reused reference material |

The candidate's personal assignment post-mortem remains author-owned and must be written by the candidate.

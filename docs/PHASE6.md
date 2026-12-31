# Phase 6 functional frontend and deployment preparation

The existing React/TypeScript/Vite application now connects its agent workspace,
orders, refund ledger, policies, execution inspector and evidence views to FastAPI.
The owner later requested that matching the newly supplied `OpsLedger-UI-4K.zip`
stop. None of that archive's artwork, screens or proposed visual changes was applied.
The existing interface is retained. The original design kit is unchanged.

## Implemented behavior

The workspace restores scoped SQL history and current approvals/operations, supports
multi-turn messages and order clarification, shows actual tool progress and expandable
policy sources, and uses server-provided demo presets. It never auto-approves a preset.
The Chaos toggle invokes the existing separate human-authorized session endpoint.

An explicit confirmation dialog starts focus on Cancel, keeps keyboard focus inside,
supports Escape, enforces required inspection, and guards repeated clicks immediately.
After human approval, the browser invokes the existing typed deterministic executor
with the proposal's bound operation and key. There is no additional LLM call for the
financial execution. Interrupted responses trigger a read of the persisted operation;
refresh/resume preserves its identity. No refund amount, fee, eligibility or currency
conversion is calculated in the browser. Integer money formatting uses BigInt.

Changing tickets while a proposal is pending requires a separate explicit rejection;
an unresolved approved operation prevents an unrelated new ticket. Session capabilities
stay in tab-scoped sessionStorage and headers, never URLs, logs or analytics. This is a
fictional demo capability model, not production authentication. All content renders as
text; untrusted notes remain marked and never become authorization or trusted evidence.

Orders support search/status/tier/region filters, detail, verified shipment/defect facts,
historical refunds and read-only eligibility checks. The refund ledger shows persisted
amounts/currencies, approval/execution state, operation references and a hash reference
instead of the idempotency key. Policy search exposes only configured BM25/vector/hybrid
modes and shows exact source versions, evidence insufficiency and precedence results.
Traces show sanitized agent events separately from approval/recovery audit events.
Analytics is a dated verification snapshot with provenance, partial usage labels and
disabled/unverified PostHog status; it is not a fabricated live dashboard.

## Modules and API changes

```text
frontend/
  src/api.ts                    # typed fetch, sanitized errors, integer formatting
  src/components.tsx             # sources, modal focus, trace timeline, existing orb
  src/main.tsx                   # session, chat, confirmation and refresh orchestration
  src/Library.tsx                # orders, refunds, policies, traces, evidence
  src/styles/reference.css       # preserved original reference stylesheet
  src/styles/opsledger.css        # existing frontend extension styles
  public/brand/, public/fonts/, public/reference/
  playwright.config.ts
  tests/workspace.spec.ts
backend/
  app/ui.py                      # three read-only synthetic-demo projections
  app/evals/reports/frontend-evidence.json
  scripts/frontend_test_server.py # explicit test-only provider + disposable database
  scripts/render_start.py        # fail-closed, read-only deployment checks
  tests/test_ui.py
  tests/test_deployment.py
  requirements-runtime.lock      # existing versions, runtime-only Linux resolution
render.yaml                      # un-applied free-service proposal
```

Existing `GET /api/conversations/{id}` adds optional active-run progress from the
existing run/lease state. `GET /api/ui/metadata` supplies demo preset identities,
synthetic account labels and configured capabilities; `/api/ui/refund-ledger` joins
persisted financial records; `/api/ui/evidence` serves a strictly typed packaged
verification snapshot. These endpoints do not execute inference, approvals or refunds.
The existing eligibility, policies, execution, idempotency and agent prompts are unchanged.

Frontend dependencies retain React/Vite. Development-only additions are exact pinned
Playwright 1.66.1 and Prettier 3.10.3; no application framework was introduced. Browser
checks use installed Chrome, with no browser download. The Pretendard font is served
locally with its included license. Original reference CSS and design assets were not
reformatted or changed. See [API integration guide](FRONTEND_API.md) for contracts.

## Verification and boundaries

See [VERIFICATION_PHASE6.md](VERIFICATION_PHASE6.md) for actual results and screenshots.
Browser tests use real HTTP APIs and SQL with an **explicit test-only scripted model**,
isolated from the root database and live credentials. These verify integration and
financial safeguards, not Gemini quality. No new paid/live inference was performed.
The fixed 15-case evaluation dataset remains unchanged; the 40-case extension is deferred.

Deployment is prepared for Render + Neon + Vercel, not executed. The Render MCP tools
are unavailable despite the installed/enabled plugin. PostgreSQL, hosted memory/build,
quota-limited live quality and deployment approval remain open. Optional PostHog stays
disabled. See [onboarding status](RENDER_SETUP.md) and [deployment plan](DEPLOYMENT.md).

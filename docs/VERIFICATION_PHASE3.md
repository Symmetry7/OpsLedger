# Phase 3 verification evidence

Actual runs on 30 December 2026 in Windows PowerShell, Python 3.12.12, Node 22.23.4,
npm 10.9.9. No model-provider requests, agent evaluation results or performance improvement
claims are made. Tests are deterministic backend checks, separate from future live-model
and assignment 15-case evaluations. No tests were skipped; warnings were treated as errors.

## Independently verified baseline

Before Phase 3 implementation:

```text
183 passed in 17.85s
```

The full assignment PDF was reread. Existing architecture, policy documents/resolver,
models, fixtures, APIs, tests and verification reports were inspected. The requested
TicketPilot source files and license were reviewed at the pinned commit recorded in
[PHASE3.md](PHASE3.md). CodeGraph CLI was used for code exploration and its local index
was refreshed; its generated data remains ignored.

A fresh, disposable SQLite database was migrated and seeded independently of the existing
local database. Actual outputs:

```text
seed: {'inserted_orders': 40, 'existing_orders': 0}
seed rerun: {'inserted_orders': 0, 'existing_orders': 40}
counts: {"accounts": 12, "audit_events": 9, "conversations": 8, "idempotency_records": 8, "messages": 8, "operations": 8, "orders": 40, "pending_approvals": 8, "refunds": 8, "shipments": 40}
policies: 10 sections: 31
No new upgrade operations detected.
```

There are 31 preserved source chunks; two escalation-only sections are deliberately
excluded from positive retrieval evidence, as in Phase 2. No new migration or fixture
change was needed. The eight approval rows remain imported historical decisions.

## Complete automated test run

Command from the repository root:

```powershell
.venv/Scripts/python.exe -m pytest backend/tests -q -W error -o cache_dir=C:/Users/KIIT/OneDrive/Documents/OpsLedger/tmp/phase3-cache --basetemp=C:/Users/KIIT/OneDrive/Documents/OpsLedger/tmp/phase3-final
```

Actual result:

```text
330 passed in 33.35s
```

All 183 original cases remain, plus 147 new cases: 92 pure eligibility/contract cases,
38 tool cases and 17 eligibility API cases. The existing global OpenAPI method assertion
allows exactly search POST and eligibility POST; refund POST remains rejected. This
extends the assertion for a new read-only contract rather than removing the test.

The absolute cache/temp overrides avoid old Windows ownership/path-containment problems.
On a fresh checkout the ordinary README test command is sufficient. No business-rule or
database correctness assertion was relaxed to bypass an environment problem.

Coverage includes all account tiers/regions; days 0/14/15/30/45/60 and just-outside windows;
October 31/November 1; December 14/15 purchase/request applicability and the addendum's
first possible qualifying December 30 request; early fees and partial supersession;
verified defects versus claims; unused/used/unknown condition; historical/full/partial
refunds; all operation states; shipped/delivered/cancelled requests; cancellation review;
missing/mixed/inconsistent shipments; UTC offset and delivery/purchase distinction;
explicit expected integer amounts, values above float's exact-integer range and zero-net
rounding; conflicting/missing policy authority; exact real source chunks and resolver
decisions; missing orders, unknown tools, wrong input/output schemas and API 422 cases.

All 40 seed orders are evaluated for return, defect and cancellation. Tests compare every
row in all ten tables and attach a SQLAlchemy statement listener proving tools issue
only SELECT statements. All three seeded malicious notes are preserved in lookup, marked
untrusted, excluded from eligibility facts, and replaced with harmless notes in test
setup to prove identical decisions and amounts. This proves deterministic isolation,
not future LLM injection refusal.

## Lint, formatting, dependency and frontend checks

```text
> .venv/Scripts/python.exe -m ruff check backend
All checks passed!

> .venv/Scripts/python.exe -m ruff format --check backend
34 files already formatted

> uv pip check --python .venv/Scripts/python.exe
Checked 34 packages in 5ms
All installed packages are compatible
```

No dependency pins or locks changed. Frontend type checking exited 0:

```text
> npm.cmd run typecheck
> opsledger@0.1.0 typecheck
> npm run typecheck --workspace frontend
> @opsledger/frontend@0.1.0 typecheck
> tsc -b
```

Production build and advisory check exited 0:

```text
> npm.cmd run build
> opsledger@0.1.0 build
> npm run build --workspace frontend
> @opsledger/frontend@0.1.0 build
> tsc -b && vite build

vite v8.4.6 building client environment for production...
transforming...
✓ 14 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                  0.33 kB │ gzip:  0.23 kB
dist/assets/index-Bm-OXPnB.js  219.01 kB │ gzip: 68.69 kB
✓ built in 220ms

> npm.cmd audit
found 0 vulnerabilities
```

The frontend source/design was unchanged. An npm advisory check is not a security
certification; no Python vulnerability audit, penetration test, browser accessibility or
visual/interaction evaluation was performed.

## Packaging and actual HTTP

```text
> uv build backend --wheel --out-dir tmp/phase3-wheel --quiet
[exit 0]
Wheel verified: opsledger_backend-0.1.0-py3-none-any.whl ; 10 policy documents; all 7 tools modules.
```

The wheel ZIP was inspected to assert every new tools module and all ten policy JSONs
are present. Migrations continue to run from the checkout as documented; no standalone
wheel-based migration distribution is claimed.

The wheel was also installed in a separate isolated uv environment with its declared
runtime dependencies. This import/application-construction smoke exited 0:

```text
> uv run --isolated --no-project --python 3.12.12 --with tmp/phase3-wheel/opsledger_backend-0.1.0-py3-none-any.whl python -c "..."
Installed 24 packages in 1.48s
Installed wheel smoke: 10 documents, 31 sections, 2 tools; application startup constructed successfully.
```

The abbreviated `-c` body imported `create_app`, `Settings`, `PolicyKnowledgeBase` and
`CATALOG`, constructed the KB and `create_app(Settings(_env_file=None, database_url='sqlite://'))`,
and asserted ten documents and two tools. Database connectivity was checked separately
by the migrated-database HTTP smoke below; app construction alone does not establish it.

A smoke script launched a real Uvicorn subprocess at `127.0.0.1:8765` against the fresh
SQLite database, checked health and existing order detail with additive verified facts,
POSTed an eligibility request, asserted its exact response amount and stopped the process.
Actual output:

```text
HTTP smoke: health 200; existing order detail 200 with verified facts; eligibility POST 200, INR 23749 minor units; Uvicorn stopped.
```

The request was ORD-0004, ordinary unused return, requested on 2026-12-30. Its 24999 INR
minor units produce a 500-bps fee of 1250 and a net proposal of 23749, citing ADD-01 and
PRO-04. Additional actual fixture examples are recorded in PHASE3.md.

## Measured performance

Reproduce after migration/seeding, using a synthetic database selected by `DATABASE_URL`:

```powershell
.venv/Scripts/python.exe -m app.tools.benchmark --as-of 2026-12-30 --iterations 10000 --tool-iterations 200
```

Actual environment: Python 3.12.12, `Windows-11-10.0.26300-SP0`, SQLite. Forty order IDs in
sorted order are cycled, each requesting an ordinary unused return at 2026-12-30. Policy
load and initial verified-fact projection occur outside measurement. Warmups are 200 pure
evaluations and 40 full tool calls. `perf_counter_ns` measures individual durations; p95
uses nearest rank. No clock sleeps, network calls, writes or latency success target exist.

| Measurement | Pure evaluator | Lookup + registry validation + evaluator |
| --- | ---: | ---: |
| Iterations | 10000 | 200 |
| Mean ms | 0.262322 | 6.357635 |
| Median ms | 0.232750 | 5.749000 |
| p95 ms | 0.482600 | 8.340400 |
| Minimum ms | 0.072600 | 3.510000 |
| Maximum ms | 2.897600 | 55.926600 |
| Eligible outcomes | 4250 | 85 |
| Ineligible outcomes | 5500 | 110 |
| Insufficient-evidence outcomes | 250 | 5 |

Actual benchmark output reports `llm_calls: 0` and `external_inference_cost_usd: "0.00"`.
This is structurally zero external inference usage, not an estimate based on provider
token usage. Hosting/CPU/database costs are not measured. Warm-process single-thread local
timings are not HTTP latency, cold-start, concurrency, PostgreSQL, production service-level
or before/after performance claims. The mixture includes fast rejection paths; it is not
an eligible-only latency distribution. Outliers are retained rather than discarded.

## Genuine failures and corrective changes

During test development, these actual failures occurred and were corrected:

1. Pytest collection failed under `-W error` because a `zip` iterator was passed to
   `parametrize` (deprecated before Pytest 10). Materializing it as a tuple fixed collection.
2. The first tool/API integration run reported **5 failed, 50 passed in 15.73s**:
   - Three injection assertions searched for the literal word `customer_notes` across
     the whole serialized response; legitimate cited policy prose contains that word.
     The checks now assert no notes field in `facts_used`, no actual attack text in the
     response, and exactly equal decisions after replacing the notes.
   - The no-autoflush verification query itself used `Session.execute(text(...))` outside
     `no_autoflush`; SQLAlchemy 2.1 flushed the test's pending setup edit. Moving that
     verification read inside `no_autoflush` fixed the test. Its SQL listener already
     showed the production lookup itself issued SELECT only.
   - An API test assumed ORD-0004 cost 129900; source inspection confirmed the unchanged
     seeded price is 24999. Explicit expectations were corrected to original 24999,
     fee 1250, net 23749. No fixture or calculation code was altered to match the test.
3. Initial lint/format checks found unformatted new files and long lines. Applying Ruff
   formatting and rerunning lint resolved them. Final checks above passed.

The first pure business-rule run passed all 89 then-present cases; subsequent additions
raised it to 92. No failing production business-rule case was discovered in this phase;
that is a limitation of these observations, not proof of universal correctness. The items
above are development verification records, not the candidate's personal post-mortem or
two invented agent-evaluation failures.

## Unverified and deferred

- `TEST_DATABASE_URL` was absent, no PostgreSQL runtime URL was configured, and neither
  `psql` nor Docker was available on PATH. Runtime PostgreSQL integration was not run.
  PostgreSQL offline migration SQL remains covered by the retained tests; use the README's
  dedicated test-database command to verify live integration later.
- Real-data authentication, tenant/ownership scoping, inspection evidence, historical
  tier reconstruction, concurrent snapshot guarantees and payment authorization.
- Complete refund executor, approval execution, provider effects, retries/recovery,
  Chaos execution, OpenHands/LLM orchestration, token/cost telemetry, final UI and deployment.
- Live-model trajectory/grounding/injection tests and the assignment's 15-case evaluation.

Phase 3 ends here. The recommended separately authorized Phase 4 is exact-proposal human
approval and transactional idempotent execution with reconciliation and outcome/trajectory
tests, as detailed in [PHASE3.md](PHASE3.md).

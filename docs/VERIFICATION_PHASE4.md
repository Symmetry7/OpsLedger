# Phase 4 verification evidence

Executed on 30 December 2026 in the implementation workspace, Windows PowerShell,
Python 3.12.12, Node 22.23.4 and npm 10.9.9. These are actual local observations, not
expected outputs, agent evaluation rates, production latency guarantees or a personal
post-mortem. All final checks below exited 0 unless explicitly identified as an earlier
failure. The complete assignment, architecture, PHASE3.md and VERIFICATION_PHASE3.md
were reviewed before implementation. See [PHASE4.md](PHASE4.md) for contracts and design.

## Independently verified baseline and preservation

Before implementation, the full existing suite produced:

```text
330 passed in 33.23s
```

Baseline fixtures: 40 orders, 12 accounts, 40 shipments, 8 historical refunds, 10 policy
documents and 31 sections. Phase 4 preserves seed data, the original ten policy documents,
integer financial calculations, pure eligibility and existing read routes. It adds four
tables in migration 0002, one explicitly scoped fictional recovery policy (11 documents,
33 sections total), the third tool and capability-scoped workflow routes.

All 330 original test cases remain. Necessary assertions were extended for migration
head 0002, the new table/inventory counts, three-tool catalog and explicit workflow route
allowlist; original cases were not removed to reach a passing count. The original
read-only tools still produce no business or control-plane writes.

## Complete test suite

```powershell
.venv/Scripts/python.exe -m pytest backend/tests -q -W error `
  -o cache_dir=C:/Users/KIIT/OneDrive/Documents/OpsLedger/tmp/phase4-cache `
  --basetemp=C:/Users/KIIT/OneDrive/Documents/OpsLedger/tmp/phase4-final
```

Actual final summary:

```text
416 passed in 76.91s (0:01:16)
```

No skipped cases or warnings in this SQLite run. The 86 additional cases comprise 62
execution/service cases and 24 HTTP/API cases. Fresh absolute temporary paths avoided
Windows ownership/cache issues; these path overrides are environmental, not test logic.

Tests verify actual database rows and durable side effects: immutable revisions,
approval pending/rejected/missing/expired/stale/tampered states, session boundaries,
inspection attestation, key conflicts/replay, duplicate confirmation, concurrent proposals
and execution, prior refunds, payment ceilings/FKs, strict inputs, all Chaos outcomes,
invalid transitions, original retry/deadline bounds, interruption and receipt resumption,
ledger rollback, ordered sanitized audits, injected notes, and original-history-preserving
0001-to-0002 upgrade. A pool event check verifies no connection remains checked out
during backoff. Both initial claim and immediately-before-effect authorization are tested.

## Lint, formatting, dependencies and frontend

```text
> .venv/Scripts/python.exe -m ruff check backend
All checks passed!

> .venv/Scripts/python.exe -m ruff format --check backend
56 files already formatted

> uv pip check --python .venv/Scripts/python.exe
Checked 34 packages in 10ms
All installed packages are compatible
```

The dependency check establishes installed dependency compatibility. No Python security
advisory scanner or penetration test was run. Dependency pins, locks and `.env.example`
were unchanged in this phase; no new runtime dependency was needed.

```text
> npm.cmd run typecheck
[exit 0]

> npm.cmd run build
14 modules transformed.
dist/index.html                  0.33 kB | gzip: 0.23 kB
dist/assets/index-Bm-OXPnB.js    219.01 kB | gzip: 68.69 kB
built in 211ms

> npm.cmd audit
found 0 vulnerabilities
```

Frontend source remains the minimal scaffold. No approval button, final visual design,
browser accessibility test or agent UI behavior is claimed.

CodeGraph was synchronized after implementation (34 changed files); its import-cycle
check returned `No circular imports found`. A final documentation check covered all 12
Markdown files: 26 local links resolved and code fences were balanced.

## Migration, packaging and real HTTP verification

```text
> uv build backend --wheel --out-dir tmp/phase4-wheel --quiet
[exit 0]
```

The installed wheel was exercised in an isolated `uv run --isolated --no-project` Python
environment using the built wheel as a dependency. Application construction produced:

```text
Installed 24 packages in 1.67s
Installed wheel startup: tools 3 policies 11
```

Migrations are release assets in the checkout, not runtime wheel package data. The wheel
contains all eleven policy documents, all eighteen execution/observability modules and
the refund executor. Application startup does not
automatically migrate, seed or execute operations.

A separate Uvicorn subprocess on `127.0.0.1:8774` used a fresh disposable SQLite database.
It migrated to 0002, seeded eight historical refunds and checked Alembic against metadata:

```text
No new upgrade operations detected.
```

Real HTTP requests then verified health, 40 orders, 11 documents, session creation,
proposal preview, missing-human-capability rejection (403), explicit approval, execution,
exact idempotent replay, operation outcome, sanitized trace and refreshed refund reads.
Capabilities and idempotency keys were never printed. Actual results:

| Order | Account | Outcome | Refund minor/currency | Backend checks | Payment attempts | Final order/shipment | Trace events after replay |
| --- | --- | --- | ---: | ---: | ---: | --- | ---: |
| ORD-0004 | ACC-004 | succeeded | 23749 INR | 1 | 1 | delivered / delivered | 15 |
| ORD-CHAOS-503 | ACC-003 | recovered | 7499 EUR | 3 | 1 | cancelled / cancelled | 21 |
| ORD-CHAOS-TIMEOUT | ACC-004 | recovered | 2999 INR | 1 | 1 | cancelled / cancelled | 20 |

The same disposable database went from 8 to 11 refund rows, exactly one new row for
each order. All three replays returned identical stored outcomes and produced no second
payment. Trace responses contained none of the session, human capability or idempotency
secrets. The subprocess was stopped after verification.

An earlier smoke harness passed the URL through Alembic's unused `sqlalchemy.url` field
instead of this project's documented `config.attributes['database_url']` override. That
left its disposable database unmigrated and seeding failed with `no such table: orders`.
The harness was corrected and rerun against a new database; the application migration
implementation was unchanged. The successful check above is the corrected run.

## Reproducible measured execution latency

```powershell
.venv/Scripts/python.exe -m app.execution.benchmark --trials 5
```

Five actual execution trials and five corresponding replays per scenario: 35 executions
and 35 replays, each starting from a copy of one freshly migrated/seeded SQLite template.
Session/proposal creation and human approval are outside the timed executor region.
SQLite persistence, eligibility revalidation, service transactions, audit and ledger
finalization are inside it. The benchmark uses real `time.sleep`; its date clock is
2026-12-30T10:00:00Z plus real monotonic elapsed time. It asserts settled database states
and exact replay equality. It does not modify the application database.

All measurements below are milliseconds. P95 uses the nearest-rank sample percentile
(with only five trials, it is the slowest sample); these observations are not statistical
service-level guarantees. “Observed sleep” is the measured mean time inside the injected
sleeper, including scheduler overhead. “Processing” subtracts each run's observed sleep
before calculating its median; it still includes local retry/checkpoint overhead.

| Scenario | Execution mean | Execution p50 | Execution p95 | Observed sleep mean | Processing p50 | Replay p50 | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Normal | 115.614 | 113.468 | 129.852 | 0 | 113.468 | 11.087 | succeeded |
| Temporary 503 | 337.296 | 338.848 | 350.932 | 150.679 | 188.140 | 12.393 | recovered |
| Timeout after commit | 170.525 | 168.720 | 196.630 | 0 | 168.720 | 11.926 | recovered |
| Confirmed absence, retry | 261.667 | 259.768 | 270.050 | 50.394 | 209.340 | 12.579 | recovered |
| Safe compensation | 478.795 | 482.153 | 492.914 | 150.766 | 330.768 | 13.605 | compensated |
| Ambiguous payment | 167.985 | 168.789 | 175.023 | 0 | 168.789 | 13.128 | escalated |
| 503 exhaustion | 259.772 | 260.692 | 272.199 | 150.589 | 110.350 | 10.944 | escalated |

There is no claimed improvement against Phase 3: that benchmark measured a different,
read-only operation. No artificial latency target was set. Database filesystem,
machine load and Windows scheduling affect these values.

### Actual database state before and after each benchmark scenario

Each independent trial starts with eight historical refund rows, no payment-service row
for its order, no refund for that order, and a separately approved proposal. Normal
ORD-0004 starts delivered/delivered; both Chaos fixtures start shipped/in_transit.

| Scenario / profile | Backend checks | Payment attempts | Scheduled backoff | Final order / shipment | Provider journal | New refund ledger | Total refund rows |
| --- | ---: | ---: | ---: | --- | --- | --- | ---: |
| ORD-0004 / off | 1 | 1 | 0 ms | delivered / delivered | committed | 23749 INR | 9 |
| ORD-CHAOS-503 / recover | 3 | 1 | 150 ms | cancelled / cancelled | committed | 7499 EUR | 9 |
| ORD-CHAOS-TIMEOUT / recover | 1 | 1 | 0 ms | cancelled / cancelled | committed | 2999 INR | 9 |
| ORD-CHAOS-TIMEOUT / before_commit | 1 | 2 | 50 ms | cancelled / cancelled | committed | 2999 INR | 9 |
| ORD-CHAOS-TIMEOUT / compensate | 1 | 3 | 150 ms | shipped / in_transit restored | voided | none | 8 |
| ORD-CHAOS-TIMEOUT / ambiguous | 1 | 1 | 0 ms | cancelled / cancelled | unknown | none | 8 |
| ORD-CHAOS-503 / exhaust | 3 | 0 | 150 ms | shipped / in_transit unchanged | no row | none | 8 |

After-commit timeout never issues a second payment: reconciliation discovers the durable
receipt. Confirmed-absence retry writes only after reading authoritative absence.
Compensation atomically voids the absent payment before restoring the exact shipment
state; the unknown case neither retries payment nor restores shipment. Exhaustion
terminates explicitly before business changes. Terminal replay leaves these states intact.

Representative exact normal calculation:
`24999 * (10000 - 500) // 10000 = 23749` INR minor units, fee `24999 - 23749 = 1250`.
The fee cites `POL-ADDENDUM@1.0#ADD-01`; rounding cites `POL-PROCESS@1.0#PRO-04`.
Recovery amounts are original paid totals at 0 bps, citing `POL-RECOVERY@1.0#REC-01`
and `#REC-02`. No float or caller-selected amount is used.

## Genuine discovered failures and corrective changes

These are backend development regressions, not invented agent eval failures or the
candidate's required personal post-mortem.

1. `test_deadline_expiry_before_cancellation_cannot_mutate_shipment` advanced the injected
   clock by six seconds between backend validation and cancellation. It actually failed
   with order status `cancelled` instead of `shipped` (one failure in 0.84s). The shared
   service authorization guard now checks the original deadline, live approval and
   eligibility immediately before **both** cancellation and payment. No new side effect
   can rely only on an earlier claim-time check.
2. `test_receipt_mismatch_escalates_without_fabricating_ledger` injected a committed
   simulated receipt whose amount differed from approval. Finalization correctly refused
   the ledger, but failure recovery attempted finalization again and raised without a
   terminal outcome (one failure in 1.07s). The shared `_settle_committed` path now
   explicitly escalates conflicting committed receipts, preserves service evidence,
   creates no false refund ledger, and neither pays again nor reverses payment.

After the fixes, those two targeted regressions produced `2 passed in 1.12s`; the final
full suite above includes both. A separate tampering test initially used a shallow JSON
copy that did not persist its mutation; it was corrected to deep-copy/update the stored
payload and assert the actual database contents before exercising the guard.

## PostgreSQL, security and remaining limits

Actual environment check: application dialect `sqlite`; dedicated `TEST_DATABASE_URL`
absent; `psql` unavailable; Docker unavailable. No live PostgreSQL integration or
PostgreSQL concurrency test was executed. SQLite concurrency tests and PostgreSQL DDL
compilation are useful evidence but are not substitutes for that run. The isolated-schema
PostgreSQL test path is retained for an authorized dedicated database.

No LLM/provider SDK or inference endpoint is called: **0 LLM calls, $0.00 external
inference cost** for this phase. Model usage, token costs, live-agent behavior, the
assignment's 15-case evaluation and group pass rates remain unimplemented/unmeasured.

The services are simulated internal components sharing a database with independently
committed service journals. No real gateway, external exactly-once guarantee, production
customer identity, immutable audit sink, background recovery worker, administrative
recovery UI, public rate limiting or deployment has been verified. Expired/lost session
capabilities need server operator assistance. Only seeded synthetic data is suitable for
the demo. Phase 4 ends here; the recommended separately authorized next phase is the
bounded LLM integration/evaluation plan in PHASE4.md.

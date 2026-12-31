# Phase 1 verification evidence

Current frontend/deployment-preparation evidence: [VERIFICATION_PHASE6.md](VERIFICATION_PHASE6.md).
Agent quality evidence remains [STABILIZATION_PHASE5.md](STABILIZATION_PHASE5.md) and
[VERIFICATION_PHASE5.md](VERIFICATION_PHASE5.md). The findings below remain historical.

This is preserved historical Phase 1 evidence. See
[VERIFICATION_PHASE5.md](VERIFICATION_PHASE5.md) for current agent checks and limitations;
[VERIFICATION_PHASE4.md](VERIFICATION_PHASE4.md) retains execution checks, actual database
effects and measured latency. [VERIFICATION_PHASE3.md](VERIFICATION_PHASE3.md) retains
eligibility evidence; [VERIFICATION_PHASE2.md](VERIFICATION_PHASE2.md) retains retrieval evidence.

Run on 30 December 2026 in the implementation workspace using Windows PowerShell,
Python 3.12.12, Node 22.23.4 and npm 10.9.9. Results below are actual command output,
not expected output. Exit codes for the final checks were 0.

## Lockfile installation

The Python environment was synchronized from the hash-locked requirements, removing
unlocked PDF-review dependencies and the old test client. The local backend was then
reinstalled with `--no-deps -e backend` using its pinned build dependency.

```text
uv pip sync --python .venv/Scripts/python.exe --require-hashes backend/requirements.lock
uv pip install --python .venv/Scripts/python.exe --no-deps -e backend
```

Both completed successfully. A clean npm installation also succeeded:

```text
> npm.cmd ci --no-audit --no-fund
added 29 packages in 4s
```

Some registry/cache operations required execution outside the restricted filesystem/network
sandbox. Initial cache access errors were resolved by rerunning the affected commands with
the required permissions. They were not application or test failures.

## Backend automated tests

Command, run at the repository root after synchronizing the Python environment:

```text
> .venv/Scripts/python.exe -m pytest backend/tests -q -W error
..................................................................       [100%]
66 passed in 17.27s
```

The progress dots above are rendered on one line for readability; the terminal emitted
them in two streamed chunks. The result line is verbatim. Warnings were treated as errors.
No tests were skipped in this SQLite run.

Coverage includes real Alembic migration creation, schema/model comparison, downgrade/
upgrade round trip, foreign keys, deterministic seed and rollback, relationship traversal,
integer-only money bindings, raw SQLite fractional money rejection, UTC timestamp handling,
invalid states, duplicate keys/operations/refunds, cross-order/currency/amount validation,
two concurrent connections reserving the same order, API responses/pagination/errors/CORS,
readiness before migration and the absence of API mutation routes. PostgreSQL migration
SQL is compiled offline as an automated test; this does not establish runtime PostgreSQL
correctness.

## Python checks

```text
> .venv/Scripts/python.exe -m ruff check backend
All checks passed!

> .venv/Scripts/python.exe -m ruff format --check backend
15 files already formatted

> uv pip check --python .venv/Scripts/python.exe
Checked 34 packages in 6ms
All installed packages are compatible
```

The 34 installed packages are the 33 locked requirements plus the editable backend.
`python -m pip check` is not used: uv's virtual environment does not install pip by default.

## Frontend

```text
> npm.cmd run typecheck

> opsledger@0.1.0 typecheck
> npm run typecheck --workspace frontend

> @opsledger/frontend@0.1.0 typecheck
> tsc -b
```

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

✓ built in 214ms
```

Full npm audit, including development dependencies:

```text
> npm.cmd audit
found 0 vulnerabilities
```

An earlier Vite pin produced a critical audit finding; it was replaced with the verified
current pin before these final checks. Zero reported npm advisories is not a general
security certification, and no Python vulnerability audit or penetration test was run.

## Actual database setup and HTTP smoke check

The root `.env` was copied from `.env.example`. The local SQLite database was migrated
and seeded using the README commands:

```text
> .venv/Scripts/python.exe -m alembic -c backend/alembic.ini upgrade head
[exit 0; no console output]

> .venv/Scripts/python.exe -m app.seed
{'inserted_orders': 40, 'existing_orders': 0}

> .venv/Scripts/python.exe -m app.seed
{'inserted_orders': 0, 'existing_orders': 40}

> .venv/Scripts/python.exe -m alembic -c backend/alembic.ini check
No new upgrade operations detected.
```

An independent process smoke check started Uvicorn on `127.0.0.1:8000` and the Vite dev
server on `127.0.0.1:5173`, fetched their HTTP responses, asserted the health response
body and order count through the proxy, then terminated both processes. Its output was:

```text
Runtime smoke: backend health 200; frontend 200; Vite proxy health 200; 40 proxied orders.
```

Final database counts queried from the actual seeded SQLite database:

| Table | Rows |
| --- | ---: |
| accounts | 12 |
| orders | 40 |
| shipments | 40 |
| conversations | 8 |
| messages | 8 |
| operations | 8 |
| pending_approvals | 8 |
| idempotency_records | 8 |
| refunds | 8 |
| audit_events | 9 |

The eight approval records are approved historical decisions, not live pending proposals.
No API execution flow was used to generate this synthetic history. Local `.env`, database
files, generated frontend assets and temporary verification files are ignored by Git.

## Unverified or intentionally deferred

- Live PostgreSQL integration: no PostgreSQL server was available. The isolated-schema
  test path is provided but was not executed against a running server.
- Public deployment, remote GitHub repository and authentication/tenant authorization.
- Browser rendering/accessibility/end-to-end interaction testing; only the scaffold's
  build/types and HTTP serving/proxy were verified.
- LLM behavior, retrieval quality, eligibility rules, approval enforcement, refund execution,
  external exactly-once effects, Chaos recovery, injection refusal and the assignment's
  15-case agent eval runner. No pass rates are claimed for those features.

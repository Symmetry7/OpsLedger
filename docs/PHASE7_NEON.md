# Phase 7: Neon PostgreSQL and release preparation

Verification date: 2026-12-31. This record separates executed database setup from
pending publication/deployment. Historical phase records retain their original results.

## Access and resources

The official Neon CLI 9.26.0 is authenticated using the existing `DEFAULT` profile.
The current identity check exited 0. No further login, API-key creation, optional Neon
plugin, MCP or skill installation was performed for this continuation.

Verified existing resources:

| Resource | Verified value |
| --- | --- |
| Organization | `org-bold-band-68035399`, free plan |
| Project | `young-union-67499182`, OpsLedger |
| Branch | `production`, `br-billowing-frost-brisz4eu`, primary/default, ready |
| Region | `aws-ap-southeast-1` |
| Compute | Existing `ep-cool-mountain-brep4h1q`; no new compute |
| Runtime database | Existing `neondb` |
| Isolated test database | Created `opsledger_phase7_test` on the same compute |
| PostgreSQL | 18.7 (`70668ff2`) |

Only PostgreSQL was configured. No `neon deploy`, infrastructure deployment, paid
resource, database reset, authentication service, storage or AI gateway was enabled.

## Credentials and connection selection

Linking used the explicit organization/project/branch with both `--no-config` and
`--no-env-pull`. The latter matters: default linking can overwrite a root `.env`.
Connection strings were obtained through captured CLI output, converted in memory to
`postgresql+psycopg`, and written only to ignored `.env.neon` / `.env.neon.test` files.
No credential appeared in command arguments, tool output or committed configuration.
Existing root `.env` and SQLite development configuration were preserved.

`DATABASE_URL` uses Neon's pooled endpoint for FastAPI. `DATABASE_URL_UNPOOLED` uses
the direct endpoint for Alembic. Both preserve `sslmode=require` and
`channel_binding=require`. New `Settings.migration_database_url` rejects a pooler for
migrations; explicit test URLs still override settings. No automatic production env
file loading was added. `.env.neon.example` contains placeholders only.

This machine's system DNS lookup failed for both Neon endpoint hostnames. Google's
public DNS-over-HTTPS response resolved them. For the executed local checks, a
temporary libpq `hostaddr` / `PGHOSTADDR` selected the resolved IP while retaining the
original hostname, TLS and endpoint routing. No OS DNS settings or persistent
connection URLs were changed. **Do not pin these IPs in Render configuration.**
Neon endpoint DNS must work normally on the hosting platform.

Client TLS was verified through Psycopg/libpq `pgconn.ssl_in_use == True` for the
connection. `pg_stat_ssl` reported false on Neon's internal proxy-to-Postgres hop;
that server-side statistic is not the client-to-proxy TLS check.

## Executed migration and seed

Read-only inspection found no public tables before initialization. Existing Alembic
migrations were then applied without editing them. The seed executed transactionally
and a second seed was an explicit no-op:

| Verification | Actual result |
| --- | --- |
| Alembic revision | `0003` |
| First seed | 40 inserted orders, 0 existing |
| Second seed | 0 inserted orders, 40 existing |
| Accounts / orders / shipments | 12 / 40 / 40 |
| Historical refunds | 8 |
| Historical approvals / operations | 8 / 8 |

New refund execution tests use the isolated test database, never this production
fixture. A seed rerun refuses unrelated or incomplete data; it is not a reset/recovery
command and does not undo completed refunds.

## Reproduce locally

Keep credentials out of the shell command and use an ignored env file. From repo root,
the existing `uv` can load environment values without installing or syncing packages:

```powershell
uv run --no-project --no-sync --env-file .env.neon .venv/Scripts/python.exe -m alembic -c backend/alembic.ini upgrade head
uv run --no-project --no-sync --env-file .env.neon .venv/Scripts/python.exe -m app.seed
uv run --no-project --no-sync --env-file .env.neon .venv/Scripts/python.exe backend/scripts/render_start.py --check-database
```

For isolated tests, `.env.neon.test` contains only a direct TLS `TEST_DATABASE_URL` to
the authorized test database. The fixtures create/drop `test_<uuid>` schemas. For
example, run the concurrency cases without changing the production database:

```powershell
uv run --no-project --no-sync --env-file .env.neon.test .venv/Scripts/python.exe -m pytest backend/tests/test_execution.py backend/tests/test_database.py -k concurrent -q --tb=short
.venv/Scripts/python.exe backend/scripts/smoke_chat.py --postgres-env-file .env.neon.test --output tmp/postgres-http.json
```

Driver failures can contain connection details. The executed PostgreSQL pytest run
used a local wrapper that captured output and redacted configured DSNs/passwords
before storing logs. Do not publish an unreviewed failing test traceback. The HTTP
script catches PostgreSQL setup failures and returns a sanitized error. It requires
a direct TLS Psycopg URL to an explicitly named `*_test` database and removes only its
random `http_test_<uuid>` schema. Its server receives the URL through process
environment rather than command arguments. The scripted model is explicit and is
not evidence of live Gemini quality.

## Verification

Machine-readable results: [phase7-verification.json](evidence/phase7-verification.json).

- Full SQLite backend regression: **571 passed in 185.13 seconds**, warnings as errors.
  This includes all 565 prior tests and 6 new connection-selection tests.
- Browser HTTP integration: **11 passed**, reported duration 1.0 minute. Actual SQL
  side effects and explicit scripted-provider labeling are retained.
- PostgreSQL financial/concurrency regression: **24 passed, 70 deselected in 728.21
  seconds**, warnings as errors. The selected existing tests verify exact receipts,
  replay, pending/rejected/missing approval, cross-session/key rejection, different-key
  duplicates, six Chaos recovery/compensation/escalation cases, concurrent execution
  and approval clicks, concurrent proposals/reservations, interruption reconciliation,
  ledger rollback with independent payment receipt, all three malicious-note fixtures,
  model/schema parity and database uniqueness constraints. This is targeted PostgreSQL
  verification; the full 571-case suite was run on SQLite, not PostgreSQL.
- Real HTTP + isolated PostgreSQL + scripted ADK: passed. Clarification → proposal →
  separate human approval → execution → exact request replay. Refund rows 8 → 9;
  calculated amount 23,749 minor INR; exactly one simulated payment attempt. Conversation,
  trace isolation and history pagination passed. The temporary schema was removed.
- HTTP chat latencies: 8,946.604 / 22,713.479 / 29,022.766 / 1,165.984 ms (last is replay).
  These include remote SQL round trips from this workstation; they are not hosted
  latency measurements or live-model measurements.
- TypeScript and Vite production build passed: 19 modules, build 475 ms; CSS 82.30 kB
  (17.95 kB gzip), JS 261.55 kB (80.73 kB gzip).
- Ruff lint and format passed (101 Python files); frontend Prettier passed; `uv pip
  check` reported 83 compatible installed packages.
- Deterministic 15-case evaluation rerun: **15/15 passed**, all five categories 3/3;
  the mandatory dataset hash is unchanged. This is scripted-provider integration
  evidence, not a new live-model quality result. Zero external inference calls.
- Render Blueprint revalidated against the official JSON schema; free/Singapore.
- Final settings/startup regression: **22 passed in 0.18 seconds**.
- SHA-256 preservation check: all 35 snapshotted root `.env`, SQLite and frontend
  source/asset/configuration files remained byte-identical.
- Final remote read-only check: production remains 12/40/40/8 at revision 0003;
  the isolated test database has zero public tables and zero temporary test schemas.

## Created and modified files

- `.gitignore`, `.env.neon.example`: protect all credential env files and Neon context;
  retain safe example templates.
- `backend/app/config.py`, `backend/alembic/env.py`: secret direct migration URL,
  pooler rejection, unchanged explicit test override.
- `backend/tests/test_neon_config.py`: six focused connection-selection regressions.
- `backend/scripts/smoke_chat.py`: optional isolated PostgreSQL HTTP run, environment-only
  child DSN, random-schema cleanup and sanitized failures; default SQLite path retained.
- `render.yaml`: free Singapore service, existing build/start/health/budget settings.
- `README.md`, `docs/ARCHITECTURE.md`, `docs/ASSIGNMENT_CHECKLIST.md`,
  `docs/DEPLOYMENT.md`, this record and its JSON evidence: actual setup/results/gates.

Private local outputs `.env.neon`, `.env.neon.test`, `.neon`, test logs and temporary
DNS helper scripts are ignored and excluded from publication. No dependency versions,
database models, migrations, policy rules, financial services or frontend design changed.

## Actual failures and corrections

1. System DNS could not resolve Neon endpoints. Verified public DNS resolution and
   used a temporary connection-specific address; did not change OS settings or weaken TLS.
2. Initial new settings code failed Ruff line length/format checks. Applied Ruff
   formatting and reran lint/format successfully.
3. The first PostgreSQL HTTP harness run passed a SQLAlchemy `URL` to the existing
   string-based `make_engine` helper. Converted it to a string inside the harness,
   then reran the complete HTTP flow successfully. Financial code was unchanged.
4. The first publication audit matched the non-secret SQLite URL also present in
   `.env.example`. Classified it correctly, then scanned actual configured credentials
   and high-confidence credential patterns: no secret findings in the proposed scope.

## Deployment and publication status

The owner authorized urgent free Render/Vercel deployment, then explicitly required
approval before publishing the new public GitHub repository. GitHub CLI authentication
now succeeds for `Symmetry7`; the intended repository is `Symmetry7/OpsLedger`.
No repository URL is claimed live before creation/publication.

Vercel CLI is authenticated as `symmetry7`; workspace `symmetry7s-projects` is on Hobby.
No existing OpsLedger Vercel project was found. The Render plugin is already installed,
but this session exposes no Render tools, so `list_workspaces` and service inspection
remain unverified. Browser automation also fails to initialize with Windows error 3.
No duplicate plugin/MCP setup, new Render key or speculative deployment was attempted.

Render Blueprint remains explicitly free, now pinned to Singapore near Neon. Runtime
gets only the pooled `DATABASE_URL`, existing server-side Gemini key, exact approved
Vercel CORS origin, and bounded agent settings. Do not upload either local env file or
put database credentials in `VITE_*`. PostHog remains disabled. No frontend source/design
was changed. See [DEPLOYMENT.md](DEPLOYMENT.md) for build/start/rollback details.

Remaining gates: publication approval; available authenticated Render tool access;
actual Render and Vercel deployments/origins/CORS; hosted memory, cold start and HTTPS
checks. Live Gemini quota and the complete post-fix 15-case quality run remain open.
No new paid inference was run in this database integration pass. PostgreSQL checks do
not close the live-model quality gate or PostHog's deferred delivery review.

Official sources: [Neon SQLAlchemy](https://neon.com/docs/guides/sqlalchemy),
[Neon connection strings](https://neon.com/docs/cli/connection-string),
[Neon linking](https://neon.com/docs/cli/link),
[Render regions](https://render.com/docs/regions),
[Render Codex onboarding](https://render.com/agents/codex-desktop.md).

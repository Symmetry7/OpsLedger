# Deployment preparation: Render, Neon and Vercel

Current status: the Render backend is live on a free Singapore instance at
https://opsledger-api-1471.onrender.com, with the existing Neon database and exact CORS
origin `https://opsledger-ai.vercel.app`. See [actual hosted verification](RENDER_LIVE_VERIFICATION.md).
The preparation record below predates deployment and retains its historical status statements.

## Historical preparation record

Updated on 2026-12-31. **No Render or Vercel deployment has occurred.** Neon production
is migrated/seeded and an isolated test database has been created on existing compute;
see [actual Phase 7 results](PHASE7_NEON.md). Render
is the final backend platform; Railway is removed from the active plan. Historical
Phase 5 verification remains unchanged. Frontend functional verification is recorded
in [VERIFICATION_PHASE6.md](VERIFICATION_PHASE6.md). Matching the subsequently supplied
4K ZIP was stopped at the owner's request; that ZIP has not been applied.
The owner authorized urgent free deployment. Public GitHub publication requires a
separate explicit approval before pushing the audited initial commit.

## Render connection and proposed service

[RENDER_SETUP.md](RENDER_SETUP.md) records actual onboarding status. The official plugin
is installed and enabled with a Primary connection; its MCP tools are absent from this
session. `list_workspaces` and service inspection have **not** succeeded. No duplicate
manual MCP configuration, reinstall, API key or resource creation was attempted.

[render.yaml](../render.yaml) proposes one Python web service, explicitly `plan: free`,
with automatic deployments off. It declares no database, disk, worker or paid resource.
Applying a Blueprint creates the service and triggers its first deployment. The service
is pinned to Singapore near the verified Neon `aws-ap-southeast-1` region. Obtain working
Render tool access and configure server secrets/exact CORS before applying it.

Python is pinned to 3.12.12. Build from `backend`:

```sh
python -m pip install --require-hashes -r requirements-runtime.lock
python -m pip install --no-deps .
```

The runtime lock contains 58 packages resolved for Linux x86-64/Python 3.12, all at the
same versions as the existing full lock. It excludes dev, PostHog and local embeddings;
no dependency version was upgraded. `pyproject.toml` separately pins the isolated
setuptools build backend. Linux hosted installation is not yet verified.

Start: `python scripts/render_start.py`. This validates exact HTTPS CORS origins,
server-side Gemini configuration and a TLS Psycopg PostgreSQL URL, then performs a
read-only migration/seed check before executing one Uvicorn worker on `0.0.0.0:$PORT`
(default 10000). It refuses SQLite. No migration, seed or inference happens at startup.
Errors omit connection strings, credentials and underlying driver exception text.

Health check: `/health` (database and revision 0003); `/health/live` is process liveness.
Neither implies Gemini quota availability. Startup reports only migration revision
and aggregate fixture counts, without customer names or credentials.

Render's free service has 512 MB RAM/0.1 CPU, ephemeral files, and idle spin-down after
15 minutes. Waking can take approximately a minute. Paid pre-deploy commands, shell
access and one-off jobs are unavailable. These are platform constraints, not measured
OpsLedger hosting performance. See [free service limitations](https://render.com/docs/free)
and [Blueprint specification](https://render.com/docs/blueprint-spec).

## Secure configuration for review

| Setting | Where / value |
| --- | --- |
| `DATABASE_URL` | Render server secret: `postgresql+psycopg://USER:PASSWORD@HOST/DB?sslmode=require`. Configure privately; preserve additional TLS/channel-binding parameters. |
| `GOOGLE_API_KEY` | Render server secret, configured by the owner. Never a Vite variable. |
| `CORS_ORIGINS` | Exact JSON list, e.g. `["https://your-approved-frontend.vercel.app"]`; no wildcard, path or trailing slash. Add a preview origin explicitly only if approved. |
| `LLM_MODEL` | Configurable verified `gemini-3.1-flash-lite`; account quota still requires verification. |
| Agent budgets | Existing bounded settings explicitly listed in the Blueprint. |
| Retrieval | `RETRIEVAL_MODE=bm25`, `ENABLE_SEMANTIC_RETRIEVAL=false` initially. |
| PostHog | `POSTHOG_ENABLED=false`; key absent and ongoing export inactive. |
| `VITE_API_BASE_URL` | Vercel public build variable: the eventual Render HTTPS origin. |

Neon project/production resources and its free plan have been verified. Render workspace
is still unverified because its installed plugin exposes no tools in this session.
Runtime uses Neon's pooler; Alembic selects the direct `DATABASE_URL_UNPOOLED` setting.
Keep the direct URL in the private release environment, not the deployed web service.
See [Neon's SQLAlchemy guide](https://neon.com/docs/guides/sqlalchemy).

## Migration, seed and PostgreSQL gate

The authorized isolated database `opsledger_phase7_test` is configured in ignored
`.env.neon.test`. The suite creates/drops only randomly named test schemas; never supply
the production database URL for this step:

```powershell
uv run --no-project --no-sync --env-file .env.neon.test .venv/Scripts/python.exe -m pytest backend/tests -q -W error
```

For an approved release, load ignored `.env.neon` with its pooled runtime URL and direct
migration URL, then run these explicit steps from repo root. The initial release has
already been migrated and seeded; do not reset it:

```powershell
uv run --no-project --no-sync --env-file .env.neon .venv/Scripts/python.exe -m alembic -c backend/alembic.ini upgrade head
uv run --no-project --no-sync --env-file .env.neon .venv/Scripts/python.exe -m app.seed
uv run --no-project --no-sync --env-file .env.neon .venv/Scripts/python.exe backend/scripts/render_start.py --check-database
```

Existing migrations and seed were reused unchanged. The seed rerun is a no-op on the
recognized complete fixture and refuses an unrelated or partial non-empty database.
Initially there are 12 accounts, 40 orders, 40 shipments and 8 historical refunds. Later
authorized refunds must remain; reseeding is not recovery. Do not migrate concurrently
or against an unreviewed database.

After server values are ready, `python scripts/render_start.py --check` validates
configuration without network access. `--check-database` checks database readiness and
never writes. Default local startup still uses SQLite; PostgreSQL is an explicit
environment selection. Actual TLS, migration, HTTP and targeted concurrency results
are recorded in [PHASE7_NEON.md](PHASE7_NEON.md).

## Memory and cold-start choices

Use one worker and BM25, serve static assets from Vercel, keep authoritative state in
Neon, and exclude optional ONNX/embedding/telemetry installations from the runtime lock.
The application loads 33 policy sections locally; no request-time model download.
Vector/hybrid remains available in code and the full development lock, but needs staged
pinned assets, memory measurement and hosting approval. Do not add a keep-alive job to
defeat free-tier idle behavior. The browser reports unreachable/cold-start responses
and offers an explicit retry preserving request identity. Render boot time/memory have
not been measured; local success does not prove ADK fits the free instance under load.

## Vercel setup, after approval

Keep the npm workspace and root lock. Select Vite, Root Directory `frontend`, allow
files outside that directory for the shared workspace lock, install from the repo root
with `npm ci`, build `npm run build` in `frontend`, output `dist`, and use Node 22.x
(at least 22.12). The verified equivalent from root is `npm run build`. Set the public
Render base URL before building; rebuild after changes. Vite's localhost proxy is only
for development. The app has no client-side route rewrite requirement. See
[Vite on Vercel](https://vercel.com/docs/frameworks/frontend/vite) and
[monorepos](https://vercel.com/docs/monorepos).

Before public traffic, verify real CORS preflight with both capability headers, HTTPS,
readiness, chat isolation, explicit confirmation, receipt reload and both Chaos cases
against the deployed synthetic database. Keep paid model smoke tests bounded and stop
on quota/auth failures. Confirm account/traffic spend limits.

## Rollback and remaining gates

Record the reviewed commit, backend/frontend builds, migration revision and Neon restore
point before each approved release. On code failure, stop new requests and roll
Render/Vercel back to the preceding compatible build. Check `/health`, then inspect
existing operation receipts/traces before resuming interrupted work. Never create a new
refund as a rollback action or blindly downgrade the financial database. Destructive
schema rollback needs a separately reviewed restore plan; none is authorized.

Open gates: Render MCP/workspace/service verification; public source publication approval;
hosted installation/cold start/memory; exact service origins;
stable Gemini quota and a complete post-fix live quality run; edge abuse protection.
The initial audited source commit is being prepared locally; publication requires the
owner's explicit approval. Render/Vercel Git deployment follows publication.
The full optional embedding environment still has Pillow 13.0.0 advisory
GHSA-rr9w-vmjp-9cg9; Pillow is absent from the proposed runtime lock. PostHog delivery
remains unverified. This fictional demo has no real payment gateway or production tenant
authentication and must contain only synthetic customer data.

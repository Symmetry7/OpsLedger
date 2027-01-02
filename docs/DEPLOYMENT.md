# Deployment: Vercel Services and existing Neon

## Part 3 release candidate - production remains held

The existing worktree `tmp/vercel-prep-worktree` now uses `release/final-vercel`.
Merge `3aee633` combines `be9dda4` with Part 2 `bec2743` (Part 1 already has shared
ancestry through `7bae5a7`). Preserved branches still point to `7bae5a7`, `e92d3cb`
and `be9dda4`. No commits were blindly replayed. Part 4 is a required final gate;
its exact branch/hash, orb preservation and combined hosted checks remain pending.

The existing Vercel Hobby project is `opsledger`, ID
`prj_a6Kn3oWOhigaaRG3E2WldPDZ3xQg`, team `team_8nlg8StLcGe4ma2m32LOaMiF`.
The production alias stays `https://opsledger-ai.vercel.app`. No production push,
migration, environment change, cutover or paid service is authorized. Render stays
untouched as temporary rollback. Do not follow historical Render rollout commands.

### Services configuration

Official Services documentation checked 2027-01-02 describes beta availability on all
plans and per-service build/runtime settings. The published JSON schema accepts the
candidate. CLI 68.6.0 dry-run source inventory is 220 files / 6,069,831 bytes at its
checkpoint; this is an upload inventory, not the emitted function size.

- Root `vercel.json` defines frontend (`frontend/`, Vite) and backend (`backend/`,
  FastAPI, `app.main:app`). The API and health exact/subpaths precede the UI catch-all.
  Existing public `/docs`, `/redoc` and `/openapi.json` remain API routes. Original
  paths/query strings reach the backend; JSON errors must never become the SPA.
- Frontend installs from the repository workspace lock. Its build forces
  `VITE_API_BASE_URL` empty. The local Vite proxy stays available. No secret is a
  `VITE_*` value. When Git revision metadata is available, client/server mismatches
  give a reload/reconciliation error. HTML/invalid JSON becomes a typed gateway
  error, retaining bounded cold-start retries for safe reads only.
- Backend uses Python 3.12, the existing hashed runtime lock, a model-only build step
  reused from `be9dda4`, and packaged authoritative policies/migration metadata. One
  Singapore region and a 120s function limit leave headroom over bounded app requests.
  No paid memory/large-function setting, container runtime or extra project is used.
- `app.vercel_runtime` configures prepared model paths, offline loading and no bytecode
  writes before creating the ASGI app. Vercel requires TLS Psycopg PostgreSQL; Preview
  requires a `*_test` database. These checks supplement reviewed scoped credentials;
  a database-name suffix alone is not an authorization mechanism.
- Warm processes use two pooled connections plus two overflow, 5s pool wait and 10s
  connect timeout. Neon stores all sessions, approvals, execution leases, idempotency,
  checkpoints and receipts. No process-local financial lock or persistent filesystem
  is introduced. API and health responses explicitly prohibit browser/CDN caching.
- `.vercelignore` excludes credentials, local worktrees/agent files, test outputs,
  dependencies, PDFs, videos and docs. Backend function excludes tests/dev/cache
  metadata, retaining the pinned model assets. Runtime never migrates/seeds/downloads.

### Actual database inventory and targeted migration plan

The authorized production connection currently has public revision **0003**, no vector
extension and no policy embedding table. The old public backend advertises BM25. This
is an observed deployment/checkout mismatch, not a reason to restore BM25 in the
candidate. Test Neon has vector **0.8.7**; isolated schemas use revision **0005**.

An isolated Preview schema in the existing `*_test` database has 40 synthetic orders
and 33 verified vectors. The existing pooled endpoint was checked read-only against
that same schema: current schema, revision 0005 and count 33 agree. Direct credentials
remain restricted to deliberate migration tooling. Production remains unchanged.

Before a separately authorized production migration, re-audit the actual target. If it
still reports 0003, only apply the already-existing additive chain 0004 then 0005.
Do not recreate migrations/extensions or reset/reseed orders. Audit section hashes,
metadata/model revision and normalized 384-dimensional vectors; synchronize only
missing/outdated authoritative sections using the existing explicit index CLI. The
isolated first sync indexed 33 missing rows; repeat sync indexed zero. Never interpret
an isolated result as proof production already stores embeddings.

### Measured constraints and remaining checks

Linux package/model subtotal remains 379,470,269 bytes before app/adapter overhead.
Earlier Linux-native import/model probes took 6.95-7.54s and ~300 MiB peak RSS. These
are local probes, not emitted bundle size or hosted concurrency/cold-start claims.
Official standard Python bundle limit is 500 MB uncompressed and Hobby Fluid memory
is 2 GB. Candidate duration 120s is within the 300s Hobby maximum.

Native Windows `vercel build` still fails with EPERM creating symlinks in the CLI
builder cache, including the static builder. The schema/dry run and explicit model/
React build are distinct successes. A hosted Preview must prove actual Services
support, Python dependency selection, model packaging, size, memory, read-only runtime,
routes, logs, health, revisions, both retrieval modes and isolated financial journeys.
Never change OS security settings or claim the cloud build passed from a local build.

### Preview and final release gates

Use the existing linked project and isolated schema only. Branch-specific encrypted
Preview variables must never modify production: pooled `DATABASE_URL`, server-only
Gemini configuration, `RETRIEVAL_ENABLED=true`, `RETRIEVAL_MODE=hybrid`, disabled
PostHog and exact/same-origin CORS settings. The build empties stale Render API config.
No source push or new external project/database is necessary for a CLI Preview.

After local checks, publish only a Preview with `vercel deploy --environment preview
--skip-domain --yes`; retain its exact source revision. Inspect it with `vercel inspect
<preview-url>` and runtime logs. Do not print secret variables or sensitive bodies.
After Part 4 arrives, inspect/integrate its exact hash, compare locked orb source,
rerun combined checks and publish/verify the combined Preview. The required video is
`https://www.youtube-nocookie.com/embed/sd15Tee82K4`; no guided tour is allowed.

Only then request fresh production authorization with commit, results, exact migration/
index deltas and Preview URL. After approval, a Git push and production migration are
separate explicit actions; promote the verified deployment using `vercel promote
<verified-deployment-url>`. Production smoke tests are read-only.

### Rollback without reversing data

Save the current production deployment ID/alias and Render's untouched deployment.
Use `vercel rollback <retained-compatible-deployment-url>` only after checking schema
compatibility and authorization. React/API should roll back together. `e92d3cb` preserves
old-runtime readiness compatibility through 0005, but no such Render deployment is
claimed. The old Render app requires 0003: it cannot be assumed ready after 0004/0005.
A compatible Vercel rollback artifact must be verified before production migrations.
Never downgrade Neon, drop derived/business tables, reseed, or issue another payment.
Reconcile existing operations with their original keys/receipts after any rollback.

References: [Services](https://vercel.com/docs/services),
[service configuration](https://vercel.com/docs/services/config-reference),
[routing](https://vercel.com/docs/services/routing),
[FastAPI](https://vercel.com/docs/frameworks/backend/fastapi),
[Python](https://vercel.com/docs/functions/runtimes/python),
[limits](https://vercel.com/docs/functions/limitations).

## Historical Render plan — superseded, do not execute

Current status: the Render backend is live on a free Singapore instance at
https://opsledger-api-1471.onrender.com, with the existing Neon database and exact CORS
origin `https://opsledger-ai.vercel.app`. See [actual hosted verification](RENDER_LIVE_VERIFICATION.md).
The preparation record below predates deployment and retains its historical status statements.

The unexecuted upgrade-to-Render procedure is superseded. Its proposed BM25
configuration and rollout commands must not be reused. Historical measurements remain
in verification history and Git; Render is retained without configuration changes.

## Historical preparation record (pre-initial deployment)

## Reviewed upgrade release procedure — 2027-01-02 (not executed)

Target stays `srv-dcr084ec6qcc7380c0dg`, free/Singapore, existing Neon `neondb`,
and `https://opsledger-ai.vercel.app`. Read-only inspection found the live backend
at `3c1a91f` / deploy `dep-dcrbc7d9el5s73fphmpg`; memory limit 512 MiB. No paid
resource or provider change is needed. Automatic Render deploys remain off.

**Approval gate:** the owner explicitly requires production migration approval.
Migration **0004** enables `vector`, creates derived `policy_embeddings` (33 rows,
384-dimensional vectors) and adds `agent_states.last_intent`. It does not reset
orders, accounts, shipments, refunds, conversations, approvals or execution state.
The actual test database migration/index/search checks passed before this request.

1. Publish/deploy the small compatibility commit `4caeac8618aed99d667bd1c3f227bdd0f988ff73`
   from `release/compat-0004`, keeping the existing BM25 configuration temporarily.
   Its only behavior change accepts schema 0003 or 0004 in readiness/startup checks.
   **45 tests passed** including both revision gates. Verify `/health` and preserve
   this compatible build as the rollback target before changing the database.
2. After explicit approval, use the existing ignored `.env.neon` direct TLS migration
   URL; run `alembic -c backend/alembic.ini upgrade 0004`, then the explicit indexing
   command below. Capture aggregate before/after counts and do not run the seed CLI.
3. Publish the audited upgrade source. Update only the existing service's build command
   and non-secret retrieval settings to the reviewed Blueprint; preserve credentials,
   exact CORS, free plan, Singapore and existing URLs. Remove the obsolete semantic flag.
4. Build pinned model artifacts before startup, deploy the reviewed commit, and monitor
   the specific deploy to `live`. A successful trigger/build is not release success.
5. Verify deployed commit, logs, `/health`, database revision, CORS, both genuine search
   modes, Hybrid default and their stable citations. Inspect actual memory/CPU through
   Render during warm-up/search and readiness. Stop/rollback on crashes or resource
   exhaustion. Verify the actual Vercel release and read-only public flows without login.

Index synchronization is an explicit release action; startup never migrates, seeds or
indexes. From an approved local release environment (never put credentials in arguments):

```powershell
uv run --no-project --env-file .env.neon .venv/Scripts/python.exe -m alembic -c backend/alembic.ini upgrade 0004
uv run --no-project --env-file .env.neon .venv/Scripts/python.exe -m app.policies.index --approved-production
uv run --no-project --env-file .env.neon .venv/Scripts/python.exe backend/scripts/render_start.py --check-database
```

Only use `--approved-production` after the explicit approval. Catch/sanitize driver
failures before publishing logs; exception text can contain connection details.
Indexing reads the locally prepared, integrity-checked pinned model. The production
release environment must retain access to those local assets; requests never download.

### Configuration migration

| Previous configuration | Upgrade value |
| --- | --- |
| `RETRIEVAL_MODE=bm25` | `RETRIEVAL_MODE=hybrid` (or `vector`) |
| `ENABLE_SEMANTIC_RETRIEVAL=false` | Remove; use `RETRIEVAL_ENABLED=true` |
| Embedding deps excluded | Hash-locked runtime includes pinned embedding dependencies and pgvector 0.5.1 |
| No build artifacts | Append `python -m app.policies.embedding --prepare-model` to build |
| Implicit package-root asset paths | `EMBEDDING_MODEL_DIR=.cache/minilm-model`, `EMBEDDING_INDEX_DIR=.cache/policy-index` |
| Semantic threshold 0.6 | Candidate threshold `SEMANTIC_MIN_SIMILARITY=0.4` |

The new application rejects obsolete `bm25` as a mode. `RETRIEVAL_ENABLED=false`
supports offline SQLite business development with honestly unavailable search; it
does not start a hidden keyword fallback. Install/prepare semantic assets explicitly
when using PostgreSQL. The Render build prepares pinned files in its working directory
so source imports and installed-package imports resolve the same configured paths.

### Rollback without erasing financial state

If upgrade memory/startup/readiness/search checks fail, stop the rollout and deploy
the retained **compatible** `4caeac8` build. Restore `RETRIEVAL_MODE=bm25` and the
previous disabled semantic setting for that historical build, preserving server secrets,
CORS and capabilities. The compatibility build accepts revision 0004 and ignores the
new derived table/column. Do not downgrade/drop production tables or rerun seed.
Refresh active operation receipts/checkpoints before resuming work; never issue a new
refund to compensate for a deployment problem. Recheck the actual deployment and saved
configuration because a Render rollback is not a database/configuration restore.

Local full-app embedding measurements were ~259 MiB resident / 291 MiB peak on Windows.
They justify testing on the existing 512 MiB service, not claiming Linux fit before
measurement. One worker/thread and a serialized encoder bound allocation. Existing
frontend cold-start retries and UptimeRobot monitoring are preserved.

Official references: [Render deploy lifecycle](https://render.com/docs/deploys),
[health checks](https://render.com/docs/health-checks),
[rollback semantics](https://render.com/docs/rollbacks),
[pgvector SQLAlchemy integration](https://github.com/pgvector/pgvector-python),
[pgvector cosine search](https://github.com/pgvector/pgvector),
[Neon extensions](https://neon.com/docs/extensions/extension-explorer).

## Historical preparation record (pre-initial deployment)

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

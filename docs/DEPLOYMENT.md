# Deployment preparation: Vercel and Neon

## Current direction — production release held

Both React and FastAPI now target the **existing Vercel Hobby project** `opsledger`
(`prj_a6Kn3oWOhigaaRG3E2WldPDZ3xQg`), preserving `https://opsledger-ai.vercel.app`.
No cloud setting, domain, environment value, plan or deployment has been changed.
Render remains untouched as temporary rollback. **Do not execute the older Render
rollout below or deploy compatibility commit e92d3cb to Render.** Both `7bae5a7`
and `e92d3cb` remain preserved locally.

Independent work is on `prep/vercel-runtime`, from `7bae5a7`, in
`tmp/vercel-prep-worktree`. Codex 2 Part 2, final integration, complete isolated
regression, Vercel Preview and fresh production authorization remain required.

### Proposed configuration

- `index.py` exports the existing ASGI app without Uvicorn, migrations, seeding or
  indexing. Under Vercel it requires TLS Psycopg PostgreSQL. Preview additionally
  requires an isolated `*_test` database, preventing use of production financial data.
- Root `requirements.txt` uses the existing hash-locked runtime, including FastEmbed
  and pgvector. Python stays 3.12; no new framework or provider is introduced.
- `vercel.json` selects FastAPI, one `sin1` region near Neon Singapore and a 60-second
  function limit. `outputDirectory: null` overrides the old frontend-only setting.
  No paid large-function, memory upgrade, multi-region or failover feature is enabled.
- `backend/scripts/vercel_build.py` explicitly prepares the pinned model, verifies
  384 dimensions, runs the existing npm/Vite build and copies output to `public/`
  for the CDN. It forces `VITE_API_BASE_URL` empty for same-origin API requests.
  Only `/` rewrites to `/index.html`; API paths never rewrite into the React shell.
- Upload/bundle rules exclude credentials, worktrees, caches, dependencies, tests and
  media/documentation while retaining packaged policy JSON and prepared model files.
  Public assets stay on the CDN. No credential belongs in any `VITE_*` variable.
- Startup loads model files offline without bytecode writes. Neon is the only durable
  store. With `VERCEL` set, each warm process allows two SQL connections plus two
  overflow, five seconds of pool wait and ten seconds to connect. Use the existing
  Neon pooled runtime URL. Financial/provider deadlines and transaction logic are
  unchanged; verify Part 2's nested workflows against this bounded pool.

Read-only CLI inspection found the existing project uses Vite, `npm run build`,
`frontend/dist`, Node 26.x and Fluid compute in `iad1`. These settings remain unchanged;
the proposal is local only. The Vercel connector returned project-not-found, so the
authenticated CLI was used for read-only project/team inspection.

### Actual limits and measurements

Official limits checked on 2027-01-02: Python 3.12 is supported, standard Python
bundles allow 500 MB uncompressed, and Hobby provides 2 GB memory with at most 300s.
The candidate uses only 60s. Linux runtime packages: **288,136,725 bytes**; pinned
model assets: **91,333,544 bytes**. Their **379,470,269-byte** subtotal leaves room for
application/adapter overhead, but is **not an emitted Vercel bundle measurement**.

Two fresh Linux/CPython 3.12 processes on WSL's native temporary filesystem imported
the complete application plus model/query in **7.54s and 6.95s**, peaking at
**315,002,880 and 314,773,504 bytes RSS** (~300 MiB). Warm embeddings took ~4–6ms.
These are local Linux measurements, not hosted cold-start or concurrency guarantees.
The Windows-mounted filesystem took 49.52s and is not a hosted latency claim.

### Audit before indexing

`python backend/scripts/check_policy_index.py` explicitly opens a read-only PostgreSQL
transaction. It checks 33 authoritative section hashes, model/revision and dimensions
without loading a model, migrating or indexing. Production and test-public audits found
**no `policy_embeddings` table**. Earlier 33-vector tests used temporary isolated schemas.
No production migration/indexing occurred, and production is not claimed to store vectors.

After authorized isolated Preview setup, audit the correct schema first. Use the existing
explicit synchronization CLI only for missing/outdated rows. A genuine isolated test
verified 33 vectors and a repeat sync of **zero** rows. Production migration/index actions
still require authorization and aggregate before/after checks; never run the seed CLI.

### Remaining sequence

1. Receive and review Codex 2 Part 2; integrate it with preserved `7bae5a7` and this
   preparation. Review later migrations/readiness gates without recreating revisions.
2. Rerun full backend, mandatory evaluations, PostgreSQL/pgvector, authorization,
   memory, financial concurrency/idempotency/reconciliation, build/lint and browser suites.
3. Use existing free isolated Neon infrastructure for an explicitly Preview-targeted
   deployment. Apply migrations only there; audit and synchronize embeddings incrementally.
4. Verify the Preview's runtime, actual bundle, region, memory/duration, model files,
   API/static routing, cold/warm behavior, read-only filesystem, both real retrieval
   modes, default Hybrid, citations and disposable financial journeys. Check logs and
   actual runtime memory. Do not equate a green build with successful deployment.
5. Request fresh production authorization with the exact commit, migration/index plan,
   Preview results/URL and rollback procedure. Only then publish/migrate/deploy or promote.
   Keep Render unchanged unless the owner gives a further explicit instruction.

Native `vercel build` was attempted but blocked by Windows symlink permissions in
the CLI cache (`EPERM`). The explicit model/React build and Linux probes passed.
No successful native Vercel build or hosted Preview is claimed yet.

References: [FastAPI/static routing](https://vercel.com/docs/frameworks/backend/fastapi),
[Python runtime](https://vercel.com/docs/functions/runtimes/python),
[function limits](https://vercel.com/docs/functions/limitations),
[Hobby memory](https://vercel.com/docs/functions/configuring-functions/memory),
[region configuration](https://vercel.com/docs/functions/configuring-functions/region).

## Historical Render plan — superseded, do not execute

Current status: the Render backend is live on a free Singapore instance at
https://opsledger-api-1471.onrender.com, with the existing Neon database and exact CORS
origin `https://opsledger-ai.vercel.app`. See [actual hosted verification](RENDER_LIVE_VERIFICATION.md).
The preparation record below predates deployment and retains its historical status statements.

## Reviewed upgrade release procedure — 2027-01-02 (not executed)

**Integrated candidate:** this session's `16a9b06` and the supplied Part 1 commit
`8868892ed82d5dbd0e4852ba8bf494ef73ccacc1` are integrated in the isolated
`release/intelligence-pgvector` worktree. The original workspace remains intact.
The owner designated this session for integration/deployment, but has not authorized
publication, deployment or production migration. Use the final integrated commit,
matching API and browser together, after the recorded combined checks and approval.

Target stays `srv-dcr084ec6qcc7380c0dg`, free/Singapore, existing Neon `neondb`,
and `https://opsledger-ai.vercel.app`. Read-only inspection found the live backend
at `3c1a91f` / deploy `dep-dcrbc7d9el5s73fphmpg`; memory limit 512 MiB. No paid
resource or provider change is needed. Automatic Render deploys remain off.

**Approval gate:** the owner explicitly requires production migration approval.
Migration **0004** enables `vector`, creates derived `policy_embeddings` (33 rows,
384-dimensional vectors) and adds `agent_states.last_intent`. It does not reset
orders, accounts, shipments, refunds, conversations, approvals or execution state.
The actual test database migration/index/search checks passed before this request.
Migration **0005**, authored by the other session with parent 0004, adds only nullable
`agent_states.pending` JSON for durable clarification. Apply the exact reviewed migration;
do not recreate it. The integrated readiness check expects 0005. Both migrations are
additive; new support tickets may create their explicit unscoped synthetic account.

1. Publish/deploy the small compatibility commit `e92d3cb`
   from `release/compat-0004`, keeping the existing BM25 configuration temporarily.
   Its only behavior change accepts schema 0003, 0004 or 0005 in readiness/startup checks.
   **46 tests passed** including all three revision gates. Verify `/health` and preserve
   this compatible build as the rollback target before changing the database.
2. After explicit approval, use the existing ignored `.env.neon` direct TLS migration
   URL; run `alembic -c backend/alembic.ini upgrade 0005`, then the explicit indexing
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
uv run --no-project --env-file .env.neon .venv/Scripts/python.exe -m alembic -c backend/alembic.ini upgrade 0005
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
the retained **compatible** `e92d3cb` build. Restore `RETRIEVAL_MODE=bm25` and the
previous disabled semantic setting for that historical build, preserving server secrets,
CORS and capabilities. The compatibility build accepts revision 0005 and ignores the
new derived table/columns. It restores the older application behavior, including its
older conversation interface; it does not implement the new first-contact support API.
Do not resume chat on an unresolved approved operation during rollback: inspect/reconcile
that operation through its existing persisted receipt/checkpoint path first. New
unscoped support tickets may require a fresh ticket in the restored frontend.
Do not downgrade/drop production tables or rerun seed.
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

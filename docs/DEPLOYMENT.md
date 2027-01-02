# Deployment: Vercel Services and existing Neon

## Part 3 release candidate - production remains held

The existing worktree `tmp/vercel-prep-worktree` now uses `release/final-vercel`.
Merge `3aee633` combines `be9dda4` with Part 2 `bec2743` (Part 1 already has shared
ancestry through `7bae5a7`). Preserved branches still point to `7bae5a7`, `e92d3cb`
and `be9dda4`. No commits were blindly replayed. Part 4 `fbd367a` from `codex/frontend-polish` is integrated in merge `b0a6db7`.
Locked orb source/original styles are unchanged; combined hosted checks remain pending.

The existing Vercel Hobby project is `opsledger`, ID
`prj_a6Kn3oWOhigaaRG3E2WldPDZ3xQg`, team `team_8nlg8StLcGe4ma2m32LOaMiF`.
The production alias stays `https://opsledger-ai.vercel.app`. No production push,
migration, environment change, cutover or paid service is authorized. Render stays
untouched as temporary rollback. Do not follow historical Render rollout commands.

### Services configuration

Official Services documentation checked 2027-01-02 describes beta availability on all
plans and per-service build/runtime settings. The published JSON schema accepts the
candidate. CLI 68.6.0 dry-run source inventory is 181 files / 3,465,098 bytes at its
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
Vercel rejected branch-scoped variables while the branch was absent from GitHub. The owner authorized pushing only `release/final-vercel` after local checks and the outgoing-history audit. No main push, production migration, production environment change or promotion is authorized. No new external project/database is needed.

After local checks, publish only a Preview with `vercel deploy --environment preview
--yes`; retain its exact source revision. Inspect it with `vercel inspect
<preview-url>` and runtime logs. Do not print secret variables or sensitive bodies.
Part 4 is integrated at its supplied full hash; locked orb source remains unchanged.
Publish and verify the combined Preview after the recorded local checks pass. The required video is
`https://www.youtube-nocookie.com/embed/sd15Tee82K4`; no guided tour is allowed.

Only then request fresh production authorization with commit, results, exact migration/
index deltas and Preview URL. After approval, production environment configuration, the additive migration and a
production-target build are separate explicit actions. **Never promote the isolated
Preview artifact with its test-database environment.** Build the same audited source
with production-scoped server secrets and `vercel deploy --environment production
--skip-domain --yes` only after authorization. Verify that unaliased production-target
artifact with read-only checks before `vercel promote <verified-production-url>`.
Production smoke tests are read-only. No production commands here have been run.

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

## Historical Render plan ? superseded, do not execute

The untouched incumbent remains at https://opsledger-api-1471.onrender.com on the
free Singapore service, with automatic deployment disabled and Git branch main.
The old frontend and Render runtime predate this candidate. Their previous setup,
measurements and rollout proposals remain in Git history and dated verification
reports, including [Render verification](RENDER_LIVE_VERIFICATION.md). They are not
current deployment instructions. In particular, do not restore obsolete retrieval
modes or point Preview at production Neon. Only Vector and Hybrid are active here.

### Preview build repair ? 2027-01-02

The first actual Services cloud build accepted both services and built React, then
failed `PYTHON_REQUIREMENTS_PARSE_ERROR` while parsing the legacy repository-root
requirements include. `.vercelignore` now excludes that obsolete adapter manifest
from Services uploads. Backend installation explicitly uses the unchanged hashed
runtime lock in its own service virtual environment, including FastEmbed. No pins,
model or application behavior changed. The CLI rejects `--skip-domain` for Preview;
use explicit `--environment preview --yes`, never `--prod`.

The second Preview built the model successfully, then failed the actual account's
225 MB packaging gate at 382.55 MB. Its diagnostic explicitly states that custom
installation disables automatic optimization. The candidate now uses native
`backend/uv.lock` with no custom install override. All 74 Linux/Python 3.12 runtime
package versions are constrained to and verified identical to the original hashed
lock; platform-only Windows/JavaScript dependencies are not Linux runtime additions.
FastEmbed is a required dependency because both supported retrieval modes need it.
The generated native lock passed `uv lock --check`. This is a packaging repair;
application tests and benchmarks are not repeated because runtime versions and
application source are unchanged. Hosted packaging/runtime success remains pending.
The observed 225 MB custom-install limit takes precedence over an assumed 500 MB
generic documentation allowance for this deployment.

The native build reached Ready, but authenticated `/api/version` invocation failed.
Actual runtime logs identify the cause: runtime dependency optimization invoked uv
with downloads disabled, while `.python-version` demanded 3.12.12 and the managed
runtime had a different 3.12 patch. The service now requests supported Python **3.12**
major/minor, as Vercel's own build warning recommends. Package versions, model and
application behavior remain unchanged. Build Ready is explicitly not a runtime pass.

Actual working Preview at application revision 568c59e:
https://opsledger-73x0iewi1-symmetry7s-projects.vercel.app . Health/version, real
retrieval, scoped conversation and one-confirmation refund/Ledger reload passed.
See VERIFICATION.md for precise boundaries. A minimal server-only readiness log now
reports peak process RSS (event/PID/integer bytes only), allowing actual free-tier
memory verification without a public diagnostics endpoint or sensitive logging.

### Production environment and rollback preconditions

The isolated Preview is not itself the artifact to promote. It permanently contains
its Preview/test environment. After separate production authorization, configure the
existing production pooled TLS Neon URL and server-only keys, remove stale production
`VITE_API_BASE_URL`, and build the audited source for production without aliasing.
Do not copy a test search_path or Preview revision override to production. Frontend
and backend revisions must agree. Prepare and read-only verify a second compatible
production-target artifact from the already verified 568c59e source as rollback before
cutover; that source uses migration 0005 and the same Vector/Hybrid architecture.
The current old Render service is not a verified post-0005 rollback artifact.

Review the production inventory again immediately before approved migration. If it
still has 0003 and no vectors, the existing additive 0004 then 0005 plus 33 genuinely
missing policy embeddings are expected. Never reset or seed business tables. Save
counts/hashes and compare all financial records, then verify the new production
artifact and the compatible rollback artifact against the migrated database before
changing the alias. Failure requires stopping and repairing forward; no destructive
schema downgrade is an acceptable rollback. Retain Render history unchanged.

Public-demo repeatability remains a product gate: shared fixed financial fixtures
cannot be reused by a different reviewer after an approved/completed operation.
Expiry does not transfer approved authority, as intended. Local/hosted isolated
schemas prove financial recovery but do not implement durable per-reviewer public
sandboxes. Do not claim unlimited repeatability or bypass unique refunds/session
ownership to make a demonstration succeed.

Manual CLI Preview builds do not receive this project's branch-scoped secrets even
when local Git is on the release branch. The separate manual Chaos Preview reached
Ready but failed the runtime PostgreSQL guard. Use the authorized release-branch Git
trigger for branch-scoped Preview environments. Never broaden secrets to all Preview
branches to bypass this limitation. The working Git Previews remain unaffected.

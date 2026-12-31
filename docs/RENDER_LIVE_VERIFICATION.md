# Render backend deployment verification

Initial deployment verified 2026-12-31 at 07:38:46 UTC. Live backend:
https://opsledger-api-1471.onrender.com.

## Configuration

- Workspace: Vinayak Tiwari's Workspace (`tea-csp8og3gbbvc73a8t88g`), selected by the owner.
- Source: https://github.com/Symmetry7/OpsLedger, `main`, commit `774c9a9871e6407de9389d2f1dad709629be0972`.
- Repository Blueprint: `render.yaml`; Render Blueprint `exs-dcr05u7lk1mc73fpjhqg`.
- Service: `opsledger-api-1471`, `srv-dcr084ec6qcc7380c0dg`.
- One Python web instance, plan `free`, region `singapore`; automatic deployments and Blueprint auto-sync off.
- Initial deploy: `dep-dcr0bvnlk1mc73fq93hg`, `live`, finished 07:38:01 UTC.
- Exact CORS configuration: `["https://opsledger-ai.vercel.app"]`.
- Existing pooled Neon URL and Gemini key transferred privately to service environment variables. Values are omitted from records; direct migration credentials were not deployed.
- No Render database, disk, worker, or paid resource was provisioned.

## Actual results

Final-instance startup logs confirmed PostgreSQL connectivity, migration revision
`0003`, and 12 accounts, 40 orders, 40 shipments and 8 refunds. This was a read-only
schema/seed check; deployment ran no migration, seed or reset. Uvicorn completed
startup and listened on `0.0.0.0:10000`.

All 14 public HTTPS checks passed after the corrected deployment became live:

- `/health`: 200, `{"status":"ok","database":"ok"}`.
- `/health/live`: 200, `{"status":"alive"}`.
- Orders list/detail, shipments, refunds, policies, UI metadata, refund ledger,
  historical evidence and OpenAPI: 200. Returned 40 orders, 40 shipments, 8 refunds,
  11 policies and an OpenAPI document with 28 paths.
- `/api/sessions/current` without credentials: expected 401.
- POST preflight from `https://opsledger-ai.vercel.app`, with authorization,
  content-type and human capability headers: 200 and exact allow-origin response.
- Preflight from superseded `https://opsledger.vercel.app`: 400, no allow-origin response.

The error-level application-log query returned no entries for 07:37:20-07:39:05 UTC.
Startup and application logs were inspected separately. The first log query returned
a temporary Render 503; subsequent queries succeeded. An early CORS check reached
the previous instance during rollout; the complete check passed after traffic switched.

These checks made no database writes or inference calls. Live Gemini quality/quota,
financial end-to-end workflows, frontend deployment and cold-start/load behavior
were not tested in this pass. The live-provider metadata label proves configuration,
not successful inference.

Evidence: [HTTPS check results](evidence/render-live-verification.json).
Service: https://dashboard.render.com/web/srv-dcr084ec6qcc7380c0dg.

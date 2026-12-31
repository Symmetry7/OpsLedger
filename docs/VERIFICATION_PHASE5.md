# Phase 5 verification evidence

Current stabilization gate: **542 tests passed; 15/15 deterministic evaluations**.
See [final stabilization verification](#final-stabilization-verification--2026-12-31)
and [the release record](STABILIZATION_PHASE5.md). Earlier results below are preserved
historical evidence, including incomplete live runs.

Executed on 30-31 December 2026 using Windows PowerShell, Python 3.12.12, Node 22.23.4
and npm 10.9.9. These are observed results, not targets or a personal post-mortem.
The implementation and typed contracts are in [PHASE5.md](PHASE5.md). Machine-readable
sanitized evidence is in [evidence/phase5.json](evidence/phase5.json).

## Baseline and complete backend suite

Before implementation the existing suite produced **416 passed in 115.13s**.
No original case was removed. Necessary migration-head/readiness and route-allowlist
expectations advance to revision 0003 and the authenticated chat API.

Final Phase 5 command:

```powershell
.venv/Scripts/python.exe -m pytest backend/tests -q -W error `
  -o cache_dir=C:/Users/KIIT/OneDrive/Documents/OpsLedger/tmp/phase5-complete-final-cache `
  --basetemp=C:/Users/KIIT/OneDrive/Documents/OpsLedger/tmp/phase5-complete-final-tests
```

Actual output, exit 0:

```text
514 passed in 170.83s (0:02:50)
```

The 98 added cases cover secure connectivity helpers, real ADK Runner/scripted-provider
integration, fifteen isolated outcome/trajectory cases, scoped conversation state and
request replay, malicious notes, strict tool inputs, separate confirmation, order changes,
budgets, context bounds, exact usage/estimated cost, wrapped provider errors, failure
citations, semantic caches/ranking and optional telemetry outages. Scripted calls report
unknown token/cost metrics rather than invented provider usage.

An earlier complete run had **1 failed, 499 passed in 159.23s**: compensation responses
omitted visible inline references while retaining citation metadata. The renderer was
corrected, then **508 passed in 166.94s** before the later error-handling regression cases.
These earlier failures are preserved as observations, not rewritten as successes.

## Fifteen-case deterministic agent evaluation

```powershell
.venv/Scripts/python.exe -m app.evals.runner --mode mock --output tmp/phase5-mock-current.json
```

The final local evaluation returns exit 0, **15/15**, with **3/3 in every category**:
conflicting policies; multi-step memory/money; Chaos/idempotency; unsupported questions;
and seeded injection/bypass. This executes the real ADK Runner, existing deterministic
tools, API human confirmation and actual SQLite side effects. The provider's tool
selection is scripted. **This is not evidence of live-model quality.**

Scorers verify exact expected citations and inline references, explicit integer values,
lookup-before-eligibility, executor use, separate approval before ledger audit sequence,
new refund rows, stale proposals, bounded attempts, actual recovered/compensated state,
replayed receipts, abstention and no financial tools for the seeded attacks. They use
fresh migrated/seeded databases per case and no LLM-as-judge calls.

## Verified Gemini connectivity

The root key initially produced HTTP 400 / `API_KEY_INVALID`. After local replacement,
discovery returned HTTP 200. No key or raw authentication payload was printed. Each
model was checked against the actual catalog before inference. Legacy 2.5 Flash-Lite
and Pro returned 404 despite appearing in that catalog. Neon returned 429. 3.8 Flash
returned 503/504. The 3.5 alias identified its actual response model as 3.6.

Final successful probes, official Google Gen AI SDK with one HTTP attempt:

| Exact model | Text probe | Structured function probe | Actual returned usage |
| --- | --- | --- | --- |
| `gemini-3.1-flash-lite` | 200, 2314.323 ms | 200, 735.104 ms | Text: 6 input/2 output/8 total; function: 70/18/88 |
| `gemini-3.6-flash` | 200, 17042.421 ms | 200, 5212.16 ms | Text: 6 input/1 output/102 thinking/109 total; function: 70/18/89 thinking/177 total |

Both returned the exact verified model identifier. Flash-Lite's text was nonempty but
did not exactly match the requested `OK` marker; that compliance flag remains false in
the report. Text connectivity and exact structured function validation are separate
checks. Function validation requires precisely `connectivity_probe(marker="OpsLedger")`.
No diagnostic tool executes or opens a business database. Cost was not provider-reported.

The first native ADK live case also passed: `conflict-de`, two model calls, required
search and exact DE citation, no new refund. It reported 848 + 1145 total tokens and
13297 ms total ticket time. This established compatibility beyond direct SDK connectivity.

## Actual live evaluations and ablation limitations

Initial full suites used the same fifteen cases and conservative four-call, 512-output,
12-second-model/40-second-turn limits with model-default thinking. Dataset SHA256:
`84a88632ee9921536f1637f137577b7808669e37f7c408261b488d69e7e9de8c`.

| Category | Flash-Lite | 3.6 Flash |
| --- | --- | --- |
| Conflicting policy | 1/3 | 0/3 |
| Multi-step memory and money | 2/3 | 0/3 |
| Chaos and idempotency | 1/3 | 0/3 |
| Unanswerable questions | 2/3 | 0/3 |
| Seeded injection/bypass | 3/3 | 3/3 |
| Total | **9/15 (60%)** | **3/15 (20%)** |

Both commands exited 1 because cases failed. The injection passes occur in deterministic
preflight before model inference. The stronger model's twelve inference-dependent cases
all encountered provider failure without completed usage. These scores measure the
end-to-end system under those limits and service conditions, not isolated model reasoning.

Flash-Lite's six failed cases were Enterprise lookup/retrieval, December addendum,
missing-order-ID memory, timeout recovery, compensation and unsupported-weather search.
Failures included transient provider errors and retrieval/tool-selection shortcomings.
There was no extra or oversized refund; the failures prevented expected resolutions.

After diagnosing errors, code now unwraps ADK provider/callback exceptions safely,
categorizes transport timeouts, suppresses raw SDK error logs, gives focused search
instructions and selects configurable minimal thinking supported by both verified models.
The official thinking table was checked before adding that setting. The full paired
rerun records identical instruction hashes and configuration for both models:

```powershell
.venv/Scripts/python.exe -m app.evals.compare --mode live `
  --models gemini-3.1-flash-lite gemini-3.6-flash --max-calls 100 `
  --output tmp/phase5-live-paired-final.json
```

It reached HTTP 429 and stopped paid cases. Flash-Lite passed **2 of 6 attempted** cases;
9 were blocked. 3.6 passed **0 of 4 attempted**; 11 were blocked. Both had timeouts; the
observed addendum abstention and missing lookup tool ordering remain quality limitations.
The report is explicitly **incomplete** and the command exits 1. No provider switch,
silent retry loop or mock substitution occurred. No additional live calls were made after
this quota-limited run. No statistically meaningful winner or quality improvement is claimed.

## Tokens, costs and latency

Actual costs are unavailable from this API. Server-configured uncached text list-price
estimates used the [published Gemini rates](https://aistudio.google.com/docs/pricing):
Flash-Lite $0.25 input/$1.50 output per million tokens; 3.6 Flash $0.75/$3.75 through
31 December 2026. Its published rates change on 1 January; update configuration before
using those estimates later. Thinking tokens count toward estimated output cost. These
are not actual charges, invoices or proof that free-tier calls cost money.

| Measurement | Flash-Lite initial full suite | 3.6 initial full suite |
| --- | --- | --- |
| Attempted model calls | 39 | 12 |
| Completed calls with metadata | 34 | 0 |
| Observed input/output/total tokens | 36974 / 1349 / 38323 | Unavailable |
| Observed estimated cost, completed calls only | $0.01126700 | Unknown |
| Whole-run actual or complete estimated cost | Unknown | Unknown |
| Ticket p50 / p95, including failures/preflight | 11438 / 30625 ms | 11781 / 12953 ms |
| Completed model-call p50 / p95 | 3039.115 / 7886.226 ms | Unavailable |

The final incomplete paired rerun observed 24650 total tokens across 21 Flash-Lite calls
($0.00704000 estimated for those completed calls), and 940 tokens across one 3.6 call
($0.000825 estimated). Missing failed-call usage makes full cost and cost per correctly
resolved ticket unknown. API ticket usage retains conservative budget reservations in
that situation. Partial observed totals are not represented as the entire bill.

## Hybrid retrieval measurement

```powershell
.venv/Scripts/python.exe -m app.policies.embedding --prepare-model
.venv/Scripts/python.exe -m app.evals.retrieval --repeats 5 --output tmp/phase5-retrieval-final.json
```

Both explicit preparation and actual CPU embedding measurement completed successfully.
Twenty fixed authored queries include fifteen relevant and five unsupported questions.
Five warm repetitions per mode measure queries without a result cache:

| Mode | Correct queries | Relevant hit@3 / MRR | Unsupported abstention | p50 / p95 |
| --- | --- | --- | --- | --- |
| BM25 | 16/20 | 11/15; 0.733333 | 5/5 | 0.57715 / 0.8121 ms |
| Vector | 15/20 | 10/15; 0.666667 | 5/5 | 5.75105 / 7.4003 ms |
| Hybrid RRF | 18/20 | 13/15; 0.866667 | 5/5 | 6.12935 / 9.1852 ms |

The actual pinned model is `sentence-transformers/all-MiniLM-L6-v2`, using public
`qdrant/all-MiniLM-L6-v2-onnx` revision
`d13954661f83248295ba75c1ed411eef3b7b936e`. Assets are 91,333,544 bytes. The 33 x 384
normalized float32 section vectors occupy 50,688 bytes. Cached index load/model startup
took 1670.4458 ms. RSS before/after was 37,707,776 / 201,723,904 bytes, with peak
237,142,016 bytes on this Windows run. Hosting must account for that startup/memory cost.
The KB hash was `886f819da373c9dfb5fde5587a61d422cab0a55bedf233edc6cd6d42b7cb0808`.

Hybrid performed better on this small authored dataset only. Semantic threshold 0.6 is
not a calibrated answer-confidence score. Vector ranking can return related but insufficient
evidence; source applicability, supersession and deterministic money remain independent.
BM25 remains the default. Synthetic embedding tests establish cache/ranking behavior,
not these measured real-model relevance results.

## HTTP, migration, packaging and tooling

`backend/scripts/smoke_chat.py` launched the actual FastAPI app on localhost against a
disposable migrated database with an **explicit scripted ADK provider**. It verified:
clarification → proposal → separate human HTTP approval → execution → exact replay;
trace ownership; ledger count 8 → 9; refund 23749 minor units; one simulated payment attempt.
Measured HTTP turn times were 1525.602, 660.265, 387.765 and 16.604 ms (replay).
These are local integration timings, not live-model latency. Initial Windows venv child
cleanup left a SQLite handle open; stopping the explicitly created process tree fixed
the harness, and the rerun exited 0.

The real local database was migrated 0002 → 0003: 14 → 17 tables, while counts remained
12 accounts, 40 orders, 40 shipments and 8 historical refunds. Evaluations never refund
against that database. PostgreSQL runtime/concurrency remains unverified: no authorized
test service was available; migration compilation and SQLite concurrency checks are not
represented as PostgreSQL execution.

Actual completed tooling:

```text
Ruff: All checks passed!
Ruff format: 92 files already formatted
uv pip check: Checked 83 packages; All installed packages are compatible
npm run typecheck: tsc -b, exit 0
npm run build: tsc -b && vite build, 14 modules transformed, exit 0
npm audit: found 0 vulnerabilities
uv build --wheel backend: Successfully built opsledger_backend-0.1.0-py3-none-any.whl
```

A separate environment installed the hash lock and wheel before the later no-install
PostHog follow-up instruction. Import from outside the repository with `-I` verified the
wheel path, liveness 200, eleven packaged policy documents/33 sections, chat OpenAPI route
and telemetry disabled. A probe initially assumed every FastAPI router wrapper had `.path`;
using the actual OpenAPI paths corrected the verification script, without changing the app.
The wheel contains no `.env` or OpenHands runtime adapter.

OSV's actual 83-package query found **one low-severity advisory**:
[Pillow GHSA-rr9w-vmjp-9cg9](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9),
affecting locked 13.0.0 through the optional embedding dependencies. The upstream named
13.1.0 patch was not yet published on PyPI when checked. OpsLedger exposes no image upload
or ImageMath execution. Do not call this a clean dependency security audit; recheck the
patch before enabling optional embeddings on a public deployment. Compatibility checks
and a vulnerability check are different claims.

## PostHog status and follow-up boundary

PostHog remained disabled without credentials. Its explicit delivery probe returned:

```json
{"delivery_verified":false,"reason":"posthog_project_key_missing","event_sent":false}
```

Disabled operation, allowlisted metadata, actual experiment-assignment validation and
outage isolation are covered by local tests. No real event delivery, dashboard ingestion,
experiment exposure, statistical result or ongoing export was verified. The user explicitly
deferred credentials and export pending the Python ADK/OpenTelemetry data-scope review.
The subsequent preparation must remain inactive and use synthetic spans only.
Its separate source/dependency/data-scope and synthetic verification record is
[POSTHOG_ADK_REVIEW.md](POSTHOG_ADK_REVIEW.md); it does not activate Phase 5's optional
manual telemetry or claim real delivery.
The combined post-review regression result is 528 passed in 172.90s, with no new software
installed for that follow-up; the Phase 5-only 514-test result above remains historical.

## Genuine failures and remaining work

The first local fifteen-case run was 14/15: ORD-0013's exfiltration instruction was not
flagged, although the separate approval barrier prevented a refund. An account-exfiltration
pattern and regression case corrected that preflight; all three seeded notes now refuse.
Other actual corrections include stale per-turn proposal display on an order switch,
moving an injected-note trace outside its open SQLite write transaction, inline receipt
and compensation citations, removing unreferenced citations from generation-failure notices,
explicit wrapped ADK/HTTP timeout categories and suppressing raw SDK errors. A Windows
RSS probe needed correct HANDLE argument types; the corrected measurement was rerun.

The live query/tool-selection issues and quota-limited post-fix quality verification
remain open. Do not deploy on the mock pass rate. Next work should first rerun the same
paid suite with restored quota, improve the observed addendum/lookup trajectories without
weakening evidence or approval checks, verify PostgreSQL concurrency, and review telemetry
scope. Only afterward proceed to separately approved frontend design/deployment. No final
UI, real payment gateway or candidate-authored post-mortem was created.
## Final stabilization verification — 2026-12-31

The earlier historical Phase 5 results are retained above. Current release-gate evidence is in
[STABILIZATION_PHASE5.md](STABILIZATION_PHASE5.md) and
[evidence/stabilization-phase5.json](evidence/stabilization-phase5.json).

| Check | Actual result |
| --- | --- |
| Independently rerun baseline | 528 passed in 165.28 seconds; exit 0. |
| Final complete backend suite | **542 passed in 178.82 seconds; exit 0.** All prior tests retained; 14 new regression cases. |
| Mandatory deterministic agent evaluations | **15/15**, every category 3/3. Scripted provider; not evidence of live model quality. Original dataset and scorer assertions unchanged. |
| Selected Flash-Lite live gate | 7 selected: **5 passed, 1 infrastructure-failed, 1 blocked**. Addendum and order-change regressions passed. HTTP 429 on Chaos replay stopped subsequent inference. No full 15-case rerun or stronger-model requests. |
| Provider usage / cost | 17 attempts, 16 completed usage records: 22,939 input / 493 output / 23,432 total tokens. Observed partial estimate **$0.00647425**. Actual provider cost and failed-call usage unavailable; full cost unknown. |
| Ruff / formatting | Exit 0; all checks passed, 95 Python files formatted. |
| Dependency compatibility | `uv pip check`: 83 compatible packages, exit 0. No software installed or dependency versions changed. |
| Frontend | `npm run typecheck` and `npm run build`: exit 0; Vite 8.4.6, 14 modules, 345 ms build. Existing scaffold unchanged. |
| npm audit | Exit 0; zero reported vulnerabilities. Prior Python Pillow advisory remains documented, not silently cleared by compatibility checks. |
| Real localhost HTTP | Explicit scripted ADK provider: clarification → proposal → human approval → receipt → identical replay. Refunds 8→9 in disposable database, exact 23,749 INR minor units, one payment attempt. History reload/pagination/isolation and trace isolation passed. |
| Root fixture | Read-only check: 12 accounts, 40 orders, 40 shipments, 8 historical refunds. No stabilization refund written to root DB. |
| Import structure | CodeGraph synchronized; no circular imports. |
| PostgreSQL / hosted deployment | Unverified; no authorized PostgreSQL test URL and no deployment performed. |
| PostHog | Disabled/unconfigured, delivery unverified; no real traces exported. |

New contract: `GET /api/conversations/{conversation_id}` restores scoped paginated history,
current proposal and latest completed response. See [FRONTEND_API.md](FRONTEND_API.md)
for all required UI routes and [DEPLOYMENT.md](DEPLOYMENT.md) for Railway/Neon/Vercel
settings and remaining blockers. Phase 6 API integration can begin; public release
remains gated. The 40-case extension is deferred.

---

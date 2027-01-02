## Part 4 — frontend polish

The polish branch starts from Part 2 commit
`bec2743e206d991aea376d093e24db26aac434d4`. The browser used local FastAPI, a
disposable SQLite database and the simulated payment provider.

Playwright ran 116 cases. The suite passed 114 and skipped the PostgreSQL-only
case. One identifier case timed out during a Vite hot reload and passed on an
isolated rerun, giving 115 cases verified across both runs. The final two
screenshot cases also passed on a separate run. TypeScript and the Vite
production build passed.

- Before and after homepage screenshots cover 1920×1080, 1440×900, 1366×768,
  768×1024, 390×844 and 360×800. The heading-to-composer gap measured 28px on
  desktop and 20px on mobile. Tablet Ledger navigation remains visible.
- The WebGL source, original stylesheets and React orb renderer match the
  baseline. Reduced-motion orb center crops matched pixel for pixel at all six
  sizes.
- The welcome tests cover first visit, returning visitors, unavailable storage,
  Escape, focus trapping and restoration, Help reopening, 200% zoom on a short
  viewport, reduced motion, and the fallback link with the embed blocked.
  Live YouTube playback could not be confirmed in the test environment.
- The capture test tracks an order through natural chat, verifies the unchecked
  inspection requirement, confirms once, and verifies one recorded refund at
  INR 237.49 in the chat receipt and accessible Ledger table. The short mobile
  approval and mobile Ledger are included in the captures.

Set `OPSLEDGER_POLISH_EVIDENCE` to a local output directory when running the
browser suite to save the screenshots. Set `OPSLEDGER_POLISH_CAPTURE_STAGE=before`
when running the homepage capture spec against the baseline. The capture
directory and disposable databases stay outside the commit.

## Part 2 — unified refund review, recovery and receipt

Part 2 starts from Part 1 commit `8868892ed82d5dbd0e4852ba8bf494ef73ccacc1`.
Alembic stays at **0005**. The existing financial uniqueness constraints, pgvector
Vector Search and Hybrid Search remain in place.

### Reproduction and repair

- The disposable browser ran both pre-patch reproductions. A read-only quote had
  no amount-specific Review control. An aborted conversation refresh after payment
  still left exactly one recorded refund, but no receipt-to-ledger action.
- Chat, policy quotes and the Ledger eligibility result now lead to one versioned
  review. Reading a quote reserves nothing. Review recomputes the quote and binds
  the order and immutable financial snapshot in the owning conversation.
- A single click sends the human-only approval request and then the existing
  execution request. If a response is lost, the browser reads the exact approval
  and operation. The scoped resume action uses the original server key, checkpoints
  and execution leases. GET requests never advance the operation.
- The receipt is published from the committed execution response or a scoped GET.
  Ledger refetches independently of conversation or trace reads. An exact receipt
  filter finds the matching row without relying on the current page or filters.
- The approved shipment cancellation and simulated payment share one confirmation
  in the timeout preset. The 503 preset retries a read only. The three injected notes
  remain untrusted and provide no financial authority.
- A new broad anonymous order projection was rejected during automatic review.
  The enriched order table uses a bearer-scoped, paged projection. The existing
  synthetic catalog remains available before order scope is selected.

### Reproduction commands and boundary

- Backend: `.venv/Scripts/python.exe -m pytest backend/tests -q -W error`.
- Browser: `npm.cmd run test:e2e --workspace frontend`, using the disposable
  FastAPI harness. The PostgreSQL browser case uses an explicitly configured
  `*_test` database and randomly named schemas. Credentials stay in the process
  environment. The harness and the launcher clean up only the schemas created
  by that run. `python backend/scripts/run_postgres_browser.py` supervises the
  isolated test API when checking a real process restart.
- Safe ordinary request sequence: scoped chat and read-only quote → review POST →
  human approval POST → refund execution POST → scoped operation GET and exact
  ledger receipt GET. The approval and execution requests use server-bound
  identifiers and the existing capabilities. No capability or payment key is
  emitted in verification output.

### Verification results

- Full SQLite regression: **719 passed, one PostgreSQL/pgvector integration skip**.
  The final execution and conversation subset passed **95 tests**.
- Chrome broad run: **103 passed, two failed, one PostgreSQL-only skip**. The two
  failures were a Vite reload during the social-history test and an assertion that
  still looked for a developer attempt counter in the customer receipt. Both passed
  in the eight-case focused rerun. The Chaos case verifies the persisted count.
- A separate two-case browser run passed delayed-projection protection and the
  before-acknowledgement fault tests. Approval interrupted before reaching the
  server left zero payments. Execution interrupted before reaching it resumed
  the same operation exactly once after the verified approval.
- Isolated Neon PostgreSQL and Chrome: the end-to-end case passed for ORD-0002 and
  ORD-0004. ORD-0004 had one committed payment, one payment attempt, one refund
  of INR 237.49, and one approved/completed operation. The replay returned the
  same receipt. The operation GET, refund API, exact Ledger query, independent SQL,
  ticket and hard reload all matched. The Ledger read failure recovered through
  a read-only retry. Schema introspection confirmed order/kind, approval/operation,
  proposal/operation/revision and refund/order uniqueness. The supervised browser
  rerun passed after a real FastAPI process replacement, verified by a changed PID
  and the same receipt from the reopened schema. Both browser schemas were removed.
- Three isolated PostgreSQL lifecycle tests passed, covering competing proposal
  creation, reviewer ownership and local rollback after a committed simulated payment.
- TypeScript, production Vite build and Ruff passed. No production or live-provider
  checks were performed in this phase.

### Visual evidence

The separate 14 PNG attachments were unavailable. Fourteen reference stills were
extracted locally from the supplied 3840×2160, 90-second walkthrough and examined.
The running application was captured at 1440×810, 1440×900, 1366×768, 1920×1080
and 390×844. Captures and the side-by-side comparison are available in
`tmp/part2-layout/`. The check uses live fixture data, original SKU thumbnails,
the incumbent orb and short, scrollable approval and receipt components.

## Part 1 — conversation, authorization and approval

The starting checkout was at `3c1a91fdfe3ba5f4bb2b27a69fd8fc093f4a6b62` with the
pgvector upgrade already present as local changes. The Part 1 branch records that
dependency separately from the conversation changes.

### Conversation contract

The browser and Python share the examples in `backend/tests/order_id_contract.json`.
Four ASCII digits with optional horizontal spacing or the ordinary hyphen normalize to
`ORD-0000` form. The explicit Chaos IDs are valid. Equivalent mentions deduplicate.
Malformed, multi-order and suffixed tokens require clarification. The Python parser
runs before routing or reservation; recognizing an ID does not establish ownership.

`POST /api/sessions/support` opens a support ticket with access to no orders.
`POST /api/sessions/support/order` accepts a canonical ID and atomically selects its
public synthetic account once. It requires the ticket capability and cannot move an
already scoped ticket. The existing order tools check scoped ownership again. The
synthetic ticket keeps its original conversation and capability when it first receives
scope. Starting a different account requires a separate ticket and capabilities.
The existing public synthetic catalog is the authority for that demo selection.

Migration **0005**, parent **0004**, adds nullable `agent_states.pending`. The field
holds the outstanding intent, language, condition, and relevant order ID for
deterministic continuation. Completed runs record the assistant message sequence for
citation restores. The conversation GET projects scoped product, shipment and refund
facts without notes. Frontend refreshes use conversation and turn revisions to discard
older results, and trace reads are optional. Approved unresolved refunds remain
available for execution or reconciliation if a chat turn arrives. Inspection and the
separate confirmation capability still gate money movement.

### Before and after

| Browser or API journey | Observed before | Part 1 result |
| --- | --- | --- |
| Public Chrome, `Track ORD0009` | HTTP 200 clarification, invalid-ID guidance, 815 ms | Disposable Chrome resolves `ORD-0009` directly and shows its recorded cancellation |
| Public Chrome, `Track ORD-0004`, then return question | HTTP 200 for both turns at 818 ms and 3,117 ms, no proposal on this run | Disposable Chrome quotes INR 237.49 and INR 12.50 with inline policy citations. Explicit review opens approval |
| Seeded backend, `Track ORD0009` then `Mera refund kab aayega?` | The timeline fell through to the provider and returned `provider_unavailable` in the offline reproduction | Reads the EUR 89.99 receipt without inference and leaves the bank-credit date unknown |
| Seeded backend, return question followed by `ord 0004` | The unscoped support endpoint returned 404 | A single conversation keeps the question and unused condition through first order selection and a fresh GET |

Public timing measures elapsed browser time through the chat response. The public
reproduction created synthetic chat turns and did not approve or execute a refund.
All financial verification uses disposable data and simulated services.

### Verification

- Checkout baseline: 85 focused tests passed. The two new seeded reproductions failed
  before the patch. The mandatory 15-case evaluation remains part of the full suite.
- Full SQLite suite: **713 passed, one PostgreSQL-only skip**. A final focused run
  after authorization hardening and condition correction passed all **6** support tests.
- Disposable Chrome: **80 of 82** passed on the broad run. The two failures were test
  selectors/expectations for Ledger and the removal of raw notes from chat. Both
  passed on the five-case rerun. The cross-runtime contract also passed the added
  zero-width-character case. The browser uses fixed dates and a scripted provider.
- Across 72 measured turns in the broad browser run, backend median and p95 were
  **146.14 ms** and **247.47 ms**. Seventy-one turns reported no model usage. These
  are disposable local measurements, separate from the public timings above.
- Isolated Neon PostgreSQL: four support tests passed, covering migration 0005,
  scoped history, pending approval expiration, and approved refund recovery. After
  the seed gate was added, both first-contact tests passed on a fresh isolated schema.
- TypeScript check, production Vite build and lint passed. Browser checks used no
  production financial records. Neither search mode was changed.

Deployment requires applying 0005 after the already existing 0004 migration and
releasing the matching API and browser together. The public first-contact scope is
for the synthetic seed catalog only. Existing hosted behavior, live inference
quality and production configuration remain integration gates. The original
fallback still depends on bounded model/tool interpretation for uncertain phrasing.

# Intelligence, retrieval and Ledger upgrade — 2027-01-02

Release candidate status: implemented locally; **production migration and deployment
are not yet authorized or executed**. Existing public URLs and production financial
records are preserved. Initial commit was `3c1a91f`; original untracked files remain.

## Fresh baseline and reproduced causes

- Read AGENTS, the full AntBox assignment, engineering directive, architecture,
  deployment, Neon and latest chat/orb verification records before implementation.
- Fresh baseline: **608 backend tests in 237.16s**, warnings as errors; **32 browser
  tests in 1.6m**; TypeScript/Vite production build passed (655ms Vite).
- Four requested ID forms (`ORD0009`, `ORD 0009`, `ord0009`, `ORD - 0009`) reproduced
  `invalid_order_id`. Status parsing, SQL binding and initial browser account selection
  used incompatible matching logic. A shared canonicalization contract now covers them.
- Production retrieval was BM25; optional local vectors did not use PostgreSQL.
  The production lock omitted embedding dependencies. Both were inspected directly.
- Initial pytest setup failed on existing Windows temporary/cache directory permissions.
  A fresh `--basetemp` and `-p no:cacheprovider` repaired the environment; no safety
  assertion or application safeguard was disabled.

## Verification rounds

| Independent round | Actual result | Scope |
| --- | --- | --- |
| 1. Functional | **698 passed in 261.68s**, warnings as errors | Full SQLite regression including input, product matching, conversation, policy and execution checks at that checkpoint. |
| 2. Reliability/adversarial | **155 passed in 107.00s**, warnings as errors | Injection, account/session boundaries, approvals, duplicates, concurrency, leases, Chaos recovery, provider errors, retrieval availability and index lifecycle. |
| 3. Final release | Running; not yet claimed passed | Fresh full backend, build/types, formatting, PostgreSQL/pgvector and browser checks after final changes. |

The original mandatory dataset remains unchanged:
`84a88632ee9921536f1637f137577b7808669e37f7c408261b488d69e7e9de8c`.
Fresh deterministic ADK evaluation: **15/15**, five categories 3/3, 60 scripted model
calls and zero external inference. The historical ranking double is confined to tests
and explicit mock evaluation; it cannot establish vector/FTS quality. Retrieval responses
label that fixture. Genuine PostgreSQL checks below do not use that double.

## Real PostgreSQL and retrieval evidence

The existing authorized `*_test` database was used, with randomly named schemas removed
after each run. Production was inspected read-only: pgvector 0.8.7 is available but was
not installed there. No production migration, embedding ingestion or financial mutation
has occurred. Test fixture URLs now reject non-`*_test` PostgreSQL databases.

Actual integration: **1 passed in 34.84s**. It verifies additive migration 0004, actual
ONNX vectors in `VECTOR(384)`, idempotent ingestion, independent cosine and native FTS,
resolver supersession/citations, bound adversarial query text, incompatible revision
failure (503 and unavailable status), and incremental reindex recovery. Separate SQLite
lifecycle checks cover changed/removed sections, invalid dimensions/nonfinite/zero
vectors and preservation of all 40 orders/eight original refunds.

Pinned model: `sentence-transformers/all-MiniLM-L6-v2`, ONNX artifact revision
`d13954661f83248295ba75c1ed411eef3b7b936e`. Its actual measured output is **384**.
All 33 sections were indexed; repeated ingestion re-embedded **zero** rows.

Identical authored set: 40 queries, 31 relevant and nine unsupported, including spelling
errors, semantic paraphrases, Hindi/Hinglish, conflicts and supersession. Two timed
repetitions per query/mode after warm-up. Measurements include network round trips from
this Windows workstation to Neon Singapore, not hosted Render request latency.

| Measurement | Vector Search | Hybrid RRF |
| --- | ---: | ---: |
| Expected result/abstention cases | 35/40 | 38/40 |
| Recall@3 (ranked results only) | 83.87% | 93.55% |
| MRR@3 | 0.8011 | 0.8871 |
| Unsupported abstention | 9/9 | 9/9 |
| Citation referential integrity | 100% | 100% |
| Median end-to-end retrieval | 406.72 ms | 506.99 ms |
| p95 retrieval | 472.89 ms | 575.99 ms |
| Median query embedding | 6.73 ms | 6.56 ms |

Referential integrity means returned IDs map to preserved source sections; it is not an
independent answer-entailment score. The initial run is preserved separately: 21/40
Vector and 24/40 Hybrid, at threshold 0.6. Explicit supported phrase/typo normalization
and a 0.4 candidate gate improved results without changing source policy facts. This
is tuning on an authored set, not a held-out generalization claim. Two Hybrid misses
remain: "handling charge for sending this back" abstains, and a faulty-item fee paraphrase
does not rank the expected waiver in its top three. Vector also misses three short
return-window rewrites. Hybrid is preferred on this evidence; no ANN index was added.

Evidence: [initial benchmark](evidence/upgrade-retrieval-initial.json),
[final benchmark](evidence/upgrade-retrieval-final.json).

## Actual live Gemini check and cost

The first attempt reached **zero** provider calls because an experimental 8KB test
context cap rejected typed schemas. The failure is retained in
[context failure evidence](evidence/upgrade-live-context-failure.json). The application
retains its existing 24KB bound; no safeguard was relaxed in application settings.

Revised declared budget: three requests, nine calls, 250,000 conservative reserved
tokens. Actual real Gemini Flash-Lite result: **3/3 expected response states**, eight
calls, 16,132 input + 427 output = **16,559 provider-reported tokens**. Estimated cost
using configured prices: **$0.00467350**; provider-reported billing is unavailable.
End-to-end latencies: 3380.879, 3043.220 and 3247.516 ms. Cases cover ambiguous typo
product lookup, Hinglish return eligibility and a multi-turn refund explanation.
No financial execution was requested; all data was disposable SQLite. This selected
check is not a complete 15-case live evaluation or a broad multilingual benchmark.
[Live evidence](evidence/upgrade-live-gemini.json).

## Resource and visual checks

Standalone pinned embedding load + one query: 2.08s; 192.43 MiB resident, 225.37 MiB
peak. Full application imports plus model/query: 258.59 MiB resident, 291.13 MiB peak
on Windows. These are process measurements, not Linux/container guarantees. Render
read-only inspection confirms the existing service is free/Singapore with a 512 MiB
limit; incumbent (pre-upgrade) memory was approximately 140–143 MiB. Actual upgraded
Render startup and memory remain post-approval checks. No paid resource was created.

Eight original catalog assets total **43,882 bytes**. Browser checks at 1920×1080,
1440×900, 1366×768 and 390×844 verify real image loading, canonical order search,
keyboard detail navigation and no page/dialog horizontal overflow. Desktop/mobile
screenshots were visually inspected. Image failure fallback, account-switch confirmation,
two-mode retrieval selection and removed PostHog UI are covered. Final full browser
result is still pending. Homepage/orb regression remains in the original suite.

## Failures found and exact fixes

1. Incompatible ID parsing: centralized strict canonicalization and cross-runtime fixtures;
   SQL and tool ownership remain authoritative.
2. Plain lookups now bypass inference, so two scripted test plans stopped consuming their
   old first step. Updated input/plan alignment while retaining loop caps and per-turn
   lookup-before-eligibility assertions.
3. RRF assigns ordinal ranks even to tied source scores. Retained deterministic citation
   order and component-tie assertions; updated obsolete equal-fused-score expectation.
4. Strict tool-ID validation exposed synthetic `TEST-ORDER`/`missing` fixtures. Replaced
   them with canonical synthetic/nonexistent IDs; all original financial assertions remain.
5. Raw cosine can be negative. Clamp the displayed nonnegative relevance score while
   preserving cosine ranking and conservative evidence gating.
6. Repeated explanatory citation links made source selectors ambiguous. Keep one inline
   citation for the decision and refer back to it in the supersession explanation.
7. Build/source versus installed-package paths could disagree. Explicit relative embedding
   paths now align the Render build and runtime; startup never downloads model files.

## Remaining release gates

Final round results, explicit approval for production migration 0004/index synchronization,
actual deployed commit verification, upgraded hosted memory/startup/readiness/logs and
read-only production Vector/Hybrid/CORS smoke checks remain outstanding. No complete
upgrade or production success is claimed yet. No production financial tests are planned.

---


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

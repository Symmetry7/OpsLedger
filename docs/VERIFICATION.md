# Final integration evidence ? 2027-01-02

## Actual isolated Vercel Preview ? 2027-01-02

Preview: https://opsledger-73x0iewi1-symmetry7s-projects.vercel.app
Exact application revision: `568c59eb8faac149adb6594a80cdbb02769b67de`.
It is Vercel-auth protected; tests use the existing automation bypass only for this
exact Preview origin. Protection was not disabled; the production alias is unchanged.

| Hosted check | Actual result |
| --- | --- |
| React + FastAPI Services | Ready; Python 3.12, Singapore runtime logs, no paid settings. Native dependency optimization solved packaging. |
| API routes / health / revision | JSON, exact Preview revision, database OK, private responses no-store, unknown API route JSON 404. |
| Retrieval | Both real pgvector modes returned cited evidence, Hybrid default, 33 embeddings unchanged. |
| Conversation | Frontend automatic order selection, ORD0004 normalization, status then return quote and fee follow-up. Zero model calls in this path. |
| Financial browser | One approval POST, one execution POST, INR 237.49 receipt, same receipt after reload and expanded Ledger. |
| Duplicate execution | Two parallel same-key replay POSTs returned the original refund; independent Neon read: one committed payment, one refund, one attempt. |
| Security | Missing authorization rejected, cross-account order unavailable, injection refused, separate human header required for Chaos changes. |
| Responsive | Real captures at 1920x1080, 1440x900, 1366x768 and 390x844, no horizontal overflow. Bounding rectangles give 28px desktop / 20px mobile. |
| Introduction | Exact privacy iframe and fallback, CSP, first visit/returning visitor, close unmount passed. Mobile player actually reached currentTime 0.02, paused false, readyState 4. The initial large-button locator timed out; clicking the player and its playback API verified real playback. |
| Genuine provider | A context-incomplete policy request made 3 actual Gemini calls and safely asked for an order, 6,039 tokens, configured-price estimate $0.00165475; not a successful contextual RAG answer. Hosted follow-up with verified order remains pending. |
| Chaos | First hosted timeout attempt stopped before payment because the test's page route omitted Preview authentication on route.fetch. Approved synthetic proposal remains untouched until expiry. No success claimed. |

The original API harness also omitted the frontend's explicit authorized support-order
selection endpoint. Raw unscoped chat could not access the order, as intended. After
following the actual frontend protocol, the conversation checks passed. This was a
harness correction, not a change to authorization. Initial transcripts are retained.

Three actual deployment failures and narrow repairs are recorded in DEPLOYMENT.md:
legacy root requirements parsing, 382.55 MB custom-install bundle versus observed
225 MB gate, and exact Python patch incompatible with managed runtime installation.
No application dependency version changed: all 74 Linux runtime pins are equivalent.
The prior Ready build that failed invocation is not counted as hosted success.

A server-only resource sample is being added to readiness logs to measure actual
hosted process peak RSS; it contains only an event, PID and integer byte count.
Targeted deployment tests: **13 passed / 1 remote skip**, 4.16s. The earlier full 734-test
run remains its recorded source checkpoint; unchanged financial tests are not rerun
for this diagnostic. Actual hosted peak/concurrency and cross-deployment receipt
recovery remain pending, as does the fresh Chaos test after approval expiry.

![Actual hosted desktop](screenshots/final-integration/hosted-home-1920x1080.png)

| Hosted mobile introduction playing | Hosted mobile receipt |
| --- | --- |
| ![Actual video frame](screenshots/final-integration/hosted-welcome-mobile.png) | ![Actual persisted Ledger](screenshots/final-integration/hosted-ledger-mobile.png) |


## Scope and release boundary

Candidate branch `release/final-vercel` in the existing `tmp/vercel-prep-worktree`
contains Parts 1?4 and the preserved Vercel preparation. Part 4 is exactly
`fbd367a75652bef1af70c9efbd7422a3de099936`, merged as `b0a6db7`.
The original worktree's uncommitted documentation and private assets are untouched.
`7bae5a7`, `e92d3cb` and `be9dda4` remain preserved refs. No guided tour is present.
The orb source and original renderer/styles have no diff against Part 2.

The owner authorized only a release-branch push and isolated Vercel Preview after
local checks. No production migration, production write, main push, paid resource,
Render change or promotion has occurred. Current public frontend still targets the
old Render backend. Its metadata exposes an obsolete retrieval mode; that is a
hosted revision mismatch, not the candidate's executable retrieval architecture.
Current browser tab access was unavailable; public origin/API mapping was checked
from public HTTP responses and the deployed bundle, not a claimed tab inspection.

## Three verification rounds

| Round | Actual execution | Result and boundary |
| --- | --- | --- |
| Functional | Integrated baseline backend, original evaluation dataset and real local Chromium | Initial backend 727 passed / 2 remote skips. Original 15 cases passed, three per group. Browser failures exposed API HTML handling and a wrong test-reset port. |
| Reliability/adversarial | Complete hardening regression, isolated Neon safety cases, Vercel-sized connection pool, disconnect and process restart | Backend 733 passed / 2 remote skips. Two PostgreSQL concurrent-execution/proposal tests passed with pool 2 + 2 overflow. Terminating only our marked idle test connection recovered through pool pre-ping, zero row writes. Real PostgreSQL batch: **105 passed, zero skips**, 2981.93s (49m 41s), covering retrieval, deployment, conversation, approval and execution cases as collected before the final additive query-contract test. |
| Combined release | Part 4, latest query normalization, full backend, full browser, static/build and genuine PostgreSQL browser | Backend **734 passed / 2 skipped**, 277.06s, warnings as errors. Browser **116 passed / 1 PostgreSQL skip**, 4.4m. Separate PostgreSQL browser **1 passed**, 3.2m, cleaned both temporary schemas. Hosted Vercel verification remains pending. |

The two final backend skips require a real PostgreSQL connection/model; the broad
local run deliberately has neither. They must not be counted as PostgreSQL passes.
The browser's PostgreSQL case passed separately against actual isolated Neon, real
ONNX/pgvector and a scripted provider. It checks two independent reviewers, a
single confirmation/payment, same-key replay, independent payment/refund/receipt
reads, ledger fetch failure recovery and an actual API process restart. It is not
a genuine Gemini financial-quality evaluation or proof of hosted function recycling.

Commands used (Python resolved to the existing shared 3.12 virtual environment,
`PYTHONPATH` explicitly set to this candidate's backend):

```powershell
python -m pytest backend/tests -q -W error
python -m app.evals.runner --mode mock --output tmp/final-source-mandatory.json
npm.cmd run typecheck
npm.cmd run build
npm.cmd run test:e2e --workspace frontend
python backend/scripts/run_postgres_browser.py
python backend/scripts/vercel_build.py --model-only
python -m ruff check backend
python -m ruff format --check backend
```

Create output directories first. Real PostgreSQL invocations load only the existing
ignored test environment and create/drop their own randomly named schemas. The
original mandatory dataset SHA256 is
`84a88632ee9921536f1637f137577b7808669e37f7c408261b488d69e7e9de8c`.
All **15/15** deterministic evaluations passed with **60 scripted provider calls**.
The [additional regression inventory](evidence/final-integration/final-additional-regression-inventory.json)
contains **43 distinct new backend function IDs** against original main. Parameter
expansions and the original 15 are excluded from that count.

## Failures, precise repairs and reruns

1. `test_private_and_health_responses_are_never_cached` initially failed four
   cases: expected `no-store`, received `None`. `backend/app/main.py` now applies
   browser/CDN/Vercel-CDN no-store headers to API/health responses and a sanitized
   revision header. Focused and complete backend reruns pass.
2. `deployment.spec.ts` initially accepted an HTML API response; expected an
   unexpected-response error. `frontend/src/api.ts` now rejects non-JSON/invalid
   responses as typed gateway errors (502 for an HTML 200), retaining safe cold-start
   read retries. It also rejects a known mismatched revision. The full 116-case
   combined browser run passes; mutations are not blindly retried.
3. A genuine live Hinglish return question reached `approval_required` instead of
   the expected read-only `answered` quote. `backend/app/agent/support.py` recognizes
   `kya main` / `kar sakta` / `kar sakti` in the bounded eligibility path. Two new
   parameterized regressions verify the INR 237.49 quote with zero model calls,
   proposals or refund mutations. The original live failure remains 2/3 below;
   a deterministic rerun does not retroactively turn it into a live success.
4. A cross-port browser run had seven failures because test reset still targeted
   port 8010 while the API was on 8151. Playwright now exports its actual API origin
   to test workers. A later HTML-status bug and one HMR interruption were repaired;
   the frozen complete combined run passes without retries.
5. The first combined PostgreSQL browser run timed out waiting for the welcome
   dialog in a supposedly fresh reviewer. `browser.newPage()` inherited the global
   dismissed-video storage state. `financial-review.spec.ts` explicitly creates an
   empty storage context and closes the first-visit video before chatting. The
   corrected genuine PostgreSQL/process-restart journey passed in 3.2m.

These are engineering evidence, not the candidate's personal AntBox post-mortem.
The candidate must write that reflection personally.

## Actual database and retrieval evidence

Read-only production inventory found Alembic **0003**, no vector extension and no
policy embedding table. Test Neon has vector **0.8.7**. The prepared isolated Preview
schema in the existing `*_test` database has **0005**, **40 synthetic orders** and
**33 policy vectors**. Pooled TLS access was independently checked against that exact
schema. Production was never migrated, indexed, reset or seeded.

The existing 11 dated authoritative JSON documents contain 33 stable sections,
including conflicting policies and scoped dated addenda. The pinned MiniLM revision
is `d13954661f83248295ba75c1ed411eef3b7b936e`, verified output **384**. Vector norms
range 0.9999999949?1.0000000856. Metadata/content hashes/model revision were checked.
The first isolated sync filled 33 missing rows; a repeat indexed zero. No existing
production vectors were assumed or blanket reindexed. Native PostgreSQL exact cosine
and FTS lists fuse with **RRF k=60, candidate limit 50 per list**, stable citation
deduplication and deterministic ties. Hybrid is default; Vector stays independently
selectable. Missing infrastructure gives an explicit error/degraded state.

| Same 46 authored queries, two repeats per mode | Vector | Hybrid |
| --- | ---: | ---: |
| Passed case expectations | 43/46 | 46/46 |
| Recall@3 (37 relevant cases) | 91.89% | 100% |
| MRR@3 | 0.9009 | 0.9730 |
| Unsupported abstention (9 cases) | 100% | 100% |
| Citation referential integrity | 100% | 100% |
| Unsupported answers / dangling citations | 0 | 0 |
| p50 retrieval, ms | 629.48 | 705.64 |
| p95 retrieval, ms | 905.46 | 875.44 |
| Query embedding p50, ms | 5.99 | 6.16 |
| First query per case p50, ms | 631.71 | 712.48 |

The set covers exact rules, semantic paraphrases, typos, Hindi/Hinglish, six date/
purchase boundaries, conflicts/addenda and unsupported topics. **It informed the
fixes and is not held out.** Three Vector threshold/ranking misses remain. Citation
integrity measures references, not unrestricted answer quality. Deterministic policy
resolution owns authority, tier, region, dates and verified defects regardless of
retrieval rank. Synonyms improve query vocabulary only; reported faulty goods do not
establish a verified defect. Unsupported words such as tax remain in the query.
[Original 40-case report](evidence/final-integration/final-retrieval-benchmark.json),
[46-case pre-fix report](evidence/final-integration/final-retrieval-boundary-benchmark.json)
and [final ranked evidence](evidence/final-integration/final-retrieval-synonym-benchmark.json)
are retained separately. Measured benchmark peak RSS: 273,260,544 bytes; model assets:
91,333,544 bytes. PostHog stays disabled.

## Genuine model usage and resource boundaries

The bounded selected live run allowed three prompts, at most nine requests and a
250k conservative token reservation. It made **5 genuine Gemini calls**, consumed
**9,553 input + 246 output = 9,799 tokens**, and met **2/3 expected states**. The
configured-price estimate is **$0.00275725** on 2027-01-02, not provider billing or
independently verified current pricing. The full live 15-case quality gate remains
open. Deterministic and scripted results above must not stand in for that gate.

Hashlocked Linux runtime dependencies plus prepared model total 379,470,269 bytes
before app/adapter overhead. Linux-local startup probes took 6.95?7.54s and about
300 MiB peak RSS. The model-only build verified 384 dimensions and zero DB operations.
These are not an emitted Vercel bundle or hosted memory/cold-start measurements.
Native Windows `vercel build` fails EPERM at CLI cache symlink creation; cloud Preview
must still prove Services support, actual function size, dependency installation,
model assets, routing and runtime reliability within Hobby limits. No paid settings
or new external service were enabled.

## Actual local screenshots and remaining release gates

![Combined desktop homepage](screenshots/final-integration/home-1920x1080.png)

| First visit | Mobile homepage | Mobile persistent receipt |
| --- | --- | --- |
| ![Video introduction](screenshots/final-integration/welcome.png) | ![Mobile](screenshots/final-integration/home-390x844.png) | ![Ledger](screenshots/final-integration/ledger-mobile.png) |

These are actual local Chromium captures, not hosted screenshots or concept video
frames. Part 4's baseline pixel comparison is preserved below as its own measured
scope. The combined suite covers 1920?1080, 1440?900, 1366?768 and 390?844 plus
360?800 and 768?1024, first visit, keyboard/reduced motion, approval and receipts.
The exact privacy YouTube embed, first-visit persistence, Help reopening, closing/
unmount and fallback passed locally. CSP permits only that iframe origin. Actual
YouTube playback and mobile controls must still be verified on the hosted Preview.

Remaining gates: safe outgoing-history audit;
branch-scoped isolated Preview environment; actual combined hosted revision, routing,
retrieval, financial journey, memory/cold starts and video playback. The shared finite
synthetic catalog supports independent reviewers and returning receipts; unlimited
fresh per-reviewer financial sandboxes are not implemented or claimed. Production
needs separately approved additive 0004?0005 and only missing/outdated indexing,
a schema-compatible rollback artifact and explicit final authorization. Render is
untouched, but its old 0003 readiness is not automatically compatible after migration.

---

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


# Vercel preparation verification - production held

Independent branch `prep/vercel-runtime` starts at preserved `7bae5a7`. The
compatibility commit `e92d3cb` is preserved. Codex 2 Part 2 has not been integrated.
No source push, production migration, deployment, Render modification or paid
resource activation was performed. Previous integrated results below are historical;
they are not a claim that the Vercel candidate passed final release regression.

| Preparation check | Actual result | Scope and limit |
| --- | --- | --- |
| Deployment guards, existing deployment/config tests and API routing | **30 passed, 1 skipped in 3.27s** | Local SQLite/ASGI; rejects unsafe Vercel database configuration; retains authorization/JSON API errors. PostgreSQL case run separately. |
| Real isolated PostgreSQL/ONNX inventory | **1 passed in 27.95s** | 33 real vectors verified, repeat synchronization indexed zero rows; disposable isolated schema. |
| Explicit artifact and React build | Passed; Vite **443ms** | Pinned 384-dimensional model prepared, same-origin React assets built; zero database operations. |
| Linux dependency/model size | **379,470,269 bytes** | Dependencies 288,136,725 plus model 91,333,544; excludes application/adapter overhead, not an emitted Vercel function. |
| Fresh Linux application/model probes | **7.54s / 6.95s**, peak **315,002,880 / 314,773,504 bytes RSS** | WSL Linux-native temporary filesystem, Python 3.12, offline model; warm embeddings ~4-6ms. Not hosted cold-start/concurrency measurements. |
| Vercel config schema | Passed | Direct instance validation against official schema; emitted routing still requires Preview verification. |
| Native Vercel build | **Blocked** | Windows CLI cache symlink creation failed with EPERM before Python packaging. No successful native build or hosted Preview claimed. |
| Read-only existing database audit | **Missing table** in production and test-public | No `policy_embeddings` table; earlier 33-vector results were isolated schema tests. No production vectors or migration claimed. |

[Machine-readable preparation evidence](evidence/vercel-preparation.json) and
[deployment procedure/remaining gates](DEPLOYMENT.md) record the boundaries. Full
backend, PostgreSQL financial workflows, browser regression and hosted Vercel Preview
remain required after Part 2 integration. Hosted bundle size, read-only filesystem,
API/CDN routing, real memory, cold starts and both retrieval modes remain unverified.

---

# Integrated release verification — 2027-01-02

Integrated locally on `release/intelligence-pgvector` from this session's `16a9b06`
and Part 1 `8868892ed82d5dbd0e4852ba8bf494ef73ccacc1` (its dependency snapshot is
`adc9226`). The original worktree and its uncommitted documentation/untracked assets
remain intact. Migration 0005 is the supplied revision, with parent 0004; it was not
recreated. Conflicts preserve the supplied conversation/API/frontend implementation,
both documentation records, product assets/screenshots and isolated test configuration.
The test configuration accepts both sessions' port names and an explicit shared Python
executable. No push, deployment or production migration has been performed.

| Combined check | Actual result | Boundary |
| --- | --- | --- |
| Full backend | **716 passed, 1 skipped in 251.65s** | SQLite, warnings as errors; the explicit skip requires PostgreSQL. |
| Full browser | **101/101 passed in 3.2m** | Chrome, scripted backend, separate ports 8131/5181, disposable SQLite; no production financial mutations. |
| Mandatory AntBox evaluation | **15/15 passed**, 60 scripted calls | Original dataset hash unchanged; [full integrated evidence](evidence/integrated-mandatory-eval.json). |
| Final affected regression | **23/23 passed in 26.30s** | Support and order-status tests after the final response-copy correction. |
| Genuine pgvector | **1 passed in 34.81s** | Real pinned ONNX, exact cosine/native FTS, incremental index lifecycle and citation integrity on isolated Neon schema. |
| PostgreSQL authorization/migration/concurrency | **12/12 passed in 507.82s** | All six support cases, schema/model comparison, downgrade/upgrade, history preservation, concurrent approval/execution/proposal creation and duplicate-key prevention on isolated Neon schemas. |
| Static checks | Passed | TypeScript/Vite build (523ms Vite), Ruff lint, 124 Python files formatted and Prettier with native line endings. |
| Rollback readiness compatibility | **46 passed in 21.59s** | `e92d3cb` on `release/compat-0004` accepts revisions 0003, 0004 and 0005; no deployment. |

Browser cases include first-contact scope selection, malformed/wrapped/Unicode IDs,
multi-turn pending intent, refund timeline with unknown bank-credit date, account
boundaries, stale refresh handling, inspection/approval/receipt, duplicate-click
prevention, response-loss reconciliation and all four requested Ledger sizes. Orb,
shared components and reference styles remain unchanged from `16a9b06`.

## Integrated bounded live-provider check

Budget: three requests, nine model calls, 250,000 conservative reserved tokens. Actual:
**3/3 expected states**, **five genuine Gemini calls**, **9,553 input + 227 output =
9,780 reported tokens**, **$0.00272875 estimated cost** from configured prices;
actual billing is unavailable. The typo/ambiguity request took 3402.902ms, Hinglish
return request 3274.917ms, and follow-up explanation 165.346ms with **zero** model
calls. Provider source and usage are recorded in
[integrated live evidence](evidence/integrated-live-gemini.json). This is disposable
local data with real inference, not hosted verification or the full mandatory live
suite. The fallback can prepare a human-review proposal for an eligibility request;
deterministic eligibility explanations themselves remain read-only. Neither executes
without the separate bound human approval.

The initial launcher stopped before provider calls because its imported CORS environment
value failed JSON parsing. A worktree-only launcher then loaded only inference config,
with a disposable SQLite URL and empty local CORS. No credential, shared `.env` or
production configuration was changed. An initial long-running silent PostgreSQL batch
was interrupted rather than counted as passed; the verbose individual pgvector rerun
and remaining targeted safety run are reported separately. A diagnostic elapsed-time
stack dump is not itself a failed assertion; slow remote cases are recorded honestly.

The older branch-specific measurements and Part 1 author's verification follow unchanged
in scope below; their pass counts are checkpoints, not substitute combined results.

## Acceptance status and remaining boundaries

| Requirement | Verified status |
| --- | --- |
| Canonical IDs, ambiguous/adversarial forms, product typos and follow-ups | Implemented and covered by Python/shared browser contracts and integrated conversation tests. |
| English/Hindi/Hinglish and grounded explanations | Deterministic representative journeys pass; selected real fallback requests pass. Arbitrary phrasing still relies on the bounded model and is not guaranteed. |
| Neon vector storage and independent Vector/Hybrid search | Genuine isolated PostgreSQL/ONNX test passes; production extension/ingestion remains approval-gated. Hybrid is the candidate default; production still runs the old release. |
| Remove active BM25 | Removed from application; historical ranking fixtures/reports remain explicitly offline/historical. |
| Citations and financial safeguards | Integrated SQLite/browser suites pass, with genuine PostgreSQL retrieval integrity; targeted PostgreSQL financial checks reported above separately. |
| Ledger photography/polish, PostHog UI cleanup, preserved homepage/orb | Implemented; all four required viewports pass, actual screenshots inspected. External telemetry remains disabled. |
| Original 15 cases and at least 40 additions | Preserved; 97 new focused cases at the independent checkpoint, plus Part 1 additions. Integrated mandatory evaluation passes 15/15. |
| Three verification rounds | Functional/adversarial checkpoints and fresh integrated final regression recorded; the historical rounds were not all rerun on production. |
| Actual hosted memory, migrations, startup, health, CORS and both retrieval modes | **Pending authorization and deployment.** Windows memory measurements do not prove Linux/Render fit. Existing free hosting/URLs are preserved. |
| Broad live-model quality and held-out retrieval evaluation | **Limited.** Three selected live cases and the authored 40-query benchmark are not exhaustive or held-out quality proof. Hybrid retains two documented misses. |

Read-only Render inspection after integration still shows live deploy
`dep-dcrbc7d9el5s73fphmpg`, commit `3c1a91f`. No hosted upgrade success is claimed.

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

## Parallel development and ownership

Read-only Git inspection confirmed a shared base `3c1a91f`. This session's independent
changes are isolated on `release/intelligence-pgvector` in `tmp/upgrade-release-worktree`.
At the initial isolation checkpoint the original workspace remained intact, including
the other session's uncommitted authorization/support changes and migration 0005.
No stash, reset, overwrite or migration 0005 recreation was performed. That checkpoint
contained revisions 0001–0004; the integrated candidate now includes the supplied 0005.
`release/compat-0004` separately contains the small readiness compatibility commit
`4caeac8` (45 tests passed). All isolation reruns explicitly import this worktree's
backend using `PYTHONPATH`; they do not import the concurrently edited source tree.

The owner designated this session as final integrator/deployer and subsequently supplied
the completed Part 1 commit. Combined results are above. Explicit authorization to push,
deploy and migrate production remains required. Compatibility readiness now includes
0005 in `e92d3cb`; the older 0004-only checkpoint is retained as history.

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
| 3. Candidate regression | **704 passed, 1 skipped in 248.96s** in the isolated worktree | Full SQLite suite; the one explicit skip requires PostgreSQL and is run separately below. This verifies this branch, not the pending integration with the other session. |

The new focused backend modules collect **97 regression cases** (input understanding,
conversation follow-ups, embedding lifecycle and retrieval contracts), exceeding the
40-case addition requirement without removing existing tests. Isolated browser result:
**61/61 passed in 1.9m**, including all four requested Ledger viewports and original
homepage/orb, financial approval, recovery and accessibility checks. This is an explicit
offline-provider HTTP/browser run, not live Gemini or hosted production evidence.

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

Actual integration: **1 passed in 36.07s** in the isolated worktree. It verifies additive migration 0004, actual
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
two-mode retrieval selection and removed PostHog UI are covered. Homepage/orb regression
remains in the original suite. Actual captures are stored in
[desktop](screenshots/upgrade-ledger-desktop.png) and
[mobile](screenshots/upgrade-ledger-mobile.png).

Isolated production build/types passed (455ms Vite), Ruff lint passed and 121 Python
files passed formatting. Render's official Blueprint JSON schema validation passed.
The Windows worktree checkout used CRLF; default Prettier reported line-ending-only
differences, including unchanged homepage/orb files. Checking with `--end-of-line auto`
passed without rewriting those files or changing their design.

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
8. Concurrent sessions could share the browser harness's default ports and reset its
   disposable database. Initial isolated reruns returned 58/61 and 60/61, with intermittent
   approval/mobile/timeout failures; all three affected tests passed alone. Test-only
   backend/frontend ports and Python executable are now configurable. A fresh complete
   run on dedicated **8117/5177** passed 61/61. Shared-port interference is a plausible
   contributor, not a proven root cause of every failure; the failures remain recorded.
   No financial assertions, retries or approval safeguards were weakened. Future parallel
   sessions must use distinct worktrees, ports and disposable databases.

### Reproducing this worktree's browser check

```powershell
$env:PYTHONPATH=(Resolve-Path backend).Path
$env:OPSLEDGER_TEST_PYTHON=(Resolve-Path ../../.venv/Scripts/python.exe).Path
$env:OPSLEDGER_TEST_BACKEND_PORT='8117'
$env:OPSLEDGER_TEST_FRONTEND_PORT='5177'
npm.cmd run test:e2e --workspace frontend
```

Choose unused ports for each concurrent session. The standard Playwright configuration
passes these settings to its disposable backend and Vite server. The successful run
above used the same dedicated ports with explicitly started servers and an ignored
worktree-only Playwright config; browser traces/HAR remain disabled to protect capabilities.
Known configured credential scanning and a high-confidence credential-pattern check
found no credentials in the proposed files; documented/synthetic DSNs were reviewed
as placeholders. README local assets resolve, including actual desktop/mobile captures.

## Remaining release gates

Explicit approval for publication/deployment/production migrations/index synchronization,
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

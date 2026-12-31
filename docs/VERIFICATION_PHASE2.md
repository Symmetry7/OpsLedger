# Phase 2 verification evidence

Actual runs on 30 December 2026, Windows PowerShell, Python 3.12.12, Node 22.23.4 and
npm 10.9.9. No model, retrieval-accuracy benchmark or assignment agent-eval pass rate is
claimed. This phase's tests are deterministic foundation/retrieval checks.

## Baseline and compatibility

Before implementation, the original suite passed:

```text
66 passed in 17.30s
```

Initial attempts using the previous run's pytest cache/temp locations encountered Windows
ownership errors. A fresh absolute cache path and temporary base resolved that environment
problem. A relative cache override also hit pytest's path-containment validation, so the
recorded successful commands use absolute paths. No test or application logic was changed
to work around these filesystem issues.

All original 66 cases remain. One assertion in `test_api_exposes_no_mutation_routes` was
extended to allow **exactly** `POST /api/policies/search`, since it is the requested read-only
query endpoint. It still requires GET for every other route and checks that refund POST
returns 405. The original database models, migrations, seed data and frontend were unchanged.

## Final automated test run

Command from the repository root:

```powershell
.venv/Scripts/python.exe -m pytest backend/tests -q -W error -o cache_dir=C:/Users/KIIT/OneDrive/Documents/OpsLedger/tmp/phase2-cache --basetemp=C:/Users/KIIT/OneDrive/Documents/OpsLedger/tmp/phase2-final-tests
```

Actual result:

```text
183 passed in 18.08s
```

This is 66 existing cases plus 117 new cases. No warnings or skips occurred; warnings
were treated as errors. On a fresh checkout, the normal README command does not need
the ownership-related cache overrides above. Temporary/cache paths should be writable
for the current account.

New coverage includes required metadata, malformed dates and IDs, duplicate JSON keys,
duplicate sections/citations, filename/source identity, immutable source models, typed rule
values, invalid scope intervals, dangling/wrong-key/non-older supersession targets, fee and
window conflicts, effective-date and purchase/day boundaries, scoped partial replacement,
missing facts, equal-authority escalation, a hand-computed BM25 score, normalization,
deterministic equal-score ties, relevant citations, abstention, incidental prose rejection,
document-filter/top-k bypass prevention, all 40 fixture contexts and all eight historical
refund amounts. API checks cover strict request errors, response metadata, OpenAPI,
CORS POST preflight and policy operation without any operational database session.

## Lint, format, frontend and dependencies

```text
> .venv/Scripts/python.exe -m ruff check backend --no-cache
All checks passed!

> .venv/Scripts/python.exe -m ruff format --check backend --no-cache
24 files already formatted

> npm.cmd run typecheck
> opsledger@0.1.0 typecheck
> npm run typecheck --workspace frontend
> @opsledger/frontend@0.1.0 typecheck
> tsc -b
```

All commands exited 0. The frontend production build output was:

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

✓ built in 211ms
```

Dependency consistency and advisory checks:

```text
> uv pip check --python .venv/Scripts/python.exe
Checked 34 packages in 5ms
All installed packages are compatible

> npm.cmd audit
found 0 vulnerabilities
```

No dependency pins or lockfiles changed. BM25 uses the standard library; policy validation
and API types use existing Pydantic. An npm advisory check is not a security certification;
no Python vulnerability audit or penetration test was performed.

## Packaging and live HTTP smoke check

Built the actual backend wheel with the pinned build dependency:

```text
> uv build backend --wheel --out-dir tmp/phase2-wheel --quiet
[exit 0]
Wheel verified: opsledger_backend-0.1.0-py3-none-any.whl; 10 packaged policy documents.
```

The verification inspected the wheel ZIP entries and asserted that all ten JSON documents
are included under `app/policies/documents/`. Build artifacts are ignored by Git.

A fresh temporary SQLite database was migrated and seeded, leaving the Phase 1 local
database untouched. Alembic reported:

```text
{'inserted_orders': 40, 'existing_orders': 0}
No new upgrade operations detected.
```

An independent smoke script started Uvicorn and Vite on loopback ports 8000 and 5173,
performed real GET/POST HTTP requests through the Vite proxy and stopped both servers.
It asserted health, the original 40 orders, ten policy summaries, full document detail,
the scoped 500-bps fee result/citation and an empty insufficient-evidence response.
Actual output:

```text
HTTP smoke passed: health; 40 orders; 10 policies; document detail; scoped 500-bps search; insufficient evidence, all via Vite proxy.
```

## Actual retrieval examples

The following were obtained by calling the implemented service with `as_of=2026-12-30`,
default `top_k=5` and default evidence thresholds. Scores are BM25 relevance scores, not
confidence probabilities. Results were captured after the final normalization and
incidental-match filtering changes.

| Query/context | Rank | Citation | Score |
| --- | ---: | --- | ---: |
| Enterprise restocking fee; no order facts | 1 | POL-TIER@1.0#TIER-03 | 6.731395 |
| Same query | 2 | POL-REFUND@1.0#RET-02 | 5.639197 |
| Same query | 3 | POL-ADDENDUM@1.0#ADD-01 | 5.353030 |
| restocking fee; standard US, delivered, non-defective, purchased 2026-12-15 | 1 | POL-ADDENDUM@1.0#ADD-01 | 3.719244 |
| How long do refunds take to process? | 1 | POL-PROCESS@1.0#PRO-03 | 3.339887 |
| warranty coverage period | 1 | POL-WARRANTY@1.0#WAR-01 | 9.186833 |

The Enterprise query returns `needs_context`, value `null`, and recommends clarification;
the word Enterprise in the query is not trusted account evidence. It requests the needed
region, tier, status, defect and purchase-date facts. The complete standard-US example
resolves `restocking_fee_bps=500`, cites ADD-01 and lists RET-02 as superseded. Refund
processing resolves to 5 business days and warranty coverage to 365 calendar days.

`What is the cryptocurrency refund rate?` returned:

```json
{
  "status": "insufficient_evidence",
  "reason": "unsupported_scope",
  "recommendation": "escalate",
  "ranked_citations": []
}
```

This is a compact evidence summary, not the full API response shape; the actual API uses
an empty `results` array and also returns query/as-of/coverage metadata.

## Phase 2 file changes

Created:

- `backend/app/policies/__init__.py`, `types.py`, `ingest.py`, `bm25.py`, `precedence.py`,
  `service.py`, `api.py`.
- Ten `backend/app/policies/documents/POL-*.json` source documents, inventoried in
  [POLICIES.md](POLICIES.md).
- `backend/tests/test_policies.py`, `backend/tests/test_policy_api.py`.
- `docs/POLICIES.md`, `docs/VERIFICATION_PHASE2.md`.

Modified:

- `backend/app/main.py`: instantiate and register the knowledge base/router; permit CORS POST.
- `backend/app/config.py`, `.env.example`: bounded evidence-gate configuration.
- `backend/pyproject.toml`: package JSON assets and update the package description.
- `backend/tests/test_api.py`: retain the no-mutation check while permitting search POST.
- `.gitignore`: ignore wheel build intermediates.
- `README.md`, `docs/ARCHITECTURE.md`, `docs/ASSIGNMENT_CHECKLIST.md`,
  `docs/VERIFICATION.md`: current architecture/scope/setup and links to new evidence.

The candidate's personal post-mortem was not written or changed.

## Limits and next phase

Runtime PostgreSQL integration, public deployment and browser interaction/accessibility
remain unverified. SQL migration compilation and SQLite integration remain covered by
the preserved tests. No LLM, approval workflow, refund execution, final UI or Chaos
execution was added. Lexical sufficiency is not entailment or a guarantee that every
possible unanswerable question is rejected. Client context is not authentication.

Recommended Phase 3: define strict lookup/eligibility tool contracts; derive context from
verified account/order/shipment/refund rows; inject the request clock; combine window,
status, defect, tier and regional decisions; reject already-refunded orders; calculate
integer amounts using the documented rounding rule; attach exact source citations and
test all boundaries. Keep it read-only until a separately reviewed approval/execution
workflow binds a human decision to an exact proposal and stable operation identity.

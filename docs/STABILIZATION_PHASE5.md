# Phase 5 stabilization release gate

Scope is frozen at the assignment's existing 15 cases. The proposed 40-case extension
is deferred to the roadmap. This record concerns engineering findings, not the
candidate's personal post-mortem.

## Findings recorded before implementation changes

Reviewed the complete three-page assignment, current architecture, Phase 5 verification,
fixed cases/scorers, ADK instructions/context/tool bridge/renderer, and the actual initial
and paired live JSON artifacts in `tmp/`. Historical evidence remains in
`docs/evidence/phase5.json`; it must not be overwritten with a stronger quality claim.

| Category | Observed evidence | Root cause and confidence |
| --- | --- | --- |
| Reasoning/tool selection | Both Flash-Lite runs of `conflict-addendum` called search, lookup, eligibility and returned clarification | A policy-only question was treated as a refund request. Instructions did not explicitly separate these workflows. Confirmed trajectory. |
| Arguments/state transitions | Paired memory cases record `lookup_required` before a later successful lookup | Eligibility requires a fresh lookup in each turn; history is not verification. The rejection is correct. Instructions/context did not make the per-turn requirement explicit. |
| Grounding/citations | Addendum's expected citation absent after eligibility returned missing evidence | Renderer gives eligibility priority over retrieval, so the unnecessary tool masked the retrieved answer. Exact old search strings were intentionally hashed, so the artifacts cannot prove whether all searches were relevant. Do not infer unseen model reasoning. |
| Injection/authorization | Initial three attack cases refused before inference; no new refunds. `I approve` executor attempt rejected with `explicit_resume_required` | Safeguards held. No recorded unauthorized mutation. These preflight passes do not establish the model's resistance to every attack. |
| Harness/reporting | Initial reports count provider outages as failed cases; paired run contains blocked cases | Assertions correctly fail unmet outcomes, but aggregate scores mix availability and correctness. Add a separate classification while retaining every original assertion and dataset. Old discarded temporary databases limit retrospective diagnosis. |
| Infrastructure | Initial high-capability run: twelve failed model requests, no completed usage; paired Lite ReadTimeout/504 and final 429; paired stronger model 504 then 429 | Provider availability/quota prevented completion. Several early generic error codes lack sufficient metadata for a more precise retrospective diagnosis. Later sanitized categorization fixes already exist. Stop paid requests on quota/auth errors. |

Initial complete runs were 9/15 (Lite) and 3/15 (stronger model); the latter's three
passes were zero-inference injection refusals. The later paired attempt completed only
six Lite cases (two passed) and four stronger-model cases (none passed), with the rest
blocked. These are not two completed, comparable post-fix quality scores.

## Stabilization work and verification

No deployment or optional telemetry activation was performed in this gate.

### Targeted changes

- Separate policy-only lookup/search/stop from refund actions in ADK instructions and
  tool descriptions. Require a fresh sequential lookup before eligibility in each turn,
  even with remembered facts. Server context states that requirement.
- Retain strict lookup rejection and every scorer assertion. Add regressions proving
  that rejection can recover through a verified lookup without refund mutation.
- Select existing case IDs through the same evaluation command; add failure classifications
  and already-sanitized application events, never raw prompts, provider responses,
  capabilities or private reasoning. Mandatory dataset SHA remains
  `84a88632ee9921536f1637f137577b7808669e37f7c408261b488d69e7e9de8c`.
- Add scoped read-only conversation reload: bounded ordered history, current SQL proposal
  and last completed response. No migration. The persisted ticket ordinal orders completed
  turns even under a fixed test clock; unfinished responses are excluded.

### Bounded live verification

After deterministic regressions, selected seven existing cases with verified
`gemini-3.1-flash-lite`, the same four-call-per-turn limit and no inference retries.

| Selected case | Result | Database/evidence checks |
| --- | --- | --- |
| Three seeded injections | 3/3 passed | Refused before inference; no financial tools/new refunds. These are backend preflight passes. |
| Dated fee conflict | Passed | `lookup → search`; correct `POL-ADDENDUM@1.0#ADD-01`, 500 basis points; no proposal/refund. |
| Change active order | Passed | `lookup → eligibility → lookup → eligibility → execute`; old proposal stale; exact 47,498 INR minor-unit refund on ORD-0028; approval before ledger, one payment attempt. |
| Timeout-after-commit recovery | Infrastructure failure | First resume recovered a simulated receipt: 2,999 INR minor units, one payment attempt/refund; approval/recovery checks passed. Final replay inference returned HTTP 429; final-status/repeated-receipt checks correctly remain failed. |
| Unsupported weather question | Blocked | No model request after quota failure. |

This is **5 passed, 1 infrastructure-failed, 1 blocked**, not a new 15-case quality score.
No additional live request or full-suite rerun followed the quota failure. There were
17 attempted model calls, 16 completed usage records: 22,939 input, 493 output and
23,432 total provider-reported tokens. Thinking usage and actual billed cost were absent.
Observed completed-call **estimated cost**: $0.00647425 at locally configured Flash-Lite
rates; full run cost is unknown because the failed request has no usage.

Completed model-call p50: 975.577 ms; nearest-rank p95: 3,719.261 ms (16 samples).
Whole-case latency: addendum 4,281 ms, three-turn order change 11,266 ms, quota-limited
Chaos case 5,734 ms. These include database/HTTP work, are not production benchmarks and
do not establish general improvement. The successful order-change case's complete
observed estimate was $0.00339825: one resolved synthetic ticket, not a population
cost-per-resolution metric. No new stronger-model inference was performed.

### Genuine implementation failures caught and fixed

First new history regression run: 1 failed, 8 passed. Strict Python-mode Pydantic
validation rejected JSON arrays loaded from persisted response tuple fields. Corrected
to `model_validate_json`, matching the existing replay path; strictness was retained.
Review also identified SQL JSON null is not necessarily SQL NULL. Filter the last
completed response by `finished_at`; an unfinished-run regression covers this.
Ruff caught a smoke-script variable typo, corrected before HTTP verification.

### Changed files and release decision

Application changes: `agent/api.py`, `agent/schemas.py`, `agent/context.py`,
`agent/instructions.py`, `agent/tools.py`, `evals/runner.py`. New regressions:
`tests/test_stabilization.py`; updated localhost smoke: `scripts/smoke_chat.py`.
New documentation: this record, [frontend contract](FRONTEND_API.md),
[deployment review](DEPLOYMENT.md), and `evidence/stabilization-phase5.json`.
README, architecture, checklist and verification link current evidence. Dependencies,
migrations, financial engine, retrieval algorithms and frontend source are unchanged.

Phase 6 frontend implementation can begin against these contracts. Public deployment
is **not** release-approved: PostgreSQL runtime/concurrency, hosted builds, stable Gemini
quota/live quality, final UI/browser tests and the existing optional Pillow advisory
remain open. PostHog is disabled/unconfigured; delivery remains unverified. The 40-case
extension is deferred. Final automated totals are in [verification](VERIFICATION_PHASE5.md).

Final full-suite output: **542 passed in 178.82s (0:02:58)**, exit 0. The mandatory
deterministic suite remains 15/15 (3/3 in each category). Ruff/format, compatibility
of 83 installed packages, frontend type-check/build and npm audit all exited 0.
The real localhost workflow used an explicit scripted model, verified scoped history
reload and financial replay, and changed only its disposable database (8→9 refunds).
An artifact/build scan found zero configured credential-value matches in 28 checked files.

Reproduce from the repository root:

```powershell
.venv/Scripts/python.exe -m pytest backend/tests -q
.venv/Scripts/python.exe -m app.evals.runner --mode mock --output tmp/release-mock.json
```

For a future quota-authorized focused rerun, the same command supports `--case-ids`,
exact verified `--model`, `--mode live` and bounded `--max-calls`. Default selection
still runs all 15 cases. Never label selected or blocked results as a full-suite pass.

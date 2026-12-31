# Phase 6 verification and Render preparation

Actual local results on 2026-12-31: Windows, Python 3.12.12, Node 22.23.4,
npm 10.9.9 and installed Chrome 159.0.8154.113. These are local integration results,
not a hosted deployment or a claim of improved live-model quality.

## Final checks

| Check | Actual result |
| --- | --- |
| Full backend suite, SQLite, warnings as errors | **565 passed in 182.67s (0:03:02)**; existing 542-test stabilization baseline preserved, plus 7 UI/read-model and 16 deployment-safety cases. |
| Mandatory deterministic agent evaluation | **15/15**, all five categories 3/3, no blocked cases. Explicit scripted provider; not live-model evidence. |
| Browser/real HTTP integration, fresh test backend | **11 passed (57.1s)**, no skipped/flaky/failed cases. Desktop 1440×900 and phone 390×844. |
| Frontend TypeScript + production build | Passed; Vite 8.4.6, 19 modules, build stage 691 ms. CSS 82.30 kB / 17.95 kB gzip; JS 261.55 kB / 80.73 kB gzip. Static assets/font are additional. |
| Ruff lint | All checks passed. |
| Ruff format | 100 files already formatted. |
| Frontend format | All matched source, test and Playwright configuration files passed. Preserved reference CSS intentionally excluded from reformatting. |
| Python environment compatibility | 83 installed packages compatible. |
| npm audit | 0 vulnerabilities. |
| OSV full Python lock audit | 82 locked third-party packages checked; existing Pillow 13.0.0 / GHSA-rr9w-vmjp-9cg9 remains in optional embeddings. No new finding. |
| Proposed runtime lock | 58 Linux/Python 3.12 packages, all same versions as full lock; no dev/PostHog/fastembed/ONNX/Pillow. Existing optional advisory is absent from this lock. |
| Backend wheel | Built with the declared pinned isolated build backend; all 11 policy JSON documents and the frontend evidence JSON are packaged. |
| Optional-dependency boundary | Application imported successfully with fastembed, PostHog, ONNX Runtime and Pillow deliberately blocked; this checks optional-import behavior, not a hosted Linux boot. |
| Render Blueprint | Validated locally against `https://render.com/schema/render.yaml.json`; no authenticated validation, resource creation or deployment. |
| Deployment PostgreSQL check | Exit 2, blocked because local configuration is SQLite. No authorized PostgreSQL test URL; no PostgreSQL runtime/concurrency claim. |
| CodeGraph | Synced; no circular imports found. |
| Preservation | Original design kit: 30 files checked, zero changes. Original reference stylesheet byte-identical. New 4K archive only inspected/extracted in ignored tmp; no implementation changes from it. |
| Credentials | 113 artifact/source text files scanned against configured credential values; zero matches. No values printed. |
| Root application database | Read-only check: revision 0003, 12 accounts, 40 orders, 40 shipments, 8 refunds. Browser/evaluation writes occurred only in disposable databases. |

Reproduction from repository root:

```powershell
.venv/Scripts/python.exe -m pytest backend/tests -q -W error --basetemp=tmp/phase6-final-pytest -o cache_dir=tmp/phase6-final-cache
.venv/Scripts/python.exe -m app.evals.runner --mode mock --output docs/evidence/phase6-deterministic.json
npm.cmd run test:e2e --workspace frontend
.venv/Scripts/python.exe -m ruff check backend
.venv/Scripts/python.exe -m ruff format --check backend
npm.cmd run format:check --workspace frontend
npm.cmd run typecheck
npm.cmd run build
uv pip check --python .venv/Scripts/python.exe
npm.cmd audit
uv build backend --wheel --python .venv/Scripts/python.exe --out-dir tmp/phase6-wheel
.venv/Scripts/python.exe backend/scripts/render_start.py --check-database
```

Use a fresh basetemp/cache directory for another Windows test invocation. The final
database check deliberately fails until an authorized PostgreSQL URL is configured.
The deterministic evaluation used the unchanged fixed 15-case dataset SHA256
`84a88632ee9921536f1637f137577b7808669e37f7c408261b488d69e7e9de8c`.
Its 60 scripted model-callback attempts are not 60 external inference requests.
**No new live Gemini calls or external inference costs occurred in this pass.**

## Browser coverage and actual side effects

The test runner starts a disposable migrated/seeded SQLite backend with a clearly
labeled scripted provider on 8010, plus Vite on 5174. Production application routes,
strict tools, approval capabilities, SQL execution and reconciliation are real. The
test-only reset route is defined only in the separate test server, not the FastAPI
application deployed on Render. No live key is needed. Browser traces and HAR capture
are disabled so capability headers do not enter artifacts.

The eleven tests cover current desktop/mobile composition, exact citation expansion and
search/abstention, multi-turn order clarification, required inspection and Cancel focus,
same-turn double clicks (one approval and one INR 237.49 refund), receipt restore after
reload, a response lost **after the server committed** (one payment, recovered by read),
pending-proposal rejection on ticket change, mobile modal keyboard containment/Escape,
both deterministic Chaos fixtures (one EUR 74.99 / INR 29.99 receipt respectively),
injection-note refusal without a financial write, order filters/read-only eligibility,
dated analytics/disabled PostHog, and synthetic quota failure without automatic retries.

These synthetic amounts come from explicit test expectations and persisted SQL records.
They do not assert that an unrun live provider produced the same trajectory. Each test
resets its isolated database. The fresh final run used the current backend modules.

## Genuine failures and corrective changes

1. An initial browser assertion matched two valid agent/financial timelines and failed
   Playwright strict selection. The assertion now checks the financial timeline for
   `approval.approved`; its content expectation was preserved.
2. The new mobile keyboard test found Chrome's focus moving to the document after the
   final enabled modal button when confirmation was disabled. Explicit Tab/Shift+Tab
   wrapping over visible enabled controls fixes containment. Initial focus remains
   Cancel; Escape and backend inspection/approval requirements are unchanged. No
   appearance change was made for this fix.
3. A wheel check with `--no-build-isolation` failed because the developer venv does not
   contain setuptools. The normal isolated build succeeded using the already declared
   `setuptools==84.2.1`. No application dependency upgrade or extra framework was needed.
4. Render's installed/enabled plugin does not expose MCP tools in this thread. This is
   recorded as blocked, not an authentication success or a reason to replace OAuth.
5. The Render startup/database checker correctly refuses local SQLite. No guessed URL,
   fabricated successful connection or automatic data mutation was substituted.

Earlier implementation-only issues corrected during the initial frontend pass included
mobile sample wrapping, a CSS height expression, guarded money-format metadata and
clearing completed-tool progress. The later 4K design matching request was canceled
before any of its proposed UI changes were applied.

## Screenshots

Screenshots show actual browser-rendered synthetic integration states. They are not the
owner's 4K reference screens or evidence of live inference.

- [Workspace desktop](screenshots/phase6/workspace-desktop.png), [phone](screenshots/phase6/workspace-mobile.png)
- [Inline source](screenshots/phase6/workspace-citation.png), [Policy Explorer](screenshots/phase6/policy-explorer-desktop.png)
- [Approval desktop](screenshots/phase6/approval-desktop.png), [phone](screenshots/phase6/approval-mobile.png)
- [Persisted refund](screenshots/phase6/refund-completed-desktop.png), [refund ledger](screenshots/phase6/refund-ledger-desktop.png)
- [Execution traces](screenshots/phase6/execution-traces-desktop.png)
- [503 recovery](screenshots/phase6/chaos-503-desktop.png), [timeout reconciliation](screenshots/phase6/chaos-timeout-desktop.png)
- [Injection refusal](screenshots/phase6/injection-refusal-desktop.png)
- [Orders phone](screenshots/phase6/orders-mobile.png), [analytics phone](screenshots/phase6/analytics-mobile.png)

## Remaining limitations

Render OAuth usability, workspace/service configuration and plugin-managed skill loading
are unverified because the tools are absent. PostgreSQL concurrency/TLS, a hosted Linux
build and real free-tier memory/cold-start performance remain open. Git currently has
no commit or remote; publication and deployment were not performed. Exact domains,
server secrets and an approved deployment plan are still required.

Existing live evaluation evidence remains unchanged: initial 9/15 and 3/15 model runs,
and selected stabilization 5/7 (one infrastructure failure, one blocked) before quota.
Mock/browser passes do not close that live gate. PostHog stays disabled with delivery
unverified. The optional full environment's Pillow advisory still needs a compatible
patch before enabling that dependency surface publicly.

The UI handles the current 40-order synthetic dataset and bounded current-ticket trace;
it is not a production-scale tenant console. No real card/destination details exist in
the backend and none were invented. Full WCAG/device/load certification was not run.
The newer design archive remains unapplied following the owner's explicit cancellation.
No 40-case evaluation extension or personal candidate post-mortem was generated.

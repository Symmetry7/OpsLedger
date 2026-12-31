# Homepage orb and reference styling

Verified 31 December 2026. Scope: homepage presentation and its browser coverage.
The owner's screenshot and [Cheese AI reference](https://ai.cheesedesign.kr/en)
guided the appearance; the shader is original implementation code.

## Changes

- Replaced the thin 2D line loops with a dark sphere, two broad translucent blue
  ribbons, directional rim light and slow rotation, using a small WebGL shader.
- Kept one drawing buffer, resizing only when dimensions change. One GPU draw per
  frame replaces the old per-frame canvas resize and roughly 500 shadowed strokes.
  Rendering uses a 1.5–2 device scale for smooth edges without uncapped high-DPI cost.
- Stops the continuous loop for reduced motion, hidden tabs and expanded chat.
  A matching static SVG remains usable without WebGL or after context loss.
- Matched the screenshot's grouped dark shortcut capsule and separated desktop hint.
  Preset actions, labels, touch targets and mobile wrapping remain functional.
- Retained normal-flow heading/input spacing: 28px desktop, 20px mobile. Orb size
  scales with the viewport up to 400px; existing mobile/short-height sizes remain.

No backend source, financial calculation, authorization, policy, approval, migration,
API client, dependency lock, captured reference stylesheet or background asset changed.
The existing startup-recovery changes in `3b21618` were preserved.

## Verification

- Full browser suite: **31 passed in 77.06 seconds**, zero skipped/flaky tests.
- After the final drawing-resolution adjustment: **13 affected hero/orb checks
  passed in 19.2 seconds**; production build passed again.
- TypeScript, Vite production build, Prettier and `git diff --check` passed.
- Five new checks cover animation/buffer sizing, reduced motion and preference
  changes, visibility pausing, unavailable WebGL and lost graphics context.
- Existing checks passed for chat reload, manual-scroll interruption, startup
  recovery, citations, approval cancellation, exact money, duplicate prevention,
  lost-response reconciliation, account/session scope, both Chaos scenarios and
  injection refusal. All financial actions used the disposable scripted-provider
  test backend, not production or a real payment service.

| Viewport | Heading/input gap | Orb diameter | Horizontal overflow |
| --- | --- | --- | --- |
| 2048×1152 | 28px | 391.67px | None |
| 1920×1080 | 28px | 367.19px | None |
| 1440×900 | 28px | 306px | None |
| 1366×768 | 28px | 261.11px | None |
| 390×844 | 20px | 145px | None |

Measurements use `getBoundingClientRect()`. Existing short-viewport and
125%/150%/200% zoom checks also passed. Desktop and mobile screenshots were inspected
for visible heading/input separation, clipping and shortcut wrapping.

The first full run exposed a test-clock mismatch: the disposable backend creates
sessions/proposals at its fixed 10:00 UTC clock while the browser used actual wall
time. Expired session reloads and disabled approval controls were correct production
behavior. Two browser suites now use Playwright's `setFixedTime` to match the fixture;
real timers and animation are retained. The representative failures passed, followed
by the complete suite. No production expiration check was relaxed.

Evidence: [machine-readable results](evidence/orb-verification.json),
[desktop screenshot](screenshots/orb-desktop.png),
[mobile screenshot](screenshots/orb-mobile.png). Screenshots show the explicit test
provider banner. Real-device GPU profiling was not performed; these checks do not
establish a universal frame rate.

## Requested developer tools

- **CodeGraph 1.6.7:** installed/updated globally, Codex integration configured,
  existing project index refreshed (118 files, 1,979 nodes, 4,983 edges), and
  `explore startOrb` verified. Codex may need restarting to reload its MCP process;
  its optional new prompt hook requires the user's trust through `/hooks`.
- **Understand-Anything 2.10.8:** official Codex installation, locked dependencies,
  core and query CLI built. Frontend-only scope was approved by the owner. Official
  validation/publication passed: 15/15 files, 43 nodes, 92 edges, four layers and
  five tour steps. Its query identified the original orb and relevant tests.
  The local `.ua` graph is explicitly a pre-change baseline at `3b21618` and reports
  current-source changes; it is not claimed as fresh analysis of the new renderer.
  Specialist worker quota failures recovered on bounded retries. Optional code
  lessons were skipped to prioritize implementation. No graph was uploaded to cloud.

Tool checkouts and graph artifacts are local and excluded from this frontend release.

## Live release

Implementation commit `688b6da30fa7255fa91d93bf3d647b0141e98a6a` was pushed to
`main`. Existing Vercel production deployment `dpl_3CHh8CNx5pJUqYR7ZCqtcdjDZfmN`
reached `READY` at the existing [production origin](https://opsledger-ai.vercel.app).
Live desktop (1440×900) and mobile (390×844) checks returned 200, loaded the WebGL
renderer, retained 28px/20px gaps, and had no horizontal overflow or page errors.
Typing and clearing the input worked. Backend readiness returned
`{"status":"ok","database":"ok"}`. No live chat or financial action was submitted.
The README's workspace image was refreshed from the deployed desktop page.

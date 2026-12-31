# Hero spacing and grounded conversation fixes

Implemented sequentially on 2026-12-31, preserving the incumbent frontend design and
deterministic financial services. The supplied Orb ZIP was inspected but not applied;
orb rendering, assets, glow and geometry are unchanged.

## Hero spacing

The heading and search bar were independently absolutely positioned against viewport
percentages and bottom offsets. At 1366x768 the measured gap was only 4.17px; at
1440x500 it was -20.80px. Idle content now uses a normal flex column with exact 28px
desktop and 20px mobile heading-to-search spacing. Existing heading anchors become
container padding; conflicting short-height search offsets were removed. The fixed
viewport container allows vertical scrolling when content needs more room.

`getBoundingClientRect()` checks passed at 1920x1080, 1440x900, 1366x768 and 390x844,
plus 1440x500, 780x422 and 390x400. Zoom reflow at 125%, 150% and 200% retained the
required CSS-pixel gap. The desktop heading still occupies two lines. Before/after
measurements confirmed identical orb and logo geometry and search width/height.
Shortcut/helper grouping is retained (20px desktop, 12px mobile, existing 56px
short-height separation). Reference CSS and the orb component are byte-identical to
the prior commit. Screenshots were captured and desktop/mobile captures inspected.

## Grounded status replies

Conservative status/delivery intent routing calls the existing authorized lookup tool
without inference. The bridge retains verified typed facts and scoped lookup errors;
the deterministic renderer formats order/shipment state and actual stored timestamps.
Missing or malformed IDs receive specific clarification. Missing and foreign-account
orders share one non-disclosing response. Estimated delivery is explicitly unknown;
no customer names, emails, notes, invented dates, or unrestricted model prose appear.
Instructions also describe the lookup-only status workflow for model-routed requests.
Policy/refund requests retain their existing tool flow and citation renderer.

## Conversation and interaction behavior

Exact-match English, Hindi and Hinglish greetings/thanks use an authenticated,
SELECT-only path before agent reservation. Injection checks include the message and
active order's stored notes. Substantive mixed requests do not match the social
allowlist. Social replies call no model or financial tool and write no database rows;
they preserve current proposals/approvals. The additive `response_source` field labels
this path. Social turns are bounded and restored only in originating-tab session
storage; they are not persisted in database history or injected into model context.

The composer owns draft state so typing does not rerender the workspace. The existing
thinking dots are retained. New complete assistant responses receive a 200ms opacity
entrance, with no simulated token streaming. Bottom-follow uses smooth scrolling and
stops on upward wheel/touch/keyboard/scrollbar interaction, resuming at the bottom.
Reduced-motion settings disable reveal/dot animations and use immediate scrolling.

## Verification

- Full SQLite backend regression: **608 passed in 145.21s**, warnings as errors.
- New status tests: 17; new conversation tests: 20. SQL statement capture and complete
  table snapshots confirm pure small talk is SELECT-only with zero database changes.
- Mandatory deterministic evaluation: **15/15**, unchanged dataset SHA256
  `84a88632ee9921536f1637f137577b7808669e37f7c408261b488d69e7e9de8c`.
- TypeScript, production Vite build, Ruff lint/format and frontend Prettier passed.
- Design detector returned no findings on the modified UI targets.
- Final browser regression: **22 passed (1.1m)**. The final run reused the disposable
  test servers through an ignored temporary Playwright configuration to avoid a
  Windows subprocess teardown hang; no application workaround was introduced.
- Browser regression covers required hero sizes/zoom, social reload/mixed requests,
  thinking/reveal/reduced motion, manual-scroll interruption, and all existing financial
  approval, duplicate prevention, receipt reload, isolation, Chaos and injection cases.

No dependency, migration, financial calculation, policy precedence, approval token,
authorization boundary, orb source, background asset, logo or reference stylesheet
was changed. These deterministic checks do not establish new live-model quality.

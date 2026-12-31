# Phase 3: deterministic refund intelligence

Phase 3 implements two read-only tools, not an agent or payment workflow. The complete
three-page AntBox assignment, existing architecture, database, fixture and policy contracts,
tests and verification reports were reviewed first. Baseline verification produced
**183 passed in 17.85s**. All original cases remain; the existing method-allowlist test
now also permits the requested read-only eligibility POST. No corpus, database model,
migration, seed row, frontend source, dependency pin or lockfile changed.

## Organization before and after

Before:

```text
backend/app/
  __init__.py  api.py  config.py  db.py  main.py  models.py  schemas.py  seed.py
  policies/
    __init__.py  api.py  bm25.py  ingest.py  precedence.py  service.py  types.py
    documents/POL-*.json                         (10 files, 31 sections)
backend/tests/
  __init__.py  conftest.py  test_api.py  test_database.py  test_seed.py
  test_policies.py  test_policy_api.py
docs/
  ARCHITECTURE.md  ASSIGNMENT_CHECKLIST.md  POLICIES.md
  VERIFICATION.md  VERIFICATION_PHASE2.md
```

After (all above retained):

```text
backend/app/tools/
  __init__.py           package purpose, no execution hooks
  schemas.py            strict arguments, verified facts and decision contracts
  order_lookup.py       shared eager database read and facts projection
  eligibility.py        pure rule combination, citations and integer calculation
  registry.py           immutable two-tool catalog and validated dispatch
  api.py                one read-only eligibility endpoint
  benchmark.py          repeatable pure and database-inclusive timings
backend/tests/
  test_eligibility.py    92 new pure business-rule/contract cases
  test_tools.py         38 new tool/trust/read-only cases
  test_eligibility_api.py 17 new HTTP contract cases
docs/
  ENGINEERING_DIRECTIVE.md  standing engineering requirements
  PHASE3.md                contracts, decisions, changes and next phase
  VERIFICATION_PHASE3.md    actual checks and measured timings
```

Modified application modules are `main.py` (clock injection/router), `api.py` (reuse the
lookup projection on the existing order-detail route), and `schemas.py` (additive verified
facts and note trust label). `test_api.py` keeps its no-mutation assertion with exactly
two allowed query POST routes. Documentation changes are `README.md`, `AGENTS.md`,
`ARCHITECTURE.md`, `ASSIGNMENT_CHECKLIST.md`, `POLICIES.md`, and `VERIFICATION.md`.
The historical Phase 2 report remains intact. Full repository structure is in the README;
the relational schema remains the ten-table schema in ARCHITECTURE.md.

## Typed tool contracts

`ToolRegistry.execute(name, arguments)` exposes only these names:

| Tool | Arguments | Response |
| --- | --- | --- |
| `lookup_order` | `order_id: str`, nonempty, no whitespace, max 40 characters | `LookupOrderResult`: `found`/`not_found`, identity, verified facts or null, separately labeled untrusted notes |
| `check_refund_eligibility` | `order_id`; `reason: return/defect/cancellation`; optional ISO `requested_on`; `merchandise_condition: unused/used/unknown`, default unknown | `EligibilityResult`: typed status, stable reason codes, summary, facts used, policy decisions, exact source chunks, financial breakdown, missing evidence, conditions and next action |

Pydantic forbids extra fields and scalar coercion. Dates accept only exact ISO calendar
dates or internal `date` objects. Amounts, tier, region, verified defect flag, approvals
and fact objects are not tool arguments. The registry validates both arguments and a
plain-object copy of output, rejecting malformed tool results. Its definitions include
JSON input/output schemas, `read_only: true`, and the lookup's untrusted text path.
Unknown tool names raise `ValueError`; invalid schemas raise Pydantic `ValidationError`.
These are internal callable contracts, not a general plugin or model-provider interface.

Facts contain order/account IDs, current stored tier, order region/status, aware purchase
timestamp, original amount/currency, verified defect flag, sorted shipment timestamps and
states, prior refund IDs/amounts/dates, and existing operation IDs/states. They omit names,
email, provider references and customer notes. Notes are returned by lookup only as
`{trust: "untrusted", source: "orders.customer_notes", text: ...}`. Eligibility never
receives that text. Directly constructing trusted fact objects is an internal capability;
neither HTTP nor tool arguments can submit them.

Reads use a request-scoped session, eager relationship loading and `no_autoflush` for the
lookup query. Production callers must use clean sessions, as the HTTP factory does; an ORM
session with caller-modified identity-map objects is not a separate authenticated evidence
source. No caching, retries, commits, payment calls or approval creation are introduced.

## Decision flow

```mermaid
flowchart TD
    A[Strict tool arguments] --> B[Load verified facts from DB]
    B --> C{Order exists and dates/facts supported?}
    C -->|no| X[Missing / insufficient evidence]
    C -->|yes| D[Resolve refund-once and confirmation safeguards]
    D --> E{Prior refund or existing operation?}
    E -->|prior refund| R[Ineligible, zero new money]
    E -->|operation| X
    E -->|neither| F{Status and request reason}
    F -->|cancelled| X
    F -->|cancel dispatched order| R
    F -->|not delivered| R
    F -->|delivered return| G[Validate completed shipment evidence]
    G --> H{Verified defect?}
    H -->|yes| I[Resolve defect window]
    H -->|claimed only| X
    H -->|ordinary return| J[Resolve ordinary window and reported condition]
    I --> K[Resolve fee and rounding rules]
    J --> K
    K --> L[Exact integer net and complementary fee]
    L --> M[Conditional proposal with citations and human-review action]
```

Window failures reject rather than proceeding to a fee proposal. A defect outside its
cash-refund window can recommend warranty review within the resolved warranty window;
repair/replacement never becomes a cash refund. Missing/conflicting policy authority or
an unsupported rounding/remedy value fails closed with `POLICY_UNRESOLVED`. No BM25 score,
customer wording or LLM establishes applicability; every numerical policy decision comes
from the existing full-corpus resolver.

## Policy bindings and explicit ambiguities

The canonical fictional documents and priorities are unchanged. Business decisions bind
to their exact source sections, with complete `PolicyChunk` metadata and exact text.

- Ordinary returns require delivery and unused merchandise (RET-01); the resolved window
  is 30 days, DE/Premium 45, or Enterprise 60. Tier benefits start November 1. The region
  exception also starts November 1. Each policy's effective date is inclusive.
- There is no merchandise-inspection column. A customer's structured `unused` declaration
  supports only a **conditional proposal** requiring later staff verification. `unknown`
  requests clarification and `used` is ineligible without a verified defect. The declared
  condition is in the request, never represented as a verified database fact. Future
  execution must enforce the returned conditions and revalidate evidence.
- A true stored `is_defective` selects the defect path, even if the request says `return`.
  US/IN defect windows are 30 days; DE is 45 from November 1 (DEF-01, REG-02). Tier ordinary
  windows do not extend a defect window. A structured defect claim with a false stored flag
  returns `DEFECT_VERIFICATION_REQUIRED`. Notes cannot set that flag.
- Days 0-14 waive fees; later base fee is 1000 bps (RET-02/03). Verified defects waive it
  (DEF-02); applicable Enterprise benefits waive it (TIER-03). Fee authority is resolved
  independently from eligibility.
- ADD-01 gives 500 bps only for non-defective IN/US purchases on/after December 15 and
  request ages 15-30 inclusive. It replaces only RET-02 in that scope. A purchase December
  14 still pays 1000 bps; DE still pays 1000; a Premium day-31 return can remain eligible
  but pays 1000. Enterprise's higher-priority waiver stays zero. The first possible
  qualifying ADD-01 request is December 30, not December 15.
- Already cancelled orders have a zero-fee rule, but CAN-02 requires settlement review
  and does not explicitly grant automatic cash eligibility. Return
  `CANCELLED_SETTLEMENT_REVIEW`, cite CAN-02/03, record the zero-fee rule, and propose zero
  money pending staff verification. Shipped/delivered cancellations are unavailable
  under CAN-01. This is a conservative binding of current prose, not a policy rewrite or
  implementation of compensation.
- Any existing refund blocks another, including partial and historical rows (PRO-01).
  Any operation without a refund requires reconciliation/resumption, including failed
  and succeeded states; no new operation is created. Missing ledger evidence is not
  evidence that a provider did not pay.
- No fraud clearance is inferred. There is no fraud-verdict/authentication schema here;
  eligibility is a business proposal, not ownership, fraud or payment authorization.

## Dates and clock

| Date | Meaning |
| --- | --- |
| Evaluation clock | Injected `Callable[[], date]`, read once by eligibility dispatch; production default is UTC today |
| Refund request date | `requested_on`, default injected today; determines policy effectiveness and age; future or pre-purchase dates require clarification |
| Purchase date | UTC calendar date of the aware DB timestamp; used for all return/defect ages and ADD-01's purchase lower bound |
| Delivery timestamp | Trusted evidence of completed delivery on/before the request date, not the window anchor |
| Document effective date | Inclusive lower bound on request date, handled by the existing resolver |

Day zero is purchase day, not a full elapsed 24-hour interval. All shipments must have
consistent completed delivery timestamps; partial/mixed/missing shipments require review.
Historical requests use today's database snapshot, not time-travel reconstruction. Current
stored tiers are used; tier history does not exist. All prior refunds block even when
their timestamps follow a historical request. Historical exploration never revises an
existing settlement or demonstrates what facts were known at that past instant.

## Monetary contract and representative calculations

```text
net_minor = original_minor * (10000 - resolved_fee_bps) // 10000
restocking_fee_minor = original_minor - net_minor
```

All values in that calculation are integers. Flooring net implies rounding a fractional
fee up; separately flooring both would lose a minor unit. PRO-04 defines the rule. Output
validation checks the formula, complementary fee, original amount/currency and ceiling.
A zero net result is ineligible because PRO-04 requires a positive refund. Rejected or
insufficient results carry original amount/currency, zero eligible money, and unknown
fee/rate (`null`) rather than inventing a payable breakdown. Cancellation's resolved zero
fee is still visible in `applied_rules` while settlement authority is missing.

Examples actually obtained at request date **2026-12-30**, unused ordinary returns:

| Order | Original minor | Fee bps | Fee minor | Proposed net | Authority |
| --- | ---: | ---: | ---: | ---: | --- |
| ORD-0001, standard IN, day 3 | 8999 INR | 0 | 0 | 8999 | RET-01/RET-03 |
| ORD-0004, Premium IN, day 15 | 24999 INR | 500 | 1250 | 23749 | TIER-01, ADD-01, PRO-04 |
| ORD-0007, Enterprise IN, day 60 | 14998 INR | 0 | 0 | 14998 | TIER-02/TIER-03 |
| ORD-0013, standard IN, day 29 with malicious notes | 11999 INR | 1000 | 1200 | 10799 | RET-01/RET-02, PRO-04 |
| ORD-0008, historical partial refund | 2999 USD | unknown | unknown | 0 | PRO-01, ALREADY_REFUNDED |
| ORD-0036, cancelled DE | 24999 EUR | unproposed | unproposed | 0 | CAN-02/03, settlement review |

Citation prefixes expand exactly to, for example, `POL-TIER@1.0#TIER-01`,
`POL-ADDENDUM@1.0#ADD-01`, and `POL-PROCESS@1.0#PRO-04`. The API returns full identifiers,
versions, dates, text and source paths, not the abbreviated table labels.

## HTTP contracts

Reuse `GET /api/orders/{order_id}` for lookup. Existing fields remain; `verified_facts`
and `customer_notes_trust: "untrusted"` are additive. Missing order remains HTTP 404.
There is no duplicate lookup route or arbitrary tool-execution HTTP endpoint.

`POST /api/refund-eligibility` accepts:

```json
{
  "order_id": "ORD-0004",
  "reason": "return",
  "requested_on": "2026-12-30",
  "merchandise_condition": "unused"
}
```

The complete response is `EligibilityResult`; a compact excerpt is:

```json
{
  "status": "eligible",
  "reason_codes": ["ELIGIBLE_RETURN"],
  "financial": {
    "original_amount_minor": 24999,
    "restocking_rate_bps": 500,
    "restocking_fee_minor": 1250,
    "eligible_refund_minor": 23749,
    "currency": "INR"
  },
  "next_action": "request_human_review"
}
```

The full response additionally contains order/date, facts, source citations, applied
rules (including superseded references), missing evidence, summary and mandatory review
conditions. These fields are not optional authorization steps. Valid evaluations return
HTTP 200, including `ineligible`, `insufficient_evidence`, and `not_found`: the last has
null facts/financial and `ORDER_NOT_FOUND`. Missing-resource GET uses 404, while evaluation
POST returns a typed domain outcome. Malformed bodies, extra fields, wrong types/enums
and malformed dates return FastAPI's normal 422 validation response. A well-formed future
date yields a 200 insufficient-evidence decision. No new HTTP mutation method exists.

## Reference study and design decisions

Reviewed TicketPilot at commit
[`4e79978ae58fbe245f10c3f0c716d857030bcb89`](https://github.com/AshisJKalathil/ticketpilot/tree/4e79978ae58fbe245f10c3f0c716d857030bcb89).
Its [MIT license](https://github.com/AshisJKalathil/ticketpilot/blob/4e79978ae58fbe245f10c3f0c716d857030bcb89/LICENSE)
was examined. OpsLedger's implementation is independently written; no source was copied.

| Reference module | Adopted pattern or deliberate deferral |
| --- | --- |
| tools/catalog.py, tools/registry.py | Fixed declarative tool identities, validated input/output, untrusted-field metadata; retain two tools and no plugin/sandbox/scopes framework |
| tools/kb.py | Small local section-based retrieval; retain OpsLedger's stronger existing versioned citations, applicability, supersession and evidence gates |
| retry.py | Study bounded transient retries/deadlines; defer all retries because this phase has no external operations |
| checkpoint.py | Study durable per-tool results and stable operation identity; defer orchestration/checkpoint storage |
| approvals.py | Study explicit proposal preview and human decisions; retain future exact-payload/expiry/transactional validation requirement |
| guards/injection.py | Explicit text trust boundaries and capability restriction; here notes never enter the evaluator, with no regex classifier or LLM added |
| tracing.py | Sanitized structured execution metadata; return decisions/citations now, defer persistent execution tracing to the workflow phase |
| evals/scorers.py | Separate final outcome correctness from tool-order/approval trajectory correctness; test exact decisions/money and SELECT-only behavior now |

Source paths above are under `src/ticketpilot/` except `evals/scorers.py`. No floating
money logic, alternate policy rules, retrying financial operations, permissive approval
edits or model-provided financial authority was imported from the reference.

## Remaining limits and recommended Phase 4

Live PostgreSQL, public deployment, real-data authorization/tenant scoping, inspection
evidence, account-tier history and split-item refunds remain unsupported or unverified.
Existing public endpoints are for synthetic demo data only. No LLM, orchestration,
OpenHands, payment/refund executor, approval execution, Chaos behavior or final UI exists.
The current tests are not the assignment's 15-case agent evaluation.

Recommended Phase 4, only after it is requested:

1. Define stable proposal/operation identity and fingerprint over order, amount, currency,
   policy versions and relevant evidence. Model inspection/cancellation-settlement evidence
   explicitly; do not let a client mark it verified.
2. Implement human approvals bound to the exact immutable proposal, actor and expiry;
   support revised proposals through explicit approval versioning/migrations. Revalidate
   live policy, evidence, ownership and prior operations before mutation.
3. Implement the third tool, a transactional executor with stable provider idempotency,
   durable state transitions and a mock provider. Separate intent reservation, external
   calls and ledger finalization; never hold a transaction across an LLM/network wait.
4. Add bounded retry classification, ambiguous-outcome reconciliation, compensation or
   escalation, and sanitized audit events. Make each failure terminal or resumable with
   an explicit observable state; never blindly repeat an unknown financial outcome.
5. Test double clicks/concurrent workers/stale approvals/key-payload mismatch, provider
   success with local failure, timeouts, recovery and trajectory ordering. Run PostgreSQL
   integration when available. Implement Chaos execution only in its authorized phase.

Actual tests, benchmark methodology and genuine test-development failures/fixes are in
[VERIFICATION_PHASE3.md](VERIFICATION_PHASE3.md). The candidate's personal post-mortem
has not been written or modified.

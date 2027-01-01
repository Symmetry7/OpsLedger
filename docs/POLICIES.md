# Fictional policy knowledge base

These documents describe invented OpsLedger store operations for the AntBox assignment.
They are not actual store promises, consumer-law statements, financial advice or legal
requirements. `fictional: true` is mandatory metadata. All date windows and benefits below
are fictional business rules.

## Inventory

Current retrieval contract (2027-01-02 candidate): exactly **Vector Search** and
**Hybrid RRF**, backed by Neon pgvector and PostgreSQL FTS. Hybrid is the default;
unavailable infrastructure returns 503 and is not advertised as active. See
[architecture](ARCHITECTURE.md) and [measured comparisons](VERIFICATION.md).
Authoritative policy text and deterministic rules below are unchanged.

The canonical documents are in `backend/app/policies/documents/`. Every document currently
has version `1.0`. Each section has an independent stable ID and exact text. There are 33
sections across eleven documents (the original ten/31 plus Phase 4's scoped recovery
exception). The inventory API lists all documents, including ones not yet effective
for a historical search; search itself excludes future-effective sections.

| Document ID | Title | Effective date | Section IDs |
| --- | --- | --- | --- |
| POL-REFUND | Refund and Return Policy | 2026-01-01 | RET-01 through RET-04 |
| POL-SHIPPING | Shipping and SLA Policy | 2026-01-01 | SHP-01 through SHP-03 |
| POL-DEFECT | Defective Product Policy | 2026-01-01 | DEF-01 through DEF-03 |
| POL-WARRANTY | Warranty Policy | 2026-01-01 | WAR-01 through WAR-03 |
| POL-FRAUD | Fraud Escalation Policy | 2026-01-01 | FRA-01 through FRA-03 |
| POL-REGION | Regional Exceptions | 2026-11-01 | REG-01 through REG-03 |
| POL-TIER | Account Tier Rules | 2026-11-01 | TIER-01 through TIER-03 |
| POL-CANCEL | Order Cancellation Policy | 2026-01-01 | CAN-01 through CAN-03 |
| POL-PROCESS | Refund Processing Policy | 2026-01-01 | PRO-01 through PRO-04 |
| POL-ADDENDUM | Dated Refund Policy Addendum | 2026-12-15 | ADD-01 and ADD-02 |
| POL-RECOVERY | Fictional Demo Recovery Authorization | 2026-12-30 | REC-01 and REC-02 |

## Concrete rules

- Ordinary return requests have a 30-calendar-day purchase window, including day 30
  (`POL-REFUND@1.0#RET-01`). Delivered status and suitable merchandise are still required.
- Eligible returns on days 0-14 have a 0% restocking fee (`RET-03`). From day 15, the base
  fee is 10%, represented as 1000 basis points (`RET-02`). A fee never extends eligibility.
- Verified defects have a 30-day reporting window (`POL-DEFECT@1.0#DEF-01`) and waive the
  restocking fee (`DEF-02`). Customer claims alone cannot change `is_defective`.
- From 1 November, DE orders have 45-day ordinary-return and defect-reporting windows
  (`POL-REGION@1.0#REG-01`, `REG-02`). These are store benefits, not EU/German legal claims.
- From 1 November, Premium accounts receive a 45-day ordinary-return window (`TIER-01`).
  Enterprise receives a 60-day ordinary-return window (`TIER-02`) and 0% restocking fee
  (`TIER-03`). Tier benefits do not extend the defect window or bypass refund-once rules.
- The 15 December addendum replaces only RET-02's fee for non-defective IN/US purchases
  on or after 15 December, requested on days 15-30 inclusive: 5%, or 500 basis points
  (`POL-ADDENDUM@1.0#ADD-01`). Higher-priority waivers remain. ADD-02 preserves other terms.
- Warranty lasts 365 calendar days, including day 365 (`WAR-01`). Outside the applicable
  defect-refund window its remedy is repair or replacement (`WAR-02`), not a cash refund.
- Shipping targets 5 business days after dispatch, with escalation after more than 7
  business days without delivery (`SHP-01`, `SHP-02`). Business days are UTC Monday-Friday
  without a holiday calendar in this demo; these are service targets, not guarantees.
- Ordinary cancellation of shipped/delivered orders is unavailable (`CAN-01`). Already
  cancelled orders require settlement/history review (`CAN-02`); their restocking fee is
  zero (`CAN-03`). The separate scoped Phase 4 recovery exception below does not change
  ordinary cancellation eligibility.
- Suspicious ownership/payment evidence goes to `fraud_review` (`FRA-01`). Notes are
  untrusted (`FRA-02`); the schema has no fraud-verdict field and no clearance is inferred.
- A partial refund still consumes the one cash-refund allowance (`PRO-01`). Mutations
  require exact-proposal human confirmation (`PRO-02`). Processing targets 5 business
  days after confirmed success (`PRO-03`). Monetary rounding is integer division:
  `paid_minor * (10000 - fee_bps) // 10000` (`PRO-04`). The Phase 4 executor enforces the
  separately confirmed proposal; clients cannot choose another amount.
- From 30 December, only the two fixed shipped Chaos orders, in a session with Chaos
  enabled, may use an explicitly approved recovery cancellation/refund (`REC-01`). The
  independently resolved recovery fee is zero (`REC-02`); the amount is the original paid
  total in its stored currency. Compensation requires authoritative absence and supported
  atomic void; unknown payment status escalates. Completed payments are never reversed.

## Deterministic precedence

The resolver operates on typed metadata in each section's optional `rule`. It does not
parse prose, ask an LLM, inspect customer notes or use BM25 scores to decide authority.

1. Exclude documents effective after `context.as_of`. The effective date is inclusive.
2. Match known region, tier, order status, defect state and purchase-date/age constraints.
   Phase 4 adds typed exact-order-ID and Chaos-enabled applicability for recovery rules.
   Unknown required facts stay unknown; they do not become false. Purchase lower bounds
   are inclusive, upper bounds exclusive; minimum/maximum age bounds are inclusive.
3. For a definitely applicable superseder, remove only its named target section's rule.
   The ingestion validator requires a real, older target with the same decision key and
   no higher priority. Strictly older edges also rule out supersession cycles.
4. Choose the highest explicitly authored priority for each key. If a possibly applicable
   unknown-context exception could compete, return `needs_context` with missing fields.
5. Within a priority tie, choose the most recent effective date. If equally prioritized,
   equally dated rules disagree, return `conflict` and recommend escalation. Matching
   values may cite both sources. Citation ordering breaks presentation ties, not authority.

| Priority | Intended authority |
| ---: | --- |
| 10 | Base rules |
| 20 | Scoped December fee addendum |
| 40 | Premium return-window benefit |
| 50 | DE-specific window exceptions |
| 80 | Verified-defect fee waiver |
| 90 | Enterprise benefits |
| 100 | Cancelled-order waiver, refund-processing safeguards and separately scoped recovery keys |

Each key is independent. For example, resolving `restocking_fee_bps` to zero does not
prove that an order is eligible, approved or not previously refunded. Phase 3 combines
these rules with verified order facts; Phase 4 binds execution to that exact decision.
Dates are UTC calendar
dates; `as_of` defaults to the current UTC date when omitted. Tests and historical
comparisons supply it explicitly.

## Conflicts and partial supersession examples

| Facts | Conflict | Deterministic result |
| --- | --- | --- |
| Standard US order, non-defective, purchase 2026-12-14, request 2026-12-30 | After day 14 vs generic early fee waiver | Day 16: 1000 bps, RET-02 |
| Same facts with a verified defect | Base 10% vs defect 0% | 0 bps, DEF-02 priority 80 |
| Enterprise order, request on/after 2026-11-01 | Base fee vs Enterprise waiver | 0 bps, TIER-03 priority 90 |
| Standard DE ordinary return | Base 30-day vs regional 45-day window | 45 days, REG-01 priority 50 |
| Enterprise DE ordinary return | Regional 45-day vs Enterprise 60-day window | 60 days, TIER-02 priority 90 |
| Standard US non-defective purchase 2026-12-15, request 2026-12-30 | Base 10% vs scoped 5% addendum | Day 15: 500 bps, ADD-01; only RET-02 superseded |
| Same purchase/request but DE region | Addendum's region does not match | Base 1000 bps remains |
| Premium US purchase 2026-12-15, request 2027-01-15 | Extended return window, but addendum ends at age 30 | Day 31: base 1000 bps; Premium window remains 45 |
| Enterprise historical refund on 2026-09-22 | Later benefit vs history | Tier document not effective; prior 10% fee retained |
| Shipped ORD-CHAOS-TIMEOUT on 2026-12-30, Chaos session enabled | Ordinary cancellation denied vs explicitly scoped recovery | Ordinary `cancellation` stays denied; explicit `chaos_recovery` resolves REC-01/02 and requires human confirmation |
| Same fixed order on 2026-12-29 or with Chaos disabled | Recovery exception not effective/applicable | No recovery permission; no proposal/payment |

Partial supersession never deletes RET-01's return window, RET-03's early fee waiver,
other documents, nonmatching regions/dates or higher-priority exceptions. Changing a
policy does not recalculate historical refunds or allow another refund for the same order.
The eight seeded refund amounts are checked against the rules effective at their own
historical refund dates. No seed row, schema column or legacy import reference was changed.

## Ingestion and index lifecycle

`load_documents` loads only the packaged JSON directory, in sorted order. Pydantic rejects
missing/unknown metadata fields, malformed IDs/versions/dates, non-fictional markers,
duplicate sections, invalid scope intervals and incorrectly typed/ranged rule values.
Duplicate JSON object keys are rejected before model validation. A filename must match
its document ID. `split_sections` preserves each full section rather than slicing arbitrary
token windows; it checks citation uniqueness and cross-document supersession references.

One section becomes one immutable `PolicyChunk`. The chunk retains document ID/title,
section ID/title/text, version, effective date, relative source path, citation and typed rule.
Escalation-only sections FRA-03 and WAR-03 cannot define operational rules or become
positive answer evidence. The exact text remains available through document detail.

The corpus is loaded once per application instance into memory. Deployment ships the
JSON files in the backend wheel. There is no runtime ingestion endpoint, remote document
fetching, vector service, index database or write operation. Restart after reviewed policy
changes to rebuild. The loader accepts one version per document ID; later historical
revisions need distinct stable IDs and explicit supersession or a future archive design.

## Historical BM25 and normalization (removed from active application)

The index text is the section title followed by its exact body. Document titles are
metadata, not repeated search terms in every chunk. Normalize with Unicode NFKC and
case-folding, split Unicode word tokens, remove conversational stopwords and purely
numeric tokens, and apply a small explicit English/domain alias map. For example,
`refunds` becomes `refund`, `fees` becomes `fee`, and `faulty` becomes `defect`. Original
source text is never changed. Query words are deduplicated so repetition cannot increase
their weight. Unknown query terms remain in the evidence coverage denominator.

For each distinct query term `t` and section `d`, the implemented Okapi BM25 contribution is:

```text
idf(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
score(d) = sum(idf(t) * tf(t,d) * (k1 + 1)
               / (tf(t,d) + k1 * (1 - b + b * length(d) / average_length)))
k1 = 1.2; b = 0.75
```

The positive IDF form and parameters are documented in
[Apache Lucene's BM25 reference](https://lucene.apache.org/core/9_12_2/core/org/apache/lucene/search/similarities/BM25Similarity.html).
The implementation uses the standard library and is checked against a hand-computed
two-document score. Relevance floats are unrelated to monetary values.

Corpus-level statistics stay fixed across request filters so filtering does not invent a
new score scale. Exclude future, definitely nonapplicable and definitely superseded sections
from ranked candidates. Unknown-context sections are retained with `applicability=needs_context`.
Sort by full-precision score descending, then citation ascending; output scores are rounded
to six decimals. Request `top_k` is 1-20, default 5. `document_ids` limits ranked hits only.

## Historical lexical evidence sufficiency and limitations

The current gates are conservative lexical heuristics, not model probabilities:

- Reject queries consisting entirely of stopwords, punctuation or numeric tokens.
- Reject explicit unsupported domain terms, including tax/legal/cryptocurrency/mortgage/
  weather/CEO questions. This guard prevents matches against disclaimer prose.
- Never use escalation-only sections as positive evidence.
- A candidate needs score at least `POLICY_MIN_SCORE` (default 0.5), at least two distinct
  matched terms (or one for a one-term query), and distinct query-term coverage at least
  `POLICY_MIN_QUERY_COVERAGE` (default 0.8). Unknown terms count as unmatched.
- Queries composed solely of broad terms such as `refund process` also need a title
  match. This avoids treating incidental discussion of refunds in fraud prose as an
  answer about refund processing.
- Check aggregate returned-hit coverage as well. If any gate fails, return
  `insufficient_evidence`, no sections or decisions, and `recommendation=escalate`.

`evidence_found` means relevant candidate evidence exists. It does not mean an entire
question is answered, a numeric claim is verified, or an action is authorized. Missing
context recommends clarification; unresolved authority conflicts recommend escalation.

Known limits: English/domain vocabulary is small; paraphrases and compound questions can
produce false abstentions. In-vocabulary but semantically unrelated combinations can
still pass. Unsupported-domain terms are not exhaustive. Negation, hypothetical facts,
product-specific eligibility and numerals in queries are not semantically interpreted.
Thresholds depend on the corpus and are not calibrated accuracy or confidence measures.
No LLM/NLI grounding, source authenticity verification, live corpus editing or multi-version
archive is implemented. The prose and structured rule metadata are reviewed together;
the loader cannot prove that an arbitrary edited sentence matches its rule value.

## API and citation contract

`GET /api/policies` returns typed summaries. `GET /api/policies/POL-REFUND` returns the
full typed document. Unknown IDs return 404. The read-only search endpoint accepts:

```json
{
  "query": "restocking fee",
  "top_k": 3,
  "document_ids": [],
  "context": {
    "as_of": "2026-12-30",
    "purchased_on": "2026-12-15",
    "region": "US",
    "tier": "standard",
    "status": "delivered",
    "defective": false
  }
}
```

POST this body to `/api/policies/search`. Unknown document filters, malformed dates,
unsupported enums, wrong scalar types, excessive top-k/query length and extra fields return
422. The request has no order lookup or note-ingestion capability. Context is supplied for
retrieval/precedence inspection, not authorization; the Phase 3 eligibility tool derives
its own context from trusted rows and does not accept a caller's context object.

Every `results` or `supporting_sections` item includes `document_id`, `document_title`,
`section_id`, `section_text`, `policy_version`, `effective_date`, `relevance_score` and the
stable `citation`, for example `POL-ADDENDUM@1.0#ADD-01`. It also includes the section title,
relative source path, rule, matched terms and applicability state. Additional resolution
sources may have score zero and may fall outside the requested document filter; this is
explicitly separate from ranked results. Top-k cannot hide an authoritative exception.

Future inline output could cite: "The processing target is 5 business days
[POL-PROCESS@1.0#PRO-03]." This illustrates the citation format; no answer generator exists.

Actual ranking examples and verification results are recorded in
[VERIFICATION_PHASE2.md](VERIFICATION_PHASE2.md). They are foundation/retrieval checks,
not the assignment's future 15-case agent evaluation or candidate-written post-mortem.

## Phase 3 executable bindings

The original ten canonical JSON policy documents, values and effective dates are unchanged.
The read-only evaluator uses `PolicyResolver` for numerical decisions; no duplicated fee
or window table and no BM25-based eligibility decision was added. Returned `applied_rules`
contain exact winning and superseded citations, and `citations` contain complete source
metadata and section text. See [PHASE3.md](PHASE3.md) for the complete decision contract.

Ambiguities are bound explicitly without rewriting policy: unused condition declared by a
customer supports only a proposal requiring staff inspection; missing condition requests
clarification. A stored verified defect always uses its own refund window, not a longer
ordinary tier window. A claimed defect cannot set the stored flag. Cancelled-order zero
fees do not establish automatic settlement eligibility, so CAN-02/03 produce staff review.
Any prior refund consumes the allowance, and any existing operation requires resumption/
reconciliation rather than a new intent. No fraud clearance is inferred.

All age windows use purchase UTC calendar date. Delivery is required evidence, not the
age anchor. Request date determines policy effectiveness. November benefits can apply
to older purchases if the request is on/after November 1; ADD-01 additionally restricts
purchase date and age. Therefore December 30 is the earliest qualifying addendum request.
Historical exploration uses current database facts, never reconstructs tier history,
changes historical settlements or bypasses the prior-refund guard.

PRO-04 floors the net refund, then the fee is its complement: 8999 minor units at 1000
bps gives net 8099 and fee 900; at 500 bps gives net 8549 and fee 450. Those are integer
amounts in the stored currency, with no conversion or independently rounded fee.

## Phase 4 recovery extension and trust boundary

Both fixed Chaos orders were already shipped. CAN-01 and the Phase 3 evaluator correctly
refuse ordinary shipped cancellation. Rather than silently bypass them, Phase 4 adds the
reviewable fictional `POL-RECOVERY@1.0#REC-01` and `#REC-02` provisions. Their keys are
`recovery_refund_allowed` and `recovery_fee_bps`, both priority 100, scoped to shipped
status, exactly `ORD-CHAOS-503`/`ORD-CHAOS-TIMEOUT`, and `chaos_mode: true`.
They partially coexist with existing rules without superseding any original section.

The resolver is still the single applicability authority. Session configuration supplies
verified Chaos context; database rows supply order identity/state/tier/region/currency.
Search context can explore these rules but never authorizes a transaction. Recovery
also requires coherent shipment dates, no prior refund, exact proposal approval and the
same durable operation. Untrusted customer notes cannot activate this exception.

The proposal freezes the chosen fault profile, original facts, monetary result, rule
decisions, exact citations and a policy-content digest. Live revalidation precedes each
business write; already journaled cancellation is projected back only when it exactly
matches this operation's recorded effect. A changed date, policy, state or amount requires
a fresh unexecuted proposal and confirmation. Receipt reconciliation cannot change the
approved amount. See [PHASE4.md](PHASE4.md) and [actual verification](VERIFICATION_PHASE4.md).

## Historical Phase 5 optional semantic and hybrid ranking

All eleven documents, 33 identifiers and fictional business rules are unchanged.
`SearchRequest.mode` accepts `bm25` (default), `vector` or `hybrid`. Optional FastEmbed
0.10.0 loads pinned MiniLM ONNX assets locally on CPU; explicit preparation downloads once,
validates SHA256 manifests and precomputes normalized float32 section vectors. The full
chunk metadata/content hash versions the cache, so policy edits invalidate the index.
Unconfigured semantic search returns an explicit 503 rather than silently switching modes.

Vector scores are cosine similarities. Hybrid combines deterministic BM25 and cosine
rankings using `sum(1 / (60 + rank))`, with stable citation-ID ties. Additive score fields
preserve the source and semantic components. These ranking floats are not financial
arithmetic or policy authority. The original BM25 evidence checks are unchanged; vector
requires cosine >= 0.6, while hybrid requires the lexical or semantic evidence gate.
Unsupported-domain filtering, source applicability, partial supersession and full-corpus
rule resolution still run independently of retrieval mode and top-k.

Actual fixed 20-query results were BM25 16/20, vector 15/20 and hybrid 18/20, including
five unsupported-query abstentions per mode. This is a small authored relevance dataset,
not a universal quality claim. Semantically related text may still fail to establish an
answer; the threshold is not calibrated confidence. The deterministic agent renderer
uses exact cited source paragraphs or abstains instead of trusting general model knowledge.
See [VERIFICATION_PHASE5.md](VERIFICATION_PHASE5.md) for query latency, memory, revision
and complete measured limitations.

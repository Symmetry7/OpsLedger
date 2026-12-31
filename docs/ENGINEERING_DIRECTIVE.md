# Standing OpsLedger engineering directive

Source: the project owner's Phase 3 directive, sections A1-A10. This applies to future
phases. Read the complete AntBox assignment and current project documentation before
implementation; the assignment remains the primary source of truth. Stop at the requested
phase boundary. Do not write the candidate's personal post-mortem.

- Reason from first principles. Prefer correct, reliable, secure, deterministic and
  explainable code over unnecessary dependencies, abstractions or model calls. Preserve
  working functionality and tests. Never fabricate implementation or evaluation results.
- Study relevant TicketPilot patterns, especially its catalog/registry/KB, retry,
  checkpoint, approvals, injection guards, tracing and outcome/trajectory scorers. Adopt
  useful ideas without blindly cloning or replacing stronger OpsLedger code. Preserve
  applicable MIT notices and attribution if source is reused.
- Grow focused packages progressively: `policies`, `tools`, `llm`, `guards`, `agent`,
  `execution`, `observability`, `evals`. Create a package only when its phase implements
  its responsibility. Do not relocate working code just to resemble another repository.
  Keep imports, packaging, migrations and startup working.
- A future LLM interprets intent and selects tools. Backend code owns policy precedence,
  eligibility, financial calculations, authorization, approval validation, state changes,
  idempotency, recovery and compensation. Models cannot invent amounts, establish rules,
  bypass policy or manipulate the database. User text and external output are untrusted.
- Bound future agent iterations, total tokens, context, retries and timeouts. Retrieve
  relevant sections and use compact tool results. Track per-ticket provider-reported
  usage/cost when available; label estimates. Add public-demo rate/usage limits. Optimize
  cost per correctly resolved ticket, not isolated model requests. Deterministic work
  requires no LLM calls and no unnecessary records or full documents in model context.
- Use stable operation identity, transactional state, idempotency, bounded retries and
  explicit recovery. Never blindly retry an ambiguous financial outcome. Failed operations
  must terminate clearly as recovered, compensated, rejected or escalated.
- Record sanitized structured execution metadata: correlation/conversation IDs, retrieved
  policy/rule IDs, compact tool inputs/results, rule decisions, state/approval transitions,
  retries, failure categories, durations and actual model usage/cost. Exclude secrets,
  unnecessary personal data, private model reasoning and hidden chain-of-thought.
- Evaluate outcomes (decision, exact money, citations, database state) separately from
  trajectories (required tools/order, approval before mutation, forbidden actions, retry
  caps). Keep deterministic tests separate from live-model evaluations. Convert genuine
  discovered failures into regression tests.
- Maintain architecture, implementation notes, real verification output/counts, known
  limitations, genuine failures/fixes and remaining assignment requirements. Run appropriate
  tests/checks after every phase. Never invent results or candidate reflections.
- Prioritize mandatory assignment requirements. Keep frontend contracts stable and do not
  finalize its visual design, features or interactions before the owner's approval. Do not
  start later phases automatically. Never hardcode secrets; preserve pinned dependencies
  and `.env.example`. Keep the architecture suitable for eventual public deployment.

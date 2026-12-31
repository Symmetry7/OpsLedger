# Response preference

When a requested task has actually been completed, begin the final response with
the exact phrase "all task done malik", followed by a concise factual report of
the work and verification. Do not claim completion while required work remains.

## OpsLedger engineering directive

Read and follow [docs/ENGINEERING_DIRECTIVE.md](docs/ENGINEERING_DIRECTIVE.md), the complete
AntBox assignment PDF, and current architecture/verification documentation before each
phase. The assignment is the source of truth. Implement only the requested phase; keep
financial, policy, authorization and execution guarantees in deterministic backend code.

<!-- CODEGRAPH_START -->
## CodeGraph

In repositories indexed by CodeGraph (a `.codegraph/` directory exists at the repo root), reach for it BEFORE grep/find or reading files when you need to understand or locate code:

- **MCP tool** (when available): `codegraph_explore` answers most code questions in one call — the relevant symbols' verbatim source plus the call paths between them, including dynamic-dispatch hops grep can't follow. Name a file or symbol in the query to read its current line-numbered source. If it's listed but deferred, load it by name via tool search.
- **Shell** (always works): `codegraph explore "<symbol names or question>"` prints the same output.

If there is no `.codegraph/` directory, skip CodeGraph entirely — indexing is the user's decision.
<!-- CODEGRAPH_END -->

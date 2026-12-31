# PostHog Python ADK / OpenTelemetry: prepared for review, inactive

Status: **preparation only**. No new software was installed for this follow-up. No key
was generated/configured, no real trace was sent and no ongoing export was enabled.
The existing `POSTHOG_ENABLED` is false, its project key is absent, and all 83 installed
packages remain unchanged. Phase 5's verification was finished before this review;
see [VERIFICATION_PHASE5.md](VERIFICATION_PHASE5.md) for its actual results and live limits.

## Official guidance and existing setup

The [PostHog Google ADK page](https://posthog.com/docs/ai-observability/installation/google-adk)
directs Python ADK to [OpenTelemetry](https://posthog.com/docs/ai-observability/installation/opentelemetry).
The TypeScript `PostHogADKPlugin` is not a Python dependency. No wizard, npm plugin,
OpenAI instrumentation, OpenLIT or second provider wrapper is needed here.

The installed Google ADK 2.17.1 already emits AI spans. Source inspection included
`google/adk/telemetry/tracing.py`, `_stable_semconv.py`, and the installed PostHog 8.21.1
`posthog/ai/otel/{exporter,processor,_privacy,_span_copy}.py`. PostHog supports AI ingestion
over traces-specific OTLP/HTTP. The prepared adapter uses the public OpenTelemetry SDK
`SpanProcessor` and `ReadableSpan` interfaces. No vendor source was copied.

Current OpsLedger has three separate observability paths:

1. SQL agent-run events and ordered financial audit events: authoritative local diagnostics.
2. Optional manual PostHog generation/tool/evaluation/outcome metadata: implemented in
   Phase 5, but disabled and unconfigured. It must stay disabled during this review.
3. Native ADK OpenTelemetry spans: currently no export configuration. A fresh process
   reports `ProxyTracerProvider`, without `add_span_processor`; simply constructing a
   Runner does not configure an external collector.

The adapter is [otel_review.py](../backend/app/observability/otel_review.py). It is **not
imported by startup, callbacks or execution code**. It takes an injected downstream
processor, builds sanitized copies and forwards only those copies. It never replaces a
global provider or mutates a span another processor receives. It has no credentials,
HTTP client, endpoint construction, transport import or auto-enabling setting.

## Exact proposed data scope

This is the complete adapter allowlist, not a promise to export all these fields on every
span. Missing metrics remain missing; no token counts or costs are inferred from text.

| Data | Exact scope/validation |
| --- | --- |
| Trace structure | Original trace/span/parent IDs, timestamps and span-kind enum. Vendor trace-state is removed. |
| Span names | Replaced with `gen_ai.generate_content`, `gen_ai.execute_tool` or `gen_ai.metadata`; original arbitrary names are discarded. |
| Resource/scope | Only `service.name=opsledger`; fixed instrumentation scope `opsledger.posthog.metadata-review`, version `1`. No hostname, process, filesystem, SDK resource or custom-resource dump. |
| Provider | `gen_ai.system`/`gen_ai.provider.name` only `gemini`, `google`, `gcp.gen_ai`, `gcp.vertex_ai`. |
| Model | `gen_ai.request.model`/`gen_ai.response.model` only the two reviewed exact IDs, `gemini-3.1-flash-lite` and `gemini-3.6-flash`. New models require allowlist review. |
| Operation/agent/tool | `gen_ai.operation.name` limited to chat/generate_content/invoke_agent/execute_tool; agent name only `opsledger`; tool names only the four fixed ADK tools. |
| Counters | `gen_ai.usage.input_tokens`, `.output_tokens`, `.total_tokens`, `.reasoning_tokens`, `.cache_read.input_tokens`, `gen_ai.request.max_tokens`, `opsledger.retry_attempts`, `opsledger.artificial_backoff_ms`; exact nonnegative integers <= 2,000,000. Booleans/floats/strings are rejected. |
| Retrieval/source/outcome | `opsledger.retrieval_mode` only bm25/vector/hybrid; `opsledger.source` only mock/live; `opsledger.outcome` only answered/refused/resolved/abstained/recovered/compensated/failed/escalated/rejected/pending. |
| Evaluation/security | Boolean `opsledger.eval.passed` and `opsledger.injection_refused`. No evaluation explanation or free-text security description. |
| Conversation correlation | Only UUID-form `CONV-<32 lowercase hex>` from `gen_ai.conversation.id` or ADK session attribute; SHA256 replaces the original value under `gen_ai.conversation.id`. |
| SQL run correlation | Only UUID-form `AR-<32 lowercase hex>` from explicitly supplied `opsledger.run_id`; SHA256 becomes `opsledger.run_hash`. This SQL-to-ADK enrichment is not wired yet. |
| Failure | Status code only. Status descriptions, exception messages/stack traces and all span events are removed. |

Nothing else passes. Specifically excluded: user/assistant messages, system instructions,
private model reasoning/thought parts, serialized ADK request/response fields, tool
arguments/results/definitions, notes, queries/retrieved policy text, raw account/order/
approval/operation/payment IDs, money, currency, emails, names, addresses, authorization
headers, capability tokens, environment variables, API credentials, arbitrary attributes,
events, span links and instrumentation metadata supplied by another component.

These correlation hashes are pseudonymous, not a claim of anonymization. OTel IDs can
still be correlated. After activation the HTTPS ingest service would necessarily see
the server's network address, request timing and project token for authentication.
The token belongs only in the server HTTP authorization header, never span attributes.
Approve the project, region, retention and access controls before any real data leaves.

ADK can serialize messages/tool data under `gcp.vertex.agent.*` and GenAI content fields
when content capture is enabled. A generic privacy denylist is insufficient as our only
boundary. The adapter drops all such fields, and strips entire events and status text.
The real synthetic SDK probe used default elision and did not observe serialized content;
separate adversarial synthetic spans deliberately supplied those fields and verified removal.

## Exact packages and sources for review

Existing versions were inspected with `importlib.metadata`; the proposed missing
versions were checked through public PyPI version metadata without installing anything.
The ADK requirement caps OpenTelemetry API/SDK at 1.45.2, so exporter families must align.

| Package | Reviewed version | Current state/source |
| --- | --- | --- |
| `google-adk` | 2.17.1 | Installed/locked; [official source](https://github.com/google/adk-python/tree/v2.17.1) |
| `google-genai` | 3.12.0 | Installed/locked; [official source](https://github.com/googleapis/python-genai) |
| `posthog` | 8.21.1 | Installed optional Phase 5 dependency; [PyPI](https://pypi.org/project/posthog/8.21.1/), [official source](https://github.com/PostHog/posthog-python) |
| `opentelemetry-api` / `opentelemetry-sdk` | 1.45.2 each | Installed/locked through ADK; [official source](https://github.com/open-telemetry/opentelemetry-python/tree/v1.45.2) |
| `opentelemetry-semantic-conventions` | 0.66b2 | Installed/locked through SDK |
| `opentelemetry-exporter-otlp-proto-http` | 1.45.2 | **Missing**; proposed official HTTP transport, [PyPI](https://pypi.org/project/opentelemetry-exporter-otlp-proto-http/1.45.2/) |
| `opentelemetry-exporter-otlp-proto-common` | 1.45.2 | Missing transitive requirement; [PyPI](https://pypi.org/project/opentelemetry-exporter-otlp-proto-common/1.45.2/) |
| `opentelemetry-proto` | 1.45.2 | Missing transitive requirement; [PyPI](https://pypi.org/project/opentelemetry-proto/1.45.2/) |
| `opentelemetry-exporter-http-transport[requests]` | 0.66b2 | Missing transitive requirement; [PyPI](https://pypi.org/project/opentelemetry-exporter-http-transport/0.66b2/) |
| `opentelemetry-exporter-otlp-common` | 0.66b2 | Missing transitive requirement; [PyPI](https://pypi.org/project/opentelemetry-exporter-otlp-common/0.66b2/) |
| `googleapis-common-protos` | 1.76.0 | Missing compatible metadata candidate; [PyPI](https://pypi.org/project/googleapis-common-protos/1.76.0/), [official source](https://github.com/googleapis/google-cloud-python/tree/main/packages/googleapis-common-protos) |
| `protobuf` / `requests` / `typing-extensions` | 7.37.1 / 2.34.2 / 4.16.0 | Already installed/locked; transport metadata accepts these versions |

The other proposed OpenTelemetry transport packages come from the same official
[OpenTelemetry Python repository](https://github.com/open-telemetry/opentelemetry-python).
These are a proposed dependency set, not a successful resolver/install or compatibility
claim for an uninstalled transport. Re-run vulnerability checks, resolve exact hashes and
review the lock diff only after installation is authorized. No dependency or lockfile was
changed for this follow-up. Existing Phase 5 Pillow exposure remains documented separately.

The PostHog helper option is `posthog[otel]==8.21.1`; its extra requires the SDK and HTTP
exporter. It exposes `PostHogSpanProcessor` and `PostHogTraceExporter`. The latter can sit
behind this filter and a batch processor. The proposed bounded path below instead uses
the official direct OTLP/HTTP route, which permits explicit per-exporter timeout settings.
It does not require the PostHog TypeScript plugin, a gRPC exporter, OpenAI instrumentation
or `google-adk[all]`/`google-adk[otel]` broad instrumentation extras. The existing manual
PostHog SDK may remain available for separately reviewed experiments/outcome events.

## Concrete future configuration, not configured now

After review, use a dedicated project token from the approved PostHog project, stored
server-side in `POSTHOG_PROJECT_API_KEY` through the deployment secret manager or ignored
local `.env`. It is a project ingestion token, not a personal management key or Gemini
inference key. Choose the project's actual US/EU ingest host; do not send a token to a
different origin. No credential is needed for the synthetic tests.

Proposed trace endpoint: the approved HTTPS ingest origin plus `/i/v0/ai/otel`.
Authentication is `Authorization: Bearer <project ingestion token>`, over OTLP/HTTP
protobuf, with a one-second transport timeout and no console exporter. A global
`OTEL_EXPORTER_OTLP_ENDPOINT` would append `/v1/traces` and is inappropriate for this
signal-specific path. Prefer explicit exporter parameters so existing tracing settings
are not changed for other destinations.

The future pipeline, **not instantiated here**, is:

```text
Existing owned SDK TracerProvider
  + existing processors untouched
  + MetadataOnlyProcessor
      -> bounded BatchSpanProcessor (queue 100, batch 20, delay 5000 ms)
          -> official OTLPSpanExporter (approved endpoint/header, timeout 1 second)
```

An already configured SDK provider gets one appended processor. If there is only a proxy,
the deployment owner must initialize a provider once before the first Runner; never
replace an unknown provider or initialize one per request. Activation wiring must be
idempotent per worker, close only its own processor and preserve all SQL/local tracing.
The current application does neither initialization nor attachment for this review.
SDK/transport retry and shutdown timing still need staging validation after installation.

Proposed metrics-only data capture settings for that later review:

```dotenv
# REVIEW PLAN ONLY: not added to the local environment, no export enabled.
POSTHOG_ENABLED=false
OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false
ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false
ADK_CAPTURE_MCP_HTTP_BODIES=false
```

Leave HTTP header/body capture and OTel log exporters unconfigured. Do not export raw
SDK GenAI message log records. The allowlist copy remains the decisive boundary even if
an inherited capture flag or future SDK behavior changes. This prototype exports no cost
or citation metadata; separately reviewed curated events can carry correctly labeled
cost/evaluation/citation metrics after avoiding duplicate generation counting.

## Actual synthetic verification

```powershell
.venv/Scripts/python.exe -m pytest backend/tests/test_otel_review.py -q -W error
```

Observed focused result: **14 passed in 3.65s**, exit 0. Network calls are forbidden in
the adapter tests. The native ADK probe uses a fresh child interpreter with a private
provider, scripted model and in-memory exporters; it does not touch application tracing,
credentials or business data. Its observed result was **3 raw spans / 3 sanitized spans**,
with only `gen_ai.agent.name` and `gen_ai.operation.name` in the copied attributes and
all events removed. Unreviewed scripted-model names and non-UUID synthetic session IDs
were correctly omitted. No real model request or external telemetry request was made.

Other cases verify token validation, non-AI filtering, fixed tools/outcomes, hashed IDs,
parent IDs with empty trace state, exact resource stripping, exception isolation and
preservation of the original processor's data and the parent global tracer provider.

The final **combined** backend suite, including all Phase 5 and review cases, exited 0:

```text
528 passed in 172.90s (0:02:52)
```

Ruff reported `All checks passed!`; formatting reported `94 files already formatted`.
Dependency compatibility still checked the same 83 packages successfully. Documentation
links/fences were validated, configured secret values were absent from source/docs and
49 Phase 5 verification artifacts, and CodeGraph found no circular imports. The Phase 5
frontend type-check/build and npm audit results are preserved in its verification record;
this follow-up changes no frontend source. The OTel HTTP exporter remains uninstalled.

Actual test development failures were an incorrect InstrumentationScope import path
(corrected to the installed SDK API), Windows asyncio's internal socketpair initialization
under a blanket network block (initialize the local event loop first), and an assumption
that default SDK spans contained serialized content (removed after observing default
elision; adversarial content remains explicitly tested in synthetic spans).

## Remaining review and activation steps

1. Approve this metadata allowlist, pseudonymous correlation, project/region, retention,
   access controls, and whether cost/citation/outcome metrics need a separate data scope.
2. Authorize the missing transport packages, exact hash-lock change and security scan.
   Verify the official helper or direct OTLP route using only synthetic staging spans.
3. Approve server-side token provisioning; then implement inactive-by-default, owned
   provider attachment and per-turn SQL-run correlation. Preserve financial safeguards.
4. Decide whether to disable overlapping manual generation/span events while OTel is
   active, so tokens, cost and evaluation denominators are counted once. Retain scoped
   SQL audits and local deterministic evaluations as authoritative.
5. With explicit permission, send one synthetic trace, verify HTTP acceptance and actual
   PostHog UI trace/generation/session mapping, inspect the received payload, test outages,
   bounded buffering/flush/retries and worker lifecycle, then separately approve ongoing
   metadata-only export. Do not equate a local queue call with confirmed ingestion.

No real delivery, PostHog parser compatibility, complete hierarchy, token mapping, project
authentication or production performance is claimed by these local synthetic tests.
Review preparation is complete; activation remains deliberately outside this pass.

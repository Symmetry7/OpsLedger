import { useEffect, useState, type FormEvent } from "react";
import {
  api,
  errorText,
  money,
  readable,
  type Chat,
  type Eligibility,
  type Evidence,
  type Json,
  type Ledger,
  type Metadata,
  type Order,
  type OrderDetail,
  type Policy,
  type PolicySummary,
  type Proposal,
  type Search,
  type Session,
  type Trace,
} from "./api";
import {
  Breakdown,
  ErrorNotice,
  Icon,
  Source,
  Status,
  TraceTimeline,
} from "./components";
import { ProductImage } from "./ProductImage";
import { parseOrderReference } from "./orderIds";

function useRemote<T>(path: string | null, version = 0) {
  const [data, setData] = useState<T>(),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(false);
  useEffect(() => {
    setData(undefined);
    setError("");
    if (!path) return;
    const abort = new AbortController();
    setLoading(true);
    api<T>(path, { signal: abort.signal })
      .then(setData)
      .catch((e) => {
        if (!abort.signal.aborted) setError(errorText(e));
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [path, version]);
  return { data, error, loading };
}
function State({ error, loading }: { error: string; loading: boolean }) {
  return error ? (
    <ErrorNotice>{error}</ErrorNotice>
  ) : loading ? (
    <p role="status" className="ops-empty">
      Loading backend records…
    </p>
  ) : null;
}

function Orders({
  metadata,
  version,
  ask,
}: {
  metadata: Metadata | null;
  version: number;
  ask: (o: Order) => void;
}) {
  const {
    data: orders,
    error,
    loading,
  } = useRemote<Order[]>("/api/orders?limit=100", version);
  const [query, setQuery] = useState(""),
    [status, setStatus] = useState(""),
    [tier, setTier] = useState(""),
    [region, setRegion] = useState(""),
    [selected, setSelected] = useState<string | null>(null);
  const detail = useRemote<OrderDetail>(
    selected ? `/api/orders/${encodeURIComponent(selected)}` : null,
    version,
  );
  const [condition, setCondition] = useState("unknown"),
    [reason, setReason] = useState("return"),
    [eligibility, setEligibility] = useState<Eligibility | null>(null),
    [checking, setChecking] = useState(false),
    [checkError, setCheckError] = useState("");
  useEffect(() => {
    setEligibility(null);
    setCondition("unknown");
    setCheckError("");
  }, [selected, version]);
  const visible = orders?.filter(
    (o) =>
      `${o.id} ${o.product_name} ${o.account_id}`
        .toLowerCase()
        .includes(
          (parseOrderReference(query).orderId ?? query).toLowerCase(),
        ) &&
      (!status || o.status === status) &&
      (!region || o.region === region) &&
      (!tier ||
        metadata?.accounts.find((a) => a.id === o.account_id)?.tier === tier),
  );
  async function check(e: FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setChecking(true);
    setCheckError("");
    try {
      setEligibility(
        await api<Eligibility>("/api/refund-eligibility", {
          method: "POST",
          body: {
            order_id: selected,
            reason,
            merchandise_condition: condition,
          },
        }),
      );
    } catch (e) {
      setCheckError(errorText(e));
    } finally {
      setChecking(false);
    }
  }
  return (
    <>
      <div className="ops-section-heading">
        <div>
          <h3>Order Ledger</h3>
          <p>Browse products, track shipments and inspect order details.</p>
        </div>
        <span className="ops-muted">
          {visible?.length ?? "—"} {visible?.length === 1 ? "order" : "orders"}
        </span>
      </div>
      <div className="ops-filters">
        <label className="ops-search">
          Search orders
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Order, product or account"
            type="search"
          />
        </label>
        <label>
          Status
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            {["delivered", "shipped", "cancelled"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
        <label>
          Tier
          <select value={tier} onChange={(e) => setTier(e.target.value)}>
            <option value="">All tiers</option>
            {["standard", "premium", "enterprise"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
        <label>
          Region
          <select value={region} onChange={(e) => setRegion(e.target.value)}>
            <option value="">All regions</option>
            {[...new Set(orders?.map((o) => o.region))].sort().map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
      </div>
      <State error={error} loading={loading} />
      <div className="ops-table-wrap ops-product-table">
        <table>
          <caption className="sr-only">
            Synthetic orders from the backend
          </caption>
          <thead>
            <tr>
              <th>Order / product</th>
              <th className="ops-hide-phone">Account / tier</th>
              <th>Delivery</th>
              <th>Total</th>
            </tr>
          </thead>
          <tbody>
            {visible?.map((o) => (
              <tr key={o.id} data-selected={selected === o.id}>
                <td>
                  <div className="ops-product-cell">
                    <ProductImage name={o.product_name} />
                    <div>
                      <strong className="ops-product-name">
                        {o.product_name}
                      </strong>
                      <small className="ops-product-mobile-meta">
                        {metadata?.accounts.find((a) => a.id === o.account_id)
                          ?.tier ?? "Tier unavailable"}{" "}
                        · {o.region}
                      </small>
                      <button
                        className="ops-text-button"
                        onClick={() => setSelected(o.id)}
                      >
                        <code>{o.id}</code>
                      </button>
                    </div>
                  </div>
                </td>
                <td className="ops-hide-phone">
                  <code>{o.account_id}</code>
                  <small>
                    {metadata?.accounts.find((a) => a.id === o.account_id)
                      ?.tier ?? "Unavailable"}{" "}
                    · {o.region}
                  </small>
                </td>
                <td>
                  <Status value={o.status} />
                </td>
                <td>{money(o.total_minor, o.currency)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {visible?.length === 0 && (
        <p className="ops-empty">
          No orders match these filters. Try another product, order ID or
          filter.
        </p>
      )}
      <State error={detail.error} loading={detail.loading} />
      {detail.data && (
        <section className="card ops-detail">
          <ProductImage
            key={detail.data.product_name}
            name={detail.data.product_name}
            large
          />
          <div className="card__top">
            <h3 className="card__title">{detail.data.product_name}</h3>
            <button
              className="ops-text-button"
              onClick={() => ask(detail.data!)}
            >
              Ask agent <Icon name="chevron" />
            </button>
          </div>
          <code>{detail.data.id}</code>
          <dl className="ops-facts">
            <div>
              <dt>Customer / tier</dt>
              <dd>
                {detail.data.account.name} · {detail.data.account.tier}
              </dd>
            </div>
            <div>
              <dt>Purchased</dt>
              <dd>
                {new Date(detail.data.purchased_at).toLocaleDateString()} ·{" "}
                {detail.data.region}
              </dd>
            </div>
            <div>
              <dt>Shipment</dt>
              <dd>
                {detail.data.shipments
                  .map((s) => `${readable(s.status)} · ${s.carrier}`)
                  .join(", ") || "No verified shipment"}
              </dd>
            </div>
            <div>
              <dt>Verified defect</dt>
              <dd>{detail.data.is_defective ? "Yes" : "No"}</dd>
            </div>
            <div>
              <dt>Historical refunds</dt>
              <dd>
                {detail.data.refunds
                  .map((r) => `${money(r.amount_minor, r.currency)} · ${r.id}`)
                  .join(", ") || "None"}
              </dd>
            </div>
          </dl>
          <details className="ops-notes">
            <summary>Customer notes · untrusted data</summary>
            <p>{detail.data.customer_notes || "No customer notes."}</p>
          </details>
          <form className="ops-eligibility" onSubmit={check}>
            <h4>Read-only eligibility check</h4>
            <div className="ops-filters">
              <label>
                Request
                <select
                  value={reason}
                  onChange={(e) => {
                    setReason(e.target.value);
                    setEligibility(null);
                  }}
                >
                  {["return", "defect", "cancellation"].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              <label>
                Declared condition
                <select
                  value={condition}
                  onChange={(e) => {
                    setCondition(e.target.value);
                    setEligibility(null);
                  }}
                >
                  {["unknown", "unused", "used"].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              <button className="btn btn--glass btn--sm" disabled={checking}>
                {checking ? "Checking…" : "Check eligibility"}
              </button>
            </div>
          </form>
          {checkError && <ErrorNotice>{checkError}</ErrorNotice>}
          {eligibility && (
            <div className="ops-result">
              <Status value={eligibility.status} />
              <p>{eligibility.summary}</p>
              {eligibility.financial && (
                <Breakdown financial={eligibility.financial} />
              )}
              {eligibility.missing_evidence.map((v) => (
                <p key={v}>{v}</p>
              ))}
              {eligibility.citations.map((c) => (
                <Source key={c.citation} id={c.citation} />
              ))}
              <p className="ops-muted">
                Next action: {readable(eligibility.next_action)}. This check
                does not create an approval or refund.
              </p>
            </div>
          )}
        </section>
      )}
    </>
  );
}

function RefundLedger({
  version,
  proposal,
}: {
  version: number;
  proposal: Proposal | null;
}) {
  const { data, error, loading } = useRemote<Ledger[]>(
    "/api/ui/refund-ledger?limit=100",
    version,
  );
  const [query, setQuery] = useState("");
  return (
    <>
      <div className="ops-section-heading">
        <div>
          <h3>Refund Ledger</h3>
          <p>Review refund history, payment outcomes and approval records.</p>
        </div>
      </div>
      {proposal && (
        <div className="ops-summary">
          <h4>
            Current proposal · <Status value={proposal.status} />
          </h4>
          <Breakdown financial={proposal.financial} />
          <p>
            <code>{proposal.operation_id}</code>
          </p>
          <p className="ops-muted">
            Approval and execution remain bound to this proposal.
          </p>
        </div>
      )}
      <label className="ops-field">
        Find a refund
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Order, refund or operation ID"
        />
      </label>
      <State error={error} loading={loading} />
      <div className="ops-table-wrap">
        <table>
          <caption className="sr-only">
            Refund ledger with approvals and execution references
          </caption>
          <thead>
            <tr>
              <th>Refund / order</th>
              <th>Amount</th>
              <th>Approval / execution</th>
            </tr>
          </thead>
          <tbody>
            {data
              ?.filter((r) =>
                `${r.refund_id} ${r.order_id} ${r.operation_id}`
                  .toLowerCase()
                  .includes(query.toLowerCase()),
              )
              .map((r) => (
                <tr key={r.refund_id}>
                  <td>
                    <code>{r.order_id}</code>
                    <details>
                      <summary className="ops-muted">References</summary>
                      <dl className="ops-reference-list">
                        <dt>Refund</dt>
                        <dd>
                          <code>{r.refund_id}</code>
                        </dd>
                        <dt>Operation</dt>
                        <dd>
                          <code>{r.operation_id}</code>
                        </dd>
                        <dt>Idempotency record</dt>
                        <dd>
                          <code>
                            {r.idempotency_reference ?? "Unavailable"}
                          </code>{" "}
                          · {r.idempotency_status}
                        </dd>
                        <dt>Recovery / reconciliation</dt>
                        <dd>
                          {r.recovery_phase
                            ? readable(r.recovery_phase)
                            : "Historical import · no live recovery state"}
                        </dd>
                        <dt>Recorded</dt>
                        <dd>{new Date(r.created_at).toLocaleString()}</dd>
                      </dl>
                    </details>
                  </td>
                  <td>{money(r.amount_minor, r.currency)}</td>
                  <td>
                    <Status value={r.approval_state} />
                    <small>{readable(r.execution_status)}</small>
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      {data?.length === 0 && (
        <p className="ops-empty">No refund has been recorded.</p>
      )}
    </>
  );
}

function Policies({
  metadata,
  version,
}: {
  metadata: Metadata | null;
  version: number;
}) {
  const inventory = useRemote<PolicySummary[]>("/api/policies"),
    orders = useRemote<Order[]>("/api/orders?limit=100");
  const [selected, setSelected] = useState<string | null>(null),
    doc = useRemote<Policy>(selected ? `/api/policies/${selected}` : null);
  const [query, setQuery] = useState(""),
    [mode, setMode] = useState("hybrid"),
    [order, setOrder] = useState(""),
    [result, setResult] = useState<Search | null>(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(false);
  useEffect(() => {
    setResult(null);
  }, [version]);
  async function search(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    setResult(null);
    try {
      let context: Record<string, Json> = {
        as_of: metadata?.server_date ?? new Date().toISOString().slice(0, 10),
      };
      if (order) {
        const d = await api<OrderDetail>(`/api/orders/${order}`);
        context = {
          ...context,
          purchased_on: d.purchased_at.slice(0, 10),
          region: d.region,
          tier: d.account.tier,
          status: d.status,
          defective: d.is_defective,
          order_id: d.id,
          chaos_mode: false,
        };
      }
      setResult(
        await api<Search>("/api/policies/search", {
          method: "POST",
          body: { query, mode, top_k: 5, context },
        }),
      );
    } catch (e) {
      setError(errorText(e));
    } finally {
      setLoading(false);
    }
  }
  return (
    <>
      <div className="ops-section-heading">
        <div>
          <h3>Policy Explorer</h3>
          <p>Explore the business rules behind every support decision.</p>
        </div>
      </div>
      <form onSubmit={search} className="ops-policy-search">
        <label className="ops-field">
          Search policy sections
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="For example, restocking fee"
            required
            maxLength={1000}
          />
        </label>
        <div className="ops-filters">
          <label>
            Retrieval
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              {["vector", "hybrid"].map((v) => (
                <option
                  key={v}
                  value={v}
                  disabled={!metadata?.retrieval_modes.includes(v)}
                >
                  {v === "hybrid" ? "Hybrid RRF" : "Vector Search"}
                  {!metadata?.retrieval_modes.includes(v)
                    ? " · not configured"
                    : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            Verified order context
            <select value={order} onChange={(e) => setOrder(e.target.value)}>
              <option value="">No order context</option>
              {orders.data?.map((o) => (
                <option key={o.id}>{o.id}</option>
              ))}
            </select>
          </label>
          <button
            className="btn btn--glass btn--sm"
            disabled={
              !query.trim() ||
              loading ||
              !metadata?.retrieval_modes.includes(mode)
            }
          >
            {loading ? "Searching…" : "Search"}
          </button>
        </div>
      </form>
      {!metadata?.retrieval_modes.length && (
        <p role="status" className="ops-notice">
          Policy search is unavailable. The policy documents remain available
          below; please retry when the backend is ready.
        </p>
      )}
      <State error={error} loading={loading} />
      {result && (
        <section className="ops-result">
          <Status value={result.status} />
          {result.retrieval_source === "offline_test_double" && (
            <p className="ops-muted">
              Explicit offline retrieval fixture · semantic quality is not
              measured here.
            </p>
          )}
          <p className="ops-muted">
            {readable(result.recommendation)} · {result.retrieval_mode}. Ranking
            is not policy authority.
          </p>
          {result.status === "insufficient_evidence" && (
            <p>
              No sufficient evidence was found. The system will not invent a
              policy answer.
            </p>
          )}
          {result.decisions.map((d) => (
            <div className="ops-rule" key={d.key}>
              <h4>
                {readable(d.key)} · {d.status}
              </h4>
              <p>{d.reason}</p>
              {d.status === "resolved" && (
                <p>
                  Backend rule value: <code>{JSON.stringify(d.value)}</code>
                </p>
              )}
              {d.missing_fields.length > 0 && (
                <p>Missing evidence: {d.missing_fields.join(", ")}</p>
              )}
              {d.citations.map((c) => (
                <Source key={c} id={c} />
              ))}
              {d.superseded_citations.length > 0 && (
                <p className="ops-muted">
                  Partially superseded: {d.superseded_citations.join(", ")}.
                  Unrelated provisions remain in force.
                </p>
              )}
            </div>
          ))}
          <h4>Ranked citations</h4>
          {[...result.results, ...result.supporting_sections].map((h, i) => (
            <div className="ops-hit" key={h.citation}>
              <p className="ops-muted">
                {i < result.results.length
                  ? `Rank ${i + 1}`
                  : "Precedence support"}{" "}
                · score {h.relevance_score.toFixed(6)}
              </p>
              <Source id={h.citation} citation={h} />
            </div>
          ))}
        </section>
      )}
      <h4 className="ops-subheading">Policy documents</h4>
      <State error={inventory.error} loading={inventory.loading} />
      <ul className="ops-document-list">
        {inventory.data?.map((p) => (
          <li key={p.document_id}>
            <button
              className="ops-document-button"
              onClick={() =>
                setSelected(selected === p.document_id ? null : p.document_id)
              }
              aria-expanded={selected === p.document_id}
            >
              <span>
                {p.title}
                <small>
                  {p.document_id} · v{p.version} · {p.effective_date}
                </small>
              </span>
              <Icon name="chevron" />
            </button>
            {selected === p.document_id && (
              <>
                <State error={doc.error} loading={doc.loading} />
                {doc.data?.sections.map((s) => (
                  <section className="ops-policy-section" key={s.section_id}>
                    <h4>
                      {s.section_id} · {s.title}
                    </h4>
                    <p>{s.text}</p>
                    {s.rule && (
                      <p className="ops-muted">
                        Rule: {s.rule.key} · priority {s.rule.priority}
                        {s.rule.supersedes.length
                          ? ` · explicitly supersedes ${s.rule.supersedes.join(", ")}`
                          : ""}
                      </p>
                    )}
                    <code>
                      {p.document_id}@{p.version}#{s.section_id}
                    </code>
                  </section>
                ))}
              </>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}

function Traces({
  trace,
  session,
  proposal,
  version,
}: {
  trace: Trace | null;
  session: Session | null;
  proposal: Proposal | null;
  version: number;
}) {
  const [audit, setAudit] = useState<Trace | null>(null),
    [error, setError] = useState("");
  useEffect(() => {
    setAudit(null);
    setError("");
    if (!session || !proposal) return;
    const abort = new AbortController();
    api<{ events: Record<string, Json>[] }>(
      `/api/operations/${proposal.operation_id}/trace?limit=200`,
      { session, signal: abort.signal },
    )
      .then((a) =>
        setAudit({
          run_id: proposal.operation_id,
          status: "audit",
          events: a.events,
        }),
      )
      .catch((e) => {
        if (!abort.signal.aborted) setError(errorText(e));
      });
    return () => abort.abort();
  }, [session?.session_id, proposal?.operation_id, version]);
  return (
    <>
      <div className="ops-section-heading">
        <div>
          <h3>Execution Traces</h3>
          <p>
            Understand how the agent retrieves evidence, executes tools and
            handles failures.
          </p>
        </div>
      </div>
      <h4>Agent tools and retrieval</h4>
      {trace && <code className="ops-run-id">{trace.run_id}</code>}
      <TraceTimeline trace={trace} />
      <h4 className="ops-subheading">
        Approval, state transitions and recovery
      </h4>
      {error && <ErrorNotice>{error}</ErrorNotice>}
      <TraceTimeline trace={audit} />
    </>
  );
}

function Analytics({
  metadata,
  response,
}: {
  metadata: Metadata | null;
  response: Chat | null;
}) {
  const { data, error, loading } = useRemote<Evidence>("/api/ui/evidence");
  return (
    <>
      <div className="ops-section-heading">
        <div>
          <h3>Evaluations & Analytics</h3>
          <p>Recorded verification evidence. No synthetic live counters.</p>
        </div>
      </div>
      <State error={error} loading={loading} />
      {data && (
        <>
          <p className="ops-muted">{data.provenance}</p>
          <p className="ops-label">
            Stabilization snapshot · {data.backend_tests_passed} backend tests
            passed
          </p>
          {data.evaluations.map((e) => (
            <section className="ops-evaluation" key={e.label}>
              <h4>{e.label}</h4>
              <p>
                <Status value={e.source} /> {e.passed}/{e.total} passed ·{" "}
                {e.complete_suite
                  ? "complete mandatory dataset"
                  : "selected cases only"}
              </p>
              <p className="ops-muted">
                {e.model} · {e.recorded_on} · {e.infrastructure_failed}{" "}
                infrastructure failures · {e.blocked} blocked
              </p>
              <div className="ops-table-wrap">
                <table>
                  <caption className="sr-only">{e.label} by category</caption>
                  <thead>
                    <tr>
                      <th>Category</th>
                      <th>Passed / selected</th>
                      <th>Blocked</th>
                    </tr>
                  </thead>
                  <tbody>
                    {e.groups.map((g) => (
                      <tr key={g.category}>
                        <td>{readable(g.category)}</td>
                        <td>
                          {g.passed}/{g.total}
                        </td>
                        <td>{g.blocked}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ))}
          <h4 className="ops-subheading">
            Historical retrieval comparison · fixed 20 queries
          </h4>
          <div className="ops-table-wrap">
            <table>
              <caption className="sr-only">
                Measured retrieval comparison
              </caption>
              <thead>
                <tr>
                  <th>Mode</th>
                  <th>Passed</th>
                  <th>p50 / p95</th>
                </tr>
              </thead>
              <tbody>
                {data.retrieval.map((r) => (
                  <tr key={r.mode}>
                    <td>{r.mode.toUpperCase()}</td>
                    <td>
                      {r.passed}/{r.total}
                    </td>
                    <td>
                      {r.p50_ms.toFixed(3)} / {r.p95_ms.toFixed(3)} ms
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h4 className="ops-subheading">Recorded live-model usage</h4>
          <dl className="ops-facts">
            {Object.entries(data.model_usage).map(([k, v]) => (
              <div key={k}>
                <dt>{readable(k)}</dt>
                <dd>{v === null ? "Not reported" : String(v)}</dd>
              </div>
            ))}
          </dl>
          <details className="ops-notes">
            <summary>Measurement limitations</summary>
            {data.limitations.map((v) => (
              <p key={v}>{v}</p>
            ))}
          </details>
        </>
      )}
      {response && (
        <>
          <h4 className="ops-subheading">Current ticket · backend usage</h4>
          <pre>{JSON.stringify(response.ticket_usage, null, 2)}</pre>
          <p className="ops-muted">
            Last chat: {response.duration_ms.toFixed(1)} ms. Unknown usage is
            not zero; monetary estimates are not billing.
          </p>
        </>
      )}
    </>
  );
}

export default function Library({
  metadata,
  version,
  refresh,
  proposal,
  session,
  trace,
  response,
  ask,
}: {
  metadata: Metadata | null;
  version: number;
  refresh: () => void;
  proposal: Proposal | null;
  session: Session | null;
  trace: Trace | null;
  response: Chat | null;
  ask: (o: Order) => void;
}) {
  const [tab, setTab] = useState("Orders");
  return (
    <>
      <nav aria-label="Ledger sections" className="ops-tabs">
        {[
          "Orders",
          "Refund Ledger",
          "Policy Explorer",
          "Execution Traces",
          "Analytics",
        ].map((t) => (
          <button
            key={t}
            aria-current={tab === t ? "page" : undefined}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
        <button
          className="ops-icon-button"
          aria-label="Refresh backend data"
          onClick={refresh}
        >
          <Icon name="refresh" />
        </button>
      </nav>
      <div className="ops-library-content">
        {tab === "Orders" ? (
          <Orders metadata={metadata} version={version} ask={ask} />
        ) : tab === "Refund Ledger" ? (
          <RefundLedger version={version} proposal={proposal} />
        ) : tab === "Policy Explorer" ? (
          <Policies metadata={metadata} version={version} />
        ) : tab === "Execution Traces" ? (
          <Traces
            trace={trace}
            session={session}
            proposal={proposal}
            version={version}
          />
        ) : (
          <Analytics metadata={metadata} response={response} />
        )}
      </div>
    </>
  );
}

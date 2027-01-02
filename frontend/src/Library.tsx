import { useEffect, useState, useRef, type FormEvent } from "react";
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
  type RefundRequest,
  type Search,
  type Session,
  type Trace,
} from "./api";
import {
  Breakdown,
  displayDate,
  ErrorNotice,
  Icon,
  Source,
  Status,
  TraceTimeline,
} from "./components";
import { ProductImage } from "./ProductImage";
import { parseOrderReference } from "./orderIds";

function useRemote<T>(
  path: string | null,
  version = 0,
  session?: Session | null,
) {
  const [data, setData] = useState<T>(),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(false);
  useEffect(() => {
    setData(undefined);
    setError("");
    if (!path) return;
    const abort = new AbortController();
    setLoading(true);
    api<T>(path, { signal: abort.signal, session })
      .then((result) => {
        if (!abort.signal.aborted) setData(result);
      })
      .catch((e) => {
        if (!abort.signal.aborted) setError(errorText(e));
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [path, version, session?.conversation_id]);
  return { data, error, loading };
}
function State({ error, loading }: { error: string; loading: boolean }) {
  return error ? (
    <ErrorNotice>{error}</ErrorNotice>
  ) : loading ? (
    <p role="status" className="ops-empty">
      Loading records…
    </p>
  ) : null;
}

const missingEvidenceLabels: Record<string, string> = {
  request_date_on_or_after_purchase_and_not_in_future: "A valid request date",
  supported_verified_order_facts: "Verified order details",
  existing_operation_reconciliation: "Confirmation of the existing refund",
  staff_verified_cancellation_settlement: "Staff confirmation of cancellation",
  consistent_completed_shipment_timestamps: "A verified shipment date",
  staff_verified_defect: "Staff inspection of the reported defect",
  customer_reported_merchandise_condition: "Item condition",
};

function Orders({
  metadata,
  version,
  ask,
  review,
  session,
}: {
  metadata: Metadata | null;
  version: number;
  ask: (o: Order) => void;
  review: (o: Order, body: RefundRequest) => void;
  session: Session | null;
}) {
  const [query, setQuery] = useState(""),
    [status, setStatus] = useState(""),
    [tier, setTier] = useState(""),
    [region, setRegion] = useState(""),
    [page, setPage] = useState(0),
    [selected, setSelected] = useState<string | null>(null);
  const scoped = Boolean(session?.account_id);
  const pageSize = scoped ? 25 : 50;
  const filters = new URLSearchParams({
    limit: String(pageSize),
    offset: String(page * pageSize),
  });
  if (status) filters.set("status", status);
  if (scoped && region) filters.set("region", region);
  if (scoped && query.trim())
    filters.set(
      "q",
      (parseOrderReference(query).orderId ?? query).trim().slice(0, 100),
    );
  const path = scoped
    ? "/api/conversations/" + session?.conversation_id + "/orders"
    : "/api/orders";
  const {
    data: orders,
    error,
    loading,
  } = useRemote<Order[]>(
    path + "?" + filters,
    version,
    scoped ? session : null,
  );
  const detail = useRemote<OrderDetail>(
    selected ? `/api/orders/${encodeURIComponent(selected)}` : null,
    version,
  );
  const [condition, setCondition] = useState("unknown"),
    [reason, setReason] = useState("return"),
    [eligibility, setEligibility] = useState<Eligibility | null>(null),
    [checking, setChecking] = useState(false),
    [checkError, setCheckError] = useState("");
  const quoteRevision = useRef(0);
  useEffect(() => {
    quoteRevision.current++;
    setChecking(false);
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
    const revision = ++quoteRevision.current;
    setChecking(true);
    setCheckError("");
    try {
      const result = await api<Eligibility>("/api/refund-eligibility", {
        method: "POST",
        body: { order_id: selected, reason, merchandise_condition: condition },
      });
      if (revision === quoteRevision.current) setEligibility(result);
    } catch (error) {
      if (revision === quoteRevision.current) setCheckError(errorText(error));
    } finally {
      if (revision === quoteRevision.current) setChecking(false);
    }
  }
  return (
    <>
      <div className="ops-section-heading">
        <div>
          <h3>Order Ledger</h3>
          <p>Find orders and check their shipment and refund status.</p>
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
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(0);
            }}
            placeholder="Order, product or account"
            type="search"
          />
        </label>
        <label>
          Status
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(0);
            }}
          >
            <option value="">All statuses</option>
            {["delivered", "shipped", "cancelled"].map((v) => (
              <option key={v} value={v}>
                {v.charAt(0).toUpperCase() + v.slice(1)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Tier
          <select
            value={tier}
            onChange={(e) => {
              setTier(e.target.value);
              setPage(0);
            }}
          >
            <option value="">All tiers</option>
            {["standard", "premium", "enterprise"].map((v) => (
              <option key={v} value={v}>
                {v.charAt(0).toUpperCase() + v.slice(1)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Region
          <select
            value={region}
            onChange={(e) => {
              setRegion(e.target.value);
              setPage(0);
            }}
          >
            <option value="">All regions</option>
            {[...new Set(metadata?.accounts.map((a) => a.region))]
              .sort()
              .map((v) => (
                <option key={v}>{v}</option>
              ))}
          </select>
        </label>
      </div>
      <State error={error} loading={loading} />
      <div className="ops-table-wrap ops-product-table">
        <table>
          <caption className="sr-only">Orders and shipment status</caption>
          <thead>
            <tr>
              <th>Order / product</th>
              <th className="ops-hide-phone">Account / tier</th>
              <th>Shipment</th>
              <th className="ops-amount">Total</th>
              {scoped && <th className="ops-amount">Refund</th>}
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {visible?.map((o) => (
              <tr key={o.id} data-selected={selected === o.id}>
                <td>
                  <div className="ops-product-cell">
                    <ProductImage name={o.product_name} sku={o.sku} />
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
                <td data-label="Shipment">
                  {readable(o.shipment_status ?? o.status)}
                </td>
                <td className="ops-amount" data-label="Total">
                  {money(o.total_minor, o.currency)}
                </td>
                {scoped && (
                  <td className="ops-amount" data-label="Refund">
                    {o.refund_amount_minor == null
                      ? "—"
                      : money(o.refund_amount_minor, o.currency)}
                  </td>
                )}
                <td data-label="Status">
                  <Status
                    value={
                      o.refund_amount_minor == null ? o.status : "refunded"
                    }
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {(page > 0 || orders?.length === pageSize) && (
        <nav className="ops-card-footer" aria-label="Order pages">
          <button
            className="ops-text-button"
            disabled={page === 0 || loading}
            onClick={() => setPage((v) => v - 1)}
          >
            Previous
          </button>
          <button
            className="ops-text-button"
            disabled={orders?.length !== pageSize || loading}
            onClick={() => setPage((v) => v + 1)}
          >
            Next
          </button>
        </nav>
      )}
      {visible?.length === 0 && (
        <p className="ops-empty">
          No orders match these filters. Try a different search or filter.
        </p>
      )}
      <State error={detail.error} loading={detail.loading} />
      {detail.data && (
        <section className="card ops-detail">
          <ProductImage
            key={detail.data.product_name}
            name={detail.data.product_name}
            sku={detail.data.sku}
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
                {displayDate(detail.data.purchased_at)} · {detail.data.region}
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
                    quoteRevision.current++;
                    setChecking(false);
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
                    quoteRevision.current++;
                    setChecking(false);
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
                <p key={v}>
                  Needed:{" "}
                  {missingEvidenceLabels[v] ?? "Additional verification"}
                </p>
              ))}
              {eligibility.citations.map((c) => (
                <Source key={c.citation} id={c.citation} />
              ))}
              {eligibility.status === "eligible" &&
                eligibility.financial &&
                detail.data && (
                  <button
                    className="ops-text-button"
                    onClick={() =>
                      review(detail.data!, {
                        order_id: detail.data!.id,
                        reason,
                        merchandise_condition: condition,
                      })
                    }
                  >
                    Review{" "}
                    {money(
                      eligibility.financial.eligible_refund_minor,
                      eligibility.financial.currency,
                    )}{" "}
                    refund <Icon name="chevron" />
                  </button>
                )}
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
  receiptId,
  back,
}: {
  version: number;
  proposal: Proposal | null;
  receiptId: string | null;
  back: () => void;
}) {
  const [copyNotice, setCopyNotice] = useState<{
    id: string;
    text: string;
  } | null>(null);
  async function copyReference(id: string) {
    try {
      await navigator.clipboard.writeText(id);
      setCopyNotice({ id, text: "Receipt reference copied." });
    } catch {
      setCopyNotice({
        id,
        text: "Couldn’t copy. You can select the reference above.",
      });
    }
  }
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const [retry, setRetry] = useState(0);
  const limit = 25;
  const filter = new URLSearchParams({
    limit: String(limit),
    offset: String(page * limit),
  });
  if (receiptId) filter.set("refund_id", receiptId);
  else if (query.trim()) filter.set("q", query.trim().slice(0, 100));
  const { data, error, loading } = useRemote<Ledger[]>(
    "/api/ui/refund-ledger?" + filter,
    version + retry,
  );
  return (
    <>
      <div className="ops-section-heading">
        <div>
          <h3>Refund Ledger</h3>
          <p>Confirmed refunds</p>
        </div>
        {receiptId && (
          <button className="ops-text-button" onClick={back}>
            Back to ticket
          </button>
        )}
      </div>
      {proposal?.status === "pending" && !receiptId && (
        <aside className="ops-summary">
          <h4>Pending refund review</h4>
          <Breakdown financial={proposal.financial} />
        </aside>
      )}
      {!receiptId && (
        <label className="ops-field">
          Find a refund
          <input
            type="search"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(0);
            }}
            placeholder="Order, refund or operation ID"
          />
        </label>
      )}
      {error ? (
        <div className="ops-notice" role="status">
          <p>
            {receiptId
              ? "Refund confirmed. Refresh ledger."
              : "The ledger couldn’t be loaded."}
          </p>
          <button
            className="ops-text-button"
            onClick={() => setRetry((v) => v + 1)}
          >
            Refresh ledger
          </button>
        </div>
      ) : (
        <State error="" loading={loading} />
      )}
      {!error && (
        <div className="ops-table-wrap">
          <table className="ops-refund-table">
            <caption className="sr-only">Confirmed refunds</caption>
            <thead>
              <tr>
                <th>Order / account</th>
                <th className="ops-amount">Refund</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {data?.map((r) => (
                <tr
                  key={r.refund_id}
                  data-highlighted={r.refund_id === receiptId}
                >
                  <td>
                    <code>{r.order_id}</code>
                    <small>{r.account_id}</small>
                    <details open={r.refund_id === receiptId || undefined}>
                      <summary className="ops-muted">Receipt details</summary>
                      <dl className="ops-reference-list">
                        <dt>Refund reference</dt>
                        <dd>
                          <code>{r.refund_id}</code>
                        </dd>
                        <dt>Recorded</dt>
                        <dd>{displayDate(r.created_at)}</dd>
                        <dt>Recovery</dt>
                        <dd>
                          {r.recovery_phase
                            ? readable(r.recovery_phase)
                            : "Historical refund"}
                        </dd>
                      </dl>
                      {navigator.clipboard && (
                        <button
                          className="ops-text-button"
                          onClick={() => void copyReference(r.refund_id)}
                        >
                          Copy receipt reference
                        </button>
                      )}
                      {copyNotice?.id === r.refund_id && (
                        <p role="status" className="ops-muted">
                          {copyNotice.text}
                        </p>
                      )}
                    </details>
                  </td>
                  <td className="ops-amount" data-label="Refund">
                    {money(r.amount_minor, r.currency)}
                  </td>
                  <td data-label="Status">
                    <Status value="refunded" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data?.length === 0 && (
        <p className="ops-empty">No refunds match this search.</p>
      )}
      {!receiptId && (page > 0 || data?.length === limit) && (
        <nav className="ops-card-footer" aria-label="Refund pages">
          <button
            className="ops-text-button"
            disabled={page === 0 || loading}
            onClick={() => setPage((v) => v - 1)}
          >
            Previous
          </button>
          <button
            className="ops-text-button"
            disabled={data?.length !== limit || loading}
            onClick={() => setPage((v) => v + 1)}
          >
            Next
          </button>
        </nav>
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
  review,
  receiptId,
  back,
}: {
  metadata: Metadata | null;
  version: number;
  refresh: () => void;
  proposal: Proposal | null;
  session: Session | null;
  trace: Trace | null;
  response: Chat | null;
  ask: (o: Order) => void;
  review: (o: Order, body: RefundRequest) => void;
  receiptId: string | null;
  back: () => void;
}) {
  const [tab, setTab] = useState(receiptId ? "Refund Ledger" : "Orders");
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
          <Orders
            metadata={metadata}
            version={version}
            ask={ask}
            review={review}
            session={session}
          />
        ) : tab === "Refund Ledger" ? (
          <RefundLedger
            version={version}
            proposal={proposal}
            receiptId={receiptId}
            back={back}
          />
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

import {
  money,
  readable,
  type Operation,
  type Receipt,
  type SupportOrder,
  type Trace,
} from "./api";
import { Icon, Status } from "./components";
import { ProductImage } from "./ProductImage";

export function OrderCard({
  order,
  checkPolicy,
}: {
  order: SupportOrder;
  checkPolicy: () => void;
}) {
  const date = new Intl.DateTimeFormat("en", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
  const milestones = [
    ...(order.purchased_at
      ? [{ label: "Placed", at: order.purchased_at }]
      : []),
    ...order.shipments.flatMap((shipment) =>
      [
        { label: "Shipped", at: shipment.shipped_at },
        { label: "Delivered", at: shipment.delivered_at },
        { label: "Cancelled", at: shipment.cancelled_at },
      ].filter((item) => item.at !== null),
    ),
  ];
  return (
    <section
      className="ops-order-card ops-order-summary"
      aria-label="Verified order"
    >
      <div className="ops-order-card-head">
        <ProductImage name={order.product_name} sku={order.sku} />
        <div>
          <h3>{order.product_name}</h3>
          <p>
            <code>{order.id}</code> · Qty {order.quantity}
          </p>
          <p>
            {order.account_tier && readable(order.account_tier) + " account"}{" "}
            <Status value={order.status} />
          </p>
        </div>
        <strong>
          {order.currency && money(order.total_minor, order.currency)}
        </strong>
      </div>
      {milestones.length > 0 && (
        <ol className="ops-milestones" aria-label="Shipment milestones">
          {milestones.map(({ label, at }, index) => (
            <li key={index}>
              <span>{label}</span>
              <time dateTime={at!}>{date.format(new Date(at!))}</time>
            </li>
          ))}
        </ol>
      )}
      <div className="ops-card-footer">
        <span className="ops-muted">
          {order.verified_defective ? "Defect verified" : ""}
        </span>
        <button className="ops-text-button" onClick={checkPolicy}>
          Check refund policy <Icon name="chevron" />
        </button>
      </div>
      {order.refunds.map((refund) => (
        <details key={refund.refund_id}>
          <summary>View refund details</summary>
          <p>
            {money(refund.amount_minor, refund.currency)} recorded on{" "}
            {date.format(new Date(refund.created_at))}
          </p>
        </details>
      ))}
    </section>
  );
}

const checkpointLabels: Record<string, string> = {
  "shipment.cancelled": "Shipment cancelled",
  "payment.timeout": "Payment service timed out",
  "refund.recorded": "Refund confirmed",
  "shipment.compensated": "Shipment restored",
  "operation.escalated": "Sent for staff review",
};

export function FinancialTimeline({ events }: { events: Trace["events"] }) {
  const checkpoints = events.filter(
    (event) =>
      typeof event.event_type === "string" &&
      checkpointLabels[event.event_type],
  );
  if (!checkpoints.some((event) => event.event_type !== "refund.recorded"))
    return null;
  return (
    <ol className="ops-financial-timeline" aria-label="Refund checkpoints">
      {checkpoints.map((event, i) => (
        <li key={i} data-warning={event.event_type === "payment.timeout"}>
          <span>{checkpointLabels[String(event.event_type)]}</span>
          {typeof event.created_at === "string" && (
            <time dateTime={event.created_at}>
              {new Intl.DateTimeFormat("en", {
                timeStyle: "medium",
                timeZone: "UTC",
              }).format(new Date(event.created_at))}
            </time>
          )}
        </li>
      ))}
    </ol>
  );
}

export function ReceiptCard({
  receipt,
  viewLedger,
  events,
}: {
  receipt: Receipt;
  viewLedger: () => void;
  events: Trace["events"];
}) {
  return (
    <section
      className="ops-financial-card ops-operation"
      aria-label="Operation status"
    >
      <div className="ops-card-footer">
        <h3>
          <span aria-hidden="true" className="ops-dot is-confirmed" />
          Refund confirmed
        </h3>
        <code>{receipt.refund_id}</code>
      </div>
      <dl className="ops-receipt-facts">
        <div>
          <dt>Order</dt>
          <dd>
            <code>{receipt.order_id}</code>
          </dd>
        </div>
        <div>
          <dt>Net refund</dt>
          <dd>
            <strong>{money(receipt.amount_minor, receipt.currency)}</strong>
          </dd>
        </div>
      </dl>
      <FinancialTimeline events={events} />
      <div className="ops-card-footer">
        <span className="ops-muted">Receipt saved to the ledger</span>
        <button className="ops-text-button" onClick={viewLedger}>
          View ledger <Icon name="chevron" />
        </button>
      </div>
    </section>
  );
}

export function RecoveryCard({
  operation,
  acting,
  inspect,
  resume,
  events,
}: {
  operation: Operation;
  acting: boolean;
  inspect: () => void;
  resume: () => void;
  events: Trace["events"];
}) {
  const phase = operation.phase;
  const unknown = ["payment_pending", "reconciling"].includes(phase);
  const titles: Partial<Record<string, string>> = {
    approved: "Refund approved",
    validating: "Checking the order",
    validated: "Order verified",
    cancelled: "Shipment cancelled",
    compensated: "Shipment restored",
    escalated: "Refund needs staff review",
    failed: "Refund could not be completed",
    expired: "Approval expired",
    stale: "Refund details changed",
  };
  return (
    <section
      className="ops-financial-card ops-operation"
      aria-label="Operation status"
    >
      <h3>
        {unknown && <span aria-hidden="true" className="ops-dot is-unknown" />}
        {unknown ? "Refund status unknown" : (titles[phase] ?? readable(phase))}
      </h3>
      <p>
        {operation.outcome?.summary ??
          (unknown
            ? "Checking the existing payment request."
            : "The original refund request is saved.")}
      </p>
      <FinancialTimeline events={events} />
      {phase === "escalated" && (
        <p>
          Support reference <code>{operation.operation_id}</code>
        </p>
      )}
      <div className="ops-card-footer">
        <button className="ops-text-button" disabled={acting} onClick={inspect}>
          Refresh operation
        </button>
        {operation.can_resume && (
          <button
            className="ops-text-button"
            disabled={acting}
            onClick={resume}
          >
            Resume same operation
          </button>
        )}
      </div>
    </section>
  );
}

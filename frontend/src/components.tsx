import { startOrb } from "./orb";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import {
  api,
  money,
  readable,
  type Citation,
  type Financial,
  type Policy,
  type Trace,
} from "./api";

export function Icon({
  name,
}: {
  name: "arrow" | "close" | "menu" | "chevron" | "refresh";
}) {
  const paths = {
    arrow: "M10 15.5V4.5M5 9.5l5-5 5 5",
    close: "m5 5 10 10M15 5 5 15",
    menu: "M3 6h14M3 14h14",
    chevron: "m7 5 5 5-5 5",
    refresh: "M16 7a6 6 0 1 0 0 6M16 3v4h-4",
  };
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" className="ops-icon">
      <path d={paths[name]} />
    </svg>
  );
}
export function Dialog({
  title,
  description,
  children,
  close,
  closeLabel,
  className = "",
  restoreFocus,
}: {
  title: string;
  description?: string;
  children: ReactNode;
  close: () => void;
  closeLabel?: string;
  className?: string;
  restoreFocus?: () => HTMLElement | null;
}) {
  const ref = useRef<HTMLDialogElement>(null),
    label = useId();
  useEffect(() => {
    const dialog = ref.current!;
    const previousFocus = document.activeElement;
    dialog.showModal();
    dialog.querySelector<HTMLElement>("[data-initial-focus]")?.focus();
    return () => {
      if (dialog.open) dialog.close();
      const trigger = restoreFocus?.() ?? previousFocus;
      if (trigger instanceof HTMLElement && trigger.isConnected)
        trigger.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={label}
      aria-describedby={description ? label + "-description" : undefined}
      onKeyDown={(event) => {
        if (event.key !== "Tab") return;
        const items = Array.from(
          event.currentTarget.querySelectorAll<HTMLElement>(
            "button, a[href], iframe, input, select, textarea, summary, [tabindex]",
          ),
        ).filter(
          (item) =>
            item.tabIndex >= 0 &&
            !item.matches(":disabled") &&
            item.getClientRects().length > 0,
        );
        const first = items[0],
          last = items.at(-1);
        if (!first || !last) return;
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      className={`ops-dialog ${className}`}
    >
      <header className="ops-dialog-head">
        <div className="ops-dialog-heading">
          <h2 id={label}>{title}</h2>
          {description && <p id={label + "-description"}>{description}</p>}
        </div>
        <button
          aria-label={closeLabel ?? "Close " + title}
          className="ops-icon-button"
          onClick={close}
        >
          <Icon name="close" />
        </button>
      </header>
      {children}
    </dialog>
  );
}
export function ErrorNotice({ children }: { children: ReactNode }) {
  return (
    <p className="ops-notice ops-error" role="alert">
      {children}
    </p>
  );
}
export function Status({ value }: { value: string }) {
  const label = readable(value);
  return (
    <span className="ops-status" data-state={value}>
      {label.charAt(0).toUpperCase() + label.slice(1)}
    </span>
  );
}
const shortDate = new Intl.DateTimeFormat("en", {
  dateStyle: "medium",
  timeZone: "UTC",
});

export function displayDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.valueOf())
    ? "Date unavailable"
    : shortDate.format(date);
}

export function Breakdown({ financial: f }: { financial: Financial }) {
  return (
    <dl className="ops-facts">
      <div>
        <dt>Order total</dt>
        <dd>{money(f.original_amount_minor, f.currency)}</dd>
      </div>
      <div>
        <dt>
          Restocking fee
          {f.restocking_rate_bps !== null
            ? ` · ${f.restocking_rate_bps / 100}%`
            : ""}
        </dt>
        <dd>{money(f.restocking_fee_minor, f.currency)}</dd>
      </div>
      <div>
        <dt>Refund amount</dt>
        <dd>{money(f.eligible_refund_minor, f.currency)}</dd>
      </div>
    </dl>
  );
}
export function Source({ id, citation }: { id: string; citation?: Citation }) {
  const [source, setSource] = useState(citation),
    [error, setError] = useState("");
  const load = async (open: boolean) => {
    if (!open || source) return;
    try {
      const [docVersion, section] = id.split("#"),
        [docId, version] = docVersion.split("@");
      const policy = await api<Policy>(
        `/api/policies/${encodeURIComponent(docId)}`,
      );
      const part = policy.sections.find((s) => s.section_id === section);
      if (!part || policy.version !== version)
        throw new Error("This exact policy source is unavailable.");
      setSource({
        citation: id,
        document_id: docId,
        document_title: policy.title,
        section_id: section,
        section_text: part.text,
        policy_version: version,
        effective_date: policy.effective_date,
      });
    } catch {
      setError("This exact policy source is unavailable.");
    }
  };
  return (
    <details
      className="ops-source"
      onToggle={(e) => void load(e.currentTarget.open)}
    >
      <summary>
        {source ? `${source.document_title} §${source.section_id}` : id}
      </summary>
      <div>
        {source ? (
          <>
            <p className="ops-label">
              Version {source.policy_version} · Effective{" "}
              {displayDate(source.effective_date)}
            </p>
            <p>{source.section_text}</p>
            <code>{id}</code>
          </>
        ) : (
          <p role="status">{error || "Loading source…"}</p>
        )}
      </div>
    </details>
  );
}
export function RefundSources({
  current,
  superseded = [],
}: {
  current: string[];
  superseded?: string[];
}) {
  return (
    <details className="ops-refund-sources">
      <summary>Policy sources</summary>
      {superseded.length > 0 && (
        <>
          <p>Earlier rules for this decision</p>
          {superseded.map((id) => (
            <Source key={id} id={id} />
          ))}
        </>
      )}
      <div className="ops-controlling-rule">
        <p>Rules applied to this order</p>
        {current.map((id) => (
          <Source key={id} id={id} />
        ))}
      </div>
    </details>
  );
}

export function GroundedText({
  text,
  citations = [],
}: {
  text: string;
  citations?: Citation[];
}) {
  return (
    <div className="say ops-grounded">
      {text
        .split(/(\[POL-[^\]\n]+\])/g)
        .map((part, i) =>
          part.startsWith("[POL-") && part.endsWith("]") ? (
            <Source
              key={i}
              id={part.slice(1, -1)}
              citation={citations.find((c) => c.citation === part.slice(1, -1))}
            />
          ) : (
            <span key={i}>{part}</span>
          ),
        )}
    </div>
  );
}
export function TraceTimeline({ trace }: { trace: Trace | null }) {
  if (!trace?.events.length)
    return (
      <p className="ops-empty">
        No execution events yet. Send a ticket to inspect its actual trajectory.
      </p>
    );
  return (
    <ol className="ops-timeline">
      {trace.events.map((event, i) => (
        <li key={`${trace.run_id}-${i}`}>
          <span className="ops-timeline-dot" />
          <details>
            <summary>
              <span>
                {readable(String(event.type ?? event.event_type ?? "Event"))}
              </span>
              <span className="ops-muted">
                {typeof event.duration_ms === "number"
                  ? `${event.duration_ms.toFixed(1)} ms`
                  : String(event.tool ?? "")}
              </span>
            </summary>
            <pre>{JSON.stringify(event, null, 2)}</pre>
          </details>
        </li>
      ))}
    </ol>
  );
}

export function Orb({ dim }: { dim: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null),
    id = useId();
  useEffect(() => startOrb(ref.current!, dim), [dim]);
  return (
    <div className="ops-orb" aria-hidden="true">
      <svg className="ops-orb-fallback" viewBox="0 0 400 400">
        <defs>
          <radialGradient id={`${id}-body`} cx="28%" cy="24%" r="80%">
            <stop stopColor="#0b1a45" />
            <stop offset="0.5" stopColor="#020817" />
            <stop offset="1" stopColor="#02040d" />
          </radialGradient>
          <linearGradient id={`${id}-silk`} x1="0" y1="1" x2="1" y2="0">
            <stop stopColor="#244eaa" stopOpacity="0.08" />
            <stop offset="0.5" stopColor="#386ae2" stopOpacity="0.65" />
            <stop offset="1" stopColor="#b5d9ff" stopOpacity="0.2" />
          </linearGradient>
          <linearGradient id={`${id}-rim`} x1="0" y1="0" x2="1" y2="1">
            <stop stopColor="#e0f2ff" />
            <stop offset="0.4" stopColor="#4b7dc9" stopOpacity="0.5" />
            <stop offset="1" stopColor="#163064" stopOpacity="0.12" />
          </linearGradient>
          <clipPath id={`${id}-clip`}>
            <circle cx="200" cy="200" r="161" />
          </clipPath>
        </defs>
        <circle cx="200" cy="200" r="161" fill={`url(#${id}-body)`} />
        <g clipPath={`url(#${id}-clip)`}>
          <path
            d="M42 248C149 252 280 175 350 109L364 151C283 236 138 299 49 290Z"
            fill={`url(#${id}-silk)`}
          />
          <path
            d="M52 115C137 58 294 97 360 241L353 276C274 119 140 80 47 154Z"
            fill={`url(#${id}-silk)`}
          />
          <path
            d="M49 290C138 299 283 236 364 151M52 115C137 58 294 97 360 241"
            fill="none"
            stroke="#afd6ff"
            strokeOpacity="0.8"
            strokeWidth="1.1"
          />
        </g>
        <circle
          cx="200"
          cy="200"
          r="161"
          fill="none"
          stroke={`url(#${id}-rim)`}
          strokeWidth="1.1"
        />
      </svg>
      <canvas ref={ref} />
    </div>
  );
}

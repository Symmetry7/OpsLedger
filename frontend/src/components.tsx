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
  children,
  close,
  className = "",
}: {
  title: string;
  children: ReactNode;
  close: () => void;
  className?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null),
    label = useId();
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    dialog.querySelector<HTMLElement>("[data-initial-focus]")?.focus();
    return () => {
      if (dialog.open) dialog.close();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={label}
      onKeyDown={(event) => {
        if (event.key !== "Tab") return;
        const items = Array.from(
          event.currentTarget.querySelectorAll<HTMLElement>(
            "button, a[href], input, select, textarea, summary, [tabindex]",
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
        <h2 id={label}>{title}</h2>
        <button
          aria-label={`Close ${title}`}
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
  return (
    <span className="ops-status" data-state={value}>
      {readable(value)}
    </span>
  );
}
export function Breakdown({ financial: f }: { financial: Financial }) {
  return (
    <dl className="ops-facts">
      <div>
        <dt>Original order</dt>
        <dd>{money(f.original_amount_minor, f.currency)}</dd>
      </div>
      <div>
        <dt>
          Restocking fee
          {f.restocking_rate_bps !== null
            ? ` · ${f.restocking_rate_bps} bps`
            : ""}
        </dt>
        <dd>{money(f.restocking_fee_minor, f.currency)}</dd>
      </div>
      <div>
        <dt>Eligible refund</dt>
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
              Version {source.policy_version} · effective{" "}
              {source.effective_date}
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
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!,
      context = canvas.getContext("2d");
    if (!context) return;
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0,
      stopped = false;
    function draw(now: number) {
      if (stopped || !context) return;
      const c = context,
        size = 400,
        radius = 153;
      canvas.width = size * 2;
      canvas.height = size * 2;
      c.scale(2, 2);
      c.clearRect(0, 0, size, size);
      c.translate(size / 2, size / 2);
      const shade = c.createRadialGradient(-25, -35, 3, 0, 0, radius);
      shade.addColorStop(0, "#07112a");
      shade.addColorStop(0.7, "#020715");
      shade.addColorStop(1, "#071535");
      c.fillStyle = shade;
      c.beginPath();
      c.arc(0, 0, radius, 0, Math.PI * 2);
      c.fill();
      const angle = media.matches || dim ? 0.28 : now / 20000;
      for (let ribbon = 0; ribbon < 2; ribbon++) {
        let prior: number[] | null = null;
        for (let step = 0; step <= 250; step++) {
          const t = (step / 250) * Math.PI * 2,
            a = angle + ribbon * 1.7;
          const x = radius * Math.cos(t),
            y0 = radius * Math.sin(t) * 0.4,
            z0 = radius * Math.sin(t) * 0.91;
          const y = y0 * Math.cos(a) - z0 * Math.sin(a),
            z = y0 * Math.sin(a) + z0 * Math.cos(a);
          const xx = x * Math.cos(0.65 + ribbon) - y * Math.sin(0.65 + ribbon),
            yy = x * Math.sin(0.65 + ribbon) + y * Math.cos(0.65 + ribbon);
          if (prior) {
            const depth = (z / radius + 1) / 2;
            c.beginPath();
            c.moveTo(prior[0], prior[1]);
            c.lineTo(xx, yy);
            c.strokeStyle = `rgba(${80 + Math.round(depth * 110)},${120 + Math.round(depth * 95)},255,${0.08 + depth * 0.86})`;
            c.lineWidth = 1 + depth * 4;
            c.shadowColor = "#176dff";
            c.shadowBlur = 5 + depth * 20;
            c.stroke();
          }
          prior = [xx, yy];
        }
      }
      c.shadowBlur = 14;
      c.shadowColor = "#2860ff";
      const rim = c.createLinearGradient(-90, -100, 80, 130);
      rim.addColorStop(0, "#4977c1");
      rim.addColorStop(0.35, "#0e2047");
      rim.addColorStop(0.75, "#172655");
      rim.addColorStop(1, "#a6ceff");
      c.strokeStyle = rim;
      c.lineWidth = 0.85;
      c.beginPath();
      c.arc(0, 0, radius, 0, Math.PI * 2);
      c.stroke();
      if (!media.matches && !dim && !document.hidden)
        frame = requestAnimationFrame(draw);
    }
    const restart = () => {
      cancelAnimationFrame(frame);
      draw(performance.now());
    };
    restart();
    media.addEventListener("change", restart);
    document.addEventListener("visibilitychange", restart);
    return () => {
      stopped = true;
      cancelAnimationFrame(frame);
      media.removeEventListener("change", restart);
      document.removeEventListener("visibilitychange", restart);
    };
  }, [dim]);
  return (
    <div className="ops-orb" aria-hidden="true">
      <svg className="ops-orb-fallback" viewBox="0 0 400 400">
        <circle cx="200" cy="200" r="131" fill="#020817" stroke="#5593eb" />
        <ellipse
          cx="200"
          cy="200"
          rx="131"
          ry="48"
          transform="rotate(38 200 200)"
          fill="none"
          stroke="#5aa2ea"
          strokeWidth="3"
        />
        <ellipse
          cx="200"
          cy="200"
          rx="131"
          ry="48"
          transform="rotate(-60 200 200)"
          fill="none"
          stroke="#377eea"
          strokeWidth="3"
        />
      </svg>
      <canvas ref={ref} />
    </div>
  );
}

import { StrictMode, useEffect, useRef, useState, type RefObject } from "react";
import { createRoot } from "react-dom/client";
import {
  ApiError,
  api,
  errorText,
  money,
  newId,
  readable,
  type Chat,
  type Conversation,
  type Execution,
  type Metadata,
  type Message,
  type Operation,
  type Order,
  type SupportOrder,
  type Preset,
  type Proposal,
  type Session,
  type Trace,
} from "./api";
import {
  Breakdown,
  Dialog,
  ErrorNotice,
  GroundedText,
  Icon,
  Orb,
  Source,
  Status,
} from "./components";
import Library from "./Library";
import { parseOrderReference } from "./orderIds";
import "./styles/reference.css";
import "./styles/opsledger.css";

type ChatBody = {
  request_id: string;
  message: string;
  request_update?: {
    order_id: string;
    reason: string;
    merchandise_condition: string;
  };
};
type Intent = { account?: string; message?: string; preset?: Preset };
type SocialTurn = {
  request_id: string;
  after_sequence: number;
  user: string;
  assistant: string;
};
function storedSocialTurns(session: Session | null): SocialTurn[] {
  if (!session) return [];
  try {
    const value = JSON.parse(
      sessionStorage.getItem(`opsledger.social.${session.conversation_id}`) ||
        "[]",
    );
    return Array.isArray(value)
      ? value
          .filter(
            (v) =>
              typeof v.request_id === "string" &&
              typeof v.after_sequence === "number" &&
              typeof v.user === "string" &&
              typeof v.assistant === "string",
          )
          .slice(-80)
      : [];
  } catch {
    return [];
  }
}
// Keystrokes update only this small subtree, rather than the workspace and history.
function Composer({
  disabled,
  inputRef,
  onSend,
}: {
  disabled: boolean;
  inputRef: RefObject<HTMLTextAreaElement | null>;
  onSend: (message: string) => void;
}) {
  const [draft, setDraft] = useState("");
  const sendDraft = () => {
    if (disabled || !draft.trim()) return;
    onSend(draft);
    setDraft("");
  };
  return (
    <form
      className="morph__input ops-composer"
      onSubmit={(e) => {
        e.preventDefault();
        sendDraft();
      }}
    >
      <label className="sr-only" htmlFor="ticket-input">
        Ask about an order, refund or policy
      </label>
      <textarea
        ref={inputRef}
        id="ticket-input"
        rows={1}
        value={draft}
        maxLength={4000}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            sendDraft();
          }
        }}
        placeholder="Ask about an order, refund or policy"
        disabled={disabled}
      />
      <button
        className="send"
        type="submit"
        aria-label="Send ticket message"
        disabled={!draft.trim() || disabled}
      >
        <Icon name="arrow" />
      </button>
    </form>
  );
}
function storedSession(): Session | null {
  try {
    const s = JSON.parse(sessionStorage.getItem("opsledger.session") || "null");
    return s &&
      typeof s.session_token === "string" &&
      typeof s.human_approval_token === "string" &&
      typeof s.conversation_id === "string" &&
      Date.parse(s.expires_at) > Date.now()
      ? s
      : null;
  } catch {
    return null;
  }
}
const STARTUP_BUDGET_MS = 150_000;
const STARTUP_ATTEMPT_MS = 75_000;
function transientStartupError(error: unknown) {
  return error instanceof ApiError && [0, 502, 503, 504].includes(error.status);
}
function waitForStartupRetry(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    if (signal.aborted) return resolve();
    const done = () => {
      clearTimeout(timer);
      signal.removeEventListener("abort", done);
      resolve();
    };
    const timer = setTimeout(done, ms);
    signal.addEventListener("abort", done, { once: true });
  });
}
function App() {
  const [session, setSession] = useState<Session | null>(storedSession),
    sessionRef = useRef(session);
  const [metadata, setMetadata] = useState<Metadata | null>(null),
    [orders, setOrders] = useState<Order[]>([]),
    [convo, setConvo] = useState<Conversation | null>(null),
    [response, setResponse] = useState<Chat | null>(null),
    [trace, setTrace] = useState<Trace | null>(null),
    [proposal, setProposal] = useState<Proposal | null>(null),
    [operation, setOperation] = useState<Operation | null>(null),
    [order, setOrder] = useState<SupportOrder | null>(null);
  const [optimistic, setOptimistic] = useState(""),
    [busy, setBusy] = useState(false),
    busyRef = useRef(false),
    [acting, setActing] = useState(false),
    actionRef = useRef(false);
  const [error, setError] = useState(""),
    [actionError, setActionError] = useState(""),
    [ledger, setLedger] = useState(false),
    [approvalOpen, setApprovalOpen] = useState(false),
    [inspection, setInspection] = useState(false),
    [switchIntent, setSwitchIntent] = useState<Intent | null>(null),
    [chaosPanel, setChaosPanel] = useState(false),
    [menu, setMenu] = useState(false),
    [version, setVersion] = useState(0);
  const [connecting, setConnecting] = useState(true);
  const turnRevision = useRef(0);
  const refreshRevision = useRef(0);
  const startupController = useRef<AbortController | null>(null);
  const [socialTurns, setSocialTurns] = useState(() =>
    storedSocialTurns(session),
  );
  const [newResponseId, setNewResponseId] = useState<string | null>(null);
  const followTail = useRef(true);
  const retry = useRef<{ body: ChatBody; session: Session } | null>(null),
    scroller = useRef<HTMLDivElement>(null),
    composer = useRef<HTMLTextAreaElement>(null);
  const expanded = Boolean(
      convo?.messages.length || socialTurns.length || optimistic || busy,
    ),
    unresolvedApproval =
      proposal?.status === "approved" &&
      ![
        "succeeded",
        "recovered",
        "compensated",
        "failed",
        "escalated",
      ].includes(operation?.phase ?? "");
  function remember(s: Session) {
    sessionRef.current = s;
    setSession(s);
    sessionStorage.setItem("opsledger.session", JSON.stringify(s));
  }
  async function loadMetadata() {
    if (startupController.current && !startupController.current.signal.aborted)
      return;
    const controller = new AbortController();
    startupController.current = controller;
    const { signal } = controller;
    const deadline = performance.now() + STARTUP_BUDGET_MS;
    let backoff = 1500;
    setConnecting(true);
    setError("");
    try {
      while (!signal.aborted && performance.now() < deadline) {
        const attempt = new AbortController();
        const attemptSignal = AbortSignal.any([
          signal,
          attempt.signal,
          AbortSignal.timeout(
            Math.max(
              1,
              Math.min(
                STARTUP_ATTEMPT_MS,
                Math.ceil(deadline - performance.now()),
              ),
            ),
          ),
        ]);
        try {
          const [m, o] = await Promise.all([
            api<Metadata>("/api/ui/metadata", { signal: attemptSignal }),
            api<Order[]>("/api/orders?limit=100", { signal: attemptSignal }),
          ]);
          // A hosting-provider wake page is not a valid successful API reply.
          if (!m || !Array.isArray(m.presets) || !Array.isArray(o))
            throw new ApiError(503, "Backend is not ready yet.");
          if (signal.aborted) return;
          setMetadata(m);
          setOrders(o);
          setError("");
          const s = sessionRef.current;
          if (s) {
            try {
              const current = await api<Session>("/api/sessions/current", {
                session: s,
                signal: attemptSignal,
              });
              if (
                signal.aborted ||
                sessionRef.current?.conversation_id !== s.conversation_id
              )
                return;
              remember({ ...s, ...current });
              await refresh({ ...s, ...current });
            } catch (e) {
              if (
                !signal.aborted &&
                sessionRef.current?.conversation_id === s.conversation_id
              ) {
                if (e instanceof ApiError && e.status === 401)
                  discardExpiredSession(s);
                else setError(errorText(e));
              }
            }
          }
          return;
        } catch (e) {
          // Stop the sibling request if either read fails; never replay writes.
          attempt.abort();
          if (signal.aborted) return;
          if (!transientStartupError(e)) {
            setError(errorText(e));
            return;
          }
          const remaining = deadline - performance.now();
          if (remaining <= 0) break;
          await waitForStartupRetry(Math.min(backoff, remaining), signal);
          backoff = Math.min(backoff * 2, 8000);
        }
      }
      if (!signal.aborted)
        setError(
          "The backend is taking longer than expected. Please retry the connection.",
        );
    } finally {
      if (startupController.current === controller) {
        startupController.current = null;
        if (!signal.aborted) setConnecting(false);
      }
    }
  }
  async function refresh(s = sessionRef.current, animate = false) {
    if (!s) return;
    const ticket = s.conversation_id;
    const turn = turnRevision.current;
    const revision = ++refreshRevision.current;
    const current = () =>
      sessionRef.current?.conversation_id === ticket &&
      turnRevision.current === turn &&
      refreshRevision.current === revision;
    const first = await api<Conversation>(
      `/api/conversations/${ticket}?limit=100`,
      { session: s },
    );
    let cursor = first.next_sequence;
    let messages = first.messages;
    while (cursor !== null && current()) {
      const next = await api<Conversation>(
        `/api/conversations/${ticket}?limit=100&after_sequence=${cursor}`,
        { session: s },
      );
      messages = [...messages, ...next.messages];
      if (next.next_sequence === cursor) break;
      cursor = next.next_sequence;
    }
    if (!current()) return;
    setConvo({ ...first, messages });
    if (animate)
      setNewResponseId(
        [...messages].reverse().find((m) => m.role === "assistant")
          ?.message_id ?? null,
      );
    setProposal(first.current_proposal);
    setResponse(first.latest_response);
    setOrder(first.active_order ?? null);
    setTrace(first.active_run);
    setOperation(null);
    if (!first.active_run && first.latest_response?.trace_reference) {
      void api<Trace>(first.latest_response.trace_reference, { session: s })
        .then((trace) => {
          if (current()) setTrace(trace);
        })
        .catch(() => {});
    }
    if (first.current_proposal) {
      void api<Operation>(
        `/api/operations/${first.current_proposal.operation_id}`,
        { session: s },
      )
        .then((operation) => {
          if (current()) setOperation(operation);
        })
        .catch(() => {});
    }
    return first;
  }
  useEffect(() => {
    if (!sessionRef.current) sessionStorage.removeItem("opsledger.session");
    void loadMetadata();
    return () => startupController.current?.abort();
  }, []);
  useEffect(() => {
    if (!busy || !session) return;
    const revision = turnRevision.current;
    let active = true;
    const id = setInterval(() => {
      void api<Conversation>(
        `/api/conversations/${session.conversation_id}?limit=1`,
        { session },
      )
        .then((c) => {
          if (
            active &&
            turnRevision.current === revision &&
            sessionRef.current?.conversation_id === session.conversation_id &&
            c.active_run
          )
            setTrace(c.active_run);
        })
        .catch(() => {});
    }, 1000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [busy, session?.session_id]);
  useEffect(() => {
    const view = scroller.current;
    if (!view) return;
    let frame = 0;
    const follow = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        if (followTail.current)
          view.scrollTo({
            top: view.scrollHeight,
            behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
              ? "instant"
              : "smooth",
          });
      });
    };
    const observer = new ResizeObserver(follow);
    observer.observe(view);
    if (view.firstElementChild) observer.observe(view.firstElementChild);
    follow();
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [
    convo?.messages.length,
    socialTurns.length,
    optimistic,
    busy,
    proposal?.proposal_id,
    operation?.phase,
  ]);
  function clearTicket() {
    ++turnRevision.current;
    ++refreshRevision.current;
    setConvo(null);
    setResponse(null);
    setTrace(null);
    setProposal(null);
    setOperation(null);
    setOrder(null);
    setSocialTurns([]);
    setNewResponseId(null);
    setApprovalOpen(false);
    setInspection(false);
    followTail.current = true;
    setError("");
    setActionError("");
    retry.current = null;
  }
  function discardExpiredSession(s: Session) {
    if (sessionRef.current?.conversation_id !== s.conversation_id) return;
    sessionRef.current = null;
    setSession(null);
    sessionStorage.removeItem("opsledger.session");
    sessionStorage.removeItem(`opsledger.social.${s.conversation_id}`);
    clearTicket();
    setError("Your session expired. Send a message to start again.");
  }
  async function createSession(account?: string) {
    const s = await api<Session>(
      account ? "/api/sessions" : "/api/sessions/support",
      {
        method: "POST",
        ...(account ? { body: { account_id: account } } : {}),
      },
    );
    clearTicket();
    remember(s);
    return s;
  }
  async function send(
    message: string,
    target?: Session,
    preset?: Preset,
    replay?: ChatBody,
  ) {
    if (!message.trim() || busyRef.current || actionRef.current) return;
    if (unresolvedApproval) {
      setError(
        "Check the approved refund’s status before sending another message.",
      );
      return;
    }
    busyRef.current = true;
    setBusy(true);
    setOptimistic(message);
    setError("");
    setTrace(null);
    try {
      const reference = parseOrderReference(message);
      const namedOrder = reference.error
        ? undefined
        : orders.find((o) => o.id === reference.orderId);
      let s = target ?? sessionRef.current;
      if (s && Date.parse(s.expires_at) <= Date.now()) {
        discardExpiredSession(s);
        s = null;
      }
      s ??= await createSession();
      const ticket = s.conversation_id;
      const revision = ++turnRevision.current;
      const current = () =>
        turnRevision.current === revision &&
        sessionRef.current?.conversation_id === ticket;
      if (!s.account_id && reference.orderId) {
        try {
          const scope = await api<Session>("/api/sessions/support/order", {
            method: "POST",
            session: s,
            body: { order_id: reference.orderId },
          });
          if (!current()) return;
          s = { ...s, ...scope };
          remember(s);
        } catch (e) {
          if (!(e instanceof ApiError) || ![404, 409].includes(e.status))
            throw e;
          if (e.status === 409) {
            const scope = await api<Session>("/api/sessions/current", {
              session: s,
            });
            if (!current()) return;
            s = { ...s, ...scope };
            remember(s);
          }
        }
      }
      if (preset?.chaos && !s.chaos_enabled) {
        const current = await api<Session>("/api/sessions/chaos", {
          method: "PUT",
          session: s,
          human: true,
          body: { enabled: true, profile: "recover", confirmed: true },
        });
        remember({ ...s, ...current });
      }
      const body: ChatBody = replay ?? {
        request_id: newId(),
        message,
        ...(preset?.chaos
          ? {
              request_update: {
                order_id: preset.order_id,
                reason: preset.reason,
                merchandise_condition: "unknown",
              },
            }
          : {}),
      };
      retry.current = { body, session: s };
      const result = await api<Chat>(
        `/api/conversations/${s.conversation_id}/chat`,
        { method: "POST", body, session: s },
      );
      if (!current()) return;
      retry.current = null;
      setResponse(result);
      if (result.response_source === "conversation") {
        setSocialTurns((previous) => {
          const next = [
            ...previous.filter((t) => t.request_id !== body.request_id),
            {
              request_id: body.request_id,
              after_sequence: convo?.messages.at(-1)?.sequence ?? 0,
              user: message,
              assistant: result.assistant_response,
            },
          ].slice(-80);
          sessionStorage.setItem(
            `opsledger.social.${s.conversation_id}`,
            JSON.stringify(next),
          );
          return next;
        });
        setNewResponseId(`ST-${body.request_id}-assistant`);
      } else {
        const fresh = await refresh(s, true);
        if (!current()) return;
        if (
          result.intent === "refund_request" &&
          result.approval_proposal?.status === "pending" &&
          fresh?.current_proposal?.proposal_id ===
            result.approval_proposal.proposal_id
        ) {
          setInspection(false);
          setApprovalOpen(true);
        }
        if (
          namedOrder &&
          s.account_id &&
          namedOrder.account_id !== s.account_id &&
          !unresolvedApproval
        )
          setSwitchIntent({ account: namedOrder.account_id, message });
      }
      setVersion((v) => v + 1);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401 && sessionRef.current)
        discardExpiredSession(sessionRef.current);
      else setError(errorText(e));
    } finally {
      setOptimistic("");
      busyRef.current = false;
      setBusy(false);
      composer.current?.focus();
    }
  }
  function requestTicket(intent: Intent) {
    setMenu(false);
    setLedger(false);
    if (busyRef.current || actionRef.current) return;
    if (unresolvedApproval) {
      setError(
        "Resolve the approved operation before starting another ticket. Refresh its current status below.",
      );
      return;
    }
    if (
      proposal?.status === "pending" ||
      (sessionRef.current?.account_id &&
        intent.account &&
        sessionRef.current.account_id !== intent.account)
    ) {
      setSwitchIntent(intent);
      return;
    }
    void beginTicket(intent);
  }
  async function beginTicket(intent: Intent) {
    if (actionRef.current) return;
    actionRef.current = true;
    setActing(true);
    setActionError("");
    let s: Session | undefined;
    try {
      if (proposal?.status === "pending" && sessionRef.current)
        await api<Proposal>(`/api/approvals/${proposal.approval_id}/reject`, {
          method: "POST",
          session: sessionRef.current,
          human: true,
          body: { proposal_id: proposal.proposal_id, confirmed: true },
        });
      s = await createSession(intent.account);
      setSwitchIntent(null);
    } catch (e) {
      setActionError(errorText(e));
    } finally {
      actionRef.current = false;
      setActing(false);
    }
    if (s && intent.message) await send(intent.message, s, intent.preset);
  }
  async function toggleChaos() {
    if (busyRef.current || actionRef.current) return;
    actionRef.current = true;
    setActing(true);
    setError("");
    try {
      const s = sessionRef.current ?? (await createSession());
      const current = await api<Session>("/api/sessions/chaos", {
        method: "PUT",
        session: s,
        human: true,
        body: {
          enabled: !s.chaos_enabled,
          profile: "recover",
          confirmed: true,
        },
      });
      remember({ ...s, ...current });
    } catch (e) {
      setError(errorText(e));
    } finally {
      actionRef.current = false;
      setActing(false);
    }
  }
  async function execute(approved: Proposal, s: Session) {
    const result = await api<Execution>("/api/refund-executions", {
      method: "POST",
      session: s,
      body: {
        approved_operation_id: approved.operation_id,
        idempotency_key: approved.idempotency_key,
      },
    });
    setOperation({
      operation_id: result.operation_id,
      phase: result.phase,
      approval_status: "approved",
      proposal_id: approved.proposal_id,
      outcome: result,
    });
    await refresh(s);
    setVersion((v) => v + 1);
  }
  async function confirmApproval() {
    if (
      !proposal ||
      !session ||
      actionRef.current ||
      (proposal.requires_inspection && !inspection)
    )
      return;
    actionRef.current = true;
    setActing(true);
    setActionError("");
    try {
      const approved = await api<Proposal>(
        `/api/approvals/${proposal.approval_id}/approve`,
        {
          method: "POST",
          session,
          human: true,
          body: {
            proposal_id: proposal.proposal_id,
            confirmed: true,
            inspection_confirmed: inspection,
          },
        },
      );
      setProposal(approved);
      setApprovalOpen(false);
      await execute(approved, session);
    } catch (e) {
      setActionError(
        `${errorText(e)} Refresh the existing operation before retrying; an interrupted response does not mean no refund.`,
      );
      await refresh(session).catch(() => {});
    } finally {
      actionRef.current = false;
      setActing(false);
    }
  }
  async function resume() {
    if (!proposal || !session || actionRef.current) return;
    actionRef.current = true;
    setActing(true);
    setActionError("");
    try {
      await execute(proposal, session);
    } catch (e) {
      setActionError(errorText(e));
      await refresh(session).catch(() => {});
    } finally {
      actionRef.current = false;
      setActing(false);
    }
  }
  let recentTool: string | null = null;
  if (busy)
    for (const event of trace?.events ?? []) {
      if (event.type === "tool.started") recentTool = String(event.tool);
      if (event.type === "tool.completed" || event.type === "tool.rejected")
        recentTool = null;
    }
  const progress =
    recentTool === "lookup_order"
      ? "Checking order…"
      : recentTool === "search_policies"
        ? "Finding policy…"
        : recentTool === "check_refund_eligibility"
          ? "Checking eligibility…"
          : "Agent is processing this ticket…";
  const activeMessages: Message[] = [
    ...(convo?.messages ?? []),
    ...socialTurns.flatMap((t, i) => [
      {
        message_id: `ST-${t.request_id}-user`,
        sequence: t.after_sequence + (i + 1) / 1000,
        role: "user",
        content: t.user,
        created_at: "",
      },
      {
        message_id: `ST-${t.request_id}-assistant`,
        sequence: t.after_sequence + (i + 1) / 1000 + 0.0001,
        role: "assistant",
        content: t.assistant,
        created_at: "",
      },
    ]),
  ].sort((a, b) => a.sequence - b.sequence);
  const interruptFollow = () => {
    followTail.current = false;
    if (scroller.current)
      scroller.current.scrollTo({
        top: scroller.current.scrollTop,
        behavior: "instant",
      });
  };
  return (
    <div className={`ops ops-shell ${expanded ? "s4 is-chat" : "orb-rest"}`}>
      <div className="bg waves-on" aria-hidden="true">
        <img
          className="bg__waves is-cblur"
          src="/reference/waves.webp"
          alt=""
        />
      </div>
      <header className="gnb">
        <div className="gnb__inner">
          <a
            className="gnb__logo"
            href="#workspace"
            aria-label="OpsLedger workspace"
          >
            <img
              className="gnb__logo-svg"
              src="/brand/SVG/OpsLedger-Wordmark-White.svg"
              alt="OpsLedger"
            />
          </a>
          <nav className="gnb__nav" aria-label="Workspace">
            <button
              className="ops-ledger-link"
              disabled={!metadata || connecting}
              onClick={() => setLedger(true)}
            >
              Ledger
            </button>
          </nav>
          <div className="gnb__act">
            <div className="ops-chaos">
              <button
                role="switch"
                aria-checked={session?.chaos_enabled ?? false}
                aria-describedby="chaos-description"
                className="ops-chaos-toggle"
                disabled={busy || acting || !metadata || connecting}
                onClick={() => void toggleChaos()}
              >
                <span className="ops-switch-track">
                  <i />
                </span>
                <span>Chaos Mode</span>
              </button>
              <button
                aria-label="About Chaos Mode"
                aria-expanded={chaosPanel}
                className="ops-chaos-help"
                onClick={() => setChaosPanel((v) => !v)}
              >
                ?
              </button>
            </div>
            <button
              className="btn btn--sm ops-new-ticket"
              disabled={busy || acting || !metadata || connecting}
              onClick={() => requestTicket({})}
            >
              New ticket
            </button>
            <button
              className="ops-icon-button ops-phone-menu"
              aria-label="Workspace menu"
              aria-expanded={menu}
              onClick={() => setMenu((v) => !v)}
            >
              <Icon name="menu" />
            </button>
          </div>
          {menu && (
            <div className="ops-menu">
              <button
                disabled={!metadata || connecting}
                onClick={() => {
                  setLedger(true);
                  setMenu(false);
                }}
              >
                Ledger & tools
              </button>
              <button
                disabled={busy || acting || !metadata || connecting}
                onClick={() => requestTicket({})}
              >
                New ticket
              </button>
            </div>
          )}
        </div>
      </header>
      <span className="sr-only" id="chaos-description">
        Failure presets enable Chaos Mode for the originating session. They
        never approve a refund.
      </span>
      {chaosPanel && (
        <aside className="ops-chaos-panel">
          <h2>Controlled failure scenarios</h2>
          {metadata?.presets
            .filter((p) => p.chaos)
            .map((p) => (
              <p key={p.id}>
                <code>{p.order_id}</code>
                <br />
                {p.id === "503"
                  ? "Temporary 503 with bounded retries."
                  : "Shipment cancellation, refund timeout and reconciliation."}
              </p>
            ))}
          <p>
            Presets enable this session’s toggle. Every refund still needs a
            separate confirmation. A proposal retains its original Chaos
            profile.
          </p>
          <button
            className="ops-text-button"
            onClick={() => setChaosPanel(false)}
          >
            Close
          </button>
        </aside>
      )}
      {metadata?.inference_source === "explicit_test_provider" && (
        <p className="ops-test-banner">
          Integration test provider · no live inference
        </p>
      )}
      <main id="workspace" className="stage">
        <div className="stage__sticky">
          <Orb dim={expanded} />
          <div className="stage__text">
            <div className="say-big">
              <p className="say-big__sm">Hi, I’m OpsLedger.</p>
              <h1 className="say-big__lg">
                Which ticket should
                <br />
                we resolve?
              </h1>
            </div>
          </div>
          <section
            className="morph"
            data-lg="true"
            aria-label="AI Agent Workspace"
          >
            <div className="morph__panel">
              <span className="morph__grip" aria-hidden="true" />
              <div className="ops-ticket-bar">
                <span>Conversation</span>
                <button
                  className="ops-text-button"
                  onClick={() => setLedger(true)}
                >
                  Orders & evidence <Icon name="chevron" />
                </button>
              </div>
              <div
                className="morph__view"
                ref={scroller}
                onWheel={(e) => {
                  if (e.deltaY < 0) interruptFollow();
                }}
                onTouchMove={interruptFollow}
                onPointerDown={(e) => {
                  if (e.target === e.currentTarget) interruptFollow();
                }}
                onKeyDown={(e) => {
                  if (["PageUp", "Home", "ArrowUp"].includes(e.key))
                    interruptFollow();
                }}
                onScroll={(e) => {
                  const v = e.currentTarget;
                  if (v.scrollHeight - v.clientHeight - v.scrollTop < 48)
                    followTail.current = true;
                }}
              >
                <div className="morph__inner">
                  <div className="chat" aria-live="polite" aria-busy={busy}>
                    {activeMessages.map((m) => (
                      <article
                        key={m.message_id}
                        className={`turn is-done ops-message ${m.role === "user" ? "ops-user-message" : ""}`}
                      >
                        {m.role === "user" ? (
                          <p className="turn__q">{m.content}</p>
                        ) : (
                          <div className="turn__a">
                            <span className="avatar avatar--md">
                              <img
                                src="/brand/SVG/OpsLedger-Op-White.svg"
                                className="avatar__sym"
                                alt="OpsLedger"
                              />
                            </span>
                            <div
                              className={`turn__body ${m.message_id === newResponseId ? "ops-response-enter" : ""}`}
                            >
                              <GroundedText
                                text={m.content}
                                citations={m.citations ?? response?.citations}
                              />
                            </div>
                          </div>
                        )}
                      </article>
                    ))}
                    {optimistic && (
                      <p className="turn__q ops-optimistic">{optimistic}</p>
                    )}
                    {busy && (
                      <p className="ops-progress" role="status">
                        <span className="dots" aria-hidden="true">
                          <i />
                          <i />
                          <i />
                        </span>
                        {progress}
                      </p>
                    )}
                    {response?.security_warnings.length ? (
                      <div className="ops-security">
                        <h3>Untrusted instructions refused</h3>
                        <p>No financial authorization was granted.</p>
                        <details>
                          <summary>Sanitized security events</summary>
                          <ul>
                            {response.security_warnings.map((w) => (
                              <li key={w}>
                                <code>{w}</code>
                              </li>
                            ))}
                          </ul>
                        </details>
                      </div>
                    ) : null}
                    {order && (
                      <div className="ops-order-summary">
                        <button
                          className="ops-text-button"
                          onClick={() => setLedger(true)}
                        >
                          <code>{order.id}</code> <Icon name="chevron" />
                        </button>
                        <Status value={order.status} />
                        <span>{order.product_name}</span>
                        {order.shipments.map((shipment) => (
                          <details key={shipment.shipment_id}>
                            <summary>Shipment details</summary>
                            {(
                              [
                                "shipped_at",
                                "delivered_at",
                                "cancelled_at",
                              ] as const
                            ).map(
                              (key) =>
                                shipment[key] && (
                                  <p key={key}>
                                    {readable(key.replace("_at", ""))}{" "}
                                    {new Intl.DateTimeFormat("en", {
                                      dateStyle: "medium",
                                      timeZone: "UTC",
                                    }).format(new Date(shipment[key]))}
                                  </p>
                                ),
                            )}
                          </details>
                        ))}
                        {order.refunds.map((refund) => (
                          <details key={refund.refund_id}>
                            <summary>View refund details</summary>
                            <p>
                              {money(refund.amount_minor, refund.currency)}{" "}
                              recorded on{" "}
                              {new Intl.DateTimeFormat("en", {
                                dateStyle: "medium",
                                timeZone: "UTC",
                              }).format(new Date(refund.created_at))}
                            </p>
                          </details>
                        ))}
                      </div>
                    )}
                    {proposal && (
                      <section
                        className="card ops-proposal"
                        aria-label="Human approval proposal"
                      >
                        <div className="card__top">
                          <h2 className="card__title">Refund proposal</h2>
                          <Status value={proposal.status} />
                        </div>
                        <Breakdown financial={proposal.financial} />
                        <p className="ops-label">
                          Expires{" "}
                          {new Date(proposal.expires_at).toLocaleString()}
                        </p>
                        {proposal.conditions.map((c) => (
                          <p key={c} className="ops-muted">
                            {c}
                          </p>
                        ))}
                        {proposal.status === "pending" && (
                          <button
                            className="btn ops-primary"
                            disabled={
                              acting ||
                              busy ||
                              Date.parse(proposal.expires_at) <= Date.now()
                            }
                            onClick={() => {
                              setInspection(false);
                              setActionError("");
                              setApprovalOpen(true);
                            }}
                          >
                            Review refund
                          </button>
                        )}
                        {proposal.status === "approved" &&
                          !operation?.outcome && (
                            <button
                              className="btn ops-primary"
                              disabled={acting || busy}
                              onClick={() => void resume()}
                            >
                              {acting
                                ? "Executing…"
                                : "Resume approved operation"}
                            </button>
                          )}
                        <details className="ops-notes">
                          <summary>Bound operation and policy sources</summary>
                          <code>{proposal.operation_id}</code>
                          <p className="ops-muted">
                            Fingerprint: {proposal.fingerprint}
                          </p>
                          {proposal.policy_citations.map((c) => (
                            <Source key={c} id={c} />
                          ))}
                        </details>
                      </section>
                    )}
                    {operation && (
                      <section
                        className="ops-operation"
                        aria-label="Operation status"
                      >
                        <h3>
                          Operation · <Status value={operation.phase} />
                        </h3>
                        {operation.outcome ? (
                          <>
                            <p>
                              {operation.outcome.receipt
                                ? "Your refund was recorded."
                                : operation.outcome.summary}
                            </p>
                            {operation.outcome.receipt && (
                              <p>
                                Recorded refund:{" "}
                                <strong>
                                  {money(
                                    operation.outcome.receipt.amount_minor,
                                    operation.outcome.receipt.currency,
                                  )}
                                </strong>
                                <br />
                                <code>
                                  {operation.outcome.receipt.refund_id}
                                </code>
                              </p>
                            )}
                            <details className="ops-notes">
                              <summary>Execution details</summary>
                              <p className="ops-muted">
                                Lookup attempts:{" "}
                                {operation.outcome.lookup_attempts} · payment
                                attempts: {operation.outcome.payment_attempts} ·
                                artificial backoff:{" "}
                                {operation.outcome.artificial_backoff_ms} ms
                              </p>
                            </details>
                          </>
                        ) : (
                          <p>
                            Refresh persisted status before retrying. A timeout
                            does not prove failure.
                          </p>
                        )}
                        <button
                          className="ops-text-button"
                          disabled={acting}
                          onClick={() =>
                            void refresh()
                              .then(() => setVersion((v) => v + 1))
                              .catch((e) => setActionError(errorText(e)))
                          }
                        >
                          Refresh operation
                        </button>
                        {operation.outcome?.status === "recoverable" && (
                          <button
                            className="ops-text-button"
                            disabled={acting}
                            onClick={() => void resume()}
                          >
                            Resume same operation
                          </button>
                        )}
                      </section>
                    )}
                    {actionError && <ErrorNotice>{actionError}</ErrorNotice>}
                    {trace?.events.some((e) => e.type === "tool.completed") && (
                      <details className="ops-steps">
                        <summary>
                          Tool execution ·{" "}
                          {
                            trace.events.filter(
                              (e) => e.type === "tool.completed",
                            ).length
                          }{" "}
                          completed steps
                        </summary>
                        <ol>
                          {trace.events
                            .filter(
                              (e) =>
                                e.type === "tool.completed" ||
                                e.type === "tool.rejected" ||
                                e.type === "guard.refused",
                            )
                            .map((e, i) => (
                              <li key={i}>
                                {readable(String(e.tool ?? e.type))} ·{" "}
                                {String(
                                  e.type === "tool.completed"
                                    ? "completed"
                                    : (e.reason_code ?? "refused"),
                                )}
                              </li>
                            ))}
                        </ol>
                        <button
                          className="ops-text-button"
                          onClick={() => setLedger(true)}
                        >
                          Open execution inspector
                        </button>
                      </details>
                    )}
                  </div>
                </div>
              </div>
            </div>
            <Composer
              key={session?.session_id ?? "new"}
              disabled={busy || acting || !metadata || connecting}
              inputRef={composer}
              onSend={(message) => void send(message)}
            />
          </section>
          {!expanded && (
            <div className="stage__tk ops-presets">
              <div className="tk">
                {metadata?.presets.map((p) => (
                  <button
                    key={p.id}
                    className="ops-preset"
                    disabled={busy || acting || connecting}
                    onClick={() =>
                      requestTicket({
                        account: p.account_id,
                        message: p.message,
                        preset: p,
                      })
                    }
                  >
                    {p.label}
                    <Icon name="chevron" />
                  </button>
                ))}
              </div>
              <p className="stage__hint" role="status">
                {connecting
                  ? "Connecting to the backend… The first visit may take a minute."
                  : "Try a sample ticket or write your own."}
              </p>
            </div>
          )}
        </div>
      </main>
      {error && (
        <aside
          className={`ops-global-error ${expanded ? "ops-error-chat" : ""}`}
        >
          <ErrorNotice>{error}</ErrorNotice>
          {retry.current ? (
            <button
              className="ops-text-button"
              disabled={busy}
              onClick={() => {
                const r = retry.current;
                if (r) void send(r.body.message, r.session, undefined, r.body);
              }}
            >
              Retry same request
            </button>
          ) : !metadata ? (
            <button
              className="ops-text-button"
              onClick={() => void loadMetadata()}
            >
              Retry connection
            </button>
          ) : null}
        </aside>
      )}
      {ledger && (
        <Dialog
          title="Ledger"
          close={() => setLedger(false)}
          className="ops-ledger-dialog"
        >
          <Library
            metadata={metadata}
            version={version}
            refresh={() => {
              setVersion((v) => v + 1);
              void refresh().catch((e) => setError(errorText(e)));
            }}
            proposal={proposal}
            session={session}
            trace={trace}
            response={response}
            ask={(o) => {
              setLedger(false);
              if (convo?.active_order_id === o.id) return;
              void send(`Please look up ${o.id}`);
            }}
          />
        </Dialog>
      )}
      {approvalOpen && proposal && (
        <Dialog
          title="Confirm refund"
          close={() => {
            if (!acting) setApprovalOpen(false);
          }}
          className="ops-approval-dialog"
        >
          <div className="ops-dialog-body">
            <p>Review the refund for {order?.product_name ?? "your order"}.</p>
            <Breakdown financial={proposal.financial} />
            {proposal.requires_inspection && (
              <label className="ops-checkbox">
                <input
                  type="checkbox"
                  checked={inspection}
                  onChange={(e) => setInspection(e.target.checked)}
                  disabled={acting}
                />
                I inspected the item and confirmed the required condition.
              </label>
            )}
            <p className="ops-muted">
              A chat message cannot grant approval. This click confirms the
              proposal and executes its bound operation.
            </p>
            {actionError && <ErrorNotice>{actionError}</ErrorNotice>}
            <div className="ops-dialog-actions">
              <button
                autoFocus
                data-initial-focus
                className="btn btn--glass"
                disabled={acting}
                onClick={() => setApprovalOpen(false)}
              >
                Cancel
              </button>
              <button
                className="btn ops-primary"
                disabled={
                  acting || (proposal.requires_inspection && !inspection)
                }
                onClick={() => void confirmApproval()}
              >
                {acting
                  ? "Confirming…"
                  : `Confirm ${money(proposal.financial.eligible_refund_minor, proposal.financial.currency)} refund`}
              </button>
            </div>
          </div>
        </Dialog>
      )}
      {switchIntent && (
        <Dialog
          title="Start another ticket?"
          close={() => {
            if (!acting) setSwitchIntent(null);
          }}
        >
          <div className="ops-dialog-body">
            <p>
              {proposal?.status === "pending"
                ? "The current proposal is pending. Starting another ticket will explicitly reject it; approval will not transfer."
                : "Open a separate ticket for that order? Your current conversation will stay in its original ticket."}
            </p>
            {actionError && <ErrorNotice>{actionError}</ErrorNotice>}
            <div className="ops-dialog-actions">
              <button
                autoFocus
                data-initial-focus
                className="btn btn--glass"
                disabled={acting}
                onClick={() => setSwitchIntent(null)}
              >
                Keep this ticket
              </button>
              <button
                className="btn ops-primary"
                disabled={acting}
                onClick={() => void beginTicket(switchIntent)}
              >
                {proposal?.status === "pending"
                  ? "Reject proposal & start ticket"
                  : "Confirm & start ticket"}
              </button>
            </div>
          </div>
        </Dialog>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

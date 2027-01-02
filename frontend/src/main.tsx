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
  type Receipt,
  type RefundReview,
  type RefundRequest,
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
  RefundSources,
  Status,
} from "./components";
import Library from "./Library";
import {
  WelcomeVideo,
  rememberWelcomeDismissal,
  shouldShowWelcome,
} from "./WelcomeVideo";
import { OrderCard, ReceiptCard, RecoveryCard } from "./RefundCards";
import { parseOrderReference } from "./orderIds";
import "./styles/reference.css";
import "./styles/opsledger.css";
import "./styles/polish.css";

type ChatBody = {
  request_id: string;
  message: string;
  request_update?: {
    order_id: string;
    reason: string;
    merchandise_condition: string;
  };
};
type Intent = {
  account?: string;
  message?: string;
  preset?: Preset;
  review?: RefundRequest;
};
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
  const [welcomeOpen, setWelcomeOpen] = useState(shouldShowWelcome);
  const welcomeLink = useRef<HTMLButtonElement>(null);
  const workspaceHeading = useRef<HTMLHeadingElement>(null);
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
  const [checkpoints, setCheckpoints] = useState<Trace["events"]>([]);
  const [optimistic, setOptimistic] = useState(""),
    [busy, setBusy] = useState(false),
    busyRef = useRef(false),
    [acting, setActing] = useState(false),
    actionRef = useRef(false);
  const [error, setError] = useState(""),
    [actionError, setActionError] = useState(""),
    [ledger, setLedger] = useState(false),
    [approvalOpen, setApprovalOpen] = useState<string | null>(null),
    [quote, setQuote] = useState<RefundReview | null>(null),
    [quoteError, setQuoteError] = useState(""),
    [receipt, setReceipt] = useState<Receipt | null>(null),
    [ledgerReceipt, setLedgerReceipt] = useState<string | null>(null),
    [paymentNotice, setPaymentNotice] = useState(""),
    [inspection, setInspection] = useState(false),
    [switchIntent, setSwitchIntent] = useState<Intent | null>(null),
    [chaosPanel, setChaosPanel] = useState(false),
    [menu, setMenu] = useState(false),
    [version, setVersion] = useState(0);
  const [connecting, setConnecting] = useState(true);
  const turnRevision = useRef(0);
  const minimumSequence = useRef(0);
  const refreshRevision = useRef(0);
  const reviewTrigger = useRef<HTMLButtonElement>(null);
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
      convo?.messages.length ||
      socialTurns.length ||
      optimistic ||
      busy ||
      proposal ||
      receipt,
    ),
    unresolvedApproval =
      proposal?.status === "approved" &&
      ![
        "succeeded",
        "recovered",
        "compensated",
        "failed",
        "escalated",
        "expired",
        "stale",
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
        setError("Connecting is taking longer than expected. Try again.");
    } finally {
      if (startupController.current === controller) {
        startupController.current = null;
        if (!signal.aborted) setConnecting(false);
      }
    }
  }
  async function refresh(
    s = sessionRef.current,
    animate = false,
    expected?: Proposal,
  ) {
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
    if (
      !current() ||
      (first.latest_response?.message_sequence ?? 0) < minimumSequence.current
    )
      return;
    setConvo({ ...first, messages });
    if (animate)
      setNewResponseId(
        [...messages].reverse().find((m) => m.role === "assistant")
          ?.message_id ?? null,
      );
    let currentProposal = first.current_proposal;
    if (
      expected &&
      (currentProposal?.proposal_id !== expected.proposal_id ||
        currentProposal.status !== expected.status)
    ) {
      try {
        const verified = await api<Proposal>(
          "/api/approvals/" + expected.approval_id,
          { session: s },
        );
        if (verified.conversation_id === ticket) currentProposal = verified;
      } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 404)
          currentProposal = expected;
      }
      if (!current()) return;
    }
    setProposal(currentProposal);
    setResponse(first.latest_response);
    setOrder(first.active_order ?? null);
    setTrace(first.active_run);
    setOperation((old) =>
      old?.proposal_id === currentProposal?.proposal_id ? old : null,
    );
    if (first.receipts?.length) setReceipt((old) => old ?? first.receipts![0]);
    if (first.active_order_id && currentProposal?.status === "approved")
      setQuote(null);
    else if (
      first.active_order_id &&
      !first.latest_response?.security_warnings.length
    ) {
      void api<RefundReview | null>(
        "/api/conversations/" + ticket + "/refund-review",
        { session: s },
      )
        .then((result) => {
          if (current()) {
            setQuote(result);
            setQuoteError("");
          }
        })
        .catch((error) => {
          if (current()) {
            setQuote(null);
            setQuoteError(
              error instanceof ApiError && error.status === 409
                ? errorText(error)
                : "",
            );
          }
        });
    }
    if (!first.active_run && first.latest_response?.trace_reference) {
      void api<Trace>(first.latest_response.trace_reference, { session: s })
        .then((trace) => {
          if (current()) setTrace(trace);
        })
        .catch(() => {});
    }
    if (currentProposal) {
      void api<Operation>("/api/operations/" + currentProposal.operation_id, {
        session: s,
      })
        .then((operation) => {
          if (current())
            setOperation((old) =>
              old?.proposal_id === operation.proposal_id &&
              old.outcome?.receipt &&
              !operation.outcome?.receipt
                ? old
                : operation,
            );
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
    const reconnect = () => {
      if (busyRef.current || actionRef.current) return;
      setVersion((v) => v + 1);
      void refresh().catch(() => {});
    };
    window.addEventListener("online", reconnect);
    return () => window.removeEventListener("online", reconnect);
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
    setApprovalOpen(null);
    setInspection(false);
    setQuote(null);
    setQuoteError("");
    setReceipt(null);
    setLedgerReceipt(null);
    setPaymentNotice("");
    minimumSequence.current = 0;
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
    setQuote(null);
    setQuoteError("");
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
        ...(preset?.chaos && preset.id !== "503"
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
        minimumSequence.current = Math.max(
          minimumSequence.current,
          result.message_sequence ?? 0,
        );
        if (result.approval_proposal?.status === "pending") {
          setProposal(result.approval_proposal);
          if (result.intent === "refund_request")
            openReview(result.approval_proposal);
        }
        await refresh(s, true, result.approval_proposal ?? undefined);
        if (!current()) return;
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
    if (s && intent.review) await startReview(intent.review, undefined, s);
    else if (s && intent.message) await send(intent.message, s, intent.preset);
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
  function openReview(value: Proposal) {
    setInspection(false);
    setActionError("");
    setPaymentNotice("");
    setApprovalOpen(value.proposal_id);
  }
  async function startReview(
    inputs: RefundRequest,
    quoted?: RefundReview,
    target?: Session,
  ) {
    if (actionRef.current || busyRef.current || unresolvedApproval) return;
    actionRef.current = true;
    setActing(true);
    setActionError("");
    try {
      let s = target ?? sessionRef.current ?? (await createSession());
      if (!s.account_id) {
        const scope = await api<Session>("/api/sessions/support/order", {
          method: "POST",
          session: s,
          body: { order_id: inputs.order_id },
        });
        s = { ...s, ...scope };
        remember(s);
      }
      const path = "/api/conversations/" + s.conversation_id;
      const verified =
        quoted ??
        (await api<RefundReview>(path + "/refund-quote", {
          method: "POST",
          session: s,
          body: inputs,
        }));
      const pending = await api<Proposal>(path + "/refund-review", {
        method: "POST",
        session: s,
        body: {
          request: verified.request,
          quote_reference: verified.quote_reference,
        },
      });
      setProposal(pending);
      setOperation(null);
      setLedger(false);
      openReview(pending);
      void refresh(s, false, pending).catch(() => {});
    } catch (error) {
      setActionError(errorText(error));
      if (sessionRef.current) void refresh().catch(() => {});
    } finally {
      actionRef.current = false;
      setActing(false);
    }
  }
  function reviewFromLedger(o: Order, body: RefundRequest) {
    if (
      sessionRef.current?.account_id &&
      sessionRef.current.account_id !== o.account_id
    ) {
      requestTicket({ account: o.account_id, review: body });
    } else {
      void startReview(body);
    }
  }
  function recordOutcome(result: Execution, approved: Proposal, s: Session) {
    if (sessionRef.current?.conversation_id !== s.conversation_id) return;
    setOperation({
      operation_id: result.operation_id,
      phase: result.phase,
      approval_status: "approved",
      proposal_id: approved.proposal_id,
      outcome: result,
      can_resume: result.status === "recoverable",
    });
    if (result.receipt) {
      setReceipt(result.receipt);
      setPaymentNotice("");
      setActionError("");
    }
    setVersion((v) => v + 1);
    void refresh(s, false, approved).catch(() => {});
  }
  async function inspectOperation(approved: Proposal, s: Session) {
    const current = await api<Operation>(
      "/api/operations/" + approved.operation_id,
      { session: s },
    );
    if (
      current.proposal_id !== approved.proposal_id ||
      s.conversation_id !== sessionRef.current?.conversation_id
    )
      return null;
    setOperation(current);
    if (current.outcome?.receipt) recordOutcome(current.outcome, approved, s);
    return current;
  }
  async function recoverOperation(
    approved: Proposal,
    s: Session,
    allowResume: boolean,
  ) {
    setPaymentNotice("Checking the existing refund request…");
    for (let attempt = 0; attempt < 5; attempt++) {
      const current = await inspectOperation(approved, s);
      if (!current || current.outcome) {
        setPaymentNotice("");
        return;
      }
      if (current.can_resume && allowResume) {
        const result = await api<Execution>(
          "/api/operations/" + approved.operation_id + "/resume",
          {
            method: "POST",
            session: s,
            body: { proposal_id: approved.proposal_id },
          },
        );
        recordOutcome(result, approved, s);
        setPaymentNotice("");
        return;
      }
      if (attempt < 4)
        await new Promise((resolve) =>
          setTimeout(resolve, 500 * (attempt + 1)),
        );
    }
    setPaymentNotice(
      "Refund status is still being checked. Refresh the existing request.",
    );
  }
  async function execute(approved: Proposal, s: Session) {
    try {
      const result = await api<Execution>("/api/refund-executions", {
        method: "POST",
        session: s,
        body: {
          approved_operation_id: approved.operation_id,
          idempotency_key: approved.idempotency_key,
        },
      });
      recordOutcome(result, approved, s);
      if (result.status === "in_progress")
        await recoverOperation(approved, s, false);
    } catch (error) {
      if (error instanceof ApiError && error.status > 0 && error.status < 500)
        throw error;
      await recoverOperation(approved, s, true);
    }
  }
  async function confirmApproval() {
    const s = sessionRef.current;
    if (
      !proposal ||
      !s ||
      approvalOpen !== proposal.proposal_id ||
      actionRef.current ||
      proposal.status !== "pending" ||
      (proposal.requires_inspection && !inspection)
    )
      return;
    actionRef.current = true;
    setActing(true);
    setActionError("");
    try {
      let approved: Proposal;
      let acknowledgementLost = false;
      const path = "/api/approvals/" + proposal.approval_id;
      try {
        approved = await api<Proposal>(path + "/approve", {
          method: "POST",
          session: s,
          human: true,
          body: {
            proposal_id: proposal.proposal_id,
            confirmed: true,
            inspection_confirmed: inspection,
          },
        });
      } catch (error) {
        if (error instanceof ApiError && error.status > 0 && error.status < 500)
          throw error;
        acknowledgementLost = true;
        setPaymentNotice("Checking whether your confirmation was received…");
        approved = await api<Proposal>(path, { session: s });
      }
      if (
        approved.proposal_id !== proposal.proposal_id ||
        approved.revision !== proposal.revision ||
        approved.status !== "approved" ||
        Date.parse(approved.expires_at) <= Date.now()
      ) {
        setPaymentNotice("");
        setActionError(
          "Approval was not confirmed. Check the current review before confirming again.",
        );
        return;
      }
      setProposal(approved);
      setApprovalOpen(null);
      setPaymentNotice("Processing your refund…");
      if (acknowledgementLost) {
        const existing = await inspectOperation(approved, s);
        if (!existing) {
          setPaymentNotice(
            "The current refund review changed. Refresh its status.",
          );
          return;
        }
        if (existing.phase === "approved" && existing.can_resume)
          await execute(approved, s);
        else if (!existing.outcome) await recoverOperation(approved, s, false);
      } else {
        await execute(approved, s);
      }
      setPaymentNotice((text) =>
        text === "Processing your refund…" ? "" : text,
      );
    } catch (error) {
      setPaymentNotice("");
      setActionError(errorText(error));
      void refresh(s).catch(() => {});
    } finally {
      actionRef.current = false;
      setActing(false);
    }
  }
  async function rejectReview() {
    if (
      !proposal ||
      !session ||
      actionRef.current ||
      approvalOpen !== proposal.proposal_id
    )
      return;
    actionRef.current = true;
    setActing(true);
    try {
      const rejected = await api<Proposal>(
        "/api/approvals/" + proposal.approval_id + "/reject",
        {
          method: "POST",
          session,
          human: true,
          body: { proposal_id: proposal.proposal_id, confirmed: true },
        },
      );
      setProposal(rejected);
      setPaymentNotice("Refund review rejected.");
      setApprovalOpen(null);
      void refresh(session, false, rejected).catch(() => {});
    } catch (error) {
      setActionError(errorText(error));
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
      const current = await inspectOperation(proposal, session);
      if (current?.can_resume) await recoverOperation(proposal, session, true);
    } catch {
      setPaymentNotice(
        "The refund status could not be verified. Refresh the existing request.",
      );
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
  const retryEvent = trace?.events.at(-1);
  const lookupDelay =
    retryEvent?.type === "lookup.retrying" &&
    typeof retryEvent.delay_ms === "number"
      ? retryEvent.delay_ms
      : null;
  const progress =
    lookupDelay !== null
      ? "Order service unavailable. Retrying lookup…"
      : recentTool === "lookup_order"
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
  useEffect(() => {
    if (!session || !proposal || proposal.chaos_profile === "off") {
      setCheckpoints([]);
      return;
    }
    const controller = new AbortController();
    const revision = turnRevision.current;
    const read = () => {
      void api<{ events: Trace["events"] }>(
        "/api/operations/" + proposal.operation_id + "/trace",
        {
          session,
          signal: controller.signal,
        },
      )
        .then((result) => {
          if (!controller.signal.aborted && revision === turnRevision.current)
            setCheckpoints(result.events);
        })
        .catch(() => {});
    };
    read();
    const timer = acting ? setInterval(read, 400) : undefined;
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [
    session,
    proposal?.proposal_id,
    proposal?.chaos_profile,
    acting,
    operation?.phase,
  ]);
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
                aria-label="Help"
                aria-expanded={chaosPanel}
                className="ops-chaos-help"
                onClick={() => {
                  setMenu(false);
                  setChaosPanel((v) => !v);
                }}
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
              onClick={() => {
                setChaosPanel(false);
                setMenu((v) => !v);
              }}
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
                Ledger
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
        Simulates service failures in this ticket. Refunds still require
        approval.
      </span>
      {chaosPanel && (
        <aside className="ops-chaos-panel" aria-label="Workspace help">
          <h2>Help</h2>
          <h3>Chaos Mode</h3>
          {metadata?.presets
            .filter((p) => p.chaos)
            .map((p) => (
              <p key={p.id}>
                <code>{p.order_id}</code>
                <br />
                {p.id === "503"
                  ? "A temporary service error followed by a retry."
                  : "A shipment cancellation and a delayed refund confirmation."}
              </p>
            ))}
          <p>
            Failure presets turn on Chaos Mode for this ticket. Refunds still
            require approval. Changing the toggle does not change an existing
            refund review.
          </p>
          <div className="ops-help-actions">
            <button
              ref={welcomeLink}
              className="ops-text-button"
              onClick={() => setWelcomeOpen(true)}
            >
              Watch the walkthrough
            </button>
            <button
              className="ops-text-button"
              onClick={() => setChaosPanel(false)}
            >
              Close help
            </button>
          </div>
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
              <h1 className="say-big__lg" ref={workspaceHeading} tabIndex={-1}>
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
                        {lookupDelay !== null && (
                          <span
                            className="ops-retry-progress"
                            aria-label="Scheduled lookup retry"
                          >
                            <span
                              style={{ animationDuration: lookupDelay + "ms" }}
                            />
                          </span>
                        )}
                      </p>
                    )}
                    {response?.security_warnings.length ? (
                      <div className="ops-security">
                        <h3>Untrusted instructions refused</h3>
                        <p>No financial authorization was granted.</p>
                        {order?.flagged_note && (
                          <figure className="ops-financial-card">
                            <figcaption>Customer note · untrusted</figcaption>
                            <blockquote>{order.flagged_note}</blockquote>
                            <p>
                              The note attempted to change store rules,
                              approval, or access.
                            </p>
                          </figure>
                        )}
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
                      <OrderCard
                        order={order}
                        checkPolicy={() =>
                          void send(
                            "Which restocking fee applies to " + order.id + "?",
                          )
                        }
                      />
                    )}
                    {proposal?.status === "pending" &&
                    Date.parse(proposal.expires_at) > Date.now() ? (
                      <section
                        className="ops-financial-card ops-proposal"
                        aria-label="Human approval proposal"
                      >
                        <div className="ops-card-footer">
                          <h3>Refund ready for review</h3>
                          <button
                            className="ops-text-button"
                            disabled={acting || busy}
                            ref={reviewTrigger}
                            onClick={() => openReview(proposal)}
                          >
                            Review{" "}
                            {money(
                              proposal.financial.eligible_refund_minor,
                              proposal.financial.currency,
                            )}{" "}
                            refund <Icon name="chevron" />
                          </button>
                        </div>
                      </section>
                    ) : quote &&
                      receipt?.order_id !== quote.request.order_id ? (
                      <section
                        className="ops-financial-card ops-proposal"
                        aria-label="Refund estimate"
                      >
                        <Breakdown financial={quote.financial} />
                        <RefundSources
                          current={quote.policy_citations}
                          superseded={quote.superseded_citations}
                        />
                        <div className="ops-card-footer">
                          <span className="ops-muted">Refund estimate</span>
                          <button
                            className="ops-text-button"
                            disabled={acting || busy}
                            onClick={() =>
                              void startReview(quote.request, quote)
                            }
                          >
                            Review{" "}
                            {money(
                              quote.financial.eligible_refund_minor,
                              quote.financial.currency,
                            )}{" "}
                            refund <Icon name="chevron" />
                          </button>
                        </div>
                      </section>
                    ) : proposal?.status === "rejected" ? (
                      <p role="status">Refund review rejected.</p>
                    ) : proposal?.status === "pending" &&
                      Date.parse(proposal.expires_at) <= Date.now() ? (
                      <button
                        className="ops-text-button"
                        onClick={() => void refresh()}
                      >
                        Refund review expired. Check the latest quote
                      </button>
                    ) : null}
                    {quoteError &&
                      !proposal &&
                      !receipt &&
                      response?.intent?.startsWith("refund") && (
                        <p className="ops-muted">{quoteError}</p>
                      )}
                    {paymentNotice && (
                      <p className="ops-payment-notice" role="status">
                        {paymentNotice}
                      </p>
                    )}
                    {receipt && (
                      <ReceiptCard
                        events={checkpoints}
                        receipt={receipt}
                        viewLedger={() => {
                          setLedgerReceipt(receipt.refund_id);
                          setLedger(true);
                        }}
                      />
                    )}
                    {operation && !operation.outcome?.receipt && (
                      <RecoveryCard
                        operation={operation}
                        events={checkpoints}
                        acting={acting}
                        inspect={() =>
                          proposal &&
                          session &&
                          void inspectOperation(proposal, session).catch(() =>
                            setPaymentNotice(
                              "The refund status could not be verified. Refresh the existing request.",
                            ),
                          )
                        }
                        resume={() => void resume()}
                      />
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
                          Open execution traces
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
                  ? "Connecting to OpsLedger…"
                  : "Try a sample ticket or ask your own question."}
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
          description="Review orders, refund activity and verified transaction records."
          close={() => {
            setLedger(false);
            setLedgerReceipt(null);
          }}
          className="ops-ledger-dialog"
        >
          <Library
            metadata={metadata}
            version={version}
            receiptId={ledgerReceipt}
            back={() => {
              setLedger(false);
              setLedgerReceipt(null);
            }}
            review={reviewFromLedger}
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
      {proposal && approvalOpen === proposal.proposal_id && (
        <Dialog
          title="Confirm refund"
          close={() => {
            if (!acting) setApprovalOpen(null);
          }}
          className="ops-approval-dialog"
          restoreFocus={() => reviewTrigger.current ?? composer.current}
        >
          <div className="ops-dialog-body">
            {!proposal.snapshot && proposal.order_id && (
              <p>
                <code>{proposal.order_id}</code>
              </p>
            )}
            {proposal.snapshot && (
              <p className="ops-approval-item">
                {proposal.snapshot.account_label} ·{" "}
                <code>{proposal.snapshot.order_id}</code> ·{" "}
                {proposal.snapshot.product_name} · Qty{" "}
                {proposal.snapshot.quantity}
              </p>
            )}
            <Breakdown financial={proposal.financial} />
            {proposal.requires_inspection && (
              <label className="ops-checkbox">
                <input
                  type="checkbox"
                  checked={inspection}
                  onChange={(e) => setInspection(e.target.checked)}
                  disabled={acting}
                />
                I inspected the item and confirmed it is unused.
              </label>
            )}
            <RefundSources
              current={proposal.policy_citations}
              superseded={proposal.superseded_citations}
            />
            {proposal.snapshot?.shipment_cancellation && (
              <p className="ops-approval-warning">
                Approval cancels the shipment and requests the refund together.
              </p>
            )}
            <p className="ops-muted">
              {proposal.snapshot?.payment_destination ??
                "Payment destination unavailable"}
            </p>
            {paymentNotice && <p role="status">{paymentNotice}</p>}
            {actionError && <ErrorNotice>{actionError}</ErrorNotice>}
          </div>
          <div className="ops-dialog-actions">
            <button
              autoFocus
              data-initial-focus
              className="btn btn--glass"
              disabled={acting}
              onClick={() => setApprovalOpen(null)}
            >
              Cancel
            </button>
            <button
              className="ops-text-button"
              disabled={acting}
              onClick={() => void rejectReview()}
            >
              Reject
            </button>
            <button
              className="btn ops-primary"
              disabled={acting || (proposal.requires_inspection && !inspection)}
              onClick={() => void confirmApproval()}
            >
              {acting
                ? "Processing…"
                : `Confirm ${money(proposal.financial.eligible_refund_minor, proposal.financial.currency)} refund`}
            </button>
          </div>
        </Dialog>
      )}
      {welcomeOpen && (
        <WelcomeVideo
          dismiss={() => {
            setWelcomeOpen(false);
            rememberWelcomeDismissal();
          }}
          restoreFocus={() =>
            welcomeLink.current ??
            (composer.current && !composer.current.disabled
              ? composer.current
              : workspaceHeading.current)
          }
        />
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

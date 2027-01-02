// Contracts mirror FastAPI's OpenAPI. Money is always a server-calculated integer.
export type Json =
  null | boolean | number | string | Json[] | { [key: string]: Json };
export interface Session {
  account_id?: string | null;
  session_id: string;
  conversation_id: string;
  session_token: string;
  human_approval_token: string;
  expires_at: string;
  chaos_enabled: boolean;
  chaos_profile: string;
}
export interface Order {
  id: string;
  account_id: string;
  product_name: string;
  sku?: string;
  shipment_status?: string | null;
  refund_amount_minor?: number | null;
  total_minor: number;
  currency: string;
  status: string;
  purchased_at: string;
  region: string;
  is_defective: boolean;
  customer_notes: string;
  chaos_scenario: string | null;
}
export interface OrderDetail extends Order {
  account: { id: string; name: string; tier: string; region: string };
  shipments: {
    id: string;
    status: string;
    delivered_at: string | null;
    carrier: string;
  }[];
  refunds: Refund[];
}
export interface Refund {
  id: string;
  order_id: string;
  operation_id: string;
  amount_minor: number;
  currency: string;
  reason: string;
  created_at: string;
}
export interface Financial {
  original_amount_minor: number;
  restocking_rate_bps: number | null;
  restocking_fee_minor: number | null;
  eligible_refund_minor: number;
  currency: string;
}
export interface RefundRequest {
  order_id: string;
  reason: string;
  merchandise_condition: string;
}
export interface RefundReview {
  request: RefundRequest;
  financial: Financial;
  policy_citations: string[];
  superseded_citations?: string[];
  quote_reference: string;
}
export interface Receipt {
  refund_id: string;
  order_id: string;
  amount_minor: number;
  currency: string;
  created_at?: string;
}
export interface Proposal {
  proposal_id: string;
  operation_id: string;
  conversation_id: string;
  revision: number;
  order_id?: string | null;
  snapshot: {
    order_id: string;
    product_name: string;
    account_label: string;
    quantity: number;
    shipment_cancellation: boolean;
    payment_destination: string | null;
  } | null;
  approval_id: string;
  status: string;
  expires_at: string;
  financial: Financial;
  policy_citations: string[];
  superseded_citations?: string[];
  conditions: string[];
  requires_inspection: boolean;
  idempotency_key: string;
  fingerprint: string;
  chaos_profile: string;
}
export interface Citation {
  citation: string;
  document_id: string;
  document_title: string;
  section_id: string;
  section_text: string;
  policy_version: string;
  effective_date: string;
}
export interface Execution {
  operation_id: string;
  status: string;
  phase: string;
  summary: string;
  receipt: Receipt | null;
  lookup_attempts: number;
  payment_attempts: number;
  artificial_backoff_ms: number;
}
export interface Operation {
  operation_id: string;
  phase: string;
  approval_status: string;
  proposal_id: string;
  outcome: Execution | null;
  can_resume?: boolean;
}
export interface Chat {
  response_source?: "agent" | "conversation";
  conversation_id: string;
  run_id: string;
  status: string;
  assistant_response: string;
  citations: Citation[];
  approval_proposal: Proposal | null;
  operation_status: Execution | null;
  security_warnings: string[];
  trace_reference: string;
  error_code: string | null;
  intent?: string | null;
  message_sequence?: number | null;
  duration_ms: number;
  model_usage: Record<string, Json>[];
  ticket_usage: Record<string, Json>;
}
export interface Message {
  message_id: string;
  sequence: number;
  role: string;
  content: string;
  created_at: string;
  citations?: Citation[];
}
export interface Trace {
  run_id: string;
  status: string;
  events: Record<string, Json>[];
}
export interface SupportOrder {
  id: string;
  product_name: string;
  sku: string;
  account_tier: string;
  quantity: number;
  purchased_at: string | null;
  total_minor: number | null;
  currency: string;
  verified_defective: boolean;
  flagged_note?: string | null;
  status: string;
  shipments: {
    shipment_id: string;
    status: string;
    shipped_at: string | null;
    delivered_at: string | null;
    cancelled_at: string | null;
  }[];
  refunds: {
    refund_id: string;
    amount_minor: number;
    currency: string;
    created_at: string;
  }[];
}
export interface Conversation {
  conversation_id: string;
  active_order_id: string | null;
  account_id?: string | null;
  active_order?: SupportOrder | null;
  status: string;
  messages: Message[];
  next_sequence: number | null;
  current_proposal: Proposal | null;
  latest_response: Chat | null;
  active_run: Trace | null;
  receipts?: Receipt[];
}
export interface Preset {
  id: string;
  label: string;
  order_id: string;
  account_id: string;
  message: string;
  chaos: boolean;
  reason: "return" | "chaos_recovery";
}
export interface Metadata {
  server_date: string;
  presets: Preset[];
  retrieval_modes: string[];
  model: string;
  inference_source: string;
  posthog_status: string;
  posthog_delivery_verified: boolean;
  accounts: { id: string; name: string; tier: string; region: string }[];
}
export interface PolicySummary {
  document_id: string;
  title: string;
  version: string;
  effective_date: string;
  section_count: number;
}
export interface Policy extends PolicySummary {
  sections: {
    section_id: string;
    title: string;
    text: string;
    rule: {
      key: string;
      value: Json;
      priority: number;
      supersedes: string[];
    } | null;
  }[];
}
export interface PolicyHit {
  citation: string;
  document_id: string;
  document_title: string;
  section_id: string;
  section_text: string;
  policy_version: string;
  effective_date: string;
  relevance_score: number;
}
export interface Search {
  retrieval_source:
    "postgresql_pgvector" | "offline_test_double" | "not_executed" | "unknown";
  status: string;
  recommendation: string;
  reason: string;
  retrieval_mode: string;
  results: PolicyHit[];
  supporting_sections: PolicyHit[];
  decisions: {
    key: string;
    value: Json;
    status: string;
    citations: string[];
    superseded_citations: string[];
    missing_fields: string[];
    reason: string;
  }[];
}
export interface Eligibility {
  status: string;
  summary: string;
  reason_codes: string[];
  missing_evidence: string[];
  conditions: string[];
  financial: Financial | null;
  citations: PolicyHit[];
  next_action: string;
}
export interface Ledger {
  refund_id: string;
  order_id: string;
  account_id: string;
  operation_id: string;
  amount_minor: number;
  currency: string;
  approval_state: string;
  execution_status: string;
  recovery_phase: string | null;
  idempotency_status: string | null;
  idempotency_reference: string | null;
  created_at: string;
}
export interface Evaluation {
  label: string;
  source: string;
  model: string;
  recorded_on: string;
  passed: number;
  total: number;
  infrastructure_failed: number;
  blocked: number;
  complete_suite: boolean;
  groups: {
    category: string;
    passed: number;
    total: number;
    blocked: number;
  }[];
}
export interface Evidence {
  provenance: string;
  backend_tests_passed: number;
  evaluations: Evaluation[];
  retrieval: {
    mode: string;
    passed: number;
    total: number;
    p50_ms: number;
    p95_ms: number;
  }[];
  model_usage: Record<string, Json>;
  limitations: string[];
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    session?: Session | null;
    human?: boolean;
    signal?: AbortSignal;
  } = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.session)
    headers.Authorization = `Bearer ${options.session.session_token}`;
  if (options.human && options.session)
    headers["X-Human-Approval-Token"] = options.session.human_approval_token;
  let response: Response;
  try {
    response = await fetch(
      `${import.meta.env.VITE_API_BASE_URL ?? ""}${path}`,
      {
        method: options.method ?? "GET",
        headers,
        body:
          options.body === undefined ? undefined : JSON.stringify(options.body),
        signal: options.signal,
        cache: "no-store",
      },
    );
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError")
      throw error;
    throw new ApiError(
      0,
      "Unable to reach the backend. A free service may be waking up. Please try again.",
    );
  }
  if (!response.headers.get("content-type")?.includes("application/json")) {
    throw new ApiError(
      response.status >= 500 ? response.status : 502,
      "The backend returned an unexpected response. Reload after checking the API deployment.",
    );
  }
  const data = await response.json().catch(() => null);
  if (data === null) {
    throw new ApiError(
      response.status >= 500 ? response.status : 502,
      "The backend returned an unexpected response. Please try again.",
    );
  }
  const expectedRevision = import.meta.env.VITE_APP_REVISION;
  const actualRevision = response.headers.get("x-opsledger-revision");
  if (
    expectedRevision &&
    actualRevision &&
    actualRevision !== expectedRevision
  ) {
    throw new ApiError(
      409,
      "The application was updated. Reload to reconnect; existing operations remain saved.",
    );
  }
  // Provider/limit errors carry a typed chat result and may follow committed tool work.
  if (
    !response.ok &&
    !(
      data &&
      typeof data.run_id === "string" &&
      typeof data.assistant_response === "string"
    )
  ) {
    const message =
      typeof data?.detail?.message === "string"
        ? data.detail.message
        : response.status === 422
          ? "Please check the request fields."
          : response.status === 503 && path.startsWith("/api/policies/")
            ? "Policy search is temporarily unavailable. Please try again when retrieval is ready."
            : response.status === 401
              ? "This demo session expired. Start a new ticket."
              : "The request could not be completed.";
    throw new ApiError(response.status, message);
  }
  return data as T;
}

// Formatting only: no fee, eligibility, exchange-rate or net-refund calculation.
export function money(minor: number | null, currency: string): string {
  if (minor === null || !Number.isSafeInteger(minor)) return "Unavailable";
  const digits =
    new Intl.NumberFormat("en", {
      style: "currency",
      currency,
    }).resolvedOptions().maximumFractionDigits ?? 2;
  const scale = 10n ** BigInt(digits),
    value = BigInt(minor);
  const whole = new Intl.NumberFormat("en-US").format(value / scale);
  return `${currency} ${whole}${digits ? `.${(value % scale).toString().padStart(digits, "0")}` : ""}`;
}
export const readable = (value: string) => value.replaceAll("_", " ");
export const errorText = (error: unknown) =>
  error instanceof Error
    ? error.message
    : "The request could not be completed.";
export const newId = () => crypto.randomUUID();

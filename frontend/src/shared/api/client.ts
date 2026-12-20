// Typed REST client. The backend snapshot is the only source of truth: nothing
// here infers business state.

import type {
  ConflictDto,
  DeletionRequestDto,
  FollowUpDto,
  DevLoginResponse,
  DevUser,
  IntentAnalysisResponse,
  MeResponse,
  MessageAccepted,
  MessageDto,
  QuestionPlan,
  ReportDetail,
  ReportMarkdown,
  ReportRequestResponse,
  ReportSummary,
  RequirementDetail,
  RequirementListResponse,
  SessionCreated,
  SessionDetail,
  SessionSummary,
  TemplateSummary,
} from "./types";
import type { ApiErrorBody } from "./types";

const TOKEN_KEY = "roster_token";

export const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export function getToken(): string | null {
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly details: Record<string, unknown>;

  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.name = "ApiError";
    this.status = status;
    this.code = body.code;
    this.requestId = body.request_id ?? null;
    this.details = body.details ?? {};
  }
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  body?: unknown;
  idempotencyKey?: string;
  signal?: AbortSignal;
  raw?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.idempotencyKey) headers["Idempotency-Key"] = options.idempotencyKey;

  const response = await fetch(`${API_BASE}${path}`, {
    method: options.method ?? "GET",
    headers,
    credentials: "include",
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  const payload: unknown = text ? JSON.parse(text) : {};
  if (!response.ok) {
    const body = payload as ApiErrorBody;
    throw new ApiError(response.status, {
      code: body.code ?? "UNKNOWN_ERROR",
      message: body.message ?? `请求失败 (${response.status})`,
      request_id: body.request_id ?? null,
      details: body.details ?? {},
    });
  }
  return payload as T;
}

type QueryValue = string | number | boolean | undefined | null | string[];

function query(params: Record<string, QueryValue>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      if (!value.length) continue;
      for (const item of value) search.append(key, item);
      continue;
    }
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const api = {
  devLogin: (subject?: string) =>
    request<DevLoginResponse>("/auth/dev-login", {
      method: "POST",
      body: subject ? { subject } : {},
    }),
  devUsers: () => request<DevUser[]>("/auth/dev-users"),
  me: () => request<MeResponse>("/auth/me"),
  templates: () => request<TemplateSummary[]>("/templates"),

  listSessions: (cursor?: string, limit = 20) =>
    request<{ items: SessionSummary[]; next_cursor: string | null }>(
      `/sessions${query({ cursor, limit })}`,
    ),
  createSession: (body: {
    title: string;
    scenario_type: string;
    template_code?: string;
    declared_business_role?: string | null;
    scope?: Record<string, unknown>;
  }) =>
    request<SessionCreated>("/sessions", {
      method: "POST",
      body,
      idempotencyKey: newIdempotencyKey(),
    }),
  getSession: (sessionId: string) => request<SessionDetail>(`/sessions/${sessionId}`),
  listMessages: (sessionId: string, cursor?: string, limit = 50) =>
    request<{ items: MessageDto[]; next_cursor: string | null }>(
      `/sessions/${sessionId}/messages${query({ cursor, limit })}`,
    ),
  sendMessage: (sessionId: string, content: string) =>
    request<MessageAccepted>(`/sessions/${sessionId}/messages`, {
      method: "POST",
      body: { content },
      idempotencyKey: newIdempotencyKey(),
    }),
  getMessage: (messageId: string) => request<MessageDto>(`/messages/${messageId}`),
  getAnalysis: (messageId: string) =>
    request<IntentAnalysisResponse>(`/messages/${messageId}/analysis`),
  listRequirements: (
    sessionId: string,
    filters: Record<string, string | boolean | string[] | undefined>,
    cursor?: string,
    limit = 50,
  ) =>
    request<RequirementListResponse>(
      `/sessions/${sessionId}/requirements${query({ ...filters, cursor, limit })}`,
    ),
  getRequirement: (requirementId: string) =>
    request<RequirementDetail>(`/requirements/${requirementId}`),
  getQuestionPlan: (sessionId: string) =>
    request<QuestionPlan>(`/sessions/${sessionId}/question-plan`),
  listConflicts: (sessionId: string, status?: string) =>
    request<{ items: ConflictDto[] }>(`/sessions/${sessionId}/conflicts${query({ status })}`),
  listFollowUps: (sessionId: string, status?: string) =>
    request<{ items: FollowUpDto[] }>(`/sessions/${sessionId}/follow-ups${query({ status })}`),
  requestReport: (
    sessionId: string,
    body: { report_type: string; requested_after_input_seq?: number | null },
  ) =>
    request<ReportRequestResponse>(`/sessions/${sessionId}/reports`, {
      method: "POST",
      body,
      idempotencyKey: newIdempotencyKey(),
    }),
  getReportRequest: (requestId: string) =>
    request<ReportRequestResponse>(`/report-requests/${requestId}`),
  listReports: (sessionId: string) => request<ReportSummary[]>(`/sessions/${sessionId}/reports`),
  getReport: (reportId: string) => request<ReportDetail>(`/reports/${reportId}`),
  getReportMarkdown: (reportId: string) =>
    request<ReportMarkdown>(`/reports/${reportId}/markdown`),

  createDeletion: (body: {
    resource_type: string;
    resource_ids: string[];
    reason: string;
    legal_basis: string;
    retention_policy_version: string;
  }) =>
    request<DeletionRequestDto>("/admin/deletions", {
      method: "POST",
      body,
      idempotencyKey: newIdempotencyKey(),
    }),
  getDeletion: (requestId: string) => request<DeletionRequestDto>(`/admin/deletions/${requestId}`),
  approveDeletion: (requestId: string, note: string) =>
    request<DeletionRequestDto>(`/admin/deletions/${requestId}/approve`, {
      method: "POST",
      body: { expected_status: "PENDING_APPROVAL", approval_note: note },
      idempotencyKey: newIdempotencyKey(),
    }),
  rejectDeletion: (requestId: string, reason: string) =>
    request<DeletionRequestDto>(`/admin/deletions/${requestId}/reject`, {
      method: "POST",
      body: { expected_status: "PENDING_APPROVAL", rejection_reason: reason },
      idempotencyKey: newIdempotencyKey(),
    }),
  executeDeletion: (requestId: string) =>
    request<DeletionRequestDto>(`/admin/deletions/${requestId}/execute`, {
      method: "POST",
      body: { expected_status: "APPROVED", confirmation: "EXECUTE" },
      idempotencyKey: newIdempotencyKey(),
    }),
};

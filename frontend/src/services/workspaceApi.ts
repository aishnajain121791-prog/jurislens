import { ApiError } from "./authApi";
import { withCsrfHeaders } from "./csrf";
import { getApiUrl } from "./healthApi";
import type { MessageResponse } from "../types/auth";
import type {
  ActiveSessionItem,
  AdminAuditLogPageResponse,
  AdminDashboardResponse,
  AdminUserItem,
  AuditChainVerificationResponse,
  ClearHistoryResponse,
  DashboardResponse,
  LoginHistoryItem,
  PIIApprovedRedaction,
  PIIDetectResponse,
  PIIRedactResponse,
  RetentionCleanupResponse,
  SecurityEventItem,
  SettingsResponse,
} from "../types/workspace";

async function requestWorkspaceJson<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = withCsrfHeaders(init.method, {
    Accept: "application/json",
    ...(init.body ? { "Content-Type": "application/json" } : {}),
    ...init.headers,
  });
  const response = await fetch(getApiUrl(path), {
    ...init,
    credentials: "include",
    headers,
  });

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Request failed with status ${response.status}`;
    throw new ApiError(detail, response.status);
  }

  return payload as T;
}

export function fetchDashboard(): Promise<DashboardResponse> {
  return requestWorkspaceJson<DashboardResponse>("/api/dashboard", {
    method: "GET",
  });
}

export function fetchSettings(): Promise<SettingsResponse> {
  return requestWorkspaceJson<SettingsResponse>("/api/settings", {
    method: "GET",
  });
}

export function updateProfileName(
  full_name: string,
): Promise<SettingsResponse> {
  return requestWorkspaceJson<SettingsResponse>("/api/settings/profile", {
    method: "PATCH",
    body: JSON.stringify({ full_name }),
  });
}

export function updateAIConfig(payload: {
  llm_provider: "gemini" | "openai";
  llm_model?: string | null;
  gemini_api_key?: string | null;
  openai_api_key?: string | null;
  clear_gemini_api_key?: boolean;
  clear_openai_api_key?: boolean;
}): Promise<SettingsResponse> {
  return requestWorkspaceJson<SettingsResponse>("/api/settings/ai-config", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function updateRetentionPolicy(payload: {
  document_retention_days: number | null;
  conversation_retention_days: number | null;
}): Promise<SettingsResponse> {
  return requestWorkspaceJson<SettingsResponse>("/api/settings/retention", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function runRetentionNow(): Promise<RetentionCleanupResponse> {
  return requestWorkspaceJson<RetentionCleanupResponse>(
    "/api/settings/retention/run-now",
    { method: "POST" },
  );
}

export function clearWorkspaceHistory(
  scope: "conversations" | "analyses" | "all_history",
): Promise<ClearHistoryResponse> {
  return requestWorkspaceJson<ClearHistoryResponse>(
    "/api/settings/clear-history",
    {
      method: "POST",
      body: JSON.stringify({ scope }),
    },
  );
}

export function deleteAccount(payload: {
  password: string;
  totp_code?: string;
  confirmation: "DELETE";
}): Promise<MessageResponse> {
  return requestWorkspaceJson<MessageResponse>(
    "/api/settings/delete-account",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export function fetchActiveSessions(): Promise<ActiveSessionItem[]> {
  return requestWorkspaceJson<ActiveSessionItem[]>("/api/security/sessions", {
    method: "GET",
  });
}

export function revokeSession(sessionId: string): Promise<MessageResponse> {
  return requestWorkspaceJson<MessageResponse>(
    `/api/security/sessions/${sessionId}`,
    { method: "DELETE" },
  );
}

export function revokeOtherSessions(): Promise<MessageResponse> {
  return requestWorkspaceJson<MessageResponse>(
    "/api/security/sessions/revoke-others",
    { method: "POST" },
  );
}

export function fetchLoginHistory(): Promise<LoginHistoryItem[]> {
  return requestWorkspaceJson<LoginHistoryItem[]>(
    "/api/security/login-history",
    { method: "GET" },
  );
}

export function fetchSecurityEvents(): Promise<SecurityEventItem[]> {
  return requestWorkspaceJson<SecurityEventItem[]>("/api/security/events", {
    method: "GET",
  });
}

export function changePassword(
  current_password: string,
  new_password: string,
): Promise<MessageResponse> {
  return requestWorkspaceJson<MessageResponse>("/api/security/change-password", {
    method: "POST",
    body: JSON.stringify({ current_password, new_password }),
  });
}

export function fetchAdminDashboard(): Promise<AdminDashboardResponse> {
  return requestWorkspaceJson<AdminDashboardResponse>("/api/admin/dashboard", {
    method: "GET",
  });
}

export function fetchAdminUsers(search?: string): Promise<AdminUserItem[]> {
  const qs = search?.trim()
    ? `?search=${encodeURIComponent(search.trim())}`
    : "";
  return requestWorkspaceJson<AdminUserItem[]>(`/api/admin/users${qs}`, {
    method: "GET",
  });
}

export function updateAdminUser(
  userId: string,
  payload: {
    is_active?: boolean;
    unlock_account?: boolean;
    role?: "user" | "admin";
  },
): Promise<AdminUserItem> {
  return requestWorkspaceJson<AdminUserItem>(`/api/admin/users/${userId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchAdminAuditLogs(params: {
  action?: string;
  page?: number;
  page_size?: number;
}): Promise<AdminAuditLogPageResponse> {
  const q = new URLSearchParams();
  if (params.action?.trim()) q.set("action", params.action.trim());
  if (params.page) q.set("page", String(params.page));
  if (params.page_size) q.set("page_size", String(params.page_size));
  const suffix = q.toString() ? `?${q.toString()}` : "";
  return requestWorkspaceJson<AdminAuditLogPageResponse>(
    `/api/admin/audit-logs${suffix}`,
    { method: "GET" },
  );
}

export function verifyAuditLogChain(): Promise<AuditChainVerificationResponse> {
  return requestWorkspaceJson<AuditChainVerificationResponse>(
    "/api/admin/audit-logs/verify",
    { method: "GET" },
  );
}

export function detectDocumentPII(
  documentId: string,
): Promise<PIIDetectResponse> {
  return requestWorkspaceJson<PIIDetectResponse>(
    `/api/documents/${documentId}/pii/detect`,
    { method: "POST" },
  );
}

export function redactDocumentCopy(
  documentId: string,
  redactions: PIIApprovedRedaction[],
): Promise<PIIRedactResponse> {
  return requestWorkspaceJson<PIIRedactResponse>(
    `/api/documents/${documentId}/pii/redact`,
    {
      method: "POST",
      body: JSON.stringify({ redactions }),
    },
  );
}

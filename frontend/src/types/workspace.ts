import type { DocumentItem } from "./documents";

export interface StatusBreakdownItem {
  status: string;
  count: number;
}

export interface ActivityTrendPoint {
  date: string;
  uploads: number;
  messages: number;
  summaries: number;
}

export interface DashboardTotals {
  documents: number;
  completed_documents: number;
  chunks: number;
  conversations: number;
  summaries: number;
  extracted_clauses: number;
  risk_assessments: number;
  high_risks: number;
  storage_bytes: number;
}

export interface DashboardRecentDocument {
  id: string;
  original_filename: string;
  status: string;
  page_count: number | null;
  created_at: string;
}

export interface DashboardRecentConversation {
  id: string;
  title: string;
  message_count: number;
  updated_at: string;
}

export interface DashboardRecentSummary {
  id: string;
  document_id: string;
  document_name: string;
  summary_length: string;
  created_at: string;
}

export interface DashboardResponse {
  totals: DashboardTotals;
  status_breakdown: StatusBreakdownItem[];
  activity_trends: ActivityTrendPoint[];
  recent_documents: DashboardRecentDocument[];
  recent_conversations: DashboardRecentConversation[];
  recent_summaries: DashboardRecentSummary[];
}

export interface SettingsResponse {
  profile: {
    id: string;
    email: string;
    full_name: string;
    role: string;
    is_verified: boolean;
    is_2fa_enabled: boolean;
    created_at: string;
  };
  ai_config: {
    llm_provider: "gemini" | "openai";
    llm_model: string | null;
    has_gemini_api_key: boolean;
    has_openai_api_key: boolean;
    env_fallback_configured: boolean;
    effective_configured: boolean;
  };
  retention: {
    document_retention_days: number | null;
    conversation_retention_days: number | null;
    last_retention_cleanup_at: string | null;
  };
  privacy: {
    encryption_at_rest: string;
    active_key_id: string;
    session_policy: string;
    document_isolation: string;
    pii_logging_policy: string;
    disclaimer: string;
  };
}

export interface RetentionCleanupResponse {
  deleted_documents: number;
  deleted_conversations: number;
  ran_at: string;
}

export interface ClearHistoryResponse {
  cleared_conversations: number;
  cleared_summaries: number;
  cleared_clauses: number;
  cleared_risks: number;
  cleared_comparisons: number;
}

export interface ActiveSessionItem {
  id: string;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface LoginHistoryItem {
  id: string;
  email_attempted: string;
  success: boolean;
  failure_reason: string | null;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
}

export interface SecurityEventItem {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  ip_address: string | null;
  metadata_json: Record<string, unknown> | null;
  created_at: string;
}

export interface SuspiciousActivityItem {
  email_attempted: string;
  ip_address: string | null;
  failed_attempts_24h: number;
  last_attempt_at: string;
  locked: boolean;
}

export interface AdminAuditLogItem {
  id: string;
  sequence_number: number | null;
  prev_hash: string | null;
  entry_hash: string | null;
  user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  ip_address: string | null;
  metadata_json: Record<string, unknown> | null;
  created_at: string;
}

export interface AuditChainVerificationResponse {
  valid: boolean;
  total_entries: number;
  chained_entries: number;
  verified_entries: number;
  legacy_entries: number;
  latest_hash: string | null;
  broken_entry_id: string | null;
  broken_reason: string | null;
}

export interface AdminSystemHealth {
  database_ok: boolean;
  app_version: string;
  app_env: string;
  active_encryption_key_id: string;
  encryption_key_configured: boolean;
  clamav_enabled: boolean;
  llm_provider: string;
  llm_configured: boolean;
  allow_admin_break_glass_content_access: boolean;
  retention_cleanup_interval_seconds: number;
  total_storage_bytes: number;
}

export interface AdminDashboardResponse {
  failed_logins_24h: number;
  failed_logins_7d: number;
  failed_logins_total: number;
  locked_accounts_count: number;
  total_users: number;
  active_users: number;
  total_documents: number;
  uploads_24h: number;
  uploads_7d: number;
  failed_jobs_count: number;
  rate_limit_events_7d: number;
  injection_flags_total: number;
  suspicious_activity: SuspiciousActivityItem[];
  rate_limit_events: AdminAuditLogItem[];
  upload_activity: ActivityTrendPoint[];
  login_failure_reasons: StatusBreakdownItem[];
  system_health: AdminSystemHealth;
  audit_chain: AuditChainVerificationResponse;
}

export interface AdminUserItem {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  is_verified: boolean;
  is_2fa_enabled: boolean;
  failed_login_attempts: number;
  locked_until: string | null;
  document_count: number;
  active_session_count: number;
  created_at: string;
}

export interface AdminAuditLogPageResponse {
  items: AdminAuditLogItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export type PIICategory = "email" | "phone" | "government_id" | "financial";

export interface PIIFindingItem {
  finding_id: string;
  category: PIICategory;
  matched_text: string;
  masked_preview: string;
  page_number: number;
  occurrences: number;
  selected_by_default: boolean;
}

export interface PIIDetectResponse {
  document_id: string;
  document_name: string;
  total_findings: number;
  findings: PIIFindingItem[];
  disclaimer: string;
}

export interface PIIApprovedRedaction {
  category: PIICategory;
  exact_text: string;
  replacement?: string | null;
}

export interface PIIRedactResponse {
  source_document_id: string;
  source_document_name: string;
  redacted_document: DocumentItem;
  applied_redactions_count: number;
  original_preserved: boolean;
}

"""Pydantic schemas for Dashboard, Settings, Security Center, Admin Security, and PII Redaction."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.documents import DocumentResponse


class StatusBreakdownItem(BaseModel):
    """Aggregate count grouped by status or category."""

    status: str
    count: int


class ActivityTrendPoint(BaseModel):
    """Daily activity aggregate bucket built strictly from database timestamps."""

    date: str
    uploads: int = 0
    messages: int = 0
    summaries: int = 0


class DashboardTotals(BaseModel):
    """Real database totals scoped strictly to the current user."""

    documents: int
    completed_documents: int
    chunks: int
    conversations: int
    summaries: int
    extracted_clauses: int
    risk_assessments: int
    high_risks: int
    storage_bytes: int


class DashboardRecentDocument(BaseModel):
    """Recent document item shown on the dashboard."""

    id: str
    original_filename: str
    status: str
    page_count: int | None
    created_at: datetime


class DashboardRecentConversation(BaseModel):
    """Recent conversation item shown on the dashboard."""

    id: str
    title: str
    message_count: int
    updated_at: datetime


class DashboardRecentSummary(BaseModel):
    """Recent summary item shown on the dashboard."""

    id: str
    document_id: str
    document_name: str
    summary_length: str
    created_at: datetime


class DashboardResponse(BaseModel):
    """Real DB-backed aggregate workspace overview."""

    totals: DashboardTotals
    status_breakdown: list[StatusBreakdownItem]
    activity_trends: list[ActivityTrendPoint]
    recent_documents: list[DashboardRecentDocument]
    recent_conversations: list[DashboardRecentConversation]
    recent_summaries: list[DashboardRecentSummary]


class SettingsProfileInfo(BaseModel):
    """User account details displayed in Settings."""

    id: str
    email: EmailStr
    full_name: str
    role: str
    is_verified: bool
    is_2fa_enabled: bool
    created_at: datetime


class SettingsAIConfigInfo(BaseModel):
    """Server-side LLM provider status (encrypted keys are never returned)."""

    llm_provider: Literal["gemini", "openai"]
    llm_model: str | None
    has_gemini_api_key: bool
    has_openai_api_key: bool
    env_fallback_configured: bool
    effective_configured: bool


class SettingsRetentionInfo(BaseModel):
    """Document and conversation retention windows."""

    document_retention_days: int | None
    conversation_retention_days: int | None
    last_retention_cleanup_at: datetime | None


class SettingsPrivacyInfo(BaseModel):
    """Runtime security and privacy guarantees."""

    encryption_at_rest: str
    active_key_id: str
    session_policy: str
    document_isolation: str
    pii_logging_policy: str
    disclaimer: str


class SettingsResponse(BaseModel):
    """Combined settings payload without exposing sensitive key material."""

    profile: SettingsProfileInfo
    ai_config: SettingsAIConfigInfo
    retention: SettingsRetentionInfo
    privacy: SettingsPrivacyInfo


class ProfileUpdateRequest(BaseModel):
    """Update editable account profile fields."""

    full_name: str = Field(min_length=2, max_length=120)


class AIConfigUpdateRequest(BaseModel):
    """Update per-user LLM provider/model and store API keys encrypted server-side."""

    llm_provider: Literal["gemini", "openai"]
    llm_model: str | None = Field(default=None, max_length=120)
    gemini_api_key: str | None = Field(default=None, max_length=512)
    openai_api_key: str | None = Field(default=None, max_length=512)
    clear_gemini_api_key: bool = False
    clear_openai_api_key: bool = False


class RetentionUpdateRequest(BaseModel):
    """Update optional retention windows in days (null disables automatic purge)."""

    document_retention_days: int | None = Field(default=None, ge=1, le=3650)
    conversation_retention_days: int | None = Field(default=None, ge=1, le=3650)


class RetentionCleanupResponse(BaseModel):
    """Result summary from an on-demand retention sweep."""

    deleted_documents: int
    deleted_conversations: int
    ran_at: datetime


class ClearHistoryRequest(BaseModel):
    """Clear selected workspace history categories for the current user."""

    scope: Literal["conversations", "analyses", "all_history"] = "all_history"


class ClearHistoryResponse(BaseModel):
    """Counts of history rows removed for the user."""

    cleared_conversations: int
    cleared_summaries: int
    cleared_clauses: int
    cleared_risks: int
    cleared_comparisons: int


class DeleteAccountRequest(BaseModel):
    """Confirmation payload required to permanently cascade-delete a user account."""

    password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, min_length=6, max_length=12)
    confirmation: Literal["DELETE"]


class ActiveSessionItem(BaseModel):
    """Active authenticated session entry."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    ip_address: str | None
    user_agent: str | None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    is_current: bool


class LoginHistoryItem(BaseModel):
    """Recorded authentication attempt for the current user."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email_attempted: str
    success: bool
    failure_reason: str | None
    ip_address: str | None
    user_agent: str | None
    created_at: datetime


class SecurityEventItem(BaseModel):
    """Security-related audit trail entry for the current user."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    action: str
    resource_type: str
    resource_id: str | None
    ip_address: str | None
    metadata_json: dict[str, Any] | None
    created_at: datetime


class ChangePasswordRequest(BaseModel):
    """Change authenticated user password after verifying current password."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class SuspiciousActivityItem(BaseModel):
    """Repeated failed-login or lockout indicator grouped from LoginHistory."""

    email_attempted: str
    ip_address: str | None
    failed_attempts_24h: int
    last_attempt_at: datetime
    locked: bool


class AdminAuditLogItem(BaseModel):
    """Read-only hash-chained audit log record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    sequence_number: int | None
    prev_hash: str | None
    entry_hash: str | None
    user_id: str | None
    action: str
    resource_type: str
    resource_id: str | None
    ip_address: str | None
    metadata_json: dict[str, Any] | None
    created_at: datetime


class AuditChainVerificationResponse(BaseModel):
    """Tamper-evidence verification status across audit_logs."""

    valid: bool
    total_entries: int
    chained_entries: int
    verified_entries: int
    legacy_entries: int
    latest_hash: str | None
    broken_entry_id: str | None
    broken_reason: str | None


class AdminSystemHealth(BaseModel):
    """Live runtime and cryptographic subsystem indicators (no secrets exposed)."""

    database_ok: bool
    app_version: str
    app_env: str
    active_encryption_key_id: str
    encryption_key_configured: bool
    clamav_enabled: bool
    llm_provider: str
    llm_configured: bool
    allow_admin_break_glass_content_access: bool
    retention_cleanup_interval_seconds: int
    total_storage_bytes: int


class AdminDashboardResponse(BaseModel):
    """Aggregated admin security & operational metrics from real DB tables."""

    failed_logins_24h: int
    failed_logins_7d: int
    failed_logins_total: int
    locked_accounts_count: int
    total_users: int
    active_users: int
    total_documents: int
    uploads_24h: int
    uploads_7d: int
    failed_jobs_count: int
    rate_limit_events_7d: int
    injection_flags_total: int
    suspicious_activity: list[SuspiciousActivityItem]
    rate_limit_events: list[AdminAuditLogItem]
    upload_activity: list[ActivityTrendPoint]
    login_failure_reasons: list[StatusBreakdownItem]
    system_health: AdminSystemHealth
    audit_chain: AuditChainVerificationResponse


class AdminUserItem(BaseModel):
    """User account summary exposed to admin management panel."""

    id: str
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    is_verified: bool
    is_2fa_enabled: bool
    failed_login_attempts: int
    locked_until: datetime | None
    document_count: int
    active_session_count: int
    created_at: datetime


class AdminUserUpdateRequest(BaseModel):
    """Admin action payload to toggle active status, role, or clear lockout."""

    is_active: bool | None = None
    unlock_account: bool = False
    role: Literal["user", "admin"] | None = None


class AdminAuditLogPageResponse(BaseModel):
    """Paginated read-only hash-chained audit logs."""

    items: list[AdminAuditLogItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class AdminDocumentContentAccessRequest(BaseModel):
    """Explicit break-glass audit justification payload (blocked by default)."""

    reason: str = Field(min_length=15, max_length=500)


class AdminDocumentContentResponse(BaseModel):
    """Returned only when break-glass config is explicitly enabled and audited."""

    document_id: str
    owner_id: str
    original_filename: str
    audited: bool
    warning: str
    excerpt: str


PIICategory = Literal["email", "phone", "government_id", "financial"]


class PIIFindingItem(BaseModel):
    """Detected candidate PII string presented for user review before redaction."""

    finding_id: str
    category: PIICategory
    matched_text: str
    masked_preview: str
    page_number: int
    occurrences: int
    selected_by_default: bool = True


class PIIDetectResponse(BaseModel):
    """PII scan results for user confirmation (never alters original document)."""

    document_id: str
    document_name: str
    total_findings: int
    findings: list[PIIFindingItem]
    disclaimer: str = (
        "Automated pattern detection may require manual verification. "
        "Review every finding before redacting."
    )


class PIIApprovedRedaction(BaseModel):
    """User-approved PII literal to redact inside a separate copy."""

    category: PIICategory
    exact_text: str = Field(min_length=1, max_length=200)
    replacement: str | None = Field(default=None, max_length=64)


class PIIRedactRequest(BaseModel):
    """Reviewed redaction instructions applied solely to a newly created copy."""

    redactions: list[PIIApprovedRedaction] = Field(min_length=1)


class PIIRedactResponse(BaseModel):
    """Confirmation that a separate redacted document copy was created."""

    source_document_id: str
    source_document_name: str
    redacted_document: DocumentResponse
    applied_redactions_count: int
    original_preserved: bool = True

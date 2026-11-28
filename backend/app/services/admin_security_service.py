"""Admin-only security dashboard, user management, read-only audit viewer, and break-glass guard."""

import math
from datetime import timedelta
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import asc, desc, func, select, text, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.encryption import FileEncryptionService
from app.core.security import as_utc
from app.models import (
    AuditLog,
    Document,
    LoginHistory,
    ProcessingJob,
    User,
    UserRole,
    UserSession,
)
from app.models.base import utc_now
from app.rag.llm import get_llm_client
from app.schemas.workspace import (
    ActivityTrendPoint,
    AdminAuditLogItem,
    AdminAuditLogPageResponse,
    AdminDashboardResponse,
    AdminDocumentContentResponse,
    AdminSystemHealth,
    AdminUserItem,
    AdminUserUpdateRequest,
    AuditChainVerificationResponse,
    StatusBreakdownItem,
    SuspiciousActivityItem,
)
from app.services.audit_service import append_audit_log, verify_audit_log_chain


def get_admin_security_dashboard(db: Session, *, settings: Settings) -> AdminDashboardResponse:
    """Aggregate real failed logins, suspicious activity, uploads, rate limits, and health."""
    now = utc_now()
    cutoff_24h = now - timedelta(hours=24)
    cutoff_7d = now - timedelta(days=7)

    failed_24h = (
        db.scalar(
            select(func.count())
            .select_from(LoginHistory)
            .where(LoginHistory.success.is_(False), LoginHistory.created_at >= cutoff_24h)
        )
        or 0
    )
    failed_7d = (
        db.scalar(
            select(func.count())
            .select_from(LoginHistory)
            .where(LoginHistory.success.is_(False), LoginHistory.created_at >= cutoff_7d)
        )
        or 0
    )
    failed_total = (
        db.scalar(
            select(func.count())
            .select_from(LoginHistory)
            .where(LoginHistory.success.is_(False))
        )
        or 0
    )
    locked_accounts_count = (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.locked_until.is_not(None), User.locked_until > now)
        )
        or 0
    )
    total_users = db.scalar(select(func.count()).select_from(User)) or 0
    active_users = (
        db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))) or 0
    )
    total_documents = db.scalar(select(func.count()).select_from(Document)) or 0
    uploads_24h = (
        db.scalar(
            select(func.count()).select_from(Document).where(Document.created_at >= cutoff_24h)
        )
        or 0
    )
    uploads_7d = (
        db.scalar(
            select(func.count()).select_from(Document).where(Document.created_at >= cutoff_7d)
        )
        or 0
    )
    failed_jobs_count = (
        db.scalar(
            select(func.count())
            .select_from(ProcessingJob)
            .where(ProcessingJob.status == "failed")
        )
        or 0
    )
    rate_limit_7d = (
        db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.action.in_(["security.rate_limit_exceeded", "auth.account_locked"]),
                AuditLog.created_at >= cutoff_7d,
            )
        )
        or 0
    )
    injection_flags_total = (
        db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "chat.prompt_injection_flagged")
        )
        or 0
    )

    # Suspicious activity: emails/IPs with >= 2 failed attempts in last 24h
    suspicious_rows = db.execute(
        select(
            LoginHistory.email_attempted,
            LoginHistory.ip_address,
            func.count(LoginHistory.id),
            func.max(LoginHistory.created_at),
        )
        .where(LoginHistory.success.is_(False), LoginHistory.created_at >= cutoff_24h)
        .group_by(LoginHistory.email_attempted, LoginHistory.ip_address)
        .having(func.count(LoginHistory.id) >= 2)
        .order_by(desc(func.count(LoginHistory.id)))
        .limit(15)
    ).all()

    locked_emails = set(
        db.scalars(
            select(User.email).where(User.locked_until.is_not(None), User.locked_until > now)
        ).all()
    )
    suspicious_activity = [
        SuspiciousActivityItem(
            email_attempted=str(email_att),
            ip_address=ip_addr,
            failed_attempts_24h=int(cnt),
            last_attempt_at=last_dt,
            locked=str(email_att) in locked_emails,
        )
        for email_att, ip_addr, cnt, last_dt in suspicious_rows
    ]

    rate_limit_rows = list(
        db.scalars(
            select(AuditLog)
            .where(
                AuditLog.action.in_(["security.rate_limit_exceeded", "auth.account_locked"])
            )
            .order_by(desc(AuditLog.created_at))
            .limit(20)
        ).all()
    )
    rate_limit_events = [AdminAuditLogItem.model_validate(r) for r in rate_limit_rows]

    # 14-day global upload & security activity
    today = now.date()
    start_day = today - timedelta(days=13)
    trend_cutoff = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=13)
    buckets: dict[str, dict[str, int]] = {
        (start_day + timedelta(days=i)).isoformat(): {"uploads": 0, "failed_logins": 0}
        for i in range(14)
    }
    for dt in db.scalars(
        select(Document.created_at).where(Document.created_at >= trend_cutoff)
    ).all():
        key = as_utc(dt).date().isoformat()
        if key in buckets:
            buckets[key]["uploads"] += 1
    for dt in db.scalars(
        select(LoginHistory.created_at).where(
            LoginHistory.success.is_(False),
            LoginHistory.created_at >= trend_cutoff,
        )
    ).all():
        key = as_utc(dt).date().isoformat()
        if key in buckets:
            buckets[key]["failed_logins"] += 1

    upload_activity = [
        ActivityTrendPoint(
            date=day_key,
            uploads=vals["uploads"],
            messages=vals["failed_logins"],
            summaries=0,
        )
        for day_key, vals in buckets.items()
    ]

    reason_rows = db.execute(
        select(
            func.coalesce(LoginHistory.failure_reason, "unknown"),
            func.count(LoginHistory.id),
        )
        .where(LoginHistory.success.is_(False))
        .group_by(LoginHistory.failure_reason)
    ).all()
    login_failure_reasons = [
        StatusBreakdownItem(status=str(reason), count=int(cnt))
        for reason, cnt in sorted(reason_rows, key=lambda r: int(r[1]), reverse=True)
    ]

    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    total_storage_bytes = (
        db.scalar(select(func.coalesce(func.sum(Document.file_size_bytes), 0))) or 0
    )
    encryption_configured = False
    try:
        FileEncryptionService.from_settings(settings)
        encryption_configured = True
    except HTTPException:
        encryption_configured = False

    llm_client = get_llm_client(settings)
    system_health = AdminSystemHealth(
        database_ok=db_ok,
        app_version=settings.app_version,
        app_env=settings.app_env,
        active_encryption_key_id=settings.file_encryption_key_id,
        encryption_key_configured=encryption_configured,
        clamav_enabled=settings.clamav_enabled,
        llm_provider=settings.llm_provider,
        llm_configured=llm_client.is_configured(),
        allow_admin_break_glass_content_access=settings.allow_admin_break_glass_content_access,
        retention_cleanup_interval_seconds=settings.retention_cleanup_interval_seconds,
        total_storage_bytes=int(total_storage_bytes),
    )

    chain_status = AuditChainVerificationResponse(**verify_audit_log_chain(db))

    return AdminDashboardResponse(
        failed_logins_24h=int(failed_24h),
        failed_logins_7d=int(failed_7d),
        failed_logins_total=int(failed_total),
        locked_accounts_count=int(locked_accounts_count),
        total_users=int(total_users),
        active_users=int(active_users),
        total_documents=int(total_documents),
        uploads_24h=int(uploads_24h),
        uploads_7d=int(uploads_7d),
        failed_jobs_count=int(failed_jobs_count),
        rate_limit_events_7d=int(rate_limit_7d),
        injection_flags_total=int(injection_flags_total),
        suspicious_activity=suspicious_activity,
        rate_limit_events=rate_limit_events,
        upload_activity=upload_activity,
        login_failure_reasons=login_failure_reasons,
        system_health=system_health,
        audit_chain=chain_status,
    )


def list_admin_users(db: Session, *, search: str | None = None) -> list[AdminUserItem]:
    """List users with document and active session counts for admin user management."""
    now = utc_now()
    stmt = select(User).order_by(asc(User.created_at))
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(User.email.ilike(q) | User.full_name.ilike(q))
    users = list(db.scalars(stmt).all())

    doc_counts = dict(
        db.execute(
            select(Document.user_id, func.count(Document.id)).group_by(Document.user_id)
        ).all()
    )
    session_counts = dict(
        db.execute(
            select(UserSession.user_id, func.count(UserSession.id))
            .where(UserSession.revoked_at.is_(None), UserSession.expires_at > now)
            .group_by(UserSession.user_id)
        ).all()
    )
    return [
        AdminUserItem(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=u.role,
            is_active=u.is_active,
            is_verified=u.is_verified,
            is_2fa_enabled=u.is_2fa_enabled,
            failed_login_attempts=u.failed_login_attempts,
            locked_until=u.locked_until,
            document_count=int(doc_counts.get(u.id, 0)),
            active_session_count=int(session_counts.get(u.id, 0)),
            created_at=u.created_at,
        )
        for u in users
    ]


def update_admin_user(
    db: Session,
    *,
    admin_user: User,
    target_user_id: str,
    payload: AdminUserUpdateRequest,
    ip_address: str | None,
) -> AdminUserItem:
    """Apply admin account status/role/unlock updates with full audit logging."""
    target = db.scalar(select(User).where(User.id == target_user_id))
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    if target.id == admin_user.id:
        if payload.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Admins cannot deactivate their own account.",
            )
        if payload.role is not None and payload.role != UserRole.ADMIN.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Admins cannot demote their own role.",
            )

    changes: dict[str, object] = {}
    if payload.is_active is not None and payload.is_active != target.is_active:
        target.is_active = payload.is_active
        changes["is_active"] = payload.is_active
        if not payload.is_active:
            db.execute(
                update(UserSession)
                .where(UserSession.user_id == target.id, UserSession.revoked_at.is_(None))
                .values(revoked_at=utc_now())
            )

    if payload.unlock_account:
        target.failed_login_attempts = 0
        target.locked_until = None
        changes["unlocked"] = True

    if payload.role is not None and payload.role != target.role:
        target.role = payload.role
        changes["role"] = payload.role

    if changes:
        append_audit_log(
            db,
            user_id=admin_user.id,
            action="admin.user_updated",
            resource_type="user",
            resource_id=target.id,
            ip_address=ip_address,
            metadata=changes,
        )
        db.commit()
        db.refresh(target)

    return next(item for item in list_admin_users(db) if item.id == target.id)


def list_admin_audit_logs(
    db: Session,
    *,
    action: str | None = None,
    resource_type: str | None = None,
    user_id: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> AdminAuditLogPageResponse:
    """Return read-only paginated hash-chained audit logs."""
    filters = []
    if action and action.strip():
        filters.append(AuditLog.action.ilike(f"%{action.strip()}%"))
    if resource_type and resource_type.strip():
        filters.append(AuditLog.resource_type == resource_type.strip())
    if user_id and user_id.strip():
        filters.append(AuditLog.user_id == user_id.strip())

    total = db.scalar(select(func.count()).select_from(AuditLog).where(*filters)) or 0
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = list(
        db.scalars(
            select(AuditLog)
            .where(*filters)
            .order_by(desc(AuditLog.sequence_number), desc(AuditLog.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return AdminAuditLogPageResponse(
        items=[AdminAuditLogItem.model_validate(r) for r in rows],
        total=int(total),
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def admin_access_document_content(
    db: Session,
    *,
    admin_user: User,
    document_id: str,
    reason: str,
    settings: Settings,
    encryption_service: FileEncryptionService,
    ip_address: str | None,
) -> AdminDocumentContentResponse:
    """Block admin document content access by default; strictly audit every attempt."""
    doc = db.scalar(select(Document).where(Document.id == document_id))
    if doc is None:
        append_audit_log(
            db,
            user_id=admin_user.id,
            action="admin.document_content_access_denied",
            resource_type="document",
            resource_id=document_id,
            ip_address=ip_address,
            metadata={"reason": "not_found"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    if not settings.allow_admin_break_glass_content_access:
        append_audit_log(
            db,
            user_id=admin_user.id,
            action="admin.document_content_access_denied",
            resource_type="document",
            resource_id=doc.id,
            ip_address=ip_address,
            metadata={
                "target_owner_id": doc.user_id,
                "policy": "blocked_by_default",
                "justification": reason.strip(),
            },
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Admin access to user document content is blocked by default security policy. "
                "This attempt has been recorded in the tamper-evident audit log."
            ),
        )

    storage_path = Path(doc.storage_path)
    if not storage_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Encrypted document file not found on storage.",
        )

    blob = storage_path.read_bytes()
    aad = f"{doc.user_id}:{doc.id}".encode()
    raw_bytes = encryption_service.decrypt(blob, aad=aad)

    from app.rag.extractor import extract_pages

    pages = extract_pages(
        raw_bytes,
        doc.content_type,
        ocr_min_chars=settings.ocr_min_chars_per_page,
        tesseract_cmd=settings.tesseract_cmd,
    )
    preview = "\n".join(p.text for p in pages)[:1000]

    append_audit_log(
        db,
        user_id=admin_user.id,
        action="admin.document_content_accessed",
        resource_type="document",
        resource_id=doc.id,
        ip_address=ip_address,
        metadata={
            "target_owner_id": doc.user_id,
            "justification": reason.strip(),
        },
    )
    db.commit()

    return AdminDocumentContentResponse(
        document_id=doc.id,
        owner_id=doc.user_id,
        original_filename=doc.original_filename,
        audited=True,
        warning="Break-glass admin content access audited.",
        excerpt=preview,
    )

"""User Security Center service: active sessions, login history, events, and password change."""

from fastapi import HTTPException, status
from sqlalchemy import desc, select, update
from sqlalchemy.orm import Session

from app.core.security import (
    as_utc,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.models import AuditLog, LoginHistory, User, UserSession
from app.models.base import utc_now
from app.schemas.workspace import (
    ActiveSessionItem,
    ChangePasswordRequest,
    LoginHistoryItem,
    SecurityEventItem,
)
from app.services.audit_service import append_audit_log


def list_active_sessions(
    db: Session,
    *,
    user_id: str,
    current_session_id: str,
) -> list[ActiveSessionItem]:
    """Return all non-revoked, non-expired sessions owned by user_id."""
    now = utc_now()
    rows = list(
        db.scalars(
            select(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
            )
            .order_by(desc(UserSession.last_seen_at))
        ).all()
    )
    return [
        ActiveSessionItem(
            id=row.id,
            ip_address=row.ip_address,
            user_agent=row.user_agent,
            created_at=row.created_at,
            last_seen_at=row.last_seen_at,
            expires_at=row.expires_at,
            is_current=row.id == current_session_id,
        )
        for row in rows
        if as_utc(row.expires_at) > now
    ]


def revoke_user_session(
    db: Session,
    *,
    user_id: str,
    session_id: str,
    current_session_id: str,
    ip_address: str | None,
) -> bool:
    """Revoke one user-owned session and return True if it was the current session."""
    target = db.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
        )
    )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found.",
        )

    if target.revoked_at is None:
        target.revoked_at = utc_now()
        append_audit_log(
            db,
            user_id=user_id,
            action="security.session_revoked",
            resource_type="session",
            resource_id=target.id,
            ip_address=ip_address,
            metadata={"is_current": target.id == current_session_id},
        )
        db.commit()

    return target.id == current_session_id


def revoke_other_sessions(
    db: Session,
    *,
    user_id: str,
    current_session_id: str,
    ip_address: str | None,
) -> int:
    """Revoke all active sessions for user_id except current_session_id."""
    now = utc_now()
    res = db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.id != current_session_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    revoked_count = int(res.rowcount or 0)
    append_audit_log(
        db,
        user_id=user_id,
        action="security.other_sessions_revoked",
        resource_type="session",
        resource_id=current_session_id,
        ip_address=ip_address,
        metadata={"revoked_count": revoked_count},
    )
    db.commit()
    return revoked_count


def list_login_history(
    db: Session,
    *,
    user_id: str,
    limit: int = 30,
) -> list[LoginHistoryItem]:
    """Return recent login attempts for the current user."""
    rows = list(
        db.scalars(
            select(LoginHistory)
            .where(LoginHistory.user_id == user_id)
            .order_by(desc(LoginHistory.created_at))
            .limit(limit)
        ).all()
    )
    return [LoginHistoryItem.model_validate(row) for row in rows]


def list_security_events(
    db: Session,
    *,
    user_id: str,
    limit: int = 40,
) -> list[SecurityEventItem]:
    """Return recent user-owned audit events relevant to account security."""
    rows = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.user_id == user_id)
            .order_by(desc(AuditLog.created_at))
            .limit(limit)
        ).all()
    )
    return [SecurityEventItem.model_validate(row) for row in rows]


def change_user_password(
    db: Session,
    *,
    user: User,
    current_session_id: str,
    payload: ChangePasswordRequest,
    ip_address: str | None,
) -> None:
    """Verify current password, enforce strength policy, update hash, revoke other sessions."""
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )

    errors = validate_password_strength(payload.new_password, email=user.email)
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=" ".join(errors),
        )

    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="New password must differ from your current password.",
        )

    now = utc_now()
    user.password_hash = hash_password(payload.new_password)
    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.id != current_session_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    append_audit_log(
        db,
        user_id=user.id,
        action="security.password_changed",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    db.commit()

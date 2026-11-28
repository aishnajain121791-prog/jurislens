"""Authentication, session lifecycle, password reset, and 2FA business logic."""

from datetime import timedelta

import pyotp
from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    as_utc,
    generate_opaque_token,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
)
from app.models import LoginHistory, User, UserRole, UserSession
from app.models.base import utc_now
from app.schemas.auth import (
    AdminOverviewResponse,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TwoFactorSetupResponse,
)
from app.services.audit_service import append_audit_log
from app.services.email_service import EmailSender


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _record_audit(
    db: Session,
    *,
    user_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    ip_address: str | None = None,
) -> None:
    append_audit_log(
        db,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
    )


def _record_login_attempt(
    db: Session,
    *,
    user_id: str | None,
    email_attempted: str,
    success: bool,
    failure_reason: str | None,
    ip_address: str | None,
    user_agent: str | None,
) -> None:
    db.add(
        LoginHistory(
            user_id=user_id,
            email_attempted=email_attempted,
            success=success,
            failure_reason=failure_reason,
            ip_address=ip_address,
            user_agent=user_agent[:512] if user_agent else None,
        )
    )


def _enforce_password_strength(password: str, email: str | None = None) -> None:
    errors = validate_password_strength(password, email=email)
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=" ".join(errors),
        )


def register_user(
    db: Session,
    payload: RegisterRequest,
    settings: Settings,
    email_sender: EmailSender,
    *,
    ip_address: str | None,
) -> User:
    """Register a new user account with Argon2id hashing and verification email."""
    email = _normalize_email(payload.email)
    _enforce_password_strength(payload.password, email=email)

    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    raw_verify_token = generate_opaque_token()
    verify_expires_at = utc_now() + timedelta(hours=settings.email_verification_expire_hours)

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=UserRole.USER.value,
        is_active=True,
        is_verified=False,
        email_verification_token_hash=hash_token(raw_verify_token),
        email_verification_expires_at=verify_expires_at,
    )
    db.add(user)
    db.flush()

    _record_audit(
        db,
        user_id=user.id,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)

    verify_url = f"{settings.frontend_base_url.rstrip('/')}/verify-email?token={raw_verify_token}"
    email_sender.send_verification_email(user.email, verify_url)
    return user


def authenticate_user(
    db: Session,
    payload: LoginRequest,
    settings: Settings,
    *,
    ip_address: str | None,
    user_agent: str | None,
) -> tuple[User, str]:
    """Authenticate credentials, enforce lockout/2FA, and create a server-side session."""
    email = _normalize_email(payload.email)
    now = utc_now()
    user = db.scalar(select(User).where(User.email == email))

    if user is None:
        _record_login_attempt(
            db,
            user_id=None,
            email_attempted=email,
            success=False,
            failure_reason="invalid_credentials",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        _record_login_attempt(
            db,
            user_id=user.id,
            email_attempted=email,
            success=False,
            failure_reason="account_inactive",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    if user.locked_until is not None and as_utc(user.locked_until) > now:
        _record_login_attempt(
            db,
            user_id=user.id,
            email_attempted=email,
            success=False,
            failure_reason="account_locked",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        append_audit_log(
            db,
            user_id=user.id,
            action="auth.account_locked",
            resource_type="user",
            resource_id=user.id,
            ip_address=ip_address,
            metadata={"reason": "locked_login_attempt"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Account temporarily locked due to repeated failed login attempts. "
                "Try again later."
            ),
        )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        reason = "invalid_credentials"
        if user.failed_login_attempts >= settings.max_failed_login_attempts:
            user.locked_until = now + timedelta(minutes=settings.account_lockout_minutes)
            reason = "lockout_triggered"

        _record_login_attempt(
            db,
            user_id=user.id,
            email_attempted=email,
            success=False,
            failure_reason=reason,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        if reason == "lockout_triggered":
            append_audit_log(
                db,
                user_id=user.id,
                action="auth.account_locked",
                resource_type="user",
                resource_id=user.id,
                ip_address=ip_address,
                metadata={"failed_attempts": user.failed_login_attempts},
            )
        db.commit()

        if reason == "lockout_triggered":
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account temporarily locked due to repeated failed login attempts.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if user.is_2fa_enabled:
        if not payload.totp_code:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Two-factor authentication code required.",
                headers={"X-Requires-2FA": "true"},
            )
        if not user.totp_secret or not pyotp.TOTP(user.totp_secret).verify(
            payload.totp_code.strip(), valid_window=1
        ):
            _record_login_attempt(
                db,
                user_id=user.id,
                email_attempted=email,
                success=False,
                failure_reason="invalid_2fa_code",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid two-factor authentication code.",
            )

    user.failed_login_attempts = 0
    user.locked_until = None

    raw_session_token = generate_opaque_token()
    session_expires_at = now + timedelta(minutes=settings.session_expire_minutes)
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_session_token),
        ip_address=ip_address,
        user_agent=user_agent[:512] if user_agent else None,
        expires_at=session_expires_at,
        last_seen_at=now,
    )
    db.add(session)

    _record_login_attempt(
        db,
        user_id=user.id,
        email_attempted=email,
        success=True,
        failure_reason=None,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    _record_audit(
        db,
        user_id=user.id,
        action="auth.login",
        resource_type="session",
        resource_id=session.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return user, raw_session_token


def logout_session(
    db: Session,
    raw_token: str | None,
    *,
    ip_address: str | None,
) -> None:
    """Revoke an active session token in the database."""
    if not raw_token:
        return

    token_digest = hash_token(raw_token)
    session = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == token_digest,
            UserSession.revoked_at.is_(None),
        )
    )
    if session is None:
        return

    session.revoked_at = utc_now()
    _record_audit(
        db,
        user_id=session.user_id,
        action="auth.logout",
        resource_type="session",
        resource_id=session.id,
        ip_address=ip_address,
    )
    db.commit()


def request_password_reset(
    db: Session,
    email: str,
    settings: Settings,
    email_sender: EmailSender,
    *,
    ip_address: str | None,
) -> None:
    """Generate a single-use, hashed, expiring password reset token and email it."""
    normalized = _normalize_email(email)
    user = db.scalar(select(User).where(User.email == normalized, User.is_active.is_(True)))
    if user is None:
        return

    raw_token = generate_opaque_token()
    user.password_reset_token_hash = hash_token(raw_token)
    user.password_reset_expires_at = utc_now() + timedelta(
        minutes=settings.password_reset_expire_minutes
    )
    _record_audit(
        db,
        user_id=user.id,
        action="auth.password_reset_requested",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    db.commit()

    reset_url = f"{settings.frontend_base_url.rstrip('/')}/reset-password?token={raw_token}"
    email_sender.send_password_reset_email(user.email, reset_url)


def reset_password(
    db: Session,
    payload: ResetPasswordRequest,
    *,
    ip_address: str | None,
) -> None:
    """Verify a single-use password reset token, update password, and revoke sessions."""
    token_digest = hash_token(payload.token.strip())
    now = utc_now()
    user = db.scalar(select(User).where(User.password_reset_token_hash == token_digest))

    if (
        user is None
        or user.password_reset_expires_at is None
        or as_utc(user.password_reset_expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )

    _enforce_password_strength(payload.new_password, email=user.email)

    user.password_hash = hash_password(payload.new_password)
    user.password_reset_token_hash = None
    user.password_reset_expires_at = None
    user.failed_login_attempts = 0
    user.locked_until = None

    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    _record_audit(
        db,
        user_id=user.id,
        action="auth.password_reset_completed",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    db.commit()


def verify_email_token(
    db: Session,
    raw_token: str,
    *,
    ip_address: str | None,
) -> User:
    """Verify a single-use email verification token and mark user verified."""
    token_digest = hash_token(raw_token.strip())
    now = utc_now()
    user = db.scalar(select(User).where(User.email_verification_token_hash == token_digest))

    if (
        user is None
        or user.email_verification_expires_at is None
        or as_utc(user.email_verification_expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token.",
        )

    user.is_verified = True
    user.email_verification_token_hash = None
    user.email_verification_expires_at = None
    _record_audit(
        db,
        user_id=user.id,
        action="auth.email_verified",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return user


def resend_verification_email(
    db: Session,
    user: User,
    settings: Settings,
    email_sender: EmailSender,
) -> None:
    """Issue a new verification token for an unverified user."""
    if user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email address is already verified.",
        )

    raw_token = generate_opaque_token()
    user.email_verification_token_hash = hash_token(raw_token)
    user.email_verification_expires_at = utc_now() + timedelta(
        hours=settings.email_verification_expire_hours
    )
    db.commit()

    verify_url = f"{settings.frontend_base_url.rstrip('/')}/verify-email?token={raw_token}"
    email_sender.send_verification_email(user.email, verify_url)


def setup_two_factor(
    db: Session,
    user: User,
    settings: Settings,
) -> TwoFactorSetupResponse:
    """Generate a new TOTP secret and provisioning URI for the user."""
    secret = pyotp.random_base32()
    user.totp_secret = secret
    user.is_2fa_enabled = False
    db.commit()

    provisioning_uri = pyotp.TOTP(secret).provisioning_uri(
        name=user.email,
        issuer_name=settings.app_name,
    )
    return TwoFactorSetupResponse(secret=secret, provisioning_uri=provisioning_uri)


def enable_two_factor(
    db: Session,
    user: User,
    code: str,
    *,
    ip_address: str | None,
) -> User:
    """Confirm TOTP setup code and enable 2FA on the account."""
    if not user.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Two-factor setup has not been initiated.",
        )
    if not pyotp.TOTP(user.totp_secret).verify(code.strip(), valid_window=1):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid TOTP verification code.",
        )

    user.is_2fa_enabled = True
    _record_audit(
        db,
        user_id=user.id,
        action="auth.2fa_enabled",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return user


def disable_two_factor(
    db: Session,
    user: User,
    password: str,
    code: str,
    *,
    ip_address: str | None,
) -> User:
    """Disable TOTP 2FA after verifying current password and TOTP code."""
    if not user.is_2fa_enabled or not user.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Two-factor authentication is not enabled.",
        )
    if not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid password.",
        )
    if not pyotp.TOTP(user.totp_secret).verify(code.strip(), valid_window=1):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid TOTP verification code.",
        )

    user.is_2fa_enabled = False
    user.totp_secret = None
    _record_audit(
        db,
        user_id=user.id,
        action="auth.2fa_disabled",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return user


def get_admin_overview(db: Session) -> AdminOverviewResponse:
    """Return real database counts for admin monitoring."""
    now = utc_now()
    total_users = db.scalar(select(func.count()).select_from(User)) or 0
    active_sessions = (
        db.scalar(
            select(func.count())
            .select_from(UserSession)
            .where(UserSession.revoked_at.is_(None), UserSession.expires_at > now)
        )
        or 0
    )
    return AdminOverviewResponse(
        total_users=total_users,
        active_sessions=active_sessions,
    )

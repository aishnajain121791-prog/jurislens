"""Authentication, session cookie, password reset, email verification, and 2FA router."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.deps import get_current_user, get_email_sender, require_admin
from app.core.security import generate_opaque_token
from app.models import User
from app.schemas.auth import (
    AdminOverviewResponse,
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    TwoFactorDisableRequest,
    TwoFactorSetupResponse,
    TwoFactorVerifyRequest,
    UserResponse,
    VerifyEmailRequest,
)
from app.services import auth_service
from app.services.audit_service import append_audit_log
from app.services.email_service import EmailSender
from app.services.rate_limit import auth_rate_limiter

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _check_auth_rate_limit(
    db: Session,
    *,
    bucket_key: str,
    settings: Settings,
    ip_address: str | None,
) -> None:
    try:
        auth_rate_limiter.check_and_consume(
            bucket_key,
            limit=settings.auth_rate_limit_count,
            window_seconds=settings.auth_rate_limit_window_seconds,
        )
    except HTTPException as exc:
        if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            append_audit_log(
                db,
                user_id=None,
                action="security.rate_limit_exceeded",
                resource_type="auth",
                resource_id=None,
                ip_address=ip_address,
                metadata={"bucket": bucket_key},
            )
            db.commit()
        raise


def _set_csrf_cookie(response: Response, settings: Settings) -> str:
    csrf_token = generate_opaque_token()
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        max_age=settings.session_expire_minutes * 60,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
    )
    return csrf_token


def _set_session_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_expire_minutes * 60,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
    )
    _set_csrf_cookie(response, settings)


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> AuthResponse:
    """Create a user account and dispatch an email verification link."""
    ip = _client_ip(request)
    _check_auth_rate_limit(
        db,
        bucket_key=f"auth:register:{ip or 'unknown'}",
        settings=settings,
        ip_address=ip,
    )
    user = auth_service.register_user(
        db,
        payload,
        settings,
        email_sender,
        ip_address=ip,
    )
    return AuthResponse(
        user=UserResponse.model_validate(user),
        message="Account created. Check the verification email link to verify your address.",
    )


@router.post("/login", response_model=AuthResponse, summary="Authenticate and set session cookie")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthResponse:
    """Verify credentials and issue an HttpOnly, Secure, SameSite session cookie."""
    ip = _client_ip(request)
    _check_auth_rate_limit(
        db,
        bucket_key=f"auth:login:{ip or 'unknown'}",
        settings=settings,
        ip_address=ip,
    )
    user, raw_token = auth_service.authenticate_user(
        db,
        payload,
        settings,
        ip_address=ip,
        user_agent=request.headers.get("user-agent"),
    )
    _set_session_cookie(response, raw_token, settings)
    return AuthResponse(
        user=UserResponse.model_validate(user),
        message="Signed in successfully.",
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Invalidate session and clear cookie",
)
def logout(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    """Revoke the active server-side session and expire the session cookie."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    auth_service.logout_session(db, raw_token, ip_address=_client_ip(request))
    _clear_session_cookie(response, settings)
    return MessageResponse(message="Signed out.")


@router.get("/csrf", summary="Issue or refresh the double-submit CSRF cookie")
def get_csrf_token(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    """Issue a fresh double-submit CSRF token cookie."""
    token = _set_csrf_cookie(response, settings)
    return {"csrf_token": token}


@router.get("/me", response_model=UserResponse, summary="Get current authenticated user")
def get_me(
    request: Request,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserResponse:
    """Return profile metadata for the currently authenticated user."""
    if not request.cookies.get(settings.csrf_cookie_name):
        _set_csrf_cookie(response, settings)
    return UserResponse.model_validate(current_user)


@router.post("/forgot-password", response_model=MessageResponse, summary="Request password reset")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> MessageResponse:
    """Issue a single-use password reset token if an active account matches the email."""
    ip = _client_ip(request)
    _check_auth_rate_limit(
        db,
        bucket_key=f"auth:forgot:{ip or 'unknown'}",
        settings=settings,
        ip_address=ip,
    )
    auth_service.request_password_reset(
        db,
        payload.email,
        settings,
        email_sender,
        ip_address=ip,
    )
    return MessageResponse(
        message="If an account with that email exists, a password reset link has been sent."
    )


@router.post("/reset-password", response_model=MessageResponse, summary="Reset password with token")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    """Reset user password with a valid single-use token and revoke active sessions."""
    ip = _client_ip(request)
    _check_auth_rate_limit(
        db,
        bucket_key=f"auth:reset:{ip or 'unknown'}",
        settings=settings,
        ip_address=ip,
    )
    auth_service.reset_password(db, payload, ip_address=ip)
    return MessageResponse(message="Password updated. Please sign in with your new password.")


@router.post("/verify-email", response_model=UserResponse, summary="Verify email address")
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    """Mark a user account as verified using a single-use verification token."""
    user = auth_service.verify_email_token(db, payload.token, ip_address=_client_ip(request))
    return UserResponse.model_validate(user)


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    summary="Resend email verification link",
)
def resend_verification(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> MessageResponse:
    """Re-send a single-use email verification link for the authenticated user."""
    auth_service.resend_verification_email(db, current_user, settings, email_sender)
    return MessageResponse(message="Verification link sent.")


@router.post("/2fa/setup", response_model=TwoFactorSetupResponse, summary="Initialize TOTP 2FA")
def setup_2fa(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TwoFactorSetupResponse:
    """Generate a TOTP secret and provisioning URI for authenticator apps."""
    return auth_service.setup_two_factor(db, current_user, settings)


@router.post("/2fa/enable", response_model=UserResponse, summary="Enable TOTP 2FA")
def enable_2fa(
    payload: TwoFactorVerifyRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    """Verify a TOTP code and activate two-factor authentication."""
    user = auth_service.enable_two_factor(
        db, current_user, payload.code, ip_address=_client_ip(request)
    )
    return UserResponse.model_validate(user)


@router.post("/2fa/disable", response_model=UserResponse, summary="Disable TOTP 2FA")
def disable_2fa(
    payload: TwoFactorDisableRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    """Disable two-factor authentication after verifying password and TOTP code."""
    user = auth_service.disable_two_factor(
        db,
        current_user,
        payload.password,
        payload.code,
        ip_address=_client_ip(request),
    )
    return UserResponse.model_validate(user)


@router.get("/admin/overview", response_model=AdminOverviewResponse, summary="Admin overview")
def admin_overview(
    _admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> AdminOverviewResponse:
    """Admin-only endpoint returning real user and active session counts."""
    return auth_service.get_admin_overview(db)

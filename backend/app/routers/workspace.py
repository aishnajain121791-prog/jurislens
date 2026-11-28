"""Routers for user Dashboard, Settings, Retention, Account deletion, and Security Center."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.deps import get_current_session, get_current_user
from app.models import User, UserSession
from app.schemas.auth import MessageResponse
from app.schemas.workspace import (
    ActiveSessionItem,
    AIConfigUpdateRequest,
    ChangePasswordRequest,
    ClearHistoryRequest,
    ClearHistoryResponse,
    DashboardResponse,
    DeleteAccountRequest,
    LoginHistoryItem,
    ProfileUpdateRequest,
    RetentionCleanupResponse,
    RetentionUpdateRequest,
    SecurityEventItem,
    SettingsResponse,
)
from app.services import dashboard_service, security_service, settings_service

router = APIRouter(tags=["Workspace & Security"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get(
    "/dashboard",
    response_model=DashboardResponse,
    summary="Get real database aggregates for the user dashboard",
)
def get_dashboard(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DashboardResponse:
    """Return owner-scoped totals, status breakdown, trends, and recent records."""
    return dashboard_service.get_user_dashboard(db, user_id=current_user.id)


@router.get(
    "/settings",
    response_model=SettingsResponse,
    summary="Get profile, encrypted AI config status, retention, and privacy settings",
)
def get_settings_overview(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SettingsResponse:
    """Return user settings without ever exposing encrypted API keys."""
    return settings_service.build_settings_response(db, user=current_user, settings=settings)


@router.patch(
    "/settings/profile",
    response_model=SettingsResponse,
    summary="Update user profile name",
)
def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SettingsResponse:
    """Update profile name for the authenticated user."""
    return settings_service.update_profile(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        ip_address=_client_ip(request),
    )


@router.put(
    "/settings/ai-config",
    response_model=SettingsResponse,
    summary="Save AI provider, model, and server-side encrypted API keys",
)
def update_ai_config(
    payload: AIConfigUpdateRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SettingsResponse:
    """Encrypt and store LLM keys server-side; response only confirms presence booleans."""
    return settings_service.update_ai_config(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        ip_address=_client_ip(request),
    )


@router.put(
    "/settings/retention",
    response_model=SettingsResponse,
    summary="Configure document and conversation retention windows",
)
def update_retention(
    payload: RetentionUpdateRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SettingsResponse:
    """Persist per-user retention days for background cleanup sweeps."""
    return settings_service.update_retention_settings(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        ip_address=_client_ip(request),
    )


@router.post(
    "/settings/retention/run-now",
    response_model=RetentionCleanupResponse,
    summary="Execute retention cleanup immediately for the current user",
)
def run_retention_now(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RetentionCleanupResponse:
    """Delete user-owned documents and conversations older than retention policy."""
    return settings_service.trigger_retention_cleanup_now(
        db,
        user=current_user,
        settings=settings,
        ip_address=_client_ip(request),
    )


@router.post(
    "/settings/clear-history",
    response_model=ClearHistoryResponse,
    summary="Clear conversation and/or analysis history",
)
def clear_history(
    payload: ClearHistoryRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ClearHistoryResponse:
    """Clear selected workspace history owned by the authenticated user."""
    return settings_service.clear_user_history(
        db,
        user=current_user,
        payload=payload,
        ip_address=_client_ip(request),
    )


@router.post(
    "/settings/delete-account",
    response_model=MessageResponse,
    summary="Permanently cascade-delete user account and all artifacts",
)
def delete_account(
    payload: DeleteAccountRequest,
    request: Request,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    """Verify password (and 2FA if enabled), delete files/indexes/DB rows, and clear cookie."""
    settings_service.delete_user_account(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        ip_address=_client_ip(request),
    )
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
    return MessageResponse(message="Account and all associated data permanently deleted.")


@router.get(
    "/security/sessions",
    response_model=list[ActiveSessionItem],
    summary="List active authenticated sessions for the current user",
)
def list_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    current_session: Annotated[UserSession, Depends(get_current_session)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ActiveSessionItem]:
    """Return active sessions owned by the current user."""
    return security_service.list_active_sessions(
        db,
        user_id=current_user.id,
        current_session_id=current_session.id,
    )


@router.delete(
    "/security/sessions/{session_id}",
    response_model=MessageResponse,
    summary="Revoke an active session",
)
def revoke_session(
    session_id: str,
    request: Request,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    current_session: Annotated[UserSession, Depends(get_current_session)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    """Revoke one user-owned session (and clear cookie if current)."""
    revoked_current = security_service.revoke_user_session(
        db,
        user_id=current_user.id,
        session_id=session_id,
        current_session_id=current_session.id,
        ip_address=_client_ip(request),
    )
    if revoked_current:
        response.delete_cookie(
            key=settings.session_cookie_name,
            httponly=True,
            secure=settings.session_cookie_secure,
            samesite=settings.session_cookie_samesite,
            path="/",
        )
    return MessageResponse(message="Session revoked.")


@router.post(
    "/security/sessions/revoke-others",
    response_model=MessageResponse,
    summary="Revoke all other active sessions",
)
def revoke_other_sessions(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    current_session: Annotated[UserSession, Depends(get_current_session)],
    db: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    """Revoke every active session for the user except the current session."""
    count = security_service.revoke_other_sessions(
        db,
        user_id=current_user.id,
        current_session_id=current_session.id,
        ip_address=_client_ip(request),
    )
    return MessageResponse(message=f"Revoked {count} other session(s).")


@router.get(
    "/security/login-history",
    response_model=list[LoginHistoryItem],
    summary="List login attempts for the current user",
)
def get_login_history(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[LoginHistoryItem]:
    """Return recent authentication attempts for the current user."""
    return security_service.list_login_history(db, user_id=current_user.id)


@router.get(
    "/security/events",
    response_model=list[SecurityEventItem],
    summary="List recent security events for the current user",
)
def get_security_events(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[SecurityEventItem]:
    """Return recent user-owned audit trail entries."""
    return security_service.list_security_events(db, user_id=current_user.id)


@router.post(
    "/security/change-password",
    response_model=MessageResponse,
    summary="Change authenticated user password",
)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    current_session: Annotated[UserSession, Depends(get_current_session)],
    db: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    """Change password after verifying current password and revoke other sessions."""
    security_service.change_user_password(
        db,
        user=current_user,
        current_session_id=current_session.id,
        payload=payload,
        ip_address=_client_ip(request),
    )
    return MessageResponse(message="Password updated successfully.")

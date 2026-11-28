"""Admin-only security dashboard, user management, read-only audit viewer, and content guard."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.deps import get_encryption_service, require_admin
from app.core.encryption import FileEncryptionService
from app.models import User
from app.schemas.workspace import (
    AdminAuditLogPageResponse,
    AdminDashboardResponse,
    AdminDocumentContentAccessRequest,
    AdminDocumentContentResponse,
    AdminUserItem,
    AdminUserUpdateRequest,
    AuditChainVerificationResponse,
)
from app.services import admin_security_service, audit_service

router = APIRouter(prefix="/admin", tags=["Admin Security"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get(
    "/dashboard",
    response_model=AdminDashboardResponse,
    summary="Admin security metrics, suspicious activity, health, uploads, and rate limits",
)
def get_admin_dashboard(
    _admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminDashboardResponse:
    """Return aggregated real database security metrics strictly for admins."""
    return admin_security_service.get_admin_security_dashboard(db, settings=settings)


@router.get(
    "/users",
    response_model=list[AdminUserItem],
    summary="List registered users for admin management",
)
def list_users(
    _admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=120)] = None,
) -> list[AdminUserItem]:
    """List user accounts, roles, lockout states, and resource counts."""
    return admin_security_service.list_admin_users(db, search=search)


@router.patch(
    "/users/{user_id}",
    response_model=AdminUserItem,
    summary="Update user active status, unlock account, or change role",
)
def update_user(
    user_id: str,
    payload: AdminUserUpdateRequest,
    request: Request,
    admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> AdminUserItem:
    """Apply admin account controls and emit a hash-chained audit entry."""
    return admin_security_service.update_admin_user(
        db,
        admin_user=admin_user,
        target_user_id=user_id,
        payload=payload,
        ip_address=_client_ip(request),
    )


@router.get(
    "/audit-logs",
    response_model=AdminAuditLogPageResponse,
    summary="Read-only hash-chained audit log viewer",
)
def list_audit_logs(
    _admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    action: Annotated[str | None, Query(max_length=80)] = None,
    resource_type: Annotated[str | None, Query(max_length=64)] = None,
    user_id: Annotated[str | None, Query(max_length=36)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> AdminAuditLogPageResponse:
    """Return paginated read-only audit records with sequence and hash-chain links."""
    return admin_security_service.list_admin_audit_logs(
        db,
        action=action,
        resource_type=resource_type,
        user_id=user_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/audit-logs/verify",
    response_model=AuditChainVerificationResponse,
    summary="Verify cryptographic hash-chain integrity across audit_logs",
)
def verify_audit_chain(
    _admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> AuditChainVerificationResponse:
    """Check prev_hash and SHA-256 entry_hash continuity for tamper evidence."""
    return AuditChainVerificationResponse(**audit_service.verify_audit_log_chain(db))


@router.post(
    "/documents/{document_id}/content",
    response_model=AdminDocumentContentResponse,
    summary="Break-glass admin document content check (blocked by default, always audited)",
)
def inspect_document_content(
    document_id: str,
    payload: AdminDocumentContentAccessRequest,
    request: Request,
    admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    encryption_service: Annotated[FileEncryptionService, Depends(get_encryption_service)],
) -> AdminDocumentContentResponse:
    """Block admin document content access by default and audit every attempt."""
    return admin_security_service.admin_access_document_content(
        db,
        admin_user=admin_user,
        document_id=document_id,
        reason=payload.reason,
        settings=settings,
        encryption_service=encryption_service,
        ip_address=_client_ip(request),
    )

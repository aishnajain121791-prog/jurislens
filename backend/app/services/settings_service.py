"""User settings, server-side encrypted AI keys, retention, history clear, and account delete."""

import base64
from pathlib import Path
from shutil import rmtree

import pyotp
from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.encryption import FileEncryptionService
from app.core.security import verify_password
from app.models import (
    Conversation,
    Document,
    DocumentComparison,
    DocumentSummary,
    ExtractedClause,
    RiskAssessment,
    User,
    UserSettings,
)
from app.models.base import utc_now
from app.rag.bm25_index import _index_path as bm25_index_path
from app.rag.vector_store import _user_store_dir as vector_user_dir
from app.schemas.workspace import (
    AIConfigUpdateRequest,
    ClearHistoryRequest,
    ClearHistoryResponse,
    DeleteAccountRequest,
    ProfileUpdateRequest,
    RetentionCleanupResponse,
    RetentionUpdateRequest,
    SettingsAIConfigInfo,
    SettingsPrivacyInfo,
    SettingsProfileInfo,
    SettingsResponse,
    SettingsRetentionInfo,
)
from app.services.audit_service import append_audit_log
from app.services.retention_service import run_retention_cleanup_for_user


def _get_or_create_settings(db: Session, user_id: str) -> UserSettings:
    cfg = db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if cfg is None:
        cfg = UserSettings(user_id=user_id)
        db.add(cfg)
        db.flush()
    return cfg


def _encrypt_api_key(
    raw_key: str,
    *,
    user_id: str,
    provider: str,
    settings: Settings,
) -> str:
    crypto = FileEncryptionService.from_settings(settings)
    aad = f"apikey:{user_id}:{provider}".encode()
    encrypted_blob = crypto.encrypt(raw_key.strip().encode(), aad=aad)
    return base64.urlsafe_b64encode(encrypted_blob).decode("ascii")


def build_settings_response(
    db: Session,
    *,
    user: User,
    settings: Settings,
) -> SettingsResponse:
    """Assemble settings payload using booleans for server-encrypted keys (never raw values)."""
    cfg = db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    provider = (
        cfg.llm_provider
        if cfg and cfg.llm_provider in {"gemini", "openai"}
        else settings.llm_provider
    )
    has_gemini = bool(cfg and cfg.encrypted_gemini_api_key)
    has_openai = bool(cfg and cfg.encrypted_openai_api_key)
    env_fallback = (
        bool(settings.gemini_api_key.strip())
        if provider == "gemini"
        else bool(settings.openai_api_key.strip())
    )
    effective_configured = (
        (has_gemini or bool(settings.gemini_api_key.strip()))
        if provider == "gemini"
        else (has_openai or bool(settings.openai_api_key.strip()))
    )

    return SettingsResponse(
        profile=SettingsProfileInfo(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            is_verified=user.is_verified,
            is_2fa_enabled=user.is_2fa_enabled,
            created_at=user.created_at,
        ),
        ai_config=SettingsAIConfigInfo(
            llm_provider=provider,  # type: ignore[arg-type]
            llm_model=cfg.llm_model if cfg else None,
            has_gemini_api_key=has_gemini,
            has_openai_api_key=has_openai,
            env_fallback_configured=env_fallback,
            effective_configured=effective_configured,
        ),
        retention=SettingsRetentionInfo(
            document_retention_days=cfg.document_retention_days if cfg else None,
            conversation_retention_days=cfg.conversation_retention_days if cfg else None,
            last_retention_cleanup_at=cfg.last_retention_cleanup_at if cfg else None,
        ),
        privacy=SettingsPrivacyInfo(
            encryption_at_rest="AES-256-GCM (per-object 96-bit nonce + user/resource AAD)",
            active_key_id=settings.file_encryption_key_id,
            session_policy=(
                f"HttpOnly, SameSite={settings.session_cookie_samesite}, "
                "server-side hashed sessions"
            ),
            document_isolation=(
                "Every SQL query, FAISS index partition, and BM25 index is strictly owner-filtered."
            ),
            pii_logging_policy=(
                "Document text, API keys, passwords, and tokens are never written to logs."
            ),
            disclaimer=(
                "Informational legal research assistant only — outputs do not "
                "constitute legal advice."
            ),
        ),
    )


def update_profile(
    db: Session,
    *,
    user: User,
    payload: ProfileUpdateRequest,
    settings: Settings,
    ip_address: str | None,
) -> SettingsResponse:
    """Update editable profile metadata for the current user."""
    user.full_name = payload.full_name.strip()
    append_audit_log(
        db,
        user_id=user.id,
        action="settings.profile_updated",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return build_settings_response(db, user=user, settings=settings)


def update_ai_config(
    db: Session,
    *,
    user: User,
    payload: AIConfigUpdateRequest,
    settings: Settings,
    ip_address: str | None,
) -> SettingsResponse:
    """Encrypt and store LLM API keys server-side without ever returning or logging them."""
    cfg = _get_or_create_settings(db, user.id)
    cfg.llm_provider = payload.llm_provider
    cfg.llm_model = (
        payload.llm_model.strip()
        if payload.llm_model and payload.llm_model.strip()
        else None
    )

    if payload.clear_gemini_api_key:
        cfg.encrypted_gemini_api_key = None
    elif payload.gemini_api_key and payload.gemini_api_key.strip():
        cfg.encrypted_gemini_api_key = _encrypt_api_key(
            payload.gemini_api_key,
            user_id=user.id,
            provider="gemini",
            settings=settings,
        )

    if payload.clear_openai_api_key:
        cfg.encrypted_openai_api_key = None
    elif payload.openai_api_key and payload.openai_api_key.strip():
        cfg.encrypted_openai_api_key = _encrypt_api_key(
            payload.openai_api_key,
            user_id=user.id,
            provider="openai",
            settings=settings,
        )

    append_audit_log(
        db,
        user_id=user.id,
        action="settings.ai_config_updated",
        resource_type="user_settings",
        resource_id=cfg.id,
        ip_address=ip_address,
        metadata={
            "llm_provider": cfg.llm_provider,
            "llm_model": cfg.llm_model,
            "has_gemini_key": bool(cfg.encrypted_gemini_api_key),
            "has_openai_key": bool(cfg.encrypted_openai_api_key),
        },
    )
    db.commit()
    return build_settings_response(db, user=user, settings=settings)


def update_retention_settings(
    db: Session,
    *,
    user: User,
    payload: RetentionUpdateRequest,
    settings: Settings,
    ip_address: str | None,
) -> SettingsResponse:
    """Persist per-user retention windows for automated cleanup sweeps."""
    cfg = _get_or_create_settings(db, user.id)
    cfg.document_retention_days = payload.document_retention_days
    cfg.conversation_retention_days = payload.conversation_retention_days
    append_audit_log(
        db,
        user_id=user.id,
        action="settings.retention_updated",
        resource_type="user_settings",
        resource_id=cfg.id,
        ip_address=ip_address,
        metadata={
            "document_retention_days": cfg.document_retention_days,
            "conversation_retention_days": cfg.conversation_retention_days,
        },
    )
    db.commit()
    return build_settings_response(db, user=user, settings=settings)


def trigger_retention_cleanup_now(
    db: Session,
    *,
    user: User,
    settings: Settings,
    ip_address: str | None,
) -> RetentionCleanupResponse:
    """Run retention sweep immediately for the authenticated user."""
    deleted_docs, deleted_convs = run_retention_cleanup_for_user(
        db, user_id=user.id, settings=settings, ip_address=ip_address
    )
    return RetentionCleanupResponse(
        deleted_documents=deleted_docs,
        deleted_conversations=deleted_convs,
        ran_at=utc_now(),
    )


def clear_user_history(
    db: Session,
    *,
    user: User,
    payload: ClearHistoryRequest,
    ip_address: str | None,
) -> ClearHistoryResponse:
    """Clear conversation and/or cached AI analysis history while keeping uploaded documents."""
    cleared_conversations = 0
    cleared_summaries = 0
    cleared_clauses = 0
    cleared_risks = 0
    cleared_comparisons = 0

    if payload.scope in {"conversations", "all_history"}:
        convs = list(
            db.scalars(select(Conversation).where(Conversation.user_id == user.id)).all()
        )
        for conv in convs:
            db.delete(conv)
            cleared_conversations += 1

    if payload.scope in {"analyses", "all_history"}:
        res_sum = db.execute(delete(DocumentSummary).where(DocumentSummary.user_id == user.id))
        cleared_summaries = int(res_sum.rowcount or 0)
        res_cl = db.execute(delete(ExtractedClause).where(ExtractedClause.user_id == user.id))
        cleared_clauses = int(res_cl.rowcount or 0)
        res_rk = db.execute(delete(RiskAssessment).where(RiskAssessment.user_id == user.id))
        cleared_risks = int(res_rk.rowcount or 0)
        res_cmp = db.execute(
            delete(DocumentComparison).where(DocumentComparison.user_id == user.id)
        )
        cleared_comparisons = int(res_cmp.rowcount or 0)

    append_audit_log(
        db,
        user_id=user.id,
        action="settings.history_cleared",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
        metadata={
            "scope": payload.scope,
            "cleared_conversations": cleared_conversations,
            "cleared_summaries": cleared_summaries,
            "cleared_clauses": cleared_clauses,
            "cleared_risks": cleared_risks,
            "cleared_comparisons": cleared_comparisons,
        },
    )
    db.commit()
    return ClearHistoryResponse(
        cleared_conversations=cleared_conversations,
        cleared_summaries=cleared_summaries,
        cleared_clauses=cleared_clauses,
        cleared_risks=cleared_risks,
        cleared_comparisons=cleared_comparisons,
    )


def delete_user_account(
    db: Session,
    *,
    user: User,
    payload: DeleteAccountRequest,
    settings: Settings,
    ip_address: str | None,
) -> None:
    """Verify credentials, wipe all files/vectors/BM25/rows, and cascade-delete User."""
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )

    if user.is_2fa_enabled:
        if not payload.totp_code or not user.totp_secret or not pyotp.TOTP(
            user.totp_secret
        ).verify(payload.totp_code.strip(), valid_window=1):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Valid 6-digit 2FA code is required to delete your account.",
            )

    docs = list(db.scalars(select(Document).where(Document.user_id == user.id)).all())
    for doc in docs:
        Path(doc.storage_path).unlink(missing_ok=True)

    user_upload_dir = Path(settings.upload_dir).resolve() / user.id
    if user_upload_dir.exists() and user_upload_dir.is_dir():
        rmtree(user_upload_dir, ignore_errors=True)

    user_vec_dir = vector_user_dir(Path(settings.vector_store_dir), user.id)
    if user_vec_dir.exists() and user_vec_dir.is_dir():
        rmtree(user_vec_dir, ignore_errors=True)

    bm25_file = bm25_index_path(Path(settings.bm25_index_dir), user.id)
    bm25_file.unlink(missing_ok=True)

    deleted_uid = user.id
    append_audit_log(
        db,
        user_id=None,
        action="account.deleted",
        resource_type="user",
        resource_id=deleted_uid,
        ip_address=ip_address,
        metadata={"deleted_documents": len(docs)},
    )
    db.delete(user)
    db.commit()

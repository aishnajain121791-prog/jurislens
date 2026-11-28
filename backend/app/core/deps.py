"""Reusable FastAPI dependencies for authentication, authorization, crypto, and RAG."""

import base64
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal, get_db
from app.core.encryption import FileEncryptionService
from app.core.security import as_utc, hash_token
from app.models import User, UserRole, UserSession, UserSettings
from app.models.base import utc_now
from app.rag.embedder import Embedder, get_embedder
from app.rag.llm import LLMClient, ProviderLLMClient, get_llm_client
from app.rag.reranker import Reranker, get_reranker
from app.services.email_service import DevConsoleEmailSender, EmailSender


def get_session_factory() -> sessionmaker[Session]:
    """Provide SQLAlchemy sessionmaker for background tasks."""
    return SessionLocal


def get_embedder_dep(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Embedder:
    """Provide configured embedding provider."""
    return get_embedder(settings)


def get_reranker_dep(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Reranker:
    """Provide configured cross-encoder reranker."""
    return get_reranker(settings)


def get_llm_client_dep(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LLMClient:
    """Provide configured Gemini or OpenAI LLM client."""
    return get_llm_client(settings)


def get_encryption_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> FileEncryptionService:
    """Provide the AES-256-GCM encryption service configured from settings."""
    return FileEncryptionService.from_settings(settings)


def get_email_sender(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EmailSender:
    """Provide the active transactional email sender."""
    return DevConsoleEmailSender(enabled=settings.app_env == "development")


def get_current_session(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserSession:
    """Resolve and validate the active server-side session from the HttpOnly cookie."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
        )

    token_digest = hash_token(raw_token)
    session = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == token_digest,
            UserSession.revoked_at.is_(None),
        )
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked session.",
        )

    now = utc_now()
    if as_utc(session.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired.",
        )

    return session


def get_current_user(
    session: Annotated[UserSession, Depends(get_current_session)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Resolve and validate the current active user for the authenticated session."""
    user = db.scalar(select(User).where(User.id == session.user_id))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account unavailable.",
        )

    session.last_seen_at = utc_now()
    db.commit()
    return user


def _decrypt_user_secret(
    cipher_b64: str | None,
    *,
    user_id: str,
    provider: str,
    settings: Settings,
) -> str:
    if not cipher_b64 or not settings.file_encryption_key.strip():
        return ""
    try:
        crypto = FileEncryptionService.from_settings(settings)
        blob = base64.urlsafe_b64decode(cipher_b64.encode("ascii"))
        aad = f"apikey:{user_id}:{provider}".encode()
        return crypto.decrypt(blob, aad=aad).decode("utf-8").strip()
    except Exception:
        return ""


def get_user_llm_client_dep(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    base_client: Annotated[LLMClient, Depends(get_llm_client_dep)],
) -> LLMClient:
    """Resolve per-user encrypted LLM key & model while preserving test overrides."""
    if not isinstance(base_client, ProviderLLMClient):
        return base_client

    user_cfg = db.scalar(select(UserSettings).where(UserSettings.user_id == current_user.id))
    if user_cfg is None:
        return base_client

    provider = (
        user_cfg.llm_provider
        if user_cfg.llm_provider in {"gemini", "openai"}
        else settings.llm_provider
    )
    gemini_key = (
        _decrypt_user_secret(
            user_cfg.encrypted_gemini_api_key,
            user_id=current_user.id,
            provider="gemini",
            settings=settings,
        )
        or settings.gemini_api_key
    )
    openai_key = (
        _decrypt_user_secret(
            user_cfg.encrypted_openai_api_key,
            user_id=current_user.id,
            provider="openai",
            settings=settings,
        )
        or settings.openai_api_key
    )
    updates: dict[str, str] = {
        "llm_provider": provider,
        "gemini_api_key": gemini_key,
        "openai_api_key": openai_key,
    }
    if user_cfg.llm_model and user_cfg.llm_model.strip():
        if provider == "gemini":
            updates["gemini_model"] = user_cfg.llm_model.strip()
        else:
            updates["openai_model"] = user_cfg.llm_model.strip()

    effective_settings = settings.model_copy(update=updates)
    return ProviderLLMClient(effective_settings)


def require_admin(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Ensure the authenticated user holds the admin role."""
    if current_user.role != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required.",
        )
    return current_user

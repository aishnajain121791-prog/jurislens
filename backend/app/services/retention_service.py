"""Retention policy cleanup service (per-user and scheduled global background sweeps)."""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models import Conversation, Document, UserSettings
from app.models.base import utc_now
from app.services import document_service
from app.services.audit_service import append_audit_log

logger = logging.getLogger("jurislens.retention")


def run_retention_cleanup_for_user(
    db: Session,
    *,
    user_id: str,
    settings: Settings,
    ip_address: str | None = None,
) -> tuple[int, int]:
    """Delete documents and conversations past the user's configured retention windows."""
    cfg = db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if cfg is None:
        return 0, 0

    now = utc_now()
    deleted_docs = 0
    deleted_convs = 0

    if cfg.document_retention_days is not None and cfg.document_retention_days > 0:
        doc_cutoff = now - timedelta(days=cfg.document_retention_days)
        expired_docs = list(
            db.scalars(
                select(Document).where(
                    Document.user_id == user_id,
                    Document.created_at < doc_cutoff,
                )
            ).all()
        )
        for doc in expired_docs:
            document_service.delete_document(
                db,
                user_id=user_id,
                document_id=doc.id,
                settings=settings,
                ip_address=ip_address,
            )
            deleted_docs += 1

    if cfg.conversation_retention_days is not None and cfg.conversation_retention_days > 0:
        conv_cutoff = now - timedelta(days=cfg.conversation_retention_days)
        expired_convs = list(
            db.scalars(
                select(Conversation).where(
                    Conversation.user_id == user_id,
                    Conversation.updated_at < conv_cutoff,
                )
            ).all()
        )
        for conv in expired_convs:
            db.delete(conv)
            deleted_convs += 1

    cfg.last_retention_cleanup_at = now
    if deleted_docs or deleted_convs:
        append_audit_log(
            db,
            user_id=user_id,
            action="retention.cleanup",
            resource_type="user_settings",
            resource_id=cfg.id,
            ip_address=ip_address,
            metadata={
                "deleted_documents": deleted_docs,
                "deleted_conversations": deleted_convs,
            },
        )
    db.commit()
    return deleted_docs, deleted_convs


def run_global_retention_cleanup(
    session_factory: sessionmaker[Session],
    settings: Settings,
) -> tuple[int, int]:
    """Sweep all users with active retention policies and remove expired artifacts."""
    total_docs = 0
    total_convs = 0
    with session_factory() as db:
        user_ids = list(
            db.scalars(
                select(UserSettings.user_id).where(
                    UserSettings.document_retention_days.is_not(None)
                    | UserSettings.conversation_retention_days.is_not(None)
                )
            ).all()
        )
        for uid in user_ids:
            docs_removed, convs_removed = run_retention_cleanup_for_user(
                db, user_id=uid, settings=settings
            )
            total_docs += docs_removed
            total_convs += convs_removed
    return total_docs, total_convs


async def retention_scheduler_loop(
    session_factory: sessionmaker[Session],
    settings: Settings,
) -> None:
    """Periodic asyncio loop executing retention sweeps cleanly inside FastAPI lifespan."""
    interval = max(60, int(settings.retention_cleanup_interval_seconds))
    while True:
        await asyncio.sleep(interval)
        try:
            docs_removed, convs_removed = await asyncio.to_thread(
                run_global_retention_cleanup, session_factory, settings
            )
            if docs_removed or convs_removed:
                logger.info(
                    "Retention cleanup removed %s document(s) and %s conversation(s).",
                    docs_removed,
                    convs_removed,
                )
        except Exception:
            logger.exception("Scheduled retention cleanup iteration failed.")

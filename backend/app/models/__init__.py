"""SQLAlchemy ORM models registry."""

from app.models.analysis import (
    DocumentComparison,
    DocumentSummary,
    ExtractedClause,
    RiskAssessment,
)
from app.models.auth import LoginHistory, User, UserRole, UserSession
from app.models.base import Base
from app.models.conversations import ChatMessage, Conversation
from app.models.documents import Document, DocumentChunk
from app.models.operations import AuditLog, ProcessingJob, UserSettings

__all__ = [
    "AuditLog",
    "Base",
    "ChatMessage",
    "Conversation",
    "Document",
    "DocumentChunk",
    "DocumentComparison",
    "DocumentSummary",
    "ExtractedClause",
    "LoginHistory",
    "ProcessingJob",
    "RiskAssessment",
    "User",
    "UserRole",
    "UserSession",
    "UserSettings",
]

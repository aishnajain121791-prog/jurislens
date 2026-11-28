"""Pydantic schemas for RAG chat, SSE events, citations, history, and feedback."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatConfigResponse(BaseModel):
    """Availability status of configured LLM provider (never exposes API keys)."""

    llm_configured: bool
    provider: str
    model: str


class ChatRequest(BaseModel):
    """Payload to ask a question over user-owned documents."""

    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    document_ids: list[str] | None = None


class CitationResponse(BaseModel):
    """Server-built citation derived from retrieved chunk metadata."""

    chunk_id: str
    document_id: str
    document_name: str
    page_start: int
    page_end: int
    section_heading: str | None = None
    clause_number: str | None = None
    excerpt: str
    confidence_score: float
    injection_flagged: bool = False


class StructuredAnswerResponse(BaseModel):
    """Structured sections of an assistant legal research response."""

    direct_answer: str
    explanation: str
    relevant_clause_text: str
    clause_verified: bool = True
    clause_verification_note: str | None = None
    insufficient_information: bool = False
    confidence_score: float = 0.0
    injection_flagged: bool = False


class ChatMessageResponse(BaseModel):
    """Serialized conversation message."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    structured_json: StructuredAnswerResponse | None = None
    citations_json: list[CitationResponse] | None = None
    feedback: Literal["up", "down"] | None = None
    model_name: str | None = None
    created_at: datetime


class ConversationSummaryResponse(BaseModel):
    """Conversation entry shown in chat history sidebar."""

    id: str
    title: str
    document_id: str | None = None
    message_count: int
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(BaseModel):
    """Full conversation with ordered messages."""

    id: str
    title: str
    document_id: str | None = None
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessageResponse]


class ConversationRenameRequest(BaseModel):
    """Payload to rename a conversation."""

    title: str = Field(min_length=1, max_length=255)


class MessageFeedbackRequest(BaseModel):
    """Payload to set or clear thumbs up/down feedback on a message."""

    feedback: Literal["up", "down"] | None = None

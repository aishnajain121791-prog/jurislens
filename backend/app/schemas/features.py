"""Pydantic schemas for Risk Analysis, Comparison, Search, and AI Assistant."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.chat import CitationResponse

RiskLevel = Literal["low", "medium", "high"]

RISK_CATEGORIES = (
    "broad_indemnity",
    "unlimited_liability",
    "unclear_termination",
    "missing_confidentiality",
    "ambiguous_payment",
    "unusual_penalties",
    "one_sided_obligations",
    "missing_dispute_resolution",
    "unfavorable_renewal",
)

RiskCategory = Literal[
    "broad_indemnity",
    "unlimited_liability",
    "unclear_termination",
    "missing_confidentiality",
    "ambiguous_payment",
    "unusual_penalties",
    "one_sided_obligations",
    "missing_dispute_resolution",
    "unfavorable_renewal",
]

RISK_DISCLAIMER = (
    "AI-generated informational risk indicators only — not legal conclusions or legal advice."
)


class RiskAnalysisRequest(BaseModel):
    """Request body for triggering risk analysis on a document."""

    force_refresh: bool = False


class RiskAssessmentItemResponse(BaseModel):
    """Serialized risk indicator linked to source text and page metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    chunk_id: str | None
    clause_name: str
    category: str
    risk_level: RiskLevel
    explanation: str
    source_text: str
    page: int | None
    suggested_questions_for_lawyer: list[str]
    is_verified: bool
    created_at: datetime


class RiskAnalysisResponse(BaseModel):
    """Full risk analysis report with counts and permanent disclaimer."""

    document_id: str
    document_name: str
    cached: bool
    disclaimer: str = RISK_DISCLAIMER
    total: int
    high_count: int
    medium_count: int
    low_count: int
    risks: list[RiskAssessmentItemResponse]


class CompareDocumentsRequest(BaseModel):
    """Request body for comparing two user-owned documents."""

    base_document_id: str
    target_document_id: str
    force_refresh: bool = False


class DiffLineItem(BaseModel):
    """Deterministic difflib text-diff line entry."""

    tag: Literal["equal", "insert", "delete", "replace", "header"]
    line: str


class ClauseComparisonItem(BaseModel):
    """Side-by-side comparison for one clause type or section."""

    clause_type: str
    label: str
    base_title: str | None = None
    target_title: str | None = None
    base_text: str = ""
    target_text: str = ""
    base_page: int | None = None
    target_page: int | None = None
    change_status: Literal["unchanged", "modified", "added_in_target", "removed_from_target"]
    text_diff_lines: list[DiffLineItem] = Field(default_factory=list)
    ai_interpretation: str = ""


class DocumentComparisonResponse(BaseModel):
    """Side-by-side comparison separating difflib diffs from AI interpretation."""

    id: str
    base_document_id: str
    base_document_name: str
    target_document_id: str
    target_document_name: str
    overall_summary: str
    disclaimer: str = "Informational comparison only — not legal advice."
    items: list[ClauseComparisonItem]
    created_at: datetime


SearchMode = Literal["semantic", "keyword", "hybrid"]


class SearchRequest(BaseModel):
    """Hybrid/semantic/keyword search query with owner-enforced filters."""

    query: str = Field(min_length=1, max_length=1000)
    mode: SearchMode = "hybrid"
    document_ids: list[str] | None = None
    file_type: Literal["pdf", "docx"] | None = None
    section_heading: str | None = Field(default=None, max_length=255)
    min_score: float = Field(default=0.0, ge=0.0, le=1.0)
    top_k: int = Field(default=10, ge=1, le=50)


class SearchResultItem(BaseModel):
    """Single ranked search match with snippet, score, and citation metadata."""

    chunk_id: str
    document_id: str
    document_name: str
    page_start: int
    page_end: int
    section_heading: str | None = None
    clause_number: str | None = None
    snippet: str
    relevance_score: float
    citation: CitationResponse


class SearchResponse(BaseModel):
    """Response returned by POST /api/search."""

    query: str
    mode: SearchMode
    total: int
    results: list[SearchResultItem]


AssistantAction = Literal[
    "explain_clause",
    "define_terms",
    "list_dates",
    "obligations_checklist",
    "find_missing_info",
    "lawyer_questions",
]


class AssistantRequest(BaseModel):
    """Request body for AI legal research assistant workflows."""

    action: AssistantAction
    document_ids: list[str] | None = None
    prompt: str = Field(default="", max_length=3000)


class AssistantResponse(BaseModel):
    """Structured output grounded in retrieved document context."""

    action: AssistantAction
    title: str
    summary: str
    items: list[str]
    insufficient_information: bool = False
    citations: list[CitationResponse]
    model_name: str
    disclaimer: str = "Informational research assistant only — not legal advice."

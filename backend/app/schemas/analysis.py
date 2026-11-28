"""Pydantic schemas for document summarization and clause extraction."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SummaryLength = Literal["short", "detailed", "executive"]

CLAUSE_TYPE_VALUES = (
    "parties_and_roles",
    "effective_expiry_dates",
    "payment",
    "termination",
    "confidentiality",
    "indemnity",
    "liability",
    "dispute_resolution",
    "governing_law",
    "jurisdiction",
    "renewal",
    "penalty",
    "ip",
    "force_majeure",
)

ClauseType = Literal[
    "parties_and_roles",
    "effective_expiry_dates",
    "payment",
    "termination",
    "confidentiality",
    "indemnity",
    "liability",
    "dispute_resolution",
    "governing_law",
    "jurisdiction",
    "renewal",
    "penalty",
    "ip",
    "force_majeure",
]


class SectionSummaryItem(BaseModel):
    """Section-level summary linked to document pages."""

    section_heading: str = Field(min_length=1, max_length=255)
    summary: str = Field(min_length=1)
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)


class DocumentSummaryData(BaseModel):
    """Structured legal document summary validated by Pydantic."""

    overview: str = Field(min_length=1)
    section_summaries: list[SectionSummaryItem] = Field(default_factory=list)
    key_obligations: list[str] = Field(default_factory=list)
    important_dates: list[str] = Field(default_factory=list)
    parties: list[str] = Field(default_factory=list)
    termination: str = ""
    payment: str = ""
    penalties: str = ""
    confidentiality: str = ""


class SummarizeRequest(BaseModel):
    """Request body for document summarization."""

    length: SummaryLength = "executive"
    force_refresh: bool = False


class DocumentSummaryResponse(BaseModel):
    """API response containing cached or newly generated document summary."""

    document_id: str
    document_name: str
    length: SummaryLength
    cached: bool
    model_name: str
    data: DocumentSummaryData
    created_at: datetime
    updated_at: datetime


class ExtractClausesRequest(BaseModel):
    """Request body for structured clause extraction."""

    force_refresh: bool = False
    reject_unverified: bool = False


class ExtractedClauseResponse(BaseModel):
    """Serialized extracted clause with source quote, page number, and chunk ID."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    chunk_id: str | None
    clause_type: str
    title: str
    excerpt: str
    summary: str | None
    section_heading: str | None
    page_number: int | None
    confidence: float | None
    is_verified: bool
    verification_note: str | None
    created_at: datetime


class ClauseExtractionListResponse(BaseModel):
    """API response for clause extraction and listing."""

    document_id: str
    document_name: str
    cached: bool
    total: int
    verified_count: int
    unverified_count: int
    clauses: list[ExtractedClauseResponse]

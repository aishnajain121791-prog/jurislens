"""Pydantic schemas for document upload, processing status, listing, and management."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentResponse(BaseModel):
    """Public metadata for a user-owned document."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    original_filename: str
    content_type: str
    file_size_bytes: int
    sha256_hash: str
    status: str
    page_count: int | None
    language: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    """Paginated document list response."""

    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class DocumentRenameRequest(BaseModel):
    """Payload to rename a document's display filename."""

    original_filename: str = Field(min_length=1, max_length=200)


class ProcessingJobResponse(BaseModel):
    """Status snapshot for a document processing background job."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str | None
    job_type: str
    status: str
    progress_pct: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentStatusResponse(BaseModel):
    """Combined document status, chunk count, and latest processing job metadata."""

    document_id: str
    document_status: str
    chunk_count: int
    job: ProcessingJobResponse | None

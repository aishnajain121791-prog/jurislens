"""Router for document summarization, summary export, and clause extraction."""

from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, get_user_llm_client_dep
from app.models import User
from app.rag.llm import LLMClient
from app.schemas.analysis import (
    ClauseExtractionListResponse,
    DocumentSummaryResponse,
    ExtractClausesRequest,
    ExtractedClauseResponse,
    SummarizeRequest,
    SummaryLength,
)
from app.services import analysis_service

router = APIRouter(prefix="/documents", tags=["Document Analysis"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post(
    "/{document_id}/summarize",
    response_model=DocumentSummaryResponse,
    summary="Generate or retrieve cached structured summary",
)
def summarize_document(
    document_id: str,
    payload: SummarizeRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    llm_client: Annotated[LLMClient, Depends(get_user_llm_client_dep)],
) -> DocumentSummaryResponse:
    """Summarize an indexed document using map-reduce and cache in DB."""
    doc, row, data, cached = analysis_service.summarize_document(
        db,
        user=current_user,
        document_id=document_id,
        length=payload.length,
        force_refresh=payload.force_refresh,
        llm_client=llm_client,
        ip_address=_client_ip(request),
    )
    return DocumentSummaryResponse(
        document_id=doc.id,
        document_name=doc.original_filename,
        length=payload.length,
        cached=cached,
        model_name=row.model_name,
        data=data,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get(
    "/{document_id}/summarize/export",
    summary="Export cached summary to PDF or DOCX",
)
def export_summary(
    document_id: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    length: Annotated[SummaryLength, Query()] = "executive",
    export_format: Annotated[Literal["pdf", "docx"], Query(alias="format")] = "pdf",
) -> Response:
    """Export a cached document summary as a downloadable PDF or DOCX file."""
    raw, media_type, filename = analysis_service.export_document_summary(
        db,
        user=current_user,
        document_id=document_id,
        length=length,
        export_format=export_format,
        ip_address=_client_ip(request),
    )
    quoted = quote(filename)
    return Response(
        content=raw,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quoted}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/{document_id}/extract-clauses",
    response_model=ClauseExtractionListResponse,
    summary="Extract structured and quote-verified legal clauses",
)
def extract_clauses(
    document_id: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    llm_client: Annotated[LLMClient, Depends(get_user_llm_client_dep)],
    payload: ExtractClausesRequest | None = None,
) -> ClauseExtractionListResponse:
    """Extract legal clauses validated by Pydantic and verified against chunk text."""
    req = payload or ExtractClausesRequest()
    doc, clauses, cached = analysis_service.extract_document_clauses(
        db,
        user=current_user,
        document_id=document_id,
        force_refresh=req.force_refresh,
        reject_unverified=req.reject_unverified,
        llm_client=llm_client,
        ip_address=_client_ip(request),
    )
    serialized = [ExtractedClauseResponse.model_validate(c) for c in clauses]
    verified_count = sum(1 for c in serialized if c.is_verified)
    return ClauseExtractionListResponse(
        document_id=doc.id,
        document_name=doc.original_filename,
        cached=cached,
        total=len(serialized),
        verified_count=verified_count,
        unverified_count=len(serialized) - verified_count,
        clauses=serialized,
    )


@router.get(
    "/{document_id}/clauses",
    response_model=ClauseExtractionListResponse,
    summary="List cached extracted clauses for a document",
)
def get_clauses(
    document_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ClauseExtractionListResponse:
    """Fetch previously extracted clauses for a user-owned document."""
    doc, clauses = analysis_service.list_document_clauses(
        db,
        user_id=current_user.id,
        document_id=document_id,
    )
    serialized = [ExtractedClauseResponse.model_validate(c) for c in clauses]
    verified_count = sum(1 for c in serialized if c.is_verified)
    return ClauseExtractionListResponse(
        document_id=doc.id,
        document_name=doc.original_filename,
        cached=True,
        total=len(serialized),
        verified_count=verified_count,
        unverified_count=len(serialized) - verified_count,
        clauses=serialized,
    )

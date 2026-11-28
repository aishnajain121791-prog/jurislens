"""Services for cached document summarization, export, and clause extraction."""

from pathlib import Path
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import asc, delete, select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    Document,
    DocumentChunk,
    DocumentSummary,
    ExtractedClause,
    User,
)
from app.models.base import utc_now
from app.rag.clause_extractor import extract_verified_clauses
from app.rag.llm import LLMClient, LLMGenerationError, MissingAPIKeyError
from app.rag.summarizer import summarize_chunks_map_reduce
from app.schemas.analysis import DocumentSummaryData, SummaryLength
from app.services.export_service import export_summary_to_docx, export_summary_to_pdf


def _get_owned_indexed_document(
    db: Session,
    *,
    user_id: str,
    document_id: str,
) -> tuple[Document, list[DocumentChunk]]:
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
        )
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == doc.id,
                DocumentChunk.user_id == user_id,
            )
            .order_by(asc(DocumentChunk.chunk_index))
        ).all()
    )
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document has not completed indexing yet.",
        )
    return doc, chunks


def summarize_document(
    db: Session,
    *,
    user: User,
    document_id: str,
    length: SummaryLength,
    force_refresh: bool,
    llm_client: LLMClient,
    ip_address: str | None,
) -> tuple[Document, DocumentSummary, DocumentSummaryData, bool]:
    """Generate or return cached structured summary for a user-owned document."""
    doc, chunks = _get_owned_indexed_document(
        db, user_id=user.id, document_id=document_id
    )

    cached_row = db.scalar(
        select(DocumentSummary).where(
            DocumentSummary.document_id == doc.id,
            DocumentSummary.user_id == user.id,
            DocumentSummary.length == length,
        )
    )
    if cached_row is not None and not force_refresh:
        parsed = DocumentSummaryData.model_validate(cached_row.summary_json)
        return doc, cached_row, parsed, True

    try:
        summary_data = summarize_chunks_map_reduce(
            chunks=chunks,
            length=length,
            llm_client=llm_client,
        )
    except MissingAPIKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except LLMGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    payload_dict = summary_data.model_dump(mode="json")
    if cached_row is not None:
        cached_row.summary_json = payload_dict
        cached_row.model_name = llm_client.model_name
        cached_row.updated_at = utc_now()
        row = cached_row
    else:
        row = DocumentSummary(
            document_id=doc.id,
            user_id=user.id,
            length=length,
            summary_json=payload_dict,
            model_name=llm_client.model_name,
        )
        db.add(row)

    db.add(
        AuditLog(
            user_id=user.id,
            action="document.summarize",
            resource_type="document",
            resource_id=doc.id,
            ip_address=ip_address,
            metadata_json={"length": length, "chunk_count": len(chunks)},
        )
    )
    db.commit()
    db.refresh(row)
    return doc, row, summary_data, False


def export_document_summary(
    db: Session,
    *,
    user: User,
    document_id: str,
    length: SummaryLength,
    export_format: Literal["pdf", "docx"],
    ip_address: str | None,
) -> tuple[bytes, str, str]:
    """Export a cached summary to PDF or DOCX bytes."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user.id,
        )
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    summary_row = db.scalar(
        select(DocumentSummary).where(
            DocumentSummary.document_id == doc.id,
            DocumentSummary.user_id == user.id,
            DocumentSummary.length == length,
        )
    )
    if summary_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No cached '{length}' summary found. Generate the summary first.",
        )

    data = DocumentSummaryData.model_validate(summary_row.summary_json)
    stem = Path(doc.original_filename).stem
    if export_format == "pdf":
        raw = export_summary_to_pdf(
            document_name=doc.original_filename,
            length=length,
            data=data,
        )
        media_type = "application/pdf"
        filename = f"{stem}_{length}_summary.pdf"
    else:
        raw = export_summary_to_docx(
            document_name=doc.original_filename,
            length=length,
            data=data,
        )
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        filename = f"{stem}_{length}_summary.docx"

    db.add(
        AuditLog(
            user_id=user.id,
            action="document.summary_export",
            resource_type="document",
            resource_id=doc.id,
            ip_address=ip_address,
            metadata_json={"length": length, "format": export_format},
        )
    )
    db.commit()
    return raw, media_type, filename


def extract_document_clauses(
    db: Session,
    *,
    user: User,
    document_id: str,
    force_refresh: bool,
    reject_unverified: bool,
    llm_client: LLMClient,
    ip_address: str | None,
) -> tuple[Document, list[ExtractedClause], bool]:
    """Extract, verify, and persist structured legal clauses for a document."""
    doc, chunks = _get_owned_indexed_document(
        db, user_id=user.id, document_id=document_id
    )

    existing = list(
        db.scalars(
            select(ExtractedClause)
            .where(
                ExtractedClause.document_id == doc.id,
                ExtractedClause.user_id == user.id,
            )
            .order_by(asc(ExtractedClause.page_number), asc(ExtractedClause.created_at))
        ).all()
    )
    if existing and not force_refresh:
        return doc, existing, True

    try:
        verified_records = extract_verified_clauses(
            chunks=chunks,
            llm_client=llm_client,
            reject_unverified=reject_unverified,
        )
    except MissingAPIKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except LLMGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    db.execute(
        delete(ExtractedClause).where(
            ExtractedClause.document_id == doc.id,
            ExtractedClause.user_id == user.id,
        )
    )

    saved: list[ExtractedClause] = []
    for rec in verified_records:
        row = ExtractedClause(
            document_id=doc.id,
            user_id=user.id,
            chunk_id=rec.chunk_id,
            clause_type=rec.clause_type,
            title=rec.title,
            excerpt=rec.excerpt,
            summary=rec.summary,
            section_heading=rec.section_heading,
            page_number=rec.page_number,
            confidence=rec.confidence,
            is_verified=rec.is_verified,
            verification_note=rec.verification_note,
        )
        db.add(row)
        saved.append(row)

    db.add(
        AuditLog(
            user_id=user.id,
            action="document.extract_clauses",
            resource_type="document",
            resource_id=doc.id,
            ip_address=ip_address,
            metadata_json={
                "total": len(saved),
                "verified": sum(1 for c in saved if c.is_verified),
            },
        )
    )
    db.commit()
    for row in saved:
        db.refresh(row)
    return doc, saved, False


def list_document_clauses(
    db: Session,
    *,
    user_id: str,
    document_id: str,
) -> tuple[Document, list[ExtractedClause]]:
    """Return previously extracted clauses for a user-owned document."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
        )
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    clauses = list(
        db.scalars(
            select(ExtractedClause)
            .where(
                ExtractedClause.document_id == doc.id,
                ExtractedClause.user_id == user_id,
            )
            .order_by(asc(ExtractedClause.page_number), asc(ExtractedClause.created_at))
        ).all()
    )
    return doc, clauses

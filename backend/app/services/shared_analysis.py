"""Shared service layer for ownership checks, chunk provenance, quote checks, and auditing."""

import re
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk
from app.rag.prompt_guard import guard_untrusted_chunk
from app.rag.retriever import RetrievedChunk
from app.schemas.chat import CitationResponse
from app.services.audit_service import append_audit_log

_WS_RE = re.compile(r"\s+")


def normalize_match_text(text: str) -> str:
    """Normalize whitespace and case for verbatim quote verification."""
    return _WS_RE.sub(" ", text).strip().lower()


def get_owned_document_or_404(
    db: Session,
    *,
    user_id: str,
    document_id: str,
) -> Document:
    """Return a document strictly owned by user_id, or raise 404."""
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
    return doc


def get_owned_documents_or_404(
    db: Session,
    *,
    user_id: str,
    document_ids: list[str] | None,
) -> tuple[list[str] | None, dict[str, Document]]:
    """Validate optional document_ids belong to user_id and return lookup map."""
    stmt = select(Document).where(Document.user_id == user_id)
    if document_ids is not None:
        if not document_ids:
            return [], {}
        stmt = stmt.where(Document.id.in_(document_ids))

    docs = list(db.scalars(stmt).all())
    by_id = {doc.id: doc for doc in docs}
    if document_ids is not None:
        missing = [doc_id for doc_id in document_ids if doc_id not in by_id]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more requested documents were not found.",
            )
        return list(by_id.keys()), by_id
    return None, by_id


def get_owned_indexed_chunks_or_409(
    db: Session,
    *,
    user_id: str,
    document_id: str,
) -> tuple[Document, list[DocumentChunk]]:
    """Fetch owned document and ordered chunks, raising 404 or 409 if not indexed."""
    doc = get_owned_document_or_404(db, user_id=user_id, document_id=document_id)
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


def resolve_quote_against_chunks(
    *,
    quote: str,
    preferred_chunk_id: str | None,
    chunks_by_id: dict[str, DocumentChunk],
    ordered_chunks: list[DocumentChunk],
) -> tuple[DocumentChunk | None, bool]:
    """Verify whether quote exists verbatim in preferred or sibling document chunks."""
    norm_quote = normalize_match_text(quote)
    preferred = chunks_by_id.get(preferred_chunk_id) if preferred_chunk_id else None

    if not norm_quote:
        return preferred, False

    if preferred is not None and norm_quote in normalize_match_text(preferred.content):
        return preferred, True

    for candidate in ordered_chunks:
        if norm_quote in normalize_match_text(candidate.content):
            return candidate, True

    return preferred, False


def build_citations_from_retrieved(
    chunks: list[RetrievedChunk],
    docs_by_id: dict[str, Document],
) -> tuple[list[CitationResponse], bool]:
    """Construct server-side citations strictly from retrieved chunk metadata."""
    citations: list[CitationResponse] = []
    any_injection = False

    for chunk in chunks:
        guarded = guard_untrusted_chunk(chunk.content)
        if guarded.injection_detected:
            any_injection = True
        doc = docs_by_id.get(chunk.document_id)
        doc_name = doc.original_filename if doc else "Unknown Document"
        excerpt = guarded.sanitized_text[:280].strip()
        if len(guarded.sanitized_text) > 280:
            excerpt = f"{excerpt}..."
        citations.append(
            CitationResponse(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                document_name=doc_name,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                section_heading=chunk.section_heading,
                clause_number=chunk.clause_number,
                excerpt=excerpt,
                confidence_score=round(chunk.confidence_score, 4),
                injection_flagged=guarded.injection_detected,
            )
        )

    return citations, any_injection


def record_audit_event(
    db: Session,
    *,
    user_id: str,
    action: str,
    resource_type: str,
    resource_id: str | None,
    ip_address: str | None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Append a structured hash-chained audit entry without logging text or secrets."""
    append_audit_log(
        db,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        metadata=metadata,
    )

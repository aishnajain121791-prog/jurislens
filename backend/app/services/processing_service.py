"""Background document ingestion pipeline: extract, clean, chunk, embed, and index."""

from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import delete, desc, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.encryption import FileEncryptionService
from app.models import AuditLog, Document, DocumentChunk, ProcessingJob
from app.models.base import utc_now
from app.rag.bm25_index import (
    delete_document_bm25,
    upsert_document_bm25,
    verify_document_bm25,
)
from app.rag.chunker import chunk_legal_pages
from app.rag.cleaner import clean_extracted_pages
from app.rag.embedder import Embedder
from app.rag.extractor import extract_pages
from app.rag.vector_store import (
    delete_document_vectors,
    upsert_document_vectors,
    verify_document_vectors,
)


def _set_stage(
    db: Session,
    *,
    job: ProcessingJob,
    doc: Document,
    stage: str,
    progress_pct: int,
) -> None:
    job.status = stage
    job.progress_pct = progress_pct
    doc.status = stage
    db.commit()


def run_document_processing(
    *,
    job_id: str,
    document_id: str,
    user_id: str,
    settings: Settings,
    session_factory: sessionmaker[Session],
    encryption_service: FileEncryptionService,
    embedder: Embedder,
) -> None:
    """Execute the full document ingestion pipeline in the background."""
    vector_dir = Path(settings.vector_store_dir)
    bm25_dir = Path(settings.bm25_index_dir)

    with session_factory() as db:
        job = db.scalar(
            select(ProcessingJob).where(
                ProcessingJob.id == job_id,
                ProcessingJob.user_id == user_id,
            )
        )
        doc = db.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.user_id == user_id,
            )
        )
        if job is None or doc is None:
            return

        job.started_at = utc_now()
        job.error_message = None
        doc.error_message = None

        try:
            # 1. Extracting
            _set_stage(db, job=job, doc=doc, stage="extracting", progress_pct=20)
            encrypted_blob = Path(doc.storage_path).read_bytes()
            aad = f"{user_id}:{doc.id}".encode()
            plaintext = encryption_service.decrypt(encrypted_blob, aad=aad)
            pages = extract_pages(
                plaintext,
                doc.content_type,
                ocr_min_chars=settings.ocr_min_chars_per_page,
                tesseract_cmd=settings.tesseract_cmd,
            )
            doc.page_count = len(pages)

            # 2. Processing (clean + heading/clause detection + chunking)
            _set_stage(db, job=job, doc=doc, stage="processing", progress_pct=45)
            cleaned_pages = clean_extracted_pages(pages)
            chunk_records = chunk_legal_pages(
                cleaned_pages,
                max_chars=settings.chunk_max_chars,
                overlap_chars=settings.chunk_overlap_chars,
            )
            if not chunk_records:
                raise ValueError(
                    "No extractable text found in document "
                    "(OCR may be required if pages are scanned images)."
                )

            # 3. Embedding
            _set_stage(db, job=job, doc=doc, stage="embedding", progress_pct=70)
            embeddings = embedder.embed_texts([c.content for c in chunk_records])
            if len(embeddings) != len(chunk_records):
                raise RuntimeError("Embedding count mismatch.")

            # 4. Indexing (DB chunks + FAISS vector store + BM25 index)
            _set_stage(db, job=job, doc=doc, stage="indexing", progress_pct=90)

            db.execute(
                delete(DocumentChunk).where(
                    DocumentChunk.document_id == doc.id,
                    DocumentChunk.user_id == user_id,
                )
            )
            db_chunks: list[DocumentChunk] = []
            for record in chunk_records:
                chunk_row = DocumentChunk(
                    document_id=doc.id,
                    user_id=user_id,
                    chunk_index=record.chunk_index,
                    page_start=record.page_start,
                    page_end=record.page_end,
                    section_heading=record.section_heading,
                    clause_number=record.clause_number,
                    content=record.content,
                    token_count=record.token_count,
                    char_start=record.char_start,
                    char_end=record.char_end,
                )
                db.add(chunk_row)
                db_chunks.append(chunk_row)

            db.flush()
            for chunk_row in db_chunks:
                chunk_row.embedding_id = f"{user_id}:{doc.id}:{chunk_row.id}"

            metadata_payload = [
                {
                    "chunk_id": chunk_row.id,
                    "document_id": doc.id,
                    "owner_id": user_id,
                    "page_start": chunk_row.page_start,
                    "page_end": chunk_row.page_end,
                    "section_heading": chunk_row.section_heading,
                    "clause_number": chunk_row.clause_number,
                    "chunk_index": chunk_row.chunk_index,
                    "char_start": chunk_row.char_start,
                    "char_end": chunk_row.char_end,
                    "content": chunk_row.content,
                }
                for chunk_row in db_chunks
            ]

            upsert_document_vectors(
                vector_store_dir=vector_dir,
                user_id=user_id,
                document_id=doc.id,
                chunk_metadata=metadata_payload,
                embeddings=embeddings,
            )
            upsert_document_bm25(
                bm25_dir=bm25_dir,
                user_id=user_id,
                document_id=doc.id,
                chunk_records=metadata_payload,
            )
            db.commit()

            # Verify DB, FAISS, and BM25 persistence before marking completed
            db_count = (
                db.scalar(
                    select(func.count())
                    .select_from(DocumentChunk)
                    .where(
                        DocumentChunk.document_id == doc.id,
                        DocumentChunk.user_id == user_id,
                    )
                )
                or 0
            )
            vectors_ok = verify_document_vectors(
                vector_store_dir=vector_dir,
                user_id=user_id,
                document_id=doc.id,
                expected_count=len(db_chunks),
            )
            bm25_ok = verify_document_bm25(
                bm25_dir=bm25_dir,
                user_id=user_id,
                document_id=doc.id,
                expected_count=len(db_chunks),
            )
            if db_count != len(db_chunks) or not vectors_ok or not bm25_ok:
                raise RuntimeError("Index verification failed after persistence.")

            job.status = "completed"
            job.progress_pct = 100
            job.completed_at = utc_now()
            doc.status = "completed"
            db.add(
                AuditLog(
                    user_id=user_id,
                    action="document.indexed",
                    resource_type="document",
                    resource_id=doc.id,
                    metadata_json={
                        "chunk_count": len(db_chunks),
                        "page_count": doc.page_count,
                    },
                )
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            delete_document_vectors(
                vector_store_dir=vector_dir,
                user_id=user_id,
                document_id=document_id,
            )
            delete_document_bm25(
                bm25_dir=bm25_dir,
                user_id=user_id,
                document_id=document_id,
            )
            db.execute(
                delete(DocumentChunk).where(
                    DocumentChunk.document_id == document_id,
                    DocumentChunk.user_id == user_id,
                )
            )
            err_msg = str(exc)[:400] or "Document processing failed."
            job_retry = db.scalar(
                select(ProcessingJob).where(
                    ProcessingJob.id == job_id,
                    ProcessingJob.user_id == user_id,
                )
            )
            doc_retry = db.scalar(
                select(Document).where(
                    Document.id == document_id,
                    Document.user_id == user_id,
                )
            )
            if job_retry is not None:
                job_retry.status = "failed"
                job_retry.error_message = err_msg
                job_retry.completed_at = utc_now()
            if doc_retry is not None:
                doc_retry.status = "failed"
                doc_retry.error_message = err_msg
            db.commit()


def get_document_processing_status(
    db: Session,
    *,
    user_id: str,
    document_id: str,
) -> tuple[Document, ProcessingJob | None, int]:
    """Return owned document, latest processing job, and indexed chunk count."""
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

    latest_job = db.scalar(
        select(ProcessingJob)
        .where(
            ProcessingJob.document_id == document_id,
            ProcessingJob.user_id == user_id,
        )
        .order_by(desc(ProcessingJob.created_at))
        .limit(1)
    )
    chunk_count = (
        db.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.user_id == user_id,
            )
        )
        or 0
    )
    return doc, latest_job, chunk_count


def create_reprocess_job(
    db: Session,
    *,
    user_id: str,
    document_id: str,
) -> tuple[Document, ProcessingJob]:
    """Create a fresh processing job to re-extract, re-chunk, and re-index a document."""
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

    if doc.status in {"extracting", "processing", "embedding", "indexing"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document processing is already in progress.",
        )

    job = ProcessingJob(
        user_id=user_id,
        document_id=doc.id,
        job_type="reprocess",
        status="uploaded",
        progress_pct=5,
    )
    doc.status = "uploaded"
    doc.error_message = None
    db.add(job)
    db.add(
        AuditLog(
            user_id=user_id,
            action="document.reprocess_queued",
            resource_type="document",
            resource_id=doc.id,
        )
    )
    db.commit()
    db.refresh(doc)
    db.refresh(job)
    return doc, job

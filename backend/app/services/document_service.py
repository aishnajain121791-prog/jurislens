"""Document upload, encryption-at-rest, listing, download, rename, and delete services."""

import hashlib
import math
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.encryption import FileEncryptionService
from app.models import Document, ProcessingJob, User
from app.rag.bm25_index import delete_document_bm25
from app.rag.vector_store import delete_document_vectors
from app.services.audit_service import append_audit_log
from app.services.rate_limit import upload_rate_limiter
from app.services.upload_security import (
    parse_document_safely,
    resolve_safe_storage_path,
    sanitize_rename_filename,
    validate_and_sanitize_filename,
    validate_mime_and_magic_bytes,
)
from app.services.virus_scan import scan_bytes_with_clamav

READ_CHUNK_SIZE = 64 * 1024

_SORT_COLUMN_MAP: dict[str, Any] = {
    "created_at": Document.created_at,
    "original_filename": Document.original_filename,
    "file_size_bytes": Document.file_size_bytes,
    "page_count": Document.page_count,
}

_FILE_TYPE_MIME_MAP = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _record_document_audit(
    db: Session,
    *,
    user_id: str,
    action: str,
    document_id: str,
    ip_address: str | None,
    metadata: dict[str, Any] | None = None,
) -> None:
    append_audit_log(
        db,
        user_id=user_id,
        action=action,
        resource_type="document",
        resource_id=document_id,
        ip_address=ip_address,
        metadata=metadata,
    )


async def _read_bounded_upload(upload_file: UploadFile, max_bytes: int) -> bytes:
    """Read uploaded stream up to max_bytes, raising 413 as soon as exceeded."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload_file.read(READ_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def get_owned_document(db: Session, *, user_id: str, document_id: str) -> Document:
    """Fetch a document strictly filtered by both id and owner user_id."""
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


async def upload_document(
    db: Session,
    *,
    user: User,
    upload_file: UploadFile,
    settings: Settings,
    encryption_service: FileEncryptionService,
    ip_address: str | None,
) -> tuple[Document, ProcessingJob]:
    """Validate, scan, parse, deduplicate, encrypt, and queue processing for a document."""
    try:
        upload_rate_limiter.check_and_consume(
            user.id,
            limit=settings.upload_rate_limit_count,
            window_seconds=settings.upload_rate_limit_window_seconds,
        )
    except HTTPException as exc:
        if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            append_audit_log(
                db,
                user_id=user.id,
                action="security.rate_limit_exceeded",
                resource_type="upload",
                resource_id=None,
                ip_address=ip_address,
                metadata={
                    "limit": settings.upload_rate_limit_count,
                    "window_seconds": settings.upload_rate_limit_window_seconds,
                },
            )
            db.commit()
        raise

    sanitized_name, extension = validate_and_sanitize_filename(upload_file.filename)
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    plaintext = await _read_bounded_upload(upload_file, max_bytes)

    mime_type = validate_mime_and_magic_bytes(extension, upload_file.content_type, plaintext)

    scan_result = scan_bytes_with_clamav(plaintext, enabled=settings.clamav_enabled)
    if scan_result.status == "infected":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Upload rejected: malware detected in file.",
        )

    page_count = parse_document_safely(extension, plaintext)
    sha256_digest = hashlib.sha256(plaintext).hexdigest()

    duplicate = db.scalar(
        select(Document).where(
            Document.user_id == user.id,
            Document.sha256_hash == sha256_digest,
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Duplicate file detected "
                f"(already uploaded as '{duplicate.original_filename}')."
            ),
        )

    doc_id = str(uuid4())
    internal_filename = f"{uuid4()}.enc"
    storage_path = resolve_safe_storage_path(
        Path(settings.upload_dir),
        user.id,
        internal_filename,
    )
    storage_path.parent.mkdir(parents=True, exist_ok=True)

    aad = f"{user.id}:{doc_id}".encode()
    encrypted_blob = encryption_service.encrypt(plaintext, aad=aad)
    storage_path.write_bytes(encrypted_blob)

    document = Document(
        id=doc_id,
        user_id=user.id,
        filename=internal_filename,
        original_filename=sanitized_name,
        content_type=mime_type,
        file_size_bytes=len(plaintext),
        sha256_hash=sha256_digest,
        storage_path=str(storage_path),
        status="uploaded",
        page_count=page_count,
    )
    job = ProcessingJob(
        user_id=user.id,
        document_id=doc_id,
        job_type="ingest",
        status="uploaded",
        progress_pct=5,
    )
    db.add(document)
    db.flush()
    db.add(job)
    _record_document_audit(
        db,
        user_id=user.id,
        action="document.upload",
        document_id=doc_id,
        ip_address=ip_address,
        metadata={
            "content_type": mime_type,
            "file_size_bytes": len(plaintext),
            "scan_status": scan_result.status,
            "encryption_key_id": encryption_service.active_key_id,
        },
    )

    try:
        db.commit()
    except Exception:
        storage_path.unlink(missing_ok=True)
        db.rollback()
        raise

    db.refresh(document)
    db.refresh(job)
    return document, job


def list_documents(
    db: Session,
    *,
    user_id: str,
    search: str | None = None,
    file_type: Literal["pdf", "docx"] | None = None,
    status_filter: str | None = None,
    sort_by: Literal["created_at", "original_filename", "file_size_bytes", "page_count"] = (
        "created_at"
    ),
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 12,
) -> tuple[list[Document], int, int]:
    """List paginated, filtered, and sorted documents owned by user_id."""
    filters = [Document.user_id == user_id]
    if search and search.strip():
        filters.append(Document.original_filename.ilike(f"%{search.strip()}%"))
    if file_type:
        filters.append(Document.content_type == _FILE_TYPE_MIME_MAP[file_type])
    if status_filter and status_filter.strip():
        filters.append(Document.status == status_filter.strip())

    total = db.scalar(select(func.count()).select_from(Document).where(*filters)) or 0
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    sort_col = _SORT_COLUMN_MAP[sort_by]
    order_expr = asc(sort_col) if sort_order == "asc" else desc(sort_col)

    items = list(
        db.scalars(
            select(Document)
            .where(*filters)
            .order_by(order_expr, desc(Document.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return items, total, total_pages


def get_document_for_access(
    db: Session,
    *,
    user_id: str,
    document_id: str,
    ip_address: str | None,
) -> Document:
    """Return owned document metadata and log access in audit_logs."""
    doc = get_owned_document(db, user_id=user_id, document_id=document_id)
    _record_document_audit(
        db,
        user_id=user_id,
        action="document.access",
        document_id=doc.id,
        ip_address=ip_address,
    )
    db.commit()
    return doc


def rename_document(
    db: Session,
    *,
    user_id: str,
    document_id: str,
    new_filename: str,
    ip_address: str | None,
) -> Document:
    """Rename a user-owned document's display filename."""
    doc = get_owned_document(db, user_id=user_id, document_id=document_id)
    current_ext = Path(doc.original_filename).suffix.lower() or ".pdf"
    doc.original_filename = sanitize_rename_filename(new_filename, current_ext)
    _record_document_audit(
        db,
        user_id=user_id,
        action="document.rename",
        document_id=doc.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(doc)
    return doc


def download_document(
    db: Session,
    *,
    user_id: str,
    document_id: str,
    encryption_service: FileEncryptionService,
    ip_address: str | None,
) -> tuple[Document, bytes]:
    """Decrypt a user-owned document in memory and record download audit."""
    doc = get_owned_document(db, user_id=user_id, document_id=document_id)
    storage_path = Path(doc.storage_path)
    if not storage_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Encrypted document file not found on storage.",
        )

    encrypted_blob = storage_path.read_bytes()
    aad = f"{user_id}:{doc.id}".encode()
    plaintext = encryption_service.decrypt(encrypted_blob, aad=aad)

    _record_document_audit(
        db,
        user_id=user_id,
        action="document.download",
        document_id=doc.id,
        ip_address=ip_address,
    )
    db.commit()
    return doc, plaintext


def delete_document(
    db: Session,
    *,
    user_id: str,
    document_id: str,
    settings: Settings,
    ip_address: str | None,
) -> None:
    """Delete encrypted file, FAISS vectors, BM25 entries, chunks, and DB document row."""
    doc = get_owned_document(db, user_id=user_id, document_id=document_id)
    storage_path = Path(doc.storage_path)

    delete_document_vectors(
        vector_store_dir=Path(settings.vector_store_dir),
        user_id=user_id,
        document_id=doc.id,
    )
    delete_document_bm25(
        bm25_dir=Path(settings.bm25_index_dir),
        user_id=user_id,
        document_id=doc.id,
    )
    storage_path.unlink(missing_ok=True)

    _record_document_audit(
        db,
        user_id=user_id,
        action="document.delete",
        document_id=doc.id,
        ip_address=ip_address,
        metadata={"file_size_bytes": doc.file_size_bytes},
    )
    db.delete(doc)
    db.commit()

"""Document upload, processing status, reprocessing, listing, download, and deletion router."""

from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.deps import (
    get_current_user,
    get_embedder_dep,
    get_encryption_service,
    get_session_factory,
)
from app.core.encryption import FileEncryptionService
from app.models import User
from app.rag.embedder import Embedder
from app.schemas.auth import MessageResponse
from app.schemas.documents import (
    DocumentListResponse,
    DocumentRenameRequest,
    DocumentResponse,
    DocumentStatusResponse,
    ProcessingJobResponse,
)
from app.schemas.workspace import PIIDetectResponse, PIIRedactRequest, PIIRedactResponse
from app.services import document_service, pii_service, processing_service

router = APIRouter(prefix="/documents", tags=["Documents"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload, encrypt, and enqueue processing for a legal PDF or DOCX document",
)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    encryption_service: Annotated[FileEncryptionService, Depends(get_encryption_service)],
    session_factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    embedder: Annotated[Embedder, Depends(get_embedder_dep)],
) -> DocumentResponse:
    """Validate, scan, parse, encrypt at rest, and queue background indexing."""
    doc, job = await document_service.upload_document(
        db,
        user=current_user,
        upload_file=file,
        settings=settings,
        encryption_service=encryption_service,
        ip_address=_client_ip(request),
    )
    background_tasks.add_task(
        processing_service.run_document_processing,
        job_id=job.id,
        document_id=doc.id,
        user_id=current_user.id,
        settings=settings,
        session_factory=session_factory,
        encryption_service=encryption_service,
        embedder=embedder,
    )
    return DocumentResponse.model_validate(doc)


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List authenticated user's documents",
)
def list_documents(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=120)] = None,
    file_type: Annotated[Literal["pdf", "docx"] | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status", max_length=32)] = None,
    sort_by: Annotated[
        Literal["created_at", "original_filename", "file_size_bytes", "page_count"],
        Query(),
    ] = "created_at",
    sort_order: Annotated[Literal["asc", "desc"], Query()] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 12,
) -> DocumentListResponse:
    """Return paginated, filterable, sortable documents owned by the current user."""
    items, total, total_pages = document_service.list_documents(
        db,
        user_id=current_user.id,
        search=search,
        file_type=file_type,
        status_filter=status_filter,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return DocumentListResponse(
        items=[DocumentResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{document_id}/status",
    response_model=DocumentStatusResponse,
    summary="Get background processing status for a document",
)
def get_document_status(
    document_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentStatusResponse:
    """Return current processing status, progress percentage, and chunk count."""
    doc, job, chunk_count = processing_service.get_document_processing_status(
        db,
        user_id=current_user.id,
        document_id=document_id,
    )
    return DocumentStatusResponse(
        document_id=doc.id,
        document_status=doc.status,
        chunk_count=chunk_count,
        job=ProcessingJobResponse.model_validate(job) if job is not None else None,
    )


@router.post(
    "/{document_id}/reprocess",
    response_model=DocumentStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Re-run background extraction, chunking, embedding, and indexing",
)
def reprocess_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    encryption_service: Annotated[FileEncryptionService, Depends(get_encryption_service)],
    session_factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    embedder: Annotated[Embedder, Depends(get_embedder_dep)],
) -> DocumentStatusResponse:
    """Enqueue a fresh processing job for an existing user-owned document."""
    doc, job = processing_service.create_reprocess_job(
        db,
        user_id=current_user.id,
        document_id=document_id,
    )
    background_tasks.add_task(
        processing_service.run_document_processing,
        job_id=job.id,
        document_id=doc.id,
        user_id=current_user.id,
        settings=settings,
        session_factory=session_factory,
        encryption_service=encryption_service,
        embedder=embedder,
    )
    return DocumentStatusResponse(
        document_id=doc.id,
        document_status=doc.status,
        chunk_count=0,
        job=ProcessingJobResponse.model_validate(job),
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get document metadata",
)
def get_document(
    document_id: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentResponse:
    """Fetch metadata for a single user-owned document."""
    doc = document_service.get_document_for_access(
        db,
        user_id=current_user.id,
        document_id=document_id,
        ip_address=_client_ip(request),
    )
    return DocumentResponse.model_validate(doc)


@router.patch(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Rename a user-owned document",
)
def rename_document(
    document_id: str,
    payload: DocumentRenameRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentResponse:
    """Update display filename for a user-owned document."""
    doc = document_service.rename_document(
        db,
        user_id=current_user.id,
        document_id=document_id,
        new_filename=payload.original_filename,
        ip_address=_client_ip(request),
    )
    return DocumentResponse.model_validate(doc)


@router.delete(
    "/{document_id}",
    response_model=MessageResponse,
    summary="Delete a user-owned document and its artifacts",
)
def delete_document(
    document_id: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    """Remove encrypted file, chunks, vector entries, BM25 entries, and DB rows."""
    document_service.delete_document(
        db,
        user_id=current_user.id,
        document_id=document_id,
        settings=settings,
        ip_address=_client_ip(request),
    )
    return MessageResponse(message="Document deleted.")


@router.get(
    "/{document_id}/download",
    summary="Decrypt and download or view a user-owned document",
)
def download_document(
    document_id: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    encryption_service: Annotated[FileEncryptionService, Depends(get_encryption_service)],
    inline: Annotated[bool, Query()] = False,
) -> Response:
    """Decrypt stored document in memory and stream as attachment or inline PDF."""
    doc, plaintext = document_service.download_document(
        db,
        user_id=current_user.id,
        document_id=document_id,
        encryption_service=encryption_service,
        ip_address=_client_ip(request),
    )
    quoted_name = quote(doc.original_filename)
    disposition = "inline" if inline else "attachment"
    return Response(
        content=plaintext,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quoted_name}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/{document_id}/pii/detect",
    response_model=PIIDetectResponse,
    summary="Scan user-owned document for candidate PII prior to review",
)
def detect_document_pii(
    document_id: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    encryption_service: Annotated[FileEncryptionService, Depends(get_encryption_service)],
) -> PIIDetectResponse:
    """Detect emails, phones, government IDs, and financial identifiers in memory."""
    return pii_service.detect_document_pii(
        db,
        user=current_user,
        document_id=document_id,
        settings=settings,
        encryption_service=encryption_service,
        ip_address=_client_ip(request),
    )


@router.post(
    "/{document_id}/pii/redact",
    response_model=PIIRedactResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a separate redacted document copy preserving the original",
)
def create_redacted_copy(
    document_id: str,
    payload: PIIRedactRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    encryption_service: Annotated[FileEncryptionService, Depends(get_encryption_service)],
    session_factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    embedder: Annotated[Embedder, Depends(get_embedder_dep)],
) -> PIIRedactResponse:
    """Apply user-reviewed redactions to a separate encrypted copy and queue indexing."""
    orig_doc, redacted_doc, job, applied_count = pii_service.create_redacted_document_copy(
        db,
        user=current_user,
        document_id=document_id,
        payload=payload,
        settings=settings,
        encryption_service=encryption_service,
        ip_address=_client_ip(request),
    )
    background_tasks.add_task(
        processing_service.run_document_processing,
        job_id=job.id,
        document_id=redacted_doc.id,
        user_id=current_user.id,
        settings=settings,
        session_factory=session_factory,
        encryption_service=encryption_service,
        embedder=embedder,
    )
    return PIIRedactResponse(
        source_document_id=orig_doc.id,
        source_document_name=orig_doc.original_filename,
        redacted_document=DocumentResponse.model_validate(redacted_doc),
        applied_redactions_count=applied_count,
        original_preserved=True,
    )

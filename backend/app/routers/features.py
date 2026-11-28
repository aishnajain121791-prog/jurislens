"""Routers for risk analysis, document comparison, search, and AI assistant."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.deps import (
    get_current_user,
    get_embedder_dep,
    get_reranker_dep,
    get_user_llm_client_dep,
)
from app.models import User
from app.rag.embedder import Embedder
from app.rag.llm import LLMClient
from app.rag.reranker import Reranker
from app.schemas.features import (
    AssistantRequest,
    AssistantResponse,
    CompareDocumentsRequest,
    DocumentComparisonResponse,
    RiskAnalysisRequest,
    RiskAnalysisResponse,
    SearchRequest,
    SearchResponse,
)
from app.services import (
    assistant_service,
    compare_service,
    risk_service,
    search_service,
)
from app.services.audit_service import append_audit_log
from app.services.rate_limit import chat_rate_limiter, search_rate_limiter

router = APIRouter(tags=["Intelligence"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post(
    "/documents/{document_id}/analyze-risks",
    response_model=RiskAnalysisResponse,
    summary="Analyze legal document risk indicators",
)
def analyze_risks(
    document_id: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    llm_client: Annotated[LLMClient, Depends(get_user_llm_client_dep)],
    payload: RiskAnalysisRequest | None = None,
) -> RiskAnalysisResponse:
    """Detect Low/Medium/High risk indicators grounded in document chunks."""
    req = payload or RiskAnalysisRequest()
    return risk_service.analyze_document_risks(
        db,
        user=current_user,
        document_id=document_id,
        force_refresh=req.force_refresh,
        llm_client=llm_client,
        ip_address=_client_ip(request),
    )


@router.get(
    "/documents/{document_id}/risks",
    response_model=RiskAnalysisResponse,
    summary="Get cached risk indicators for a document",
)
def get_risks(
    document_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RiskAnalysisResponse:
    """Return cached risk indicators for a user-owned document."""
    return risk_service.get_document_risks(
        db,
        user_id=current_user.id,
        document_id=document_id,
    )


@router.post(
    "/documents/compare",
    response_model=DocumentComparisonResponse,
    summary="Compare two user-owned documents side-by-side",
)
def compare_documents(
    payload: CompareDocumentsRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    llm_client: Annotated[LLMClient, Depends(get_user_llm_client_dep)],
) -> DocumentComparisonResponse:
    """Compare clauses by type with difflib text diffs and AI interpretation."""
    return compare_service.compare_documents(
        db,
        user=current_user,
        base_document_id=payload.base_document_id,
        target_document_id=payload.target_document_id,
        force_refresh=payload.force_refresh,
        llm_client=llm_client,
        ip_address=_client_ip(request),
    )


@router.post(
    "/search",
    response_model=SearchResponse,
    summary="Search user-owned documents in semantic, keyword, or hybrid mode",
)
def search_documents(
    payload: SearchRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[Embedder, Depends(get_embedder_dep)],
) -> SearchResponse:
    """Execute owner-filtered semantic, keyword (BM25), or hybrid RRF search."""
    ip = _client_ip(request)
    try:
        search_rate_limiter.check_and_consume(
            current_user.id,
            limit=settings.search_rate_limit_count,
            window_seconds=settings.search_rate_limit_window_seconds,
        )
    except HTTPException as exc:
        if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            append_audit_log(
                db,
                user_id=current_user.id,
                action="security.rate_limit_exceeded",
                resource_type="search",
                resource_id=None,
                ip_address=ip,
                metadata={"limit": settings.search_rate_limit_count},
            )
            db.commit()
        raise
    return search_service.search_user_documents(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        embedder=embedder,
        ip_address=ip,
    )


@router.post(
    "/assistant/run",
    response_model=AssistantResponse,
    summary="Run an AI legal research assistant workflow over retrieved context",
)
def run_assistant(
    payload: AssistantRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[Embedder, Depends(get_embedder_dep)],
    reranker: Annotated[Reranker, Depends(get_reranker_dep)],
    llm_client: Annotated[LLMClient, Depends(get_user_llm_client_dep)],
) -> AssistantResponse:
    """Execute explain, define, dates, obligations, missing info, or lawyer questions."""
    ip = _client_ip(request)
    try:
        chat_rate_limiter.check_and_consume(
            current_user.id,
            limit=settings.chat_rate_limit_count,
            window_seconds=settings.chat_rate_limit_window_seconds,
        )
    except HTTPException as exc:
        if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            append_audit_log(
                db,
                user_id=current_user.id,
                action="security.rate_limit_exceeded",
                resource_type="assistant",
                resource_id=None,
                ip_address=ip,
                metadata={"limit": settings.chat_rate_limit_count},
            )
            db.commit()
        raise
    return assistant_service.run_assistant_workflow(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        embedder=embedder,
        reranker=reranker,
        llm_client=llm_client,
        ip_address=ip,
    )

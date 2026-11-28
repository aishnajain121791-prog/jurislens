"""RAG Chat SSE streaming, conversation history, rename/delete, feedback, and regenerate router."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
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
from app.schemas.auth import MessageResponse
from app.schemas.chat import (
    ChatConfigResponse,
    ChatMessageResponse,
    ChatRequest,
    ConversationDetailResponse,
    ConversationRenameRequest,
    ConversationSummaryResponse,
    MessageFeedbackRequest,
)
from app.services import chat_service
from app.services.audit_service import append_audit_log
from app.services.rate_limit import chat_rate_limiter

router = APIRouter(prefix="/chat", tags=["Chat"])


def _enforce_chat_rate_limit(
    db: Session,
    *,
    user_id: str,
    settings: Settings,
    ip_address: str | None,
) -> None:
    try:
        chat_rate_limiter.check_and_consume(
            user_id,
            limit=settings.chat_rate_limit_count,
            window_seconds=settings.chat_rate_limit_window_seconds,
        )
    except HTTPException as exc:
        if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            append_audit_log(
                db,
                user_id=user_id,
                action="security.rate_limit_exceeded",
                resource_type="chat",
                resource_id=None,
                ip_address=ip_address,
                metadata={"limit": settings.chat_rate_limit_count},
            )
            db.commit()
        raise


@router.get(
    "/config",
    response_model=ChatConfigResponse,
    summary="Get LLM provider configuration status",
)
def get_chat_config(
    _current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    llm_client: Annotated[LLMClient, Depends(get_user_llm_client_dep)],
) -> ChatConfigResponse:
    """Return whether an LLM API key is configured (without exposing secrets)."""
    return ChatConfigResponse(
        llm_configured=llm_client.is_configured(),
        provider=getattr(llm_client, "provider", settings.llm_provider),
        model=llm_client.model_name,
    )


@router.post("", summary="Ask a grounded legal research question (SSE stream)")
def chat_stream(
    payload: ChatRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[Embedder, Depends(get_embedder_dep)],
    reranker: Annotated[Reranker, Depends(get_reranker_dep)],
    llm_client: Annotated[LLMClient, Depends(get_user_llm_client_dep)],
) -> StreamingResponse:
    """Run hybrid RAG retrieval and stream structured grounded response via SSE."""
    _enforce_chat_rate_limit(
        db,
        user_id=current_user.id,
        settings=settings,
        ip_address=request.client.host if request.client else None,
    )
    conversation, user_msg, history, scoped_doc_ids, doc_names_by_id = (
        chat_service.prepare_chat_turn(
            db,
            user=current_user,
            message=payload.message,
            conversation_id=payload.conversation_id,
            document_ids=payload.document_ids,
        )
    )
    stream = chat_service.stream_prepared_chat_turn(
        db,
        user=current_user,
        conversation=conversation,
        user_msg=user_msg,
        history=history,
        scoped_doc_ids=scoped_doc_ids,
        doc_names_by_id=doc_names_by_id,
        settings=settings,
        embedder=embedder,
        reranker=reranker,
        llm_client=llm_client,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/history",
    response_model=list[ConversationSummaryResponse],
    summary="List user's conversations",
)
def get_chat_history(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ConversationSummaryResponse]:
    """Return all conversations owned by the authenticated user."""
    return chat_service.list_conversations(db, user_id=current_user.id)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Get a single conversation with messages",
)
def get_conversation(
    conversation_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ConversationDetailResponse:
    """Return a user-owned conversation and its ordered message history."""
    conv, messages = chat_service.get_conversation_detail(
        db,
        user_id=current_user.id,
        conversation_id=conversation_id,
    )
    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        document_id=conv.document_id,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[ChatMessageResponse.model_validate(m) for m in messages],
    )


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationSummaryResponse,
    summary="Rename a conversation",
)
def rename_conversation(
    conversation_id: str,
    payload: ConversationRenameRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ConversationSummaryResponse:
    """Update the title of a user-owned conversation."""
    conv = chat_service.rename_conversation(
        db,
        user_id=current_user.id,
        conversation_id=conversation_id,
        title=payload.title,
    )
    _, messages = chat_service.get_conversation_detail(
        db, user_id=current_user.id, conversation_id=conv.id
    )
    return ConversationSummaryResponse(
        id=conv.id,
        title=conv.title,
        document_id=conv.document_id,
        message_count=len(messages),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.delete(
    "/conversations/{conversation_id}",
    response_model=MessageResponse,
    summary="Delete a conversation",
)
def delete_conversation(
    conversation_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    """Delete a user-owned conversation and its messages."""
    chat_service.delete_conversation(
        db,
        user_id=current_user.id,
        conversation_id=conversation_id,
    )
    return MessageResponse(message="Conversation deleted.")


@router.post(
    "/conversations/{conversation_id}/messages/{message_id}/regenerate",
    summary="Regenerate an assistant answer via SSE",
)
def regenerate_message(
    conversation_id: str,
    message_id: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[Embedder, Depends(get_embedder_dep)],
    reranker: Annotated[Reranker, Depends(get_reranker_dep)],
    llm_client: Annotated[LLMClient, Depends(get_user_llm_client_dep)],
    document_ids: list[str] | None = None,
) -> StreamingResponse:
    """Regenerate a grounded answer for the specified conversation turn."""
    _enforce_chat_rate_limit(
        db,
        user_id=current_user.id,
        settings=settings,
        ip_address=request.client.host if request.client else None,
    )
    conversation, question, history, scoped_doc_ids, doc_names_by_id = (
        chat_service.prepare_regenerate_turn(
            db,
            user=current_user,
            conversation_id=conversation_id,
            message_id=message_id,
            document_ids=document_ids,
        )
    )
    stream = chat_service.stream_prepared_regenerate(
        db,
        user=current_user,
        conversation=conversation,
        question=question,
        history=history,
        scoped_doc_ids=scoped_doc_ids,
        doc_names_by_id=doc_names_by_id,
        settings=settings,
        embedder=embedder,
        reranker=reranker,
        llm_client=llm_client,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/messages/{message_id}/feedback",
    response_model=ChatMessageResponse,
    summary="Set thumbs up/down feedback on a message",
)
def message_feedback(
    message_id: str,
    payload: MessageFeedbackRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChatMessageResponse:
    """Persist thumbs up/down feedback for a user-owned message."""
    msg = chat_service.set_message_feedback(
        db,
        user_id=current_user.id,
        message_id=message_id,
        feedback=payload.feedback,
    )
    return ChatMessageResponse.model_validate(msg)

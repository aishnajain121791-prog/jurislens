"""Chat orchestration, history management, feedback, and SSE formatting."""

import json
from collections.abc import Iterator
from dataclasses import asdict

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import AuditLog, ChatMessage, Conversation, Document, User
from app.models.base import utc_now
from app.rag.embedder import Embedder
from app.rag.generator import GeneratedAnswer, generate_grounded_answer
from app.rag.llm import LLMClient, LLMGenerationError, MissingAPIKeyError
from app.rag.reranker import Reranker
from app.rag.retriever import retrieve_relevant_chunks
from app.schemas.chat import (
    ChatMessageResponse,
    ConversationSummaryResponse,
)


def _format_sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


def _derive_conversation_title(message: str) -> str:
    cleaned = " ".join(message.strip().split())
    if len(cleaned) <= 64:
        return cleaned
    return f"{cleaned[:61]}..."


def _resolve_owned_conversation(
    db: Session,
    *,
    user_id: str,
    conversation_id: str,
) -> Conversation:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    return conv


def _resolve_owned_document_names(
    db: Session,
    *,
    user_id: str,
    document_ids: list[str] | None,
) -> tuple[list[str] | None, dict[str, str]]:
    """Verify requested document_ids belong to user_id and map id -> display name."""
    stmt = select(Document).where(Document.user_id == user_id)
    if document_ids is not None:
        if not document_ids:
            return [], {}
        stmt = stmt.where(Document.id.in_(document_ids))

    docs = list(db.scalars(stmt).all())
    names_by_id = {doc.id: doc.original_filename for doc in docs}
    if document_ids is not None:
        missing = [doc_id for doc_id in document_ids if doc_id not in names_by_id]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more requested documents were not found.",
            )
        return list(names_by_id.keys()), names_by_id
    return None, names_by_id


def _load_recent_history(
    db: Session,
    *,
    conversation_id: str,
    user_id: str,
    limit: int = 8,
) -> list[tuple[str, str]]:
    rows = list(
        db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.conversation_id == conversation_id,
                ChatMessage.user_id == user_id,
            )
            .order_by(desc(ChatMessage.created_at))
            .limit(limit)
        ).all()
    )
    rows.reverse()
    return [(row.role, row.content) for row in rows]


def _serialize_generated_content(answer: GeneratedAnswer) -> str:
    parts = [answer.direct_answer]
    if answer.explanation:
        parts.append(answer.explanation)
    if answer.relevant_clause_text:
        parts.append(f"Relevant Clause:\n{answer.relevant_clause_text}")
    return "\n\n".join(parts)


def _persist_assistant_message(
    db: Session,
    *,
    conversation: Conversation,
    user_id: str,
    answer: GeneratedAnswer,
) -> ChatMessage:
    structured_dict = {
        "direct_answer": answer.direct_answer,
        "explanation": answer.explanation,
        "relevant_clause_text": answer.relevant_clause_text,
        "clause_verified": answer.clause_verified,
        "clause_verification_note": answer.clause_verification_note,
        "insufficient_information": answer.insufficient_information,
        "confidence_score": answer.confidence_score,
        "injection_flagged": answer.injection_flagged,
    }
    citations_list = [asdict(c) for c in answer.citations]

    assistant_msg = ChatMessage(
        conversation_id=conversation.id,
        user_id=user_id,
        role="assistant",
        content=_serialize_generated_content(answer),
        structured_json=structured_dict,
        citations_json=citations_list,
        model_name=answer.model_name,
    )
    conversation.updated_at = utc_now()
    db.add(assistant_msg)
    db.add(
        AuditLog(
            user_id=user_id,
            action="chat.query",
            resource_type="conversation",
            resource_id=conversation.id,
            metadata_json={
                "insufficient_information": answer.insufficient_information,
                "citation_count": len(citations_list),
                "injection_flagged": answer.injection_flagged,
            },
        )
    )
    db.commit()
    db.refresh(assistant_msg)
    return assistant_msg


def prepare_chat_turn(
    db: Session,
    *,
    user: User,
    message: str,
    conversation_id: str | None,
    document_ids: list[str] | None,
) -> tuple[Conversation, ChatMessage, list[tuple[str, str]], list[str] | None, dict[str, str]]:
    """Validate ownership and persist the user message before starting SSE stream."""
    scoped_doc_ids, doc_names_by_id = _resolve_owned_document_names(
        db,
        user_id=user.id,
        document_ids=document_ids,
    )

    if conversation_id:
        conversation = _resolve_owned_conversation(
            db, user_id=user.id, conversation_id=conversation_id
        )
        history = _load_recent_history(
            db, conversation_id=conversation.id, user_id=user.id
        )
    else:
        conversation = Conversation(
            user_id=user.id,
            document_id=scoped_doc_ids[0] if scoped_doc_ids and len(scoped_doc_ids) == 1 else None,
            title=_derive_conversation_title(message),
        )
        db.add(conversation)
        db.flush()
        history = []

    user_msg = ChatMessage(
        conversation_id=conversation.id,
        user_id=user.id,
        role="user",
        content=message.strip(),
    )
    db.add(user_msg)
    conversation.updated_at = utc_now()
    db.commit()
    db.refresh(conversation)
    db.refresh(user_msg)
    return conversation, user_msg, history, scoped_doc_ids, doc_names_by_id


def stream_prepared_chat_turn(
    db: Session,
    *,
    user: User,
    conversation: Conversation,
    user_msg: ChatMessage,
    history: list[tuple[str, str]],
    scoped_doc_ids: list[str] | None,
    doc_names_by_id: dict[str, str],
    settings: Settings,
    embedder: Embedder,
    reranker: Reranker,
    llm_client: LLMClient,
) -> Iterator[str]:
    """Yield SSE frames for a prepared chat turn."""
    yield _format_sse(
        "conversation",
        {
            "conversation_id": conversation.id,
            "title": conversation.title,
            "user_message": ChatMessageResponse.model_validate(user_msg).model_dump(mode="json"),
        },
    )

    yield from _execute_rag_stream(
        db,
        conversation=conversation,
        user_id=user.id,
        question=user_msg.content,
        history=history,
        scoped_doc_ids=scoped_doc_ids,
        doc_names_by_id=doc_names_by_id,
        settings=settings,
        embedder=embedder,
        reranker=reranker,
        llm_client=llm_client,
    )


def prepare_regenerate_turn(
    db: Session,
    *,
    user: User,
    conversation_id: str,
    message_id: str,
    document_ids: list[str] | None,
) -> tuple[Conversation, str, list[tuple[str, str]], list[str] | None, dict[str, str]]:
    """Validate ownership and resolve the prompt to regenerate before streaming."""
    conversation = _resolve_owned_conversation(
        db, user_id=user.id, conversation_id=conversation_id
    )
    target_msg = db.scalar(
        select(ChatMessage).where(
            ChatMessage.id == message_id,
            ChatMessage.conversation_id == conversation.id,
            ChatMessage.user_id == user.id,
        )
    )
    if target_msg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found.",
        )

    ordered = list(
        db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.conversation_id == conversation.id,
                ChatMessage.user_id == user.id,
            )
            .order_by(ChatMessage.created_at)
        ).all()
    )

    if target_msg.role == "user":
        question = target_msg.content
        history: list[tuple[str, str]] = []
        for m in ordered:
            if m.id == target_msg.id:
                break
            history.append((m.role, m.content))
    else:
        idx = next((i for i, m in enumerate(ordered) if m.id == target_msg.id), -1)
        prior_users = [m for m in ordered[:idx] if m.role == "user"]
        if not prior_users:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No preceding user question found to regenerate.",
            )
        prompt_msg = prior_users[-1]
        question = prompt_msg.content
        history = [(m.role, m.content) for m in ordered[: ordered.index(prompt_msg)]]

    scoped_doc_ids, doc_names_by_id = _resolve_owned_document_names(
        db,
        user_id=user.id,
        document_ids=document_ids,
    )
    return conversation, question, history, scoped_doc_ids, doc_names_by_id


def stream_prepared_regenerate(
    db: Session,
    *,
    user: User,
    conversation: Conversation,
    question: str,
    history: list[tuple[str, str]],
    scoped_doc_ids: list[str] | None,
    doc_names_by_id: dict[str, str],
    settings: Settings,
    embedder: Embedder,
    reranker: Reranker,
    llm_client: LLMClient,
) -> Iterator[str]:
    """Yield SSE frames for a prepared regenerate request."""
    yield _format_sse(
        "conversation",
        {"conversation_id": conversation.id, "title": conversation.title},
    )

    yield from _execute_rag_stream(
        db,
        conversation=conversation,
        user_id=user.id,
        question=question,
        history=history,
        scoped_doc_ids=scoped_doc_ids,
        doc_names_by_id=doc_names_by_id,
        settings=settings,
        embedder=embedder,
        reranker=reranker,
        llm_client=llm_client,
    )


def _execute_rag_stream(
    db: Session,
    *,
    conversation: Conversation,
    user_id: str,
    question: str,
    history: list[tuple[str, str]],
    scoped_doc_ids: list[str] | None,
    doc_names_by_id: dict[str, str],
    settings: Settings,
    embedder: Embedder,
    reranker: Reranker,
    llm_client: LLMClient,
) -> Iterator[str]:
    retrieval = retrieve_relevant_chunks(
        query=question,
        owner_id=user_id,
        settings=settings,
        embedder=embedder,
        reranker=reranker,
        history=history,
        document_ids=scoped_doc_ids,
    )

    try:
        answer = generate_grounded_answer(
            question=question,
            retrieval=retrieval,
            doc_names_by_id=doc_names_by_id,
            llm_client=llm_client,
        )
    except MissingAPIKeyError as exc:
        yield _format_sse(
            "error",
            {"detail": str(exc), "code": "MISSING_API_KEY"},
        )
        return
    except LLMGenerationError as exc:
        yield _format_sse(
            "error",
            {"detail": str(exc), "code": "LLM_GENERATION_FAILED"},
        )
        return

    yield _format_sse(
        "citations",
        {
            "citations": [asdict(c) for c in answer.citations],
            "confidence_score": answer.confidence_score,
            "insufficient_information": answer.insufficient_information,
            "injection_flagged": answer.injection_flagged,
        },
    )

    full_text = answer.direct_answer
    words = full_text.split(" ")
    for idx in range(0, len(words), 6):
        chunk_text = " ".join(words[idx : idx + 6])
        if idx + 6 < len(words):
            chunk_text += " "
        yield _format_sse("delta", {"text": chunk_text})

    assistant_msg = _persist_assistant_message(
        db,
        conversation=conversation,
        user_id=user_id,
        answer=answer,
    )
    serialized = ChatMessageResponse.model_validate(assistant_msg).model_dump(mode="json")
    yield _format_sse("done", {"message": serialized})


def list_conversations(
    db: Session,
    *,
    user_id: str,
) -> list[ConversationSummaryResponse]:
    """Return user-owned conversations ordered by most recently updated."""
    rows = db.execute(
        select(Conversation, func.count(ChatMessage.id))
        .outerjoin(ChatMessage, ChatMessage.conversation_id == Conversation.id)
        .where(Conversation.user_id == user_id)
        .group_by(Conversation.id)
        .order_by(desc(Conversation.updated_at))
    ).all()

    return [
        ConversationSummaryResponse(
            id=conv.id,
            title=conv.title,
            document_id=conv.document_id,
            message_count=int(msg_count or 0),
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )
        for conv, msg_count in rows
    ]


def get_conversation_detail(
    db: Session,
    *,
    user_id: str,
    conversation_id: str,
) -> tuple[Conversation, list[ChatMessage]]:
    """Return owned conversation and its ordered messages."""
    conv = _resolve_owned_conversation(db, user_id=user_id, conversation_id=conversation_id)
    messages = list(
        db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.conversation_id == conv.id,
                ChatMessage.user_id == user_id,
            )
            .order_by(ChatMessage.created_at)
        ).all()
    )
    return conv, messages


def rename_conversation(
    db: Session,
    *,
    user_id: str,
    conversation_id: str,
    title: str,
) -> Conversation:
    """Rename a user-owned conversation."""
    conv = _resolve_owned_conversation(db, user_id=user_id, conversation_id=conversation_id)
    conv.title = " ".join(title.strip().split())
    conv.updated_at = utc_now()
    db.commit()
    db.refresh(conv)
    return conv


def delete_conversation(
    db: Session,
    *,
    user_id: str,
    conversation_id: str,
) -> None:
    """Delete a user-owned conversation and cascade its messages."""
    conv = _resolve_owned_conversation(db, user_id=user_id, conversation_id=conversation_id)
    db.delete(conv)
    db.commit()


def set_message_feedback(
    db: Session,
    *,
    user_id: str,
    message_id: str,
    feedback: str | None,
) -> ChatMessage:
    """Record thumbs up/down feedback on a user-owned chat message."""
    msg = db.scalar(
        select(ChatMessage).where(
            ChatMessage.id == message_id,
            ChatMessage.user_id == user_id,
        )
    )
    if msg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found.",
        )
    msg.feedback = feedback
    db.commit()
    db.refresh(msg)
    return msg

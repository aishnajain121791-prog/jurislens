"""Real database aggregate service for the workspace Dashboard."""

from datetime import timedelta

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.security import as_utc
from app.models import (
    ChatMessage,
    Conversation,
    Document,
    DocumentChunk,
    DocumentSummary,
    ExtractedClause,
    RiskAssessment,
)
from app.models.base import utc_now
from app.schemas.workspace import (
    ActivityTrendPoint,
    DashboardRecentConversation,
    DashboardRecentDocument,
    DashboardRecentSummary,
    DashboardResponse,
    DashboardTotals,
    StatusBreakdownItem,
)

TREND_DAYS = 14


def get_user_dashboard(db: Session, *, user_id: str) -> DashboardResponse:
    """Compute real DB totals, status breakdown, recent activity, and 14-day trends."""
    docs_count = (
        db.scalar(select(func.count()).select_from(Document).where(Document.user_id == user_id))
        or 0
    )
    completed_count = (
        db.scalar(
            select(func.count())
            .select_from(Document)
            .where(Document.user_id == user_id, Document.status == "completed")
        )
        or 0
    )
    storage_bytes = (
        db.scalar(
            select(func.coalesce(func.sum(Document.file_size_bytes), 0)).where(
                Document.user_id == user_id
            )
        )
        or 0
    )
    chunks_count = (
        db.scalar(
            select(func.count()).select_from(DocumentChunk).where(DocumentChunk.user_id == user_id)
        )
        or 0
    )
    conversations_count = (
        db.scalar(
            select(func.count()).select_from(Conversation).where(Conversation.user_id == user_id)
        )
        or 0
    )
    summaries_count = (
        db.scalar(
            select(func.count())
            .select_from(DocumentSummary)
            .where(DocumentSummary.user_id == user_id)
        )
        or 0
    )
    clauses_count = (
        db.scalar(
            select(func.count())
            .select_from(ExtractedClause)
            .where(ExtractedClause.user_id == user_id)
        )
        or 0
    )
    risks_count = (
        db.scalar(
            select(func.count())
            .select_from(RiskAssessment)
            .where(RiskAssessment.user_id == user_id)
        )
        or 0
    )
    high_risks_count = (
        db.scalar(
            select(func.count())
            .select_from(RiskAssessment)
            .where(RiskAssessment.user_id == user_id, RiskAssessment.risk_level == "high")
        )
        or 0
    )

    status_rows = db.execute(
        select(Document.status, func.count(Document.id))
        .where(Document.user_id == user_id)
        .group_by(Document.status)
    ).all()
    status_breakdown = [
        StatusBreakdownItem(status=str(row_status), count=int(row_count))
        for row_status, row_count in sorted(status_rows, key=lambda r: str(r[0]))
    ]

    recent_docs_rows = list(
        db.scalars(
            select(Document)
            .where(Document.user_id == user_id)
            .order_by(desc(Document.created_at))
            .limit(5)
        ).all()
    )
    recent_documents = [
        DashboardRecentDocument(
            id=d.id,
            original_filename=d.original_filename,
            status=d.status,
            page_count=d.page_count,
            created_at=d.created_at,
        )
        for d in recent_docs_rows
    ]

    recent_conv_rows = db.execute(
        select(Conversation, func.count(ChatMessage.id))
        .outerjoin(ChatMessage, ChatMessage.conversation_id == Conversation.id)
        .where(Conversation.user_id == user_id)
        .group_by(Conversation.id)
        .order_by(desc(Conversation.updated_at))
        .limit(5)
    ).all()
    recent_conversations = [
        DashboardRecentConversation(
            id=conv.id,
            title=conv.title,
            message_count=int(msg_count),
            updated_at=conv.updated_at,
        )
        for conv, msg_count in recent_conv_rows
    ]

    recent_sum_rows = db.execute(
        select(DocumentSummary, Document.original_filename)
        .join(Document, Document.id == DocumentSummary.document_id)
        .where(DocumentSummary.user_id == user_id)
        .order_by(desc(DocumentSummary.created_at))
        .limit(5)
    ).all()
    recent_summaries = [
        DashboardRecentSummary(
            id=summary.id,
            document_id=summary.document_id,
            document_name=doc_name,
            summary_length=summary.summary_length,
            created_at=summary.created_at,
        )
        for summary, doc_name in recent_sum_rows
    ]

    today = utc_now().date()
    start_day = today - timedelta(days=TREND_DAYS - 1)
    cutoff_dt = utc_now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
        days=TREND_DAYS - 1
    )

    trend_buckets: dict[str, dict[str, int]] = {}
    for offset in range(TREND_DAYS):
        day_str = (start_day + timedelta(days=offset)).isoformat()
        trend_buckets[day_str] = {"uploads": 0, "messages": 0, "summaries": 0}

    doc_dates = db.scalars(
        select(Document.created_at).where(
            Document.user_id == user_id,
            Document.created_at >= cutoff_dt,
        )
    ).all()
    for dt in doc_dates:
        key = as_utc(dt).date().isoformat()
        if key in trend_buckets:
            trend_buckets[key]["uploads"] += 1

    msg_dates = db.scalars(
        select(ChatMessage.created_at).where(
            ChatMessage.user_id == user_id,
            ChatMessage.created_at >= cutoff_dt,
        )
    ).all()
    for dt in msg_dates:
        key = as_utc(dt).date().isoformat()
        if key in trend_buckets:
            trend_buckets[key]["messages"] += 1

    sum_dates = db.scalars(
        select(DocumentSummary.created_at).where(
            DocumentSummary.user_id == user_id,
            DocumentSummary.created_at >= cutoff_dt,
        )
    ).all()
    for dt in sum_dates:
        key = as_utc(dt).date().isoformat()
        if key in trend_buckets:
            trend_buckets[key]["summaries"] += 1

    activity_trends = [
        ActivityTrendPoint(
            date=day_str,
            uploads=counts["uploads"],
            messages=counts["messages"],
            summaries=counts["summaries"],
        )
        for day_str, counts in trend_buckets.items()
    ]

    return DashboardResponse(
        totals=DashboardTotals(
            documents=int(docs_count),
            completed_documents=int(completed_count),
            chunks=int(chunks_count),
            conversations=int(conversations_count),
            summaries=int(summaries_count),
            extracted_clauses=int(clauses_count),
            risk_assessments=int(risks_count),
            high_risks=int(high_risks_count),
            storage_bytes=int(storage_bytes),
        ),
        status_breakdown=status_breakdown,
        activity_trends=activity_trends,
        recent_documents=recent_documents,
        recent_conversations=recent_conversations,
        recent_summaries=recent_summaries,
    )

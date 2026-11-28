"""Owner-filtered semantic, keyword (BM25), and hybrid (RRF) search service."""

from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import User
from app.rag.bm25_index import search_bm25
from app.rag.embedder import Embedder
from app.rag.prompt_guard import guard_untrusted_chunk
from app.rag.vector_store import search_vectors
from app.schemas.chat import CitationResponse
from app.schemas.features import SearchRequest, SearchResponse, SearchResultItem
from app.services.shared_analysis import (
    get_owned_documents_or_404,
    record_audit_event,
)

RRF_K = 60

_FILE_TYPE_MIMES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def search_user_documents(
    db: Session,
    *,
    user: User,
    payload: SearchRequest,
    settings: Settings,
    embedder: Embedder,
    ip_address: str | None,
) -> SearchResponse:
    """Execute owner-filtered semantic, keyword, or hybrid search with citations."""
    scoped_ids, docs_by_id = get_owned_documents_or_404(
        db,
        user_id=user.id,
        document_ids=payload.document_ids,
    )

    if payload.file_type:
        target_mime = _FILE_TYPE_MIMES[payload.file_type]
        filtered_ids = [
            doc_id
            for doc_id, doc in docs_by_id.items()
            if doc.content_type == target_mime
            and (scoped_ids is None or doc_id in scoped_ids)
        ]
        effective_doc_ids: list[str] | None = filtered_ids
    else:
        effective_doc_ids = scoped_ids

    vector_dir = Path(settings.vector_store_dir)
    bm25_dir = Path(settings.bm25_index_dir)
    fetch_k = max(payload.top_k * 2, 20)

    dense_hits: list[dict[str, Any]] = []
    bm25_hits: list[dict[str, Any]] = []

    if payload.mode in {"semantic", "hybrid"}:
        q_emb = embedder.embed_texts([payload.query])[0]
        dense_hits = search_vectors(
            vector_store_dir=vector_dir,
            user_id=user.id,
            query_embedding=q_emb,
            top_k=fetch_k,
            document_ids=effective_doc_ids,
        )

    if payload.mode in {"keyword", "hybrid"}:
        bm25_hits = search_bm25(
            bm25_dir=bm25_dir,
            user_id=user.id,
            query=payload.query,
            top_k=fetch_k,
            document_ids=effective_doc_ids,
        )

    merged: dict[str, dict[str, Any]] = {}
    if payload.mode == "semantic":
        for hit in dense_hits:
            if hit.get("owner_id") == user.id:
                score = max(0.0, min(1.0, float(hit.get("score", 0.0))))
                merged[hit["chunk_id"]] = {**hit, "relevance_score": score}
    elif payload.mode == "keyword":
        max_bm25 = max((float(h.get("score", 0.0)) for h in bm25_hits), default=1.0) or 1.0
        for hit in bm25_hits:
            if hit.get("owner_id") == user.id:
                score = min(1.0, float(hit.get("score", 0.0)) / max_bm25)
                merged[hit["chunk_id"]] = {**hit, "relevance_score": score}
    else:
        rrf_scores: dict[str, float] = {}
        for rank, hit in enumerate(dense_hits, start=1):
            if hit.get("owner_id") != user.id:
                continue
            cid = hit["chunk_id"]
            merged.setdefault(cid, hit)
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (RRF_K + rank)
        for rank, hit in enumerate(bm25_hits, start=1):
            if hit.get("owner_id") != user.id:
                continue
            cid = hit["chunk_id"]
            merged.setdefault(cid, hit)
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (RRF_K + rank)

        max_possible_rrf = 2.0 / (RRF_K + 1)
        for cid, hit in merged.items():
            hit["relevance_score"] = min(1.0, rrf_scores[cid] / max_possible_rrf)

    section_filter = (payload.section_heading or "").strip().lower()
    ranked_items: list[SearchResultItem] = []

    for hit in sorted(
        merged.values(),
        key=lambda x: float(x.get("relevance_score", 0.0)),
        reverse=True,
    ):
        score = round(float(hit.get("relevance_score", 0.0)), 4)
        if score < payload.min_score:
            continue
        heading = hit.get("section_heading")
        if section_filter and section_filter not in (heading or "").lower():
            continue

        doc = docs_by_id.get(str(hit["document_id"]))
        doc_name = doc.original_filename if doc else "Unknown Document"
        raw_content = str(hit.get("content", ""))
        guarded = guard_untrusted_chunk(raw_content)
        snippet = guarded.sanitized_text[:320].strip()
        if len(guarded.sanitized_text) > 320:
            snippet = f"{snippet}..."

        citation = CitationResponse(
            chunk_id=str(hit["chunk_id"]),
            document_id=str(hit["document_id"]),
            document_name=doc_name,
            page_start=int(hit["page_start"]),
            page_end=int(hit["page_end"]),
            section_heading=heading,
            clause_number=hit.get("clause_number"),
            excerpt=snippet,
            confidence_score=score,
            injection_flagged=guarded.injection_detected,
        )
        ranked_items.append(
            SearchResultItem(
                chunk_id=citation.chunk_id,
                document_id=citation.document_id,
                document_name=doc_name,
                page_start=citation.page_start,
                page_end=citation.page_end,
                section_heading=heading,
                clause_number=citation.clause_number,
                snippet=snippet,
                relevance_score=score,
                citation=citation,
            )
        )
        if len(ranked_items) >= payload.top_k:
            break

    record_audit_event(
        db,
        user_id=user.id,
        action="search.query",
        resource_type="search",
        resource_id=None,
        ip_address=ip_address,
        metadata={"mode": payload.mode, "result_count": len(ranked_items)},
    )
    db.commit()

    return SearchResponse(
        query=payload.query,
        mode=payload.mode,
        total=len(ranked_items),
        results=ranked_items,
    )

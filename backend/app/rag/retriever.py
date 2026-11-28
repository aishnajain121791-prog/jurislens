"""Hybrid retrieval combining dense FAISS + BM25 via RRF and cross-encoder reranking."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.rag.bm25_index import search_bm25
from app.rag.embedder import Embedder
from app.rag.query_rewriter import rewrite_query_with_history
from app.rag.reranker import Reranker
from app.rag.vector_store import search_vectors

RRF_K = 60


@dataclass(frozen=True)
class RetrievedChunk:
    """Ranked retrieved chunk with full server-side provenance metadata."""

    chunk_id: str
    document_id: str
    owner_id: str
    page_start: int
    page_end: int
    section_heading: str | None
    clause_number: str | None
    chunk_index: int
    char_start: int
    char_end: int
    content: str
    dense_score: float
    bm25_score: float
    rrf_score: float
    rerank_score: float
    confidence_score: float


@dataclass(frozen=True)
class RetrievalResult:
    """Outcome of hybrid retrieval and confidence gating."""

    rewritten_query: str
    chunks: list[RetrievedChunk]
    confidence_score: float
    insufficient_information: bool


def _merge_with_rrf(
    dense_hits: list[dict[str, Any]],
    bm25_hits: list[dict[str, Any]],
    *,
    owner_id: str,
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}

    for rank, hit in enumerate(dense_hits, start=1):
        if hit.get("owner_id") != owner_id:
            continue
        cid = hit["chunk_id"]
        entry = merged.setdefault(
            cid,
            {
                **hit,
                "dense_score": 0.0,
                "bm25_score": 0.0,
                "rrf_score": 0.0,
            },
        )
        entry["dense_score"] = max(entry["dense_score"], float(hit.get("score", 0.0)))
        entry["rrf_score"] += 1.0 / (RRF_K + rank)

    for rank, hit in enumerate(bm25_hits, start=1):
        if hit.get("owner_id") != owner_id:
            continue
        cid = hit["chunk_id"]
        entry = merged.setdefault(
            cid,
            {
                **hit,
                "dense_score": 0.0,
                "bm25_score": 0.0,
                "rrf_score": 0.0,
            },
        )
        entry["bm25_score"] = max(entry["bm25_score"], float(hit.get("score", 0.0)))
        entry["rrf_score"] += 1.0 / (RRF_K + rank)

    candidates = list(merged.values())
    candidates.sort(key=lambda item: float(item["rrf_score"]), reverse=True)
    return candidates


def retrieve_relevant_chunks(
    *,
    query: str,
    owner_id: str,
    settings: Settings,
    embedder: Embedder,
    reranker: Reranker,
    history: list[tuple[str, str]] | None = None,
    document_ids: list[str] | None = None,
) -> RetrievalResult:
    """Execute query rewriting, dense + BM25 search, RRF merge, rerank, and confidence gate."""
    rewritten_query = rewrite_query_with_history(query, history or [])
    if not rewritten_query:
        return RetrievalResult(
            rewritten_query="",
            chunks=[],
            confidence_score=0.0,
            insufficient_information=True,
        )

    vector_dir = Path(settings.vector_store_dir)
    bm25_dir = Path(settings.bm25_index_dir)
    top_k = settings.retrieval_top_k

    query_embedding = embedder.embed_texts([rewritten_query])[0]
    dense_hits = search_vectors(
        vector_store_dir=vector_dir,
        user_id=owner_id,
        query_embedding=query_embedding,
        top_k=top_k,
        document_ids=document_ids,
    )
    bm25_hits = search_bm25(
        bm25_dir=bm25_dir,
        user_id=owner_id,
        query=rewritten_query,
        top_k=top_k,
        document_ids=document_ids,
    )

    fused = _merge_with_rrf(dense_hits, bm25_hits, owner_id=owner_id)
    if not fused:
        return RetrievalResult(
            rewritten_query=rewritten_query,
            chunks=[],
            confidence_score=0.0,
            insufficient_information=True,
        )

    rerank_pool = fused[:top_k]
    rerank_scores = reranker.score_pairs(
        rewritten_query,
        [str(item.get("content", "")) for item in rerank_pool],
    )

    ranked: list[RetrievedChunk] = []
    for item, rerank_score in zip(rerank_pool, rerank_scores, strict=True):
        dense_score = max(0.0, min(1.0, float(item["dense_score"])))
        bm25_bonus = 0.05 if float(item["bm25_score"]) > 0.0 else 0.0
        raw_conf = min(1.0, 0.85 * float(rerank_score) + 0.15 * dense_score + bm25_bonus)
        confidence = float(rerank_score) if float(rerank_score) < 0.10 else raw_conf

        ranked.append(
            RetrievedChunk(
                chunk_id=str(item["chunk_id"]),
                document_id=str(item["document_id"]),
                owner_id=str(item["owner_id"]),
                page_start=int(item["page_start"]),
                page_end=int(item["page_end"]),
                section_heading=item.get("section_heading"),
                clause_number=item.get("clause_number"),
                chunk_index=int(item["chunk_index"]),
                char_start=int(item["char_start"]),
                char_end=int(item["char_end"]),
                content=str(item.get("content", "")),
                dense_score=dense_score,
                bm25_score=float(item["bm25_score"]),
                rrf_score=float(item["rrf_score"]),
                rerank_score=float(rerank_score),
                confidence_score=confidence,
            )
        )

    ranked.sort(key=lambda c: c.confidence_score, reverse=True)
    top_chunks = ranked[: settings.rerank_top_n]
    top_confidence = top_chunks[0].confidence_score if top_chunks else 0.0
    insufficient = top_confidence < settings.retrieval_confidence_threshold

    return RetrievalResult(
        rewritten_query=rewritten_query,
        chunks=top_chunks,
        confidence_score=top_confidence,
        insufficient_information=insufficient,
    )

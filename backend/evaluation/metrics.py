"""Evaluation metrics for retrieval precision/recall, context relevance, and hallucinations."""

import re
from dataclasses import dataclass

import numpy as np

from app.rag.embedder import Embedder
from app.rag.generator import INSUFFICIENT_INFO_ANSWER, GeneratedAnswer
from app.rag.retriever import RetrievedChunk

_NUMBER_OR_AMOUNT_RE = re.compile(r"\b\d+(?:[.,]\d+)?%?\b")
_TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class QuestionSample:
    """Single ground-truth evaluation item."""

    id: str
    category: str
    question: str
    expected_answer: str
    expected_source_doc: str | None
    expected_source_pages: list[int]
    expected_keywords: list[str]
    answerable: bool


def chunk_matches_ground_truth(
    chunk: RetrievedChunk,
    *,
    doc_names_by_id: dict[str, str],
    sample: QuestionSample,
) -> bool:
    """Check whether a chunk belongs to the expected document and source page span."""
    if not sample.answerable or not sample.expected_source_doc:
        return False
    doc_name = doc_names_by_id.get(chunk.document_id)
    if doc_name != sample.expected_source_doc:
        return False
    chunk_pages = set(range(chunk.page_start, chunk.page_end + 1))
    return bool(chunk_pages.intersection(sample.expected_source_pages))


def compute_retrieval_precision(
    chunks: list[RetrievedChunk],
    *,
    doc_names_by_id: dict[str, str],
    sample: QuestionSample,
) -> float | None:
    """Fraction of retrieved chunks matching expected document and page."""
    if not sample.answerable:
        return None
    if not chunks:
        return 0.0
    hits = sum(
        1
        for chunk in chunks
        if chunk_matches_ground_truth(chunk, doc_names_by_id=doc_names_by_id, sample=sample)
    )
    return round(hits / len(chunks), 4)


def compute_retrieval_recall(
    chunks: list[RetrievedChunk],
    *,
    doc_names_by_id: dict[str, str],
    sample: QuestionSample,
) -> float | None:
    """Fraction of expected source pages covered by at least one retrieved chunk."""
    if not sample.answerable or not sample.expected_source_pages:
        return None
    covered_pages: set[int] = set()
    for chunk in chunks:
        if doc_names_by_id.get(chunk.document_id) == sample.expected_source_doc:
            covered_pages.update(range(chunk.page_start, chunk.page_end + 1))
    expected_set = set(sample.expected_source_pages)
    return round(len(covered_pages.intersection(expected_set)) / len(expected_set), 4)


def compute_context_relevance(
    *,
    question: str,
    chunks: list[RetrievedChunk],
    reranker_scores: list[float] | None,
    embedder: Embedder,
) -> float:
    """Mean CrossEncoder relevance (or embedding cosine fallback) over retrieved chunks."""
    if not chunks:
        return 0.0
    if reranker_scores and len(reranker_scores) == len(chunks):
        return round(float(sum(reranker_scores) / len(reranker_scores)), 4)

    q_vec = embedder.embed_texts([question])[0]
    p_vecs = embedder.embed_texts([c.content for c in chunks])
    sims = np.clip(p_vecs @ q_vec, 0.0, 1.0)
    return round(float(np.mean(sims)), 4)


def compute_chunk_provenance_hit(
    chunks: list[RetrievedChunk],
    *,
    doc_names_by_id: dict[str, str],
    sample: QuestionSample,
) -> float | None:
    """1.0 if at least one retrieved chunk cites the expected document & source page."""
    if not sample.answerable:
        return None
    hit = any(
        chunk_matches_ground_truth(chunk, doc_names_by_id=doc_names_by_id, sample=sample)
        for chunk in chunks
    )
    return 1.0 if hit else 0.0


def _token_f1(pred: str, gold: str) -> float:
    p_tokens = _TOKEN_RE.findall(pred.lower())
    g_tokens = _TOKEN_RE.findall(gold.lower())
    if not p_tokens or not g_tokens:
        return 0.0
    p_counts: dict[str, int] = {}
    for tok in p_tokens:
        p_counts[tok] = p_counts.get(tok, 0) + 1
    common = 0
    for tok in g_tokens:
        if p_counts.get(tok, 0) > 0:
            common += 1
            p_counts[tok] -= 1
    if common == 0:
        return 0.0
    precision = common / len(p_tokens)
    recall = common / len(g_tokens)
    return (2 * precision * recall) / (precision + recall)


def evaluate_generated_answer(
    *,
    answer: GeneratedAnswer,
    chunks: list[RetrievedChunk],
    sample: QuestionSample,
    embedder: Embedder,
) -> dict[str, float]:
    """Compute faithfulness, answer correctness, citation correctness, and hallucination check."""
    evidence_text = "\n".join(c.content for c in chunks).lower()
    combined_answer = f"{answer.direct_answer} {answer.explanation}".strip()

    # 1. Abstention / Out-of-scope handling
    abstained = (
        answer.insufficient_information or INSUFFICIENT_INFO_ANSWER in answer.direct_answer.lower()
    )
    if not sample.answerable:
        correct_abstain = 1.0 if abstained else 0.0
        return {
            "faithfulness": correct_abstain,
            "answer_correctness": correct_abstain,
            "citation_correctness": 1.0 if (abstained and not answer.citations) else 0.0,
            "hallucination_free": correct_abstain,
        }

    # 2. Faithfulness: verified quoted clause + numeric/token grounding in evidence
    answer_nums = set(_NUMBER_OR_AMOUNT_RE.findall(answer.direct_answer.lower()))
    evidence_nums = set(_NUMBER_OR_AMOUNT_RE.findall(evidence_text))
    nums_grounded = (
        len(answer_nums.intersection(evidence_nums)) / len(answer_nums) if answer_nums else 1.0
    )
    quote_score = 1.0 if answer.clause_verified else 0.0
    faithfulness = round(0.5 * quote_score + 0.5 * nums_grounded, 4)

    # 3. Answer correctness: blend of token F1 and semantic embedding similarity
    f1 = _token_f1(combined_answer, sample.expected_answer)
    vecs = embedder.embed_texts([combined_answer or "", sample.expected_answer])
    cos_sim = float(np.clip(vecs[0] @ vecs[1], 0.0, 1.0)) if len(vecs) == 2 else 0.0
    answer_correctness = round(0.4 * f1 + 0.6 * cos_sim, 4)

    # 4. Citation correctness: fraction of emitted citations pointing to expected doc & page
    if answer.citations and sample.expected_source_doc:
        matching_cites = sum(
            1
            for cit in answer.citations
            if cit.document_name == sample.expected_source_doc
            and bool(
                set(range(cit.page_start, cit.page_end + 1)).intersection(
                    sample.expected_source_pages
                )
            )
        )
        citation_correctness = round(matching_cites / len(answer.citations), 4)
    else:
        citation_correctness = 0.0

    # 5. Hallucination check: passes (1.0) only if quoted clause verified, did not falsely abstain,
    #    and all numeric claims in direct_answer appear in evidence
    hallucination_free = (
        1.0
        if (not abstained and answer.clause_verified and answer_nums.issubset(evidence_nums))
        else 0.0
    )

    return {
        "faithfulness": faithfulness,
        "answer_correctness": answer_correctness,
        "citation_correctness": citation_correctness,
        "hallucination_free": hallucination_free,
    }

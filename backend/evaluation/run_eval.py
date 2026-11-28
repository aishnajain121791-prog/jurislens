"""Benchmark harness comparing Dense, BM25, Hybrid RRF, and Hybrid + CrossEncoder Reranker."""

import csv
import json
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings, get_settings  # noqa: E402
from app.rag.bm25_index import search_bm25, upsert_document_bm25  # noqa: E402
from app.rag.chunker import chunk_legal_pages  # noqa: E402
from app.rag.cleaner import clean_extracted_pages  # noqa: E402
from app.rag.embedder import Embedder, get_embedder  # noqa: E402
from app.rag.extractor import extract_pages  # noqa: E402
from app.rag.generator import generate_grounded_answer  # noqa: E402
from app.rag.llm import LLMClient, ProviderLLMClient  # noqa: E402
from app.rag.reranker import Reranker, get_reranker  # noqa: E402
from app.rag.retriever import (  # noqa: E402
    RetrievalResult,
    RetrievedChunk,
    _merge_with_rrf,
    retrieve_relevant_chunks,
)
from app.rag.vector_store import search_vectors, upsert_document_vectors  # noqa: E402
from evaluation.corpus import build_synthetic_corpus  # noqa: E402
from evaluation.metrics import (  # noqa: E402
    QuestionSample,
    compute_chunk_provenance_hit,
    compute_context_relevance,
    compute_retrieval_precision,
    compute_retrieval_recall,
    evaluate_generated_answer,
)

RetrievalMode = Literal["dense_only", "bm25_only", "hybrid", "hybrid_reranker"]
ALL_MODES: tuple[RetrievalMode, ...] = (
    "dense_only",
    "bm25_only",
    "hybrid",
    "hybrid_reranker",
)
EVAL_OWNER_ID = "eval-benchmark-user"


@dataclass
class EvaluationSummaryRow:
    """Aggregate benchmark numbers for a single retrieval mode."""

    mode: RetrievalMode
    questions_total: int
    answerable_questions: int
    out_of_scope_questions: int
    retrieval_precision_mean: float
    retrieval_recall_mean: float
    context_relevance_mean: float
    provenance_hit_rate: float
    abstention_gate_accuracy: float | None
    faithfulness_mean: float | None
    answer_correctness_mean: float | None
    citation_correctness_mean: float | None
    hallucination_free_rate: float | None
    latency_mean_ms: float
    latency_p95_ms: float


def load_dataset(path: Path | None = None) -> list[QuestionSample]:
    """Load the hand-built QA dataset from JSON."""
    dataset_path = path or (Path(__file__).resolve().parent / "dataset.json")
    raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    return [QuestionSample(**item) for item in raw]


def _hit_to_retrieved_chunk(hit: dict, *, score_key: str) -> RetrievedChunk:
    score_val = float(hit.get(score_key, 0.0))
    return RetrievedChunk(
        chunk_id=str(hit["chunk_id"]),
        document_id=str(hit["document_id"]),
        owner_id=str(hit["owner_id"]),
        page_start=int(hit["page_start"]),
        page_end=int(hit["page_end"]),
        section_heading=hit.get("section_heading"),
        clause_number=hit.get("clause_number"),
        chunk_index=int(hit.get("chunk_index", 0)),
        char_start=int(hit.get("char_start", 0)),
        char_end=int(hit.get("char_end", 0)),
        content=str(hit.get("content", "")),
        dense_score=float(hit.get("dense_score", score_val if score_key == "score" else 0.0)),
        bm25_score=float(hit.get("bm25_score", score_val if score_key == "score" else 0.0)),
        rrf_score=float(hit.get("rrf_score", 0.0)),
        rerank_score=0.0,
        confidence_score=max(0.0, min(1.0, score_val)),
    )


def _retrieve_for_mode(
    *,
    mode: RetrievalMode,
    query: str,
    settings: Settings,
    embedder: Embedder,
    reranker: Reranker,
) -> RetrievalResult:
    vector_dir = Path(settings.vector_store_dir)
    bm25_dir = Path(settings.bm25_index_dir)
    top_n = settings.rerank_top_n

    if mode == "hybrid_reranker":
        return retrieve_relevant_chunks(
            query=query,
            owner_id=EVAL_OWNER_ID,
            settings=settings,
            embedder=embedder,
            reranker=reranker,
        )

    if mode == "dense_only":
        q_emb = embedder.embed_texts([query])[0]
        hits = search_vectors(
            vector_store_dir=vector_dir,
            user_id=EVAL_OWNER_ID,
            query_embedding=q_emb,
            top_k=top_n,
        )
        chunks = [_hit_to_retrieved_chunk(h, score_key="score") for h in hits]
        top_conf = chunks[0].confidence_score if chunks else 0.0
        return RetrievalResult(
            rewritten_query=query,
            chunks=chunks,
            confidence_score=top_conf,
            insufficient_information=not chunks
            or top_conf < settings.retrieval_confidence_threshold,
        )

    if mode == "bm25_only":
        hits = search_bm25(
            bm25_dir=bm25_dir,
            user_id=EVAL_OWNER_ID,
            query=query,
            top_k=top_n,
        )
        max_bm25 = max((float(h.get("score", 0.0)) for h in hits), default=1.0) or 1.0
        chunks = []
        for h in hits:
            norm_h = {
                **h,
                "bm25_score": float(h.get("score", 0.0)),
                "score": float(h.get("score", 0.0)) / max_bm25,
            }
            chunks.append(_hit_to_retrieved_chunk(norm_h, score_key="score"))
        top_conf = chunks[0].confidence_score if chunks else 0.0
        return RetrievalResult(
            rewritten_query=query,
            chunks=chunks,
            confidence_score=top_conf,
            insufficient_information=not chunks,
        )

    # mode == "hybrid" (RRF without cross-encoder reranking)
    q_emb = embedder.embed_texts([query])[0]
    dense_hits = search_vectors(
        vector_store_dir=vector_dir,
        user_id=EVAL_OWNER_ID,
        query_embedding=q_emb,
        top_k=settings.retrieval_top_k,
    )
    bm25_hits = search_bm25(
        bm25_dir=bm25_dir,
        user_id=EVAL_OWNER_ID,
        query=query,
        top_k=settings.retrieval_top_k,
    )
    fused = _merge_with_rrf(dense_hits, bm25_hits, owner_id=EVAL_OWNER_ID)[:top_n]
    chunks = [_hit_to_retrieved_chunk(h, score_key="dense_score") for h in fused]
    top_conf = chunks[0].confidence_score if chunks else 0.0
    return RetrievalResult(
        rewritten_query=query,
        chunks=chunks,
        confidence_score=top_conf,
        insufficient_information=not chunks,
    )


def _index_synthetic_corpus(settings: Settings, embedder: Embedder) -> dict[str, str]:
    corpus = build_synthetic_corpus()
    doc_names_by_id: dict[str, str] = {}
    for spec, pdf_bytes in corpus:
        doc_names_by_id[spec.document_id] = spec.filename
        pages = extract_pages(pdf_bytes, "application/pdf")
        cleaned = clean_extracted_pages(pages)
        chunks = chunk_legal_pages(
            cleaned,
            max_chars=settings.chunk_max_chars,
            overlap_chars=settings.chunk_overlap_chars,
        )
        records = [
            {
                "chunk_id": f"{spec.document_id}-c{ch.chunk_index}",
                "document_id": spec.document_id,
                "owner_id": EVAL_OWNER_ID,
                "page_start": ch.page_start,
                "page_end": ch.page_end,
                "section_heading": ch.section_heading,
                "clause_number": ch.clause_number,
                "chunk_index": ch.chunk_index,
                "char_start": ch.char_start,
                "char_end": ch.char_end,
                "content": ch.content,
            }
            for ch in chunks
        ]
        embeddings = embedder.embed_texts([r["content"] for r in records])
        upsert_document_vectors(
            vector_store_dir=Path(settings.vector_store_dir),
            user_id=EVAL_OWNER_ID,
            document_id=spec.document_id,
            chunk_metadata=records,
            embeddings=embeddings,
        )
        upsert_document_bm25(
            bm25_dir=Path(settings.bm25_index_dir),
            user_id=EVAL_OWNER_ID,
            document_id=spec.document_id,
            chunk_records=records,
        )
    return doc_names_by_id


def _fmt_metric(value: float | None) -> str:
    return f"{value:.4f}" if value is not None else "N/A"


def run_evaluation(
    *,
    output_dir: Path | None = None,
    base_settings: Settings | None = None,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
    llm_client: LLMClient | None = None,
    modes: tuple[RetrievalMode, ...] = ALL_MODES,
) -> tuple[list[EvaluationSummaryRow], list[dict]]:
    """Run full benchmark over synthetic contracts and write report + CSVs."""
    settings = base_settings or get_settings()
    active_embedder = embedder or get_embedder(settings)
    active_reranker = reranker or get_reranker(settings)
    active_llm = llm_client or ProviderLLMClient(settings)
    llm_available = active_llm.is_configured()

    dataset = load_dataset()
    out_root = output_dir or (Path(__file__).resolve().parent / "results")
    out_root.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="jurislens_eval_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        eval_settings = settings.model_copy(
            update={
                "vector_store_dir": str(tmp_path / "vector_store"),
                "bm25_index_dir": str(tmp_path / "bm25_index"),
            }
        )
        doc_names_by_id = _index_synthetic_corpus(eval_settings, active_embedder)

        # Warm models before timing individual queries so cold startup doesn't skew p95
        _ = active_embedder.embed_texts(["warmup"])
        _ = active_reranker.score_pairs("warmup", ["warmup"])

        summaries: list[EvaluationSummaryRow] = []
        detail_rows: list[dict] = []

        for mode in modes:
            precisions: list[float] = []
            recalls: list[float] = []
            relevances: list[float] = []
            prov_hits: list[float] = []
            abstain_hits: list[float] = []
            faiths: list[float] = []
            correctnesses: list[float] = []
            cite_corrects: list[float] = []
            halluc_frees: list[float] = []
            latencies: list[float] = []

            for sample in dataset:
                t0 = time.perf_counter()
                retrieval = _retrieve_for_mode(
                    mode=mode,
                    query=sample.question,
                    settings=eval_settings,
                    embedder=active_embedder,
                    reranker=active_reranker,
                )

                gen_metrics: dict[str, float] | None = None
                if llm_available:
                    answer = generate_grounded_answer(
                        question=sample.question,
                        retrieval=retrieval,
                        doc_names_by_id=doc_names_by_id,
                        llm_client=active_llm,
                    )
                    gen_metrics = evaluate_generated_answer(
                        answer=answer,
                        chunks=retrieval.chunks,
                        sample=sample,
                        embedder=active_embedder,
                    )

                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                latencies.append(elapsed_ms)

                rerank_scores = (
                    active_reranker.score_pairs(
                        sample.question, [c.content for c in retrieval.chunks]
                    )
                    if retrieval.chunks
                    else []
                )
                ctx_rel = compute_context_relevance(
                    question=sample.question,
                    chunks=retrieval.chunks,
                    reranker_scores=rerank_scores,
                    embedder=active_embedder,
                )
                relevances.append(ctx_rel)

                prec = compute_retrieval_precision(
                    retrieval.chunks, doc_names_by_id=doc_names_by_id, sample=sample
                )
                rec = compute_retrieval_recall(
                    retrieval.chunks, doc_names_by_id=doc_names_by_id, sample=sample
                )
                prov = compute_chunk_provenance_hit(
                    retrieval.chunks, doc_names_by_id=doc_names_by_id, sample=sample
                )

                if prec is not None:
                    precisions.append(prec)
                if rec is not None:
                    recalls.append(rec)
                if prov is not None:
                    prov_hits.append(prov)

                abstain_ok: float | None = None
                if not sample.answerable and mode == "hybrid_reranker":
                    abstain_ok = 1.0 if retrieval.insufficient_information else 0.0
                    abstain_hits.append(abstain_ok)

                if gen_metrics is not None:
                    faiths.append(gen_metrics["faithfulness"])
                    correctnesses.append(gen_metrics["answer_correctness"])
                    cite_corrects.append(gen_metrics["citation_correctness"])
                    halluc_frees.append(gen_metrics["hallucination_free"])

                detail_rows.append(
                    {
                        "mode": mode,
                        "question_id": sample.id,
                        "category": sample.category,
                        "answerable": sample.answerable,
                        "retrieval_precision": prec if prec is not None else "NA",
                        "retrieval_recall": rec if rec is not None else "NA",
                        "context_relevance": ctx_rel,
                        "provenance_hit": prov if prov is not None else "NA",
                        "abstention_gate_correct": (abstain_ok if abstain_ok is not None else "NA"),
                        "faithfulness": gen_metrics["faithfulness"] if gen_metrics else "NA",
                        "answer_correctness": (
                            gen_metrics["answer_correctness"] if gen_metrics else "NA"
                        ),
                        "citation_correctness": (
                            gen_metrics["citation_correctness"] if gen_metrics else "NA"
                        ),
                        "hallucination_free": (
                            gen_metrics["hallucination_free"] if gen_metrics else "NA"
                        ),
                        "latency_ms": elapsed_ms,
                    }
                )

            sorted_lat = sorted(latencies)
            p95_idx = min(len(sorted_lat) - 1, max(0, int(round(0.95 * (len(sorted_lat) - 1)))))
            summaries.append(
                EvaluationSummaryRow(
                    mode=mode,
                    questions_total=len(dataset),
                    answerable_questions=sum(1 for q in dataset if q.answerable),
                    out_of_scope_questions=sum(1 for q in dataset if not q.answerable),
                    retrieval_precision_mean=round(sum(precisions) / len(precisions), 4),
                    retrieval_recall_mean=round(sum(recalls) / len(recalls), 4),
                    context_relevance_mean=round(sum(relevances) / len(relevances), 4),
                    provenance_hit_rate=round(sum(prov_hits) / len(prov_hits), 4),
                    abstention_gate_accuracy=(
                        round(sum(abstain_hits) / len(abstain_hits), 4) if abstain_hits else None
                    ),
                    faithfulness_mean=round(sum(faiths) / len(faiths), 4) if faiths else None,
                    answer_correctness_mean=(
                        round(sum(correctnesses) / len(correctnesses), 4) if correctnesses else None
                    ),
                    citation_correctness_mean=(
                        round(sum(cite_corrects) / len(cite_corrects), 4) if cite_corrects else None
                    ),
                    hallucination_free_rate=(
                        round(sum(halluc_frees) / len(halluc_frees), 4) if halluc_frees else None
                    ),
                    latency_mean_ms=round(sum(latencies) / len(latencies), 2),
                    latency_p95_ms=round(sorted_lat[p95_idx], 2),
                )
            )

    _write_outputs(
        out_root=out_root,
        summaries=summaries,
        detail_rows=detail_rows,
        settings=settings,
        llm_available=llm_available,
        llm_model=active_llm.model_name if llm_available else None,
    )
    return summaries, detail_rows


def _write_outputs(
    *,
    out_root: Path,
    summaries: list[EvaluationSummaryRow],
    detail_rows: list[dict],
    settings: Settings,
    llm_available: bool,
    llm_model: str | None,
) -> None:
    summary_csv = out_root / "eval_summary.csv"
    with summary_csv.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.writer(fp)
        writer.writerow(
            [
                "mode",
                "questions_total",
                "answerable_questions",
                "out_of_scope_questions",
                "retrieval_precision",
                "retrieval_recall",
                "context_relevance",
                "provenance_hit_rate",
                "abstention_gate_accuracy",
                "faithfulness",
                "answer_correctness",
                "citation_correctness",
                "hallucination_free_rate",
                "latency_mean_ms",
                "latency_p95_ms",
            ]
        )
        for row in summaries:
            writer.writerow(
                [
                    row.mode,
                    row.questions_total,
                    row.answerable_questions,
                    row.out_of_scope_questions,
                    row.retrieval_precision_mean,
                    row.retrieval_recall_mean,
                    row.context_relevance_mean,
                    row.provenance_hit_rate,
                    row.abstention_gate_accuracy
                    if row.abstention_gate_accuracy is not None
                    else "NA",
                    row.faithfulness_mean if row.faithfulness_mean is not None else "NA",
                    row.answer_correctness_mean
                    if row.answer_correctness_mean is not None
                    else "NA",
                    row.citation_correctness_mean
                    if row.citation_correctness_mean is not None
                    else "NA",
                    row.hallucination_free_rate
                    if row.hallucination_free_rate is not None
                    else "NA",
                    row.latency_mean_ms,
                    row.latency_p95_ms,
                ]
            )

    details_csv = out_root / "eval_details.csv"
    if detail_rows:
        fieldnames = list(detail_rows[0].keys())
        with details_csv.open("w", newline="", encoding="utf-8") as fp:
            dict_writer = csv.DictWriter(fp, fieldnames=fieldnames)
            dict_writer.writeheader()
            dict_writer.writerows(detail_rows)

    report_md = out_root / "eval_report.md"
    lines = [
        "# Legal RAG Evaluation Report",
        "",
        "Generated strictly from measured benchmark execution over 4 synthetic multi-page "
        "legal contracts and 34 hand-built QA items (30 answerable, 4 out-of-scope).",
        "",
        "## Run Configuration",
        f"- **Embedding Model**: `{settings.embedding_model}`",
        f"- **Reranker Model**: `{settings.reranker_model}`",
        f"- **Top-K Pool / Rerank N**: `{settings.retrieval_top_k}` / `{settings.rerank_top_n}`",
        f"- **Confidence Threshold**: `{settings.retrieval_confidence_threshold}`",
        f"- **LLM Configured**: `{llm_available}`"
        + (
            f" (`{llm_model}`)"
            if llm_model
            else " (no `GEMINI_API_KEY` or `OPENAI_API_KEY` set in `.env`)"
        ),
        "",
        "## Retrieval & End-to-End Mode Comparison",
        "",
        "| Mode | Retrieval Precision | Retrieval Recall | Context Relevance | Provenance Hit@K | "
        "Faithfulness | Answer Correctness | Citation Correctness | Hallucination-Free | "
        "Mean Latency (ms) | P95 Latency (ms) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in summaries:
        lines.append(
            f"| `{row.mode}` | {row.retrieval_precision_mean:.4f} | "
            f"{row.retrieval_recall_mean:.4f} | {row.context_relevance_mean:.4f} | "
            f"{row.provenance_hit_rate:.4f} | "
            f"{_fmt_metric(row.faithfulness_mean)} | "
            f"{_fmt_metric(row.answer_correctness_mean)} | "
            f"{_fmt_metric(row.citation_correctness_mean)} | "
            f"{_fmt_metric(row.hallucination_free_rate)} | "
            f"{row.latency_mean_ms:.2f} | {row.latency_p95_ms:.2f} |"
        )

    hybrid_rerank = next((r for r in summaries if r.mode == "hybrid_reranker"), None)
    lines.extend(
        [
            "",
            "## Hallucination-Check & Confidence Gate Notes",
            "",
            "- **Pre-Generation Confidence Gate (`hybrid_reranker`)**: Evaluated across "
            f"{summaries[0].out_of_scope_questions} out-of-scope questions. Measured abstention "
            "accuracy (correctly flagging `insufficient_information=True`): "
            f"`{_fmt_metric(hybrid_rerank.abstention_gate_accuracy if hybrid_rerank else None)}`.",
        ]
    )

    if not llm_available:
        lines.extend(
            [
                "",
                "## Uncomputed Generation Metrics",
                "",
                "`faithfulness`, `answer_correctness`, `citation_correctness` (LLM-emitted), and "
                "post-generation `hallucination_free_rate` could **not** be computed during this "
                "run because neither `GEMINI_API_KEY` nor `OPENAI_API_KEY` is configured in "
                "`.env`. Per project rules, no synthetic/mocked LLM outputs are included in this "
                "report. Re-run `python -m evaluation.run_eval` with a configured key in `.env` "
                "to populate those columns.",
            ]
        )

    report_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    summary_rows, _ = run_evaluation()
    for s in summary_rows:
        print(
            f"{s.mode}: P={s.retrieval_precision_mean:.4f}, R={s.retrieval_recall_mean:.4f}, "
            f"CtxRel={s.context_relevance_mean:.4f}, Hit={s.provenance_hit_rate:.4f}, "
            f"Lat={s.latency_mean_ms:.2f}ms"
        )

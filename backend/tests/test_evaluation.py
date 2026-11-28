"""Tests for the evaluation dataset, metrics, hallucination check, and harness outputs."""

import csv
from pathlib import Path

from app.core.config import Settings
from app.rag.generator import INSUFFICIENT_INFO_ANSWER, CitationRecord, GeneratedAnswer
from evaluation.corpus import build_synthetic_corpus
from evaluation.metrics import QuestionSample, evaluate_generated_answer
from evaluation.run_eval import load_dataset, run_evaluation
from tests.conftest import (
    DeterministicTestEmbedder,
    DeterministicTestReranker,
    FakeLLMClient,
)


def test_dataset_has_at_least_30_questions_and_valid_corpus() -> None:
    corpus = build_synthetic_corpus()
    docs_by_name = {spec.filename: len(spec.pages) for spec, _ in corpus}
    assert len(corpus) == 4

    dataset = load_dataset()
    assert len(dataset) >= 30
    answerable = [q for q in dataset if q.answerable]
    out_of_scope = [q for q in dataset if not q.answerable]
    assert len(answerable) >= 25
    assert len(out_of_scope) >= 2

    for q in answerable:
        assert q.expected_source_doc in docs_by_name
        assert q.expected_source_pages
        max_page = docs_by_name[q.expected_source_doc]
        assert all(1 <= p <= max_page for p in q.expected_source_pages)


def test_hallucination_check_flags_ungrounded_numbers_and_missed_abstention() -> None:
    embedder = DeterministicTestEmbedder()
    from app.rag.retriever import RetrievedChunk

    chunk = RetrievedChunk(
        chunk_id="c1",
        document_id="d1",
        owner_id="u1",
        page_start=2,
        page_end=2,
        section_heading="2. FEES",
        clause_number="2.1",
        chunk_index=0,
        char_start=0,
        char_end=80,
        content="Customer shall pay an annual fee of USD 48,000 net 30 days.",
        dense_score=0.9,
        bm25_score=1.0,
        rrf_score=0.03,
        rerank_score=0.95,
        confidence_score=0.95,
    )
    sample = QuestionSample(
        id="Q_TEST",
        category="numerical",
        question="What is the annual fee?",
        expected_answer="USD 48,000",
        expected_source_doc="synthetic_saas_msa.pdf",
        expected_source_pages=[2],
        expected_keywords=["48,000"],
        answerable=True,
    )
    citation = CitationRecord(
        chunk_id="c1",
        document_id="d1",
        document_name="synthetic_saas_msa.pdf",
        page_start=2,
        page_end=2,
        section_heading="2. FEES",
        clause_number="2.1",
        excerpt=chunk.content,
        confidence_score=0.95,
        injection_flagged=False,
    )

    grounded = GeneratedAnswer(
        direct_answer="The annual fee is USD 48,000.",
        explanation="Section 2.1 specifies USD 48,000.",
        relevant_clause_text="Customer shall pay an annual fee of USD 48,000",
        clause_verified=True,
        clause_verification_note=None,
        insufficient_information=False,
        confidence_score=0.95,
        injection_flagged=False,
        citations=[citation],
        model_name="test-llm",
    )
    res_ok = evaluate_generated_answer(
        answer=grounded, chunks=[chunk], sample=sample, embedder=embedder
    )
    assert res_ok["hallucination_free"] == 1.0
    assert res_ok["citation_correctness"] == 1.0
    assert res_ok["faithfulness"] == 1.0

    # Hallucinated figure 999,000 fails hallucination check
    hallucinated = GeneratedAnswer(
        direct_answer="The annual fee is USD 999,000.",
        explanation="Section 2.1 specifies USD 999,000.",
        relevant_clause_text="invented quote not in document",
        clause_verified=False,
        clause_verification_note="mismatch",
        insufficient_information=False,
        confidence_score=0.95,
        injection_flagged=False,
        citations=[citation],
        model_name="test-llm",
    )
    res_bad = evaluate_generated_answer(
        answer=hallucinated, chunks=[chunk], sample=sample, embedder=embedder
    )
    assert res_bad["hallucination_free"] == 0.0
    assert res_bad["faithfulness"] == 0.0

    # Out-of-scope abstention check
    oos_sample = QuestionSample(
        id="Q_OOS",
        category="out_of_scope",
        question="What cryptocurrency wallet is used?",
        expected_answer=INSUFFICIENT_INFO_ANSWER,
        expected_source_doc=None,
        expected_source_pages=[],
        expected_keywords=[],
        answerable=False,
    )
    abstained = GeneratedAnswer(
        direct_answer=INSUFFICIENT_INFO_ANSWER,
        explanation="No evidence found.",
        relevant_clause_text="",
        clause_verified=True,
        clause_verification_note=None,
        insufficient_information=True,
        confidence_score=0.05,
        injection_flagged=False,
        citations=[],
        model_name="confidence-gate",
    )
    assert (
        evaluate_generated_answer(
            answer=abstained, chunks=[], sample=oos_sample, embedder=embedder
        )["hallucination_free"]
        == 1.0
    )


def test_eval_harness_compares_four_modes_and_marks_unconfigured_llm_na(tmp_path: Path) -> None:
    unconfigured_llm = FakeLLMClient(configured=False)
    settings = Settings(app_env="test", chunk_max_chars=450, chunk_overlap_chars=60)

    summaries, details = run_evaluation(
        output_dir=tmp_path,
        base_settings=settings,
        embedder=DeterministicTestEmbedder(),
        reranker=DeterministicTestReranker(),
        llm_client=unconfigured_llm,
    )

    assert [s.mode for s in summaries] == [
        "dense_only",
        "bm25_only",
        "hybrid",
        "hybrid_reranker",
    ]
    assert len(details) == 4 * len(load_dataset())
    assert all(s.faithfulness_mean is None for s in summaries)

    report_text = (tmp_path / "eval_report.md").read_text(encoding="utf-8")
    assert "N/A" in report_text
    assert "Uncomputed Generation Metrics" in report_text

    with (tmp_path / "eval_summary.csv").open("r", encoding="utf-8") as fp:
        csv_rows = list(csv.DictReader(fp))
    assert len(csv_rows) == 4
    assert all(row["faithfulness"] == "NA" for row in csv_rows)

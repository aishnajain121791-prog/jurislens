"""Tests for map-reduce summarization, caching, PDF/DOCX export, and clause verification."""

import io

import docx
import pymupdf
from sqlalchemy import asc, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import DocumentChunk
from app.rag.summarizer import summarize_chunks_map_reduce
from tests.conftest import CSRFTestClient as TestClient
from tests.conftest import FakeLLMClient

STRONG_PASSWORD = "LegalResearch!2026"


def _make_contract_pdf() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text(
        (50, 50),
        "MASTER SERVICES AGREEMENT\n"
        "1. PARTIES AND EFFECTIVE DATE\n"
        "This Agreement is entered into on January 15, 2026 between Acme Corp and Beta LLC.\n"
        "2. PAYMENT AND PENALTIES\n"
        "Customer shall pay USD 10,000 within 30 days. Late payments incur 1.5% monthly penalty.\n",
    )
    p2 = doc.new_page()
    p2.insert_text(
        (50, 50),
        "3. CONFIDENTIALITY AND IP\n"
        "Both parties shall keep Confidential Information secret for 5 years.\n"
        "4. TERMINATION AND GOVERNING LAW\n"
        "Either party may terminate on 30 days notice. Governed by Delaware law.\n",
    )
    raw = doc.tobytes()
    doc.close()
    return raw


def _auth_and_upload(app_instance, email: str, filename: str) -> tuple[TestClient, str]:
    client = TestClient(app_instance, base_url="https://testserver")
    assert (
        client.post(
            "/api/auth/register",
            json={"email": email, "full_name": email.split("@")[0], "password": STRONG_PASSWORD},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": email, "password": STRONG_PASSWORD},
        ).status_code
        == 200
    )
    up = client.post(
        "/api/documents/upload",
        files={"file": (filename, _make_contract_pdf(), "application/pdf")},
    )
    assert up.status_code == 201
    return client, up.json()["id"]


def _valid_summary_payload(overview: str = "Standard B2B MSA between Acme and Beta.") -> dict:
    return {
        "overview": overview,
        "section_summaries": [
            {
                "section_heading": "1. PARTIES AND EFFECTIVE DATE",
                "summary": "Identifies Acme Corp and Beta LLC effective Jan 15, 2026.",
                "page_start": 1,
                "page_end": 1,
            }
        ],
        "key_obligations": ["Pay USD 10,000 within 30 days", "Protect confidential info"],
        "important_dates": ["Effective Date: January 15, 2026"],
        "parties": ["Acme Corp", "Beta LLC"],
        "termination": "Either party may terminate on 30 days written notice.",
        "payment": "USD 10,000 due within 30 days.",
        "penalties": "1.5% monthly late fee.",
        "confidentiality": "5-year confidentiality obligation.",
    }


def test_summarize_caching_export_and_ownership(
    app_instance,
    test_llm: FakeLLMClient,
) -> None:
    """Summarize caches in DB, exports valid PDF/DOCX, and enforces owner_id."""
    client_a, doc_id = _auth_and_upload(app_instance, "sum_a@example.com", "MSA.pdf")
    client_b, _ = _auth_and_upload(app_instance, "sum_b@example.com", "Other.pdf")

    with client_a, client_b:
        test_llm.json_responses = [_valid_summary_payload()]
        res1 = client_a.post(
            f"/api/documents/{doc_id}/summarize",
            json={"length": "executive"},
        )
        assert res1.status_code == 200
        body1 = res1.json()
        assert body1["cached"] is False
        assert body1["length"] == "executive"
        assert body1["data"]["parties"] == ["Acme Corp", "Beta LLC"]
        assert len(test_llm.captured_prompts) == 1

        # Second call returns cached DB summary without calling LLM
        res2 = client_a.post(
            f"/api/documents/{doc_id}/summarize",
            json={"length": "executive"},
        )
        assert res2.status_code == 200
        assert res2.json()["cached"] is True
        assert len(test_llm.captured_prompts) == 1

        # Export PDF & DOCX
        pdf_res = client_a.get(
            f"/api/documents/{doc_id}/summarize/export",
            params={"length": "executive", "format": "pdf"},
        )
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF-")

        docx_res = client_a.get(
            f"/api/documents/{doc_id}/summarize/export",
            params={"length": "executive", "format": "docx"},
        )
        assert docx_res.status_code == 200
        parsed_docx = docx.Document(io.BytesIO(docx_res.content))
        assert any("Legal Summary" in p.text for p in parsed_docx.paragraphs)

        # User B gets 404 on summarize and export
        assert (
            client_b.post(
                f"/api/documents/{doc_id}/summarize",
                json={"length": "short"},
            ).status_code
            == 404
        )
        assert (
            client_b.get(
                f"/api/documents/{doc_id}/summarize/export",
                params={"length": "executive", "format": "pdf"},
            ).status_code
            == 404
        )


def test_map_reduce_summarizer_handles_long_multibatch_documents(
    app_instance,
    db_session_factory: sessionmaker[Session],
    test_llm: FakeLLMClient,
) -> None:
    """When chunks exceed max_batch_chars, map-reduce runs map steps then reduce."""
    client, doc_id = _auth_and_upload(app_instance, "mr@example.com", "Long_MSA.pdf")
    with client, db_session_factory() as db:
        chunks = list(
            db.scalars(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == doc_id)
                .order_by(asc(DocumentChunk.chunk_index))
            ).all()
        )
        assert len(chunks) >= 2

        # Force 2+ map batches using small max_batch_chars
        test_llm.json_responses = [
            _valid_summary_payload("Batch 1"),
            _valid_summary_payload("Batch 2"),
            _valid_summary_payload("Final reduced executive summary."),
        ]
        result = summarize_chunks_map_reduce(
            chunks=chunks,
            length="detailed",
            llm_client=test_llm,
            max_batch_chars=220,
        )
        assert result.overview == "Final reduced executive summary."
        assert len(test_llm.captured_prompts) >= 3


def test_summarize_rejects_invalid_llm_schema(
    app_instance,
    test_llm: FakeLLMClient,
) -> None:
    """Invalid JSON shape from LLM fails Pydantic validation cleanly with 502."""
    client, doc_id = _auth_and_upload(app_instance, "badschema@example.com", "Bad.pdf")
    with client:
        test_llm.json_responses = [{"overview": ""}]
        res = client.post(
            f"/api/documents/{doc_id}/summarize",
            json={"length": "short"},
        )
        assert res.status_code == 502


def test_extract_clauses_schema_and_quote_verification(
    app_instance,
    db_session_factory: sessionmaker[Session],
    test_llm: FakeLLMClient,
) -> None:
    """Validates clause schema, verifies quotes against chunks, and flags/rejects unverifiable."""
    client, doc_id = _auth_and_upload(app_instance, "clauses@example.com", "Contract.pdf")
    with client:
        with db_session_factory() as db:
            chunks = list(
                db.scalars(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == doc_id)
                    .order_by(asc(DocumentChunk.chunk_index))
                ).all()
            )
            first_chunk_id = chunks[0].id
            last_chunk_id = chunks[-1].id

        test_llm.json_responses = [
            {
                "clauses": [
                    {
                        "clause_type": "payment",
                        "title": "Payment Schedule",
                        "summary": "USD 10,000 payable within 30 days.",
                        "source_quote": "Customer shall pay USD 10,000 within 30 days.",
                        "chunk_id": first_chunk_id,
                        "confidence": 0.94,
                    },
                    {
                        "clause_type": "governing_law",
                        "title": "Governing Law",
                        "summary": "Delaware law governs.",
                        "source_quote": "Fabricated quote not present anywhere in document.",
                        "chunk_id": last_chunk_id,
                        "confidence": 0.80,
                    },
                ]
            }
        ]

        res = client.post(f"/api/documents/{doc_id}/extract-clauses")
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == 2
        assert body["verified_count"] == 1
        assert body["unverified_count"] == 1

        verified_clause = next(c for c in body["clauses"] if c["clause_type"] == "payment")
        assert verified_clause["is_verified"] is True
        assert verified_clause["chunk_id"] == first_chunk_id
        assert verified_clause["page_number"] >= 1

        flagged_clause = next(c for c in body["clauses"] if c["clause_type"] == "governing_law")
        assert flagged_clause["is_verified"] is False
        assert "not found verbatim" in flagged_clause["verification_note"].lower()

        # reject_unverified=True drops unverifiable clauses
        test_llm.json_responses = [
            {
                "clauses": [
                    {
                        "clause_type": "payment",
                        "title": "Payment Schedule",
                        "summary": "USD 10,000 payable within 30 days.",
                        "source_quote": "Customer shall pay USD 10,000 within 30 days.",
                        "chunk_id": first_chunk_id,
                        "confidence": 0.94,
                    },
                    {
                        "clause_type": "indemnity",
                        "title": "Fake Indemnity",
                        "summary": "Hallucinated indemnity.",
                        "source_quote": "Does not exist in contract.",
                        "chunk_id": last_chunk_id,
                        "confidence": 0.5,
                    },
                ]
            }
        ]
        strict_res = client.post(
            f"/api/documents/{doc_id}/extract-clauses",
            json={"force_refresh": True, "reject_unverified": True},
        )
        assert strict_res.status_code == 200
        assert strict_res.json()["total"] == 1
        assert strict_res.json()["unverified_count"] == 0

        # Invalid clause_type fails Pydantic schema validation
        test_llm.json_responses = [
            {
                "clauses": [
                    {
                        "clause_type": "invalid_category",
                        "title": "Bad",
                        "summary": "Bad",
                        "source_quote": "Customer shall pay USD 10,000 within 30 days.",
                        "chunk_id": first_chunk_id,
                    }
                ]
            }
        ]
        bad_schema = client.post(
            f"/api/documents/{doc_id}/extract-clauses",
            json={"force_refresh": True},
        )
        assert bad_schema.status_code == 502

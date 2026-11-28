"""End-to-end lifecycle test spanning registration, upload, RAG workflows, and cleanup."""

from pathlib import Path

import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models import DocumentChunk
from app.rag.llm import StructuredAnswerPayload
from tests.conftest import CSRFTestClient, FakeLLMClient

STRONG_PASSWORD = "LegalE2E!Password2026"


def _make_contract_pdf(body: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), body)
    raw = doc.tobytes()
    doc.close()
    return raw


def test_full_end_to_end_legal_intelligence_lifecycle(
    app_instance,
    db_session_factory: sessionmaker[Session],
    test_settings: Settings,
    test_llm: FakeLLMClient,
) -> None:
    client = CSRFTestClient(app_instance, base_url="https://testserver")

    # 1. Register & Login
    assert (
        client.post(
            "/api/auth/register",
            json={
                "email": "e2e-counsel@example.com",
                "full_name": "E2E Counsel",
                "password": STRONG_PASSWORD,
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "e2e-counsel@example.com", "password": STRONG_PASSWORD},
        ).status_code
        == 200
    )

    # 2. Upload v1 & v2 contracts + verify background processing completed
    v1_text = (
        "1. PARTIES AND PAYMENT\n"
        "Acme Corp pays Vendor USD 12,000 within 30 days under Delaware law.\n"
        "2. INDEMNITY AND LIABILITY\n"
        "Vendor provides unlimited indemnity for all customer losses.\n"
    )
    v2_text = (
        "1. PARTIES AND PAYMENT\n"
        "Acme Corp pays Vendor USD 18,000 within 15 days under Delaware law.\n"
        "2. INDEMNITY AND LIABILITY\n"
        "Vendor aggregate liability is capped at twelve months of fees.\n"
    )

    up1 = client.post(
        "/api/documents/upload",
        files={"file": ("e2e_v1.pdf", _make_contract_pdf(v1_text), "application/pdf")},
    )
    assert up1.status_code == 201
    doc1_id = up1.json()["id"]

    up2 = client.post(
        "/api/documents/upload",
        files={"file": ("e2e_v2.pdf", _make_contract_pdf(v2_text), "application/pdf")},
    )
    assert up2.status_code == 201
    doc2_id = up2.json()["id"]

    status1 = client.get(f"/api/documents/{doc1_id}/status").json()
    assert status1["document_status"] == "completed"
    assert status1["chunk_count"] >= 1

    with db_session_factory() as db:
        chunks = list(
            db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc1_id)).all()
        )
        assert len(chunks) >= 1
        chunk_id = chunks[0].id

    # 3. Chat with grounded citation & clause verification
    test_llm.next_payload = StructuredAnswerPayload(
        direct_answer="Acme Corp pays USD 12,000 within 30 days.",
        explanation="Section 1 sets payment at USD 12,000 net 30 days under Delaware law.",
        relevant_clause_text="Acme Corp pays Vendor USD 12,000 within 30 days under Delaware law.",
    )
    chat_res = client.post(
        "/api/chat",
        json={
            "message": "What is the payment amount and governing law in e2e_v1?",
            "document_ids": [doc1_id],
        },
    )
    assert chat_res.status_code == 200
    assert "e2e_v1.pdf" in chat_res.text
    assert '"clause_verified": true' in chat_res.text.lower()

    # 4. Summarize & export PDF/DOCX
    test_llm.json_responses.append(
        {
            "overview": "Agreement obligates Acme Corp to pay USD 12,000 net 30 days.",
            "section_summaries": [
                {
                    "section_heading": "1. PARTIES AND PAYMENT",
                    "summary": "Payment of USD 12,000 within 30 days.",
                    "page_start": 1,
                    "page_end": 1,
                }
            ],
            "key_obligations": ["Pay USD 12,000 within 30 days"],
            "important_dates": ["Net 30 days"],
            "parties": ["Acme Corp", "Vendor"],
            "termination": "Not specified.",
            "payment": "USD 12,000 within 30 days.",
            "penalties": "Not specified.",
            "confidentiality": "Not specified.",
        }
    )
    sum_res = client.post(
        f"/api/documents/{doc1_id}/summarize",
        json={"length": "executive", "force_refresh": False},
    )
    assert sum_res.status_code == 200
    assert "USD 12,000" in sum_res.json()["data"]["overview"]

    exp_res = client.get(
        f"/api/documents/{doc1_id}/summarize/export",
        params={"length": "executive", "format": "pdf"},
    )
    assert exp_res.status_code == 200
    assert exp_res.content.startswith(b"%PDF-")

    # 5. Extract clauses with verbatim quote check
    test_llm.json_responses.append(
        {
            "clauses": [
                {
                    "clause_type": "payment",
                    "title": "Payment Terms",
                    "summary": "USD 12,000 due within 30 days.",
                    "source_quote": (
                        "Acme Corp pays Vendor USD 12,000 within 30 days under Delaware law."
                    ),
                    "chunk_id": chunk_id,
                }
            ]
        }
    )
    clause_res = client.post(
        f"/api/documents/{doc1_id}/extract-clauses",
        json={"force_refresh": False},
    )
    assert clause_res.status_code == 200
    assert clause_res.json()["verified_count"] == 1

    # 6. Risk analysis
    test_llm.json_responses.append(
        {
            "risks": [
                {
                    "clause_name": "Unlimited Indemnity",
                    "category": "broad_indemnity",
                    "risk_level": "high",
                    "explanation": "Indemnity appears uncapped and increases financial exposure.",
                    "source_text": "Vendor provides unlimited indemnity for all customer losses.",
                    "chunk_id": chunk_id,
                    "suggested_questions_for_lawyer": ["Can we add an annual fee cap?"],
                }
            ]
        }
    )
    risk_res = client.post(
        f"/api/documents/{doc1_id}/analyze-risks",
        json={"force_refresh": False},
    )
    assert risk_res.status_code == 200
    assert risk_res.json()["high_count"] == 1

    # 7. Compare documents
    test_llm.json_responses.append(
        {
            "overall_summary": "v2 increases fee to USD 18,000 and caps Vendor liability.",
            "interpretations": [],
        }
    )
    cmp_res = client.post(
        "/api/documents/compare",
        json={"base_document_id": doc1_id, "target_document_id": doc2_id},
    )
    assert cmp_res.status_code == 200
    assert len(cmp_res.json()["items"]) >= 1

    # 8. Hybrid Search
    search_res = client.post(
        "/api/search",
        json={"query": "unlimited indemnity Delaware", "mode": "hybrid", "top_k": 5},
    )
    assert search_res.status_code == 200
    assert search_res.json()["total"] >= 1

    # 9. Delete documents and confirm full storage/index/DB removal
    storage_dir = Path(test_settings.upload_dir)
    assert any(storage_dir.rglob("*.enc"))

    assert client.delete(f"/api/documents/{doc1_id}").status_code == 200
    assert client.delete(f"/api/documents/{doc2_id}").status_code == 200
    assert client.get(f"/api/documents/{doc1_id}").status_code == 404
    assert not any(storage_dir.rglob("*.enc"))

    post_del_search = client.post(
        "/api/search",
        json={"query": "unlimited indemnity Delaware", "mode": "hybrid"},
    )
    assert post_del_search.status_code == 200
    assert post_del_search.json()["total"] == 0

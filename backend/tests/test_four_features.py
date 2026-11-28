"""Tests for Risk Analysis, Document Comparison, Hybrid Search, and AI Assistant."""

import pymupdf

from app.schemas.features import RISK_DISCLAIMER
from tests.conftest import CSRFTestClient as TestClient
from tests.conftest import FakeLLMClient

STRONG_PASSWORD = "LegalResearch!2026"


def _make_pdf(text_pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in text_pages:
        page = doc.new_page()
        page.insert_text((50, 50), text)
    raw = doc.tobytes()
    doc.close()
    return raw


def _register_and_login(app_instance, email: str) -> TestClient:
    client = TestClient(app_instance, base_url="https://testserver")
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": email.split("@")[0], "password": STRONG_PASSWORD},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": STRONG_PASSWORD},
    )
    assert login.status_code == 200
    return client


def _upload_pdf(client: TestClient, filename: str, pages: list[str]) -> str:
    res = client.post(
        "/api/documents/upload",
        files={"file": (filename, _make_pdf(pages), "application/pdf")},
    )
    assert res.status_code == 201
    return res.json()["id"]


def test_risk_analysis_disclaimer_safety_and_caching(
    app_instance,
    test_llm: FakeLLMClient,
) -> None:
    client = _register_and_login(app_instance, "risk-owner@example.com")
    doc_id = _upload_pdf(
        client,
        "vendor-msa.pdf",
        [
            "1. INDEMNITY AND LIABILITY\n"
            "Vendor shall indemnify Customer for all unlimited losses without cap.\n"
            "2. RENEWAL AND TERMINATION\n"
            "This Agreement automatically renews annually unless cancelled 90 days prior.\n"
        ],
    )

    test_llm.json_responses.append(
        {
            "risks": [
                {
                    "clause_name": "Unlimited Indemnity Clause",
                    "category": "broad_indemnity",
                    "risk_level": "high",
                    "explanation": (
                        "This indemnity provision is illegal if enforced broadly and exposes "
                        "the vendor to uncapped third-party claims."
                    ),
                    "source_text": (
                        "Vendor shall indemnify Customer for all unlimited losses without cap."
                    ),
                    "chunk_id": None,
                    "suggested_questions_for_lawyer": [
                        "Can we cap indemnity at 12 months of fees?"
                    ],
                },
                {
                    "clause_name": "Automatic Annual Renewal",
                    "category": "unfavorable_renewal",
                    "risk_level": "medium",
                    "explanation": "Auto-renewal requires 90 days advance notice.",
                    "source_text": (
                        "This Agreement automatically renews annually "
                        "unless cancelled 90 days prior."
                    ),
                    "chunk_id": None,
                    "suggested_questions_for_lawyer": [
                        "Can we shorten the non-renewal notice period to 30 days?"
                    ],
                },
                {
                    "clause_name": "Confidentiality Protection Gap",
                    "category": "missing_confidentiality",
                    "risk_level": "low",
                    "explanation": (
                        "No mutual confidentiality clause was found in the reviewed text."
                    ),
                    "source_text": "Not present in document.",
                    "chunk_id": None,
                    "suggested_questions_for_lawyer": [
                        "Should a mutual NDA schedule be appended?"
                    ],
                },
            ]
        }
    )

    first = client.post(
        f"/api/documents/{doc_id}/analyze-risks",
        json={"force_refresh": False},
    )
    assert first.status_code == 200
    body = first.json()
    assert body["disclaimer"] == RISK_DISCLAIMER
    assert body["cached"] is False
    assert body["total"] == 3
    assert body["high_count"] == 1
    assert body["medium_count"] == 1
    assert body["low_count"] == 1

    indemnity_item = body["risks"][0]
    assert indemnity_item["category"] == "broad_indemnity"
    assert indemnity_item["is_verified"] is True
    assert indemnity_item["page"] == 1
    assert "illegal" not in indemnity_item["explanation"].lower()
    assert "unlawful" not in indemnity_item["explanation"].lower()
    assert "invalid" not in indemnity_item["explanation"].lower()
    assert len(indemnity_item["suggested_questions_for_lawyer"]) == 1

    calls_after_first = len(test_llm.captured_prompts)
    cached_post = client.post(
        f"/api/documents/{doc_id}/analyze-risks",
        json={"force_refresh": False},
    )
    assert cached_post.status_code == 200
    assert cached_post.json()["cached"] is True
    assert len(test_llm.captured_prompts) == calls_after_first

    cached_get = client.get(f"/api/documents/{doc_id}/risks")
    assert cached_get.status_code == 200
    assert cached_get.json()["total"] == 3


def test_compare_documents_separates_difflib_and_ai_interpretation(
    app_instance,
    test_llm: FakeLLMClient,
) -> None:
    client = _register_and_login(app_instance, "compare-owner@example.com")
    base_id = _upload_pdf(
        client,
        "contract-v1.pdf",
        [
            "1. PAYMENT TERMS\n"
            "Client shall pay USD 10,000 within 30 days of invoice receipt.\n"
            "2. CONFIDENTIALITY\n"
            "Confidential information remains protected for 3 years.\n"
        ],
    )
    target_id = _upload_pdf(
        client,
        "contract-v2.pdf",
        [
            "1. PAYMENT TERMS\n"
            "Client shall pay USD 15,000 within 15 days of invoice receipt.\n"
            "2. CONFIDENTIALITY\n"
            "Confidential information remains protected for 5 years.\n"
        ],
    )

    same_err = client.post(
        "/api/documents/compare",
        json={"base_document_id": base_id, "target_document_id": base_id},
    )
    assert same_err.status_code == 400

    test_llm.json_responses.append(
        {
            "overall_summary": (
                "Target version increases fee to USD 15,000 and tightens payment window."
            ),
            "interpretations": [],
        }
    )

    res = client.post(
        "/api/documents/compare",
        json={
            "base_document_id": base_id,
            "target_document_id": target_id,
            "force_refresh": False,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["base_document_id"] == base_id
    assert data["target_document_id"] == target_id
    assert "Target version increases fee" in data["overall_summary"]
    assert len(data["items"]) >= 1

    all_tags = {line["tag"] for item in data["items"] for line in item["text_diff_lines"]}
    assert "delete" in all_tags or "insert" in all_tags
    for item in data["items"]:
        assert "ai_interpretation" in item
        assert isinstance(item["text_diff_lines"], list)

    calls_before_cache = len(test_llm.captured_prompts)
    cached_res = client.post(
        "/api/documents/compare",
        json={
            "base_document_id": base_id,
            "target_document_id": target_id,
            "force_refresh": False,
        },
    )
    assert cached_res.status_code == 200
    assert len(test_llm.captured_prompts) == calls_before_cache


def test_search_modes_and_assistant_workflows(
    app_instance,
    test_llm: FakeLLMClient,
) -> None:
    client = _register_and_login(app_instance, "search-assistant@example.com")
    doc_id = _upload_pdf(
        client,
        "saas-agreement.pdf",
        [
            "1. SERVICE FEES\n"
            "Subscriber pays an annual subscription fee of USD 24,000 due within 30 days.\n"
            "2. DISPUTE RESOLUTION\n"
            "All disputes shall be resolved by binding arbitration in New York.\n"
        ],
    )

    for mode in ("semantic", "keyword", "hybrid"):
        search_res = client.post(
            "/api/search",
            json={
                "query": "arbitration New York subscription fee",
                "mode": mode,
                "document_ids": [doc_id],
                "file_type": "pdf",
                "top_k": 5,
            },
        )
        assert search_res.status_code == 200
        s_body = search_res.json()
        assert s_body["mode"] == mode
        assert s_body["total"] >= 1
        top_hit = s_body["results"][0]
        assert top_hit["document_id"] == doc_id
        assert top_hit["citation"]["document_name"] == "saas-agreement.pdf"
        assert top_hit["citation"]["page_start"] == 1
        assert 0.0 <= top_hit["relevance_score"] <= 1.0

    # Empty section filter returns zero results cleanly
    filtered_empty = client.post(
        "/api/search",
        json={
            "query": "arbitration",
            "mode": "keyword",
            "section_heading": "NonexistentSectionTitleXYZ",
        },
    )
    assert filtered_empty.status_code == 200
    assert filtered_empty.json()["total"] == 0

    test_llm.json_responses.append(
        {
            "title": "Obligations Checklist",
            "summary": "Key commercial and dispute obligations grounded in saas-agreement.pdf.",
            "items": [
                "Pay USD 24,000 annual subscription fee within 30 days.",
                "Resolve disputes through binding arbitration in New York.",
            ],
        }
    )

    asst_res = client.post(
        "/api/assistant/run",
        json={
            "action": "obligations_checklist",
            "document_ids": [doc_id],
            "prompt": "annual subscription fee and dispute arbitration",
        },
    )
    assert asst_res.status_code == 200
    a_body = asst_res.json()
    assert a_body["insufficient_information"] is False
    assert a_body["title"] == "Obligations Checklist"
    assert len(a_body["items"]) == 2
    assert len(a_body["citations"]) >= 1
    assert a_body["citations"][0]["document_name"] == "saas-agreement.pdf"
    assert "not legal advice" in a_body["disclaimer"].lower()


def test_cross_user_access_blocked_on_all_four_features(
    app_instance,
    test_llm: FakeLLMClient,
) -> None:
    user_a = _register_and_login(app_instance, "owner-a@example.com")
    doc_a = _upload_pdf(
        user_a,
        "secret-alpha.pdf",
        [
            "1. SECRET COVENANT\n"
            "Project Hyperion requires exclusive cobalt alloy delivery under Penalty Code 9981.\n"
        ],
    )

    user_b = _register_and_login(app_instance, "attacker-b@example.com")
    doc_b = _upload_pdf(
        user_b,
        "other-beta.pdf",
        [
            "1. GENERAL TERMS\n"
            "Standard consulting services billed monthly.\n"
        ],
    )

    # 1. Cross-user Risk Analysis (POST & GET -> 404)
    assert (
        user_b.post(
            f"/api/documents/{doc_a}/analyze-risks",
            json={"force_refresh": False},
        ).status_code
        == 404
    )
    assert user_b.get(f"/api/documents/{doc_a}/risks").status_code == 404

    # 2. Cross-user Comparison (doc_a as base or target -> 404)
    assert (
        user_b.post(
            "/api/documents/compare",
            json={"base_document_id": doc_a, "target_document_id": doc_b},
        ).status_code
        == 404
    )
    assert (
        user_b.post(
            "/api/documents/compare",
            json={"base_document_id": doc_b, "target_document_id": doc_a},
        ).status_code
        == 404
    )

    # 3. Cross-user Search (explicit doc_a -> 404; global search -> 0 leakage of doc_a)
    assert (
        user_b.post(
            "/api/search",
            json={"query": "Hyperion", "document_ids": [doc_a]},
        ).status_code
        == 404
    )
    global_search = user_b.post(
        "/api/search",
        json={"query": "Hyperion cobalt 9981", "mode": "hybrid", "top_k": 10},
    )
    assert global_search.status_code == 200
    hit_doc_ids = {item["document_id"] for item in global_search.json()["results"]}
    assert doc_a not in hit_doc_ids

    # 4. Cross-user AI Assistant (explicit doc_a -> 404; global prompt never returns doc_a)
    assert (
        user_b.post(
            "/api/assistant/run",
            json={"action": "explain_clause", "document_ids": [doc_a], "prompt": "Hyperion"},
        ).status_code
        == 404
    )
    test_llm.json_responses.append(
        {
            "title": "General Terms",
            "summary": "Grounded only in attacker-b documents.",
            "items": ["Monthly billing"],
        }
    )
    asst_global = user_b.post(
        "/api/assistant/run",
        json={
            "action": "explain_clause",
            "prompt": "Hyperion cobalt exclusive 9981",
        },
    )
    assert asst_global.status_code == 200
    asst_body = asst_global.json()
    assert all(c["document_id"] != doc_a for c in asst_body["citations"])

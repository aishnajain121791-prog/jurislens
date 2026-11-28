"""Security tests for auth bypass, IDOR across all resources, vector isolation, and CSRF."""

from datetime import timedelta

import pymupdf
import pyotp
from fastapi.testclient import TestClient as RawTestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models import User, UserSession
from app.models.base import utc_now
from app.rag.bm25_index import search_bm25
from app.rag.retriever import retrieve_relevant_chunks
from app.rag.vector_store import search_vectors
from tests.conftest import (
    CSRFTestClient,
    DeterministicTestEmbedder,
    DeterministicTestReranker,
    FakeLLMClient,
)

STRONG_PASSWORD = "LegalSecurity!2026"


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), text)
    raw = doc.tobytes()
    doc.close()
    return raw


def _register_and_login(app_instance, email: str, *, use_csrf_wrapper: bool = True):
    cls = CSRFTestClient if use_csrf_wrapper else RawTestClient
    client = cls(app_instance, base_url="https://testserver")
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
    return client


def test_auth_bypass_vectors_rejected(
    app_instance,
    db_session_factory: sessionmaker[Session],
) -> None:
    # Unauthenticated access rejected on protected endpoints
    anon = RawTestClient(app_instance, base_url="https://testserver")
    for method, path in (
        ("GET", "/api/auth/me"),
        ("GET", "/api/dashboard"),
        ("GET", "/api/documents"),
        ("GET", "/api/settings"),
        ("GET", "/api/security/sessions"),
        ("GET", "/api/admin/dashboard"),
        ("POST", "/api/search"),
    ):
        res = anon.request(method, path)
        assert res.status_code == 401

    # Forged session cookie rejected
    anon.cookies.set("jurislens_session", "forged-session-token-value")
    assert anon.get("/api/auth/me").status_code == 401

    # Deactivated account session invalidated immediately
    victim = _register_and_login(app_instance, "deactivated@example.com")
    with db_session_factory() as db:
        db.execute(
            update(User)
            .where(User.email == "deactivated@example.com")
            .values(is_active=False)
        )
        db.commit()
    assert victim.get("/api/auth/me").status_code == 401

    # Expired DB session rejected
    exp_client = _register_and_login(app_instance, "expired-sess@example.com")
    with db_session_factory() as db:
        user_row = db.scalar(select(User).where(User.email == "expired-sess@example.com"))
        assert user_row is not None
        db.execute(
            update(UserSession)
            .where(UserSession.user_id == user_row.id)
            .values(expires_at=utc_now() - timedelta(minutes=5))
        )
        db.commit()
    assert exp_client.get("/api/auth/me").status_code == 401

    # 2FA bypass blocked when enabled
    totp_client = _register_and_login(app_instance, "totp-bypass@example.com")
    setup = totp_client.post("/api/auth/2fa/setup").json()
    code = pyotp.TOTP(setup["secret"]).now()
    assert totp_client.post("/api/auth/2fa/enable", json={"code": code}).status_code == 200
    assert (
        RawTestClient(app_instance, base_url="https://testserver")
        .post(
            "/api/auth/login",
            json={"email": "totp-bypass@example.com", "password": STRONG_PASSWORD},
        )
        .status_code
        == 403
    )

    # Non-admin user blocked from all admin endpoints
    assert totp_client.get("/api/admin/dashboard").status_code == 403
    assert totp_client.get("/api/admin/users").status_code == 403
    assert totp_client.get("/api/admin/audit-logs").status_code == 403
    assert totp_client.get("/api/admin/audit-logs/verify").status_code == 403


def test_idor_blocked_across_every_resource_type(
    app_instance,
    test_llm: FakeLLMClient,
) -> None:
    user_a = _register_and_login(app_instance, "idor-a@example.com")
    user_b = _register_and_login(app_instance, "idor-b@example.com")

    up_a = user_a.post(
        "/api/documents/upload",
        files={
            "file": (
                "alpha-nda.pdf",
                _make_pdf("1. PARTIES\nAlpha Corp NDA clause governing secret formula 7721."),
                "application/pdf",
            )
        },
    )
    assert up_a.status_code == 201
    doc_a = up_a.json()["id"]

    up_b = user_b.post(
        "/api/documents/upload",
        files={"file": ("beta.pdf", _make_pdf("1. GENERAL\nBeta terms."), "application/pdf")},
    )
    assert up_b.status_code == 201
    doc_b = up_b.json()["id"]

    # Create a chat conversation & assistant message for User A
    chat_res = user_a.post(
        "/api/chat",
        json={"message": "What is the secret formula?", "document_ids": [doc_a]},
    )
    assert chat_res.status_code == 200
    convs_a = user_a.get("/api/chat/history").json()
    conv_a_id = convs_a[0]["id"]
    conv_a_detail = user_a.get(f"/api/chat/conversations/{conv_a_id}").json()
    msg_a_id = conv_a_detail["messages"][-1]["id"]

    # Get User A's session ID
    sess_a_id = user_a.get("/api/security/sessions").json()[0]["id"]

    # User B tries IDOR across EVERY resource owned by User A -> must return 404
    assert user_b.get(f"/api/documents/{doc_a}").status_code == 404
    assert user_b.get(f"/api/documents/{doc_a}/status").status_code == 404
    assert user_b.post(f"/api/documents/{doc_a}/reprocess").status_code == 404
    assert (
        user_b.patch(f"/api/documents/{doc_a}", json={"original_filename": "pwn.pdf"}).status_code
        == 404
    )
    assert user_b.get(f"/api/documents/{doc_a}/download").status_code == 404
    assert user_b.delete(f"/api/documents/{doc_a}").status_code == 404
    assert user_b.post(f"/api/documents/{doc_a}/pii/detect").status_code == 404
    assert (
        user_b.post(
            f"/api/documents/{doc_a}/pii/redact",
            json={"redactions": [{"category": "email", "exact_text": "x@y.com"}]},
        ).status_code
        == 404
    )
    assert (
        user_b.post(f"/api/documents/{doc_a}/summarize", json={"length": "short"}).status_code
        == 404
    )
    assert user_b.get(f"/api/documents/{doc_a}/summarize/export").status_code == 404
    assert user_b.post(f"/api/documents/{doc_a}/extract-clauses").status_code == 404
    assert user_b.get(f"/api/documents/{doc_a}/clauses").status_code == 404
    assert user_b.post(f"/api/documents/{doc_a}/analyze-risks").status_code == 404
    assert user_b.get(f"/api/documents/{doc_a}/risks").status_code == 404
    assert (
        user_b.post(
            "/api/documents/compare",
            json={"base_document_id": doc_a, "target_document_id": doc_b},
        ).status_code
        == 404
    )
    assert (
        user_b.post("/api/search", json={"query": "formula", "document_ids": [doc_a]}).status_code
        == 404
    )
    assert (
        user_b.post(
            "/api/assistant/run",
            json={"action": "explain_clause", "document_ids": [doc_a]},
        ).status_code
        == 404
    )
    assert user_b.get(f"/api/chat/conversations/{conv_a_id}").status_code == 404
    assert (
        user_b.patch(f"/api/chat/conversations/{conv_a_id}", json={"title": "Hijacked"}).status_code
        == 404
    )
    assert user_b.delete(f"/api/chat/conversations/{conv_a_id}").status_code == 404
    assert (
        user_b.post(f"/api/chat/conversations/{conv_a_id}/messages/{msg_a_id}/regenerate").status_code
        == 404
    )
    assert (
        user_b.post(f"/api/chat/messages/{msg_a_id}/feedback", json={"feedback": "up"}).status_code
        == 404
    )
    assert user_b.delete(f"/api/security/sessions/{sess_a_id}").status_code == 404

    assert len(test_llm.captured_prompts) >= 0


def test_cross_user_vector_and_bm25_retrieval_isolation(
    app_instance,
    db_session_factory: sessionmaker[Session],
    test_settings: Settings,
    test_embedder: DeterministicTestEmbedder,
    test_reranker: DeterministicTestReranker,
) -> None:
    user_a = _register_and_login(app_instance, "vec-a@example.com")
    user_b = _register_and_login(app_instance, "vec-b@example.com")

    up_a = user_a.post(
        "/api/documents/upload",
        files={
            "file": (
                "vault-a.pdf",
                _make_pdf("Project Obsidian Quantum Key Codeword ZXQ-9091."),
                "application/pdf",
            )
        },
    )
    assert up_a.status_code == 201
    doc_a_id = up_a.json()["id"]

    assert (
        user_b.post(
            "/api/documents/upload",
            files={"file": ("vault-b.pdf", _make_pdf("Standard retail lease."), "application/pdf")},
        ).status_code
        == 201
    )

    with db_session_factory() as db:
        user_b_row = db.scalar(select(User).where(User.email == "vec-b@example.com"))
        assert user_b_row is not None
        user_b_id = user_b_row.id

    q_vec = test_embedder.embed_texts(["Obsidian Quantum ZXQ-9091"])[0]
    from pathlib import Path

    dense_hits = search_vectors(
        vector_store_dir=Path(test_settings.vector_store_dir),
        user_id=user_b_id,
        query_embedding=q_vec,
        top_k=10,
    )
    assert all(h["document_id"] != doc_a_id and h["owner_id"] == user_b_id for h in dense_hits)

    bm25_hits = search_bm25(
        bm25_dir=Path(test_settings.bm25_index_dir),
        user_id=user_b_id,
        query="Obsidian Quantum ZXQ-9091",
        top_k=10,
    )
    assert bm25_hits == []

    ret = retrieve_relevant_chunks(
        query="Obsidian Quantum ZXQ-9091",
        owner_id=user_b_id,
        settings=test_settings,
        embedder=test_embedder,
        reranker=test_reranker,
    )
    assert all(c.document_id != doc_a_id for c in ret.chunks)


def test_csrf_protection_enforced_on_cookie_writes(app_instance) -> None:
    raw = _register_and_login(app_instance, "csrf-victim@example.com", use_csrf_wrapper=False)
    csrf_cookie = raw.cookies.get("jurislens_csrf")
    assert csrf_cookie

    # Missing X-CSRF-Token header -> 403
    no_hdr = raw.post("/api/search", json={"query": "agreement"})
    assert no_hdr.status_code == 403
    assert "CSRF" in no_hdr.json()["detail"]

    # Mismatched X-CSRF-Token -> 403
    bad_hdr = raw.post(
        "/api/search",
        json={"query": "agreement"},
        headers={"X-CSRF-Token": "wrong-token"},
    )
    assert bad_hdr.status_code == 403

    # Untrusted Origin -> 403 even with valid token
    bad_origin = raw.post(
        "/api/search",
        json={"query": "agreement"},
        headers={"X-CSRF-Token": csrf_cookie, "Origin": "https://evil-site.example"},
    )
    assert bad_origin.status_code == 403

    # Untrusted Referer -> 403
    bad_referer = raw.post(
        "/api/search",
        json={"query": "agreement"},
        headers={"X-CSRF-Token": csrf_cookie, "Referer": "https://attacker.example/csrf.html"},
    )
    assert bad_referer.status_code == 403

    # Valid double-submit cookie + header + trusted origin -> 200
    valid = raw.post(
        "/api/search",
        json={"query": "agreement"},
        headers={"X-CSRF-Token": csrf_cookie, "Origin": "http://127.0.0.1:5173"},
    )
    assert valid.status_code == 200

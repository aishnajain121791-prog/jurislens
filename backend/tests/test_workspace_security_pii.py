"""Tests for Dashboard aggregates, Settings, Security Center, Admin, and PII Redaction."""

from datetime import timedelta

import pymupdf
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.deps import get_user_llm_client_dep
from app.models import AuditLog, Conversation, Document, User, UserRole
from app.models.base import utc_now
from app.rag.llm import ProviderLLMClient
from tests.conftest import CSRFTestClient as TestClient

STRONG_PASSWORD = "LegalResearch!2026"


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), text)
    raw = doc.tobytes()
    doc.close()
    return raw


def _register_and_login(app_instance, email: str, full_name: str = "Counsel") -> TestClient:
    client = TestClient(app_instance, base_url="https://testserver")
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": full_name, "password": STRONG_PASSWORD},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": STRONG_PASSWORD},
    )
    assert login.status_code == 200
    return client


def test_dashboard_real_db_aggregates_and_isolation(app_instance) -> None:
    user_a = _register_and_login(app_instance, "dash-a@example.com")
    user_b = _register_and_login(app_instance, "dash-b@example.com")

    up = user_a.post(
        "/api/documents/upload",
        files={
            "file": (
                "service-contract.pdf",
                _make_pdf("1. AGREEMENT\nServices provided by Vendor."),
                "application/pdf",
            )
        },
    )
    assert up.status_code == 201

    dash_a = user_a.get("/api/dashboard")
    assert dash_a.status_code == 200
    body_a = dash_a.json()
    assert body_a["totals"]["documents"] == 1
    assert body_a["totals"]["completed_documents"] == 1
    assert body_a["totals"]["chunks"] >= 1
    assert len(body_a["activity_trends"]) == 14
    assert body_a["recent_documents"][0]["original_filename"] == "service-contract.pdf"

    dash_b = user_b.get("/api/dashboard")
    assert dash_b.status_code == 200
    body_b = dash_b.json()
    assert body_b["totals"]["documents"] == 0
    assert body_b["totals"]["chunks"] == 0
    assert body_b["recent_documents"] == []


def test_settings_encrypted_keys_retention_clear_history_and_delete_account(
    app_instance,
    db_session_factory: sessionmaker[Session],
    test_settings: Settings,
) -> None:
    client = _register_and_login(app_instance, "settings-owner@example.com")

    up = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "old-contract.pdf",
                _make_pdf("Retention contract text."),
                "application/pdf",
            )
        },
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    # Save encrypted API key server-side & verify key material is NEVER returned
    secret_key = "sk-test-never-returned-to-browser-9988"
    ai_res = client.put(
        "/api/settings/ai-config",
        json={
            "llm_provider": "openai",
            "llm_model": "gpt-4o-mini",
            "openai_api_key": secret_key,
        },
    )
    assert ai_res.status_code == 200
    assert secret_key not in ai_res.text
    ai_cfg = ai_res.json()["ai_config"]
    assert ai_cfg["llm_provider"] == "openai"
    assert ai_cfg["has_openai_api_key"] is True
    assert ai_cfg["effective_configured"] is True

    # Verify per-user LLM resolver decrypts server-side key cleanly
    with db_session_factory() as db:
        user_obj = db.scalar(select(User).where(User.email == "settings-owner@example.com"))
        assert user_obj is not None
        resolved = get_user_llm_client_dep(
            current_user=user_obj,
            db=db,
            settings=test_settings,
            base_client=ProviderLLMClient(test_settings),
        )
        assert isinstance(resolved, ProviderLLMClient)
        assert resolved.is_configured() is True
        assert resolved.provider == "openai"

    # Configure retention policy and age the document + conversation so cleanup deletes them
    ret_res = client.put(
        "/api/settings/retention",
        json={"document_retention_days": 7, "conversation_retention_days": 7},
    )
    assert ret_res.status_code == 200
    assert ret_res.json()["retention"]["document_retention_days"] == 7

    with db_session_factory() as db:
        old_time = utc_now() - timedelta(days=10)
        db.execute(update(Document).where(Document.id == doc_id).values(created_at=old_time))
        user_obj = db.scalar(select(User).where(User.email == "settings-owner@example.com"))
        assert user_obj is not None
        conv = Conversation(user_id=user_obj.id, title="Old chat", updated_at=old_time)
        db.add(conv)
        db.commit()

    sweep = client.post("/api/settings/retention/run-now")
    assert sweep.status_code == 200
    assert sweep.json()["deleted_documents"] == 1
    assert sweep.json()["deleted_conversations"] == 1
    assert client.get(f"/api/documents/{doc_id}").status_code == 404

    # Clear history endpoint
    with db_session_factory() as db:
        user_obj = db.scalar(select(User).where(User.email == "settings-owner@example.com"))
        assert user_obj is not None
        db.add(Conversation(user_id=user_obj.id, title="Fresh chat"))
        db.commit()

    cleared = client.post("/api/settings/clear-history", json={"scope": "all_history"})
    assert cleared.status_code == 200
    assert cleared.json()["cleared_conversations"] == 1

    # Delete account requires valid password + cascades user & invalidates session
    bad_del = client.post(
        "/api/settings/delete-account",
        json={"password": "WrongPassword!99", "confirmation": "DELETE"},
    )
    assert bad_del.status_code == 401

    good_del = client.post(
        "/api/settings/delete-account",
        json={"password": STRONG_PASSWORD, "confirmation": "DELETE"},
    )
    assert good_del.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_user_security_center_sessions_revoke_and_password_change(app_instance) -> None:
    c1 = _register_and_login(app_instance, "sec-user@example.com")
    c2 = TestClient(app_instance, base_url="https://testserver")
    assert (
        c2.post(
            "/api/auth/login",
            json={"email": "sec-user@example.com", "password": STRONG_PASSWORD},
        ).status_code
        == 200
    )

    sessions = c2.get("/api/security/sessions")
    assert sessions.status_code == 200
    sess_list = sessions.json()
    assert len(sess_list) == 2
    assert sum(1 for s in sess_list if s["is_current"]) == 1

    rev = c2.post("/api/security/sessions/revoke-others")
    assert rev.status_code == 200
    assert c1.get("/api/auth/me").status_code == 401
    assert c2.get("/api/auth/me").status_code == 200

    # Password change rejects invalid current password and succeeds with valid password
    assert (
        c2.post(
            "/api/security/change-password",
            json={"current_password": "Wrong!123", "new_password": "UpdatedLegal!2026"},
        ).status_code
        == 401
    )
    assert (
        c2.post(
            "/api/security/change-password",
            json={"current_password": STRONG_PASSWORD, "new_password": "UpdatedLegal!2026"},
        ).status_code
        == 200
    )
    assert len(c2.get("/api/security/login-history").json()) >= 2
    assert len(c2.get("/api/security/events").json()) >= 2


def test_admin_security_dashboard_hash_chain_tamper_and_content_block(
    app_instance,
    db_session_factory: sessionmaker[Session],
) -> None:
    regular = _register_and_login(app_instance, "regular@example.com")
    doc_up = regular.post(
        "/api/documents/upload",
        files={
            "file": (
                "private-client.pdf",
                _make_pdf("CONFIDENTIAL CLIENT AGREEMENT TEXT"),
                "application/pdf",
            )
        },
    )
    assert doc_up.status_code == 201
    doc_id = doc_up.json()["id"]

    # Non-admin must receive 403 on admin endpoints
    assert regular.get("/api/admin/dashboard").status_code == 403
    assert regular.get("/api/admin/users").status_code == 403
    assert regular.get("/api/admin/audit-logs").status_code == 403

    # Trigger repeated failed logins on regular user to test suspicious-activity reporting
    for _ in range(3):
        regular.post(
            "/api/auth/login",
            json={"email": "regular@example.com", "password": "BadPassword!1"},
        )

    admin_client = _register_and_login(app_instance, "sec-admin@example.com")
    with db_session_factory() as db:
        db.execute(
            update(User)
            .where(User.email == "sec-admin@example.com")
            .values(role=UserRole.ADMIN.value)
        )
        db.commit()

    admin_dash = admin_client.get("/api/admin/dashboard")
    assert admin_dash.status_code == 200
    d_body = admin_dash.json()
    assert d_body["failed_logins_24h"] >= 3
    assert len(d_body["suspicious_activity"]) >= 1
    assert d_body["audit_chain"]["valid"] is True
    assert d_body["system_health"]["allow_admin_break_glass_content_access"] is False

    # Admin user management: deactivate regular user
    users = admin_client.get("/api/admin/users").json()
    reg_row = next(u for u in users if u["email"] == "regular@example.com")
    upd = admin_client.patch(
        f"/api/admin/users/{reg_row['id']}",
        json={"is_active": False, "unlock_account": True},
    )
    assert upd.status_code == 200
    assert upd.json()["is_active"] is False
    assert regular.get("/api/auth/me").status_code == 401

    # Admin document content access MUST be blocked by default AND explicitly audited
    blocked = admin_client.post(
        f"/api/admin/documents/{doc_id}/content",
        json={"reason": "Investigating reported incident ticket #991"},
    )
    assert blocked.status_code == 403
    logs_page = admin_client.get(
        "/api/admin/audit-logs",
        params={"action": "admin.document_content_access_denied"},
    )
    assert logs_page.status_code == 200
    assert logs_page.json()["total"] >= 1

    # Hash chain verifies cleanly before tampering, and catches tampering after SQL UPDATE
    assert admin_client.get("/api/admin/audit-logs/verify").json()["valid"] is True
    with db_session_factory() as db:
        first_log = db.scalar(
            select(AuditLog)
            .where(AuditLog.sequence_number.is_not(None))
            .order_by(AuditLog.sequence_number.asc())
            .limit(1)
        )
        assert first_log is not None
        db.execute(
            update(AuditLog)
            .where(AuditLog.id == first_log.id)
            .values(action="tampered.action")
        )
        db.commit()

    verify_after = admin_client.get("/api/admin/audit-logs/verify").json()
    assert verify_after["valid"] is False
    assert verify_after["broken_entry_id"] is not None


def test_pii_detection_user_review_and_separate_redacted_copy(app_instance) -> None:
    owner = _register_and_login(app_instance, "pii-owner@example.com")
    other = _register_and_login(app_instance, "pii-other@example.com")

    pdf_bytes = _make_pdf(
        "CONFIDENTIAL CONTACT & PAYROLL SCHEDULE\n"
        "Primary Email: alice.counsel@example.org\n"
        "Direct Phone: +1-415-555-0192\n"
        "Tax ID / SSN: 123-45-6789\n"
    )
    up = owner.post(
        "/api/documents/upload",
        files={"file": ("employment-schedule.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    # Cross-user detect and redact blocked with 404
    assert other.post(f"/api/documents/{doc_id}/pii/detect").status_code == 404

    detect = owner.post(f"/api/documents/{doc_id}/pii/detect")
    assert detect.status_code == 200
    findings = detect.json()["findings"]
    categories = {f["category"] for f in findings}
    assert {"email", "phone", "government_id"}.issubset(categories)

    # Approve redaction -> creates a SEPARATE copy, original stays completely intact
    approved = [
        {"category": f["category"], "exact_text": f["matched_text"]}
        for f in findings
    ]
    redact_res = owner.post(
        f"/api/documents/{doc_id}/pii/redact",
        json={"redactions": approved},
    )
    assert redact_res.status_code == 201
    r_body = redact_res.json()
    assert r_body["original_preserved"] is True
    assert r_body["applied_redactions_count"] >= 3
    redacted_id = r_body["redacted_document"]["id"]
    assert redacted_id != doc_id
    assert r_body["redacted_document"]["original_filename"].endswith("_redacted.pdf")

    # Original file remains unredacted
    orig_dl = owner.get(f"/api/documents/{doc_id}/download")
    assert orig_dl.status_code == 200
    orig_pdf = pymupdf.open(stream=orig_dl.content, filetype="pdf")
    orig_text = "".join(p.get_text() for p in orig_pdf)
    orig_pdf.close()
    assert "alice.counsel@example.org" in orig_text
    assert "123-45-6789" in orig_text

    # Redacted copy removes raw PII strings
    red_dl = owner.get(f"/api/documents/{redacted_id}/download")
    assert red_dl.status_code == 200
    red_pdf = pymupdf.open(stream=red_dl.content, filetype="pdf")
    red_text = "".join(p.get_text() for p in red_pdf)
    red_pdf.close()
    assert "alice.counsel@example.org" not in red_text
    assert "123-45-6789" not in red_text

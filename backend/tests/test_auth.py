"""Authentication, session security, lockout, 2FA, RBAC, and cascade delete tests."""

from datetime import timedelta

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_token
from app.models import Document, DocumentChunk, LoginHistory, User, UserRole, UserSession
from app.models.base import utc_now
from tests.conftest import CapturingEmailSender

STRONG_PASSWORD = "LegalResearch!2026"


def _register_user(
    client: TestClient,
    email: str = "counsel@example.com",
    password: str = STRONG_PASSWORD,
    full_name: str = "Aarav Mehta",
):
    return client.post(
        "/api/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )


def _login_user(
    client: TestClient,
    email: str = "counsel@example.com",
    password: str = STRONG_PASSWORD,
    totp_code: str | None = None,
):
    payload: dict[str, str] = {"email": email, "password": password}
    if totp_code is not None:
        payload["totp_code"] = totp_code
    return client.post("/api/auth/login", json=payload)


@pytest.mark.parametrize(
    "weak_password",
    [
        "short1!",
        "alllowercase1!",
        "ALLUPPERCASE1!",
        "NoDigitsHere!!",
        "NoSpecialChar123",
        "counselSecret1!",
    ],
)
def test_weak_password_rejected(client: TestClient, weak_password: str) -> None:
    """Registration rejects weak passwords with 422."""
    res = _register_user(client, password=weak_password)
    assert res.status_code == 422


def test_protected_route_returns_401_without_session(client: TestClient) -> None:
    """Protected routes require a valid session cookie and return 401 otherwise."""
    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 401

    admin_res = client.get("/api/auth/admin/overview")
    assert admin_res.status_code == 401


def test_register_argon2id_and_login_cookie_flags(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    """Registration uses Argon2id and login sets HttpOnly, Secure, SameSite cookies."""
    reg_res = _register_user(client)
    assert reg_res.status_code == 201
    assert reg_res.json()["user"]["role"] == "user"

    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "counsel@example.com"))
        assert user is not None
        assert user.password_hash.startswith("$argon2id$")

    login_res = _login_user(client)
    assert login_res.status_code == 200
    set_cookie = login_res.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert "SameSite=lax" in set_cookie

    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "counsel@example.com"


def test_wrong_password_rejected_and_recorded(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    """Wrong password returns 401 and increments failed login counter and history."""
    assert _register_user(client).status_code == 201

    bad_login = _login_user(client, password="WrongPassword!999")
    assert bad_login.status_code == 401

    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "counsel@example.com"))
        assert user is not None
        assert user.failed_login_attempts == 1
        history = db.scalars(
            select(LoginHistory).where(LoginHistory.email_attempted == "counsel@example.com")
        ).all()
        assert len(history) == 1
        assert history[0].success is False


def test_lockout_after_repeated_failed_logins(client: TestClient) -> None:
    """Repeated failed logins lock the account (429) even if the right password is supplied."""
    assert _register_user(client).status_code == 201

    # max_failed_login_attempts is 3 in test_settings
    assert _login_user(client, password="WrongPassword!1").status_code == 401
    assert _login_user(client, password="WrongPassword!2").status_code == 401
    locked_res = _login_user(client, password="WrongPassword!3")
    assert locked_res.status_code == 429

    # Even valid password is blocked while locked
    retry_valid = _login_user(client, password=STRONG_PASSWORD)
    assert retry_valid.status_code == 429


def test_session_expiry_returns_401(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    """Expired server-side sessions are rejected with 401."""
    assert _register_user(client).status_code == 201
    assert _login_user(client).status_code == 200
    assert client.get("/api/auth/me").status_code == 200

    with db_session_factory() as db:
        session = db.scalar(select(UserSession))
        assert session is not None
        session.expires_at = utc_now() - timedelta(minutes=5)
        db.commit()

    expired_res = client.get("/api/auth/me")
    assert expired_res.status_code == 401


def test_logout_invalidates_session_even_if_cookie_replayed(
    client: TestClient,
) -> None:
    """Logout revokes the server-side session so replaying the old cookie fails with 401."""
    assert _register_user(client).status_code == 201
    login_res = _login_user(client)
    assert login_res.status_code == 200
    issued_cookie = client.cookies.get("jurislens_session")
    assert issued_cookie is not None

    logout_res = client.post("/api/auth/logout")
    assert logout_res.status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    # Simulate attacker replaying the previously captured cookie
    client.cookies.set("jurislens_session", issued_cookie)
    replay_res = client.get("/api/auth/me")
    assert replay_res.status_code == 401


def test_email_verification_and_password_reset_single_use(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    email_capture: CapturingEmailSender,
) -> None:
    """Verification and password reset tokens are hashed, single-use, and revoke sessions."""
    assert _register_user(client).status_code == 201
    assert len(email_capture.verification_links) == 1
    verify_token = email_capture.verification_links[0][1].split("token=")[1]

    verify_res = client.post("/api/auth/verify-email", json={"token": verify_token})
    assert verify_res.status_code == 200
    assert verify_res.json()["is_verified"] is True

    # Single-use: reusing verification token fails
    reuse_verify = client.post("/api/auth/verify-email", json={"token": verify_token})
    assert reuse_verify.status_code == 400

    # Sign in and verify session exists before reset
    assert _login_user(client).status_code == 200
    assert client.get("/api/auth/me").status_code == 200

    # Request password reset
    forgot_res = client.post(
        "/api/auth/forgot-password", json={"email": "counsel@example.com"}
    )
    assert forgot_res.status_code == 200
    assert len(email_capture.reset_links) == 1
    reset_token = email_capture.reset_links[0][1].split("token=")[1]

    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "counsel@example.com"))
        assert user is not None
        assert user.password_reset_token_hash == hash_token(reset_token)

    new_password = "UpdatedLegal!2027"
    reset_res = client.post(
        "/api/auth/reset-password",
        json={"token": reset_token, "new_password": new_password},
    )
    assert reset_res.status_code == 200

    # Active session should be invalidated after password reset
    assert client.get("/api/auth/me").status_code == 401

    # Single-use: reusing reset token fails
    reuse_reset = client.post(
        "/api/auth/reset-password",
        json={"token": reset_token, "new_password": "AnotherStrong!2028"},
    )
    assert reuse_reset.status_code == 400

    # Can log in with new password
    assert _login_user(client, password=new_password).status_code == 200


def test_totp_2fa_and_admin_rbac_and_cascade_deletes(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    """Verify optional pyotp 2FA, require_admin RBAC, and SQLite cascade deletes."""
    assert _register_user(client).status_code == 201
    assert _login_user(client).status_code == 200

    # Regular user cannot access admin overview
    assert client.get("/api/auth/admin/overview").status_code == 403

    # Setup & enable 2FA
    setup_res = client.post("/api/auth/2fa/setup")
    assert setup_res.status_code == 200
    secret = setup_res.json()["secret"]
    code = pyotp.TOTP(secret).now()

    enable_res = client.post("/api/auth/2fa/enable", json={"code": code})
    assert enable_res.status_code == 200
    assert enable_res.json()["is_2fa_enabled"] is True

    client.post("/api/auth/logout")

    # Login without 2FA code prompts 403 X-Requires-2FA
    missing_2fa = _login_user(client)
    assert missing_2fa.status_code == 403
    assert missing_2fa.headers.get("x-requires-2fa") == "true"

    # Login with valid TOTP succeeds
    ok_2fa = _login_user(client, totp_code=pyotp.TOTP(secret).now())
    assert ok_2fa.status_code == 200

    # Promote user to admin and check require_admin + cascade delete
    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "counsel@example.com"))
        assert user is not None
        user.role = UserRole.ADMIN.value
        doc = Document(
            user_id=user.id,
            filename="nda.pdf",
            original_filename="nda.pdf",
            content_type="application/pdf",
            file_size_bytes=1024,
            sha256_hash="a" * 64,
            storage_path="./uploads/nda.pdf",
        )
        db.add(doc)
        db.flush()
        db.add(
            DocumentChunk(
                document_id=doc.id,
                user_id=user.id,
                chunk_index=0,
                content="Confidentiality clause text.",
                token_count=4,
            )
        )
        db.commit()

    admin_res = client.get("/api/auth/admin/overview")
    assert admin_res.status_code == 200
    assert admin_res.json()["total_users"] == 1
    assert admin_res.json()["active_sessions"] == 1

    # Deleting user cascades to sessions, documents, and document_chunks
    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "counsel@example.com"))
        assert user is not None
        db.delete(user)
        db.commit()
        assert db.scalars(select(UserSession)).all() == []
        assert db.scalars(select(Document)).all() == []
        assert db.scalars(select(DocumentChunk)).all() == []

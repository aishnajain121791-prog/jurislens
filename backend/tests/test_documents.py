"""Document upload security, encryption at rest, ownership, and library tests."""

import base64
import io
import os
from pathlib import Path
from unittest.mock import patch

import docx
import fitz
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.encryption import ENVELOPE_MAGIC, FileEncryptionService
from app.models import AuditLog, Document, DocumentChunk
from app.services.rate_limit import upload_rate_limiter
from tests.conftest import CSRFTestClient as TestClient

STRONG_PASSWORD = "LegalResearch!2026"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _make_valid_pdf_bytes(text: str = "Confidential Legal Agreement Clause 1") -> bytes:
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), text)
    raw = pdf.tobytes()
    pdf.close()
    return raw


def _make_valid_docx_bytes(text: str = "Master Services Agreement Section 2") -> bytes:
    document = docx.Document()
    document.add_paragraph(text)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _create_authenticated_client(app_instance, email: str) -> TestClient:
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


def test_wrong_file_type_renamed_to_pdf_rejected(app_instance) -> None:
    """Fake PDF (text or executable bytes renamed to .pdf) fails magic-byte verification."""
    with _create_authenticated_client(app_instance, "usera@example.com") as client_a:
        res = client_a.post(
            "/api/documents/upload",
            files={"file": ("malware.pdf", b"MZ\x90\x00not a real pdf", "application/pdf")},
        )
        assert res.status_code == 400
        assert "signature" in res.json()["detail"].lower()

        # Also verify disallowed extension is rejected
        txt_res = client_a.post(
            "/api/documents/upload",
            files={"file": ("notes.txt", b"plain text", "text/plain")},
        )
        assert txt_res.status_code == 400


def test_oversized_file_rejected(app_instance, test_settings: Settings) -> None:
    """Files larger than max_upload_size_mb are rejected with 413."""
    with _create_authenticated_client(app_instance, "usera@example.com") as client_a:
        oversized = b"%PDF-1.4\n" + (b"0" * (test_settings.max_upload_size_mb * 1024 * 1024 + 128))
        res = client_a.post(
            "/api/documents/upload",
            files={"file": ("huge.pdf", oversized, "application/pdf")},
        )
        assert res.status_code == 413


def test_path_traversal_filename_rejected(app_instance, test_settings: Settings) -> None:
    """Filenames containing path traversal sequences are rejected cleanly."""
    with _create_authenticated_client(app_instance, "usera@example.com") as client_a:
        pdf_bytes = _make_valid_pdf_bytes()
        for malicious_name in ("../../etc/passwd.pdf", "..\\..\\secret.pdf", "dir/sub.pdf"):
            res = client_a.post(
                "/api/documents/upload",
                files={"file": (malicious_name, pdf_bytes, "application/pdf")},
            )
            assert res.status_code == 400
            assert "path traversal" in res.json()["detail"].lower()

        assert list(Path(test_settings.upload_dir).rglob("*")) == []


def test_user_b_accessing_user_a_document_returns_404(app_instance) -> None:
    """Ownership checks in queries hide User A's document from User B with 404."""
    with (
        _create_authenticated_client(app_instance, "usera@example.com") as client_a,
        _create_authenticated_client(app_instance, "userb@example.com") as client_b,
    ):
        pdf_bytes = _make_valid_pdf_bytes()
        upload_res = client_a.post(
            "/api/documents/upload",
            files={"file": ("nda.pdf", pdf_bytes, "application/pdf")},
        )
        assert upload_res.status_code == 201
        doc_id = upload_res.json()["id"]

        # User B list returns empty
        list_b = client_b.get("/api/documents")
        assert list_b.status_code == 200
        assert list_b.json()["total"] == 0

        # Direct access, rename, download, and delete all return 404 for User B
        assert client_b.get(f"/api/documents/{doc_id}").status_code == 404
        assert (
            client_b.patch(
                f"/api/documents/{doc_id}",
                json={"original_filename": "stolen.pdf"},
            ).status_code
            == 404
        )
        assert client_b.get(f"/api/documents/{doc_id}/download").status_code == 404
        assert client_b.delete(f"/api/documents/{doc_id}").status_code == 404


def test_upload_encrypts_at_rest_audit_logs_duplicate_and_lifecycle(
    app_instance,
    db_session_factory: sessionmaker[Session],
) -> None:
    """Verify AES-256-GCM storage, download decryption, rename, pagination, delete, and audits."""
    with _create_authenticated_client(app_instance, "usera@example.com") as client_a:
        pdf_bytes = _make_valid_pdf_bytes("Indemnification Clause 9.1")
        docx_bytes = _make_valid_docx_bytes("Governing Law Delaware")

        pdf_res = client_a.post(
            "/api/documents/upload",
            files={"file": ("Vendor Contract.pdf", pdf_bytes, "application/pdf")},
        )
        assert pdf_res.status_code == 201
        pdf_doc = pdf_res.json()
        assert pdf_doc["original_filename"] == "Vendor Contract.pdf"
        assert pdf_doc["page_count"] == 1

        docx_res = client_a.post(
            "/api/documents/upload",
            files={"file": ("MSA Draft.docx", docx_bytes, DOCX_MIME)},
        )
        assert docx_res.status_code == 201

        # Duplicate upload by same user is rejected with 409
        dup_res = client_a.post(
            "/api/documents/upload",
            files={"file": ("Vendor Contract Copy.pdf", pdf_bytes, "application/pdf")},
        )
        assert dup_res.status_code == 409

        # Stored file on disk is encrypted (JLEN1 envelope, no plaintext %PDF-)
        with db_session_factory() as db:
            db_doc = db.scalar(select(Document).where(Document.id == pdf_doc["id"]))
            assert db_doc is not None
            assert db_doc.filename.endswith(".enc")
            assert db_doc.filename != "Vendor Contract.pdf"
            encrypted_on_disk = Path(db_doc.storage_path).read_bytes()
            assert encrypted_on_disk.startswith(ENVELOPE_MAGIC)
            assert b"%PDF-" not in encrypted_on_disk
            stored_path = Path(db_doc.storage_path)

            # Attach a synthetic chunk to confirm delete cascades cleanly
            db.add(
                DocumentChunk(
                    document_id=db_doc.id,
                    user_id=db_doc.user_id,
                    chunk_index=0,
                    content="Sample chunk",
                    token_count=2,
                )
            )
            db.commit()

        # Download decrypts in memory back to exact PDF bytes
        dl_res = client_a.get(f"/api/documents/{pdf_doc['id']}/download")
        assert dl_res.status_code == 200
        assert dl_res.content == pdf_bytes

        # Access single metadata
        get_res = client_a.get(f"/api/documents/{pdf_doc['id']}")
        assert get_res.status_code == 200

        # Filter, search, sort, pagination
        filtered = client_a.get("/api/documents", params={"file_type": "pdf", "search": "Vendor"})
        assert filtered.status_code == 200
        assert filtered.json()["total"] == 1

        # Rename
        rename_res = client_a.patch(
            f"/api/documents/{pdf_doc['id']}",
            json={"original_filename": "Executed NDA"},
        )
        assert rename_res.status_code == 200
        assert rename_res.json()["original_filename"] == "Executed NDA.pdf"

        # Delete removes file, vector hook, chunks, and document row
        with patch("app.services.document_service.delete_document_vectors") as mock_vec_del:
            del_res = client_a.delete(f"/api/documents/{pdf_doc['id']}")
            assert del_res.status_code == 200
            mock_vec_del.assert_called_once()

        assert not stored_path.exists()
        assert client_a.get(f"/api/documents/{pdf_doc['id']}").status_code == 404

        with db_session_factory() as db:
            assert (
                db.scalars(
                    select(DocumentChunk).where(DocumentChunk.document_id == pdf_doc["id"])
                ).all()
                == []
            )
            actions = set(
                db.scalars(
                    select(AuditLog.action).where(AuditLog.resource_id == pdf_doc["id"])
                ).all()
            )
            assert {
                "document.upload",
                "document.download",
                "document.access",
                "document.rename",
                "document.delete",
            }.issubset(actions)


def test_key_rotation_and_upload_rate_limit(app_instance, test_settings: Settings) -> None:
    """Verify AES-256-GCM key rotation decryption and upload rate limiting (429)."""
    key1 = test_settings.file_encryption_key
    key2 = base64.urlsafe_b64encode(os.urandom(32)).decode("utf-8")
    aad = b"user-1:doc-1"

    svc_k1 = FileEncryptionService.from_settings(test_settings)
    blob_k1 = svc_k1.encrypt(b"sensitive legal text", aad=aad)

    rotated_settings = test_settings.model_copy(
        update={
            "file_encryption_key_id": "k2",
            "file_encryption_key": key2,
            "file_encryption_legacy_keys": f"k1:{key1}",
        }
    )
    svc_k2 = FileEncryptionService.from_settings(rotated_settings)
    assert svc_k2.decrypt(blob_k1, aad=aad) == b"sensitive legal text"

    blob_k2 = svc_k2.reencrypt_blob(blob_k1, aad=aad)
    assert svc_k2.decrypt(blob_k2, aad=aad) == b"sensitive legal text"

    # Rate limit enforcement
    upload_rate_limiter.reset()
    test_settings.upload_rate_limit_count = 2
    with _create_authenticated_client(app_instance, "ratelimit@example.com") as client:
        pdf_1 = _make_valid_pdf_bytes("Doc 1")
        pdf_2 = _make_valid_pdf_bytes("Doc 2")
        pdf_3 = _make_valid_pdf_bytes("Doc 3")

        assert (
            client.post(
                "/api/documents/upload",
                files={"file": ("d1.pdf", pdf_1, "application/pdf")},
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/documents/upload",
                files={"file": ("d2.pdf", pdf_2, "application/pdf")},
            ).status_code
            == 201
        )
        limited = client.post(
            "/api/documents/upload",
            files={"file": ("d3.pdf", pdf_3, "application/pdf")},
        )
        assert limited.status_code == 429

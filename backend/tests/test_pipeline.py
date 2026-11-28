"""Tests for the document extraction, OCR fallback, cleaning, chunking, and indexing pipeline."""

from pathlib import Path
from unittest.mock import patch

import pymupdf
from PIL import Image, ImageDraw
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models import Document, DocumentChunk, ProcessingJob
from app.rag.bm25_index import search_bm25, verify_document_bm25
from app.rag.chunker import chunk_legal_pages
from app.rag.cleaner import clean_extracted_pages
from app.rag.extractor import PageText, extract_pages
from app.rag.vector_store import search_vectors, verify_document_vectors
from tests.conftest import CSRFTestClient as TestClient
from tests.conftest import DeterministicTestEmbedder

STRONG_PASSWORD = "LegalResearch!2026"


def _build_synthetic_contract_pdf() -> bytes:
    """Generate a synthetic 3-page legal contract PDF with headers, footers, and clauses."""
    doc = pymupdf.open()

    p1 = doc.new_page()
    p1.insert_text(
        (50, 50),
        "SYNTHETIC VENDOR SERVICES AGREEMENT\n"
        "1. DEFINITIONS\n"
        "1.1 Confidential Information means any non-public technical or busi-\n"
        "ness material disclosed by either party under this Agreement.\n"
        "1.2 Effective Date means January 15, 2026.\n"
        "Page 1 of 3",
    )

    p2 = doc.new_page()
    p2.insert_text(
        (50, 50),
        "SYNTHETIC VENDOR SERVICES AGREEMENT\n"
        "2. CONFIDENTIALITY OBLIGATIONS\n"
        "2.1 The Receiving Party shall protect Confidential Information\n"
        "using at least reasonable care for five (5) years.\n"
        "2.2 Exceptions apply to publicly available information.\n"
        "Page 2 of 3",
    )

    p3 = doc.new_page()
    p3.insert_text(
        (50, 50),
        "SYNTHETIC VENDOR SERVICES AGREEMENT\n"
        "3. INDEMNIFICATION AND GOVERNING LAW\n"
        "3.1 Provider shall indemnify Customer against third-party IP claims.\n"
        "3.2 This Agreement is governed by the laws of Delaware.\n"
        "Page 3 of 3",
    )

    raw = doc.tobytes()
    doc.close()
    return raw


def _build_scanned_image_pdf() -> bytes:
    """Generate a single-page PDF containing only an image (no embedded text layer)."""
    img = Image.new("RGB", (600, 200), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 40), "1. TERMINATION FOR CAUSE", fill=(0, 0, 0))
    import io

    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")

    pdf = pymupdf.open()
    page = pdf.new_page(width=600, height=200)
    page.insert_image(pymupdf.Rect(0, 0, 600, 200), stream=img_buf.getvalue())
    raw = pdf.tobytes()
    pdf.close()
    return raw


def _authed_client(app_instance, email: str) -> TestClient:
    client = TestClient(app_instance, base_url="https://testserver")
    assert (
        client.post(
            "/api/auth/register",
            json={"email": email, "full_name": "Test Counsel", "password": STRONG_PASSWORD},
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


def test_clean_and_chunk_preserves_legal_headings_and_clauses() -> None:
    """Cleaner strips repeated headers/page numbers and chunker preserves clause metadata."""
    pdf_bytes = _build_synthetic_contract_pdf()
    pages = extract_pages(pdf_bytes, "application/pdf", ocr_min_chars=10)
    assert len(pages) == 3

    cleaned = clean_extracted_pages(pages)
    assert "SYNTHETIC VENDOR SERVICES AGREEMENT" not in cleaned[0].text
    assert "Page 1 of 3" not in cleaned[0].text
    assert "business material" in cleaned[0].text

    chunks = chunk_legal_pages(cleaned, max_chars=450, overlap_chars=60)
    assert len(chunks) >= 3
    headings = [c.section_heading for c in chunks if c.section_heading]
    assert any("DEFINITIONS" in h for h in headings)
    assert any("CONFIDENTIALITY" in h for h in headings)
    assert any("INDEMNIFICATION" in h for h in headings)

    for idx, chunk in enumerate(chunks):
        assert chunk.chunk_index == idx
        assert 1 <= chunk.page_start <= chunk.page_end <= 3
        assert chunk.char_end > chunk.char_start


def test_ocr_fallback_invoked_on_scanned_pdf_page() -> None:
    """Scanned PDF pages with insufficient text fall back to Tesseract OCR."""
    scanned_pdf = _build_scanned_image_pdf()

    with (
        patch("app.rag.extractor.shutil.which", return_value="tesseract"),
        patch(
            "app.rag.extractor.pytesseract.image_to_string",
            return_value=(
                "1. TERMINATION FOR CAUSE\n"
                "Either party may terminate upon material breach."
            ),
        ) as mock_ocr,
    ):
        pages = extract_pages(scanned_pdf, "application/pdf", ocr_min_chars=40)

    mock_ocr.assert_called_once()
    assert len(pages) == 1
    assert pages[0].used_ocr is True
    assert "TERMINATION FOR CAUSE" in pages[0].text


def test_background_pipeline_end_to_end_reprocess_and_cleanup(
    app_instance,
    test_settings: Settings,
    db_session_factory: sessionmaker[Session],
    test_embedder: DeterministicTestEmbedder,
) -> None:
    """Upload executes background pipeline, indexes FAISS+BM25, reprocesses, and cleans up."""
    contract_pdf = _build_synthetic_contract_pdf()

    with _authed_client(app_instance, "raguser@example.com") as client:
        upload_res = client.post(
            "/api/documents/upload",
            files={"file": ("Synthetic_MSA.pdf", contract_pdf, "application/pdf")},
        )
        assert upload_res.status_code == 201
        doc_id = upload_res.json()["id"]

        # BackgroundTasks completes during TestClient request lifecycle
        status_res = client.get(f"/api/documents/{doc_id}/status")
        assert status_res.status_code == 200
        status_body = status_res.json()
        assert status_body["document_status"] == "completed"
        assert status_body["chunk_count"] >= 3
        assert status_body["job"]["status"] == "completed"
        assert status_body["job"]["progress_pct"] == 100

        with db_session_factory() as db:
            doc = db.scalar(select(Document).where(Document.id == doc_id))
            assert doc is not None
            owner_id = doc.user_id
            chunks = list(
                db.scalars(
                    select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
                ).all()
            )
            assert len(chunks) == status_body["chunk_count"]
            assert all(c.page_start >= 1 and c.page_end >= c.page_start for c in chunks)

        vector_dir = Path(test_settings.vector_store_dir)
        bm25_dir = Path(test_settings.bm25_index_dir)

        assert verify_document_vectors(
            vector_store_dir=vector_dir,
            user_id=owner_id,
            document_id=doc_id,
            expected_count=len(chunks),
        )
        assert verify_document_bm25(
            bm25_dir=bm25_dir,
            user_id=owner_id,
            document_id=doc_id,
            expected_count=len(chunks),
        )

        # Verify both vector search and BM25 search return owner-scoped chunk metadata
        query_vec = test_embedder.embed_texts(["Delaware governing law"])[0]
        vec_hits = search_vectors(
            vector_store_dir=vector_dir,
            user_id=owner_id,
            query_embedding=query_vec,
            top_k=3,
        )
        assert vec_hits and vec_hits[0]["owner_id"] == owner_id
        assert vec_hits[0]["document_id"] == doc_id

        bm25_hits = search_bm25(
            bm25_dir=bm25_dir,
            user_id=owner_id,
            query="indemnify Delaware",
            top_k=3,
        )
        assert bm25_hits and bm25_hits[0]["document_id"] == doc_id

        # Reprocess creates a new job and succeeds cleanly
        reprocess_res = client.post(f"/api/documents/{doc_id}/reprocess")
        assert reprocess_res.status_code == 202
        after_reprocess = client.get(f"/api/documents/{doc_id}/status").json()
        assert after_reprocess["document_status"] == "completed"
        assert after_reprocess["job"]["job_type"] == "reprocess"

        # Delete removes DB chunks, FAISS vectors, and BM25 entries
        assert client.delete(f"/api/documents/{doc_id}").status_code == 200
        assert not verify_document_vectors(
            vector_store_dir=vector_dir,
            user_id=owner_id,
            document_id=doc_id,
            expected_count=1,
        )
        assert not verify_document_bm25(
            bm25_dir=bm25_dir,
            user_id=owner_id,
            document_id=doc_id,
            expected_count=1,
        )


def test_pipeline_marks_failed_if_indexing_verification_fails(
    app_instance,
    db_session_factory: sessionmaker[Session],
) -> None:
    """Pipeline must not mark completed when index verification fails."""
    contract_pdf = _build_synthetic_contract_pdf()

    with _authed_client(app_instance, "failcheck@example.com") as client:
        with patch(
            "app.services.processing_service.verify_document_vectors",
            return_value=False,
        ):
            res = client.post(
                "/api/documents/upload",
                files={"file": ("FailCheck.pdf", contract_pdf, "application/pdf")},
            )
            assert res.status_code == 201
            doc_id = res.json()["id"]

        status_res = client.get(f"/api/documents/{doc_id}/status").json()
        assert status_res["document_status"] == "failed"
        assert status_res["job"]["status"] == "failed"
        assert "verification failed" in status_res["job"]["error_message"].lower()

        with db_session_factory() as db:
            jobs = db.scalars(
                select(ProcessingJob).where(ProcessingJob.document_id == doc_id)
            ).all()
            assert len(jobs) == 1
            assert jobs[0].status == "failed"
            assert (
                db.scalars(
                    select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
                ).all()
                == []
            )


def test_clean_extracted_pages_handles_single_page_without_stripping_body() -> None:
    """Single-page contracts must not mistake body lines for repeated headers/footers."""
    single = [
        PageText(
            page_number=1,
            text="1. PAYMENT TERMS\nCustomer shall pay within 30 days.",
        )
    ]
    cleaned = clean_extracted_pages(single)
    assert "PAYMENT TERMS" in cleaned[0].text
    assert "30 days" in cleaned[0].text

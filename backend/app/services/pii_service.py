"""Optional PII detection (user-reviewed) and separate redacted copy creation."""

import hashlib
import io
import re
from pathlib import Path
from uuid import uuid4

import docx
import pymupdf
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.encryption import FileEncryptionService
from app.models import Document, ProcessingJob, User
from app.rag.extractor import extract_pages
from app.schemas.workspace import (
    PIICategory,
    PIIDetectResponse,
    PIIFindingItem,
    PIIRedactRequest,
)
from app.services.audit_service import append_audit_log
from app.services.document_service import get_owned_document
from app.services.upload_security import resolve_safe_storage_path

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)|\d{2,4})[\s.-]\d{3,4}[\s.-]\d{4}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_AADHAAR_RE = re.compile(r"\b\d{4}[\s-]\d{4}[\s-]\d{4}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,26}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_BANK_ACCT_RE = re.compile(
    r"(?i)(?:account\s*(?:no\.?|number|#)?|acct\s*(?:no\.?|#)?|routing\s*(?:no\.?|number)?)"
    r"[\s:]*([A-Z0-9-]{6,20})"
)

_DEFAULT_REPLACEMENT: dict[PIICategory, str] = {
    "email": "[REDACTED_EMAIL]",
    "phone": "[REDACTED_PHONE]",
    "government_id": "[REDACTED_ID]",
    "financial": "[REDACTED_FINANCIAL]",
}


def _passes_luhn(digits_only: str) -> bool:
    if not digits_only.isdigit() or not (13 <= len(digits_only) <= 19):
        return False
    total = 0
    reverse_digits = digits_only[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _mask_preview(text: str, category: PIICategory) -> str:
    cleaned = text.strip()
    if category == "email" and "@" in cleaned:
        local, domain = cleaned.split("@", 1)
        head = local[0] if local else "*"
        return f"{head}***@{domain}"
    if len(cleaned) <= 4:
        return "*" * len(cleaned)
    return f"{'*' * max(3, len(cleaned) - 4)}{cleaned[-4:]}"


def _scan_text_for_pii(text: str) -> list[tuple[PIICategory, str]]:
    """Extract candidate PII literals without logging or storing raw PII."""
    matches: list[tuple[PIICategory, str]] = []

    for m in _EMAIL_RE.finditer(text):
        matches.append(("email", m.group(0)))

    for m in _SSN_RE.finditer(text):
        matches.append(("government_id", m.group(0)))

    for m in _AADHAAR_RE.finditer(text):
        val = m.group(0)
        if not _SSN_RE.fullmatch(val):
            matches.append(("government_id", val))

    for m in _PAN_RE.finditer(text):
        matches.append(("government_id", m.group(0)))

    for m in _PHONE_RE.finditer(text):
        digits = "".join(ch for ch in m.group(0) if ch.isdigit())
        if 10 <= len(digits) <= 15:
            matches.append(("phone", m.group(0).strip()))

    for m in _IBAN_RE.finditer(text):
        matches.append(("financial", m.group(0)))

    for m in _BANK_ACCT_RE.finditer(text):
        acct = m.group(1).strip()
        if any(ch.isdigit() for ch in acct):
            matches.append(("financial", acct))

    for m in _CARD_RE.finditer(text):
        candidate = m.group(0).strip()
        digits = "".join(ch for ch in candidate if ch.isdigit())
        if _passes_luhn(digits):
            matches.append(("financial", candidate))

    return matches


def _decrypt_owned_document_bytes(
    db: Session,
    *,
    user_id: str,
    document_id: str,
    encryption_service: FileEncryptionService,
) -> tuple[Document, bytes, str]:
    doc = get_owned_document(db, user_id=user_id, document_id=document_id)
    storage_path = Path(doc.storage_path)
    if not storage_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Encrypted document file not found on storage.",
        )
    encrypted_blob = storage_path.read_bytes()
    aad = f"{user_id}:{doc.id}".encode()
    plaintext = encryption_service.decrypt(encrypted_blob, aad=aad)
    ext = "pdf" if doc.content_type == "application/pdf" else "docx"
    return doc, plaintext, ext


def detect_document_pii(
    db: Session,
    *,
    user: User,
    document_id: str,
    settings: Settings,
    encryption_service: FileEncryptionService,
    ip_address: str | None,
) -> PIIDetectResponse:
    """Detect candidate PII in a user-owned document for interactive review before redaction."""
    doc, plaintext, _ext = _decrypt_owned_document_bytes(
        db,
        user_id=user.id,
        document_id=document_id,
        encryption_service=encryption_service,
    )
    pages = extract_pages(
        plaintext,
        doc.content_type,
        ocr_min_chars=settings.ocr_min_chars_per_page,
        tesseract_cmd=settings.tesseract_cmd,
    )

    aggregated: dict[tuple[PIICategory, str, int], int] = {}
    for page in pages:
        for category, literal in _scan_text_for_pii(page.text):
            key = (category, literal, page.page_number)
            aggregated[key] = aggregated.get(key, 0) + 1

    findings: list[PIIFindingItem] = []
    for idx, ((category, literal, page_no), count) in enumerate(aggregated.items(), start=1):
        findings.append(
            PIIFindingItem(
                finding_id=f"pii-{idx}",
                category=category,
                matched_text=literal,
                masked_preview=_mask_preview(literal, category),
                page_number=page_no,
                occurrences=count,
                selected_by_default=True,
            )
        )

    append_audit_log(
        db,
        user_id=user.id,
        action="document.pii_scan",
        resource_type="document",
        resource_id=doc.id,
        ip_address=ip_address,
        metadata={"findings_count": len(findings)},
    )
    db.commit()

    return PIIDetectResponse(
        document_id=doc.id,
        document_name=doc.original_filename,
        total_findings=len(findings),
        findings=findings,
    )


def _redact_pdf_bytes(
    plaintext: bytes,
    rules: list[tuple[str, str]],
) -> tuple[bytes, int, int]:
    """Redact matching spans inside a PDF in memory and return (new_bytes, applied_count, pages)."""
    pdf = pymupdf.open(stream=plaintext, filetype="pdf")
    applied = 0
    try:
        for page in pdf:
            page_hits = 0
            for exact_text, replacement in rules:
                rects = page.search_for(exact_text)
                if not rects:
                    continue
                for rect in rects:
                    page.add_redact_annot(
                        rect,
                        text=replacement,
                        fill=(0, 0, 0),
                        text_color=(1, 1, 1),
                    )
                    applied += 1
                    page_hits += 1
            if page_hits > 0:
                page.apply_redactions()
        page_count = pdf.page_count
        out_bytes = pdf.tobytes(garbage=4, deflate=True)
    finally:
        pdf.close()
    return out_bytes, applied, page_count


def _redact_docx_bytes(
    plaintext: bytes,
    rules: list[tuple[str, str]],
) -> tuple[bytes, int, int]:
    """Redact matching spans inside a DOCX in memory leaving original untouched."""
    document = docx.Document(io.BytesIO(plaintext))
    applied = 0

    def _replace_in_paragraph(para) -> None:
        nonlocal applied
        full_text = para.text
        updated = full_text
        for exact_text, replacement in rules:
            count = updated.count(exact_text)
            if count > 0:
                updated = updated.replace(exact_text, replacement)
                applied += count
        if updated != full_text:
            para.text = updated

    for para in document.paragraphs:
        _replace_in_paragraph(para)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    _replace_in_paragraph(para)

    out_buf = io.BytesIO()
    document.save(out_buf)
    return out_buf.getvalue(), applied, 1


def create_redacted_document_copy(
    db: Session,
    *,
    user: User,
    document_id: str,
    payload: PIIRedactRequest,
    settings: Settings,
    encryption_service: FileEncryptionService,
    ip_address: str | None,
) -> tuple[Document, Document, ProcessingJob, int]:
    """Produce a separate encrypted redacted document copy; never modify the original."""
    orig_doc, plaintext, ext = _decrypt_owned_document_bytes(
        db,
        user_id=user.id,
        document_id=document_id,
        encryption_service=encryption_service,
    )

    rules: list[tuple[str, str]] = []
    seen_texts: set[str] = set()
    for item in payload.redactions:
        text_val = item.exact_text.strip()
        if not text_val or text_val in seen_texts:
            continue
        seen_texts.add(text_val)
        replacement = (
            item.replacement.strip()
            if item.replacement and item.replacement.strip()
            else _DEFAULT_REPLACEMENT[item.category]
        )
        rules.append((text_val, replacement))

    if not rules:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Select at least one non-empty finding to redact.",
        )

    if ext == "pdf":
        redacted_bytes, applied_count, page_count = _redact_pdf_bytes(plaintext, rules)
    else:
        redacted_bytes, applied_count, page_count = _redact_docx_bytes(plaintext, rules)

    if applied_count == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="None of the selected PII strings were found in the document.",
        )

    orig_path = Path(orig_doc.original_filename)
    redacted_display_name = f"{orig_path.stem}_redacted{orig_path.suffix or f'.{ext}'}"[:250]

    new_doc_id = str(uuid4())
    internal_filename = f"{uuid4()}.enc"
    storage_path = resolve_safe_storage_path(
        Path(settings.upload_dir),
        user.id,
        internal_filename,
    )
    storage_path.parent.mkdir(parents=True, exist_ok=True)
    aad = f"{user.id}:{new_doc_id}".encode()
    storage_path.write_bytes(encryption_service.encrypt(redacted_bytes, aad=aad))

    sha256_digest = hashlib.sha256(redacted_bytes).hexdigest()
    redacted_doc = Document(
        id=new_doc_id,
        user_id=user.id,
        filename=internal_filename,
        original_filename=redacted_display_name,
        content_type=orig_doc.content_type,
        file_size_bytes=len(redacted_bytes),
        sha256_hash=sha256_digest,
        storage_path=str(storage_path),
        status="uploaded",
        page_count=page_count,
    )
    job = ProcessingJob(
        user_id=user.id,
        document_id=new_doc_id,
        job_type="ingest",
        status="uploaded",
        progress_pct=5,
    )
    db.add(redacted_doc)
    db.flush()
    db.add(job)
    append_audit_log(
        db,
        user_id=user.id,
        action="document.pii_redacted_copy",
        resource_type="document",
        resource_id=new_doc_id,
        ip_address=ip_address,
        metadata={
            "source_document_id": orig_doc.id,
            "applied_redactions_count": applied_count,
        },
    )

    try:
        db.commit()
    except Exception:
        storage_path.unlink(missing_ok=True)
        db.rollback()
        raise

    db.refresh(redacted_doc)
    db.refresh(job)
    return orig_doc, redacted_doc, job, applied_count

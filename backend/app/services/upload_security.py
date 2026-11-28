"""Upload validation, magic-byte inspection, path safety, and safe document parsing."""

import io
import re
import zipfile
from pathlib import Path

import docx
import fitz
from docx.opc.exceptions import PackageNotFoundError
from fastapi import HTTPException, status

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_MIME_BY_EXTENSION: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    },
}

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_XSS_META_CHARS_RE = re.compile(r"[<>\"'`]")
_WHITESPACE_RE = re.compile(r"\s+")
_SAFE_UUID_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def validate_and_sanitize_filename(raw_filename: str | None) -> tuple[str, str]:
    """Reject path traversal attempts and return (sanitized_filename, extension)."""
    if not raw_filename or not raw_filename.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required.",
        )

    lower_raw = raw_filename.lower()
    if (
        "\x00" in raw_filename
        or "/" in raw_filename
        or "\\" in raw_filename
        or ".." in raw_filename
        or "%2e" in lower_raw
        or "%2f" in lower_raw
        or "%5c" in lower_raw
        or "%00" in lower_raw
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename: path traversal characters are not allowed.",
        )

    cleaned = _CONTROL_CHARS_RE.sub("", raw_filename)
    cleaned = _XSS_META_CHARS_RE.sub("", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    if not cleaned or cleaned in {".", ".."}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is invalid.",
        )

    suffix = Path(cleaned).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Only .pdf and .docx files are allowed.",
        )

    if len(cleaned) > 200:
        stem = Path(cleaned).stem[: 200 - len(suffix)]
        cleaned = f"{stem}{suffix}"

    return cleaned, suffix


def sanitize_rename_filename(new_name: str, expected_extension: str) -> str:
    """Validate and sanitize a user-supplied display filename for renaming."""
    trimmed = new_name.strip()
    if not trimmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New filename cannot be empty.",
        )
    if "\x00" in trimmed or "/" in trimmed or "\\" in trimmed or ".." in trimmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename: path characters are not allowed.",
        )

    cleaned = _CONTROL_CHARS_RE.sub("", trimmed)
    cleaned = _XSS_META_CHARS_RE.sub("", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    if not cleaned.lower().endswith(expected_extension.lower()):
        stem = Path(cleaned).stem if Path(cleaned).suffix else cleaned
        cleaned = f"{stem}{expected_extension}"

    if len(cleaned) > 200:
        stem = Path(cleaned).stem[: 200 - len(expected_extension)]
        cleaned = f"{stem}{expected_extension}"

    return cleaned


def resolve_safe_storage_path(
    upload_root: Path,
    user_id: str,
    internal_filename: str,
) -> Path:
    """Resolve storage path strictly confined inside upload_root."""
    if not _SAFE_UUID_SEGMENT_RE.match(user_id) or not _SAFE_UUID_SEGMENT_RE.match(
        internal_filename
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage path component.",
        )

    root_resolved = upload_root.resolve()
    candidate = (root_resolved / user_id / internal_filename).resolve()
    if not candidate.is_relative_to(root_resolved):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Path traversal detected.",
        )
    return candidate


def validate_mime_and_magic_bytes(
    extension: str,
    content_type: str | None,
    data: bytes,
) -> str:
    """Verify MIME type and file magic-byte signature match the allowed extension."""
    normalized_mime = (content_type or "").split(";", 1)[0].strip().lower()
    allowed_mimes = ALLOWED_MIME_BY_EXTENSION[extension]
    if normalized_mime not in allowed_mimes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MIME type '{normalized_mime or 'unknown'}' does not match {extension}.",
        )

    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if extension == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File signature does not match a valid PDF document.",
            )
        if zipfile.is_zipfile(io.BytesIO(data)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Rejected polyglot PDF/ZIP payload.",
            )
        head_lower = data[:512].lower()
        if b"<script" in head_lower or b"<html" in head_lower:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Rejected PDF containing embedded HTML/script header.",
            )
    elif extension == ".docx":
        if not data.startswith(b"PK\x03\x04"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File signature does not match a valid DOCX archive.",
            )
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
                for member_name in names:
                    if member_name.startswith("/") or ".." in member_name:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Rejected DOCX archive with unsafe member path.",
                        )
                    if member_name.lower().endswith("vbaproject.bin"):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Macro-enabled DOCX files are not permitted.",
                        )
                if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="ZIP archive is not a valid DOCX document.",
                    )
        except zipfile.BadZipFile as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded DOCX archive is corrupted.",
            ) from exc

    return normalized_mime


def parse_document_safely(extension: str, data: bytes) -> int | None:
    """Safely parse PDF or DOCX in memory without executing content or logging text."""
    if extension == ".pdf":
        try:
            with fitz.open(stream=data, filetype="pdf") as pdf_doc:
                page_count = pdf_doc.page_count
                if page_count < 1:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail="PDF document contains zero pages.",
                    )
                return page_count
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Corrupted or unreadable PDF document.",
            ) from exc

    if extension == ".docx":
        try:
            doc = docx.Document(io.BytesIO(data))
            _ = len(doc.paragraphs)
            return None
        except (PackageNotFoundError, zipfile.BadZipFile, ValueError, KeyError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Corrupted or unreadable DOCX document.",
            ) from exc

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported document extension.",
    )

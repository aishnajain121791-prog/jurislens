"""Legal-text cleaning: header/footer removal, line-break repair, whitespace normalization."""

import re
from collections import Counter

from app.rag.extractor import PageText

_STANDALONE_PAGE_NUM_RE = re.compile(
    r"^(?:page\s+\d+(?:\s+of\s+\d+)?|[-–—]?\s*\d+\s*[-–—]?)$",
    re.IGNORECASE,
)
_HYPHEN_WRAP_RE = re.compile(r"([A-Za-z])-\n([a-z])")
_SOFT_BREAK_RE = re.compile(r"(?<![.!?:;])\n(?=[a-z(])")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_NUM_NORMALIZE_RE = re.compile(r"\d+")


def _normalize_edge_line(line: str) -> str:
    return _NUM_NORMALIZE_RE.sub("#", line.strip().lower())


def _detect_repeated_edges(pages: list[PageText]) -> set[str]:
    """Detect repeated header/footer templates across multi-page documents."""
    if len(pages) < 3:
        return set()

    threshold = max(3, int(len(pages) * 0.6))
    top_counts: Counter[str] = Counter()
    bottom_counts: Counter[str] = Counter()

    for page in pages:
        lines = [line.strip() for line in page.text.splitlines() if line.strip()]
        if not lines:
            continue
        top_norm = _normalize_edge_line(lines[0])
        bottom_norm = _normalize_edge_line(lines[-1])
        if len(top_norm) <= 100:
            top_counts[top_norm] += 1
        if len(bottom_norm) <= 100:
            bottom_counts[bottom_norm] += 1

    repeated = {k for k, v in top_counts.items() if v >= threshold}
    repeated.update(k for k, v in bottom_counts.items() if v >= threshold)
    return repeated


def _clean_single_page(text: str, repeated_edges: set[str]) -> str:
    lines = text.splitlines()
    filtered: list[str] = []

    for idx, raw_line in enumerate(lines):
        stripped = raw_line.strip()
        if not stripped:
            filtered.append("")
            continue
        if _STANDALONE_PAGE_NUM_RE.match(stripped):
            continue
        is_edge = idx <= 1 or idx >= len(lines) - 2
        if is_edge and _normalize_edge_line(stripped) in repeated_edges:
            continue
        filtered.append(_MULTI_SPACE_RE.sub(" ", stripped))

    joined = "\n".join(filtered)
    joined = _HYPHEN_WRAP_RE.sub(r"\1\2", joined)
    joined = _SOFT_BREAK_RE.sub(" ", joined)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()


def clean_extracted_pages(pages: list[PageText]) -> list[PageText]:
    """Clean extracted pages while preserving legal clauses and numbering."""
    repeated_edges = _detect_repeated_edges(pages)
    return [
        PageText(
            page_number=page.page_number,
            text=_clean_single_page(page.text, repeated_edges),
            used_ocr=page.used_ocr,
        )
        for page in pages
    ]

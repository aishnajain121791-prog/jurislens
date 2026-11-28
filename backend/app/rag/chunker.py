"""Section- and clause-aware legal document chunker with overlap and span metadata."""

import re
from dataclasses import dataclass

from app.rag.extractor import PageText

_ARTICLE_HEADING_RE = re.compile(
    r"^(?:ARTICLE|SECTION|EXHIBIT|SCHEDULE|ANNEX)\s+[A-Z0-9IVX]+(?:\s*[:.\-–—]\s*.*)?$",
    re.IGNORECASE,
)
_NUMBERED_HEADING_RE = re.compile(
    r"^(\d+(?:\.\d+)*)\.\s+([A-Z][A-Za-z0-9 ,/&()'\"-]{2,80})$"
)
_ALL_CAPS_HEADING_RE = re.compile(r"^[A-Z][A-Z0-9 ,/&()'\"-]{3,80}$")
_CLAUSE_PREFIX_RE = re.compile(
    r"^(?:Section|Clause|Article)?\s*(\d+(?:\.\d+)+|\d+\.|\([a-z]+\)|\([ivxlcdm]+\))\s+",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?;])\s+(?=[A-Z0-9(\[])")


@dataclass(frozen=True)
class ChunkRecord:
    """Self-contained chunk with positional and structural metadata."""

    chunk_index: int
    page_start: int
    page_end: int
    section_heading: str | None
    clause_number: str | None
    content: str
    token_count: int
    char_start: int
    char_end: int


@dataclass(frozen=True)
class _Block:
    text: str
    page_number: int
    char_start: int
    char_end: int
    is_heading: bool
    heading_text: str | None
    clause_number: str | None


def detect_section_heading(line: str) -> str | None:
    """Identify whether a block/line is a legal section heading."""
    stripped = line.strip()
    if not stripped or len(stripped) > 110:
        return None
    if _ARTICLE_HEADING_RE.match(stripped):
        return stripped
    numbered = _NUMBERED_HEADING_RE.match(stripped)
    if numbered and not stripped.endswith("."):
        return stripped
    if _ALL_CAPS_HEADING_RE.match(stripped) and any(ch.isalpha() for ch in stripped):
        return stripped
    return None


def detect_clause_number(text: str) -> str | None:
    """Extract leading clause numbering if present (e.g. '1.1', '2.', '(a)')."""
    match = _CLAUSE_PREFIX_RE.match(text.strip())
    if match:
        return match.group(1).rstrip(".")
    return None


def _build_blocks(pages: list[PageText]) -> list[_Block]:
    blocks: list[_Block] = []
    cursor = 0

    for page in pages:
        if not page.text.strip():
            continue
        raw_paragraphs = [p.strip() for p in re.split(r"\n\s*\n", page.text) if p.strip()]
        for para in raw_paragraphs:
            lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
            # Split leading heading line from following body lines so heading tracks cleanly
            if len(lines) > 1 and detect_section_heading(lines[0]) is not None:
                heading_line = lines[0]
                body_text = "\n".join(lines[1:])
                blocks.append(
                    _Block(
                        text=heading_line,
                        page_number=page.page_number,
                        char_start=cursor,
                        char_end=cursor + len(heading_line),
                        is_heading=True,
                        heading_text=heading_line,
                        clause_number=detect_clause_number(heading_line),
                    )
                )
                cursor += len(heading_line) + 2
                blocks.append(
                    _Block(
                        text=body_text,
                        page_number=page.page_number,
                        char_start=cursor,
                        char_end=cursor + len(body_text),
                        is_heading=False,
                        heading_text=None,
                        clause_number=detect_clause_number(body_text),
                    )
                )
                cursor += len(body_text) + 2
            else:
                heading = detect_section_heading(para)
                blocks.append(
                    _Block(
                        text=para,
                        page_number=page.page_number,
                        char_start=cursor,
                        char_end=cursor + len(para),
                        is_heading=heading is not None,
                        heading_text=heading,
                        clause_number=detect_clause_number(para),
                    )
                )
                cursor += len(para) + 2

    return blocks


def _split_oversized_text(
    text: str,
    *,
    max_chars: int,
    overlap_chars: int,
) -> list[tuple[str, int, int]]:
    """Recursively split an oversized clause on sentence then word boundaries."""
    if len(text) <= max_chars:
        return [(text, 0, len(text))]

    sentences = _SENTENCE_SPLIT_RE.split(text)
    if len(sentences) > 1:
        pieces: list[tuple[str, int, int]] = []
        current = ""
        current_start = 0
        offset = 0
        for sent in sentences:
            idx = text.find(sent, offset)
            if not current:
                current = sent
                current_start = idx
            elif len(current) + 1 + len(sent) <= max_chars:
                current = f"{current} {sent}"
            else:
                pieces.append((current, current_start, current_start + len(current)))
                overlap_slice = current[-overlap_chars:] if overlap_chars > 0 else ""
                if overlap_slice and not overlap_slice.startswith(" "):
                    space_idx = overlap_slice.find(" ")
                    overlap_slice = overlap_slice[space_idx + 1 :] if space_idx != -1 else ""
                if overlap_slice and len(overlap_slice) + 1 + len(sent) <= max_chars:
                    current = f"{overlap_slice} {sent}".strip()
                    current_start = max(0, idx - len(overlap_slice) - 1)
                else:
                    current = sent
                    current_start = idx
            offset = idx + len(sent)
        if current:
            pieces.append((current, current_start, current_start + len(current)))

        final_pieces: list[tuple[str, int, int]] = []
        for chunk_str, c_start, c_end in pieces:
            if len(chunk_str) <= max_chars:
                final_pieces.append((chunk_str, c_start, c_end))
            else:
                for sub_str, s_start, s_end in _split_by_words(
                    chunk_str, max_chars=max_chars, overlap_chars=overlap_chars
                ):
                    final_pieces.append((sub_str, c_start + s_start, c_start + s_end))
        return final_pieces

    return _split_by_words(text, max_chars=max_chars, overlap_chars=overlap_chars)


def _split_by_words(
    text: str,
    *,
    max_chars: int,
    overlap_chars: int,
) -> list[tuple[str, int, int]]:
    words = text.split()
    pieces: list[tuple[str, int, int]] = []
    current_words: list[str] = []
    start_pos = 0
    cursor = 0

    for word in words:
        pos = text.find(word, cursor)
        candidate = " ".join([*current_words, word])
        if current_words and len(candidate) > max_chars:
            joined = " ".join(current_words)
            pieces.append((joined, start_pos, start_pos + len(joined)))
            overlap_words: list[str] = []
            acc = 0
            for prev_word in reversed(current_words):
                if acc + len(prev_word) + 1 > overlap_chars:
                    break
                overlap_words.insert(0, prev_word)
                acc += len(prev_word) + 1
            current_words = [*overlap_words, word]
            start_pos = max(0, pos - acc)
        else:
            if not current_words:
                start_pos = pos
            current_words.append(word)
        cursor = pos + len(word)

    if current_words:
        joined = " ".join(current_words)
        pieces.append((joined, start_pos, start_pos + len(joined)))
    return pieces


def chunk_legal_pages(
    pages: list[PageText],
    *,
    max_chars: int = 1600,
    overlap_chars: int = 180,
) -> list[ChunkRecord]:
    """Chunk cleaned legal pages while keeping headings and numbered clauses intact."""
    blocks = _build_blocks(pages)
    if not blocks:
        return []

    chunks: list[ChunkRecord] = []
    active_heading: str | None = None
    group: list[_Block] = []

    def _flush_group(target_group: list[_Block], heading_for_group: str | None) -> None:
        if not target_group:
            return
        combined = "\n\n".join(b.text for b in target_group)
        clause_num = next((b.clause_number for b in target_group if b.clause_number), None)
        chunks.append(
            ChunkRecord(
                chunk_index=len(chunks),
                page_start=target_group[0].page_number,
                page_end=target_group[-1].page_number,
                section_heading=heading_for_group,
                clause_number=clause_num,
                content=combined,
                token_count=len(combined.split()),
                char_start=target_group[0].char_start,
                char_end=target_group[-1].char_end,
            )
        )

    for block in blocks:
        if block.is_heading:
            # Flush previous section before starting new heading so headings anchor their chunks
            if group and not all(b.is_heading for b in group):
                _flush_group(group, active_heading)
                group = []
            active_heading = block.heading_text
            group.append(block)
            continue

        if len(block.text) > max_chars:
            if group:
                _flush_group(group, active_heading)
                group = []
            for sub_str, rel_start, rel_end in _split_oversized_text(
                block.text,
                max_chars=max_chars,
                overlap_chars=overlap_chars,
            ):
                chunks.append(
                    ChunkRecord(
                        chunk_index=len(chunks),
                        page_start=block.page_number,
                        page_end=block.page_number,
                        section_heading=active_heading,
                        clause_number=block.clause_number,
                        content=sub_str,
                        token_count=len(sub_str.split()),
                        char_start=block.char_start + rel_start,
                        char_end=block.char_start + rel_end,
                    )
                )
            continue

        projected_len = sum(len(b.text) for b in group) + 2 * len(group) + len(block.text)
        if group and projected_len > max_chars:
            # Never split a numbered clause across groups; flush prior group first
            prev_tail = group[-1] if not group[-1].is_heading else None
            _flush_group(group, active_heading)
            group = []
            # Keep small trailing overlap when continuing within the same section
            if (
                overlap_chars > 0
                and prev_tail is not None
                and block.clause_number is None
                and len(prev_tail.text) <= overlap_chars
                and len(prev_tail.text) + 2 + len(block.text) <= max_chars
            ):
                group.append(prev_tail)

        group.append(block)

    _flush_group(group, active_heading)
    return chunks

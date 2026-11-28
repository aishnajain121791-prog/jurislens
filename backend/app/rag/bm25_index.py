"""Persistent per-user BM25 lexical index stored safely as JSON."""

import json
import re
from collections import defaultdict
from pathlib import Path
from threading import Lock
from typing import Any

from rank_bm25 import BM25Okapi

_BM25_LOCKS: dict[str, Lock] = defaultdict(Lock)
_LOCKS_GUARD = Lock()
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[0-9]+)*")


def _get_user_lock(user_id: str) -> Lock:
    with _LOCKS_GUARD:
        return _BM25_LOCKS[user_id]


def tokenize_legal_text(text: str) -> list[str]:
    """Tokenize text preserving legal section numbers such as '1.2'."""
    return _TOKEN_RE.findall(text.lower())


def _index_path(bm25_dir: Path, user_id: str) -> Path:
    return bm25_dir.resolve() / f"{user_id}.json"


def _load_entries(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _write_entries(path: Path, entries: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(entries), encoding="utf-8")
    tmp_path.replace(path)


def upsert_document_bm25(
    *,
    bm25_dir: Path,
    user_id: str,
    document_id: str,
    chunk_records: list[dict[str, Any]],
) -> None:
    """Replace BM25 entries for document_id in the user's persisted index."""
    with _get_user_lock(user_id):
        path = _index_path(bm25_dir, user_id)
        existing = _load_entries(path)
        kept = [entry for entry in existing if entry.get("document_id") != document_id]

        new_entries = [
            {
                **record,
                "tokens": tokenize_legal_text(record["content"]),
            }
            for record in chunk_records
        ]
        _write_entries(path, [*kept, *new_entries])


def delete_document_bm25(
    *,
    bm25_dir: Path | None,
    user_id: str,
    document_id: str,
) -> None:
    """Remove all BM25 entries belonging to document_id for user_id."""
    if bm25_dir is None:
        return
    with _get_user_lock(user_id):
        path = _index_path(bm25_dir, user_id)
        existing = _load_entries(path)
        if not existing:
            return
        kept = [entry for entry in existing if entry.get("document_id") != document_id]
        if not kept:
            path.unlink(missing_ok=True)
            return
        _write_entries(path, kept)


def verify_document_bm25(
    *,
    bm25_dir: Path,
    user_id: str,
    document_id: str,
    expected_count: int,
) -> bool:
    """Verify persisted BM25 JSON contains all expected chunks for document_id."""
    with _get_user_lock(user_id):
        entries = _load_entries(_index_path(bm25_dir, user_id))
        doc_count = sum(
            1
            for entry in entries
            if entry.get("document_id") == document_id and entry.get("owner_id") == user_id
        )
        return doc_count == expected_count


def search_bm25(
    *,
    bm25_dir: Path,
    user_id: str,
    query: str,
    top_k: int = 10,
    document_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Search user-scoped BM25 index filtering by owner_id and document_ids before ranking."""
    allowed_doc_ids = set(document_ids) if document_ids is not None else None
    if allowed_doc_ids is not None and not allowed_doc_ids:
        return []

    with _get_user_lock(user_id):
        entries = _load_entries(_index_path(bm25_dir, user_id))

    candidates = [
        entry
        for entry in entries
        if entry.get("owner_id") == user_id
        and (allowed_doc_ids is None or entry.get("document_id") in allowed_doc_ids)
    ]
    if not candidates:
        return []

    query_tokens = tokenize_legal_text(query)
    if not query_tokens:
        return []

    corpus = [entry["tokens"] for entry in candidates]
    bm25 = BM25Okapi(corpus)
    scores = bm25.get_scores(query_tokens)
    query_token_set = set(query_tokens)

    effective_rows: list[tuple[float, dict[str, Any]]] = []
    for raw_score, entry in zip(scores, candidates, strict=True):
        val = float(raw_score)
        if val <= 0.0:
            # BM25Okapi returns <= 0 idf on 1-chunk corpora or terms in >= N/2 chunks
            overlap = len(query_token_set.intersection(entry["tokens"]))
            if overlap > 0:
                val = 0.01 * (overlap / len(query_token_set))
        if val > 0.0:
            effective_rows.append((val, entry))

    scored = sorted(
        effective_rows,
        key=lambda pair: pair[0],
        reverse=True,
    )
    return [
        {
            "chunk_id": entry["chunk_id"],
            "document_id": entry["document_id"],
            "owner_id": entry["owner_id"],
            "page_start": entry["page_start"],
            "page_end": entry["page_end"],
            "section_heading": entry["section_heading"],
            "clause_number": entry.get("clause_number"),
            "chunk_index": entry["chunk_index"],
            "char_start": entry["char_start"],
            "char_end": entry["char_end"],
            "content": entry.get("content", ""),
            "score": float(score),
        }
        for score, entry in scored[:top_k]
    ]

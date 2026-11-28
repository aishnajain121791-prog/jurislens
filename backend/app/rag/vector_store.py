"""Persistent FAISS vector store partitioned by owner_id."""

import json
from collections import defaultdict
from pathlib import Path
from threading import Lock
from typing import Any

import faiss
import numpy as np

_USER_LOCKS: dict[str, Lock] = defaultdict(Lock)
_LOCKS_GUARD = Lock()


def _get_user_lock(user_id: str) -> Lock:
    with _LOCKS_GUARD:
        return _USER_LOCKS[user_id]


def _user_store_dir(base_dir: Path, user_id: str) -> Path:
    return base_dir.resolve() / user_id


def _load_user_store(
    user_dir: Path,
) -> tuple[faiss.IndexFlatIP | None, list[dict[str, Any]]]:
    index_path = user_dir / "index.faiss"
    meta_path = user_dir / "metadata.json"
    if not index_path.is_file() or not meta_path.is_file():
        return None, []
    index = faiss.read_index(str(index_path))
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    return index, metadata


def _write_user_store(
    user_dir: Path,
    index: faiss.IndexFlatIP,
    metadata: list[dict[str, Any]],
) -> None:
    user_dir.mkdir(parents=True, exist_ok=True)
    tmp_index = user_dir / "index.faiss.tmp"
    tmp_meta = user_dir / "metadata.json.tmp"
    faiss.write_index(index, str(tmp_index))
    tmp_meta.write_text(json.dumps(metadata), encoding="utf-8")
    tmp_index.replace(user_dir / "index.faiss")
    tmp_meta.replace(user_dir / "metadata.json")


def upsert_document_vectors(
    *,
    vector_store_dir: Path,
    user_id: str,
    document_id: str,
    chunk_metadata: list[dict[str, Any]],
    embeddings: np.ndarray,
) -> None:
    """Replace any existing vectors for document_id and persist the updated FAISS index."""
    if len(chunk_metadata) != len(embeddings):
        raise ValueError("chunk_metadata length must match embeddings row count.")
    if len(embeddings) == 0:
        return

    vectors = np.ascontiguousarray(embeddings, dtype=np.float32)
    dim = vectors.shape[1]

    with _get_user_lock(user_id):
        user_dir = _user_store_dir(vector_store_dir, user_id)
        existing_index, existing_meta = _load_user_store(user_dir)

        kept_vectors: list[np.ndarray] = []
        kept_meta: list[dict[str, Any]] = []
        if existing_index is not None and existing_index.ntotal > 0:
            if existing_index.d != dim:
                raise ValueError(
                    f"Embedding dimension mismatch: existing {existing_index.d}, new {dim}."
                )
            for idx, meta in enumerate(existing_meta):
                if meta.get("document_id") != document_id:
                    kept_vectors.append(existing_index.reconstruct(idx))
                    kept_meta.append(meta)

        new_index = faiss.IndexFlatIP(dim)
        if kept_vectors:
            new_index.add(np.ascontiguousarray(np.vstack(kept_vectors), dtype=np.float32))
        new_index.add(vectors)
        combined_meta = [*kept_meta, *chunk_metadata]
        _write_user_store(user_dir, new_index, combined_meta)


def delete_document_vectors(
    *,
    user_id: str,
    document_id: str,
    vector_store_dir: Path | None = None,
) -> None:
    """Remove all vector entries for a deleted or re-processed user document."""
    if vector_store_dir is None:
        return

    with _get_user_lock(user_id):
        user_dir = _user_store_dir(vector_store_dir, user_id)
        existing_index, existing_meta = _load_user_store(user_dir)
        if existing_index is None:
            return

        kept_vectors: list[np.ndarray] = []
        kept_meta: list[dict[str, Any]] = []
        for idx, meta in enumerate(existing_meta):
            if meta.get("document_id") != document_id:
                kept_vectors.append(existing_index.reconstruct(idx))
                kept_meta.append(meta)

        if not kept_meta:
            (user_dir / "index.faiss").unlink(missing_ok=True)
            (user_dir / "metadata.json").unlink(missing_ok=True)
            return

        rebuilt = faiss.IndexFlatIP(existing_index.d)
        rebuilt.add(np.ascontiguousarray(np.vstack(kept_vectors), dtype=np.float32))
        _write_user_store(user_dir, rebuilt, kept_meta)


def verify_document_vectors(
    *,
    vector_store_dir: Path,
    user_id: str,
    document_id: str,
    expected_count: int,
) -> bool:
    """Reload persisted FAISS index from disk and verify expected chunk vectors exist."""
    with _get_user_lock(user_id):
        user_dir = _user_store_dir(vector_store_dir, user_id)
        index, metadata = _load_user_store(user_dir)
        if index is None or index.ntotal != len(metadata):
            return False
        doc_count = sum(
            1
            for meta in metadata
            if meta.get("document_id") == document_id and meta.get("owner_id") == user_id
        )
        return doc_count == expected_count


def search_vectors(
    *,
    vector_store_dir: Path,
    user_id: str,
    query_embedding: np.ndarray,
    top_k: int = 10,
    document_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Query user-partitioned FAISS index with owner_id and document_ids filter before ranking."""
    allowed_doc_ids = set(document_ids) if document_ids is not None else None
    if allowed_doc_ids is not None and not allowed_doc_ids:
        return []

    with _get_user_lock(user_id):
        user_dir = _user_store_dir(vector_store_dir, user_id)
        index, metadata = _load_user_store(user_dir)
        if index is None or index.ntotal == 0:
            return []

        eligible_ids = [
            idx
            for idx, meta in enumerate(metadata)
            if meta.get("owner_id") == user_id
            and (allowed_doc_ids is None or meta.get("document_id") in allowed_doc_ids)
        ]
        if not eligible_ids:
            return []

        q = np.ascontiguousarray(query_embedding.reshape(1, -1), dtype=np.float32)
        k = min(top_k, len(eligible_ids))
        selector = faiss.IDSelectorBatch(np.asarray(eligible_ids, dtype=np.int64))
        params = faiss.SearchParameters(sel=selector)
        scores, indices = index.search(q, k, params=params)

        results: list[dict[str, Any]] = []
        for score, idx in zip(scores[0], indices[0], strict=True):
            if idx < 0 or idx >= len(metadata):
                continue
            meta = metadata[idx]
            results.append({**meta, "score": float(score)})
        return results

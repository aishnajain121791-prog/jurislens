"""Pytest fixtures providing isolated SQLite DB, storage, embedder, reranker, and LLM."""

import base64
import hashlib
import os
from collections.abc import Generator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db
from app.core.deps import (
    get_email_sender,
    get_embedder_dep,
    get_llm_client_dep,
    get_reranker_dep,
    get_session_factory,
)
from app.main import create_app
from app.models import Base
from app.rag.llm import MissingAPIKeyError, StructuredAnswerPayload
from app.services.rate_limit import reset_all_rate_limiters


class CSRFTestClient(TestClient):
    """TestClient helper that mimics browser double-submit X-CSRF-Token header."""

    def request(self, method: str, url: str, **kwargs):
        upper = method.upper()
        if upper in {"POST", "PUT", "PATCH", "DELETE"}:
            headers = dict(kwargs.get("headers") or {})
            has_header = any(k.lower() == "x-csrf-token" for k in headers)
            csrf_cookie = self.cookies.get("jurislens_csrf")
            if not has_header and csrf_cookie:
                headers["X-CSRF-Token"] = csrf_cookie
                kwargs["headers"] = headers
        return super().request(method, url, **kwargs)


class CapturingEmailSender:
    """In-memory email sender for verifying reset and verification links in tests."""

    def __init__(self) -> None:
        self.verification_links: list[tuple[str, str]] = []
        self.reset_links: list[tuple[str, str]] = []

    def send_verification_email(self, recipient_email: str, verify_url: str) -> None:
        self.verification_links.append((recipient_email, verify_url))

    def send_password_reset_email(self, recipient_email: str, reset_url: str) -> None:
        self.reset_links.append((recipient_email, reset_url))


class DeterministicTestEmbedder:
    """Fast deterministic L2-normalized embedder for unit tests."""

    model_name = "test-deterministic-128d"

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        dim = 128
        rows: list[np.ndarray] = []
        for text in texts:
            vec = np.zeros(dim, dtype=np.float32)
            for token in text.lower().split():
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:2], "big") % dim
                vec[idx] += 1.0
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec /= norm
            else:
                vec[0] = 1.0
            rows.append(vec)
        return np.vstack(rows) if rows else np.empty((0, dim), dtype=np.float32)


class DeterministicTestReranker:
    """Content-token overlap reranker simulating cross-encoder scoring for tests."""

    model_name = "test-reranker"
    _STOPWORDS = {
        "the",
        "for",
        "and",
        "are",
        "what",
        "which",
        "this",
        "that",
        "with",
        "from",
        "into",
    }

    def score_pairs(self, query: str, passages: list[str]) -> list[float]:
        q_tokens = {
            tok.strip(".,;:?!")
            for tok in query.lower().split()
            if len(tok.strip(".,;:?!")) > 2 and tok.strip(".,;:?!") not in self._STOPWORDS
        }
        if not q_tokens:
            return [0.0 for _ in passages]
        scores: list[float] = []
        for passage in passages:
            p_tokens = {tok.strip(".,;:?!") for tok in passage.lower().split()}
            overlap = len(q_tokens & p_tokens)
            scores.append(min(1.0, overlap / max(1, min(len(q_tokens), 3))))
        return scores


class FakeLLMClient:
    """Configurable test LLM client capturing prompts and returning structured JSON."""

    model_name = "test-llm-model"

    def __init__(self, configured: bool = True) -> None:
        self.configured = configured
        self.captured_prompts: list[tuple[str, str]] = []
        self.json_responses: list[dict] = []
        self.next_payload = StructuredAnswerPayload(
            direct_answer="Delaware law governs this Agreement.",
            explanation="Document clause 3.2 specifies Delaware governing law.",
            relevant_clause_text="This Agreement is governed by the laws of Delaware.",
        )

    def is_configured(self) -> bool:
        return self.configured

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> dict:
        if not self.configured:
            raise MissingAPIKeyError("No LLM API key configured.")
        self.captured_prompts.append((system_prompt, user_prompt))
        if self.json_responses:
            return self.json_responses.pop(0)
        return {
            "direct_answer": self.next_payload.direct_answer,
            "explanation": self.next_payload.explanation,
            "relevant_clause_text": self.next_payload.relevant_clause_text,
        }

    def generate_structured_answer(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> StructuredAnswerPayload:
        if not self.configured:
            raise MissingAPIKeyError("No LLM API key configured.")
        self.captured_prompts.append((system_prompt, user_prompt))
        return self.next_payload


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Provide isolated test settings backed by temporary SQLite, storage, and indexes."""
    reset_all_rate_limiters()
    db_file = tmp_path / "test.db"
    upload_dir = tmp_path / "uploads"
    vector_dir = tmp_path / "vector_store"
    bm25_dir = tmp_path / "bm25_index"
    upload_dir.mkdir(parents=True, exist_ok=True)
    key_b64 = base64.urlsafe_b64encode(os.urandom(32)).decode("utf-8")

    return Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        max_failed_login_attempts=3,
        account_lockout_minutes=15,
        session_expire_minutes=60,
        session_cookie_secure=True,
        file_encryption_key_id="k1",
        file_encryption_key=key_b64,
        upload_dir=str(upload_dir),
        max_upload_size_mb=1,
        upload_rate_limit_count=20,
        upload_rate_limit_window_seconds=60,
        clamav_enabled=True,
        vector_store_dir=str(vector_dir),
        bm25_index_dir=str(bm25_dir),
        chunk_max_chars=450,
        chunk_overlap_chars=60,
        retrieval_confidence_threshold=0.25,
    )


@pytest.fixture
def db_session_factory(test_settings: Settings) -> Generator[sessionmaker[Session], None, None]:
    """Create schema on a fresh temporary SQLite DB and yield a sessionmaker."""
    engine = create_db_engine(test_settings.database_url)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def email_capture() -> CapturingEmailSender:
    """Capture verification and password reset emails emitted during tests."""
    return CapturingEmailSender()


@pytest.fixture
def test_embedder() -> DeterministicTestEmbedder:
    """Provide deterministic in-memory embedder for pipeline tests."""
    return DeterministicTestEmbedder()


@pytest.fixture
def test_reranker() -> DeterministicTestReranker:
    """Provide deterministic reranker for retrieval tests."""
    return DeterministicTestReranker()


@pytest.fixture
def test_llm() -> FakeLLMClient:
    """Provide fake structured LLM client capturing grounded prompts."""
    return FakeLLMClient(configured=True)


@pytest.fixture
def app_instance(
    test_settings: Settings,
    db_session_factory: sessionmaker[Session],
    email_capture: CapturingEmailSender,
    test_embedder: DeterministicTestEmbedder,
    test_reranker: DeterministicTestReranker,
    test_llm: FakeLLMClient,
):
    """Build configured FastAPI application for tests."""
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        session = db_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_email_sender] = lambda: email_capture
    app.dependency_overrides[get_session_factory] = lambda: db_session_factory
    app.dependency_overrides[get_embedder_dep] = lambda: test_embedder
    app.dependency_overrides[get_reranker_dep] = lambda: test_reranker
    app.dependency_overrides[get_llm_client_dep] = lambda: test_llm
    return app


@pytest.fixture
def client(app_instance) -> Generator[TestClient, None, None]:
    """FastAPI TestClient configured over HTTPS so Secure cookies round-trip."""
    with CSRFTestClient(app_instance, base_url="https://testserver") as test_client:
        yield test_client

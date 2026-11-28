"""Application configuration loaded from environment variables."""

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_ENV_PATH = BACKEND_DIR.parent / ".env"


class Settings(BaseSettings):
    """Runtime settings for the Legal Document Intelligence API."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_PATH) if ROOT_ENV_PATH.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Legal Document Intelligence System"
    app_env: str = "development"
    app_version: str = "0.1.0"
    api_prefix: str = "/api"
    log_level: str = "INFO"

    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    frontend_base_url: str = "http://127.0.0.1:5173"

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'legal_doc_intel.db').as_posix()}"

    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    session_cookie_name: str = "jurislens_session"
    csrf_cookie_name: str = "jurislens_csrf"
    session_cookie_secure: bool = True
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    session_expire_minutes: int = 60 * 24 * 7  # 7 days
    enable_hsts: bool = True
    max_request_body_bytes: int = 2 * 1024 * 1024
    auth_rate_limit_count: int = 20
    auth_rate_limit_window_seconds: int = 60
    chat_rate_limit_count: int = 30
    chat_rate_limit_window_seconds: int = 60
    search_rate_limit_count: int = 60
    search_rate_limit_window_seconds: int = 60
    max_failed_login_attempts: int = 5
    account_lockout_minutes: int = 15
    password_reset_expire_minutes: int = 30
    email_verification_expire_hours: int = 24

    file_encryption_key_id: str = "k1"
    file_encryption_key: str = ""
    file_encryption_legacy_keys: str = ""
    upload_dir: str = str((BACKEND_DIR / "uploads").as_posix())
    max_upload_size_mb: int = 25
    upload_rate_limit_count: int = 20
    upload_rate_limit_window_seconds: int = 60
    clamav_enabled: bool = False
    retention_cleanup_interval_seconds: int = 3600
    allow_admin_break_glass_content_access: bool = False

    embedding_model: str = "all-MiniLM-L6-v2"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    llm_provider: Literal["gemini", "openai"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    retrieval_top_k: int = 20
    rerank_top_n: int = 5
    retrieval_confidence_threshold: float = 0.20
    vector_store_dir: str = str((BACKEND_DIR / "data" / "vector_store").as_posix())
    bm25_index_dir: str = str((BACKEND_DIR / "data" / "bm25_index").as_posix())
    chunk_max_chars: int = 1600
    chunk_overlap_chars: int = 180
    ocr_min_chars_per_page: int = 40
    tesseract_cmd: str = ""

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Parse comma-separated CORS origins from env strings."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        """Reject placeholder or weak secret keys when APP_ENV=production."""
        if self.app_env == "production":
            lowered = self.secret_key.strip().lower()
            if not lowered or "change-me" in lowered or len(lowered) < 32:
                raise ValueError(
                    "Production deployment requires a strong SECRET_KEY (>= 32 chars) in .env."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()

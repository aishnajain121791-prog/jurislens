# Security Architecture & Policy — JurisLens (Legal Document Intelligence System)

JurisLens is an informational legal-document analysis and RAG research portfolio application.
It does not provide legal advice, and **nothing in this repository or documentation claims compliance with any legal, privacy, or security regulation** (such as GDPR, HIPAA, SOC 2, ISO 27001, or PCI-DSS).

---

## 1. Security Architecture Overview

JurisLens follows a split React SPA (`frontend/`) and FastAPI REST/SSE API (`backend/`) architecture backed by SQLite, encrypted local object storage, FAISS vector partitions, and per-user BM25 lexical indexes:

- **Explicit CORS Allowlist**: `CORSMiddleware` only permits origins configured in `CORS_ORIGINS`, credentials enabled for cookie auth, explicit HTTP methods (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`), and explicit headers (`Accept`, `Content-Type`, `X-CSRF-Token`).
- **HTTP Security Headers (`SecurityHeadersMiddleware`)**: Applies `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin`, `X-Frame-Options: DENY` (with `frame-ancestors` restricted to `CORS_ORIGINS` only on inline PDF viewer streams), strict `Content-Security-Policy` (`script-src 'self'`, `object-src 'none'`), and HSTS (`Strict-Transport-Security`) on HTTPS / production.
- **Global Request Size Limits (`RequestSizeLimitMiddleware`)**: Bounds JSON/API payloads (`MAX_REQUEST_BODY_BYTES`, default 2 MiB) and upload payloads (`MAX_UPLOAD_SIZE_MB`) before downstream handlers execute.
- **Sliding-Window Rate Limiting**: Dedicated in-memory rate limiters guard authentication (`auth_rate_limiter`), document ingestion (`upload_rate_limiter`), RAG chat & assistant workflows (`chat_rate_limiter`), and search (`search_rate_limiter`), emitting `429 Too Many Requests` + `Retry-After` and recording `security.rate_limit_exceeded` audit records.
- **Safe Production Error Responses**: Global handlers prevent stack traces, SQL errors, or filesystem paths from escaping unhandled 500s (`An internal server error occurred.` with a correlation ID).

---

## 2. Authentication & Session Design

- **Password Hashing**: Argon2id via `pwdlib` with minimum strength validation (length, mixed case, digit, special character, and no email local-part reuse).
- **Server-Side Cookie Sessions**: Opaque random session tokens hashed with SHA-256 before database storage (`sessions` table). Session cookies are `HttpOnly`, `SameSite=Lax` (configurable), and `Secure` (no tokens in `localStorage` or `sessionStorage`).
- **CSRF Defense (`CSRFMiddleware`)**: Cookie-authenticated state-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) enforce `Origin` / `Referer` validation against trusted origins plus double-submit cookie verification (`jurislens_csrf` cookie matched in constant time against `X-CSRF-Token`).
- **Account Protection**: Failed-login tracking (`login_history`), configurable temporary lockout (`MAX_FAILED_LOGIN_ATTEMPTS`, `ACCOUNT_LOCKOUT_MINUTES`), single-use expiring hashed password-reset and email-verification tokens, optional RFC 6238 TOTP 2FA (`pyotp`), active session inspection/revocation, and password change with automatic revocation of other sessions.
- **Role-Based Access Control**: `user` and `admin` roles enforced server-side via `get_current_user` and `require_admin`.

---

## 3. Data Protection & RAG Trust Boundaries

- **Strict Multi-Tenant Isolation**: Every SQLAlchemy query over documents, chunks, summaries, clauses, risk indicators, comparisons, conversations, messages, settings, and sessions filters explicitly by `owner_id` / `user_id` inside the DB query (`404 Not Found` on cross-owner access). FAISS vector stores (`data/vector_store/<user_id>/`) and BM25 indexes (`data/bm25_index/<user_id>.json`) are partitioned and double-checked by `owner_id` inside retrieval before ranking.
- **Encryption at Rest**:
  - Uploaded PDFs and DOCX files are validated via extension allowlists, MIME headers, magic-byte signatures, polyglot/ZipSlip/macro checks, safe parsing, and optional ClamAV scanning, then encrypted using **AES-256-GCM** with random 96-bit nonces and per-document AAD (`<user_id>:<document_id>`), supporting key rotation via `FILE_ENCRYPTION_KEY_ID` + `FILE_ENCRYPTION_LEGACY_KEYS`.
  - User-configured LLM API keys (`GEMINI_API_KEY`, `OPENAI_API_KEY`) saved in Settings are encrypted server-side using AES-256-GCM before storage and are never returned to the browser.
- **Untrusted Document Prompt-Injection Defense**:
  - Retrieved document text is treated strictly as untrusted data wrapped in `<BEGIN_UNTRUSTED_DOCUMENT_EVIDENCE>` / `<END_UNTRUSTED_DOCUMENT_EVIDENCE>` delimiters.
  - `guard_untrusted_chunk` detects and neutralizes instruction-override patterns and flags affected citations (`injection_flagged=true`).
  - Citations are built exclusively on the server from retrieved chunk metadata; extracted quotes and clauses are verified verbatim against chunk text.
- **Zero-Logging Guarantee**: Passwords, session tokens, API keys, and document contents are never written to logs; `SensitiveDataLogFilter` scrubs bearer tokens, API keys, passwords, and cookie values from log output.
- **Tamper-Evident Audit Logs & Admin Privacy Boundary**:
  - Audit records in `audit_logs` are linked sequentially via SHA-256 hash chaining (`sequence_number`, `prev_hash`, `entry_hash`) and verifiable via `GET /api/admin/audit-logs/verify`.
  - Admin access to user document content is **blocked by default** (`ALLOW_ADMIN_BREAK_GLASS_CONTENT_ACCESS=false`), returning `403 Forbidden` and writing a hash-chained audit record for any attempt.
- **Optional PII Detection & Separate Redacted Copies**: Pattern-based detection requires user review before generating a brand-new encrypted redacted PDF/DOCX copy, never modifying the original document.
- **Automated Retention & Cascading Deletion**: Configurable document/conversation retention sweeps (`retention_scheduler_loop`) and full cascading account deletion remove encrypted files, FAISS/BM25 indexes, and database rows.

---

## 4. Known Limitations

1. **Single-Node In-Memory Rate Limiting**: Sliding-window rate limiters reside in process memory; deploying multiple backend workers or replicas requires moving buckets to a shared store such as Redis.
2. **SQLite Write Concurrency**: Default SQLite storage serializes concurrent writes (including hash-chained audit inserts). High-concurrency production deployments should migrate to PostgreSQL with row/advisory locking.
3. **Pattern-Based PII Detection**: Regex and Luhn-based PII scanning can miss unstructured contextual PII or produce false positives; human review is mandatory before creating redacted copies.
4. **External LLM Provider Boundary**: When configured with a cloud Gemini or OpenAI API key, retrieved snippets sent for inference leave local infrastructure according to the chosen provider's API terms.
5. **Local Key Management**: Encryption keys loaded from `.env` rely on host filesystem permissions rather than an external KMS/HSM.

---

## 5. Reporting a Vulnerability

Please report suspected security issues privately and responsibly rather than opening a public issue with exploit details:

1. Email or submit a private security advisory to the project maintainer with:
   - Affected endpoint, file path, or component
   - Steps to reproduce or minimal proof-of-concept
   - Potential security impact and suggested remediation (if known)
2. Allow reasonable time to investigate, patch, and validate before public disclosure.

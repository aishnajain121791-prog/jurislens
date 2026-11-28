# JurisLens — Legal Document Intelligence System

A security-hardened, RAG-based legal document analysis platform built as a B.Tech AIML portfolio project.

> **Informational Research Disclaimer:** JurisLens is an informational legal-research assistant, **not** legal advice, and does not establish an attorney-client relationship. Always consult qualified legal counsel before acting on any contract indicator, summary, or comparison.

---

## 1. Overview & Problem Statement

Contract review requires cross-referencing dense multi-page clauses, tracking obligations and payment windows, comparing revisions, and checking missing protections—all while maintaining strict confidentiality over client documents. Naive LLM wrappers introduce severe risks:

- Cross-tenant data leakage inside shared vector databases.
- Hallucinated quotes or fabricated legal citations.
- Prompt injections embedded inside untrusted uploaded contracts.
- Plaintext document storage and browser-exposed tokens/API keys.

**JurisLens** solves these challenges by combining a modular hybrid RAG pipeline (`sentence-transformers` + FAISS + BM25 + CrossEncoder reranking) with AES-256-GCM encryption at rest, server-side citation provenance, verbatim quote verification, HttpOnly/CSRF-protected sessions, and tamper-evident audit logging.

---

## 2. Objectives

1. **Zero-Hallucination Provenance:** Build citations exclusively from retrieved chunk metadata (`document_name`, `page_start..page_end`, `section_heading`), verify extracted quotes verbatim against source chunks, and abstain cleanly when retrieval confidence falls below threshold.
2. **Defense-in-Depth Multi-Tenancy:** Enforce `owner_id` filtering inside SQL queries, FAISS partitions, and BM25 indexes; treat document text strictly as untrusted data; encrypt uploaded files and user API keys at rest.
3. **Comprehensive Legal Workflows:** Deliver grounded Q&A (SSE streaming), map-reduce summarization with PDF/DOCX export, structured clause extraction, risk indicators, deterministic `difflib` + AI revision comparison, hybrid search, and user-reviewed PII redaction copies.
4. **Measurable Evaluation:** Benchmark retrieval strategies objectively over synthetic contracts with precision, recall, context relevance, latency, and out-of-scope abstention checks.

---

## 3. Core Features

- **Secure Ingestion & AES-256-GCM Encryption:** Extension allowlist (`.pdf`, `.docx`), MIME + magic-byte checks, PDF+ZIP polyglot & ZipSlip/macro rejection, safe PyMuPDF/python-docx parsing, Tesseract OCR fallback for scanned pages, duplicate SHA-256 detection, optional ClamAV hook, and AES-256-GCM encryption with versioned key rotation.
- **Background Document Pipeline:** Tracked via `processing_jobs` (`uploaded` → `extracting` → `processing` → `embedding` → `indexing` → `completed` / `failed`), removing repeated headers/footers, preserving clause boundaries, and indexing into FAISS + per-user BM25.
- **Grounded RAG Chat (`SSE`):** Query rewriting with history, hybrid RRF fusion (`dense + BM25`), `CrossEncoder` reranking, untrusted-data framing with prompt-injection neutralization, confidence abstention gate, clickable `CitationCard` → inline `PDFViewer`, regenerate, copy, and feedback.
- **Summarization & Clause Extraction:** Selectable lengths (`short`, `detailed`, `executive`), map-reduce over long documents, DB caching, PDF/DOCX export, and 14 clause types with verbatim quote verification.
- **Risk Analysis, Comparison, Search & Assistant:** 9 risk categories (`Low`/`Medium`/`High`) with lawyer questions and permanent disclaimer; side-by-side comparison separating deterministic `difflib` line diffs from AI interpretation; `semantic` / `keyword` / `hybrid` search; and 6 structured research assistant workflows.
- **Real-DB Dashboard, Settings & Security Center:** Owner-scoped DB aggregates and Recharts trends; server-side AES-256-GCM encrypted AI provider keys (never returned to frontend); retention policy & scheduled background cleanup; active session revocation, login history, TOTP 2FA, and cascading account deletion.
- **Admin Security Dashboard:** Admin-only failed-login metrics, suspicious activity alerts, rate-limit events, user management, SHA-256 hash-chained read-only audit log viewer with integrity verification, and default-blocked admin document content access (`ALLOW_ADMIN_BREAK_GLASS_CONTENT_ACCESS=false`).
- **Optional PII Detection & Separate Redacted Copy:** Regex + Luhn scanning (`email`, `phone`, `government_id`, `financial`) with mandatory user-review checklist producing a separate encrypted `_redacted` PDF/DOCX copy while keeping the original file untouched.

---

## 4. Architecture Diagram

```mermaid
flowchart TB
    Browser["React SPA (Vite / Nginx)"] -->|"HTTPS + HttpOnly Cookie + X-CSRF-Token"| Security["Middleware: CORS, CSP/HSTS, CSRF, Size Limit, Rate Limits"]
    Security --> Routers["FastAPI Routers (/api/auth, /documents, /chat, /analysis, /features, /admin)"]
    Routers --> Services["Services Layer (Auth, Ingestion, PII Redact, Retention, Audit Chain)"]
    Services --> Crypto["AES-256-GCM File & API-Key Encryption"]
    Crypto --> Storage[("Encrypted Storage (/uploads)")]
    Services --> DB[("SQLite + Alembic (Users, Sessions, Docs, Chunks, Analyses, Hash-Chained AuditLogs)")]
    Routers --> RAG["RAG Pipeline: Query Rewrite -> FAISS Dense + BM25 RRF -> CrossEncoder Rerank -> Confidence Gate"]
    RAG --> Indexes[("Owner-Partitioned FAISS & BM25 Stores")]
    RAG --> LLM["External LLM Provider (Gemini / OpenAI via env or encrypted user key)"]
```

---

## 5. Tech Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, React Router, Lucide Icons, Recharts, Vitest + React Testing Library
- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, SQLite, Argon2id (`argon2-cffi`), `pyotp`
- **Document & RAG Stack:** PyMuPDF, `python-docx`, Tesseract OCR (`pytesseract`), `sentence-transformers` (`all-MiniLM-L6-v2`), `faiss-cpu`, `rank_bm25`, CrossEncoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`), Google Gemini / OpenAI HTTP clients
- **Security & DevOps:** Ruff, Bandit, `pip-audit`, `npm audit`, Pytest, Docker & Docker Compose, GitHub Actions CI

---

## 6. Installation & Environment Setup

### Prerequisites
- Python `3.11+` (`3.12` recommended) and Node.js `20+`
- Optional: Tesseract OCR binary on `PATH` (or set `TESSERACT_CMD`) for scanned PDFs

### Step 1: Configure Environment Variables

Copy `.env.example` to `.env` and generate strong cryptographic keys:

```bash
cp .env.example .env

# Generate SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"

# Generate 32-byte URL-safe base64 FILE_ENCRYPTION_KEY
python -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Set `GEMINI_API_KEY` or `OPENAI_API_KEY` in `.env` (or per-user inside `/settings`). Note that when `APP_ENV=development` over local HTTP (`http://127.0.0.1:5173`), set `SESSION_COOKIE_SECURE=false` in `.env`; keep `SESSION_COOKIE_SECURE=true` in production behind HTTPS (see [Production Checklist](./docs/production-checklist.md)).

### Option A: Local Development

```bash
# 1. Backend setup
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 2. Frontend setup (new terminal)
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

### Option B: Docker Compose

```bash
docker compose up --build -d
```

- Frontend (Nginx + `/api` reverse proxy): `http://127.0.0.1:5173`
- Backend API & OpenAPI Docs: `http://127.0.0.1:8000/api/docs`
- Persistent named volumes: `jurislens_db`, `jurislens_uploads`, `jurislens_vectors`.
- Review [Production Checklist](./docs/production-checklist.md) for TLS reverse-proxy setup and key rotation.

---

## 7. API Summary

Interactive Swagger UI is served at `/api/docs`. Key endpoints:

| Domain | Endpoints |
| --- | --- |
| **Health & Auth** | `GET /api/health`, `POST /api/auth/register`, `/login`, `/logout`, `GET /api/auth/me`, `/csrf`, `POST /api/auth/2fa/setup`, `/enable`, `/disable` |
| **Documents & PII** | `POST /api/documents/upload`, `GET /api/documents`, `GET/PATCH/DELETE /api/documents/{id}`, `GET /{id}/download`, `GET /{id}/status`, `POST /{id}/reprocess`, `POST /{id}/pii/detect`, `POST /{id}/pii/redact` |
| **RAG Chat** | `GET /api/chat/config`, `POST /api/chat` (SSE), `GET /api/chat/history`, `GET/PATCH/DELETE /api/chat/conversations/{id}`, `POST .../regenerate`, `POST /api/chat/messages/{id}/feedback` |
| **Intelligence** | `POST /api/documents/{id}/summarize`, `GET .../summarize/export`, `POST /api/documents/{id}/extract-clauses`, `GET .../clauses`, `POST /api/documents/{id}/analyze-risks`, `GET .../risks`, `POST /api/documents/compare`, `POST /api/search`, `POST /api/assistant/run` |
| **Workspace & Security** | `GET /api/dashboard`, `GET /api/settings`, `PATCH /api/settings/profile`, `PUT /api/settings/ai-config`, `PUT/POST /api/settings/retention`, `POST /api/settings/clear-history`, `POST /api/settings/delete-account`, `GET/DELETE /api/security/sessions`, `GET /api/security/login-history`, `/events`, `POST /api/security/change-password` |
| **Admin Only** | `GET /api/admin/dashboard`, `GET/PATCH /api/admin/users`, `GET /api/admin/audit-logs`, `GET /api/admin/audit-logs/verify`, `POST /api/admin/documents/{id}/content` (blocked by default) |

---

## 8. Demo Walkthrough & Screenshots

> **Screenshots Placeholder:** Capture and link UI screenshots into `docs/screenshots/` for your final portfolio showcase:
> - `docs/screenshots/dashboard.png` — Real-DB workspace totals and Recharts activity trends
> - `docs/screenshots/chat-citations.png` — Grounded Q&A with verified `CitationCard` and side `PDFViewer`
> - `docs/screenshots/risk-compare.png` — Risk indicator severity breakdown and `difflib` vs AI diff view
> - `docs/screenshots/security-admin.png` — User Security Center and Admin hash-chained audit viewer

**End-to-End Walkthrough:**
1. Register a user at `/register`, inspect the verification link logged in backend console, and sign in at `/login`.
2. Upload two versions of a contract PDF at `/upload` and watch live status progression in `/library`.
3. Ask grounded questions on `/chat` and click a `CitationCard` to jump straight to the cited PDF page.
4. Generate executive/detailed summaries (`/summarize`), extract & export verified clauses (`/clauses`), scan risks (`/risk`), compare contract revisions (`/compare`), and run hybrid search (`/search`).
5. Optionally scan a document for PII in `/library` and generate a separate redacted copy without altering the original.
6. Inspect sessions/2FA in `/security` and (as an `admin` role user) verify hash-chain continuity in `/admin/security`.

---

## 9. Dataset Sources & Evaluation Results

### Dataset Sources
- All included benchmark documents (`backend/evaluation/corpus.py`) are **100% synthetic contracts** created solely for evaluation (SaaS MSA, Mutual NDA, Executive Employment Agreement, Commercial Office Lease).
- No proprietary, confidential, or client contracts are included in this repository. External demos or extensions should use only synthetic contracts or **public Indian legal texts** (e.g., India Code bare acts or public judicial orders).

### Methodology & Measured Results

Evaluation harness (`backend/evaluation/run_eval.py`) benchmarks **34 hand-built QA items** (30 answerable across specific document pages + 4 out-of-scope abstention tests) using `all-MiniLM-L6-v2` and `cross-encoder/ms-marco-MiniLM-L-6-v2` (`Top-K = 20`, `Rerank N = 5`, `confidence_threshold = 0.2`). Full tables and per-question CSVs live in [eval_report.md](./backend/evaluation/results/eval_report.md):

| Mode | Retrieval Precision | Retrieval Recall | Context Relevance | Provenance Hit@K | Mean Latency (ms) | P95 Latency (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `dense_only` | `0.2000` | `1.0000` | `0.1442` | `1.0000` | `15.93` | `25.30` |
| `bm25_only` | `0.1978` | `0.9667` | `0.1507` | `0.9667` | `1.52` | `2.26` |
| `hybrid` | `0.2000` | `1.0000` | `0.1447` | `1.0000` | `14.98` | `23.30` |
| `hybrid_reranker` | `0.2000` | `1.0000` | `0.1447` | `1.0000` | `423.07` | `523.24` |

- **Confidence Gate (`hybrid_reranker`):** Correctly abstained on **4/4** (`1.0000`) out-of-scope questions.
- **Uncomputed Metrics Without `.env` Key:** Post-generation `faithfulness`, `answer_correctness`, `citation_correctness` (LLM-emitted), and `hallucination_free_rate` are recorded as `N/A` when no live LLM API key is configured. Re-run `python -m evaluation.run_eval` inside `backend/` with a key set to populate them.

---

## 10. Security Summary

See [SECURITY.md](./SECURITY.md) for the complete architecture, threat boundaries, encryption design, and vulnerability reporting process. Highlights:
- Argon2id password hashing + HttpOnly/SameSite/Secure server-side sessions + double-submit CSRF tokens.
- AES-256-GCM at-rest encryption for uploaded documents and user-saved LLM API keys.
- Owner-filtered SQL/FAISS/BM25 isolation, prompt-injection detection, secret-scrubbing log filter, SHA-256 hash-chained audit logs, and default-blocked admin document content access.
- Automated security CI workflow (`.github/workflows/security.yml`) running Ruff, Bandit, `pip-audit`, Pytest security suite, ESLint, Vitest, and `npm audit`.

*Disclaimer: This documentation describes engineering controls only and does not claim compliance with any regulation.*

---

## 11. Limitations & Future Scope

### Current Limitations
- Single-node SQLite write serialization and in-memory rate-limiting buckets (requires PostgreSQL + Redis for multi-worker horizontal scaling).
- Dev email sender logs verification/reset links to console rather than dispatching SMTP mail.
- CPU-bound `CrossEncoder` reranking adds ~400 ms per query on larger candidate pools.
- Dependency vulnerability scans (`pip-audit` on `cryptography`/`pillow`/`pytest`/`pip` and `npm audit` on `vitest`/`react-router-dom`) require scheduled major/minor package upgrades.

### Future Scope
- PostgreSQL + pgvector backend option and Redis-backed distributed rate limiting.
- Asynchronous Celery/ARQ worker pool with GPU-accelerated embeddings and reranking.
- SMTP / transactional email integration and organization-level workspace sharing.

---

## 12. License

Released under the [MIT License](./LICENSE).
"# jurislens" 

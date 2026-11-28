# Production Deployment Checklist

Use this checklist before exposing **JurisLens** beyond localhost.

## 1. Cryptographic Keys & Secrets

Generate distinct high-entropy keys (never reuse defaults from `.env.example`):

```bash
# Session/application secret key
python -c "import secrets; print(secrets.token_urlsafe(48))"

# AES-256-GCM 32-byte file & API-key encryption master key
python -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

- Set `SECRET_KEY` and `FILE_ENCRYPTION_KEY` in `.env` (or inject via host secret manager).
- When rotating `FILE_ENCRYPTION_KEY`, bump `FILE_ENCRYPTION_KEY_ID` (e.g., `k2`) and preserve the prior key under `FILE_ENCRYPTION_LEGACY_KEYS=k1:<old_b64_key>` until existing files are re-encrypted (see [encryption-key-rotation.md](./encryption-key-rotation.md)).

## 2. TLS Termination via Reverse Proxy

Never expose plain HTTP in production:

- Terminate TLS 1.2/1.3 in front of `frontend` (and `backend` if exposed directly) using Caddy, Traefik, or Nginx + Let's Encrypt:
  - Forward `X-Forwarded-Proto: https`, `X-Forwarded-For`, and `Host`.
  - Enable HTTP -> HTTPS redirect (`301`).
  - Verify `SESSION_COOKIE_SECURE=true` and `ENABLE_HSTS=true` so browsers enforce `Strict-Transport-Security` and send session/CSRF cookies exclusively over HTTPS.
- Example Nginx/Caddy upstream target: `frontend:80` (with SSE `proxy_buffering off` already configured for `/api/`).

## 3. Environment Hardening

- Set `APP_ENV=production` so unhandled errors omit internal details and validation outputs hide rejected input values.
- Restrict `CORS_ORIGINS` and `FRONTEND_BASE_URL` strictly to your HTTPS origin (e.g., `https://jurislens.example.com`).
- Keep `ALLOW_ADMIN_BREAK_GLASS_CONTENT_ACCESS=false`.
- Replace `DevConsoleEmailSender` with a real SMTP/transactional email provider before enabling public registration.
- Consider migrating SQLite + single-process `SlidingWindowRateLimiter` to PostgreSQL + Redis before scaling to multiple Uvicorn workers.

## 4. Persistent Volumes & Backups

Back up all three Docker named volumes consistently:

- `jurislens_db` (`/app/data/db`) — SQLite DB, user accounts, hash-chained `audit_logs`, chunk metadata.
- `jurislens_uploads` (`/app/uploads`) — AES-256-GCM encrypted document blobs.
- `jurislens_vectors` (`/app/data/vectors`) — per-user FAISS and BM25 indexes.

Store backups separately from `.env` encryption keys so an attacker compromising backups alone cannot decrypt document files or stored API keys.

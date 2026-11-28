# Encryption at Rest & Key Rotation Guide

All uploaded legal documents are encrypted at rest on disk using **AES-256-GCM** before being written to `UPLOAD_DIR`.

## Envelope Format

Each `.enc` file on disk uses a versioned binary envelope:

```text
+---------+------------+------------------+---------------+-----------------------------+
| Magic   | Key ID Len | Key ID (UTF-8)   | Nonce (12 B)  | AES-256-GCM Ciphertext+Tag  |
| "JLEN1" | 1 byte     | variable         | random CSPRNG | authenticated with AAD      |
+---------+------------+------------------+---------------+-----------------------------+
```

- **Key Size**: 256-bit (32 bytes), base64/urlsafe-base64 encoded in `FILE_ENCRYPTION_KEY`.
- **Nonce**: Unique 96-bit (`12`-byte) CSPRNG nonce (`os.urandom(12)`) generated per encryption operation.
- **Associated Authenticated Data (AAD)**: `"{user_id}:{document_id}"` binds each ciphertext to its owner and document record, preventing blob swapping across users or documents.

## Zero-Downtime Key Rotation Procedure

1. Generate a new 256-bit key:
   ```bash
   python -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
   ```
2. Move the previous active `FILE_ENCRYPTION_KEY_ID` and `FILE_ENCRYPTION_KEY` into `FILE_ENCRYPTION_LEGACY_KEYS` (`<old_id>:<old_key>,<older_id>:<older_key>`).
3. Set `FILE_ENCRYPTION_KEY_ID` to the new identifier (e.g., `k2`) and `FILE_ENCRYPTION_KEY` to the new key.
4. Restart the backend service:
   - All **new uploads** encrypt with `k2`.
   - Existing files encrypted with `k1` continue to decrypt seamlessly because the envelope header identifies `k1`, which is resolved from `FILE_ENCRYPTION_LEGACY_KEYS`.
5. Run an offline re-encryption pass using `FileEncryptionService.reencrypt_blob(...)` for files still carrying `k1`, then retire `k1` from `FILE_ENCRYPTION_LEGACY_KEYS` once complete.

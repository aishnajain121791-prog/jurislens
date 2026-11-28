"""AES-256-GCM file encryption at rest with versioned key-rotation support."""

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException, status

from app.core.config import Settings

ENVELOPE_MAGIC = b"JLEN1"
NONCE_SIZE = 12


def _decode_aes256_key(raw_key: str, key_id: str) -> bytes:
    """Decode a base64 or urlsafe-base64 32-byte AES-256 key."""
    cleaned = raw_key.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Encryption key '{key_id}' is not configured.",
        )
    try:
        key_bytes = base64.urlsafe_b64decode(cleaned)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Encryption key '{key_id}' is not valid base64.",
        ) from exc

    if len(key_bytes) != 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Encryption key '{key_id}' must decode to exactly 32 bytes for AES-256-GCM.",
        )
    return key_bytes


class FileEncryptionService:
    """Encrypts and decrypts document bytes in memory using AES-256-GCM."""

    def __init__(self, active_key_id: str, active_key: bytes, keyring: dict[str, bytes]) -> None:
        self._active_key_id = active_key_id
        self._active_key = active_key
        self._keyring = keyring

    @classmethod
    def from_settings(cls, settings: Settings) -> "FileEncryptionService":
        """Build encryption service from active and legacy keys in settings."""
        active_id = settings.file_encryption_key_id.strip() or "k1"
        if len(active_id.encode("utf-8")) > 255:
            raise ValueError("file_encryption_key_id must be <= 255 bytes.")

        active_key = _decode_aes256_key(settings.file_encryption_key, active_id)
        keyring: dict[str, bytes] = {active_id: active_key}

        if settings.file_encryption_legacy_keys.strip():
            for entry in settings.file_encryption_legacy_keys.split(","):
                item = entry.strip()
                if not item or ":" not in item:
                    continue
                legacy_id, legacy_b64 = item.split(":", 1)
                legacy_id = legacy_id.strip()
                if legacy_id:
                    keyring[legacy_id] = _decode_aes256_key(legacy_b64, legacy_id)

        return cls(active_key_id=active_id, active_key=active_key, keyring=keyring)

    @property
    def active_key_id(self) -> str:
        """Return the identifier of the active primary encryption key."""
        return self._active_key_id

    def encrypt(self, plaintext: bytes, *, aad: bytes) -> bytes:
        """Encrypt plaintext bytes with AES-256-GCM and a fresh 96-bit nonce."""
        nonce = os.urandom(NONCE_SIZE)
        key_id_bytes = self._active_key_id.encode("utf-8")
        ciphertext = AESGCM(self._active_key).encrypt(nonce, plaintext, aad)
        return (
            ENVELOPE_MAGIC
            + bytes([len(key_id_bytes)])
            + key_id_bytes
            + nonce
            + ciphertext
        )

    def decrypt(self, blob: bytes, *, aad: bytes) -> bytes:
        """Decrypt an AES-256-GCM envelope in memory, verifying key ID and AAD."""
        min_header = len(ENVELOPE_MAGIC) + 1 + NONCE_SIZE
        if len(blob) <= min_header or not blob.startswith(ENVELOPE_MAGIC):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Stored document envelope is corrupted or unrecognized.",
            )

        offset = len(ENVELOPE_MAGIC)
        key_id_len = blob[offset]
        offset += 1
        if len(blob) <= offset + key_id_len + NONCE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Stored document envelope header is truncated.",
            )

        key_id = blob[offset : offset + key_id_len].decode("utf-8", errors="strict")
        offset += key_id_len
        nonce = blob[offset : offset + NONCE_SIZE]
        ciphertext = blob[offset + NONCE_SIZE :]

        key = self._keyring.get(key_id)
        if key is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Missing decryption key '{key_id}' for stored document.",
            )

        try:
            return AESGCM(key).decrypt(nonce, ciphertext, aad)
        except InvalidTag as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Document integrity verification failed during decryption.",
            ) from exc

    def reencrypt_blob(self, blob: bytes, *, aad: bytes) -> bytes:
        """Rotate a stored encrypted blob to the active primary key."""
        plaintext = self.decrypt(blob, aad=aad)
        return self.encrypt(plaintext, aad=aad)

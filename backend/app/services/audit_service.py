"""Tamper-evident hash-chained audit logging and verification service."""

import hashlib
import json
from datetime import datetime
from threading import Lock
from typing import Any

from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.core.security import as_utc
from app.models import AuditLog
from app.models.base import utc_now

GENESIS_HASH = "0" * 64
_AUDIT_CHAIN_LOCK = Lock()


def _format_ts(dt: datetime) -> str:
    return as_utc(dt).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def compute_audit_entry_hash(
    *,
    sequence_number: int,
    prev_hash: str,
    user_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None,
    ip_address: str | None,
    metadata_json: dict[str, Any] | None,
    created_at: datetime,
) -> str:
    """Compute SHA-256 digest over canonical audit log fields and previous hash."""
    payload = {
        "sequence_number": sequence_number,
        "prev_hash": prev_hash,
        "user_id": user_id,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "ip_address": ip_address,
        "metadata_json": metadata_json,
        "created_at": _format_ts(created_at),
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def append_audit_log(
    db: Session,
    *,
    user_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    ip_address: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Append a hash-chained AuditLog entry linked to the latest committed/pending entry."""
    with _AUDIT_CHAIN_LOCK:
        pending = [
            obj
            for obj in db.new
            if isinstance(obj, AuditLog) and obj.sequence_number is not None
        ]
        if pending:
            latest = max(pending, key=lambda o: int(o.sequence_number or 0))
            next_seq = int(latest.sequence_number or 0) + 1
            prev_hash = latest.entry_hash or GENESIS_HASH
        else:
            latest_db = db.scalar(
                select(AuditLog)
                .where(AuditLog.sequence_number.is_not(None))
                .order_by(desc(AuditLog.sequence_number))
                .limit(1)
            )
            if latest_db is None:
                next_seq = 1
                prev_hash = GENESIS_HASH
            else:
                next_seq = int(latest_db.sequence_number or 0) + 1
                prev_hash = latest_db.entry_hash or GENESIS_HASH

        created_at = utc_now()
        entry_hash = compute_audit_entry_hash(
            sequence_number=next_seq,
            prev_hash=prev_hash,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            metadata_json=metadata,
            created_at=created_at,
        )
        entry = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            metadata_json=metadata,
            sequence_number=next_seq,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            created_at=created_at,
        )
        db.add(entry)
        return entry


def verify_audit_log_chain(db: Session) -> dict[str, Any]:
    """Verify hash-chain continuity across all chained audit_logs rows."""
    rows = list(
        db.scalars(
            select(AuditLog).order_by(
                asc(AuditLog.sequence_number),
                asc(AuditLog.created_at),
            )
        ).all()
    )
    legacy_entries = 0
    chained_rows: list[AuditLog] = []
    for row in rows:
        if row.sequence_number is None or row.entry_hash is None:
            legacy_entries += 1
        else:
            chained_rows.append(row)

    expected_prev = GENESIS_HASH
    verified_entries = 0
    latest_hash: str | None = None

    for row in chained_rows:
        if row.prev_hash != expected_prev:
            return {
                "valid": False,
                "total_entries": len(rows),
                "chained_entries": len(chained_rows),
                "verified_entries": verified_entries,
                "legacy_entries": legacy_entries,
                "latest_hash": latest_hash,
                "broken_entry_id": row.id,
                "broken_reason": (
                    f"Sequence {row.sequence_number}: prev_hash mismatch."
                ),
            }

        recomputed = compute_audit_entry_hash(
            sequence_number=int(row.sequence_number),
            prev_hash=row.prev_hash,
            user_id=row.user_id,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            ip_address=row.ip_address,
            metadata_json=row.metadata_json,
            created_at=row.created_at,
        )
        if row.entry_hash != recomputed:
            return {
                "valid": False,
                "total_entries": len(rows),
                "chained_entries": len(chained_rows),
                "verified_entries": verified_entries,
                "legacy_entries": legacy_entries,
                "latest_hash": latest_hash,
                "broken_entry_id": row.id,
                "broken_reason": (
                    f"Sequence {row.sequence_number}: entry_hash tampering detected."
                ),
            }

        expected_prev = row.entry_hash
        latest_hash = row.entry_hash
        verified_entries += 1

    return {
        "valid": True,
        "total_entries": len(rows),
        "chained_entries": len(chained_rows),
        "verified_entries": verified_entries,
        "legacy_entries": legacy_entries,
        "latest_hash": latest_hash,
        "broken_entry_id": None,
        "broken_reason": None,
    }

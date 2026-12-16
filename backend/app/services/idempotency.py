"""Idempotency key helper for retryable mutations (offline sync, transfers, etc.)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.database import utc_iso
from app.core.errors import CareIQError
from app.models import IdempotencyKey


def compute_request_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def check_idempotency(
    db: Session,
    *,
    key: str | None,
    actor_id: str,
    route: str,
    request_hash: str,
) -> tuple[int, dict[str, Any]] | None:
    if not key:
        return None
    if len(key) > 128:
        raise CareIQError("INVALID_IDEMPOTENCY_KEY", "Idempotency-Key must be <= 128 characters.", 400)
    existing = (
        db.query(IdempotencyKey)
        .filter(
            IdempotencyKey.key == key,
            IdempotencyKey.actor_id == actor_id,
            IdempotencyKey.route == route,
        )
        .first()
    )
    if existing is None:
        return None
    if existing.request_hash != request_hash:
        raise CareIQError(
            "IDEMPOTENCY_CONFLICT",
            "This Idempotency-Key was already used with a different request payload.",
            409,
        )
    return existing.response_status, json.loads(existing.response_body_json)


def store_idempotency(
    db: Session,
    *,
    key: str | None,
    actor_id: str,
    route: str,
    request_hash: str,
    status_code: int,
    response_body: dict[str, Any],
) -> None:
    if not key:
        return
    record = IdempotencyKey(
        key=key,
        actor_id=actor_id,
        route=route,
        request_hash=request_hash,
        response_status=status_code,
        response_body_json=json.dumps(response_body, ensure_ascii=False, default=str),
        created_at_utc=utc_iso(),
    )
    db.add(record)

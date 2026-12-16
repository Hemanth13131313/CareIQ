"""Append-only audit logging helper with secret redaction."""

from __future__ import annotations

import json
from contextvars import ContextVar
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import redact_secrets, request_id_var
from app.core.database import utc_iso
from app.models import AuditEvent

acting_clinician_var: ContextVar[str | None] = ContextVar("acting_clinician", default=None)
acting_hospital_var: ContextVar[str | None] = ContextVar("acting_hospital", default=None)

_SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "token",
    "token_hash",
    "csrf_token",
    "api_key",
    "gemini_api_key",
    "secret",
    "cookie",
    "authorization",
}


def sanitize_payload(data: Any) -> Any:
    if isinstance(data, dict):
        cleaned: dict[str, Any] = {}
        for k, v in data.items():
            if str(k).lower() in _SENSITIVE_KEYS:
                cleaned[str(k)] = "[REDACTED]"
            else:
                cleaned[str(k)] = sanitize_payload(v)
        return cleaned
    if isinstance(data, list):
        return [sanitize_payload(item) for item in data]
    if isinstance(data, str):
        return redact_secrets(data[:1000])
    return data


def record_audit_event(
    db: Session,
    *,
    entity_type: str,
    entity_id: str,
    event_type: str,
    actor_id: str | None = None,
    actor_role: str | None = None,
    hospital_id: str | None = None,
    reason: str | None = None,
    diff: dict[str, Any] | None = None,
    on_behalf_of_clinician: str | None = None,
    on_behalf_of_hospital_id: str | None = None,
) -> AuditEvent:
    clinician = on_behalf_of_clinician if on_behalf_of_clinician is not None else acting_clinician_var.get()
    act_hosp = on_behalf_of_hospital_id if on_behalf_of_hospital_id is not None else acting_hospital_var.get()
    ev = AuditEvent(
        actor_id=actor_id,
        actor_role=actor_role,
        hospital_id=hospital_id,
        entity_type=entity_type,
        entity_id=entity_id,
        event_type=event_type,
        reason=redact_secrets(reason) if reason else None,
        request_id=request_id_var.get("-"),
        on_behalf_of_clinician=redact_secrets(clinician[:160]) if clinician else None,
        on_behalf_of_hospital_id=act_hosp[:64] if act_hosp else None,
        sanitized_diff_json=json.dumps(sanitize_payload(diff or {}), ensure_ascii=False),
        created_at_utc=utc_iso(),
    )
    db.add(ev)
    return ev

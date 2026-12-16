"""Shared helpers for CR-02..CR-08: validation, notifications, ref codes, and private proof uploads."""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import utc_iso
from app.core.errors import CareIQError
from app.models import Notification
from app.services.documents import _detect_and_verify_bytes, sanitize_filename

_PHONE_ALLOWED = re.compile(r"^[0-9+\-\s()]{7,24}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PIN_RE = re.compile(r"^[0-9]{5,10}$")

PROOF_ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}


def validate_phone(raw: str, field_name: str = "Mobile number") -> str:
    val = (raw or "").strip()
    if not _PHONE_ALLOWED.match(val):
        raise CareIQError("INVALID_PHONE", f"{field_name} format is invalid.", 422)
    digits = re.sub(r"\D", "", val)
    if len(digits) < 7 or len(digits) > 15:
        raise CareIQError("INVALID_PHONE", f"{field_name} must contain between 7 and 15 digits.", 422)
    return val


def validate_email_optional(raw: str | None) -> str | None:
    if raw is None:
        return None
    val = raw.strip()
    if not val:
        return None
    if len(val) > 160 or not _EMAIL_RE.match(val):
        raise CareIQError("INVALID_EMAIL", "Email address format is invalid.", 422)
    return val.lower()


def validate_pin(raw: str) -> str:
    val = (raw or "").strip()
    if not _PIN_RE.match(val):
        raise CareIQError("INVALID_PIN", "PIN code must contain 5 to 10 digits.", 422)
    return val


def hash_ip(ip_addr: str | None) -> str | None:
    if not ip_addr:
        return None
    salt = get_settings().careiq_session_secret[:16]
    return hashlib.sha256(f"{salt}:{ip_addr}".encode("utf-8")).hexdigest()[:32]


def generate_reference_code(prefix: str) -> str:
    year = datetime.now(timezone.utc).year
    suffix = uuid.uuid4().hex[:6].upper()
    return f"{prefix}-{year}-{suffix}"


def create_notification(
    db: Session,
    *,
    category: str,
    severity: str,
    title: str,
    message: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    action_url: str | None = None,
) -> Notification:
    ntf = Notification(
        category=category,
        severity=severity,
        title=title[:200],
        message=message[:1000],
        entity_type=entity_type,
        entity_id=entity_id,
        action_url=action_url,
        is_read=False,
        created_at_utc=utc_iso(),
    )
    db.add(ntf)
    return ntf


def suggest_emergency_priority(reported_concern: str, reported_urgency: str) -> str:
    """Deterministic keyword-based triage suggestion (NOT a diagnosis or clinical order)."""
    txt = (reported_concern or "").lower()
    red_flags = (
        "unconscious",
        "not breathing",
        "cardiac arrest",
        "severe bleeding",
        "chest pain",
        "stroke",
        "seizure",
        "anaphylaxis",
        "choking",
        "cyanosis",
    )
    high_flags = (
        "chest discomfort",
        "shortness of breath",
        "breathless",
        "troponin",
        "dizziness",
        "high fever",
        "accident",
        "trauma",
        "fracture",
        "spo2",
    )
    if any(k in txt for k in red_flags):
        return "CRITICAL"
    if any(k in txt for k in high_flags) or reported_urgency in ("CRITICAL", "HIGH"):
        return "HIGH"
    if reported_urgency == "MODERATE":
        return "MODERATE"
    return "ROUTINE"


async def save_doctor_proof_upload(file: UploadFile) -> tuple[str, str, str, str]:
    """Validate and save doctor qualification proof outside public paths.

    Returns (storage_key, sanitized_filename, mime_type, sha256_hex).
    """
    settings = get_settings()
    sanitized = sanitize_filename(file.filename or "proof.pdf")
    ext = Path(sanitized).suffix.lower()
    if ext not in PROOF_ALLOWED_EXTENSIONS:
        raise CareIQError(
            "UNSUPPORTED_MEDIA_TYPE",
            "Only PDF, PNG, JPG, or JPEG qualification proof files are accepted.",
            415,
        )

    max_bytes = min(settings.max_upload_bytes, 5 * 1024 * 1024)  # 5 MB cap for public uploads
    content = await file.read(max_bytes + 1)
    if len(content) == 0:
        raise CareIQError("EMPTY_FILE", "Uploaded proof file is empty.", 422)
    if len(content) > max_bytes:
        raise CareIQError("FILE_TOO_LARGE", "Proof file exceeds maximum 5 MB limit.", 413)

    mime = _detect_and_verify_bytes(ext, content)
    sha256_hex = hashlib.sha256(content).hexdigest()

    proof_dir = (settings.upload_dir / "doctor_proofs").resolve()
    proof_dir.mkdir(parents=True, exist_ok=True)
    storage_key = f"proof_{uuid.uuid4().hex}{ext}"
    dest = (proof_dir / storage_key).resolve()
    if not dest.is_relative_to(proof_dir):
        raise CareIQError("PATH_TRAVERSAL_BLOCKED", "Unsafe upload path detected.", 422)
    dest.write_bytes(content)
    return storage_key, sanitized, mime, sha256_hex


def delete_doctor_proof_file(storage_key: str | None) -> None:
    if not storage_key:
        return
    proof_dir = (get_settings().upload_dir / "doctor_proofs").resolve()
    target = (proof_dir / storage_key).resolve()
    if target.is_relative_to(proof_dir) and target.is_file():
        try:
            target.unlink()
        except OSError:
            pass


def resolve_doctor_proof_path(storage_key: str) -> Path:
    proof_dir = (get_settings().upload_dir / "doctor_proofs").resolve()
    target = (proof_dir / storage_key).resolve()
    if not target.is_relative_to(proof_dir) or not target.is_file():
        raise CareIQError("NOT_FOUND", "Supporting proof document was not found.", 404)
    return target


def compute_age_from_dob(dob_iso: str) -> int:
    try:
        dob = datetime.strptime(dob_iso, "%Y-%m-%d").date()
    except ValueError as exc:
        raise CareIQError("INVALID_DOB", "Date of birth must use YYYY-MM-DD format.", 422) from exc
    today = datetime.now(timezone.utc).date()
    if dob > today:
        raise CareIQError("INVALID_DOB", "Date of birth cannot be in the future.", 422)
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    if age < 0 or age > 130:
        raise CareIQError("INVALID_DOB", "Date of birth produces an invalid age.", 422)
    return age

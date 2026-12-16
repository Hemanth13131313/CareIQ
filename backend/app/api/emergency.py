"""Admin-protected Emergency Cases Management API with controlled 14-state workflow (CR-05)."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import (
    Ambulance,
    EmergencyCase,
    EmergencyStatusHistory,
    Hospital,
    Patient,
    Referral,
)
from app.security.auth import AuthenticatedUser, require_roles
from app.services.audit import record_audit_event
from app.services.beds import get_live_bed_counts
from app.services.cr_helpers import (
    create_notification,
    generate_reference_code,
    suggest_emergency_priority,
    validate_phone,
)

router = APIRouter(prefix="/api/v1/emergency", tags=["emergency"])

_PRIORITY_RANK = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "ROUTINE": 3, "LOW": 3}

EMERGENCY_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "CREATED": {"UNDER_REVIEW", "ADDITIONAL_INFO_REQUIRED", "CANCELLED"},
    "UNDER_REVIEW": {
        "AMBULANCE_ASSIGNED",
        "AMBULANCE_UNAVAILABLE",
        "HOSPITAL_IDENTIFIED",
        "HOSPITAL_UNABLE_TO_ACCEPT",
        "ADDITIONAL_INFO_REQUIRED",
        "TRANSFER_NOT_REQUIRED",
        "CANCELLED",
    },
    "ADDITIONAL_INFO_REQUIRED": {
        "UNDER_REVIEW",
        "AMBULANCE_ASSIGNED",
        "HOSPITAL_IDENTIFIED",
        "TRANSFER_NOT_REQUIRED",
        "CANCELLED",
    },
    "AMBULANCE_UNAVAILABLE": {
        "UNDER_REVIEW",
        "AMBULANCE_ASSIGNED",
        "HOSPITAL_IDENTIFIED",
        "ADDITIONAL_INFO_REQUIRED",
        "TRANSFER_NOT_REQUIRED",
        "CANCELLED",
    },
    "AMBULANCE_ASSIGNED": {
        "HOSPITAL_IDENTIFIED",
        "HOSPITAL_UNABLE_TO_ACCEPT",
        "AMBULANCE_UNAVAILABLE",
        "TRANSFER_STARTED",
        "CANCELLED",
    },
    "HOSPITAL_IDENTIFIED": {
        "HOSPITAL_ACCEPTED",
        "HOSPITAL_UNABLE_TO_ACCEPT",
        "AMBULANCE_ASSIGNED",
        "ADDITIONAL_INFO_REQUIRED",
        "TRANSFER_NOT_REQUIRED",
        "CANCELLED",
    },
    "HOSPITAL_UNABLE_TO_ACCEPT": {
        "HOSPITAL_IDENTIFIED",
        "UNDER_REVIEW",
        "ADDITIONAL_INFO_REQUIRED",
        "TRANSFER_NOT_REQUIRED",
        "CANCELLED",
    },
    "HOSPITAL_ACCEPTED": {"TRANSFER_STARTED", "AMBULANCE_ASSIGNED", "HOSPITAL_UNABLE_TO_ACCEPT", "CANCELLED"},
    "TRANSFER_STARTED": {"PATIENT_ARRIVED", "CANCELLED"},
    "PATIENT_ARRIVED": {"CLOSED"},
    "TRANSFER_NOT_REQUIRED": {"CLOSED", "REOPENED"},
    "CLOSED": {"REOPENED"},
    "CANCELLED": {"REOPENED"},
    "REOPENED": {"UNDER_REVIEW", "AMBULANCE_ASSIGNED", "HOSPITAL_IDENTIFIED", "CANCELLED"},
}

_REASON_REQUIRED_STATES = {
    "CANCELLED",
    "REOPENED",
    "AMBULANCE_UNAVAILABLE",
    "HOSPITAL_UNABLE_TO_ACCEPT",
    "ADDITIONAL_INFO_REQUIRED",
    "TRANSFER_NOT_REQUIRED",
}


class EmergencyCreateRequest(BaseModel):
    patient_id: str | None = Field(default=None, max_length=64)
    requester_name: str = Field(min_length=2, max_length=160)
    contact_number: str = Field(min_length=7, max_length=40)
    preferred_contact_method: str = Field(default="PHONE", pattern="^(PHONE|SMS|CALLBACK)$")
    location_text: str = Field(min_length=3, max_length=500)
    reported_concern: str = Field(min_length=3, max_length=1000)
    reported_urgency: str = Field(default="HIGH", pattern="^(CRITICAL|HIGH|MODERATE|LOW)$")
    responsible_clinician_name: str | None = Field(default=None, max_length=160)
    destination_hospital_id: str | None = Field(default=None, max_length=64)


class EmergencyTransitionRequest(BaseModel):
    to_status: str
    notes: str = Field(default="", max_length=1000)
    clinician_reviewed_priority: str | None = Field(
        default=None,
        pattern="^(CRITICAL|HIGH|MODERATE|ROUTINE)$",
    )
    responsible_clinician_name: str | None = Field(default=None, max_length=160)
    destination_hospital_id: str | None = Field(default=None, max_length=64)
    patient_id: str | None = Field(default=None, max_length=64)
    referral_id: str | None = Field(default=None, max_length=64)
    version: int | None = None


def _elapsed_minutes(iso_ts: str) -> int:
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0, int((datetime.now(timezone.utc) - dt).total_seconds() // 60))
    except Exception:
        return 0


def _serialize_case(
    c: EmergencyCase,
    hosp_map: dict[str, str],
    amb_map: dict[str, dict],
    pat_map: dict[str, dict],
    ref_map: dict[str, str],
) -> dict:
    amb_info = amb_map.get(c.assigned_ambulance_id or "")
    pat_info = pat_map.get(c.patient_id or "")
    return {
        "id": c.id,
        "case_code": c.case_code,
        "source_type": c.source_type,
        "patient_id": c.patient_id,
        "patient_name": pat_info["name"] if pat_info else None,
        "patient_mrn": pat_info["mrn"] if pat_info else None,
        "requester_name": c.requester_name,
        "contact_number": c.contact_number,
        "preferred_contact_method": c.preferred_contact_method,
        "location_text": c.location_text,
        "reported_concern": c.reported_concern,
        "reported_urgency": c.reported_urgency,
        "system_suggested_priority": c.system_suggested_priority,
        "clinician_reviewed_priority": c.clinician_reviewed_priority,
        "responsible_clinician_name": c.responsible_clinician_name,
        "assigned_ambulance_id": c.assigned_ambulance_id,
        "assigned_ambulance": amb_info,
        "destination_hospital_id": c.destination_hospital_id,
        "destination_hospital_name": hosp_map.get(c.destination_hospital_id or "", None),
        "referral_id": c.referral_id,
        "referral_state": ref_map.get(c.referral_id or "", None),
        "status": c.status,
        "allowed_transitions": sorted(EMERGENCY_ALLOWED_TRANSITIONS.get(c.status, set())),
        "last_note": c.last_note,
        "elapsed_minutes": _elapsed_minutes(c.created_at_utc),
        "is_unresolved": c.status not in ("CLOSED", "CANCELLED"),
        "version": c.version,
        "created_at_utc": c.created_at_utc,
        "updated_at_utc": c.updated_at_utc,
        "closed_at_utc": c.closed_at_utc,
    }


def _load_maps(db: Session) -> tuple[dict[str, str], dict[str, dict], dict[str, dict], dict[str, str]]:
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    amb_map = {
        a.id: {
            "id": a.id,
            "driver_code": a.driver_code,
            "driver_name": a.driver_name,
            "vehicle_reg_no": a.vehicle_reg_no,
            "ambulance_type": a.ambulance_type,
            "availability_status": a.availability_status,
            "primary_phone": a.primary_phone,
        }
        for a in db.query(Ambulance).all()
    }
    pat_map = {p.id: {"name": p.full_name, "mrn": p.mrn} for p in db.query(Patient).all()}
    ref_map = {r.id: r.state for r in db.query(Referral).all()}
    return hosp_map, amb_map, pat_map, ref_map


@router.get("")
def list_emergency_cases(
    status: str | None = Query(default=None),
    unresolved_only: bool = Query(default=False),
    q: str | None = Query(default=None),
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(EmergencyCase)
    if unresolved_only:
        query = query.filter(EmergencyCase.status.notin_(["CLOSED", "CANCELLED"]))
    if status and status != "ALL":
        query = query.filter(EmergencyCase.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                EmergencyCase.case_code.ilike(like),
                EmergencyCase.requester_name.ilike(like),
                EmergencyCase.contact_number.ilike(like),
                EmergencyCase.location_text.ilike(like),
                EmergencyCase.reported_concern.ilike(like),
            )
        )
    all_cases = db.query(EmergencyCase).all()
    summary = {
        "new_requests": sum(1 for c in all_cases if c.status == "CREATED"),
        "awaiting_review": sum(1 for c in all_cases if c.status in ("CREATED", "UNDER_REVIEW", "ADDITIONAL_INFO_REQUIRED", "REOPENED")),
        "ambulance_assigned": sum(1 for c in all_cases if c.status == "AMBULANCE_ASSIGNED"),
        "awaiting_hospital_acceptance": sum(1 for c in all_cases if c.status in ("HOSPITAL_IDENTIFIED", "HOSPITAL_UNABLE_TO_ACCEPT")),
        "in_transfer": sum(1 for c in all_cases if c.status == "TRANSFER_STARTED"),
        "resolved_or_closed": sum(1 for c in all_cases if c.status in ("CLOSED", "CANCELLED", "PATIENT_ARRIVED", "TRANSFER_NOT_REQUIRED")),
        "unresolved_total": sum(1 for c in all_cases if c.status not in ("CLOSED", "CANCELLED")),
    }

    rows = query.all()
    # Sort unresolved first, then by clinician-reviewed (or system/reported) priority, then oldest created first
    rows.sort(
        key=lambda c: (
            1 if c.status in ("CLOSED", "CANCELLED") else 0,
            _PRIORITY_RANK.get(c.clinician_reviewed_priority or c.system_suggested_priority or c.reported_urgency, 9),
            c.created_at_utc,
        )
    )
    hosp_map, amb_map, pat_map, ref_map = _load_maps(db)
    return {
        "summary": summary,
        "items": [_serialize_case(c, hosp_map, amb_map, pat_map, ref_map) for c in rows],
    }


@router.get("/{case_id}/eligible-hospitals")
def get_eligible_hospitals_for_case(
    case_id: str,
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    """Live DB check of hospitals with emergency capability & available beds (never fabricates availability)."""
    ecase = db.get(EmergencyCase, case_id)
    if ecase is None:
        raise CareIQError("NOT_FOUND", "Emergency case not found.", 404)
    eligible = []
    unavailable = []
    for h in db.query(Hospital).order_by(Hospital.distance_km_from_rural.asc()).all():
        counts = get_live_bed_counts(db, h.id)
        emg_avail = counts.get("EMERGENCY", {}).get("AVAILABLE", 0)
        icu_avail = counts.get("ICU", {}).get("AVAILABLE", 0)
        gen_avail = counts.get("GENERAL", {}).get("AVAILABLE", 0)
        total_avail = sum(v["AVAILABLE"] for v in counts.values())
        entry = {
            "hospital_id": h.id,
            "code": h.code,
            "name": h.name,
            "level": h.level,
            "distance_km": h.distance_km_from_rural,
            "has_emergency": h.has_emergency,
            "emergency_available": emg_avail,
            "icu_available": icu_avail,
            "general_available": gen_avail,
            "total_available": total_avail,
            "last_updated_utc": h.last_updated_utc,
        }
        if h.has_emergency and total_avail > 0:
            eligible.append(entry)
        else:
            unavailable.append(entry)
    return {
        "case_id": case_id,
        "no_eligible_destination": len(eligible) == 0,
        "escalation_notice": (
            "No eligible hospital currently shows available capacity in the recorded system. Human escalation required."
            if len(eligible) == 0
            else None
        ),
        "eligible_hospitals": eligible,
        "unavailable_hospitals": unavailable,
    }


@router.get("/{case_id}")
def get_emergency_case(
    case_id: str,
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    ecase = db.get(EmergencyCase, case_id)
    if ecase is None:
        raise CareIQError("NOT_FOUND", "Emergency case not found.", 404)
    hist = (
        db.query(EmergencyStatusHistory)
        .filter(EmergencyStatusHistory.emergency_case_id == case_id)
        .order_by(EmergencyStatusHistory.created_at_utc.asc())
        .all()
    )
    hosp_map, amb_map, pat_map, ref_map = _load_maps(db)
    return {
        "case": _serialize_case(ecase, hosp_map, amb_map, pat_map, ref_map),
        "history": [
            {
                "id": h.id,
                "from_status": h.from_status,
                "to_status": h.to_status,
                "actor_admin_id": h.actor_admin_id,
                "responsible_clinician_name": h.responsible_clinician_name,
                "notes": h.notes,
                "created_at_utc": h.created_at_utc,
            }
            for h in hist
        ],
    }


@router.post("", status_code=201)
def create_emergency_case(
    payload: EmergencyCreateRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    contact = validate_phone(payload.contact_number, "Contact number")
    if payload.patient_id and db.get(Patient, payload.patient_id) is None:
        raise CareIQError("NOT_FOUND", "Linked patient not found.", 404)
    if payload.destination_hospital_id and db.get(Hospital, payload.destination_hospital_id) is None:
        raise CareIQError("NOT_FOUND", "Destination hospital not found.", 404)

    case_code = generate_reference_code("EMG")
    while db.query(EmergencyCase).filter(EmergencyCase.case_code == case_code).first():
        case_code = generate_reference_code("EMG")

    now = utc_iso()
    sys_prio = suggest_emergency_priority(payload.reported_concern, payload.reported_urgency)
    ecase = EmergencyCase(
        case_code=case_code,
        source_type="ADMIN_CREATED",
        patient_id=payload.patient_id,
        requester_name=payload.requester_name.strip(),
        contact_number=contact,
        preferred_contact_method=payload.preferred_contact_method,
        location_text=payload.location_text.strip(),
        reported_concern=payload.reported_concern.strip(),
        reported_urgency=payload.reported_urgency,
        system_suggested_priority=sys_prio,
        responsible_clinician_name=(payload.responsible_clinician_name or "").strip() or None,
        destination_hospital_id=payload.destination_hospital_id,
        status="CREATED",
        last_note="Emergency case created by administrator.",
        created_at_utc=now,
        updated_at_utc=now,
    )
    db.add(ecase)
    db.flush()

    db.add(
        EmergencyStatusHistory(
            emergency_case_id=ecase.id,
            from_status=None,
            to_status="CREATED",
            actor_admin_id=auth.id,
            responsible_clinician_name=ecase.responsible_clinician_name,
            notes="Admin-created emergency intake record.",
            created_at_utc=now,
        )
    )
    create_notification(
        db,
        category="EMERGENCY_CASE",
        severity="CRITICAL" if payload.reported_urgency in ("CRITICAL", "HIGH") else "URGENT",
        title=f"Emergency Case Opened: {ecase.case_code}",
        message=f"{ecase.requester_name} — {ecase.reported_concern[:100]}",
        entity_type="emergency_case",
        entity_id=ecase.id,
        action_url="/admin/emergency",
    )
    record_audit_event(
        db,
        entity_type="emergency_case",
        entity_id=ecase.id,
        event_type="EMERGENCY_CREATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=payload.destination_hospital_id or auth.primary_hospital_id,
        on_behalf_of_clinician=ecase.responsible_clinician_name,
        diff={"case_code": case_code, "patient_id": payload.patient_id, "reported_urgency": payload.reported_urgency},
    )
    db.commit()
    hosp_map, amb_map, pat_map, ref_map = _load_maps(db)
    return {"case": _serialize_case(ecase, hosp_map, amb_map, pat_map, ref_map)}


@router.post("/{case_id}/transition")
def transition_emergency_case(
    case_id: str,
    payload: EmergencyTransitionRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    ecase = db.get(EmergencyCase, case_id)
    if ecase is None:
        raise CareIQError("NOT_FOUND", "Emergency case not found.", 404)
    if payload.version is not None and ecase.version != payload.version:
        raise CareIQError("STALE_VERSION", "Emergency case was modified elsewhere. Refresh and retry.", 409)

    target = payload.to_status.strip().upper()
    if target not in EMERGENCY_ALLOWED_TRANSITIONS:
        raise CareIQError("INVALID_STATUS", f"Unknown emergency status: {target}.", 422)
    if target != ecase.status and target not in EMERGENCY_ALLOWED_TRANSITIONS.get(ecase.status, set()):
        raise CareIQError(
            "INVALID_TRANSITION",
            f"Cannot transition emergency case from {ecase.status} to {target}.",
            409,
        )
    if target in _REASON_REQUIRED_STATES and not payload.notes.strip():
        raise CareIQError("REASON_REQUIRED", f"A documented reason/note is required when moving to {target}.", 422)

    if payload.patient_id:
        if db.get(Patient, payload.patient_id) is None:
            raise CareIQError("NOT_FOUND", "Linked patient not found.", 404)
        ecase.patient_id = payload.patient_id
    if payload.destination_hospital_id:
        if db.get(Hospital, payload.destination_hospital_id) is None:
            raise CareIQError("NOT_FOUND", "Destination hospital not found.", 404)
        ecase.destination_hospital_id = payload.destination_hospital_id
    if payload.referral_id:
        ref = db.get(Referral, payload.referral_id)
        if ref is None:
            raise CareIQError("NOT_FOUND", "Referral not found.", 404)
        if ecase.patient_id and ref.patient_id != ecase.patient_id:
            raise CareIQError("PATIENT_MISMATCH", "Linked referral belongs to a different patient than this emergency case.", 422)
        ecase.referral_id = payload.referral_id

    if target in ("HOSPITAL_IDENTIFIED", "HOSPITAL_ACCEPTED") and not ecase.destination_hospital_id:
        raise CareIQError("HOSPITAL_REQUIRED", "Select a destination hospital before setting this status.", 422)
    if target == "HOSPITAL_ACCEPTED" and not (payload.responsible_clinician_name or ecase.responsible_clinician_name):
        raise CareIQError(
            "CLINICIAN_REQUIRED",
            "Identify the responsible hospital clinician/authority when recording hospital acceptance (CR-03 accountability).",
            422,
        )

    now = utc_iso()
    prev = ecase.status
    ecase.status = target
    if payload.clinician_reviewed_priority:
        ecase.clinician_reviewed_priority = payload.clinician_reviewed_priority
    if payload.responsible_clinician_name and payload.responsible_clinician_name.strip():
        ecase.responsible_clinician_name = payload.responsible_clinician_name.strip()
    if payload.notes.strip():
        ecase.last_note = payload.notes.strip()
    if target in ("CLOSED", "CANCELLED"):
        ecase.closed_at_utc = now
    elif target == "REOPENED":
        ecase.closed_at_utc = None
    ecase.updated_at_utc = now
    ecase.version += 1

    db.add(
        EmergencyStatusHistory(
            emergency_case_id=ecase.id,
            from_status=prev,
            to_status=target,
            actor_admin_id=auth.id,
            responsible_clinician_name=payload.responsible_clinician_name or ecase.responsible_clinician_name,
            notes=payload.notes.strip() or f"Status transitioned to {target}",
            created_at_utc=now,
        )
    )
    record_audit_event(
        db,
        entity_type="emergency_case",
        entity_id=ecase.id,
        event_type=f"EMERGENCY_{target}",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=ecase.destination_hospital_id or auth.primary_hospital_id,
        on_behalf_of_clinician=payload.responsible_clinician_name or ecase.responsible_clinician_name,
        on_behalf_of_hospital_id=ecase.destination_hospital_id,
        reason=payload.notes.strip() or target,
        diff={
            "from_status": prev,
            "to_status": target,
            "case_code": ecase.case_code,
            "clinician_reviewed_priority": ecase.clinician_reviewed_priority,
            "referral_id": ecase.referral_id,
        },
    )
    db.commit()
    hosp_map, amb_map, pat_map, ref_map = _load_maps(db)
    return {"case": _serialize_case(ecase, hosp_map, amb_map, pat_map, ref_map)}

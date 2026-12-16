"""PS-001 Smart Referral & Counter-Referral API with atomic PS-002 bed reservation integration."""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import begin_immediate, get_db, utc_iso
from app.core.errors import CareIQError
from app.core.i18n import get_priority_label, get_referral_status_text
from app.models import (
    Bed,
    BedEvent,
    BedReservation,
    Department,
    Encounter,
    Hospital,
    InfoRequest,
    Patient,
    Referral,
    ReferralEvent,
)
from app.pdf.reports import build_referral_pdf
from app.security.auth import AuthenticatedUser, get_current_user, require_roles
from app.security.tokens import generate_public_status_token, hash_token
from app.services.audit import record_audit_event
from app.services.beds import release_reservation_in_tx, reserve_bed_in_tx
from app.services.idempotency import check_idempotency, compute_request_hash, store_idempotency
from app.services.referrals import assess_referral_intake, match_candidate_hospitals

router = APIRouter(prefix="/api/v1", tags=["referrals"])


def _check_referral_access(auth: AuthenticatedUser, ref: Referral) -> None:
    allowed = auth.can_access_hospital(ref.sending_hospital_id) or (
        ref.receiving_hospital_id is not None and auth.can_access_hospital(ref.receiving_hospital_id)
    )
    if not allowed:
        raise CareIQError("FORBIDDEN", "Not authorized to access this referral.", 403)
    if ref.state == "DRAFT" and not auth.can_access_hospital(ref.sending_hospital_id):
        raise CareIQError("FORBIDDEN", "Draft referrals are visible only to the sending hospital.", 403)


def _check_version(ref: Referral, expected_version: int | None) -> None:
    if expected_version is not None and ref.version != expected_version:
        raise CareIQError(
            "VERSION_CONFLICT",
            f"Referral was updated by another session (expected v{expected_version}, current v{ref.version}). Please refresh.",
            409,
        )


def _log_event(
    db: Session,
    ref: Referral,
    from_state: str | None,
    to_state: str,
    auth: AuthenticatedUser,
    reason: str | None = None,
    payload: dict | None = None,
) -> None:
    db.add(
        ReferralEvent(
            referral_id=ref.id,
            from_state=from_state,
            to_state=to_state,
            actor_id=auth.id,
            actor_role=auth.primary_role,
            hospital_id=auth.primary_hospital_id,
            reason=reason,
            payload_json=json.dumps(payload or {}, ensure_ascii=False),
            created_at_utc=utc_iso(),
        )
    )
    record_audit_event(
        db,
        entity_type="referral",
        entity_id=ref.id,
        event_type=f"REFERRAL_{to_state}",
        actor_id=auth.id,
        actor_role=auth.primary_role,
        hospital_id=auth.primary_hospital_id,
        reason=reason,
        diff={"from_state": from_state, "to_state": to_state, "referral_code": ref.referral_code},
    )


def _serialize_referral(ref: Referral, db: Session, include_details: bool = False) -> dict:
    patient = db.get(Patient, ref.patient_id)
    sh = db.get(Hospital, ref.sending_hospital_id)
    rh = db.get(Hospital, ref.receiving_hospital_id) if ref.receiving_hospital_id else None
    out = {
        "id": ref.id,
        "referral_code": ref.referral_code,
        "patient_id": ref.patient_id,
        "patient_name": patient.full_name if patient else ref.patient_id,
        "patient_mrn": patient.mrn if patient else "",
        "patient_age": patient.age if patient else None,
        "patient_sex": patient.sex if patient else None,
        "patient_language": patient.preferred_language if patient else "en",
        "encounter_id": ref.encounter_id,
        "sending_hospital_id": ref.sending_hospital_id,
        "sending_hospital_name": sh.name if sh else ref.sending_hospital_id,
        "receiving_hospital_id": ref.receiving_hospital_id,
        "receiving_hospital_name": rh.name if rh else None,
        "required_department_code": ref.required_department_code,
        "required_care_level": ref.required_care_level,
        "required_bed_type": ref.required_bed_type,
        "needs_emergency": ref.needs_emergency,
        "needs_icu": ref.needs_icu,
        "needs_isolation": ref.needs_isolation,
        "priority_suggested": ref.priority_suggested,
        "priority_final": ref.priority_final,
        "priority_reasons": json.loads(ref.priority_reasons_json or "[]"),
        "missing_info": json.loads(ref.missing_info_json or "[]"),
        "is_emergency_escalated": ref.is_emergency_escalated,
        "intake_snapshot": json.loads(ref.intake_snapshot_json or "{}"),
        "referral_summary": ref.referral_summary,
        "treatment_given_so_far": ref.treatment_given_so_far,
        "reason_for_referral": ref.reason_for_referral,
        "state": ref.state,
        "status_text_en": get_referral_status_text(ref.state, "en"),
        "status_text_te": get_referral_status_text(ref.state, "te"),
        "approver_id": ref.approver_id,
        "approved_at_utc": ref.approved_at_utc,
        "active_reservation_id": ref.active_reservation_id,
        "counter_referral": json.loads(ref.counter_referral_json) if ref.counter_referral_json else None,
        "cancel_reason": ref.cancel_reason,
        "version": ref.version,
        "created_at_utc": ref.created_at_utc,
        "updated_at_utc": ref.updated_at_utc,
    }
    if include_details:
        events = (
            db.query(ReferralEvent)
            .filter(ReferralEvent.referral_id == ref.id)
            .order_by(ReferralEvent.created_at_utc.asc())
            .all()
        )
        info_reqs = (
            db.query(InfoRequest)
            .filter(InfoRequest.referral_id == ref.id)
            .order_by(InfoRequest.created_at_utc.desc())
            .all()
        )
        res_obj = db.get(BedReservation, ref.active_reservation_id) if ref.active_reservation_id else None
        bed_obj = db.get(Bed, res_obj.bed_id) if res_obj else None
        out["events"] = [
            {
                "id": ev.id,
                "from_state": ev.from_state,
                "to_state": ev.to_state,
                "actor_id": ev.actor_id,
                "actor_role": ev.actor_role,
                "hospital_id": ev.hospital_id,
                "reason": ev.reason,
                "created_at_utc": ev.created_at_utc,
            }
            for ev in events
        ]
        out["info_requests"] = [
            {
                "id": ir.id,
                "requested_item": ir.requested_item,
                "response_text": ir.response_text,
                "status": ir.status,
                "created_at_utc": ir.created_at_utc,
                "responded_at_utc": ir.responded_at_utc,
            }
            for ir in info_reqs
        ]
        out["reservation"] = (
            {
                "id": res_obj.id,
                "bed_id": res_obj.bed_id,
                "bed_code": bed_obj.bed_code if bed_obj else res_obj.bed_id,
                "bed_type": bed_obj.bed_type if bed_obj else None,
                "status": res_obj.status,
                "expires_at_utc": res_obj.expires_at_utc,
            }
            if res_obj
            else None
        )
    return out


class CreateReferralRequest(BaseModel):
    patient_id: str
    encounter_id: str | None = None
    required_department_code: str = Field(default="CARDIOLOGY", max_length=40)
    required_care_level: str = Field(default="SPECIALIST", pattern="^(LOCAL|DISTRICT|SPECIALIST)$")
    required_bed_type: str = Field(default="ICU", pattern="^(GENERAL|ICU|PEDIATRIC|MATERNITY|ISOLATION|EMERGENCY)$")
    needs_emergency: bool = True
    needs_icu: bool = True
    needs_isolation: bool = False
    intake_snapshot: dict = Field(default_factory=dict)
    treatment_given_so_far: str | None = None
    reason_for_referral: str | None = None


@router.get("/referrals")
def list_referrals(
    direction: str = Query(default="all", pattern="^(sent|received|all)$"),
    state: str | None = None,
    priority: str | None = None,
    emergency_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hids = list(auth.hospital_ids)
    q = db.query(Referral)
    if direction == "sent":
        q = q.filter(Referral.sending_hospital_id.in_(hids))
    elif direction == "received":
        q = q.filter(Referral.receiving_hospital_id.in_(hids), Referral.state != "DRAFT")
    else:
        q = q.filter(
            Referral.sending_hospital_id.in_(hids)
            | (Referral.receiving_hospital_id.in_(hids) & (Referral.state != "DRAFT"))
        )
    if state:
        q = q.filter(Referral.state == state)
    if priority:
        q = q.filter((Referral.priority_final == priority) | (Referral.priority_suggested == priority))
    if emergency_only:
        q = q.filter(Referral.is_emergency_escalated.is_(True))

    total = q.count()
    # Emergency escalated ALWAYS sorted first!
    rows = (
        q.order_by(Referral.is_emergency_escalated.desc(), Referral.created_at_utc.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {"items": [_serialize_referral(r, db) for r in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/referrals", status_code=201)
def create_referral(
    payload: CreateReferralRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician")),
    db: Session = Depends(get_db),
):
    req_hash = compute_request_hash(payload.model_dump())
    cached = check_idempotency(db, key=idempotency_key, actor_id=auth.id, route="POST /api/v1/referrals", request_hash=req_hash)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    patient = db.get(Patient, payload.patient_id)
    if patient is None:
        raise CareIQError("NOT_FOUND", "Patient not found.", 404)
    if not auth.can_access_hospital(patient.origin_hospital_id):
        raise CareIQError("FORBIDDEN", "Patient does not belong to your sending hospital.", 403)

    enc_id = payload.encounter_id
    if not enc_id:
        enc = db.query(Encounter).filter(Encounter.patient_id == patient.id).order_by(Encounter.created_at_utc.desc()).first()
        if enc is None:
            enc = Encounter(
                patient_id=patient.id,
                hospital_id=patient.origin_hospital_id,
                attending_clinician_id=auth.id,
                chief_complaint=str(payload.intake_snapshot.get("chief_complaint") or "Referral intake"),
                status="OPEN",
            )
            db.add(enc)
            db.flush()
        enc_id = enc.id
        sending_hosp_id = enc.hospital_id
    else:
        enc = db.get(Encounter, enc_id)
        if enc is None or enc.patient_id != patient.id:
            raise CareIQError("VALIDATION_ERROR", "Encounter does not exist or does not belong to this patient.", 422)
        if not auth.can_access_hospital(enc.hospital_id):
            raise CareIQError("FORBIDDEN", "Encounter does not belong to your sending hospital.", 403)
        sending_hosp_id = enc.hospital_id

    assessment = assess_referral_intake(db, payload.intake_snapshot, payload.required_department_code)
    now = utc_iso()
    code = f"REF-2026-{uuid.uuid4().hex[:8].upper()}"
    ref = Referral(
        referral_code=code,
        patient_id=patient.id,
        encounter_id=enc_id,
        sending_hospital_id=sending_hosp_id,
        required_department_code=payload.required_department_code.upper(),
        required_care_level=payload.required_care_level,
        required_bed_type=payload.required_bed_type,
        needs_emergency=payload.needs_emergency,
        needs_icu=payload.needs_icu,
        needs_isolation=payload.needs_isolation,
        priority_suggested=assessment["priority_suggested"],
        priority_reasons_json=json.dumps(assessment["priority_reasons"]),
        missing_info_json=json.dumps(assessment["missing_info"]),
        is_emergency_escalated=(assessment["priority_suggested"] == "CRITICAL"),
        intake_snapshot_json=json.dumps(payload.intake_snapshot),
        referral_summary=f"Draft referral for {patient.full_name} ({patient.age}{patient.sex}): {payload.intake_snapshot.get('chief_complaint', '')}".strip(),
        treatment_given_so_far=payload.treatment_given_so_far,
        reason_for_referral=payload.reason_for_referral,
        state="DRAFT",
        created_by_id=auth.id,
        created_at_utc=now,
        updated_at_utc=now,
    )
    db.add(ref)
    db.flush()
    _log_event(db, ref, None, "DRAFT", auth, reason="Referral draft created")

    body = _serialize_referral(ref, db, include_details=True)
    body["assessment"] = assessment
    store_idempotency(
        db,
        key=idempotency_key,
        actor_id=auth.id,
        route="POST /api/v1/referrals",
        request_hash=req_hash,
        status_code=201,
        response_body=body,
    )
    db.commit()
    return body


@router.get("/referrals/{referral_id}")
def get_referral(
    referral_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    _check_referral_access(auth, ref)
    return _serialize_referral(ref, db, include_details=True)


class UpdateReferralRequest(BaseModel):
    version: int | None = None
    required_department_code: str | None = None
    required_care_level: str | None = Field(default=None, pattern="^(LOCAL|DISTRICT|SPECIALIST)$")
    required_bed_type: str | None = Field(default=None, pattern="^(GENERAL|ICU|PEDIATRIC|MATERNITY|ISOLATION|EMERGENCY)$")
    needs_emergency: bool | None = None
    needs_icu: bool | None = None
    needs_isolation: bool | None = None
    intake_snapshot: dict | None = None
    referral_summary: str | None = None
    treatment_given_so_far: str | None = None
    reason_for_referral: str | None = None


@router.put("/referrals/{referral_id}")
def update_referral(
    referral_id: str,
    payload: UpdateReferralRequest,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    if not auth.can_access_hospital(ref.sending_hospital_id):
        raise CareIQError("FORBIDDEN", "Only the sending hospital can edit this draft.", 403)
    if ref.state not in {"DRAFT", "REVIEWED"}:
        raise CareIQError("INVALID_STATE", f"Cannot edit referral while in state '{ref.state}'.", 409)
    _check_version(ref, payload.version)

    if payload.required_department_code is not None:
        ref.required_department_code = payload.required_department_code.upper()
    if payload.required_care_level is not None:
        ref.required_care_level = payload.required_care_level
    if payload.required_bed_type is not None:
        ref.required_bed_type = payload.required_bed_type
    if payload.needs_emergency is not None:
        ref.needs_emergency = payload.needs_emergency
    if payload.needs_icu is not None:
        ref.needs_icu = payload.needs_icu
    if payload.needs_isolation is not None:
        ref.needs_isolation = payload.needs_isolation
    if payload.intake_snapshot is not None:
        ref.intake_snapshot_json = json.dumps(payload.intake_snapshot)
    if payload.referral_summary is not None:
        ref.referral_summary = payload.referral_summary
    if payload.treatment_given_so_far is not None:
        ref.treatment_given_so_far = payload.treatment_given_so_far
    if payload.reason_for_referral is not None:
        ref.reason_for_referral = payload.reason_for_referral

    # Re-assess and return to DRAFT if previously reviewed
    prev_state = ref.state
    ref.state = "DRAFT"
    ref.approver_id = None
    ref.approved_at_utc = None
    assessment = assess_referral_intake(db, json.loads(ref.intake_snapshot_json or "{}"), ref.required_department_code)
    ref.priority_suggested = assessment["priority_suggested"]
    ref.priority_reasons_json = json.dumps(assessment["priority_reasons"])
    ref.missing_info_json = json.dumps(assessment["missing_info"])
    ref.is_emergency_escalated = assessment["priority_suggested"] == "CRITICAL"
    ref.version += 1
    ref.updated_at_utc = utc_iso()
    if prev_state == "REVIEWED":
        _log_event(db, ref, prev_state, "DRAFT", auth, reason="Intake edited after review; re-review required")
    db.commit()
    return _serialize_referral(ref, db, include_details=True)


@router.post("/referrals/{referral_id}/assess")
def assess_referral(
    referral_id: str,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    if not auth.can_access_hospital(ref.sending_hospital_id):
        raise CareIQError("FORBIDDEN", "Not authorized.", 403)
    assessment = assess_referral_intake(db, json.loads(ref.intake_snapshot_json or "{}"), ref.required_department_code)
    ref.priority_suggested = assessment["priority_suggested"]
    ref.priority_reasons_json = json.dumps(assessment["priority_reasons"])
    ref.missing_info_json = json.dumps(assessment["missing_info"])
    ref.updated_at_utc = utc_iso()
    db.commit()
    return assessment


@router.get("/referrals/{referral_id}/candidates")
def get_referral_candidates(
    referral_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    _check_referral_access(auth, ref)
    return match_candidate_hospitals(
        db,
        sending_hospital_id=ref.sending_hospital_id,
        required_department_code=ref.required_department_code,
        required_care_level=ref.required_care_level,
        required_bed_type=ref.required_bed_type,
        needs_emergency=ref.needs_emergency,
        needs_icu=ref.needs_icu,
        needs_isolation=ref.needs_isolation,
    )


class ReviewReferralRequest(BaseModel):
    version: int | None = None
    decision: str = Field(pattern="^(APPROVE|CANCEL)$")
    priority_final: str = Field(default="HIGH", pattern="^(CRITICAL|HIGH|MODERATE|ROUTINE)$")
    receiving_hospital_id: str | None = None
    referral_summary: str | None = None
    reason: str = Field(default="", max_length=500)


@router.post("/referrals/{referral_id}/review")
def review_referral(
    referral_id: str,
    payload: ReviewReferralRequest,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    if not auth.can_access_hospital(ref.sending_hospital_id):
        raise CareIQError("FORBIDDEN", "Only the sending hospital can approve this referral.", 403)
    if ref.state not in {"DRAFT", "REVIEWED"}:
        raise CareIQError("INVALID_STATE", f"Cannot review referral in state '{ref.state}'.", 409)
    _check_version(ref, payload.version)

    prev = ref.state
    if payload.decision == "CANCEL":
        if len(payload.reason.strip()) < 3:
            raise CareIQError("VALIDATION_ERROR", "Cancellation reason is required.", 422)
        ref.state = "CANCELLED"
        ref.cancel_reason = payload.reason.strip()
        ref.version += 1
        ref.updated_at_utc = utc_iso()
        _log_event(db, ref, prev, "CANCELLED", auth, reason=payload.reason.strip())
        db.commit()
        return _serialize_referral(ref, db, include_details=True)

    if not payload.receiving_hospital_id:
        raise CareIQError("VALIDATION_ERROR", "Select a suitable receiving hospital before approving.", 422)
    target = db.get(Hospital, payload.receiving_hospital_id)
    if target is None or target.id == ref.sending_hospital_id:
        raise CareIQError("VALIDATION_ERROR", "Invalid receiving hospital selection.", 422)

    ref.priority_final = payload.priority_final
    ref.receiving_hospital_id = target.id
    if payload.referral_summary:
        ref.referral_summary = payload.referral_summary.strip()
    ref.is_emergency_escalated = payload.priority_final == "CRITICAL" or ref.is_emergency_escalated
    ref.approver_id = auth.id
    ref.approved_at_utc = utc_iso()
    ref.state = "REVIEWED"
    ref.version += 1
    ref.updated_at_utc = utc_iso()
    _log_event(db, ref, prev, "REVIEWED", auth, reason=payload.reason or f"Approved priority {payload.priority_final} for {target.name}")
    db.commit()
    return _serialize_referral(ref, db, include_details=True)


class SendReferralRequest(BaseModel):
    version: int | None = None
    acknowledge_missing_info: bool = False


@router.post("/referrals/{referral_id}/send")
def send_referral(
    referral_id: str,
    payload: SendReferralRequest,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    if not auth.can_access_hospital(ref.sending_hospital_id):
        raise CareIQError("FORBIDDEN", "Only sending hospital can send.", 403)
    if ref.state != "REVIEWED":
        raise CareIQError("INVALID_STATE", "Referral must be REVIEWED by a clinician before sending.", 409)
    _check_version(ref, payload.version)

    missing = json.loads(ref.missing_info_json or "[]")
    if missing and not payload.acknowledge_missing_info:
        raise CareIQError(
            "MISSING_INFO_UNACKNOWLEDGED",
            "Missing critical intake items detected. Fill them or explicitly acknowledge before sending.",
            422,
            {"missing_info": "; ".join(missing)},
        )

    if not ref.receiving_hospital_id:
        raise CareIQError("VALIDATION_ERROR", "No receiving hospital selected.", 422)

    raw_status_token = generate_public_status_token()
    ref.public_status_token_hash = hash_token(raw_status_token)
    ref.state = "SENT"
    ref.version += 1
    ref.updated_at_utc = utc_iso()

    enc = db.get(Encounter, ref.encounter_id)
    if enc and enc.status == "OPEN":
        enc.status = "REFERRED"

    _log_event(db, ref, "REVIEWED", "SENT", auth, reason=f"Sent to {ref.receiving_hospital_id}")
    db.commit()
    result = _serialize_referral(ref, db, include_details=True)
    # Return unguessable patient/family status token once to sending clinician
    result["public_status_token"] = raw_status_token
    result["public_status_path"] = f"/status/{raw_status_token}"
    return result


class EscalateRequest(BaseModel):
    escalate: bool = True
    reason: str = Field(min_length=3, max_length=300)


@router.post("/referrals/{referral_id}/escalate")
def escalate_referral(
    referral_id: str,
    payload: EscalateRequest,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    _check_referral_access(auth, ref)
    if ref.state in {"CLOSED", "CANCELLED", "REJECTED"}:
        raise CareIQError("INVALID_STATE", f"Cannot escalate referral in terminal state '{ref.state}'.", 409)
    ref.is_emergency_escalated = payload.escalate
    ref.version += 1
    ref.updated_at_utc = utc_iso()
    _log_event(db, ref, ref.state, ref.state, auth, reason=f"Emergency escalation {'ENABLED' if payload.escalate else 'CLEARED'}: {payload.reason}")
    db.commit()
    return _serialize_referral(ref, db, include_details=True)


class InfoReqPayload(BaseModel):
    requested_item: str = Field(min_length=3, max_length=500)


@router.post("/referrals/{referral_id}/request-info")
def request_more_info(
    referral_id: str,
    payload: InfoReqPayload,
    auth: AuthenticatedUser = Depends(require_roles("receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    if ref.receiving_hospital_id not in auth.hospital_ids:
        raise CareIQError("FORBIDDEN", "Only the designated receiving hospital can request more information.", 403)
    if ref.state != "SENT":
        raise CareIQError("INVALID_STATE", f"Cannot request info while state is '{ref.state}'.", 409)
    db.add(
        InfoRequest(
            referral_id=ref.id,
            requested_by_id=auth.id,
            requested_item=payload.requested_item.strip(),
            status="OPEN",
            created_at_utc=utc_iso(),
        )
    )
    ref.state = "NEEDS_INFO"
    ref.version += 1
    ref.updated_at_utc = utc_iso()
    _log_event(db, ref, "SENT", "NEEDS_INFO", auth, reason=payload.requested_item.strip())
    db.commit()
    return _serialize_referral(ref, db, include_details=True)


class AnswerInfoPayload(BaseModel):
    response_text: str = Field(min_length=2, max_length=2000)


@router.post("/referrals/{referral_id}/answer-info")
def answer_more_info(
    referral_id: str,
    payload: AnswerInfoPayload,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    if ref.sending_hospital_id not in auth.hospital_ids:
        raise CareIQError("FORBIDDEN", "Only the sending hospital can respond.", 403)
    if ref.state != "NEEDS_INFO":
        raise CareIQError("INVALID_STATE", "Referral is not awaiting information.", 409)
    open_reqs = db.query(InfoRequest).filter(InfoRequest.referral_id == ref.id, InfoRequest.status == "OPEN").all()
    for ir in open_reqs:
        ir.response_text = payload.response_text.strip()
        ir.responded_by_id = auth.id
        ir.responded_at_utc = utc_iso()
        ir.status = "ANSWERED"
    ref.state = "SENT"
    ref.version += 1
    ref.updated_at_utc = utc_iso()
    _log_event(db, ref, "NEEDS_INFO", "SENT", auth, reason=f"Info supplied: {payload.response_text[:120]}")
    db.commit()
    return _serialize_referral(ref, db, include_details=True)


class ReasonPayload(BaseModel):
    version: int | None = None
    reason: str = Field(min_length=3, max_length=500)


@router.post("/referrals/{referral_id}/reject")
def reject_referral(
    referral_id: str,
    payload: ReasonPayload,
    auth: AuthenticatedUser = Depends(require_roles("receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    with begin_immediate(db):
        ref = db.get(Referral, referral_id)
        if ref is None:
            raise CareIQError("NOT_FOUND", "Referral not found.", 404)
        if ref.receiving_hospital_id not in auth.hospital_ids:
            raise CareIQError("FORBIDDEN", "Only receiving hospital can reject.", 403)
        if ref.state != "SENT":
            raise CareIQError("INVALID_STATE", f"Cannot reject referral in state '{ref.state}'.", 409)
        _check_version(ref, payload.version)
        if ref.active_reservation_id:
            res = db.get(BedReservation, ref.active_reservation_id)
            if res:
                release_reservation_in_tx(db, res, actor_id=auth.id, reason="Referral rejected")
            ref.active_reservation_id = None
        ref.state = "REJECTED"
        ref.version += 1
        ref.updated_at_utc = utc_iso()
        _log_event(db, ref, "SENT", "REJECTED", auth, reason=payload.reason.strip())
    return _serialize_referral(ref, db, include_details=True)


@router.post("/referrals/{referral_id}/reopen-draft")
def reopen_rejected_referral(
    referral_id: str,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    if ref.sending_hospital_id not in auth.hospital_ids:
        raise CareIQError("FORBIDDEN", "Only sending hospital can reopen.", 403)
    if ref.state != "REJECTED":
        raise CareIQError("INVALID_STATE", "Only REJECTED referrals can be reopened to select an alternate hospital.", 409)
    ref.state = "DRAFT"
    ref.receiving_hospital_id = None
    ref.approver_id = None
    ref.approved_at_utc = None
    ref.public_status_token_hash = None
    ref.version += 1
    ref.updated_at_utc = utc_iso()
    _log_event(db, ref, "REJECTED", "DRAFT", auth, reason="Reopened to choose alternate suitable hospital")
    db.commit()
    return _serialize_referral(ref, db, include_details=True)


class AcceptReferralRequest(BaseModel):
    version: int | None = None
    preferred_bed_id: str | None = None
    note: str = Field(default="Accepted with atomic bed reservation", max_length=400)


@router.post("/referrals/{referral_id}/accept")
def accept_referral(
    referral_id: str,
    payload: AcceptReferralRequest,
    auth: AuthenticatedUser = Depends(require_roles("receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    """ATOMIC transaction: validate SENT state + reserve eligible bed + transition ACCEPTED."""
    with begin_immediate(db):
        ref = db.get(Referral, referral_id)
        if ref is None:
            raise CareIQError("NOT_FOUND", "Referral not found.", 404)
        if ref.receiving_hospital_id not in auth.hospital_ids:
            raise CareIQError("FORBIDDEN", "Only the designated receiving hospital can accept this referral.", 403)
        if ref.state != "SENT":
            raise CareIQError("INVALID_STATE", f"Cannot accept referral in state '{ref.state}'.", 409)
        _check_version(ref, payload.version)

        existing_res = (
            db.query(BedReservation)
            .filter(
                BedReservation.referral_id == ref.id,
                BedReservation.status == "ACTIVE",
            )
            .first()
        )
        now_iso = utc_iso()
        if existing_res is not None and existing_res.expires_at_utc > now_iso:
            existing_bed = db.get(Bed, existing_res.bed_id)
            if (
                existing_res.hospital_id == ref.receiving_hospital_id
                and existing_bed is not None
                and existing_bed.status == "RESERVED"
                and existing_bed.bed_type == ref.required_bed_type
            ):
                bed, res = existing_bed, existing_res
            else:
                raise CareIQError(
                    "RESERVATION_CONFLICT",
                    "An existing active bed reservation for this referral does not match the selected receiving hospital or bed type.",
                    409,
                )
        else:
            bed, res = reserve_bed_in_tx(
                db,
                hospital_id=ref.receiving_hospital_id,
                bed_type=ref.required_bed_type,
                actor_id=auth.id,
                reservation_type="REFERRAL",
                referral_id=ref.id,
                encounter_id=ref.encounter_id,
                bed_id=payload.preferred_bed_id,
                override_protected=ref.is_emergency_escalated or ref.needs_isolation,
                reason=f"Reserved atomically for referral {ref.referral_code}",
            )
        ref.active_reservation_id = res.id
        ref.state = "ACCEPTED"
        ref.version += 1
        ref.updated_at_utc = now_iso
        _log_event(db, ref, "SENT", "ACCEPTED", auth, reason=payload.note, payload={"bed_code": bed.bed_code, "reservation_id": res.id, "reused_existing_reservation": existing_res is not None})
    return _serialize_referral(ref, db, include_details=True)


@router.post("/referrals/{referral_id}/cancel")
def cancel_referral(
    referral_id: str,
    payload: ReasonPayload,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    with begin_immediate(db):
        ref = db.get(Referral, referral_id)
        if ref is None:
            raise CareIQError("NOT_FOUND", "Referral not found.", 404)
        _check_referral_access(auth, ref)
        if ref.state in {"ARRIVED", "TREATMENT_COMPLETE", "COUNTER_REFERRAL_SENT", "CLOSED", "CANCELLED"}:
            raise CareIQError(
                "INVALID_STATE",
                f"Cancellation is strictly prohibited once referral state is '{ref.state}'.",
                409,
            )
        _check_version(ref, payload.version)
        prev = ref.state
        if ref.active_reservation_id:
            res = db.get(BedReservation, ref.active_reservation_id)
            if res and res.referral_id == ref.id:
                release_reservation_in_tx(db, res, actor_id=auth.id, reason=f"Referral cancelled: {payload.reason}")
            ref.active_reservation_id = None
        ref.state = "CANCELLED"
        ref.cancel_reason = payload.reason.strip()
        ref.version += 1
        ref.updated_at_utc = utc_iso()
        _log_event(db, ref, prev, "CANCELLED", auth, reason=payload.reason.strip())
    return _serialize_referral(ref, db, include_details=True)


@router.post("/referrals/{referral_id}/start-transfer")
def start_transfer(
    referral_id: str,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    _check_referral_access(auth, ref)
    if ref.state != "ACCEPTED":
        raise CareIQError("INVALID_STATE", "Transfer cannot start without hospital ACCEPTANCE.", 409)
    ref.state = "TRANSFER_STARTED"
    ref.version += 1
    ref.updated_at_utc = utc_iso()
    _log_event(db, ref, "ACCEPTED", "TRANSFER_STARTED", auth, reason="Patient departed sending hospital")
    db.commit()
    return _serialize_referral(ref, db, include_details=True)


@router.post("/referrals/{referral_id}/confirm-arrival")
def confirm_arrival(
    referral_id: str,
    auth: AuthenticatedUser = Depends(require_roles("receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    with begin_immediate(db):
        ref = db.get(Referral, referral_id)
        if ref is None:
            raise CareIQError("NOT_FOUND", "Referral not found.", 404)
        if ref.receiving_hospital_id not in auth.hospital_ids:
            raise CareIQError("FORBIDDEN", "Only receiving hospital can confirm arrival.", 403)
        if ref.state != "TRANSFER_STARTED":
            raise CareIQError("INVALID_STATE", f"Cannot confirm arrival from state '{ref.state}'.", 409)

        if not ref.active_reservation_id:
            raise CareIQError("RESERVATION_EXPIRED_NEEDS_REVIEW", "No active bed reservation found. Assign a bed before confirming arrival.", 409)
        res = db.get(BedReservation, ref.active_reservation_id)
        now_iso = utc_iso()
        if res is None or res.status != "ACTIVE" or res.expires_at_utc <= now_iso:
            raise CareIQError(
                "RESERVATION_EXPIRED_NEEDS_REVIEW",
                "Bed reservation expired or missing. Staff must allocate a new bed before committing occupancy.",
                409,
            )

        bed = db.get(Bed, res.bed_id)
        if bed is None or bed.status != "RESERVED":
            raise CareIQError("BED_STATE_CONFLICT", "Reserved bed is no longer in RESERVED state. Manual review required.", 409)

        res.status = "CONSUMED"
        res.closed_at_utc = now_iso
        bed.status = "OCCUPIED"
        bed.active_reservation_id = None
        bed.current_encounter_id = ref.encounter_id
        bed.version += 1
        bed.updated_at_utc = now_iso

        enc = db.get(Encounter, ref.encounter_id)
        if enc:
            enc.hospital_id = ref.receiving_hospital_id
            enc.ward_id = bed.ward_id
            enc.bed_id = bed.id
            enc.status = "ADMITTED"

        db.add(
            BedEvent(
                bed_id=bed.id,
                hospital_id=bed.hospital_id,
                from_status="RESERVED",
                to_status="OCCUPIED",
                encounter_id=ref.encounter_id,
                referral_id=ref.id,
                actor_id=auth.id,
                reason=f"Consumed reservation on arrival of {ref.referral_code}",
                created_at_utc=now_iso,
            )
        )
        hosp = db.get(Hospital, ref.receiving_hospital_id)
        if hosp:
            hosp.last_updated_utc = now_iso

        ref.state = "ARRIVED"
        ref.version += 1
        ref.updated_at_utc = now_iso
        _log_event(db, ref, "TRANSFER_STARTED", "ARRIVED", auth, reason=f"Patient arrived; occupying {bed.bed_code}")
    return _serialize_referral(ref, db, include_details=True)


@router.post("/referrals/{referral_id}/complete-treatment")
def complete_treatment(
    referral_id: str,
    payload: ReasonPayload,
    auth: AuthenticatedUser = Depends(require_roles("receiving_clinician", "discharge_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    if ref.receiving_hospital_id not in auth.hospital_ids:
        raise CareIQError("FORBIDDEN", "Only receiving hospital can mark treatment complete.", 403)
    if ref.state != "ARRIVED":
        raise CareIQError("INVALID_STATE", f"Cannot complete treatment from state '{ref.state}'.", 409)
    ref.state = "TREATMENT_COMPLETE"
    ref.version += 1
    ref.updated_at_utc = utc_iso()
    _log_event(db, ref, "ARRIVED", "TREATMENT_COMPLETE", auth, reason=payload.reason.strip())
    db.commit()
    return _serialize_referral(ref, db, include_details=True)


class CounterReferralPayload(BaseModel):
    treatment_completed: str = Field(min_length=5, max_length=3000)
    condition_at_return: str = Field(min_length=3, max_length=500)
    continuing_medicines: str = Field(min_length=2, max_length=2000)
    follow_up_instructions: str = Field(min_length=3, max_length=2000)


@router.post("/referrals/{referral_id}/counter-referral")
def send_counter_referral(
    referral_id: str,
    payload: CounterReferralPayload,
    auth: AuthenticatedUser = Depends(require_roles("receiving_clinician", "discharge_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    if ref.receiving_hospital_id not in auth.hospital_ids:
        raise CareIQError("FORBIDDEN", "Only receiving hospital can issue counter-referral.", 403)
    if ref.state not in {"ARRIVED", "TREATMENT_COMPLETE"}:
        raise CareIQError("INVALID_STATE", f"Cannot send counter-referral from state '{ref.state}'.", 409)
    prev = ref.state
    ref.counter_referral_json = json.dumps({**payload.model_dump(), "sent_at_utc": utc_iso(), "sent_by": auth.user.display_name})
    ref.state = "COUNTER_REFERRAL_SENT"
    ref.version += 1
    ref.updated_at_utc = utc_iso()
    _log_event(db, ref, prev, "COUNTER_REFERRAL_SENT", auth, reason="Treatment summary returned to originating hospital")
    db.commit()
    return _serialize_referral(ref, db, include_details=True)


@router.post("/referrals/{referral_id}/close")
def close_referral(
    referral_id: str,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    if ref.sending_hospital_id not in auth.hospital_ids:
        raise CareIQError("FORBIDDEN", "Only originating hospital can acknowledge and close loop.", 403)
    if ref.state != "COUNTER_REFERRAL_SENT":
        raise CareIQError("INVALID_STATE", "Counter-referral must be received before closing loop.", 409)
    ref.state = "CLOSED"
    ref.version += 1
    ref.updated_at_utc = utc_iso()
    _log_event(db, ref, "COUNTER_REFERRAL_SENT", "CLOSED", auth, reason="Originating clinic acknowledged counter-referral")
    db.commit()
    return _serialize_referral(ref, db, include_details=True)


@router.get("/referrals/{referral_id}/pdf")
def download_referral_pdf(
    referral_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ref = db.get(Referral, referral_id)
    if ref is None:
        raise CareIQError("NOT_FOUND", "Referral not found.", 404)
    _check_referral_access(auth, ref)
    data = _serialize_referral(ref, db)
    pdf_bytes = build_referral_pdf(data)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{ref.referral_code}.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/public/status/{token}")
def get_public_status(
    token: str,
    lang: str = Query(default="en", pattern="^(en|te)$"),
    db: Session = Depends(get_db),
) -> dict:
    """Minimal non-clinical family status view using unguessable hashed token."""
    thash = hash_token(token)
    ref = db.query(Referral).filter(Referral.public_status_token_hash == thash).first()
    if ref is None:
        raise CareIQError("NOT_FOUND", "Invalid or expired status link.", 404)
    rh = db.get(Hospital, ref.receiving_hospital_id) if ref.receiving_hospital_id else None
    dept = (
        db.query(Department)
        .filter(Department.hospital_id == ref.receiving_hospital_id, Department.code == ref.required_department_code)
        .first()
        if ref.receiving_hospital_id
        else None
    )
    return {
        "referral_code": ref.referral_code,
        "hospital_name": rh.name if rh else "Pending hospital assignment",
        "department_name": dept.name if dept else ref.required_department_code,
        "priority": ref.priority_final or ref.priority_suggested,
        "priority_label": get_priority_label(ref.priority_final or ref.priority_suggested, lang),
        "state": ref.state,
        "status_message": get_referral_status_text(ref.state, lang),
        "language": lang,
        "updated_at_utc": ref.updated_at_utc,
        "disclaimer": (
            "Synthetic academic prototype status only. No medical documents or clinical records are exposed on this page."
            if lang == "en"
            else "ఇది కేవలం నమూనా విద్యా ప్రోటోటైప్ స్థితి మాత్రమే. ఇక్కడ వైద్య రికార్డులు చూపబడవు."
        ),
    }

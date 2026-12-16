"""Admin-protected Patient & Doctor Registration review and Doctor Directory endpoints (CR-02)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import begin_immediate, get_db, utc_iso
from app.core.errors import CareIQError
from app.models import (
    DoctorDirectory,
    DoctorRegistration,
    Encounter,
    Hospital,
    Patient,
    PatientRegistration,
    RegistrationVerificationHistory,
)
from app.security.auth import AuthenticatedUser, require_roles
from app.services.audit import record_audit_event
from app.services.cr_helpers import (
    create_notification,
    generate_reference_code,
    validate_email_optional,
    validate_phone,
)
from app.services.storage import get_stored_bytes

router = APIRouter(prefix="/api/v1", tags=["registrations"])

_PAT_REG_TRANSITIONS = {
    "PENDING_REVIEW": {"UNDER_REVIEW", "APPROVED", "REJECTED", "ADDITIONAL_INFO_REQUIRED"},
    "UNDER_REVIEW": {"APPROVED", "REJECTED", "ADDITIONAL_INFO_REQUIRED"},
    "ADDITIONAL_INFO_REQUIRED": {"UNDER_REVIEW", "APPROVED", "REJECTED"},
    "APPROVED": set(),
    "REJECTED": {"UNDER_REVIEW"},
}

_DOC_REG_TRANSITIONS = {
    "PENDING_VERIFICATION": {"UNDER_REVIEW", "APPROVED", "REJECTED", "ADDITIONAL_INFO_REQUIRED"},
    "UNDER_REVIEW": {"APPROVED", "REJECTED", "ADDITIONAL_INFO_REQUIRED"},
    "ADDITIONAL_INFO_REQUIRED": {"UNDER_REVIEW", "APPROVED", "REJECTED"},
    "APPROVED": set(),
    "REJECTED": {"UNDER_REVIEW"},
}


class ReviewDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(UNDER_REVIEW|APPROVED|REJECTED|ADDITIONAL_INFO_REQUIRED)$")
    notes: str = Field(default="", max_length=1000)
    rejection_reason: str | None = Field(default=None, max_length=600)
    version: int | None = None
    on_behalf_of_clinician: str | None = Field(default=None, max_length=160)


class ConvertPatientRequest(BaseModel):
    hospital_id: str | None = Field(default=None, max_length=64)
    allergies_summary: str = Field(default="Unknown / not yet recorded", max_length=300)
    chief_complaint: str | None = Field(default=None, max_length=500)


class DoctorCreateUpdateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    mobile_number: str = Field(min_length=7, max_length=32)
    email: str = Field(min_length=3, max_length=160)
    qualification: str = Field(min_length=2, max_length=160)
    specialization: str = Field(min_length=2, max_length=160)
    medical_registration_number: str = Field(min_length=2, max_length=80)
    registration_council: str = Field(min_length=2, max_length=160)
    hospital_id: str | None = Field(default=None, max_length=64)
    hospital_or_clinic_name: str = Field(min_length=2, max_length=200)
    department: str = Field(min_length=2, max_length=120)
    years_experience: int = Field(default=0, ge=0, le=80)
    professional_address: str = Field(default="", max_length=500)
    city: str = Field(min_length=2, max_length=120)
    state: str = Field(min_length=2, max_length=120)
    availability_status: str = Field(default="UNKNOWN", pattern="^(AVAILABLE|ON_CALL|BUSY|ON_LEAVE|UNKNOWN)$")
    availability_notes: str | None = Field(default=None, max_length=500)


class DoctorAvailabilityRequest(BaseModel):
    availability_status: str = Field(pattern="^(AVAILABLE|ON_CALL|BUSY|ON_LEAVE|UNKNOWN)$")
    availability_notes: str | None = Field(default=None, max_length=500)


def _serialize_pat_reg(r: PatientRegistration, hosp_map: dict[str, str], shared_phone_counts: dict[str, int]) -> dict:
    return {
        "id": r.id,
        "reference_code": r.reference_code,
        "full_name": r.full_name,
        "dob_iso": r.dob_iso,
        "age": r.age,
        "gender": r.gender,
        "mobile_number": r.mobile_number,
        "shared_phone_count": shared_phone_counts.get(r.mobile_number, 1),
        "email": r.email,
        "address": r.address,
        "city_or_village": r.city_or_village,
        "district": r.district,
        "state": r.state,
        "pin_code": r.pin_code,
        "preferred_hospital_id": r.preferred_hospital_id,
        "preferred_hospital_name": hosp_map.get(r.preferred_hospital_id or "", None),
        "emergency_contact_name": r.emergency_contact_name,
        "emergency_contact_number": r.emergency_contact_number,
        "registration_purpose": r.registration_purpose,
        "brief_health_concern": r.brief_health_concern,
        "status": r.status,
        "review_notes": r.review_notes,
        "rejection_reason": r.rejection_reason,
        "reviewed_by_admin_id": r.reviewed_by_admin_id,
        "reviewed_at_utc": r.reviewed_at_utc,
        "converted_patient_id": r.converted_patient_id,
        "version": r.version,
        "created_at_utc": r.created_at_utc,
        "updated_at_utc": r.updated_at_utc,
    }


def _serialize_doc_reg(r: DoctorRegistration) -> dict:
    return {
        "id": r.id,
        "reference_code": r.reference_code,
        "full_name": r.full_name,
        "mobile_number": r.mobile_number,
        "email": r.email,
        "city": r.city,
        "state": r.state,
        "qualification": r.qualification,
        "specialization": r.specialization,
        "medical_registration_number": r.medical_registration_number,
        "registration_council": r.registration_council,
        "hospital_or_clinic_name": r.hospital_or_clinic_name,
        "department": r.department,
        "years_experience": r.years_experience,
        "professional_address": r.professional_address,
        "availability_notes": r.availability_notes,
        "has_proof_document": r.proof_storage_key is not None,
        "proof_filename": r.proof_filename_sanitized,
        "proof_mime_type": r.proof_mime_type,
        "status": r.status,
        "verification_notes": r.verification_notes,
        "rejection_reason": r.rejection_reason,
        "reviewed_by_admin_id": r.reviewed_by_admin_id,
        "reviewed_at_utc": r.reviewed_at_utc,
        "directory_doctor_id": r.directory_doctor_id,
        "verification_disclaimer": "Administrative academic review only — not verified against an official medical council registry.",
        "version": r.version,
        "created_at_utc": r.created_at_utc,
        "updated_at_utc": r.updated_at_utc,
    }


def _serialize_doctor(d: DoctorDirectory, hosp_map: dict[str, str]) -> dict:
    return {
        "id": d.id,
        "source_registration_id": d.source_registration_id,
        "full_name": d.full_name,
        "mobile_number": d.mobile_number,
        "email": d.email,
        "qualification": d.qualification,
        "specialization": d.specialization,
        "medical_registration_number": d.medical_registration_number,
        "registration_council": d.registration_council,
        "hospital_id": d.hospital_id,
        "hospital_name": hosp_map.get(d.hospital_id or "", None),
        "hospital_or_clinic_name": d.hospital_or_clinic_name,
        "department": d.department,
        "years_experience": d.years_experience,
        "professional_address": d.professional_address,
        "city": d.city,
        "state": d.state,
        "availability_status": d.availability_status,
        "availability_notes": d.availability_notes,
        "last_availability_update_utc": d.last_availability_update_utc,
        "is_active": d.is_active,
        "verification_status": d.verification_status,
        "created_at_utc": d.created_at_utc,
        "updated_at_utc": d.updated_at_utc,
    }


# ---------------------------------------------------------------------------
# Patient Registrations
# ---------------------------------------------------------------------------


@router.get("/registrations/patients")
def list_patient_registrations(
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(PatientRegistration)
    if status and status != "ALL":
        query = query.filter(PatientRegistration.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                PatientRegistration.full_name.ilike(like),
                PatientRegistration.reference_code.ilike(like),
                PatientRegistration.mobile_number.ilike(like),
                PatientRegistration.city_or_village.ilike(like),
            )
        )
    rows = query.order_by(PatientRegistration.created_at_utc.desc()).limit(limit).all()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    phone_counts: dict[str, int] = {}
    for p in db.query(PatientRegistration.mobile_number).all():
        phone_counts[p[0]] = phone_counts.get(p[0], 0) + 1
    return {"items": [_serialize_pat_reg(r, hosp_map, phone_counts) for r in rows], "total": len(rows)}


@router.get("/registrations/patients/{reg_id}")
def get_patient_registration(
    reg_id: str,
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    reg = db.get(PatientRegistration, reg_id)
    if reg is None:
        raise CareIQError("NOT_FOUND", "Patient registration not found.", 404)
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    same_phone = db.query(PatientRegistration).filter(PatientRegistration.mobile_number == reg.mobile_number).count()
    hist = (
        db.query(RegistrationVerificationHistory)
        .filter(
            RegistrationVerificationHistory.registration_type == "PATIENT",
            RegistrationVerificationHistory.registration_id == reg.id,
        )
        .order_by(RegistrationVerificationHistory.created_at_utc.asc())
        .all()
    )
    return {
        "registration": _serialize_pat_reg(reg, hosp_map, {reg.mobile_number: same_phone}),
        "history": [
            {
                "id": h.id,
                "from_status": h.from_status,
                "to_status": h.to_status,
                "notes": h.notes,
                "actor_admin_id": h.actor_admin_id,
                "created_at_utc": h.created_at_utc,
            }
            for h in hist
        ],
    }


@router.post("/registrations/patients/{reg_id}/review")
def review_patient_registration(
    reg_id: str,
    payload: ReviewDecisionRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    with begin_immediate(db):
        reg = db.get(PatientRegistration, reg_id)
        if reg is None:
            raise CareIQError("NOT_FOUND", "Patient registration not found.", 404)
        if payload.version is not None and reg.version != payload.version:
            raise CareIQError("STALE_VERSION", "This registration was updated elsewhere. Refresh and retry.", 409)
        if payload.decision != reg.status and payload.decision not in _PAT_REG_TRANSITIONS.get(reg.status, set()):
            raise CareIQError("INVALID_TRANSITION", f"Cannot transition from {reg.status} to {payload.decision}.", 409)
        if payload.decision in ("REJECTED", "ADDITIONAL_INFO_REQUIRED") and not (payload.rejection_reason or payload.notes).strip():
            raise CareIQError("REASON_REQUIRED", "A reason or note is required for rejection or additional-info requests.", 422)

        prev = reg.status
        now = utc_iso()
        reg.status = payload.decision
        reg.review_notes = payload.notes.strip() or reg.review_notes
        if payload.decision in ("REJECTED", "ADDITIONAL_INFO_REQUIRED"):
            reg.rejection_reason = (payload.rejection_reason or payload.notes).strip()
        reg.reviewed_by_admin_id = auth.id
        reg.reviewed_at_utc = now
        reg.updated_at_utc = now
        reg.version += 1

        db.add(
            RegistrationVerificationHistory(
                registration_type="PATIENT",
                registration_id=reg.id,
                from_status=prev,
                to_status=payload.decision,
                notes=(payload.rejection_reason or payload.notes or f"Status updated to {payload.decision}").strip(),
                actor_admin_id=auth.id,
                created_at_utc=now,
            )
        )
        record_audit_event(
            db,
            entity_type="patient_registration",
            entity_id=reg.id,
            event_type=f"PATIENT_REG_{payload.decision}",
            actor_id=auth.id,
            actor_role="admin",
            hospital_id=reg.preferred_hospital_id or auth.primary_hospital_id,
            on_behalf_of_clinician=payload.on_behalf_of_clinician,
            reason=payload.rejection_reason or payload.notes or payload.decision,
            diff={"from_status": prev, "to_status": payload.decision, "reference_code": reg.reference_code},
        )
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    same_phone = db.query(PatientRegistration).filter(PatientRegistration.mobile_number == reg.mobile_number).count()
    return {"registration": _serialize_pat_reg(reg, hosp_map, {reg.mobile_number: same_phone})}


@router.post("/registrations/patients/{reg_id}/convert-to-patient", status_code=201)
def convert_registration_to_patient(
    reg_id: str,
    payload: ConvertPatientRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    import json as _json

    with begin_immediate(db):
        reg = db.get(PatientRegistration, reg_id)
        if reg is None:
            raise CareIQError("NOT_FOUND", "Patient registration not found.", 404)
        if reg.converted_patient_id:
            existing_pat = db.get(Patient, reg.converted_patient_id)
            if existing_pat is not None:
                return {
                    "already_converted": True,
                    "patient_id": existing_pat.id,
                    "mrn": existing_pat.mrn,
                    "registration_id": reg.id,
                }
        if reg.status != "APPROVED":
            raise CareIQError(
                "APPROVAL_REQUIRED",
                "Only APPROVED patient registrations can be converted into active patient records.",
                409,
            )

        hosp_id = payload.hospital_id or reg.preferred_hospital_id or auth.primary_hospital_id
        if not db.get(Hospital, hosp_id):
            raise CareIQError("INVALID_HOSPITAL", "Target hospital was not found.", 422)
        if not auth.can_access_hospital(hosp_id):
            raise CareIQError("FORBIDDEN", "You do not have access to convert patients into this hospital.", 403)

        sex_map = {"M": "M", "F": "F", "O": "O", "PREFER_NOT_TO_SAY": "O"}
        mrn = generate_reference_code("SYN-REG")
        while db.query(Patient).filter(Patient.mrn == mrn).first():
            mrn = generate_reference_code("SYN-REG")

        now = utc_iso()
        pat = Patient(
            mrn=mrn,
            full_name=reg.full_name,
            age=reg.age,
            dob_iso=reg.dob_iso,
            sex=sex_map.get(reg.gender, "O"),
            phone_synthetic=reg.mobile_number,
            address_synthetic=f"{reg.address}, {reg.city_or_village}, {reg.state} {reg.pin_code}",
            origin_hospital_id=hosp_id,
            known_allergies_json=_json.dumps([payload.allergies_summary.strip() or "Unknown / not yet recorded"]),
            medical_history_json="[]",
            is_synthetic=True,
            created_by_id=auth.id,
            created_at_utc=now,
            updated_at_utc=now,
        )
        db.add(pat)
        db.flush()

        enc = Encounter(
            patient_id=pat.id,
            hospital_id=hosp_id,
            attending_clinician_id=auth.id,
            status="OPEN",
            admitted_at_utc=now,
            chief_complaint=(payload.chief_complaint or reg.brief_health_concern or reg.registration_purpose)[:500],
            created_at_utc=now,
        )
        db.add(enc)
        db.flush()

        reg.converted_patient_id = pat.id
        reg.updated_at_utc = now
        reg.version += 1

        db.add(
            RegistrationVerificationHistory(
                registration_type="PATIENT",
                registration_id=reg.id,
                from_status="APPROVED",
                to_status="APPROVED",
                notes=f"Converted to active patient record {pat.mrn} (hospital {hosp_id}).",
                actor_admin_id=auth.id,
                created_at_utc=now,
            )
        )
        create_notification(
            db,
            category="PATIENT_REGISTRATION",
            severity="INFO",
            title=f"Patient Record Created: {pat.mrn}",
            message=f"Registration {reg.reference_code} ({reg.full_name}) converted to active patient chart.",
            entity_type="patient",
            entity_id=pat.id,
            action_url=f"/admin/patients/{pat.id}",
        )
        record_audit_event(
            db,
            entity_type="patient_registration",
            entity_id=reg.id,
            event_type="PATIENT_REG_CONVERTED",
            actor_id=auth.id,
            actor_role="admin",
            hospital_id=hosp_id,
            reason="Approved public registration converted to active synthetic patient record",
            diff={"patient_id": pat.id, "encounter_id": enc.id, "mrn": pat.mrn, "reference_code": reg.reference_code},
        )
    return {
        "already_converted": False,
        "registration_id": reg.id,
        "patient_id": pat.id,
        "encounter_id": enc.id,
        "mrn": pat.mrn,
        "hospital_id": hosp_id,
    }


# ---------------------------------------------------------------------------
# Doctor Registrations & Proof Download
# ---------------------------------------------------------------------------


@router.get("/registrations/doctors")
def list_doctor_registrations(
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(DoctorRegistration)
    if status and status != "ALL":
        query = query.filter(DoctorRegistration.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                DoctorRegistration.full_name.ilike(like),
                DoctorRegistration.reference_code.ilike(like),
                DoctorRegistration.medical_registration_number.ilike(like),
                DoctorRegistration.specialization.ilike(like),
            )
        )
    rows = query.order_by(DoctorRegistration.created_at_utc.desc()).limit(limit).all()
    return {"items": [_serialize_doc_reg(r) for r in rows], "total": len(rows)}


@router.get("/registrations/doctors/{reg_id}")
def get_doctor_registration(
    reg_id: str,
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    reg = db.get(DoctorRegistration, reg_id)
    if reg is None:
        raise CareIQError("NOT_FOUND", "Doctor registration not found.", 404)
    hist = (
        db.query(RegistrationVerificationHistory)
        .filter(
            RegistrationVerificationHistory.registration_type == "DOCTOR",
            RegistrationVerificationHistory.registration_id == reg.id,
        )
        .order_by(RegistrationVerificationHistory.created_at_utc.asc())
        .all()
    )
    return {
        "registration": _serialize_doc_reg(reg),
        "history": [
            {
                "id": h.id,
                "from_status": h.from_status,
                "to_status": h.to_status,
                "notes": h.notes,
                "actor_admin_id": h.actor_admin_id,
                "created_at_utc": h.created_at_utc,
            }
            for h in hist
        ],
    }


@router.get("/registrations/doctors/{reg_id}/proof/download")
def download_doctor_proof(
    reg_id: str,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    reg = db.get(DoctorRegistration, reg_id)
    if reg is None or not reg.proof_storage_key:
        raise CareIQError("NOT_FOUND", "No proof document is attached to this doctor registration.", 404)
    data = get_stored_bytes(reg.proof_storage_key, subdir="doctor_proofs")
    record_audit_event(
        db,
        entity_type="doctor_registration",
        entity_id=reg.id,
        event_type="DOCTOR_PROOF_ACCESSED",
        actor_id=auth.id,
        actor_role="admin",
        reason="Admin downloaded doctor qualification proof for verification review",
    )
    db.commit()
    safe_name = (reg.proof_filename_sanitized or "proof").replace('"', "_").replace("\r", "").replace("\n", "")
    return Response(
        content=data,
        media_type=reg.proof_mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/registrations/doctors/{reg_id}/review")
def review_doctor_registration(
    reg_id: str,
    payload: ReviewDecisionRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    with begin_immediate(db):
        reg = db.get(DoctorRegistration, reg_id)
        if reg is None:
            raise CareIQError("NOT_FOUND", "Doctor registration not found.", 404)
        if payload.version is not None and reg.version != payload.version:
            raise CareIQError("STALE_VERSION", "This registration was updated elsewhere. Refresh and retry.", 409)
        if payload.decision != reg.status and payload.decision not in _DOC_REG_TRANSITIONS.get(reg.status, set()):
            raise CareIQError("INVALID_TRANSITION", f"Cannot transition from {reg.status} to {payload.decision}.", 409)
        if payload.decision in ("REJECTED", "ADDITIONAL_INFO_REQUIRED") and not (payload.rejection_reason or payload.notes).strip():
            raise CareIQError("REASON_REQUIRED", "A reason or note is required for rejection or additional-info requests.", 422)

        prev = reg.status
        now = utc_iso()
        reg.status = payload.decision
        reg.verification_notes = payload.notes.strip() or reg.verification_notes
        if payload.decision in ("REJECTED", "ADDITIONAL_INFO_REQUIRED"):
            reg.rejection_reason = (payload.rejection_reason or payload.notes).strip()
        reg.reviewed_by_admin_id = auth.id
        reg.reviewed_at_utc = now
        reg.updated_at_utc = now
        reg.version += 1

        created_doc_id = reg.directory_doctor_id
        if payload.decision == "APPROVED" and not reg.directory_doctor_id:
            existing_doc = (
                db.query(DoctorDirectory)
                .filter(DoctorDirectory.medical_registration_number == reg.medical_registration_number)
                .first()
            )
            if existing_doc is not None:
                reg.directory_doctor_id = existing_doc.id
                created_doc_id = existing_doc.id
            else:
                doc = DoctorDirectory(
                    source_registration_id=reg.id,
                    full_name=reg.full_name,
                    mobile_number=reg.mobile_number,
                    email=reg.email,
                    qualification=reg.qualification,
                    specialization=reg.specialization,
                    medical_registration_number=reg.medical_registration_number,
                    registration_council=reg.registration_council,
                    hospital_or_clinic_name=reg.hospital_or_clinic_name,
                    department=reg.department,
                    years_experience=reg.years_experience,
                    professional_address=reg.professional_address,
                    city=reg.city,
                    state=reg.state,
                    availability_status="AVAILABLE",
                    availability_notes=reg.availability_notes,
                    last_availability_update_utc=now,
                    is_active=True,
                    verification_status="ADMIN_REVIEWED_ACADEMIC",
                    created_at_utc=now,
                    updated_at_utc=now,
                )
                db.add(doc)
                db.flush()
                reg.directory_doctor_id = doc.id
                created_doc_id = doc.id

        db.add(
            RegistrationVerificationHistory(
                registration_type="DOCTOR",
                registration_id=reg.id,
                from_status=prev,
                to_status=payload.decision,
                notes=(
                    payload.rejection_reason
                    or payload.notes
                    or f"Administrative academic review status changed to {payload.decision}"
                ).strip(),
                actor_admin_id=auth.id,
                created_at_utc=now,
            )
        )
        record_audit_event(
            db,
            entity_type="doctor_registration",
            entity_id=reg.id,
            event_type=f"DOCTOR_REG_{payload.decision}",
            actor_id=auth.id,
            actor_role="admin",
            hospital_id=auth.primary_hospital_id,
            reason=payload.rejection_reason or payload.notes or payload.decision,
            diff={
                "from_status": prev,
                "to_status": payload.decision,
                "reference_code": reg.reference_code,
                "directory_doctor_id": created_doc_id,
                "academic_admin_review_only": True,
            },
        )
    return {"registration": _serialize_doc_reg(reg), "directory_doctor_id": created_doc_id}


# ---------------------------------------------------------------------------
# Doctor Directory CRUD
# ---------------------------------------------------------------------------


@router.get("/doctors")
def list_doctors(
    q: str | None = Query(default=None),
    specialization: str | None = Query(default=None),
    availability_status: str | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(DoctorDirectory)
    if not include_inactive:
        query = query.filter(DoctorDirectory.is_active.is_(True))
    if specialization and specialization != "ALL":
        query = query.filter(DoctorDirectory.specialization == specialization)
    if availability_status and availability_status != "ALL":
        query = query.filter(DoctorDirectory.availability_status == availability_status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                DoctorDirectory.full_name.ilike(like),
                DoctorDirectory.medical_registration_number.ilike(like),
                DoctorDirectory.specialization.ilike(like),
                DoctorDirectory.hospital_or_clinic_name.ilike(like),
            )
        )
    rows = query.order_by(DoctorDirectory.full_name.asc()).all()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    return {"items": [_serialize_doctor(d, hosp_map) for d in rows], "total": len(rows)}


@router.post("/doctors", status_code=201)
def create_doctor(
    payload: DoctorCreateUpdateRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    regno = payload.medical_registration_number.strip().upper()
    if db.query(DoctorDirectory).filter(DoctorDirectory.medical_registration_number == regno).first():
        raise CareIQError("DUPLICATE_REG_NO", "A doctor with this medical registration number already exists.", 409)
    phone = validate_phone(payload.mobile_number, "Mobile number")
    email = validate_email_optional(payload.email)
    if not email:
        raise CareIQError("INVALID_EMAIL", "A valid email address is required.", 422)
    if payload.hospital_id and db.get(Hospital, payload.hospital_id) is None:
        raise CareIQError("INVALID_HOSPITAL", "Selected hospital not found.", 422)
    now = utc_iso()
    doc = DoctorDirectory(
        full_name=payload.full_name.strip(),
        mobile_number=phone,
        email=email,
        qualification=payload.qualification.strip(),
        specialization=payload.specialization.strip(),
        medical_registration_number=regno,
        registration_council=payload.registration_council.strip(),
        hospital_id=payload.hospital_id,
        hospital_or_clinic_name=payload.hospital_or_clinic_name.strip(),
        department=payload.department.strip(),
        years_experience=payload.years_experience,
        professional_address=payload.professional_address.strip(),
        city=payload.city.strip(),
        state=payload.state.strip(),
        availability_status=payload.availability_status,
        availability_notes=(payload.availability_notes or "").strip() or None,
        last_availability_update_utc=now,
        is_active=True,
        verification_status="ADMIN_REVIEWED_ACADEMIC",
        created_at_utc=now,
        updated_at_utc=now,
    )
    db.add(doc)
    db.flush()
    record_audit_event(
        db,
        entity_type="doctor_directory",
        entity_id=doc.id,
        event_type="DOCTOR_CREATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=doc.hospital_id or auth.primary_hospital_id,
        diff={"full_name": doc.full_name, "reg_no": regno},
    )
    db.commit()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    return {"doctor": _serialize_doctor(doc, hosp_map)}


@router.put("/doctors/{doc_id}")
def update_doctor(
    doc_id: str,
    payload: DoctorCreateUpdateRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    doc = db.get(DoctorDirectory, doc_id)
    if doc is None:
        raise CareIQError("NOT_FOUND", "Doctor record not found.", 404)
    regno = payload.medical_registration_number.strip().upper()
    dup = (
        db.query(DoctorDirectory)
        .filter(DoctorDirectory.medical_registration_number == regno, DoctorDirectory.id != doc_id)
        .first()
    )
    if dup is not None:
        raise CareIQError("DUPLICATE_REG_NO", "Another doctor already uses this registration number.", 409)
    phone = validate_phone(payload.mobile_number, "Mobile number")
    email = validate_email_optional(payload.email)
    if not email:
        raise CareIQError("INVALID_EMAIL", "Valid email required.", 422)
    if payload.hospital_id and db.get(Hospital, payload.hospital_id) is None:
        raise CareIQError("INVALID_HOSPITAL", "Selected hospital not found.", 422)
    doc.full_name = payload.full_name.strip()
    doc.mobile_number = phone
    doc.email = email
    doc.qualification = payload.qualification.strip()
    doc.specialization = payload.specialization.strip()
    doc.medical_registration_number = regno
    doc.registration_council = payload.registration_council.strip()
    doc.hospital_id = payload.hospital_id
    doc.hospital_or_clinic_name = payload.hospital_or_clinic_name.strip()
    doc.department = payload.department.strip()
    doc.years_experience = payload.years_experience
    doc.professional_address = payload.professional_address.strip()
    doc.city = payload.city.strip()
    doc.state = payload.state.strip()
    doc.availability_status = payload.availability_status
    doc.availability_notes = (payload.availability_notes or "").strip() or None
    now = utc_iso()
    doc.last_availability_update_utc = now
    doc.updated_at_utc = now
    record_audit_event(
        db,
        entity_type="doctor_directory",
        entity_id=doc.id,
        event_type="DOCTOR_UPDATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=doc.hospital_id or auth.primary_hospital_id,
    )
    db.commit()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    return {"doctor": _serialize_doctor(doc, hosp_map)}


@router.patch("/doctors/{doc_id}/availability")
def update_doctor_availability(
    doc_id: str,
    payload: DoctorAvailabilityRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    doc = db.get(DoctorDirectory, doc_id)
    if doc is None:
        raise CareIQError("NOT_FOUND", "Doctor record not found.", 404)
    now = utc_iso()
    prev = doc.availability_status
    doc.availability_status = payload.availability_status
    doc.availability_notes = (payload.availability_notes or "").strip() or doc.availability_notes
    doc.last_availability_update_utc = now
    doc.updated_at_utc = now
    record_audit_event(
        db,
        entity_type="doctor_directory",
        entity_id=doc.id,
        event_type="DOCTOR_AVAILABILITY_UPDATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=doc.hospital_id or auth.primary_hospital_id,
        diff={"from": prev, "to": doc.availability_status},
    )
    db.commit()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    return {"doctor": _serialize_doctor(doc, hosp_map)}


@router.patch("/doctors/{doc_id}/toggle-active")
def toggle_doctor_active(
    doc_id: str,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    doc = db.get(DoctorDirectory, doc_id)
    if doc is None:
        raise CareIQError("NOT_FOUND", "Doctor record not found.", 404)
    doc.is_active = not doc.is_active
    doc.updated_at_utc = utc_iso()
    record_audit_event(
        db,
        entity_type="doctor_directory",
        entity_id=doc.id,
        event_type="DOCTOR_ACTIVATED" if doc.is_active else "DOCTOR_DEACTIVATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=doc.hospital_id or auth.primary_hospital_id,
    )
    db.commit()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    return {"doctor": _serialize_doctor(doc, hosp_map)}

"""Public unauthenticated endpoints for CR-02 / CR-04 / CR-05.

SECURITY CONTRACT:
- Never expose patient records, internal hospital capacity/statistics,
  non-public ambulance driver contacts, or doctor proof documents.
- Rate-limited per IP; duplicate-protected via idempotency keys.
- Public registrations NEVER create login credentials.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import (
    Ambulance,
    ConsentRecord,
    DoctorRegistration,
    EmergencyCase,
    EmergencyStatusHistory,
    Hospital,
    PatientRegistration,
)
from app.security.auth import public_rate_limiter
from app.services.audit import record_audit_event
from app.services.cr_helpers import (
    compute_age_from_dob,
    create_notification,
    delete_doctor_proof_file,
    generate_reference_code,
    hash_ip,
    save_doctor_proof_upload,
    suggest_emergency_priority,
    validate_email_optional,
    validate_phone,
    validate_pin,
)

router = APIRouter(prefix="/api/v1/public", tags=["public"])

_PUBLIC_MAX_REQUESTS = 20
_PUBLIC_WINDOW_SECONDS = 900  # 15 min


def _check_public_rate_limit(request: Request, bucket: str) -> str:
    client_ip = request.client.host if request.client else "unknown"
    key = f"pub:{bucket}:{client_ip}"
    if not public_rate_limiter.check_and_record(key, _PUBLIC_MAX_REQUESTS, _PUBLIC_WINDOW_SECONDS):
        raise CareIQError(
            "RATE_LIMITED",
            "Too many public submissions from this network. Please wait a few minutes and try again.",
            429,
        )
    return client_ip


class PublicPatientRegistrationRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    dob_iso: str | None = Field(default=None, max_length=20)
    age: int | None = Field(default=None, ge=0, le=130)
    gender: str = Field(pattern="^(M|F|O|PREFER_NOT_TO_SAY)$")
    mobile_number: str = Field(min_length=7, max_length=32)
    email: str | None = Field(default=None, max_length=160)
    address: str = Field(min_length=4, max_length=500)
    city_or_village: str = Field(min_length=2, max_length=120)
    district: str = Field(min_length=2, max_length=120)
    state: str = Field(min_length=2, max_length=120)
    pin_code: str = Field(min_length=5, max_length=16)
    preferred_hospital_id: str | None = Field(default=None, max_length=64)
    emergency_contact_name: str | None = Field(default=None, max_length=160)
    emergency_contact_number: str | None = Field(default=None, max_length=32)
    registration_purpose: str = Field(min_length=2, max_length=160)
    brief_health_concern: str | None = Field(default=None, max_length=800)
    privacy_acknowledged: bool
    idempotency_key: str | None = Field(default=None, max_length=128)


class PublicEmergencyRequest(BaseModel):
    requester_name: str = Field(min_length=2, max_length=160)
    contact_number: str = Field(min_length=7, max_length=40)
    preferred_contact_method: str = Field(default="PHONE", pattern="^(PHONE|SMS|CALLBACK)$")
    location_text: str = Field(min_length=4, max_length=500)
    reported_concern: str = Field(min_length=4, max_length=1000)
    reported_urgency: str = Field(default="HIGH", pattern="^(CRITICAL|HIGH|MODERATE|LOW)$")
    privacy_acknowledged: bool
    emergency_disclaimer_acknowledged: bool
    idempotency_key: str | None = Field(default=None, max_length=128)


@router.get("/hospitals")
def list_public_hospitals(db: Session = Depends(get_db)) -> dict:
    """Safe minimal directory of demo hospitals for public landing/registration dropdowns."""
    rows = db.query(Hospital).order_by(Hospital.name.asc()).all()
    return {
        "academic_prototype": True,
        "hospitals": [
            {
                "id": h.id,
                "code": h.code,
                "name": h.name,
                "level": h.level,
                "address": h.address,
                "has_emergency": h.has_emergency,
                "is_demo": h.is_demo,
            }
            for h in rows
        ],
    }


@router.get("/emergency-contacts")
def list_public_emergency_contacts(db: Session = Depends(get_db)) -> dict:
    """Return ONLY ambulances explicitly authorized for public listing + official reference disclaimer."""
    rows = (
        db.query(Ambulance)
        .filter(Ambulance.is_active.is_(True), Ambulance.is_publicly_listed.is_(True))
        .order_by(Ambulance.ambulance_type.asc(), Ambulance.driver_code.asc())
        .all()
    )
    return {
        "academic_prototype": True,
        "disclaimer": (
            "CareIQ is an academic decision-support prototype and is NOT an actively monitored "
            "emergency dispatch service. All ambulance entries below are fictional demonstration records "
            "with non-dialable placeholder numbers. In a real emergency, call your official local emergency "
            "response number (e.g., 108 / 112 in India) immediately."
        ),
        "official_reference_numbers": [
            {"label": "National Emergency Number (India — Reference)", "number": "112", "note": "Official public emergency service (external to CareIQ)"},
            {"label": "Ambulance / Medical Emergency (India — Reference)", "number": "108", "note": "Official public ambulance service (external to CareIQ)"},
        ],
        "authorized_demo_ambulances": [
            {
                "driver_code": a.driver_code,
                "service_provider": a.service_provider,
                "ambulance_type": a.ambulance_type,
                "service_area": a.service_area,
                "city_or_district": a.city_or_district,
                "primary_phone": a.primary_phone,
                "availability_status": a.availability_status,
                "last_availability_update_utc": a.last_availability_update_utc,
                "is_synthetic_demo": a.is_synthetic_demo,
            }
            for a in rows
        ],
    }


@router.post("/registrations/patient", status_code=201)
def submit_patient_registration(
    payload: PublicPatientRegistrationRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    client_ip = _check_public_rate_limit(request, "pat_reg")

    if not payload.privacy_acknowledged:
        raise CareIQError(
            "CONSENT_REQUIRED",
            "Please acknowledge the privacy and academic prototype notice before submitting.",
            422,
        )

    idemp_key = (request.headers.get("Idempotency-Key") or payload.idempotency_key or "").strip()[:128] or None
    if idemp_key:
        existing = db.query(PatientRegistration).filter(PatientRegistration.idempotency_key == idemp_key).first()
        if existing is not None:
            return {
                "registration_type": "PATIENT",
                "reference_code": existing.reference_code,
                "status": existing.status,
                "created_at_utc": existing.created_at_utc,
                "duplicate_replay": True,
                "message": "Your registration was already received under this reference number.",
            }

    mobile = validate_phone(payload.mobile_number, "Mobile number")
    ec_mobile = (
        validate_phone(payload.emergency_contact_number, "Emergency contact number")
        if payload.emergency_contact_number and payload.emergency_contact_number.strip()
        else None
    )
    email = validate_email_optional(payload.email)
    pin = validate_pin(payload.pin_code)

    dob_iso = (payload.dob_iso or "").strip() or None
    if dob_iso:
        age = compute_age_from_dob(dob_iso)
    elif payload.age is not None:
        age = payload.age
    else:
        raise CareIQError("AGE_OR_DOB_REQUIRED", "Please provide either date of birth or age.", 422)

    pref_hosp_id = (payload.preferred_hospital_id or "").strip() or None
    if pref_hosp_id:
        if db.get(Hospital, pref_hosp_id) is None:
            raise CareIQError("INVALID_HOSPITAL", "Selected preferred hospital was not found.", 422)

    ref_code = generate_reference_code("CREG-PAT")
    while db.query(PatientRegistration).filter(PatientRegistration.reference_code == ref_code).first():
        ref_code = generate_reference_code("CREG-PAT")

    now = utc_iso()
    reg = PatientRegistration(
        reference_code=ref_code,
        idempotency_key=idemp_key,
        full_name=payload.full_name.strip(),
        dob_iso=dob_iso,
        age=age,
        gender=payload.gender,
        mobile_number=mobile,
        email=email,
        address=payload.address.strip(),
        city_or_village=payload.city_or_village.strip(),
        district=payload.district.strip(),
        state=payload.state.strip(),
        pin_code=pin,
        preferred_hospital_id=pref_hosp_id,
        emergency_contact_name=(payload.emergency_contact_name or "").strip() or None,
        emergency_contact_number=ec_mobile,
        registration_purpose=payload.registration_purpose.strip(),
        brief_health_concern=(payload.brief_health_concern or "").strip() or None,
        status="PENDING_REVIEW",
        created_at_utc=now,
        updated_at_utc=now,
    )
    try:
        db.add(reg)
        db.flush()

        db.add(
            ConsentRecord(
                subject_type="PATIENT_REG",
                subject_id=reg.id,
                consent_version="1.0-academic",
                privacy_acknowledged=True,
                emergency_disclaimer_acknowledged=False,
                ip_hash=hash_ip(client_ip),
                created_at_utc=now,
            )
        )
        create_notification(
            db,
            category="PATIENT_REGISTRATION",
            severity="INFO",
            title=f"New Patient Registration: {reg.reference_code}",
            message=f"{reg.full_name} ({reg.city_or_village}) submitted a registration awaiting admin review.",
            entity_type="patient_registration",
            entity_id=reg.id,
            action_url="/admin/registrations/patients",
        )
        record_audit_event(
            db,
            entity_type="patient_registration",
            entity_id=reg.id,
            event_type="PUBLIC_PATIENT_REGISTERED",
            hospital_id=pref_hosp_id,
            reason="Unauthenticated public patient registration submitted (no login account created)",
            diff={"reference_code": reg.reference_code, "city": reg.city_or_village, "status": reg.status},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        if idemp_key:
            existing = db.query(PatientRegistration).filter(PatientRegistration.idempotency_key == idemp_key).first()
            if existing is not None:
                return {
                    "registration_type": "PATIENT",
                    "reference_code": existing.reference_code,
                    "status": existing.status,
                    "created_at_utc": existing.created_at_utc,
                    "duplicate_replay": True,
                    "message": "Your registration was already received under this reference number.",
                }
        raise

    # Note: Do NOT expose internal DB id or full personal data back needlessly; reference_code suffices.
    return {
        "registration_type": "PATIENT",
        "reference_code": reg.reference_code,
        "status": reg.status,
        "created_at_utc": reg.created_at_utc,
        "duplicate_replay": False,
        "note": "Registration submitted for administrative review. No login account was created.",
    }


@router.post("/registrations/doctor", status_code=201)
async def submit_doctor_registration(
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    """Accept either multipart/form-data (with optional proof document) or application/json."""
    client_ip = _check_public_rate_limit(request, "doc_reg")
    content_type = (request.headers.get("content-type") or "").lower()
    proof_file = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        data = {k: (v if isinstance(v, str) else "") for k, v in form.items() if k != "proof_document"}
        maybe_file = form.get("proof_document")
        if maybe_file is not None and hasattr(maybe_file, "filename") and getattr(maybe_file, "filename"):
            proof_file = maybe_file
        priv_raw = str(data.get("privacy_acknowledged", "")).lower()
        privacy_ack = priv_raw in ("true", "1", "yes", "on")
        try:
            years_exp = int(str(data.get("years_experience", "0")).strip() or "0")
        except ValueError as exc:
            raise CareIQError("INVALID_EXPERIENCE", "Years of experience must be a whole number.", 422) from exc
    else:
        try:
            data = await request.json()
        except Exception as exc:
            raise CareIQError("INVALID_JSON", "Malformed JSON request payload.", 400) from exc
        if not isinstance(data, dict):
            raise CareIQError("INVALID_JSON", "Request body must be a JSON object.", 400)
        privacy_ack = bool(data.get("privacy_acknowledged"))
        raw_exp = data.get("years_experience", 0)
        if isinstance(raw_exp, bool):
            raise CareIQError("INVALID_EXPERIENCE", "Years of experience must be a whole number.", 422)
        try:
            years_exp = int(raw_exp)
        except (TypeError, ValueError) as exc:
            raise CareIQError("INVALID_EXPERIENCE", "Years of experience must be a whole number.", 422) from exc

    if not privacy_ack:
        raise CareIQError(
            "CONSENT_REQUIRED",
            "Please acknowledge the privacy and academic verification disclaimer before submitting.",
            422,
        )
    if years_exp < 0 or years_exp > 80:
        raise CareIQError("INVALID_EXPERIENCE", "Years of experience must be between 0 and 80.", 422)

    idemp_key = (
        request.headers.get("Idempotency-Key") or str(data.get("idempotency_key") or "")
    ).strip()[:128] or None
    if idemp_key:
        existing = db.query(DoctorRegistration).filter(DoctorRegistration.idempotency_key == idemp_key).first()
        if existing is not None:
            return {
                "registration_type": "DOCTOR",
                "reference_code": existing.reference_code,
                "status": existing.status,
                "created_at_utc": existing.created_at_utc,
                "duplicate_replay": True,
                "message": "Your doctor registration was already received under this reference number.",
            }

    required_fields = (
        ("full_name", "Full name"),
        ("mobile_number", "Mobile number"),
        ("email", "Professional email"),
        ("city", "City"),
        ("state", "State"),
        ("qualification", "Medical qualification"),
        ("specialization", "Specialization"),
        ("medical_registration_number", "Medical registration number"),
        ("registration_council", "Registration council or authority"),
        ("hospital_or_clinic_name", "Hospital or clinic name"),
        ("department", "Department"),
        ("professional_address", "Professional address"),
    )
    cleaned: dict[str, str] = {}
    for key, label in required_fields:
        val = str(data.get(key) or "").strip()
        if len(val) < 2:
            raise CareIQError("VALIDATION_ERROR", f"{label} is required.", 422)
        cleaned[key] = val[:400] if key == "professional_address" else val[:200]

    mobile = validate_phone(cleaned["mobile_number"], "Mobile number")
    email = validate_email_optional(cleaned["email"])
    if not email:
        raise CareIQError("INVALID_EMAIL", "A valid professional email address is required.", 422)

    storage_key = fname_san = mime_type = sha256_hex = None
    if proof_file is not None:
        storage_key, fname_san, mime_type, sha256_hex = await save_doctor_proof_upload(proof_file)

    ref_code = generate_reference_code("CREG-DOC")
    while db.query(DoctorRegistration).filter(DoctorRegistration.reference_code == ref_code).first():
        ref_code = generate_reference_code("CREG-DOC")

    now = utc_iso()
    try:
        reg = DoctorRegistration(
            reference_code=ref_code,
            idempotency_key=idemp_key,
            full_name=cleaned["full_name"],
            mobile_number=mobile,
            email=email,
            city=cleaned["city"][:120],
            state=cleaned["state"][:120],
            qualification=cleaned["qualification"][:160],
            specialization=cleaned["specialization"][:160],
            medical_registration_number=cleaned["medical_registration_number"][:80].upper(),
            registration_council=cleaned["registration_council"][:160],
            hospital_or_clinic_name=cleaned["hospital_or_clinic_name"],
            department=cleaned["department"][:120],
            years_experience=years_exp,
            professional_address=cleaned["professional_address"],
            availability_notes=str(data.get("availability_notes") or "").strip()[:500] or None,
            proof_storage_key=storage_key,
            proof_filename_sanitized=fname_san,
            proof_mime_type=mime_type,
            proof_sha256=sha256_hex,
            status="PENDING_VERIFICATION",
            created_at_utc=now,
            updated_at_utc=now,
        )
        db.add(reg)
        db.flush()

        db.add(
            ConsentRecord(
                subject_type="DOCTOR_REG",
                subject_id=reg.id,
                consent_version="1.0-academic",
                privacy_acknowledged=True,
                emergency_disclaimer_acknowledged=False,
                ip_hash=hash_ip(client_ip),
                created_at_utc=now,
            )
        )
        create_notification(
            db,
            category="DOCTOR_REGISTRATION",
            severity="WARNING",
            title=f"Doctor Verification Pending: {reg.reference_code}",
            message=f"{reg.full_name} ({reg.specialization}) submitted credentials for administrative review.",
            entity_type="doctor_registration",
            entity_id=reg.id,
            action_url="/admin/registrations/doctors",
        )
        record_audit_event(
            db,
            entity_type="doctor_registration",
            entity_id=reg.id,
            event_type="PUBLIC_DOCTOR_REGISTERED",
            reason="Unauthenticated public doctor registration submitted (no login account created; admin academic review required)",
            diff={
                "reference_code": reg.reference_code,
                "specialization": reg.specialization,
                "proof_uploaded": storage_key is not None,
            },
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        delete_doctor_proof_file(storage_key)
        if idemp_key:
            existing = db.query(DoctorRegistration).filter(DoctorRegistration.idempotency_key == idemp_key).first()
            if existing is not None:
                return {
                    "registration_type": "DOCTOR",
                    "reference_code": existing.reference_code,
                    "status": existing.status,
                    "created_at_utc": existing.created_at_utc,
                    "duplicate_replay": True,
                    "message": "Your doctor registration was already received under this reference number.",
                }
        raise
    except Exception:
        db.rollback()
        delete_doctor_proof_file(storage_key)
        raise

    return {
        "registration_type": "DOCTOR",
        "reference_code": reg.reference_code,
        "status": reg.status,
        "proof_uploaded": storage_key is not None,
        "created_at_utc": reg.created_at_utc,
        "duplicate_replay": False,
        "note": (
            "Registration submitted for administrative review within this academic application. "
            "No login account was created and credentials are not automatically verified against an official medical council."
        ),
    }


@router.post("/emergency-requests", status_code=201)
def submit_public_emergency_request(
    payload: PublicEmergencyRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    client_ip = _check_public_rate_limit(request, "emg_req")

    if not payload.privacy_acknowledged or not payload.emergency_disclaimer_acknowledged:
        raise CareIQError(
            "CONSENT_REQUIRED",
            "Please acknowledge both the privacy notice and the emergency non-monitoring disclaimer.",
            422,
        )

    idemp_key = (request.headers.get("Idempotency-Key") or payload.idempotency_key or "").strip()[:128] or None
    if idemp_key:
        existing = db.query(EmergencyCase).filter(EmergencyCase.idempotency_key == idemp_key).first()
        if existing is not None:
            return {
                "case_code": existing.case_code,
                "status": existing.status,
                "reported_urgency": existing.reported_urgency,
                "created_at_utc": existing.created_at_utc,
                "duplicate_replay": True,
                "warning": "This academic prototype does NOT guarantee emergency dispatch. Call 112 / 108 for real emergencies.",
            }

    contact = validate_phone(payload.contact_number, "Contact number")
    case_code = generate_reference_code("EMG")
    while db.query(EmergencyCase).filter(EmergencyCase.case_code == case_code).first():
        case_code = generate_reference_code("EMG")

    now = utc_iso()
    sys_priority = suggest_emergency_priority(payload.reported_concern, payload.reported_urgency)

    ecase = EmergencyCase(
        case_code=case_code,
        idempotency_key=idemp_key,
        source_type="PUBLIC_REQUEST",
        requester_name=payload.requester_name.strip(),
        contact_number=contact,
        preferred_contact_method=payload.preferred_contact_method,
        location_text=payload.location_text.strip(),
        reported_concern=payload.reported_concern.strip(),
        reported_urgency=payload.reported_urgency,
        system_suggested_priority=sys_priority,
        clinician_reviewed_priority=None,
        status="CREATED",
        last_note="Submitted via public emergency assistance form (awaiting human review).",
        created_at_utc=now,
        updated_at_utc=now,
    )
    try:
        db.add(ecase)
        db.flush()

        db.add(
            EmergencyStatusHistory(
                emergency_case_id=ecase.id,
                from_status=None,
                to_status="CREATED",
                actor_admin_id=None,
                notes="Public emergency request submitted (unverified urgency; human review required).",
                created_at_utc=now,
            )
        )
        db.add(
            ConsentRecord(
                subject_type="EMERGENCY_REQ",
                subject_id=ecase.id,
                consent_version="1.0-academic",
                privacy_acknowledged=True,
                emergency_disclaimer_acknowledged=True,
                ip_hash=hash_ip(client_ip),
                created_at_utc=now,
            )
        )
        create_notification(
            db,
            category="EMERGENCY_CASE",
            severity="CRITICAL" if payload.reported_urgency in ("CRITICAL", "HIGH") else "URGENT",
            title=f"New Emergency Request: {ecase.case_code}",
            message=(
                f"{ecase.requester_name} reported {ecase.reported_urgency} urgency at "
                f"{ecase.location_text[:80]}. Human review required immediately."
            ),
            entity_type="emergency_case",
            entity_id=ecase.id,
            action_url="/admin/emergency",
        )
        record_audit_event(
            db,
            entity_type="emergency_case",
            entity_id=ecase.id,
            event_type="PUBLIC_EMERGENCY_SUBMITTED",
            reason="Public emergency request recorded (academic prototype — not automated dispatch)",
            diff={
                "case_code": ecase.case_code,
                "reported_urgency": ecase.reported_urgency,
                "system_suggested_priority": sys_priority,
            },
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        if idemp_key:
            existing = db.query(EmergencyCase).filter(EmergencyCase.idempotency_key == idemp_key).first()
            if existing is not None:
                return {
                    "case_code": existing.case_code,
                    "status": existing.status,
                    "reported_urgency": existing.reported_urgency,
                    "created_at_utc": existing.created_at_utc,
                    "duplicate_replay": True,
                    "warning": "This academic prototype does NOT guarantee emergency dispatch. Call 112 / 108 for real emergencies.",
                }
        raise

    return {
        "case_code": ecase.case_code,
        "status": ecase.status,
        "reported_urgency": ecase.reported_urgency,
        "created_at_utc": ecase.created_at_utc,
        "duplicate_replay": False,
        "warning": (
            "Your request has been logged in this academic prototype for administrative review. "
            "Submitting this form does NOT guarantee immediate assistance or ambulance dispatch. "
            "For urgent real-world emergencies, call 112 or 108 immediately."
        ),
    }

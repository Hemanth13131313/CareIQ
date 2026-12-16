"""Patients, encounters, observations, clinical notes, and unified timeline API."""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import (
    BedEvent,
    ClinicalNote,
    Discrepancy,
    Document,
    Encounter,
    Hospital,
    InfectionEvent,
    Observation,
    Patient,
    Referral,
    ReferralEvent,
)
from app.security.auth import AuthenticatedUser, can_view_patient, get_current_user, require_roles
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/v1", tags=["patients"])


def _get_patient_or_403(db: Session, auth: AuthenticatedUser, patient_id: str) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise CareIQError("NOT_FOUND", "Patient not found.", 404)
    if not can_view_patient(db, auth, patient.id, patient.origin_hospital_id):
        raise CareIQError("FORBIDDEN", "You do not have access to this patient's records.", 403)
    return patient


def _serialize_patient(p: Patient) -> dict:
    return {
        "id": p.id,
        "mrn": p.mrn,
        "full_name": p.full_name,
        "age": p.age,
        "dob_iso": p.dob_iso,
        "sex": p.sex,
        "phone_synthetic": p.phone_synthetic,
        "address_synthetic": p.address_synthetic,
        "preferred_language": p.preferred_language,
        "is_synthetic": p.is_synthetic,
        "known_allergies": json.loads(p.known_allergies_json or "[]"),
        "medical_history": json.loads(p.medical_history_json or "[]"),
        "origin_hospital_id": p.origin_hospital_id,
        "version": p.version,
        "created_at_utc": p.created_at_utc,
        "updated_at_utc": p.updated_at_utc,
    }


def _serialize_encounter(e: Encounter) -> dict:
    return {
        "id": e.id,
        "patient_id": e.patient_id,
        "hospital_id": e.hospital_id,
        "department_id": e.department_id,
        "ward_id": e.ward_id,
        "bed_id": e.bed_id,
        "attending_clinician_id": e.attending_clinician_id,
        "chief_complaint": e.chief_complaint,
        "status": e.status,
        "admitted_at_utc": e.admitted_at_utc,
        "expected_discharge_date": e.expected_discharge_date,
        "discharged_at_utc": e.discharged_at_utc,
        "version": e.version,
    }


def _serialize_observation(o: Observation) -> dict:
    return {
        "id": o.id,
        "patient_id": o.patient_id,
        "encounter_id": o.encounter_id,
        "category": o.category,
        "concept_code": o.concept_code,
        "concept_label": o.concept_label,
        "value_text": o.value_text,
        "value_numeric": o.value_numeric,
        "unit": o.unit,
        "normalized_value": o.normalized_value,
        "normalized_unit": o.normalized_unit,
        "laterality": o.laterality,
        "negated": o.negated,
        "observed_at_utc": o.observed_at_utc,
        "source_type": o.source_type,
        "source_label": o.source_label,
        "source_doc_id": o.source_doc_id,
        "source_note_id": o.source_note_id,
        "source_page": o.source_page,
        "evidence_quote": o.evidence_quote,
        "verification_status": o.verification_status,
        "supersedes_obs_id": o.supersedes_obs_id,
        "created_at_utc": o.created_at_utc,
    }


class CreatePatientRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    age: int = Field(ge=0, le=130)
    sex: str = Field(pattern="^(M|F|O|UNKNOWN)$")
    dob_iso: str | None = None
    phone_synthetic: str | None = Field(default=None, max_length=40)
    address_synthetic: str | None = Field(default=None, max_length=300)
    preferred_language: str = Field(default="en", pattern="^(en|te)$")
    known_allergies: list[str] = Field(default_factory=list)
    medical_history: list[str] = Field(default_factory=list)
    chief_complaint: str | None = Field(default="General evaluation", max_length=500)
    is_synthetic_confirmed: bool = True


@router.get("/patients")
def list_patients(
    search: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    shared_patient_ids = [
        row[0]
        for row in db.query(Referral.patient_id)
        .filter(
            (
                Referral.sending_hospital_id.in_(list(auth.hospital_ids))
                | Referral.receiving_hospital_id.in_(list(auth.hospital_ids))
            ),
            Referral.state != "DRAFT",
        )
        .distinct()
        .all()
    ]
    q = db.query(Patient).filter(
        Patient.origin_hospital_id.in_(list(auth.hospital_ids)) | Patient.id.in_(shared_patient_ids)
    )
    if search:
        term = f"%{search.strip()}%"
        q = q.filter((Patient.full_name.ilike(term)) | (Patient.mrn.ilike(term)))
    total = q.count()
    rows = q.order_by(Patient.updated_at_utc.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [_serialize_patient(p) for p in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/patients", status_code=201)
def create_patient(
    payload: CreatePatientRequest,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    if not payload.is_synthetic_confirmed:
        raise CareIQError(
            "SYNTHETIC_DATA_ONLY",
            "Only fictional/synthetic patient data is permitted in this academic prototype.",
            422,
        )
    mrn = f"SYN-{uuid.uuid4().hex[:8].upper()}"
    now = utc_iso()
    patient = Patient(
        mrn=mrn,
        full_name=payload.full_name.strip(),
        age=payload.age,
        dob_iso=payload.dob_iso,
        sex=payload.sex,
        phone_synthetic=payload.phone_synthetic,
        address_synthetic=payload.address_synthetic or "Fictional Synthetic Address",
        preferred_language=payload.preferred_language,
        is_synthetic=True,
        known_allergies_json=json.dumps([a.strip() for a in payload.known_allergies if a.strip()]),
        medical_history_json=json.dumps([h.strip() for h in payload.medical_history if h.strip()]),
        origin_hospital_id=auth.primary_hospital_id,
        created_by_id=auth.id,
        created_at_utc=now,
        updated_at_utc=now,
    )
    db.add(patient)
    db.flush()

    enc = Encounter(
        patient_id=patient.id,
        hospital_id=auth.primary_hospital_id,
        attending_clinician_id=auth.id,
        chief_complaint=(payload.chief_complaint or "General evaluation").strip(),
        status="OPEN",
        admitted_at_utc=now,
        created_at_utc=now,
    )
    db.add(enc)
    db.flush()

    for allergy in payload.known_allergies:
        clean = allergy.strip()
        if clean:
            is_nkda = any(tok in clean.lower() for tok in ("no known", "nkda", "none"))
            db.add(
                Observation(
                    patient_id=patient.id,
                    encounter_id=enc.id,
                    category="ALLERGY",
                    concept_code=f"allergy_{clean.lower().replace(' ', '_')[:40]}",
                    concept_label="Drug Allergy",
                    value_text=clean,
                    negated=is_nkda,
                    observed_at_utc=now,
                    source_type="MANUAL",
                    source_label="Patient Intake",
                    verification_status="VERIFIED",
                    created_by_id=auth.id,
                    created_at_utc=now,
                )
            )

    record_audit_event(
        db,
        entity_type="patient",
        entity_id=patient.id,
        event_type="PATIENT_CREATED",
        actor_id=auth.id,
        actor_role=auth.primary_role,
        hospital_id=auth.primary_hospital_id,
        diff={"mrn": mrn, "synthetic": True},
    )
    db.commit()
    result = _serialize_patient(patient)
    result["initial_encounter"] = _serialize_encounter(enc)
    return result


@router.get("/patients/{patient_id}")
def get_patient(
    patient_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    p = _get_patient_or_403(db, auth, patient_id)
    encounters = db.query(Encounter).filter(Encounter.patient_id == p.id).order_by(Encounter.created_at_utc.desc()).all()
    hosp = db.get(Hospital, p.origin_hospital_id)
    data = _serialize_patient(p)
    data["origin_hospital"] = {"id": hosp.id, "name": hosp.name, "code": hosp.code} if hosp else None
    data["encounters"] = [_serialize_encounter(e) for e in encounters]
    data["document_count"] = db.query(Document).filter(Document.patient_id == p.id).count()
    data["observation_count"] = db.query(Observation).filter(Observation.patient_id == p.id).count()
    data["open_discrepancies"] = (
        db.query(Discrepancy)
        .filter(Discrepancy.patient_id == p.id, Discrepancy.status.in_(["OPEN", "IN_REVIEW", "REOPENED"]))
        .count()
    )
    return data


class CreateEncounterRequest(BaseModel):
    patient_id: str
    chief_complaint: str = Field(min_length=2, max_length=500)
    expected_discharge_date: str | None = None


@router.post("/encounters", status_code=201)
def create_encounter(
    payload: CreateEncounterRequest,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician", "receiving_clinician", "discharge_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    p = _get_patient_or_403(db, auth, payload.patient_id)
    now = utc_iso()
    enc = Encounter(
        patient_id=p.id,
        hospital_id=auth.primary_hospital_id,
        attending_clinician_id=auth.id,
        chief_complaint=payload.chief_complaint.strip(),
        status="OPEN",
        admitted_at_utc=now,
        expected_discharge_date=payload.expected_discharge_date,
        created_at_utc=now,
    )
    db.add(enc)
    db.flush()
    record_audit_event(
        db,
        entity_type="encounter",
        entity_id=enc.id,
        event_type="ENCOUNTER_CREATED",
        actor_id=auth.id,
        actor_role=auth.primary_role,
        hospital_id=auth.primary_hospital_id,
        diff={"patient_id": p.id},
    )
    db.commit()
    return _serialize_encounter(enc)


@router.get("/encounters/{encounter_id}")
def get_encounter(
    encounter_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    enc = db.get(Encounter, encounter_id)
    if enc is None:
        raise CareIQError("NOT_FOUND", "Encounter not found.", 404)
    patient = db.get(Patient, enc.patient_id)
    if patient is None or not can_view_patient(db, auth, patient.id, patient.origin_hospital_id):
        raise CareIQError("FORBIDDEN", "Not authorized for this encounter.", 403)
    return _serialize_encounter(enc)


class CreateObservationRequest(BaseModel):
    encounter_id: str | None = None
    category: str = Field(pattern="^(VITAL|LAB|SYMPTOM|ALLERGY|DIAGNOSIS|MEDICATION|LATERALITY|DEMOGRAPHIC)$")
    concept_code: str = Field(min_length=2, max_length=64)
    concept_label: str = Field(min_length=2, max_length=160)
    value_text: str = Field(min_length=1, max_length=500)
    value_numeric: float | None = None
    unit: str | None = Field(default=None, max_length=32)
    laterality: str | None = Field(default=None, pattern="^(LEFT|RIGHT|BILATERAL)$")
    negated: bool = False
    observed_at_utc: str | None = None
    source_label: str = Field(default="Manual Clinician Entry", max_length=160)
    source_doc_id: str | None = None
    source_note_id: str | None = None
    source_page: int | None = Field(default=None, ge=1)
    evidence_quote: str | None = None
    verification_status: str = Field(default="VERIFIED", pattern="^(UNVERIFIED|VERIFIED)$")


@router.post("/patients/{patient_id}/observations", status_code=201)
def create_observation(
    patient_id: str,
    payload: CreateObservationRequest,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician", "receiving_clinician", "discharge_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    p = _get_patient_or_403(db, auth, patient_id)
    if payload.encounter_id:
        enc = db.get(Encounter, payload.encounter_id)
        if enc is None or enc.patient_id != p.id:
            raise CareIQError("VALIDATION_ERROR", "Encounter does not belong to this patient.", 422)
    if payload.source_doc_id:
        doc = db.get(Document, payload.source_doc_id)
        if doc is None or doc.patient_id != p.id:
            raise CareIQError("VALIDATION_ERROR", "Source document does not belong to this patient.", 422)
    if payload.source_note_id:
        note = db.get(ClinicalNote, payload.source_note_id)
        if note is None or note.patient_id != p.id:
            raise CareIQError("VALIDATION_ERROR", "Source note does not belong to this patient.", 422)
    obs = Observation(
        patient_id=p.id,
        encounter_id=payload.encounter_id,
        category=payload.category,
        concept_code=payload.concept_code.strip().lower(),
        concept_label=payload.concept_label.strip(),
        value_text=payload.value_text.strip(),
        value_numeric=payload.value_numeric,
        unit=payload.unit.strip() if payload.unit else None,
        normalized_value=payload.value_numeric,
        normalized_unit=payload.unit.strip() if payload.unit else None,
        laterality=payload.laterality,
        negated=payload.negated,
        observed_at_utc=payload.observed_at_utc or utc_iso(),
        source_type="MANUAL",
        source_label=payload.source_label.strip(),
        source_doc_id=payload.source_doc_id,
        source_note_id=payload.source_note_id,
        source_page=payload.source_page,
        evidence_quote=payload.evidence_quote,
        verification_status=payload.verification_status,
        created_by_id=auth.id,
        created_at_utc=utc_iso(),
    )
    db.add(obs)
    db.flush()
    record_audit_event(
        db,
        entity_type="observation",
        entity_id=obs.id,
        event_type="OBSERVATION_ADDED",
        actor_id=auth.id,
        actor_role=auth.primary_role,
        hospital_id=auth.primary_hospital_id,
        diff={"patient_id": p.id, "concept_code": obs.concept_code, "value_text": obs.value_text},
    )
    db.commit()
    return _serialize_observation(obs)


@router.get("/patients/{patient_id}/observations")
def list_observations(
    patient_id: str,
    category: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _get_patient_or_403(db, auth, patient_id)
    q = db.query(Observation).filter(Observation.patient_id == patient_id)
    if category:
        q = q.filter(Observation.category == category)
    rows = q.order_by(Observation.observed_at_utc.desc(), Observation.created_at_utc.desc()).all()
    return {"items": [_serialize_observation(o) for o in rows], "total": len(rows)}


class CreateNoteRequest(BaseModel):
    encounter_id: str | None = None
    note_type: str = Field(
        default="PROGRESS",
        pattern="^(PROGRESS|ADMISSION|PRESCRIPTION|SCAN_SUMMARY|DISCHARGE_DRAFT|PREVIOUS_RECORD)$",
    )
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=20000)


@router.post("/patients/{patient_id}/notes", status_code=201)
def create_note(
    patient_id: str,
    payload: CreateNoteRequest,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician", "receiving_clinician", "discharge_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    p = _get_patient_or_403(db, auth, patient_id)
    if payload.encounter_id:
        enc = db.get(Encounter, payload.encounter_id)
        if enc is None or enc.patient_id != p.id:
            raise CareIQError("VALIDATION_ERROR", "Encounter does not belong to this patient.", 422)
    now = utc_iso()
    note = ClinicalNote(
        patient_id=p.id,
        encounter_id=payload.encounter_id,
        note_type=payload.note_type,
        title=payload.title.strip(),
        body=payload.body.strip(),
        authored_by_id=auth.id,
        authored_at_utc=now,
        is_immutable=True,
        created_at_utc=now,
    )
    db.add(note)
    db.flush()
    record_audit_event(
        db,
        entity_type="clinical_note",
        entity_id=note.id,
        event_type="NOTE_CREATED",
        actor_id=auth.id,
        actor_role=auth.primary_role,
        hospital_id=auth.primary_hospital_id,
        diff={"patient_id": p.id, "note_type": note.note_type},
    )
    db.commit()
    return {
        "id": note.id,
        "patient_id": note.patient_id,
        "encounter_id": note.encounter_id,
        "note_type": note.note_type,
        "title": note.title,
        "body": note.body,
        "authored_by_id": note.authored_by_id,
        "authored_at_utc": note.authored_at_utc,
        "is_immutable": note.is_immutable,
    }


@router.get("/patients/{patient_id}/notes")
def list_notes(
    patient_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _get_patient_or_403(db, auth, patient_id)
    rows = db.query(ClinicalNote).filter(ClinicalNote.patient_id == patient_id).order_by(ClinicalNote.authored_at_utc.desc()).all()
    return {
        "items": [
            {
                "id": n.id,
                "patient_id": n.patient_id,
                "encounter_id": n.encounter_id,
                "note_type": n.note_type,
                "title": n.title,
                "body": n.body,
                "authored_by_id": n.authored_by_id,
                "authored_at_utc": n.authored_at_utc,
                "is_immutable": n.is_immutable,
            }
            for n in rows
        ],
        "total": len(rows),
    }


@router.get("/patients/{patient_id}/timeline")
def get_patient_timeline(
    patient_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _get_patient_or_403(db, auth, patient_id)
    events: list[dict] = []

    for e in db.query(Encounter).filter(Encounter.patient_id == patient_id).all():
        events.append({"timestamp": e.admitted_at_utc, "module": "ENCOUNTER", "title": f"Encounter ({e.status})", "detail": e.chief_complaint, "entity_id": e.id})
    for d in db.query(Document).filter(Document.patient_id == patient_id).all():
        events.append({"timestamp": d.created_at_utc, "module": "DOCUMENT", "title": f"Document uploaded: {d.doc_type}", "detail": f"{d.original_filename_sanitized} ({d.page_count}p, {d.extraction_status})", "entity_id": d.id})
    for n in db.query(ClinicalNote).filter(ClinicalNote.patient_id == patient_id).all():
        events.append({"timestamp": n.authored_at_utc, "module": "NOTE", "title": f"{n.note_type} Note: {n.title}", "detail": n.body[:180], "entity_id": n.id})
    for ref in db.query(Referral).filter(Referral.patient_id == patient_id).all():
        for rev in db.query(ReferralEvent).filter(ReferralEvent.referral_id == ref.id).all():
            events.append({"timestamp": rev.created_at_utc, "module": "PS-001", "title": f"Referral {ref.referral_code}: {rev.to_state}", "detail": rev.reason or "", "entity_id": ref.id})
    enc_ids = [e.id for e in db.query(Encounter).filter(Encounter.patient_id == patient_id).all()]
    if enc_ids:
        for bev in db.query(BedEvent).filter(BedEvent.encounter_id.in_(enc_ids)).all():
            events.append({"timestamp": bev.created_at_utc, "module": "PS-002", "title": f"Bed {bev.bed_id}: {bev.to_status}", "detail": bev.reason or "", "entity_id": bev.bed_id})
    for disc in db.query(Discrepancy).filter(Discrepancy.patient_id == patient_id).all():
        events.append({"timestamp": disc.created_at_utc, "module": "PS-003", "title": f"Discrepancy ({disc.severity}): {disc.title}", "detail": f"Status: {disc.status}", "entity_id": disc.id})
    for ie in db.query(InfectionEvent).filter(InfectionEvent.patient_id == patient_id).all():
        events.append({"timestamp": ie.occurred_at_utc, "module": "PS10", "title": f"Surveillance Event: {ie.category} ({ie.severity})", "detail": ie.summary, "entity_id": ie.id})

    events.sort(key=lambda x: x["timestamp"], reverse=True)
    return {"patient_id": patient_id, "items": events, "total": len(events)}

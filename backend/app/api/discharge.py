"""PS9 Discharge Readiness API — 7-screen workflow, invalidation guards, atomic finalize, PDF, bed CLEANING, counter-referral."""

from __future__ import annotations

import json
import os
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import begin_immediate, get_db, utc_iso, utc_now
from app.core.errors import CareIQError
from app.models import (
    Bed,
    BedEvent,
    DischargeInvestigation,
    DischargePlan,
    Encounter,
    FollowupAppointment,
    Hospital,
    MedicationPlanItem,
    Patient,
    Referral,
    ReferralEvent,
    User,
    Ward,
)
from app.pdf.reports import build_discharge_pdf
from app.security.auth import AuthenticatedUser, get_current_user, require_roles
from app.services.audit import record_audit_event
from app.services.beds import get_bed_policy
from app.services.discrepancies import compute_record_health
from app.services.documents import resolve_stored_file

router = APIRouter(prefix="/api/v1/discharge", tags=["discharge"])

STANDARD_TIME_SLOTS = ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30", "14:00", "14:30", "15:00", "15:30", "16:00"]


def _get_or_create_plan(db: Session, encounter_id: str, auth: AuthenticatedUser) -> DischargePlan:
    enc = db.get(Encounter, encounter_id)
    if enc is None:
        raise CareIQError("NOT_FOUND", "Encounter not found.", 404)
    if not auth.can_access_hospital(enc.hospital_id):
        raise CareIQError("FORBIDDEN", "Not authorized for this hospital's discharge plan.", 403)
    plan = db.query(DischargePlan).filter(DischargePlan.encounter_id == encounter_id).first()
    if plan is None:
        plan = DischargePlan(
            encounter_id=enc.id,
            patient_id=enc.patient_id,
            hospital_id=enc.hospital_id,
            status="IN_PROGRESS",
            expected_discharge_date=enc.expected_discharge_date,
            checklist_json=json.dumps(
                {
                    "identity_verified": False,
                    "warning_signs_explained": False,
                    "discharge_documents_ready": False,
                }
            ),
            updated_at_utc=utc_iso(),
        )
        db.add(plan)
        db.commit()
        db.refresh(plan)
    return plan


def _compute_progress(plan: DischargePlan, invs: list[DischargeInvestigation], meds: list[MedicationPlanItem], fup: FollowupAppointment | None) -> dict:
    blocking_reasons: list[dict] = []
    # Area 1: Investigations
    pending_req = [i for i in invs if i.is_required and i.status in {"PENDING", "FOLLOW_UP_NEEDED"}]
    bad_not_req = [i for i in invs if i.status == "NOT_REQUIRED" and not (i.not_required_reason or "").strip()]
    inv_done = len(pending_req) == 0 and len(bad_not_req) == 0 and (plan.investigations_confirmed or len(invs) == 0)
    if pending_req:
        blocking_reasons.append({"area": "investigations", "message": f"{len(pending_req)} required investigation(s) still pending or need follow-up."})
    elif bad_not_req:
        blocking_reasons.append({"area": "investigations", "message": "Reason required for investigation(s) marked Not Required."})
    elif not plan.investigations_confirmed and len(invs) > 0:
        blocking_reasons.append({"area": "investigations", "message": "Investigations section needs confirmation."})

    # Area 2: Medication Plan
    med_done = plan.medications_confirmed and plan.instructions_reviewed
    if not plan.medications_confirmed:
        blocking_reasons.append({"area": "medications", "message": "Medication plan has not been confirmed by clinician."})
    elif not plan.instructions_reviewed:
        blocking_reasons.append({"area": "medications", "message": "Tick 'Patient instructions reviewed' to continue."})

    # Area 3: Follow-up
    if plan.followup_required:
        fup_done = fup is not None and fup.status == "BOOKED"
        if not fup_done:
            blocking_reasons.append({"area": "followup", "message": "Required follow-up appointment is not scheduled."})
    else:
        fup_done = bool((plan.no_followup_reason or "").strip())
        if not fup_done:
            blocking_reasons.append({"area": "followup", "message": "Document a reason when follow-up is marked Not Required."})

    checklist = json.loads(plan.checklist_json or "{}")
    checklist_all = all(bool(checklist.get(k)) for k in ("identity_verified", "warning_signs_explained", "discharge_documents_ready"))
    completed_areas = sum(1 for x in (inv_done, med_done, fup_done) if x)
    return {
        "investigations_done": inv_done,
        "medications_done": med_done,
        "followup_done": fup_done,
        "checklist_complete": checklist_all,
        "completed_areas": completed_areas,
        "total_areas": 3,
        "pending_required_investigations": len(pending_req),
        "blocking_reasons": blocking_reasons,
        "banner_text": (
            "Discharge finalized successfully."
            if plan.status == "FINALIZED"
            else "Ready for final review."
            if completed_areas == 3
            else "Discharge readiness: Attention needed"
        ),
    }


def _invalidate_confirmation_if_needed(plan: DischargePlan, *, clear_meds: bool = False, clear_inv: bool = False) -> None:
    if plan.status == "READY_FOR_REVIEW":
        plan.status = "IN_PROGRESS"
    if clear_meds:
        plan.medications_confirmed = False
        plan.instructions_reviewed = False
    if clear_inv:
        plan.investigations_confirmed = False
    plan.version += 1
    plan.updated_at_utc = utc_iso()


def _serialize_plan(plan: DischargePlan, db: Session) -> dict:
    pat = db.get(Patient, plan.patient_id)
    enc = db.get(Encounter, plan.encounter_id)
    ward = db.get(Ward, enc.ward_id) if enc and enc.ward_id else None
    bed = db.get(Bed, enc.bed_id) if enc and enc.bed_id else None
    invs = db.query(DischargeInvestigation).filter(DischargeInvestigation.discharge_plan_id == plan.id).order_by(DischargeInvestigation.requested_date_iso.asc()).all()
    meds = db.query(MedicationPlanItem).filter(MedicationPlanItem.discharge_plan_id == plan.id).order_by(MedicationPlanItem.sort_order.asc(), MedicationPlanItem.updated_at_utc.asc()).all()
    fup = db.query(FollowupAppointment).filter(FollowupAppointment.discharge_plan_id == plan.id).first()
    doc_name = None
    if fup:
        u = db.get(User, fup.clinician_id)
        doc_name = u.display_name if u else fup.clinician_id
    progress = _compute_progress(plan, invs, meds, fup)
    bya = compute_record_health(db, plan.patient_id)
    return {
        "id": plan.id,
        "encounter_id": plan.encounter_id,
        "patient_id": plan.patient_id,
        "patient_name": pat.full_name if pat else plan.patient_id,
        "patient_mrn": pat.mrn if pat else "",
        "hospital_id": plan.hospital_id,
        "ward_name": ward.name if ward else "—",
        "bed_code": bed.bed_code if bed else "—",
        "chief_complaint": enc.chief_complaint if enc else "",
        "status": plan.status,
        "expected_discharge_date": plan.expected_discharge_date,
        "investigations_confirmed": plan.investigations_confirmed,
        "medications_confirmed": plan.medications_confirmed,
        "instructions_reviewed": plan.instructions_reviewed,
        "followup_required": plan.followup_required,
        "no_followup_reason": plan.no_followup_reason,
        "checklist": json.loads(plan.checklist_json or "{}"),
        "finalized_at_utc": plan.finalized_at_utc,
        "summary_snapshot": json.loads(plan.summary_snapshot_json) if plan.summary_snapshot_json else None,
        "has_pdf": bool(plan.summary_pdf_storage_key),
        "version": plan.version,
        "updated_at_utc": plan.updated_at_utc,
        "progress": progress,
        "before_you_act": {
            "blocked": bya["before_you_act_blocked"],
            "blocking_discrepancies": bya["blocking_discrepancies"],
        },
        "investigations": [
            {
                "id": i.id,
                "name": i.name,
                "category": i.category,
                "is_required": i.is_required,
                "status": i.status,
                "priority": i.priority,
                "requested_date_iso": i.requested_date_iso,
                "result_summary": i.result_summary,
                "not_required_reason": i.not_required_reason,
                "notes": i.notes,
            }
            for i in invs
        ],
        "medications": [
            {
                "id": m.id,
                "medicine_name": m.medicine_name,
                "dose": m.dose,
                "frequency": m.frequency,
                "timing": m.timing,
                "duration": m.duration,
                "action": m.action,
                "patient_instructions": m.patient_instructions,
            }
            for m in meds
        ],
        "followup": (
            {
                "id": fup.id,
                "department_code": fup.department_code,
                "clinician_id": fup.clinician_id,
                "clinician_name": doc_name,
                "slot_date_iso": fup.slot_date_iso,
                "slot_time_hhmm": fup.slot_time_hhmm,
                "visit_reason": fup.visit_reason,
                "status": fup.status,
            }
            if fup
            else None
        ),
    }


@router.get("/worklist")
def discharge_worklist(
    ward_id: str | None = None,
    status: str | None = None,
    search: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    encs = (
        db.query(Encounter)
        .filter(
            Encounter.hospital_id.in_(list(auth.hospital_ids)),
            Encounter.status.in_(["ADMITTED", "DISCHARGE_READY", "DISCHARGED"]),
        )
        .order_by(Encounter.status.desc(), Encounter.admitted_at_utc.asc())
        .all()
    )
    items = []
    for enc in encs:
        if ward_id and enc.ward_id != ward_id:
            continue
        pat = db.get(Patient, enc.patient_id)
        if search:
            term = search.strip().lower()
            if not pat or (term not in pat.full_name.lower() and term not in pat.mrn.lower()):
                continue
        plan = db.query(DischargePlan).filter(DischargePlan.encounter_id == enc.id).first()
        if plan:
            invs = db.query(DischargeInvestigation).filter(DischargeInvestigation.discharge_plan_id == plan.id).all()
            meds = db.query(MedicationPlanItem).filter(MedicationPlanItem.discharge_plan_id == plan.id).all()
            fup = db.query(FollowupAppointment).filter(FollowupAppointment.discharge_plan_id == plan.id).first()
            prog = _compute_progress(plan, invs, meds, fup)
            p_status = "FINALIZED" if plan.status == "FINALIZED" else "READY" if prog["completed_areas"] == 3 else "ATTENTION" if prog["pending_required_investigations"] > 0 else "IN_PROGRESS"
            completed = prog["completed_areas"]
        else:
            p_status = "IN_PROGRESS"
            completed = 0
        if status and status != "ALL" and p_status != status:
            continue
        ward = db.get(Ward, enc.ward_id) if enc.ward_id else None
        bed = db.get(Bed, enc.bed_id) if enc.bed_id else None
        doc = db.get(User, enc.attending_clinician_id) if enc.attending_clinician_id else None
        items.append(
            {
                "encounter_id": enc.id,
                "patient_id": enc.patient_id,
                "patient_name": pat.full_name if pat else enc.patient_id,
                "mrn": pat.mrn if pat else "",
                "ward_id": enc.ward_id,
                "ward_name": ward.name if ward else "Unassigned",
                "bed_code": bed.bed_code if bed else "—",
                "attending_clinician": doc.display_name if doc else "—",
                "expected_discharge_date": enc.expected_discharge_date,
                "encounter_status": enc.status,
                "readiness_status": p_status,
                "completed_areas": completed,
                "total_areas": 3,
            }
        )
    return {"items": items, "total": len(items)}


@router.get("/slots")
def get_available_slots(
    clinician_id: str,
    date_iso: str = Query(pattern=r"^\d{4}-\d{2}-\d{2}$"),
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.models import UserRole

    role_ok = (
        db.query(UserRole)
        .filter(UserRole.user_id == clinician_id, UserRole.hospital_id.in_(list(auth.hospital_ids)))
        .first()
    )
    if role_ok is None:
        raise CareIQError("FORBIDDEN", "Not authorized to view schedule for a clinician outside your hospital.", 403)
    booked = {
        r.slot_time_hhmm
        for r in db.query(FollowupAppointment)
        .filter(
            FollowupAppointment.clinician_id == clinician_id,
            FollowupAppointment.slot_date_iso == date_iso,
            FollowupAppointment.status == "BOOKED",
        )
        .all()
    }
    available = [s for s in STANDARD_TIME_SLOTS if s not in booked]
    return {
        "clinician_id": clinician_id,
        "date_iso": date_iso,
        "available_slots": available,
        "booked_slots": sorted(booked),
        "message": None if available else "No suitable slot available on this date. Please select another date or clinician.",
    }


@router.get("/{encounter_id}")
def get_discharge_plan(
    encounter_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    plan = _get_or_create_plan(db, encounter_id, auth)
    return _serialize_plan(plan, db)


class AddInvestigationReq(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    category: str = Field(default="LAB", max_length=60)
    is_required: bool = True
    priority: str = Field(default="ROUTINE", pattern="^(ROUTINE|HIGH)$")
    requested_date_iso: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.post("/{plan_id}/investigations", status_code=201)
def add_investigation(
    plan_id: str,
    payload: AddInvestigationReq,
    auth: AuthenticatedUser = Depends(require_roles("discharge_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    plan = db.get(DischargePlan, plan_id)
    if plan is None or not auth.can_access_hospital(plan.hospital_id):
        raise CareIQError("NOT_FOUND", "Discharge plan not found.", 404)
    if plan.status == "FINALIZED":
        raise CareIQError("INVALID_STATE", "Finalized discharge plans are immutable.", 409)
    db.add(
        DischargeInvestigation(
            discharge_plan_id=plan.id,
            name=payload.name.strip(),
            category=payload.category,
            is_required=payload.is_required,
            status="PENDING",
            priority=payload.priority,
            requested_date_iso=payload.requested_date_iso,
            updated_by_id=auth.id,
            updated_at_utc=utc_iso(),
        )
    )
    _invalidate_confirmation_if_needed(plan, clear_inv=True)
    db.commit()
    return _serialize_plan(plan, db)


class UpdateInvestigationReq(BaseModel):
    status: str = Field(pattern="^(PENDING|COMPLETED|FOLLOW_UP_NEEDED|NOT_REQUIRED)$")
    notes: str | None = None
    result_summary: str | None = None
    not_required_reason: str | None = None


@router.post("/{plan_id}/investigations/{inv_id}")
def update_investigation(
    plan_id: str,
    inv_id: str,
    payload: UpdateInvestigationReq,
    auth: AuthenticatedUser = Depends(require_roles("discharge_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    plan = db.get(DischargePlan, plan_id)
    if plan is None or not auth.can_access_hospital(plan.hospital_id):
        raise CareIQError("NOT_FOUND", "Discharge plan not found.", 404)
    if plan.status == "FINALIZED":
        raise CareIQError("INVALID_STATE", "Finalized discharge plans are immutable.", 409)
    inv = db.get(DischargeInvestigation, inv_id)
    if inv is None or inv.discharge_plan_id != plan.id:
        raise CareIQError("NOT_FOUND", "Investigation item not found.", 404)
    if payload.status == "NOT_REQUIRED" and not (payload.not_required_reason or "").strip():
        raise CareIQError("VALIDATION_ERROR", "A short reason is required when marking an investigation Not Required.", 422)

    inv.status = payload.status
    if payload.notes is not None:
        inv.notes = payload.notes.strip()
    if payload.result_summary is not None:
        inv.result_summary = payload.result_summary.strip()
    if payload.not_required_reason is not None:
        inv.not_required_reason = payload.not_required_reason.strip()
    inv.updated_by_id = auth.id
    inv.updated_at_utc = utc_iso()
    _invalidate_confirmation_if_needed(plan, clear_inv=True)
    record_audit_event(db, entity_type="discharge_plan", entity_id=plan.id, event_type="INVESTIGATION_UPDATED", actor_id=auth.id, actor_role=auth.primary_role, hospital_id=plan.hospital_id, diff={"inv_id": inv.id, "status": inv.status})
    db.commit()
    return _serialize_plan(plan, db)


@router.post("/{plan_id}/confirm-investigations")
def confirm_investigations(
    plan_id: str,
    auth: AuthenticatedUser = Depends(require_roles("discharge_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    plan = db.get(DischargePlan, plan_id)
    if plan is None or not auth.can_access_hospital(plan.hospital_id):
        raise CareIQError("NOT_FOUND", "Discharge plan not found.", 404)
    if plan.status == "FINALIZED":
        raise CareIQError("INVALID_STATE", "Finalized plan is immutable.", 409)
    invs = db.query(DischargeInvestigation).filter(DischargeInvestigation.discharge_plan_id == plan.id).all()
    pending = [i.name for i in invs if i.is_required and i.status in {"PENDING", "FOLLOW_UP_NEEDED"}]
    if pending:
        raise CareIQError("PENDING_INVESTIGATIONS", f"Complete or justify required investigations first: {', '.join(pending)}.", 409)
    plan.investigations_confirmed = True
    plan.version += 1
    plan.updated_at_utc = utc_iso()
    db.commit()
    return _serialize_plan(plan, db)


class MedicationItemReq(BaseModel):
    medicine_name: str = Field(min_length=2, max_length=160)
    dose: str = Field(min_length=1, max_length=80)
    frequency: str = Field(min_length=2, max_length=80)
    timing: str = Field(min_length=2, max_length=80)
    duration: str = Field(min_length=1, max_length=80)
    action: str = Field(default="CONTINUE", pattern="^(CONTINUE|STOP|CHANGE)$")
    patient_instructions: str = Field(default="", max_length=500)


@router.post("/{plan_id}/medications", status_code=201)
def add_medication(
    plan_id: str,
    payload: MedicationItemReq,
    auth: AuthenticatedUser = Depends(require_roles("discharge_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    plan = db.get(DischargePlan, plan_id)
    if plan is None or not auth.can_access_hospital(plan.hospital_id):
        raise CareIQError("NOT_FOUND", "Discharge plan not found.", 404)
    if plan.status == "FINALIZED":
        raise CareIQError("INVALID_STATE", "Finalized discharge plans are immutable.", 409)
    db.add(
        MedicationPlanItem(
            discharge_plan_id=plan.id,
            medicine_name=payload.medicine_name.strip(),
            dose=payload.dose.strip(),
            frequency=payload.frequency.strip(),
            timing=payload.timing.strip(),
            duration=payload.duration.strip(),
            action=payload.action,
            patient_instructions=payload.patient_instructions.strip(),
            created_by_id=auth.id,
            updated_at_utc=utc_iso(),
        )
    )
    # Editing medications INVALIDATES prior confirmation (PDF p. 29 edge case!)
    _invalidate_confirmation_if_needed(plan, clear_meds=True)
    record_audit_event(db, entity_type="discharge_plan", entity_id=plan.id, event_type="MEDICATION_PLAN_EDITED_RECONFIRM_REQUIRED", actor_id=auth.id, actor_role=auth.primary_role, hospital_id=plan.hospital_id, diff={"medicine": payload.medicine_name})
    db.commit()
    return _serialize_plan(plan, db)


@router.delete("/{plan_id}/medications/{med_id}")
def delete_medication(
    plan_id: str,
    med_id: str,
    auth: AuthenticatedUser = Depends(require_roles("discharge_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    plan = db.get(DischargePlan, plan_id)
    if plan is None or not auth.can_access_hospital(plan.hospital_id):
        raise CareIQError("NOT_FOUND", "Discharge plan not found.", 404)
    if plan.status == "FINALIZED":
        raise CareIQError("INVALID_STATE", "Finalized plan is immutable.", 409)
    med = db.get(MedicationPlanItem, med_id)
    if med is None or med.discharge_plan_id != plan.id:
        raise CareIQError("NOT_FOUND", "Medication item not found.", 404)
    db.delete(med)
    _invalidate_confirmation_if_needed(plan, clear_meds=True)
    db.commit()
    return _serialize_plan(plan, db)


class ConfirmMedsReq(BaseModel):
    instructions_reviewed: bool = True


@router.post("/{plan_id}/confirm-medications")
def confirm_medications(
    plan_id: str,
    payload: ConfirmMedsReq,
    auth: AuthenticatedUser = Depends(require_roles("discharge_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    plan = db.get(DischargePlan, plan_id)
    if plan is None or not auth.can_access_hospital(plan.hospital_id):
        raise CareIQError("NOT_FOUND", "Discharge plan not found.", 404)
    if plan.status == "FINALIZED":
        raise CareIQError("INVALID_STATE", "Finalized plan is immutable.", 409)
    plan.medications_confirmed = True
    plan.instructions_reviewed = payload.instructions_reviewed
    plan.confirmation_version += 1
    plan.version += 1
    plan.updated_at_utc = utc_iso()
    db.commit()
    return _serialize_plan(plan, db)


class FollowupReq(BaseModel):
    followup_required: bool
    no_followup_reason: str | None = None
    department_code: str | None = None
    clinician_id: str | None = None
    slot_date_iso: str | None = None
    slot_time_hhmm: str | None = None
    visit_reason: str | None = None


@router.post("/{plan_id}/follow-up")
def set_followup(
    plan_id: str,
    payload: FollowupReq,
    auth: AuthenticatedUser = Depends(require_roles("discharge_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    with begin_immediate(db):
        plan = db.get(DischargePlan, plan_id)
        if plan is None or not auth.can_access_hospital(plan.hospital_id):
            raise CareIQError("NOT_FOUND", "Discharge plan not found.", 404)
        if plan.status == "FINALIZED":
            raise CareIQError("INVALID_STATE", "Finalized discharge plans are immutable.", 409)

        existing = db.query(FollowupAppointment).filter(FollowupAppointment.discharge_plan_id == plan.id).first()
        if not payload.followup_required:
            if not (payload.no_followup_reason or "").strip():
                raise CareIQError("VALIDATION_ERROR", "Provide a reason when follow-up is not required.", 422)
            plan.followup_required = False
            plan.no_followup_reason = payload.no_followup_reason.strip()
            if existing:
                existing.status = "CANCELLED"
            _invalidate_confirmation_if_needed(plan)
            return _serialize_plan(plan, db)

        if not all([payload.department_code, payload.clinician_id, payload.slot_date_iso, payload.slot_time_hhmm, payload.visit_reason]):
            raise CareIQError("VALIDATION_ERROR", "Department, clinician, date, time slot, and visit reason are required.", 422)
        import re
        from app.models import UserRole

        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", payload.slot_date_iso or ""):
            raise CareIQError("VALIDATION_ERROR", "slot_date_iso must be YYYY-MM-DD.", 422)
        if payload.slot_time_hhmm not in STANDARD_TIME_SLOTS:
            raise CareIQError("VALIDATION_ERROR", f"Invalid time slot. Choose one of: {', '.join(STANDARD_TIME_SLOTS)}.", 422)
        clin_role = (
            db.query(UserRole)
            .filter(UserRole.user_id == payload.clinician_id, UserRole.hospital_id == plan.hospital_id)
            .first()
        )
        if clin_role is None:
            raise CareIQError("FORBIDDEN", "Selected clinician does not belong to this hospital.", 403)

        # Conflict check (also backed by uq_clinician_slot_active!)
        conflict = (
            db.query(FollowupAppointment)
            .filter(
                FollowupAppointment.clinician_id == payload.clinician_id,
                FollowupAppointment.slot_date_iso == payload.slot_date_iso,
                FollowupAppointment.slot_time_hhmm == payload.slot_time_hhmm,
                FollowupAppointment.status == "BOOKED",
                FollowupAppointment.discharge_plan_id != plan.id,
            )
            .first()
        )
        if conflict is not None:
            raise CareIQError(
                "SLOT_UNAVAILABLE",
                "No suitable slot: the selected clinician already has a booking at that date and time. Please choose another slot.",
                409,
            )

        now_iso = utc_iso()
        plan.followup_required = True
        plan.no_followup_reason = None
        if existing is None:
            db.add(
                FollowupAppointment(
                    discharge_plan_id=plan.id,
                    hospital_id=plan.hospital_id,
                    department_code=payload.department_code.upper(),
                    clinician_id=payload.clinician_id,
                    slot_date_iso=payload.slot_date_iso,
                    slot_time_hhmm=payload.slot_time_hhmm,
                    visit_reason=payload.visit_reason.strip(),
                    status="BOOKED",
                    created_at_utc=now_iso,
                    updated_at_utc=now_iso,
                )
            )
        else:
            existing.department_code = payload.department_code.upper()
            existing.clinician_id = payload.clinician_id
            existing.slot_date_iso = payload.slot_date_iso
            existing.slot_time_hhmm = payload.slot_time_hhmm
            existing.visit_reason = payload.visit_reason.strip()
            existing.status = "BOOKED"
            existing.updated_at_utc = now_iso
        _invalidate_confirmation_if_needed(plan)
        try:
            db.flush()
        except IntegrityError as exc:
            raise CareIQError("SLOT_UNAVAILABLE", "No suitable slot — concurrent booking conflict.", 409) from exc
    return _serialize_plan(plan, db)


class ChecklistReq(BaseModel):
    identity_verified: bool
    warning_signs_explained: bool
    discharge_documents_ready: bool


@router.post("/{plan_id}/checklist")
def update_checklist(
    plan_id: str,
    payload: ChecklistReq,
    auth: AuthenticatedUser = Depends(require_roles("discharge_clinician", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    plan = db.get(DischargePlan, plan_id)
    if plan is None or not auth.can_access_hospital(plan.hospital_id):
        raise CareIQError("NOT_FOUND", "Discharge plan not found.", 404)
    if plan.status == "FINALIZED":
        raise CareIQError("INVALID_STATE", "Finalized plan is immutable.", 409)
    plan.checklist_json = json.dumps(payload.model_dump())
    invs = db.query(DischargeInvestigation).filter(DischargeInvestigation.discharge_plan_id == plan.id).all()
    meds = db.query(MedicationPlanItem).filter(MedicationPlanItem.discharge_plan_id == plan.id).all()
    fup = db.query(FollowupAppointment).filter(FollowupAppointment.discharge_plan_id == plan.id).first()
    prog = _compute_progress(plan, invs, meds, fup)
    plan.status = "READY_FOR_REVIEW" if (prog["completed_areas"] == 3 and prog["checklist_complete"]) else "IN_PROGRESS"
    plan.version += 1
    plan.updated_at_utc = utc_iso()
    db.commit()
    return _serialize_plan(plan, db)


@router.post("/{plan_id}/finalize")
def finalize_discharge(
    plan_id: str,
    auth: AuthenticatedUser = Depends(require_roles("discharge_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    """ATOMIC discharge finalization: strictly blocks incomplete items & unresolved Before You Act alerts."""
    with begin_immediate(db):
        plan = db.get(DischargePlan, plan_id)
        if plan is None or not auth.can_access_hospital(plan.hospital_id):
            raise CareIQError("NOT_FOUND", "Discharge plan not found.", 404)
        if plan.status == "FINALIZED":
            raise CareIQError("ALREADY_FINALIZED", "Discharge has already been finalized.", 409)

        invs = db.query(DischargeInvestigation).filter(DischargeInvestigation.discharge_plan_id == plan.id).all()
        meds = db.query(MedicationPlanItem).filter(MedicationPlanItem.discharge_plan_id == plan.id).all()
        fup = db.query(FollowupAppointment).filter(FollowupAppointment.discharge_plan_id == plan.id).first()
        prog = _compute_progress(plan, invs, meds, fup)

        if prog["blocking_reasons"]:
            raise CareIQError(
                "DISCHARGE_INCOMPLETE",
                "Cannot finalize discharge: " + " | ".join(b["message"] for b in prog["blocking_reasons"]),
                409,
                {b["area"]: b["message"] for b in prog["blocking_reasons"]},
            )
        if not prog["checklist_complete"]:
            raise CareIQError(
                "CHECKLIST_INCOMPLETE",
                "All final discharge checklist items must be ticked before finalizing.",
                409,
            )

        # Before You Act guard (PS-003 cross-module enforcement!)
        bya = compute_record_health(db, plan.patient_id)
        if bya["before_you_act_blocked"]:
            raise CareIQError(
                "BEFORE_YOU_ACT_BLOCKED",
                "CAREIQ CHECK: Resolve critical/blocking PS-003 record discrepancy alert(s) before finalizing discharge.",
                409,
                {"blocking": "; ".join(d["title"] for d in bya["blocking_discrepancies"])},
            )

        now = utc_now()
        now_iso = utc_iso(now)
        enc = db.get(Encounter, plan.encounter_id)
        pat = db.get(Patient, plan.patient_id)
        hosp = db.get(Hospital, plan.hospital_id)
        ward = db.get(Ward, enc.ward_id) if enc and enc.ward_id else None

        fup_clinician_name = None
        if fup:
            cu = db.get(User, fup.clinician_id)
            fup_clinician_name = cu.display_name if cu else fup.clinician_id

        snapshot = {
            "patient_name": pat.full_name if pat else plan.patient_id,
            "mrn": pat.mrn if pat else "",
            "hospital_name": hosp.name if hosp else plan.hospital_id,
            "ward_name": ward.name if ward else "—",
            "chief_complaint": enc.chief_complaint if enc else "",
            "finalized_by_name": auth.user.display_name,
            "finalized_at_utc": now_iso,
            "investigations": [
                {
                    "name": i.name,
                    "status": i.status,
                    "is_required": i.is_required,
                    "result_summary": i.result_summary,
                    "not_required_reason": i.not_required_reason,
                    "notes": i.notes,
                }
                for i in invs
            ],
            "medications": [
                {
                    "medicine_name": m.medicine_name,
                    "dose": m.dose,
                    "frequency": m.frequency,
                    "timing": m.timing,
                    "duration": m.duration,
                    "action": m.action,
                    "patient_instructions": m.patient_instructions,
                }
                for m in meds
            ],
            "followup_required": plan.followup_required,
            "no_followup_reason": plan.no_followup_reason,
            "followup": (
                {
                    "department_code": fup.department_code,
                    "clinician_name": fup_clinician_name,
                    "slot_date_iso": fup.slot_date_iso,
                    "slot_time_hhmm": fup.slot_time_hhmm,
                    "visit_reason": fup.visit_reason,
                }
                if fup and plan.followup_required
                else None
            ),
        }

        pdf_bytes = build_discharge_pdf(snapshot)
        pdf_key = f"discharge_{uuid.uuid4().hex}.pdf"
        upload_root = get_settings().upload_dir.resolve()
        upload_root.mkdir(parents=True, exist_ok=True)
        pdf_path = upload_root / pdf_key
        pdf_path.write_bytes(pdf_bytes)

        plan.status = "FINALIZED"
        plan.finalized_by_id = auth.id
        plan.finalized_at_utc = now_iso
        plan.summary_snapshot_json = json.dumps(snapshot, ensure_ascii=False)
        plan.summary_pdf_storage_key = pdf_key
        plan.version += 1
        plan.updated_at_utc = now_iso

        # Transition occupied bed -> CLEANING (never immediately AVAILABLE!)
        if enc:
            enc.status = "DISCHARGED"
            enc.discharged_at_utc = now_iso
            if enc.bed_id:
                bed = db.get(Bed, enc.bed_id)
                if bed and bed.status == "OCCUPIED" and bed.current_encounter_id == enc.id:
                    clean_mins = int(get_bed_policy(db).get("cleaning_minutes_default", 45))
                    bed.status = "CLEANING"
                    bed.current_encounter_id = None
                    bed.cleaning_started_at_utc = now_iso
                    bed.expected_ready_at_utc = utc_iso(now + timedelta(minutes=clean_mins))
                    bed.version += 1
                    bed.updated_at_utc = now_iso
                    if hosp:
                        hosp.last_updated_utc = now_iso
                    db.add(
                        BedEvent(
                            bed_id=bed.id,
                            hospital_id=bed.hospital_id,
                            from_status="OCCUPIED",
                            to_status="CLEANING",
                            encounter_id=enc.id,
                            actor_id=auth.id,
                            reason="Discharge finalized; bed queued for cleaning",
                            created_at_utc=now_iso,
                        )
                    )

        # Auto-issue counter-referral if linked to an ARRIVED/TREATMENT_COMPLETE PS-001 referral!
        linked_ref = (
            db.query(Referral)
            .filter(
                Referral.encounter_id == plan.encounter_id,
                Referral.state.in_(["ARRIVED", "TREATMENT_COMPLETE"]),
            )
            .first()
        )
        counter_ref_id = None
        if linked_ref:
            prev_state = linked_ref.state
            med_text = "; ".join(f"{m.medicine_name} {m.dose} ({m.frequency}, {m.duration})" for m in meds) or "No continuing medications"
            fup_text = (
                f"{fup.department_code} follow-up on {fup.slot_date_iso} at {fup.slot_time_hhmm} ({fup.visit_reason})"
                if fup and plan.followup_required
                else f"No follow-up required: {plan.no_followup_reason}"
            )
            linked_ref.counter_referral_json = json.dumps(
                {
                    "treatment_completed": f"Inpatient care completed at {hosp.name if hosp else plan.hospital_id}. Discharge finalized.",
                    "condition_at_return": "Cleared for discharge per clinician checklist",
                    "continuing_medicines": med_text,
                    "follow_up_instructions": fup_text,
                    "sent_at_utc": now_iso,
                    "sent_by": auth.user.display_name,
                    "source": "PS9 Discharge Finalization",
                }
            )
            linked_ref.state = "COUNTER_REFERRAL_SENT"
            linked_ref.version += 1
            linked_ref.updated_at_utc = now_iso
            counter_ref_id = linked_ref.id
            db.add(
                ReferralEvent(
                    referral_id=linked_ref.id,
                    from_state=prev_state,
                    to_state="COUNTER_REFERRAL_SENT",
                    actor_id=auth.id,
                    actor_role=auth.primary_role,
                    hospital_id=plan.hospital_id,
                    reason="Auto-issued counter-referral upon PS9 discharge finalization",
                    created_at_utc=now_iso,
                )
            )

        record_audit_event(
            db,
            entity_type="discharge_plan",
            entity_id=plan.id,
            event_type="DISCHARGE_FINALIZED",
            actor_id=auth.id,
            actor_role="discharge_clinician",
            hospital_id=plan.hospital_id,
            diff={"counter_referral_id": counter_ref_id, "bed_sent_to_cleaning": bool(enc and enc.bed_id)},
        )
    result = _serialize_plan(plan, db)
    result["counter_referral_id"] = counter_ref_id
    return result


@router.get("/{plan_id}/pdf")
def download_discharge_pdf(
    plan_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = db.get(DischargePlan, plan_id)
    if plan is None or not auth.can_access_hospital(plan.hospital_id):
        raise CareIQError("NOT_FOUND", "Discharge plan not found.", 404)
    if not plan.summary_pdf_storage_key:
        raise CareIQError("NOT_FOUND", "Discharge PDF is generated only after finalization.", 404)
    path = resolve_stored_file(plan.summary_pdf_storage_key)
    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        filename=f"discharge_{plan.patient_id}.pdf",
        headers={
            "Content-Disposition": f'attachment; filename="discharge_{plan.patient_id}.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )

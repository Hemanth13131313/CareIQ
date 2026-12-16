"""Role-scoped analytics dashboards (Overview, Referral Delays, Documentation Quality)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import (
    Ambulance,
    AuditEvent,
    Discrepancy,
    DoctorDirectory,
    DoctorRegistration,
    EmergencyCase,
    Encounter,
    Hospital,
    InfectionCluster,
    Notification,
    Patient,
    PatientRegistration,
    Referral,
    ReferralEvent,
)
from app.security.auth import AuthenticatedUser, get_current_user
from app.services.beds import get_live_bed_counts
from app.services.discrepancies import compute_record_health

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboards"])


def _parse_iso(val: str) -> datetime:
    dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


@router.get("/overview")
def overview_dashboard(
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hids = list(auth.hospital_ids)
    primary_h = auth.primary_hospital_id

    ref_q = db.query(Referral).filter(
        Referral.sending_hospital_id.in_(hids) | (Referral.receiving_hospital_id.in_(hids) & (Referral.state != "DRAFT"))
    )
    referrals = ref_q.all()
    emergency_open = sum(1 for r in referrals if r.is_emergency_escalated and r.state not in {"CLOSED", "CANCELLED", "REJECTED"})
    active_referrals = sum(1 for r in referrals if r.state not in {"CLOSED", "CANCELLED", "REJECTED"})

    bed_counts = get_live_bed_counts(db, primary_h)
    bed_total = sum(v["total"] for v in bed_counts.values())
    bed_avail = sum(v["AVAILABLE"] for v in bed_counts.values())
    bed_cleaning = sum(v["CLEANING"] for v in bed_counts.values())

    shared_pids = [
        row[0]
        for row in db.query(Referral.patient_id)
        .filter(
            (Referral.sending_hospital_id.in_(hids) | Referral.receiving_hospital_id.in_(hids)),
            Referral.state != "DRAFT",
        )
        .distinct()
        .all()
    ]
    scoped_patient_ids = [
        row[0]
        for row in db.query(Patient.id)
        .filter(Patient.origin_hospital_id.in_(hids) | Patient.id.in_(shared_pids))
        .all()
    ]
    open_discrep = (
        db.query(Discrepancy)
        .filter(
            Discrepancy.patient_id.in_(scoped_patient_ids),
            Discrepancy.status.in_(["OPEN", "IN_REVIEW", "REOPENED"]),
        )
        .count()
        if scoped_patient_ids
        else 0
    )
    discharge_pending = db.query(Encounter).filter(Encounter.hospital_id.in_(hids), Encounter.status.in_(["ADMITTED", "DISCHARGE_READY"])).count()
    open_clusters = db.query(InfectionCluster).filter(InfectionCluster.hospital_id.in_(hids), InfectionCluster.status != "RESOLVED").count()

    # CR-01..CR-05 live DB metrics
    total_patients = len(scoped_patient_ids)
    pending_pat_regs = db.query(PatientRegistration).filter(PatientRegistration.status.in_(["PENDING_REVIEW", "UNDER_REVIEW", "ADDITIONAL_INFO_REQUIRED"])).count()
    registered_doctors = db.query(DoctorDirectory).filter(DoctorDirectory.is_active.is_(True)).count()
    pending_doc_regs = db.query(DoctorRegistration).filter(DoctorRegistration.status.in_(["PENDING_VERIFICATION", "UNDER_REVIEW", "ADDITIONAL_INFO_REQUIRED"])).count()
    active_emergency_cases = db.query(EmergencyCase).filter(EmergencyCase.status.notin_(["CLOSED", "CANCELLED"])).count()
    available_ambulances = db.query(Ambulance).filter(Ambulance.is_active.is_(True), Ambulance.availability_status == "AVAILABLE").count()
    total_ambulances = db.query(Ambulance).filter(Ambulance.is_active.is_(True)).count()
    unread_notifications = db.query(Notification).filter(Notification.is_read.is_(False)).count()

    bed_occupied = sum(v["OCCUPIED"] for v in bed_counts.values())
    bed_occupancy_pct = round((bed_occupied / bed_total) * 100.0, 1) if bed_total else 0.0
    bed_by_type = [
        {
            "bed_type": bt,
            "total": vals["total"],
            "available": vals["AVAILABLE"],
            "occupied": vals["OCCUPIED"],
            "reserved": vals["RESERVED"],
            "cleaning": vals["CLEANING"],
        }
        for bt, vals in sorted(bed_counts.items())
    ]

    ref_by_state_map: dict[str, int] = defaultdict(int)
    for r in referrals:
        ref_by_state_map[r.state] += 1
    ref_summary = [{"state": k, "count": v} for k, v in sorted(ref_by_state_map.items())]

    urgent_cases = (
        db.query(EmergencyCase)
        .filter(EmergencyCase.status.notin_(["CLOSED", "CANCELLED"]))
        .order_by(EmergencyCase.created_at_utc.desc())
        .limit(6)
        .all()
    )
    recent_audit = (
        db.query(AuditEvent)
        .order_by(AuditEvent.created_at_utc.desc())
        .limit(8)
        .all()
    )

    return {
        "primary_hospital_id": primary_h,
        "kpis": {
            "total_patients": total_patients,
            "pending_patient_registrations": pending_pat_regs,
            "registered_doctors": registered_doctors,
            "pending_doctor_verifications": pending_doc_regs,
            "active_emergency_cases": active_emergency_cases,
            "available_ambulances": available_ambulances,
            "total_ambulances": total_ambulances,
            "active_referrals": active_referrals,
            "emergency_referrals": emergency_open,
            "beds_total": bed_total,
            "beds_available": bed_avail,
            "beds_occupied": bed_occupied,
            "bed_occupancy_pct": bed_occupancy_pct,
            "beds_cleaning": bed_cleaning,
            "open_discrepancies": open_discrep,
            "inpatients_discharge_scope": discharge_pending,
            "open_infection_clusters": open_clusters,
            "unread_notifications": unread_notifications,
        },
        "bed_occupancy_chart": bed_by_type,
        "referral_summary": ref_summary,
        "urgent_cases": [
            {
                "id": c.id,
                "case_code": c.case_code,
                "requester_name": c.requester_name,
                "location_text": c.location_text,
                "reported_urgency": c.reported_urgency,
                "clinician_reviewed_priority": c.clinician_reviewed_priority,
                "status": c.status,
                "created_at_utc": c.created_at_utc,
            }
            for c in urgent_cases
        ],
        "recent_activity": [
            {
                "id": a.id,
                "event_type": a.event_type,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "on_behalf_of_clinician": a.on_behalf_of_clinician,
                "reason": a.reason,
                "created_at_utc": a.created_at_utc,
            }
            for a in recent_audit
        ],
        "source_note": "100% live DB-derived counts from synthetic academic dataset (no dummy metrics).",
    }


@router.get("/search")
def global_admin_search(
    q: str = Query(min_length=2, max_length=120),
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Scoped global ERP search across patients, registrations, doctors, ambulances, emergencies, referrals."""
    like = f"%{q.strip()}%"
    hids = list(auth.hospital_ids)
    patients = (
        db.query(Patient)
        .filter(Patient.origin_hospital_id.in_(hids), or_(Patient.full_name.ilike(like), Patient.mrn.ilike(like)))
        .limit(5)
        .all()
    )
    doctors = (
        db.query(DoctorDirectory)
        .filter(or_(DoctorDirectory.full_name.ilike(like), DoctorDirectory.specialization.ilike(like), DoctorDirectory.medical_registration_number.ilike(like)))
        .limit(5)
        .all()
    )
    ambulances = (
        db.query(Ambulance)
        .filter(or_(Ambulance.driver_name.ilike(like), Ambulance.driver_code.ilike(like), Ambulance.vehicle_reg_no.ilike(like), Ambulance.primary_phone.ilike(like)))
        .limit(5)
        .all()
    )
    emergencies = (
        db.query(EmergencyCase)
        .filter(or_(EmergencyCase.case_code.ilike(like), EmergencyCase.requester_name.ilike(like), EmergencyCase.reported_concern.ilike(like)))
        .limit(5)
        .all()
    )
    pat_regs = (
        db.query(PatientRegistration)
        .filter(or_(PatientRegistration.reference_code.ilike(like), PatientRegistration.full_name.ilike(like), PatientRegistration.mobile_number.ilike(like)))
        .limit(5)
        .all()
    )
    referrals = (
        db.query(Referral)
        .filter(
            (Referral.sending_hospital_id.in_(hids) | Referral.receiving_hospital_id.in_(hids)),
            or_(
                Referral.referral_code.ilike(like),
                Referral.required_department_code.ilike(like),
                Referral.reason_for_referral.ilike(like),
            ),
        )
        .limit(5)
        .all()
    )
    return {
        "query": q.strip(),
        "patients": [{"id": p.id, "label": f"{p.full_name} ({p.mrn})", "url": f"/admin/patients/{p.id}"} for p in patients],
        "patient_registrations": [{"id": r.id, "label": f"{r.full_name} ({r.reference_code})", "url": "/admin/registrations/patients"} for r in pat_regs],
        "doctors": [{"id": d.id, "label": f"{d.full_name} — {d.specialization}", "url": "/admin/doctors"} for d in doctors],
        "ambulances": [{"id": a.id, "label": f"{a.driver_code} · {a.driver_name} ({a.availability_status})", "url": "/admin/ambulances"} for a in ambulances],
        "emergencies": [{"id": e.id, "label": f"{e.case_code} · {e.requester_name} ({e.status})", "url": "/admin/emergency"} for e in emergencies],
        "referrals": [{"id": r.id, "label": f"{r.referral_code} · {r.required_department_code} ({r.state})", "url": f"/admin/referrals/{r.id}"} for r in referrals],
    }


@router.get("/referrals")
def referrals_dashboard(
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hids = list(auth.hospital_ids)
    refs = (
        db.query(Referral)
        .filter(
            Referral.sending_hospital_id.in_(hids) | (Referral.receiving_hospital_id.in_(hids) & (Referral.state != "DRAFT"))
        )
        .all()
    )
    by_priority: dict[str, int] = defaultdict(int)
    by_state: dict[str, int] = defaultdict(int)
    delays_sent_to_accept_min: list[float] = []
    delays_accept_to_arrive_min: list[float] = []

    for r in refs:
        by_priority[r.priority_final or r.priority_suggested or "UNASSESSED"] += 1
        by_state[r.state] += 1
        evs = db.query(ReferralEvent).filter(ReferralEvent.referral_id == r.id).order_by(ReferralEvent.created_at_utc.asc()).all()
        ts_map: dict[str, datetime] = {}
        for ev in evs:
            ts_map.setdefault(ev.to_state, _parse_iso(ev.created_at_utc))
        if "SENT" in ts_map and "ACCEPTED" in ts_map:
            delays_sent_to_accept_min.append(max(0.0, (ts_map["ACCEPTED"] - ts_map["SENT"]).total_seconds() / 60.0))
        if "ACCEPTED" in ts_map and "ARRIVED" in ts_map:
            delays_accept_to_arrive_min.append(max(0.0, (ts_map["ARRIVED"] - ts_map["ACCEPTED"]).total_seconds() / 60.0))

    return {
        "total_referrals": len(refs),
        "by_priority": [{"priority": k, "count": v} for k, v in sorted(by_priority.items())],
        "by_state": [{"state": k, "count": v} for k, v in sorted(by_state.items())],
        "delay_tracking": {
            "avg_sent_to_accept_minutes": round(sum(delays_sent_to_accept_min) / len(delays_sent_to_accept_min), 1) if delays_sent_to_accept_min else None,
            "avg_accept_to_arrive_minutes": round(sum(delays_accept_to_arrive_min) / len(delays_accept_to_arrive_min), 1) if delays_accept_to_arrive_min else None,
            "sample_count_sent_accept": len(delays_sent_to_accept_min),
            "sample_count_accept_arrive": len(delays_accept_to_arrive_min),
            "note": "Computed strictly from recorded synthetic referral lifecycle events; null when no transitions recorded yet.",
        },
    }


@router.get("/discrepancies")
def discrepancies_dashboard(
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hids = list(auth.hospital_ids)
    shared_pids = [
        row[0]
        for row in db.query(Referral.patient_id)
        .filter(
            (Referral.sending_hospital_id.in_(hids) | Referral.receiving_hospital_id.in_(hids)),
            Referral.state != "DRAFT",
        )
        .distinct()
        .all()
    ]
    patients = db.query(Patient).filter(Patient.origin_hospital_id.in_(hids) | Patient.id.in_(shared_pids)).all()
    patient_ids = [p.id for p in patients]
    discs = db.query(Discrepancy).filter(Discrepancy.patient_id.in_(patient_ids)).all() if patient_ids else []

    by_type: dict[str, int] = defaultdict(int)
    by_sev: dict[str, int] = defaultdict(int)
    resolved = 0
    pending = 0
    for d in discs:
        by_type[d.discrepancy_type] += 1
        by_sev[d.severity] += 1
        if d.status in {"CONFIRMED", "CORRECTED", "DISMISSED"}:
            resolved += 1
        else:
            pending += 1

    patient_summaries = []
    for p in patients:
        h = compute_record_health(db, p.id)
        patient_summaries.append(
            {
                "patient_id": p.id,
                "patient_name": p.full_name,
                "mrn": p.mrn,
                "health_status": h["status"],
                "open_count": h["open_count"],
                "critical_high_open": h["critical_high_open"],
                "before_you_act_blocked": h["before_you_act_blocked"],
            }
        )
    # High priority patients first!
    rank = {"ATTENTION_REQUIRED": 0, "REVIEW_NEEDED": 1, "VERIFIED": 2}
    patient_summaries.sort(key=lambda x: (rank.get(x["health_status"], 9), -x["open_count"], x["patient_name"]))

    return {
        "patients_checked": len(patients),
        "total_discrepancies": len(discs),
        "resolved_count": resolved,
        "pending_count": pending,
        "by_category": [{"category": k, "count": v} for k, v in sorted(by_type.items(), key=lambda x: -x[1])],
        "by_severity": [{"severity": k, "count": v} for k, v in sorted(by_sev.items())],
        "patients": patient_summaries,
    }

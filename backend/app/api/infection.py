"""PS10 Infection Control Surveillance API (all 6 screens from PDF pp. 31-35)."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import (
    AIArtifact,
    AIJob,
    ClinicalProcedure,
    ClusterMember,
    ClusterReview,
    InfectionCluster,
    InfectionEvent,
    Patient,
    User,
    Ward,
)
from app.security.auth import AuthenticatedUser, get_current_user, require_roles
from app.services.audit import record_audit_event
from app.services.infection import run_cluster_detection

router = APIRouter(prefix="/api/v1/infection", tags=["infection"])


def _resolve_hosp(auth: AuthenticatedUser, hospital_id: str | None) -> str:
    target = hospital_id or auth.primary_hospital_id
    if not auth.can_access_hospital(target):
        raise CareIQError("FORBIDDEN", "Not authorized for this hospital's surveillance data.", 403)
    return target


def _period_bounds(period: str, from_date: str | None, to_date: str | None) -> tuple[str | None, str | None]:
    ref = get_settings().reference_date
    if period == "today":
        return f"{ref.isoformat()}T00:00:00", f"{ref.isoformat()}T23:59:59"
    if period == "7d":
        return f"{(ref - timedelta(days=7)).isoformat()}T00:00:00", f"{(ref + timedelta(days=1)).isoformat()}T23:59:59"
    if period == "30d":
        return f"{(ref - timedelta(days=30)).isoformat()}T00:00:00", f"{(ref + timedelta(days=1)).isoformat()}T23:59:59"
    if period == "custom":
        f_iso = f"{from_date}T00:00:00" if from_date else None
        t_iso = f"{to_date}T23:59:59" if to_date else None
        return f_iso, t_iso
    return None, None


@router.get("/dashboard")
def infection_dashboard(
    hospital_id: str | None = None,
    ward_id: str | None = None,
    period: str = Query(default="30d", pattern="^(today|7d|30d|custom|all)$"),
    from_date: str | None = None,
    to_date: str | None = None,
    category: str | None = None,
    severity: str | None = None,
    search: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    wards = {w.id: w for w in db.query(Ward).filter(Ward.hospital_id == hid).all()}
    q = db.query(InfectionEvent).filter(InfectionEvent.hospital_id == hid)
    if ward_id:
        q = q.filter(InfectionEvent.ward_id == ward_id)
    if category:
        q = q.filter(InfectionEvent.category == category)
    if severity:
        q = q.filter(InfectionEvent.severity == severity)
    start_iso, end_iso = _period_bounds(period, from_date, to_date)
    if start_iso:
        q = q.filter(InfectionEvent.occurred_at_utc >= start_iso)
    if end_iso:
        q = q.filter(InfectionEvent.occurred_at_utc <= end_iso)
    events = q.order_by(InfectionEvent.occurred_at_utc.desc()).all()
    ev_pids = list({e.patient_id for e in events})
    patients = {p.id: p for p in db.query(Patient).filter(Patient.id.in_(ev_pids)).all()} if ev_pids else {}
    if search:
        term = search.strip().lower()
        events = [
            e
            for e in events
            if term in e.summary.lower()
            or term in e.category.lower()
            or (e.patient_id in patients and term in patients[e.patient_id].full_name.lower())
        ]

    # Trends by day
    trend_map: dict[str, int] = defaultdict(int)
    ward_map: dict[str, int] = defaultdict(int)
    for e in events:
        trend_map[e.occurred_at_utc[:10]] += 1
        wname = wards[e.ward_id].name if e.ward_id in wards else e.ward_id
        ward_map[wname] += 1

    clusters_q = db.query(InfectionCluster).filter(InfectionCluster.hospital_id == hid)
    if ward_id:
        clusters_q = clusters_q.filter(InfectionCluster.ward_id == ward_id)
    if category:
        clusters_q = clusters_q.filter(InfectionCluster.category == category)
    clusters = clusters_q.order_by(InfectionCluster.created_at_utc.desc()).all()

    procs_flagged = db.query(ClinicalProcedure).filter(
        ClinicalProcedure.hospital_id == hid,
        ClinicalProcedure.review_status == "NEEDS_INVESTIGATION",
    )
    if ward_id:
        procs_flagged = procs_flagged.filter(ClinicalProcedure.ward_id == ward_id)

    patients_needing_review = len({e.patient_id for e in events if e.review_status == "NEEDS_REVIEW"})
    open_investigations = len([c for c in clusters if c.status != "RESOLVED"])

    return {
        "hospital_id": hid,
        "cards": {
            "patients_needing_review": patients_needing_review,
            "unusual_ward_events": len([e for e in events if e.severity in {"HIGH", "URGENT"} or e.review_status == "NEEDS_REVIEW"]),
            "procedures_needing_attention": procs_flagged.count(),
            "open_investigations": open_investigations,
        },
        "trend": [{"date": d, "count": trend_map[d]} for d in sorted(trend_map.keys())],
        "ward_comparison": [{"ward_name": w, "event_count": c} for w, c in sorted(ward_map.items(), key=lambda x: -x[1])],
        "alerts": [
            {
                "id": c.id,
                "ward_id": c.ward_id,
                "ward_name": wards[c.ward_id].name if c.ward_id in wards else c.ward_id,
                "category": c.category,
                "priority": c.priority,
                "status": c.status,
                "distinct_patient_count": c.distinct_patient_count,
                "event_count": c.event_count,
                "why_flagged": c.why_flagged,
                "window_start_utc": c.window_start_utc,
                "window_end_utc": c.window_end_utc,
            }
            for c in clusters
        ],
        "recent_events": [
            {
                "id": e.id,
                "ward_id": e.ward_id,
                "ward_name": wards[e.ward_id].name if e.ward_id in wards else e.ward_id,
                "patient_id": e.patient_id,
                "patient_name": patients[e.patient_id].full_name if e.patient_id in patients else e.patient_id,
                "category": e.category,
                "severity": e.severity,
                "summary": e.summary,
                "occurred_at_utc": e.occurred_at_utc,
                "review_status": e.review_status,
            }
            for e in events[:20]
        ],
        "notice": "Alerts represent potential unusual patterns for staff review — NOT confirmed outbreaks.",
    }


@router.get("/patients")
def scan_patients(
    hospital_id: str | None = None,
    ward_id: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    review_status: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    wards = {w.id: w for w in db.query(Ward).filter(Ward.hospital_id == hid).all()}
    q = db.query(InfectionEvent).filter(InfectionEvent.hospital_id == hid)
    if ward_id:
        q = q.filter(InfectionEvent.ward_id == ward_id)
    if review_status:
        q = q.filter(InfectionEvent.review_status == review_status)
    if from_date:
        q = q.filter(InfectionEvent.occurred_at_utc >= f"{from_date}T00:00:00")
    if to_date:
        q = q.filter(InfectionEvent.occurred_at_utc <= f"{to_date}T23:59:59")
    events = q.order_by(InfectionEvent.occurred_at_utc.desc()).all()

    grouped: dict[str, list[InfectionEvent]] = defaultdict(list)
    for e in events:
        grouped[e.patient_id].append(e)
    user_map = {u.id: u.display_name for u in db.query(User).all()}

    items = []
    for pid, pevs in grouped.items():
        pat = db.get(Patient, pid)
        latest = pevs[0]
        procs = (
            db.query(ClinicalProcedure)
            .filter(ClinicalProcedure.patient_id == pid, ClinicalProcedure.hospital_id == hid)
            .order_by(ClinicalProcedure.performed_at_utc.desc())
            .all()
        )
        related_pids = list({e.patient_id for e in events if e.ward_id == latest.ward_id and e.patient_id != pid})
        items.append(
            {
                "patient_id": pid,
                "patient_name": pat.full_name if pat else pid,
                "mrn": pat.mrn if pat else "",
                "ward_id": latest.ward_id,
                "ward_name": wards[latest.ward_id].name if latest.ward_id in wards else latest.ward_id,
                "reason_label": latest.summary,
                "event_count": len(pevs),
                "review_status": "NEEDS_REVIEW" if any(e.review_status == "NEEDS_REVIEW" for e in pevs) else "REVIEWED",
                "last_decision": latest.review_decision,
                "last_notes": latest.review_notes,
                "reviewed_at_utc": latest.reviewed_at_utc,
                "reviewed_by_name": user_map.get(latest.reviewed_by_id) if latest.reviewed_by_id else None,
                "events": [
                    {"id": e.id, "category": e.category, "severity": e.severity, "summary": e.summary, "occurred_at_utc": e.occurred_at_utc, "review_status": e.review_status}
                    for e in pevs
                ],
                "procedures": [
                    {"id": pr.id, "procedure_name": pr.procedure_name, "performed_at_utc": pr.performed_at_utc, "review_status": pr.review_status}
                    for pr in procs
                ],
                "related_patient_count": len(related_pids),
            }
        )
    return {"items": items, "total": len(items)}


class PatientInfectionReviewReq(BaseModel):
    decision: str = Field(pattern="^(NO_CONCERN|CONTINUE_MONITORING|INVESTIGATE_FURTHER|URGENT_REVIEW)$")
    notes: str = Field(min_length=3, max_length=1000)


@router.post("/patients/{patient_id}/review")
def review_infection_patient(
    patient_id: str,
    payload: PatientInfectionReviewReq,
    auth: AuthenticatedUser = Depends(require_roles("infection_reviewer", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    evs = db.query(InfectionEvent).filter(InfectionEvent.patient_id == patient_id, InfectionEvent.hospital_id.in_(list(auth.hospital_ids))).all()
    if not evs:
        raise CareIQError("NOT_FOUND", "No surveillance events found for this patient in your hospital.", 404)
    now_iso = utc_iso()
    for e in evs:
        e.review_status = "REVIEWED"
        e.review_decision = payload.decision
        e.review_notes = payload.notes.strip()
        e.reviewed_by_id = auth.id
        e.reviewed_at_utc = now_iso
    record_audit_event(db, entity_type="infection_patient", entity_id=patient_id, event_type="INFECTION_PATIENT_REVIEWED", actor_id=auth.id, actor_role=auth.primary_role, hospital_id=auth.primary_hospital_id, reason=payload.notes.strip(), diff={"decision": payload.decision})
    db.commit()
    return {"patient_id": patient_id, "review_status": "REVIEWED", "decision": payload.decision, "reviewed_events": len(evs)}


@router.get("/ward-events")
def list_ward_events(
    hospital_id: str | None = None,
    ward_id: str | None = None,
    category: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    wards = {w.id: w for w in db.query(Ward).filter(Ward.hospital_id == hid).all()}
    q = db.query(InfectionEvent).filter(InfectionEvent.hospital_id == hid)
    if ward_id:
        q = q.filter(InfectionEvent.ward_id == ward_id)
    if category:
        q = q.filter(InfectionEvent.category == category)
    if from_date:
        q = q.filter(InfectionEvent.occurred_at_utc >= f"{from_date}T00:00:00")
    if to_date:
        q = q.filter(InfectionEvent.occurred_at_utc <= f"{to_date}T23:59:59")
    rows = q.order_by(InfectionEvent.occurred_at_utc.desc()).all()
    row_pids = list({e.patient_id for e in rows})
    patients = {p.id: p for p in db.query(Patient).filter(Patient.id.in_(row_pids)).all()} if row_pids else {}
    return {
        "items": [
            {
                "id": e.id,
                "ward_id": e.ward_id,
                "ward_name": wards[e.ward_id].name if e.ward_id in wards else e.ward_id,
                "patient_id": e.patient_id,
                "patient_name": patients[e.patient_id].full_name if e.patient_id in patients else e.patient_id,
                "category": e.category,
                "severity": e.severity,
                "summary": e.summary,
                "occurred_at_utc": e.occurred_at_utc,
                "review_status": e.review_status,
                "review_decision": e.review_decision,
                "unusual_label": "Review needed" if e.review_status == "NEEDS_REVIEW" or e.severity in {"HIGH", "URGENT"} else "Ordinary entry",
            }
            for e in rows
        ],
        "total": len(rows),
    }


class CreateWardEventReq(BaseModel):
    hospital_id: str | None = None
    ward_id: str
    patient_id: str
    event_key: str = Field(min_length=3, max_length=160)
    category: str = Field(pattern="^(FEVER_CLUSTER|RESPIRATORY|WOUND_SSI|GI_DIARRHEA|URINARY_CAUTI|BLOODSTREAM_CLABSI|OTHER)$")
    severity: str = Field(default="HIGH", pattern="^(LOW|MODERATE|HIGH|URGENT)$")
    summary: str = Field(min_length=4, max_length=500)
    occurred_at_utc: str | None = None


@router.post("/ward-events", status_code=201)
def create_ward_event(
    payload: CreateWardEventReq,
    auth: AuthenticatedUser = Depends(require_roles("infection_reviewer", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    from app.models import Encounter, Referral

    hid = _resolve_hosp(auth, payload.hospital_id)
    ward = db.get(Ward, payload.ward_id)
    if ward is None or ward.hospital_id != hid:
        raise CareIQError("VALIDATION_ERROR", "Ward does not belong to hospital.", 422)
    pat = db.get(Patient, payload.patient_id)
    if pat is None:
        raise CareIQError("NOT_FOUND", "Patient not found.", 404)
    has_local_enc = db.query(Encounter).filter(Encounter.patient_id == pat.id, Encounter.hospital_id == hid).first() is not None
    has_ref = db.query(Referral).filter(Referral.patient_id == pat.id, (Referral.sending_hospital_id == hid) | (Referral.receiving_hospital_id == hid), Referral.state != "DRAFT").first() is not None
    if pat.origin_hospital_id != hid and not has_local_enc and not has_ref:
        raise CareIQError("FORBIDDEN", "Patient does not belong to this hospital.", 403)
    dup = db.query(InfectionEvent).filter(InfectionEvent.event_key == payload.event_key).first()
    if dup is not None:
        if dup.hospital_id != hid:
            raise CareIQError("CONFLICT", "An event with this key already exists.", 409)
        return {"id": dup.id, "deduplicated": True, "event_key": dup.event_key}
    ev = InfectionEvent(
        hospital_id=hid,
        ward_id=payload.ward_id,
        patient_id=payload.patient_id,
        event_key=payload.event_key,
        category=payload.category,
        severity=payload.severity,
        summary=payload.summary.strip(),
        occurred_at_utc=payload.occurred_at_utc or utc_iso(),
        review_status="NEEDS_REVIEW",
        created_at_utc=utc_iso(),
    )
    db.add(ev)
    db.flush()
    record_audit_event(db, entity_type="infection_event", entity_id=ev.id, event_type="INFECTION_EVENT_CREATED", actor_id=auth.id, actor_role=auth.primary_role, hospital_id=hid, diff={"ward_id": ev.ward_id, "category": ev.category})
    db.commit()
    return {"id": ev.id, "deduplicated": False, "event_key": ev.event_key}


@router.get("/procedures")
def list_procedures(
    hospital_id: str | None = None,
    ward_id: str | None = None,
    category: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    wards = {w.id: w for w in db.query(Ward).filter(Ward.hospital_id == hid).all()}
    q = db.query(ClinicalProcedure).filter(ClinicalProcedure.hospital_id == hid)
    if ward_id:
        q = q.filter(ClinicalProcedure.ward_id == ward_id)
    if category:
        q = q.filter(ClinicalProcedure.procedure_category == category)
    rows = q.order_by(ClinicalProcedure.performed_at_utc.desc()).all()
    proc_pids = list({p.patient_id for p in rows})
    patients = {p.id: p for p in db.query(Patient).filter(Patient.id.in_(proc_pids)).all()} if proc_pids else {}
    return {
        "items": [
            {
                "id": p.id,
                "ward_id": p.ward_id,
                "ward_name": wards[p.ward_id].name if p.ward_id in wards else p.ward_id,
                "patient_id": p.patient_id,
                "patient_name": patients[p.patient_id].full_name if p.patient_id in patients else p.patient_id,
                "procedure_category": p.procedure_category,
                "procedure_name": p.procedure_name,
                "performed_at_utc": p.performed_at_utc,
                "performer_synthetic": p.performer_synthetic,
                "review_status": p.review_status,
                "notes": p.notes,
                "reviewed_at_utc": p.reviewed_at_utc,
            }
            for p in rows
        ],
        "total": len(rows),
    }


class ProcedureReviewReq(BaseModel):
    review_status: str = Field(pattern="^(REVIEWED|NEEDS_INVESTIGATION)$")
    notes: str = Field(min_length=2, max_length=600)


@router.post("/procedures/{proc_id}/review")
def review_procedure(
    proc_id: str,
    payload: ProcedureReviewReq,
    auth: AuthenticatedUser = Depends(require_roles("infection_reviewer")),
    db: Session = Depends(get_db),
) -> dict:
    proc = db.get(ClinicalProcedure, proc_id)
    if proc is None or not auth.can_access_hospital(proc.hospital_id):
        raise CareIQError("NOT_FOUND", "Procedure not found or unauthorized.", 404)
    proc.review_status = payload.review_status
    proc.notes = payload.notes.strip()
    proc.reviewed_by_id = auth.id
    proc.reviewed_at_utc = utc_iso()
    record_audit_event(db, entity_type="clinical_procedure", entity_id=proc.id, event_type="PROCEDURE_REVIEWED", actor_id=auth.id, actor_role=auth.primary_role, hospital_id=proc.hospital_id, reason=payload.notes.strip(), diff={"review_status": proc.review_status})
    db.commit()
    return {"id": proc.id, "review_status": proc.review_status, "notes": proc.notes}


@router.post("/detect")
def trigger_detection(
    hospital_id: str | None = None,
    auth: AuthenticatedUser = Depends(require_roles("infection_reviewer", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    clusters = run_cluster_detection(db, hospital_id=hid, actor_id=auth.id)
    return {"hospital_id": hid, "cluster_count": len(clusters), "cluster_ids": [c.id for c in clusters]}


@router.get("/clusters")
def list_clusters(
    hospital_id: str | None = None,
    ward_id: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    wards = {w.id: w for w in db.query(Ward).filter(Ward.hospital_id == hid).all()}
    q = db.query(InfectionCluster).filter(InfectionCluster.hospital_id == hid)
    if ward_id:
        q = q.filter(InfectionCluster.ward_id == ward_id)
    if status:
        q = q.filter(InfectionCluster.status == status)
    if priority:
        q = q.filter(InfectionCluster.priority == priority)
    rows = q.order_by(InfectionCluster.created_at_utc.desc()).all()
    return {
        "items": [
            {
                "id": c.id,
                "ward_id": c.ward_id,
                "ward_name": wards[c.ward_id].name if c.ward_id in wards else c.ward_id,
                "category": c.category,
                "window_start_utc": c.window_start_utc,
                "window_end_utc": c.window_end_utc,
                "distinct_patient_count": c.distinct_patient_count,
                "event_count": c.event_count,
                "rule_version": c.rule_version,
                "priority": c.priority,
                "status": c.status,
                "why_flagged": c.why_flagged,
                "next_review_date_iso": c.next_review_date_iso,
                "assigned_reviewer_id": c.assigned_reviewer_id,
            }
            for c in rows
        ],
        "total": len(rows),
    }


@router.get("/clusters/{cluster_id}")
def get_cluster_detail(
    cluster_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    c = db.get(InfectionCluster, cluster_id)
    if c is None or not auth.can_access_hospital(c.hospital_id):
        raise CareIQError("NOT_FOUND", "Cluster investigation not found.", 404)
    ward = db.get(Ward, c.ward_id)
    members = db.query(ClusterMember).filter(ClusterMember.cluster_id == c.id).all()
    member_details = []
    for m in members:
        ev = db.get(InfectionEvent, m.infection_event_id)
        if not ev:
            continue
        pat = db.get(Patient, ev.patient_id)
        proc = db.get(ClinicalProcedure, m.procedure_id) if m.procedure_id else None
        member_details.append(
            {
                "event_id": ev.id,
                "patient_id": ev.patient_id,
                "patient_name": pat.full_name if pat else ev.patient_id,
                "patient_mrn": pat.mrn if pat else "",
                "category": ev.category,
                "severity": ev.severity,
                "summary": ev.summary,
                "occurred_at_utc": ev.occurred_at_utc,
                "procedure": {"id": proc.id, "name": proc.procedure_name, "category": proc.procedure_category, "performed_at_utc": proc.performed_at_utc} if proc else None,
            }
        )
    member_details.sort(key=lambda x: x["occurred_at_utc"])
    revs = db.query(ClusterReview).filter(ClusterReview.cluster_id == c.id).order_by(ClusterReview.created_at_utc.desc()).all()
    users = {u.id: u.display_name for u in db.query(User).all()}
    ai_summary = None
    if c.ai_summary_artifact_id:
        art = db.get(AIArtifact, c.ai_summary_artifact_id)
        if art:
            job = db.get(AIJob, art.ai_job_id)
            ai_summary = {"artifact_id": art.id, "mode": job.mode if job else "MANUAL_TEMPLATE", "summary": json.loads(art.output_json).get("summary")}

    return {
        "id": c.id,
        "hospital_id": c.hospital_id,
        "ward_id": c.ward_id,
        "ward_name": ward.name if ward else c.ward_id,
        "category": c.category,
        "window_start_utc": c.window_start_utc,
        "window_end_utc": c.window_end_utc,
        "distinct_patient_count": c.distinct_patient_count,
        "event_count": c.event_count,
        "rule_version": c.rule_version,
        "priority": c.priority,
        "status": c.status,
        "why_flagged": c.why_flagged,
        "common_details": json.loads(c.common_details_json or "{}"),
        "assigned_reviewer_id": c.assigned_reviewer_id,
        "assigned_reviewer_name": users.get(c.assigned_reviewer_id) if c.assigned_reviewer_id else None,
        "next_review_date_iso": c.next_review_date_iso,
        "ai_summary": ai_summary,
        "members": member_details,
        "reviews": [
            {
                "id": r.id,
                "decision": r.decision,
                "notes": r.notes,
                "actions": json.loads(r.actions_json or "[]"),
                "next_review_date_iso": r.next_review_date_iso,
                "assigned_reviewer_id": r.assigned_reviewer_id,
                "actor_name": users.get(r.actor_id, r.actor_id),
                "created_at_utc": r.created_at_utc,
            }
            for r in revs
        ],
    }


class ClusterReviewReq(BaseModel):
    decision: str = Field(pattern="^(MONITOR|INVESTIGATE_FURTHER|URGENT_REVIEW|RESOLVE)$")
    notes: str = Field(min_length=4, max_length=2000)
    actions: list[str] = Field(default_factory=list)
    next_review_date_iso: str | None = None
    assigned_reviewer_id: str | None = None


@router.post("/clusters/{cluster_id}/review")
def review_cluster(
    cluster_id: str,
    payload: ClusterReviewReq,
    auth: AuthenticatedUser = Depends(require_roles("infection_reviewer")),
    db: Session = Depends(get_db),
) -> dict:
    c = db.get(InfectionCluster, cluster_id)
    if c is None or not auth.can_access_hospital(c.hospital_id):
        raise CareIQError("NOT_FOUND", "Cluster not found or unauthorized.", 404)
    status_map = {
        "MONITOR": "MONITORING",
        "INVESTIGATE_FURTHER": "OPEN",
        "URGENT_REVIEW": "URGENT_REVIEW",
        "RESOLVE": "RESOLVED",
    }
    from app.models import UserRole

    if payload.assigned_reviewer_id:
        valid_assignee = (
            db.query(UserRole)
            .filter(UserRole.user_id == payload.assigned_reviewer_id, UserRole.hospital_id == c.hospital_id)
            .first()
        )
        if valid_assignee is None:
            raise CareIQError("VALIDATION_ERROR", "Assigned reviewer must belong to this hospital.", 422)
    now_iso = utc_iso()
    c.status = status_map[payload.decision]
    c.assigned_reviewer_id = payload.assigned_reviewer_id or auth.id
    if payload.next_review_date_iso:
        c.next_review_date_iso = payload.next_review_date_iso
    c.updated_at_utc = now_iso
    db.add(
        ClusterReview(
            cluster_id=c.id,
            decision=payload.decision,
            notes=payload.notes.strip(),
            actions_json=json.dumps([a.strip() for a in payload.actions if a.strip()]),
            next_review_date_iso=payload.next_review_date_iso,
            assigned_reviewer_id=c.assigned_reviewer_id,
            actor_id=auth.id,
            created_at_utc=now_iso,
        )
    )
    record_audit_event(
        db,
        entity_type="infection_cluster",
        entity_id=c.id,
        event_type=f"CLUSTER_{payload.decision}",
        actor_id=auth.id,
        actor_role="infection_reviewer",
        hospital_id=c.hospital_id,
        reason=payload.notes.strip(),
        diff={"new_status": c.status, "next_review_date": payload.next_review_date_iso},
    )
    db.commit()
    return get_cluster_detail(cluster_id, auth, db)

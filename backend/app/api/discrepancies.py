"""PS-003 Record Discrepancies, Side-by-Side Comparison, Review & Before You Act API."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import AIArtifact, AIJob, Discrepancy, DiscrepancyReview, Observation, Patient
from app.security.auth import AuthenticatedUser, can_view_patient, get_current_user, require_roles
from app.services.audit import record_audit_event
from app.services.discrepancies import compute_record_health, run_discrepancy_detection

router = APIRouter(prefix="/api/v1", tags=["discrepancies"])

_SEV_ORDER = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "MINOR": 3}


def _check_pat(db: Session, auth: AuthenticatedUser, patient_id: str) -> Patient:
    p = db.get(Patient, patient_id)
    if p is None:
        raise CareIQError("NOT_FOUND", "Patient not found.", 404)
    if not can_view_patient(db, auth, p.id, p.origin_hospital_id):
        raise CareIQError("FORBIDDEN", "Not authorized to access this patient's records.", 403)
    return p


def _serialize_disc(d: Discrepancy, db: Session, include_reviews: bool = False) -> dict:
    ai_exp = None
    if d.ai_explanation_artifact_id:
        art = db.get(AIArtifact, d.ai_explanation_artifact_id)
        if art:
            job = db.get(AIJob, art.ai_job_id)
            out = json.loads(art.output_json)
            ai_exp = {
                "artifact_id": art.id,
                "mode": job.mode if job else "MANUAL_TEMPLATE",
                "model_id": job.model_id if job else "",
                "summary": out.get("summary"),
                "review_status": art.review_status,
            }
    data = {
        "id": d.id,
        "patient_id": d.patient_id,
        "encounter_id": d.encounter_id,
        "discrepancy_type": d.discrepancy_type,
        "severity": d.severity,
        "concept_code": d.concept_code,
        "title": d.title,
        "explanation_deterministic": d.explanation_deterministic,
        "possible_explanation": d.possible_explanation,
        "ai_explanation": ai_exp,
        "source_a": json.loads(d.source_a_ref_json),
        "source_b": json.loads(d.source_b_ref_json) if d.source_b_ref_json else None,
        "newer_side": d.newer_side,
        "temporal_note": d.temporal_note,
        "detection_version": d.detection_version,
        "status": d.status,
        "blocks_before_you_act": d.blocks_before_you_act,
        "created_at_utc": d.created_at_utc,
        "updated_at_utc": d.updated_at_utc,
    }
    if include_reviews:
        revs = (
            db.query(DiscrepancyReview)
            .filter(DiscrepancyReview.discrepancy_id == d.id)
            .order_by(DiscrepancyReview.created_at_utc.desc())
            .all()
        )
        data["reviews"] = [
            {
                "id": r.id,
                "decision": r.decision,
                "reason": r.reason,
                "corrected_observation_id": r.corrected_observation_id,
                "actor_id": r.actor_id,
                "actor_role": r.actor_role,
                "created_at_utc": r.created_at_utc,
            }
            for r in revs
        ]
    return data


@router.get("/patients/{patient_id}/comparison")
def get_comparison_matrix(
    patient_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _check_pat(db, auth, patient_id)
    obs_all = (
        db.query(Observation)
        .filter(Observation.patient_id == patient_id, Observation.verification_status.notin_(["SUPERSEDED", "REJECTED"]))
        .order_by(Observation.observed_at_utc.desc())
        .all()
    )
    superseded_ids = {o.supersedes_obs_id for o in obs_all if o.supersedes_obs_id}
    obs = [o for o in obs_all if o.id not in superseded_ids]
    rows: dict[str, dict] = {}
    sources: set[str] = set()
    for o in obs:
        key = o.concept_code.lower()
        sources.add(o.source_label)
        bucket = rows.setdefault(
            key,
            {"concept_code": key, "concept_label": o.concept_label, "category": o.category, "by_source": {}, "has_conflict": False},
        )
        bucket["by_source"].setdefault(o.source_label, []).append(
            {
                "id": o.id,
                "value_text": o.value_text,
                "unit": o.unit,
                "laterality": o.laterality,
                "observed_at_utc": o.observed_at_utc,
                "verification_status": o.verification_status,
                "source_doc_id": o.source_doc_id,
                "source_page": o.source_page,
                "evidence_quote": o.evidence_quote,
            }
        )
    discs = db.query(Discrepancy).filter(Discrepancy.patient_id == patient_id, Discrepancy.status.in_(["OPEN", "IN_REVIEW", "REOPENED"])).all()
    flagged_concepts = {d.concept_code.lower() for d in discs}
    for key, b in rows.items():
        if key in flagged_concepts or any(fc.startswith(key) for fc in flagged_concepts):
            b["has_conflict"] = True
    return {
        "patient_id": patient_id,
        "sources": sorted(sources),
        "rows": sorted(rows.values(), key=lambda r: (not r["has_conflict"], r["concept_label"])),
        "record_health": compute_record_health(db, patient_id),
    }


@router.post("/patients/{patient_id}/discrepancies/run")
def run_discrepancies(
    patient_id: str,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician", "receiving_clinician", "discharge_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    _check_pat(db, auth, patient_id)
    discs = run_discrepancy_detection(db, patient_id)
    discs.sort(key=lambda d: (_SEV_ORDER.get(d.severity, 9), d.created_at_utc))
    record_audit_event(
        db,
        entity_type="patient",
        entity_id=patient_id,
        event_type="DISCREPANCY_SCAN_RUN",
        actor_id=auth.id,
        actor_role=auth.primary_role,
        hospital_id=auth.primary_hospital_id,
        diff={"total_discrepancies": len(discs)},
    )
    db.commit()
    return {
        "patient_id": patient_id,
        "items": [_serialize_disc(d, db, include_reviews=True) for d in discs],
        "record_health": compute_record_health(db, patient_id),
        "total": len(discs),
    }


@router.get("/patients/{patient_id}/discrepancies")
def list_patient_discrepancies(
    patient_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _check_pat(db, auth, patient_id)
    discs = db.query(Discrepancy).filter(Discrepancy.patient_id == patient_id).all()
    discs.sort(key=lambda d: (d.status in {"CONFIRMED", "CORRECTED", "DISMISSED"}, _SEV_ORDER.get(d.severity, 9)))
    return {
        "items": [_serialize_disc(d, db, include_reviews=True) for d in discs],
        "record_health": compute_record_health(db, patient_id),
        "total": len(discs),
    }


@router.get("/discrepancies/{discrepancy_id}")
def get_discrepancy(
    discrepancy_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    d = db.get(Discrepancy, discrepancy_id)
    if d is None:
        raise CareIQError("NOT_FOUND", "Discrepancy not found.", 404)
    _check_pat(db, auth, d.patient_id)
    return _serialize_disc(d, db, include_reviews=True)


class ReviewDiscrepancyRequest(BaseModel):
    decision: str = Field(pattern="^(START_REVIEW|CONFIRM_REPORT|CORRECT|DISMISS)$")
    reason: str = Field(min_length=5, max_length=1000)
    corrected_value_text: str | None = None
    corrected_value_numeric: float | None = None
    corrected_unit: str | None = None
    corrected_laterality: str | None = Field(default=None, pattern="^(LEFT|RIGHT|BILATERAL)$")


@router.post("/discrepancies/{discrepancy_id}/review")
def review_discrepancy(
    discrepancy_id: str,
    payload: ReviewDiscrepancyRequest,
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician", "receiving_clinician", "discharge_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    d = db.get(Discrepancy, discrepancy_id)
    if d is None:
        raise CareIQError("NOT_FOUND", "Discrepancy not found.", 404)
    _check_pat(db, auth, d.patient_id)

    if d.status in {"CONFIRMED", "CORRECTED", "DISMISSED"} and payload.decision in {"START_REVIEW", "CONFIRM_REPORT", "CORRECT", "DISMISS"}:
        raise CareIQError("INVALID_STATE", f"Discrepancy is already finalized as '{d.status}'.", 409)
    now_iso = utc_iso()
    corrected_obs_id = None
    if payload.decision == "START_REVIEW":
        d.status = "IN_REVIEW"
    elif payload.decision == "CONFIRM_REPORT":
        d.status = "CONFIRMED"
        d.blocks_before_you_act = False
    elif payload.decision == "DISMISS":
        d.status = "DISMISSED"
        d.blocks_before_you_act = False
    elif payload.decision == "CORRECT":
        if not payload.corrected_value_text or not payload.corrected_value_text.strip():
            raise CareIQError("VALIDATION_ERROR", "corrected_value_text is required when correcting a discrepancy.", 422)
        src_a = json.loads(d.source_a_ref_json)
        orig_obs = db.get(Observation, src_a.get("observation_id"))
        new_obs = Observation(
            patient_id=d.patient_id,
            encounter_id=d.encounter_id,
            category=orig_obs.category if orig_obs else "LAB",
            concept_code=orig_obs.concept_code if orig_obs else d.concept_code,
            concept_label=orig_obs.concept_label if orig_obs else d.concept_code,
            value_text=payload.corrected_value_text.strip(),
            value_numeric=payload.corrected_value_numeric,
            unit=payload.corrected_unit or (orig_obs.unit if orig_obs else None),
            normalized_value=payload.corrected_value_numeric,
            normalized_unit=payload.corrected_unit or (orig_obs.unit if orig_obs else None),
            laterality=payload.corrected_laterality,
            negated=False,
            observed_at_utc=now_iso,
            source_type="CLINICIAN_CORRECTION",
            source_label=f"Clinician Correction ({auth.user.display_name})",
            verification_status="VERIFIED",
            supersedes_obs_id=orig_obs.id if orig_obs else None,
            created_by_id=auth.id,
            created_at_utc=now_iso,
        )
        db.add(new_obs)
        db.flush()
        corrected_obs_id = new_obs.id
        # Keep superseded original explicitly marked as SUPERSEDED without overwriting its raw text
        if orig_obs is not None and d.discrepancy_type != "ALLERGY_CONCERN":
            orig_obs.verification_status = "SUPERSEDED"
        # Original raw value/document stays UNMODIFIED (audit history preserved!)
        d.status = "CORRECTED"
        d.blocks_before_you_act = False

    d.updated_at_utc = now_iso
    db.add(
        DiscrepancyReview(
            discrepancy_id=d.id,
            decision=payload.decision,
            reason=payload.reason.strip(),
            corrected_observation_id=corrected_obs_id,
            actor_id=auth.id,
            actor_role=auth.primary_role,
            created_at_utc=now_iso,
        )
    )
    record_audit_event(
        db,
        entity_type="discrepancy",
        entity_id=d.id,
        event_type=f"DISCREPANCY_{payload.decision}",
        actor_id=auth.id,
        actor_role=auth.primary_role,
        hospital_id=auth.primary_hospital_id,
        reason=payload.reason.strip(),
        diff={"corrected_observation_id": corrected_obs_id},
    )
    db.commit()
    return {
        "discrepancy": _serialize_disc(d, db, include_reviews=True),
        "record_health": compute_record_health(db, d.patient_id),
    }


@router.get("/patients/{patient_id}/record-health")
def get_record_health(
    patient_id: str,
    lang: str = Query(default="en", pattern="^(en|te)$"),
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _check_pat(db, auth, patient_id)
    return compute_record_health(db, patient_id, lang=lang)


@router.post("/patients/{patient_id}/before-you-act")
def check_before_you_act(
    patient_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _check_pat(db, auth, patient_id)
    health = compute_record_health(db, patient_id)
    return {
        "patient_id": patient_id,
        "blocked": health["before_you_act_blocked"],
        "blocking_discrepancies": health["blocking_discrepancies"],
        "message": (
            f"CAREIQ CHECK: {len(health['blocking_discrepancies'])} important record difference(s) need clinician review before proceeding."
            if health["before_you_act_blocked"]
            else "No blocking unresolved discrepancy flags detected."
        ),
        "disclaimer": "Demo safety check using illustrative rules and limited synthetic allergy dictionary.",
    }

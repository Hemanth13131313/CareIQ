"""PS-002 Bed Intelligence API — live inventory, atomic reserve/release, move, cleaning, forecasts, recommendations."""

from __future__ import annotations

import json
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import begin_immediate, get_db, utc_iso, utc_now
from app.core.errors import CareIQError
from app.models import (
    Bed,
    BedEvent,
    BedReservation,
    CapacityHistory,
    DemandInput,
    Encounter,
    ForecastRun,
    Hospital,
    ReservationRecommendation,
    Ward,
)
from app.security.auth import AuthenticatedUser, get_current_user, require_roles
from app.services.audit import record_audit_event
from app.services.beds import (
    expire_stale_reservations,
    get_bed_policy,
    get_live_bed_counts,
    release_reservation_in_tx,
    reserve_bed_in_tx,
    run_hospital_forecast,
)

router = APIRouter(prefix="/api/v1/beds", tags=["beds"])


def _resolve_hosp(auth: AuthenticatedUser, hospital_id: str | None) -> str:
    target = hospital_id or auth.primary_hospital_id
    if not auth.can_access_hospital(target):
        raise CareIQError("FORBIDDEN", "Not authorized for requested hospital bed inventory.", 403)
    return target


@router.get("")
def list_beds(
    hospital_id: str | None = None,
    ward_id: str | None = None,
    bed_type: str | None = None,
    status: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    wards = {w.id: w for w in db.query(Ward).filter(Ward.hospital_id == hid).all()}
    q = db.query(Bed).filter(Bed.hospital_id == hid)
    if ward_id:
        q = q.filter(Bed.ward_id == ward_id)
    if bed_type:
        q = q.filter(Bed.bed_type == bed_type)
    if status:
        q = q.filter(Bed.status == status)
    beds = q.order_by(Bed.bed_type.asc(), Bed.bed_code.asc()).all()
    return {
        "hospital_id": hid,
        "items": [
            {
                "id": b.id,
                "bed_code": b.bed_code,
                "ward_id": b.ward_id,
                "ward_name": wards[b.ward_id].name if b.ward_id in wards else b.ward_id,
                "bed_type": b.bed_type,
                "status": b.status,
                "current_encounter_id": b.current_encounter_id,
                "active_reservation_id": b.active_reservation_id,
                "cleaning_started_at_utc": b.cleaning_started_at_utc,
                "expected_ready_at_utc": b.expected_ready_at_utc,
                "is_protected_emergency": b.is_protected_emergency,
                "is_protected_isolation": b.is_protected_isolation,
                "version": b.version,
                "updated_at_utc": b.updated_at_utc,
            }
            for b in beds
        ],
        "total": len(beds),
    }


@router.get("/summary")
def bed_summary(
    hospital_id: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    hosp = db.get(Hospital, hid)
    by_type = get_live_bed_counts(db, hid)
    totals = {"total": 0, "AVAILABLE": 0, "OCCUPIED": 0, "CLEANING": 0, "RESERVED": 0, "MAINTENANCE": 0, "protected_available": 0}
    for bucket in by_type.values():
        for k in totals:
            totals[k] += bucket.get(k, 0)

    wards = db.query(Ward).filter(Ward.hospital_id == hid).all()
    by_ward = []
    for w in wards:
        wbeds = db.query(Bed).filter(Bed.ward_id == w.id).all()
        wc = {"total": len(wbeds), "AVAILABLE": 0, "OCCUPIED": 0, "CLEANING": 0, "RESERVED": 0, "MAINTENANCE": 0}
        for b in wbeds:
            wc[b.status] += 1
        by_ward.append({"ward_id": w.id, "ward_code": w.code, "ward_name": w.name, "bed_type": w.bed_type, **wc})

    return {
        "hospital_id": hid,
        "hospital_name": hosp.name if hosp else hid,
        "last_updated_utc": hosp.last_updated_utc if hosp else utc_iso(),
        "totals": totals,
        "by_type": by_type,
        "by_ward": by_ward,
        "source_note": "Live authoritative SQLite counts (simulated demo hospital — not a real hospital feed).",
    }


class ManualReserveRequest(BaseModel):
    hospital_id: str | None = None
    bed_type: str = Field(pattern="^(GENERAL|ICU|PEDIATRIC|MATERNITY|ISOLATION|EMERGENCY)$")
    bed_id: str | None = None
    reservation_type: str = Field(default="PLANNED_ADMISSION", pattern="^(PLANNED_ADMISSION|EMERGENCY_HOLD|ISOLATION_HOLD)$")
    override_protected: bool = False
    reason: str = Field(min_length=3, max_length=300)
    ttl_minutes: int | None = Field(default=None, ge=5, le=1440)


@router.post("/reserve", status_code=201)
def reserve_bed_manual(
    payload: ManualReserveRequest,
    auth: AuthenticatedUser = Depends(require_roles("bed_manager")),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, payload.hospital_id)
    with begin_immediate(db):
        bed, res = reserve_bed_in_tx(
            db,
            hospital_id=hid,
            bed_type=payload.bed_type,
            actor_id=auth.id,
            reservation_type=payload.reservation_type,
            bed_id=payload.bed_id,
            override_protected=payload.override_protected,
            reason=payload.reason.strip(),
            ttl_minutes=payload.ttl_minutes,
        )
        record_audit_event(
            db,
            entity_type="bed_reservation",
            entity_id=res.id,
            event_type="BED_RESERVED",
            actor_id=auth.id,
            actor_role="bed_manager",
            hospital_id=hid,
            reason=payload.reason.strip(),
            diff={"bed_code": bed.bed_code, "type": payload.reservation_type, "override_protected": payload.override_protected},
        )
    return {
        "reservation_id": res.id,
        "bed_id": bed.id,
        "bed_code": bed.bed_code,
        "status": res.status,
        "expires_at_utc": res.expires_at_utc,
    }


@router.post("/reservations/{reservation_id}/release")
def release_reservation(
    reservation_id: str,
    reason: str = Query(default="Released by bed manager", min_length=2),
    auth: AuthenticatedUser = Depends(require_roles("bed_manager", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    with begin_immediate(db):
        res = db.get(BedReservation, reservation_id)
        if res is None:
            raise CareIQError("NOT_FOUND", "Reservation not found.", 404)
        if not auth.can_access_hospital(res.hospital_id):
            raise CareIQError("FORBIDDEN", "Not authorized for this hospital.", 403)
        release_reservation_in_tx(db, res, actor_id=auth.id, reason=reason)
        if res.referral_id:
            from app.models import Referral, ReferralEvent

            ref = db.get(Referral, res.referral_id)
            if ref and ref.active_reservation_id == res.id:
                ref.active_reservation_id = None
                ref.version += 1
                ref.updated_at_utc = utc_iso()
                db.add(ReferralEvent(referral_id=ref.id, from_state=ref.state, to_state=ref.state, actor_id=auth.id, actor_role=auth.primary_role, hospital_id=res.hospital_id, reason=f"Linked bed reservation manually released: {reason}", created_at_utc=utc_iso()))
        record_audit_event(
            db,
            entity_type="bed_reservation",
            entity_id=res.id,
            event_type="RESERVATION_RELEASED",
            actor_id=auth.id,
            actor_role=auth.primary_role,
            hospital_id=res.hospital_id,
            reason=reason,
        )
    return {"reservation_id": res.id, "status": res.status}


@router.post("/expire-stale")
def expire_stale(
    hospital_id: str | None = None,
    auth: AuthenticatedUser = Depends(require_roles("bed_manager", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    with begin_immediate(db):
        count = expire_stale_reservations(db, hospital_id=hid, actor_id=auth.id)
    return {"expired_count": count, "hospital_id": hid}


@router.post("/{bed_id}/mark-cleaned")
def mark_bed_cleaned(
    bed_id: str,
    auth: AuthenticatedUser = Depends(require_roles("bed_manager")),
    db: Session = Depends(get_db),
) -> dict:
    with begin_immediate(db):
        bed = db.get(Bed, bed_id)
        if bed is None:
            raise CareIQError("NOT_FOUND", "Bed not found.", 404)
        if not auth.can_access_hospital(bed.hospital_id):
            raise CareIQError("FORBIDDEN", "Not authorized for this bed.", 403)
        if bed.status != "CLEANING":
            raise CareIQError("INVALID_STATE", f"Bed {bed.bed_code} is '{bed.status}', not 'CLEANING'.", 409)
        now_iso = utc_iso()
        bed.status = "AVAILABLE"
        bed.cleaning_started_at_utc = None
        bed.expected_ready_at_utc = None
        bed.version += 1
        bed.updated_at_utc = now_iso
        hosp = db.get(Hospital, bed.hospital_id)
        if hosp:
            hosp.last_updated_utc = now_iso
        db.add(BedEvent(bed_id=bed.id, hospital_id=bed.hospital_id, from_status="CLEANING", to_status="AVAILABLE", actor_id=auth.id, reason="Cleaning completed; bed ready", created_at_utc=now_iso))
        record_audit_event(db, entity_type="bed", entity_id=bed.id, event_type="BED_CLEANED_READY", actor_id=auth.id, actor_role="bed_manager", hospital_id=bed.hospital_id)
    return {"id": bed.id, "bed_code": bed.bed_code, "status": bed.status, "version": bed.version}


class MaintenanceRequest(BaseModel):
    enable: bool
    reason: str = Field(min_length=3, max_length=300)


@router.post("/{bed_id}/set-maintenance")
def set_bed_maintenance(
    bed_id: str,
    payload: MaintenanceRequest,
    auth: AuthenticatedUser = Depends(require_roles("bed_manager")),
    db: Session = Depends(get_db),
) -> dict:
    with begin_immediate(db):
        bed = db.get(Bed, bed_id)
        if bed is None:
            raise CareIQError("NOT_FOUND", "Bed not found.", 404)
        if not auth.can_access_hospital(bed.hospital_id):
            raise CareIQError("FORBIDDEN", "Not authorized.", 403)
        prev = bed.status
        if payload.enable:
            if bed.status != "AVAILABLE":
                raise CareIQError("INVALID_STATE", f"Only AVAILABLE beds can enter maintenance (current: {bed.status}).", 409)
            bed.status = "MAINTENANCE"
        else:
            if bed.status != "MAINTENANCE":
                raise CareIQError("INVALID_STATE", "Bed is not currently in maintenance.", 409)
            bed.status = "AVAILABLE"
        now_iso = utc_iso()
        bed.version += 1
        bed.updated_at_utc = now_iso
        db.add(BedEvent(bed_id=bed.id, hospital_id=bed.hospital_id, from_status=prev, to_status=bed.status, actor_id=auth.id, reason=payload.reason.strip(), created_at_utc=now_iso))
    return {"id": bed.id, "bed_code": bed.bed_code, "status": bed.status}


class MoveBedRequest(BaseModel):
    from_bed_id: str
    to_bed_id: str
    reason: str = Field(min_length=3, max_length=300)
    override_protected: bool = False


@router.post("/move")
def move_patient_bed(
    payload: MoveBedRequest,
    auth: AuthenticatedUser = Depends(require_roles("bed_manager", "receiving_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    if payload.from_bed_id == payload.to_bed_id:
        raise CareIQError("VALIDATION_ERROR", "Source and destination beds must differ.", 422)
    with begin_immediate(db):
        src = db.get(Bed, payload.from_bed_id)
        dst = db.get(Bed, payload.to_bed_id)
        if src is None or dst is None:
            raise CareIQError("NOT_FOUND", "Source or destination bed not found.", 404)
        if src.hospital_id != dst.hospital_id or not auth.can_access_hospital(src.hospital_id):
            raise CareIQError("FORBIDDEN", "Beds must belong to your authorized hospital.", 403)
        if src.status != "OCCUPIED" or not src.current_encounter_id:
            raise CareIQError("INVALID_STATE", "Source bed must be OCCUPIED to move a patient.", 409)
        if dst.status != "AVAILABLE":
            raise CareIQError("BED_UNAVAILABLE", f"Destination bed {dst.bed_code} is {dst.status}, not AVAILABLE.", 409)
        if (dst.is_protected_emergency or dst.is_protected_isolation) and not payload.override_protected:
            raise CareIQError(
                "PROTECTED_CAPACITY_WARNING",
                f"Destination bed {dst.bed_code} is protected for emergency/isolation use. Pass override_protected=true with reason if clinically intended.",
                409,
            )

        policy = get_bed_policy(db)
        clean_mins = int(policy.get("cleaning_minutes_default", 45))
        now = utc_now()
        now_iso = utc_iso(now)
        enc_id = src.current_encounter_id

        src.status = "CLEANING"
        src.current_encounter_id = None
        src.cleaning_started_at_utc = now_iso
        src.expected_ready_at_utc = utc_iso(now + timedelta(minutes=clean_mins))
        src.version += 1
        src.updated_at_utc = now_iso
        db.flush()

        dst.status = "OCCUPIED"
        dst.current_encounter_id = enc_id
        dst.version += 1
        dst.updated_at_utc = now_iso

        enc = db.get(Encounter, enc_id)
        if enc:
            enc.ward_id = dst.ward_id
            enc.bed_id = dst.id

        db.add(BedEvent(bed_id=src.id, hospital_id=src.hospital_id, from_status="OCCUPIED", to_status="CLEANING", encounter_id=enc_id, actor_id=auth.id, reason=f"Moved to {dst.bed_code}: {payload.reason}", created_at_utc=now_iso))
        db.add(BedEvent(bed_id=dst.id, hospital_id=dst.hospital_id, from_status="AVAILABLE", to_status="OCCUPIED", encounter_id=enc_id, actor_id=auth.id, reason=f"Moved from {src.bed_code}: {payload.reason}", created_at_utc=now_iso))
        record_audit_event(db, entity_type="bed_move", entity_id=enc_id, event_type="PATIENT_BED_MOVED", actor_id=auth.id, actor_role=auth.primary_role, hospital_id=src.hospital_id, reason=payload.reason, diff={"from": src.bed_code, "to": dst.bed_code})
    return {"moved_encounter_id": enc_id, "from_bed": src.bed_code, "from_status": "CLEANING", "expected_ready_at_utc": src.expected_ready_at_utc, "to_bed": dst.bed_code, "to_status": "OCCUPIED"}


class DemandInputRequest(BaseModel):
    hospital_id: str | None = None
    bed_type: str = Field(pattern="^(GENERAL|ICU|PEDIATRIC|MATERNITY|ISOLATION|EMERGENCY)$")
    target_date_iso: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    expected_discharges: int = Field(ge=0, le=500)
    planned_admissions: int = Field(ge=0, le=500)
    expected_emergencies: int = Field(ge=0, le=500)
    expected_isolation: int = Field(ge=0, le=500)
    notes: str | None = Field(default=None, max_length=300)


@router.post("/demand-inputs")
def upsert_demand_input(
    payload: DemandInputRequest,
    auth: AuthenticatedUser = Depends(require_roles("bed_manager")),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, payload.hospital_id)
    row = (
        db.query(DemandInput)
        .filter(
            DemandInput.hospital_id == hid,
            DemandInput.bed_type == payload.bed_type,
            DemandInput.target_date_iso == payload.target_date_iso,
        )
        .first()
    )
    now_iso = utc_iso()
    if row is None:
        row = DemandInput(
            hospital_id=hid,
            bed_type=payload.bed_type,
            target_date_iso=payload.target_date_iso,
            expected_discharges=payload.expected_discharges,
            planned_admissions=payload.planned_admissions,
            expected_emergencies=payload.expected_emergencies,
            expected_isolation=payload.expected_isolation,
            notes=payload.notes,
            entered_by_id=auth.id,
            updated_at_utc=now_iso,
        )
        db.add(row)
    else:
        row.expected_discharges = payload.expected_discharges
        row.planned_admissions = payload.planned_admissions
        row.expected_emergencies = payload.expected_emergencies
        row.expected_isolation = payload.expected_isolation
        row.notes = payload.notes
        row.entered_by_id = auth.id
        row.updated_at_utc = now_iso
    db.commit()
    return {
        "id": row.id,
        "hospital_id": row.hospital_id,
        "bed_type": row.bed_type,
        "target_date_iso": row.target_date_iso,
        "expected_discharges": row.expected_discharges,
        "planned_admissions": row.planned_admissions,
        "expected_emergencies": row.expected_emergencies,
        "expected_isolation": row.expected_isolation,
        "notes": row.notes,
    }


@router.get("/demand-inputs")
def list_demand_inputs(
    hospital_id: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    rows = db.query(DemandInput).filter(DemandInput.hospital_id == hid).order_by(DemandInput.target_date_iso.asc(), DemandInput.bed_type.asc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "bed_type": r.bed_type,
                "target_date_iso": r.target_date_iso,
                "expected_discharges": r.expected_discharges,
                "planned_admissions": r.planned_admissions,
                "expected_emergencies": r.expected_emergencies,
                "expected_isolation": r.expected_isolation,
                "notes": r.notes,
                "updated_at_utc": r.updated_at_utc,
            }
            for r in rows
        ],
        "total": len(rows),
    }


class RunForecastRequest(BaseModel):
    hospital_id: str | None = None
    horizon_days: int = Field(default=7, ge=1, le=7)


@router.post("/forecasts/run", status_code=201)
def run_forecast(
    payload: RunForecastRequest,
    auth: AuthenticatedUser = Depends(require_roles("bed_manager", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, payload.hospital_id)
    run = run_hospital_forecast(db, hospital_id=hid, horizon_days=payload.horizon_days, actor_id=auth.id)
    return _serialize_forecast(run, db)


def _serialize_forecast(run: ForecastRun, db: Session) -> dict:
    recs = (
        db.query(ReservationRecommendation)
        .filter(ReservationRecommendation.forecast_run_id == run.id)
        .order_by(ReservationRecommendation.target_date_iso.asc(), ReservationRecommendation.bed_type.asc())
        .all()
    )
    return {
        "id": run.id,
        "hospital_id": run.hospital_id,
        "run_date_iso": run.run_date_iso,
        "horizon_days": run.horizon_days,
        "method_version": run.method_version,
        "results": json.loads(run.results_json),
        "assumptions": json.loads(run.assumptions_json),
        "created_at_utc": run.created_at_utc,
        "recommendations": [
            {
                "id": r.id,
                "bed_type": r.bed_type,
                "target_date_iso": r.target_date_iso,
                "recommended_hold_count": r.recommended_hold_count,
                "rationale": r.rationale,
                "actions": json.loads(r.actions_json or "[]"),
                "review_status": r.review_status,
                "override_count": r.override_count,
                "review_reason": r.review_reason,
                "reviewed_at_utc": r.reviewed_at_utc,
            }
            for r in recs
        ],
    }


@router.get("/forecasts")
def list_forecasts(
    hospital_id: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    runs = db.query(ForecastRun).filter(ForecastRun.hospital_id == hid).order_by(ForecastRun.created_at_utc.desc()).limit(5).all()
    return {"items": [_serialize_forecast(r, db) for r in runs], "total": len(runs)}


class ReviewRecRequest(BaseModel):
    decision: str = Field(pattern="^(ACCEPTED|OVERRIDDEN)$")
    override_count: int | None = Field(default=None, ge=0, le=500)
    review_reason: str = Field(min_length=3, max_length=400)


@router.post("/recommendations/{rec_id}/review")
def review_recommendation(
    rec_id: str,
    payload: ReviewRecRequest,
    auth: AuthenticatedUser = Depends(require_roles("bed_manager")),
    db: Session = Depends(get_db),
) -> dict:
    rec = db.get(ReservationRecommendation, rec_id)
    if rec is None:
        raise CareIQError("NOT_FOUND", "Recommendation not found.", 404)
    if not auth.can_access_hospital(rec.hospital_id):
        raise CareIQError("FORBIDDEN", "Not authorized.", 403)
    rec.review_status = payload.decision
    rec.override_count = payload.override_count if payload.decision == "OVERRIDDEN" else rec.recommended_hold_count
    rec.review_reason = payload.review_reason.strip()
    rec.reviewed_by_id = auth.id
    rec.reviewed_at_utc = utc_iso()
    record_audit_event(db, entity_type="reservation_recommendation", entity_id=rec.id, event_type=f"REC_{payload.decision}", actor_id=auth.id, actor_role="bed_manager", hospital_id=rec.hospital_id, reason=payload.review_reason.strip())
    db.commit()
    return {"id": rec.id, "review_status": rec.review_status, "override_count": rec.override_count}


@router.get("/history")
def bed_capacity_history(
    hospital_id: str | None = None,
    bed_type: str | None = None,
    days: int = Query(default=14, ge=1, le=90),
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hid = _resolve_hosp(auth, hospital_id)
    q = db.query(CapacityHistory).filter(CapacityHistory.hospital_id == hid)
    if bed_type:
        q = q.filter(CapacityHistory.bed_type == bed_type)
    rows = q.order_by(CapacityHistory.snapshot_date_iso.asc()).all()
    return {
        "hospital_id": hid,
        "items": [
            {
                "snapshot_date_iso": r.snapshot_date_iso,
                "bed_type": r.bed_type,
                "total_beds": r.total_beds,
                "occupied": r.occupied,
                "available": r.available,
                "reserved": r.reserved,
                "cleaning": r.cleaning,
            }
            for r in rows[-days * 6 :]
        ],
    }

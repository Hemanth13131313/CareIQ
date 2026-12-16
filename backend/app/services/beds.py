"""PS-002 Bed Allocation Intelligence — atomic reservations, lifecycle, and reproducible forecasts."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import utc_iso, utc_now
from app.core.errors import CareIQError
from app.models import (
    Bed,
    BedEvent,
    BedReservation,
    DemandInput,
    ForecastRun,
    Hospital,
    ReservationRecommendation,
    SystemSetting,
    Ward,
)
from app.services.audit import record_audit_event
from app.services.ml_registry import predict_bed_occupancy

BED_TYPES = ("GENERAL", "ICU", "PEDIATRIC", "MATERNITY", "ISOLATION", "EMERGENCY")


def get_bed_policy(db: Session) -> dict:
    row = db.get(SystemSetting, "bed_policy")
    if row is None:
        return {
            "cleaning_minutes_default": 45,
            "reservation_ttl_minutes": 180,
            "availability_stale_minutes": 120,
            "shortage_buffer_ratio": 0.9,
            "watch_utilization_ratio": 0.8,
        }
    return json.loads(row.value_json)


def expire_stale_reservations(db: Session, *, hospital_id: str | None = None, actor_id: str = "system") -> int:
    """Release expired ACTIVE reservations and restore exact held beds to AVAILABLE."""
    now_iso = utc_iso()
    q = db.query(BedReservation).filter(
        BedReservation.status == "ACTIVE",
        BedReservation.expires_at_utc <= now_iso,
    )
    if hospital_id:
        q = q.filter(BedReservation.hospital_id == hospital_id)
    expired_list = q.all()
    count = 0
    for res in expired_list:
        res.status = "EXPIRED"
        res.closed_at_utc = now_iso
        bed = db.get(Bed, res.bed_id)
        if bed and bed.status == "RESERVED" and bed.active_reservation_id == res.id:
            bed.status = "AVAILABLE"
            bed.active_reservation_id = None
            bed.version += 1
            bed.updated_at_utc = now_iso
            db.add(
                BedEvent(
                    bed_id=bed.id,
                    hospital_id=bed.hospital_id,
                    from_status="RESERVED",
                    to_status="AVAILABLE",
                    referral_id=res.referral_id,
                    actor_id=actor_id,
                    reason="Reservation expired automatically",
                    created_at_utc=now_iso,
                )
            )
            count += 1
    return count


def get_live_bed_counts(db: Session, hospital_id: str) -> dict[str, dict[str, int]]:
    """Authoritative live DB counts grouped by bed_type (never cached/estimated)."""
    counts: dict[str, dict[str, int]] = {
        bt: {"total": 0, "AVAILABLE": 0, "OCCUPIED": 0, "CLEANING": 0, "RESERVED": 0, "MAINTENANCE": 0, "protected_available": 0}
        for bt in BED_TYPES
    }
    rows = db.query(Bed).filter(Bed.hospital_id == hospital_id).all()
    for b in rows:
        bucket = counts.setdefault(
            b.bed_type,
            {"total": 0, "AVAILABLE": 0, "OCCUPIED": 0, "CLEANING": 0, "RESERVED": 0, "MAINTENANCE": 0, "protected_available": 0},
        )
        bucket["total"] += 1
        bucket[b.status] = bucket.get(b.status, 0) + 1
        if b.status == "AVAILABLE" and (b.is_protected_emergency or b.is_protected_isolation):
            bucket["protected_available"] += 1
    return counts


def reserve_bed_in_tx(
    db: Session,
    *,
    hospital_id: str,
    bed_type: str,
    actor_id: str,
    reservation_type: str = "REFERRAL",
    referral_id: str | None = None,
    encounter_id: str | None = None,
    bed_id: str | None = None,
    override_protected: bool = False,
    reason: str = "Atomic bed reservation",
    ttl_minutes: int | None = None,
) -> tuple[Bed, BedReservation]:
    """Reserve a single eligible AVAILABLE bed inside the caller's BEGIN IMMEDIATE transaction.

    Uses conditional UPDATE verifying rowcount == 1 plus DB partial unique index to guarantee zero double-booking.
    """
    policy = get_bed_policy(db)
    ttl = ttl_minutes if ttl_minutes is not None else int(policy.get("reservation_ttl_minutes", 180))
    now = utc_now()
    now_iso = utc_iso(now)
    expires_iso = utc_iso(now + timedelta(minutes=ttl))

    if bed_id is not None:
        candidate = db.get(Bed, bed_id)
        if candidate is None or candidate.hospital_id != hospital_id:
            raise CareIQError("NOT_FOUND", "Requested bed not found at this hospital.", 404)
        if candidate.bed_type != bed_type:
            raise CareIQError(
                "BED_TYPE_MISMATCH",
                f"Bed {candidate.bed_code} is type '{candidate.bed_type}', expected '{bed_type}'.",
                422,
            )
        if candidate.status != "AVAILABLE":
            raise CareIQError("BED_UNAVAILABLE", f"Bed {candidate.bed_code} is currently {candidate.status} and cannot be reserved.", 409)
        if not override_protected:
            if candidate.is_protected_emergency and reservation_type not in {"EMERGENCY_HOLD"}:
                raise CareIQError(
                    "PROTECTED_CAPACITY_WARNING",
                    f"Bed {candidate.bed_code} is protected for emergency use. Explicit override with reason is required.",
                    409,
                )
            if candidate.is_protected_isolation and reservation_type not in {"ISOLATION_HOLD"}:
                raise CareIQError(
                    "PROTECTED_CAPACITY_WARNING",
                    f"Bed {candidate.bed_code} is protected for isolation use. Explicit override with reason is required.",
                    409,
                )
        candidates = [candidate]
    else:
        q = db.query(Bed).filter(
            Bed.hospital_id == hospital_id,
            Bed.bed_type == bed_type,
            Bed.status == "AVAILABLE",
        )
        # Do not silently consume protected emergency/isolation beds unless matching hold or explicit override
        if not override_protected:
            if reservation_type != "EMERGENCY_HOLD":
                q = q.filter(Bed.is_protected_emergency.is_(False))
            if reservation_type != "ISOLATION_HOLD":
                q = q.filter(Bed.is_protected_isolation.is_(False))
        candidates = q.order_by(Bed.is_protected_emergency.asc(), Bed.is_protected_isolation.asc(), Bed.bed_code.asc()).all()

    if not candidates:
        raise CareIQError(
            "NO_ELIGIBLE_BED",
            f"No eligible AVAILABLE {bed_type} bed at this hospital right now (CLEANING/RESERVED/OCCUPIED excluded).",
            409,
        )

    for cand in candidates:
        # Conditional atomic UPDATE verifying exact expected status & version
        stmt = (
            update(Bed)
            .where(
                Bed.id == cand.id,
                Bed.status == "AVAILABLE",
                Bed.version == cand.version,
            )
            .values(
                status="RESERVED",
                version=cand.version + 1,
                updated_at_utc=now_iso,
            )
        )
        result = db.execute(stmt)
        if result.rowcount != 1:
            continue

        res = BedReservation(
            bed_id=cand.id,
            hospital_id=hospital_id,
            referral_id=referral_id,
            encounter_id=encounter_id,
            reservation_type=reservation_type,
            status="ACTIVE",
            reason=reason,
            expires_at_utc=expires_iso,
            created_by_id=actor_id,
            created_at_utc=now_iso,
        )
        db.add(res)
        db.flush()

        db.execute(update(Bed).where(Bed.id == cand.id).values(active_reservation_id=res.id))
        hosp = db.get(Hospital, hospital_id)
        if hosp:
            hosp.last_updated_utc = now_iso
        db.add(
            BedEvent(
                bed_id=cand.id,
                hospital_id=hospital_id,
                from_status="AVAILABLE",
                to_status="RESERVED",
                referral_id=referral_id,
                encounter_id=encounter_id,
                actor_id=actor_id,
                reason=reason,
                created_at_utc=now_iso,
            )
        )
        db.expire(cand)
        return db.get(Bed, cand.id), res  # type: ignore[return-value]

    raise CareIQError("NO_ELIGIBLE_BED", f"Concurrent update consumed the last available {bed_type} bed. Please choose an alternate hospital.", 409)


def release_reservation_in_tx(
    db: Session,
    reservation: BedReservation,
    *,
    actor_id: str,
    reason: str = "Reservation released",
) -> None:
    if reservation.status != "ACTIVE":
        return
    now_iso = utc_iso()
    reservation.status = "RELEASED"
    reservation.closed_at_utc = now_iso
    bed = db.get(Bed, reservation.bed_id)
    if bed and bed.status == "RESERVED" and bed.active_reservation_id == reservation.id:
        bed.status = "AVAILABLE"
        bed.active_reservation_id = None
        bed.version += 1
        bed.updated_at_utc = now_iso
        hosp = db.get(Hospital, bed.hospital_id)
        if hosp:
            hosp.last_updated_utc = now_iso
        db.add(
            BedEvent(
                bed_id=bed.id,
                hospital_id=bed.hospital_id,
                from_status="RESERVED",
                to_status="AVAILABLE",
                referral_id=reservation.referral_id,
                encounter_id=reservation.encounter_id,
                actor_id=actor_id,
                reason=reason,
                created_at_utc=now_iso,
            )
        )


def compute_bed_forecast(
    *,
    total_beds: int,
    current_occupied: int,
    current_reserved: int,
    current_cleaning: int,
    current_maintenance: int,
    daily_inputs: list[dict],
    bed_type: str,
    watch_ratio: float = 0.80,
) -> list[dict]:
    """Deterministic multi-day bed forecast WITHOUT double counting cleaning/reserved or clamping shortages.

    Formula per day t (starting from day 1):
      - Day 1 starts from: baseline_in_use = occupied + reserved (cleaning beds count as becoming ready during day 1;
        maintenance beds remain offline and reduce usable capacity).
      - projected_demand_raw = prev_occupancy + planned_admissions + expected_emergencies + expected_isolation - expected_discharges
      - projected_demand = max(0, projected_demand_raw)  (demand never negative)
      - usable_capacity = max(0, total_beds - current_maintenance)
      - shortage_beds = max(0, projected_demand - usable_capacity)  (EXPLICITLY un-clamped!)
      - ending_occupancy = min(projected_demand, usable_capacity)  (physical occupancy capped for next day carry-over,
        while preserving `projected_demand` and `shortage_beds` visibly!)
    """
    usable_capacity = max(0, total_beds - current_maintenance)
    carry_occupied = max(0, current_occupied + current_reserved)
    output: list[dict] = []

    for idx, inp in enumerate(daily_inputs, start=1):
        dis = max(0, int(inp["expected_discharges"]))
        adm = max(0, int(inp["planned_admissions"]))
        emg = max(0, int(inp["expected_emergencies"]))
        iso = max(0, int(inp["expected_isolation"])) if bed_type == "ISOLATION" else 0
        # For non-isolation types, ignore isolation count so we don't double-count isolation across wards
        incoming = adm + emg + iso
        raw_demand = carry_occupied + incoming - dis
        projected_demand = max(0, raw_demand)
        shortage_beds = max(0, projected_demand - usable_capacity)
        utilization = (projected_demand / usable_capacity) if usable_capacity > 0 else (1.0 if projected_demand > 0 else 0.0)
        free_projected = max(0, usable_capacity - projected_demand)

        if shortage_beds > 0:
            verdict = "SHORTAGE"
        elif utilization >= watch_ratio or free_projected <= 1:
            verdict = "WATCH"
        else:
            verdict = "GOOD"

        causes = []
        if shortage_beds > 0:
            causes.append(f"Projected demand ({projected_demand}) exceeds usable capacity ({usable_capacity}) by {shortage_beds} bed(s).")
        if emg > 0:
            causes.append(f"{emg} expected emergency case(s)")
        if adm > 0:
            causes.append(f"{adm} planned admission(s)/surger(ies)")
        if iso > 0:
            causes.append(f"{iso} expected isolation need(s)")
        if dis > 0:
            causes.append(f"offset by {dis} expected discharge(s)")
        if idx == 1 and current_cleaning > 0:
            causes.append(f"{current_cleaning} bed(s) currently in cleaning turning ready (not counted as free right now)")

        recommended_hold = min(usable_capacity, emg + iso)
        actions = []
        if verdict == "SHORTAGE":
            actions = [
                f"Review upcoming discharges to expedite turnover in {bed_type}.",
                f"Hold up to {recommended_hold} bed(s) for emergency/isolation protection instead of routine planned admissions.",
                "Coordinate with nearby network hospitals via PS-001 if acute referrals arrive.",
            ]
        elif verdict == "WATCH":
            actions = [
                f"Monitor {bed_type} turnover closely; reserve {recommended_hold} bed(s) for urgent/isolation arrivals.",
            ]
        else:
            actions = [f"Capacity sufficient; maintain routine cleaning turnaround and hold {recommended_hold} bed(s) if planned."]

        output.append(
            {
                "day_index": idx,
                "target_date_iso": inp["target_date_iso"],
                "bed_type": bed_type,
                "usable_capacity": usable_capacity,
                "total_beds": total_beds,
                "maintenance_offline": current_maintenance,
                "starting_occupied_plus_reserved": carry_occupied,
                "cleaning_turning_ready": current_cleaning if idx == 1 else 0,
                "expected_discharges": dis,
                "planned_admissions": adm,
                "expected_emergencies": emg,
                "expected_isolation": iso,
                "projected_demand": projected_demand,
                "projected_free": free_projected,
                "shortage_beds": shortage_beds,
                "utilization_ratio": round(utilization, 3),
                "verdict": verdict,
                "recommended_hold_count": recommended_hold,
                "explanation": "; ".join(causes) if causes else "Routine baseline demand.",
                "next_actions": actions,
            }
        )
        # Carry physical capped occupancy into day t+1
        carry_occupied = min(usable_capacity, projected_demand)
    return output


def run_hospital_forecast(
    db: Session,
    *,
    hospital_id: str,
    horizon_days: int,
    actor_id: str,
) -> ForecastRun:
    ref_date = get_settings().reference_date
    policy = get_bed_policy(db)
    watch_ratio = float(policy.get("watch_utilization_ratio", 0.80))
    live_counts = get_live_bed_counts(db, hospital_id)

    per_type: dict[str, list[dict]] = {}
    daily_overall: list[dict] = []

    for btype in BED_TYPES:
        c = live_counts.get(btype, {"total": 0, "OCCUPIED": 0, "RESERVED": 0, "CLEANING": 0, "MAINTENANCE": 0})
        if c["total"] == 0:
            continue
        daily_inputs = []
        for offset in range(1, horizon_days + 1):
            tdate = (ref_date + timedelta(days=offset)).isoformat()
            row = (
                db.query(DemandInput)
                .filter(
                    DemandInput.hospital_id == hospital_id,
                    DemandInput.bed_type == btype,
                    DemandInput.target_date_iso == tdate,
                )
                .first()
            )
            daily_inputs.append(
                {
                    "target_date_iso": tdate,
                    "expected_discharges": row.expected_discharges if row else 0,
                    "planned_admissions": row.planned_admissions if row else 0,
                    "expected_emergencies": row.expected_emergencies if row else 0,
                    "expected_isolation": row.expected_isolation if row else 0,
                }
            )
        per_type[btype] = compute_bed_forecast(
            total_beds=c["total"],
            current_occupied=c["OCCUPIED"],
            current_reserved=c["RESERVED"],
            current_cleaning=c["CLEANING"],
            current_maintenance=c["MAINTENANCE"],
            daily_inputs=daily_inputs,
            bed_type=btype,
            watch_ratio=watch_ratio,
        )

    for idx in range(horizon_days):
        tdate = (ref_date + timedelta(days=idx + 1)).isoformat()
        day_verdicts = {bt: rows[idx]["verdict"] for bt, rows in per_type.items()}
        if "SHORTAGE" in day_verdicts.values():
            overall = "SHORTAGE"
        elif "WATCH" in day_verdicts.values():
            overall = "WATCH"
        else:
            overall = "GOOD"
        daily_overall.append({"target_date_iso": tdate, "overall_verdict": overall, "by_type": day_verdicts})

    # Attach companion active ML Ridge comparison for Day-1 ICU (explicitly separated from live DB balance!)
    ml_comparison: dict | None = None
    if "ICU" in per_type and per_type["ICU"]:
        d1 = per_type["ICU"][0]
        try:
            t_day = date.fromisoformat(d1["target_date_iso"])
            ml_comparison = {
                "bed_type": "ICU",
                "target_date_iso": d1["target_date_iso"],
                "note": "Companion ML comparison (synthetic-trained Ridge model) — kept strictly separate from authoritative deterministic bed counts.",
                **predict_bed_occupancy(
                    current_occ=float(d1["starting_occupied_plus_reserved"]),
                    planned_adm=float(d1["planned_admissions"]),
                    emergencies=float(d1["expected_emergencies"]),
                    expected_disch=float(d1["expected_discharges"]),
                    is_weekend=t_day.weekday() >= 5,
                    capacity=float(d1["usable_capacity"]),
                ),
            }
        except CareIQError:
            ml_comparison = None

    run = ForecastRun(
        hospital_id=hospital_id,
        run_date_iso=ref_date.isoformat(),
        horizon_days=horizon_days,
        method_version="deterministic-balance-v1.0+ml-ridge-companion",
        results_json=json.dumps({"by_bed_type": per_type, "daily_overall": daily_overall, "ml_ridge_comparison": ml_comparison}),
        assumptions_json=json.dumps(
            {
                "formula": "projected_demand = max(0, prev_occupied_plus_reserved + planned_admissions + expected_emergencies + expected_isolation[ISOLATION_only] - expected_discharges)",
                "cleaning_policy": "Cleaning beds are NOT counted as free now; tracked separately as Day 1 turning ready.",
                "maintenance_policy": "Maintenance beds reduce usable capacity.",
                "shortage_policy": "Shortages are never clamped or hidden; physical occupancy is capped for carry-over only.",
                "watch_utilization_ratio": watch_ratio,
                "disclaimer": "Illustrative synthetic planning projection, not a real hospital feed.",
            }
        ),
        created_by_id=actor_id,
        created_at_utc=utc_iso(),
    )
    db.add(run)
    db.flush()

    # Generate staff-reviewable reservation recommendations for Day 1 (and any shortage day)
    for btype, rows in per_type.items():
        for row in rows:
            if row["day_index"] == 1 or row["verdict"] == "SHORTAGE":
                db.add(
                    ReservationRecommendation(
                        forecast_run_id=run.id,
                        hospital_id=hospital_id,
                        bed_type=btype,
                        target_date_iso=row["target_date_iso"],
                        recommended_hold_count=row["recommended_hold_count"],
                        rationale=row["explanation"],
                        actions_json=json.dumps(row["next_actions"]),
                        review_status="PENDING",
                    )
                )

    record_audit_event(
        db,
        entity_type="forecast_run",
        entity_id=run.id,
        event_type="FORECAST_EXECUTED",
        actor_id=actor_id,
        hospital_id=hospital_id,
        diff={"horizon_days": horizon_days, "method_version": run.method_version},
    )
    db.commit()
    return run

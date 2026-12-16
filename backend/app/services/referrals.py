"""PS-001 Referral deterministic priority rules, missing-info detector, and live DB hospital matching."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.models import Department, Hospital, SystemSetting
from app.services.beds import get_bed_policy, get_live_bed_counts

CARE_LEVEL_RANK = {"LOCAL": 1, "DISTRICT": 2, "SPECIALIST": 3}


def _get_priority_rules(db: Session) -> dict:
    row = db.get(SystemSetting, "priority_rules")
    if row is None:
        return {
            "critical_spo2_lt": 90,
            "high_spo2_lt": 94,
            "critical_sbp_lt": 90,
            "high_sbp_lt": 100,
            "high_sbp_gt": 180,
            "critical_hr_gt": 130,
            "critical_hr_lt": 45,
            "high_hr_gt": 110,
            "high_temp_c_gt": 39.5,
            "moderate_temp_c_gt": 38.0,
            "critical_rr_gt": 30,
            "high_rr_gt": 24,
            "cardiac_red_flags": ["chest pain", "abnormal ecg", "st elevation", "shortness of breath", "syncope"],
        }
    return json.loads(row.value_json)


def _parse_bp(bp_str: str | None) -> tuple[int | None, int | None]:
    if not bp_str or "/" not in str(bp_str):
        return None, None
    parts = str(bp_str).split("/", 1)
    try:
        return int(float(parts[0].strip())), int(float(parts[1].strip()))
    except ValueError:
        return None, None


def assess_referral_intake(db: Session, intake: dict, required_dept: str) -> dict:
    """Compute illustrative priority suggestion, human-readable reasons, missing info, and care level."""
    rules = _get_priority_rules(db)
    vitals = intake.get("vitals") or {}
    complaint = str(intake.get("chief_complaint") or "").lower()
    symptoms = " ".join(str(s).lower() for s in (intake.get("symptoms") or []))
    text_blob = f"{complaint} {symptoms}"

    reasons: list[str] = []
    missing_info: list[str] = []
    level = "ROUTINE"

    def bump(new_level: str, reason: str) -> None:
        nonlocal level
        order = {"ROUTINE": 0, "MODERATE": 1, "HIGH": 2, "CRITICAL": 3}
        reasons.append(reason)
        if order[new_level] > order[level]:
            level = new_level

    sbp, dbp = _parse_bp(vitals.get("bp"))
    if sbp is None:
        missing_info.append("Blood pressure (BP) reading is missing")
    else:
        if sbp < rules["critical_sbp_lt"]:
            bump("CRITICAL", f"Systolic BP {sbp}/{dbp} mmHg (< {rules['critical_sbp_lt']} illustrative critical threshold)")
        elif sbp < rules["high_sbp_lt"] or sbp > rules["high_sbp_gt"]:
            bump("HIGH", f"Blood pressure {sbp}/{dbp} mmHg outside routine range")

    spo2 = vitals.get("spo2")
    if spo2 is None or spo2 == "":
        missing_info.append("Oxygen saturation (SpO2) is missing")
    else:
        try:
            spo2_val = float(spo2)
            if spo2_val < rules["critical_spo2_lt"]:
                bump("CRITICAL", f"SpO2 {spo2_val:.0f}% (< {rules['critical_spo2_lt']}% illustrative critical threshold)")
            elif spo2_val < rules["high_spo2_lt"]:
                bump("HIGH", f"SpO2 {spo2_val:.0f}% (< {rules['high_spo2_lt']}% illustrative high-risk threshold)")
        except ValueError:
            missing_info.append("SpO2 value could not be parsed numerically")

    hr = vitals.get("hr")
    if hr is None or hr == "":
        missing_info.append("Heart rate (HR) is missing")
    else:
        try:
            hr_val = float(hr)
            if hr_val > rules["critical_hr_gt"] or hr_val < rules["critical_hr_lt"]:
                bump("CRITICAL", f"Heart rate {hr_val:.0f} bpm exceeds illustrative critical threshold")
            elif hr_val > rules["high_hr_gt"]:
                bump("HIGH", f"Elevated heart rate {hr_val:.0f} bpm (> {rules['high_hr_gt']} bpm)")
        except ValueError:
            missing_info.append("Heart rate value could not be parsed numerically")

    temp_c = vitals.get("temp_c")
    if temp_c is not None and temp_c != "":
        try:
            t_val = float(temp_c)
            if t_val > rules["high_temp_c_gt"]:
                bump("HIGH", f"High fever {t_val:.1f} C")
            elif t_val > rules["moderate_temp_c_gt"]:
                bump("MODERATE", f"Fever {t_val:.1f} C")
        except ValueError:
            pass

    rr = vitals.get("rr")
    if rr is not None and rr != "":
        try:
            rr_val = float(rr)
            if rr_val > rules["critical_rr_gt"]:
                bump("CRITICAL", f"Respiratory rate {rr_val:.0f}/min critical")
            elif rr_val > rules["high_rr_gt"]:
                bump("HIGH", f"Respiratory rate {rr_val:.0f}/min elevated")
        except ValueError:
            pass

    for flag in rules.get("cardiac_red_flags", []):
        if flag in text_blob:
            if flag in {"abnormal ecg", "st elevation"}:
                bump("CRITICAL", f"Red-flag clinical keyword documented: '{flag}'")
            else:
                bump("HIGH", f"Significant symptom documented: '{flag}'")

    if "allergies" not in intake:
        missing_info.append("Allergy status not recorded (enter known allergies or explicitly confirm none)")
    if not intake.get("history"):
        missing_info.append("Past medical history not recorded")
    if not intake.get("chief_complaint"):
        missing_info.append("Chief complaint is missing")

    if not reasons:
        reasons.append("No critical/high vitals threshold triggered in entered data (verify missing fields before approving).")

    # Suggest care level & bed requirements
    needs_emergency = level in {"CRITICAL", "HIGH"}
    needs_icu = level == "CRITICAL" or bool(intake.get("needs_icu"))
    needs_isolation = bool(intake.get("needs_isolation"))
    if level == "CRITICAL" or required_dept.upper() == "CARDIOLOGY":
        care_level = "SPECIALIST"
    elif level == "HIGH":
        care_level = "DISTRICT"
    else:
        care_level = "DISTRICT"

    return {
        "priority_suggested": level,
        "priority_reasons": reasons,
        "missing_info": missing_info,
        "recommended_care_level": care_level,
        "recommended_needs_emergency": needs_emergency,
        "recommended_needs_icu": needs_icu,
        "recommended_needs_isolation": needs_isolation,
        "rules_disclaimer": "Illustrative synthetic triage rules only — clinician always makes the final decision.",
    }


def _parse_iso(val: str) -> datetime:
    dt = datetime.fromisoformat(val)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def match_candidate_hospitals(
    db: Session,
    *,
    sending_hospital_id: str,
    required_department_code: str,
    required_care_level: str,
    required_bed_type: str,
    needs_emergency: bool,
    needs_icu: bool,
    needs_isolation: bool,
) -> dict:
    """Filter candidate hospitals strictly by capability + LIVE DB bed availability BEFORE ranking by distance."""
    policy = get_bed_policy(db)
    stale_minutes = int(policy.get("availability_stale_minutes", 120))
    now = utc_now()
    req_level_rank = CARE_LEVEL_RANK.get(required_care_level, 2)
    req_dept = required_department_code.upper()

    hospitals = db.query(Hospital).filter(Hospital.id != sending_hospital_id).all()
    candidates: list[dict] = []

    for h in hospitals:
        dept_codes = {
            d.code.upper()
            for d in db.query(Department).filter(Department.hospital_id == h.id, Department.is_active.is_(True)).all()
        }
        has_dept = req_dept in dept_codes
        level_ok = CARE_LEVEL_RANK.get(h.level, 0) >= req_level_rank
        emg_ok = (not needs_emergency) or h.has_emergency
        icu_ok = (not needs_icu) or h.has_icu
        iso_ok = (not needs_isolation) or h.has_isolation

        counts = get_live_bed_counts(db, h.id)
        target_bucket = counts.get(required_bed_type, {"AVAILABLE": 0, "CLEANING": 0, "RESERVED": 0, "OCCUPIED": 0, "total": 0})
        avail_target = target_bucket["AVAILABLE"]
        avail_icu = counts.get("ICU", {"AVAILABLE": 0})["AVAILABLE"]
        avail_iso = counts.get("ISOLATION", {"AVAILABLE": 0})["AVAILABLE"]

        exclusions: list[str] = []
        if not has_dept:
            exclusions.append(f"Lacks required department ({req_dept})")
        if not level_ok:
            exclusions.append(f"Care level {h.level} below required {required_care_level}")
        if not emg_ok:
            exclusions.append("No emergency department capability")
        if not icu_ok:
            exclusions.append("No ICU capability")
        elif needs_icu and avail_icu <= 0:
            exclusions.append("ICU full right now (0 AVAILABLE; cleaning/reserved beds excluded)")
        if not iso_ok:
            exclusions.append("No isolation unit capability")
        elif needs_isolation and avail_iso <= 0:
            exclusions.append("Isolation unit full right now (0 AVAILABLE)")
        if avail_target <= 0:
            exclusions.append(f"No AVAILABLE {required_bed_type} bed right now ({target_bucket['CLEANING']} cleaning, {target_bucket['RESERVED']} reserved)")

        age_minutes = max(0, int((now - _parse_iso(h.last_updated_utc)).total_seconds() // 60))
        is_stale = age_minutes > stale_minutes
        warnings = []
        if is_stale:
            warnings.append(f"Availability timestamp is {age_minutes} min old (> {stale_minutes} min stale threshold) — verify by phone/staff.")

        eligible = len(exclusions) == 0
        candidates.append(
            {
                "hospital_id": h.id,
                "hospital_code": h.code,
                "hospital_name": h.name,
                "level": h.level,
                "distance_km": h.distance_km_from_rural,
                "eligible": eligible,
                "has_required_department": has_dept,
                "has_emergency": h.has_emergency,
                "has_icu": h.has_icu,
                "has_isolation": h.has_isolation,
                "available_target_beds": avail_target,
                "available_icu_beds": avail_icu,
                "available_isolation_beds": avail_iso,
                "cleaning_target_beds": target_bucket["CLEANING"],
                "reserved_target_beds": target_bucket["RESERVED"],
                "last_updated_utc": h.last_updated_utc,
                "availability_age_minutes": age_minutes,
                "is_stale": is_stale,
                "warnings": warnings,
                "exclusion_reasons": exclusions,
                "match_verdict": "RECOMMENDED" if eligible else "NOT_SUITABLE",
            }
        )

    # Sort: eligible first, fresh before stale, then distance secondary!
    candidates.sort(key=lambda c: (not c["eligible"], c["is_stale"], c["distance_km"]))
    has_match = any(c["eligible"] for c in candidates)
    if has_match:
        first = True
        for c in candidates:
            if c["eligible"]:
                c["match_verdict"] = "BEST_MATCH" if first else "ELIGIBLE_ALTERNATIVE"
                first = False

    return {
        "has_match": has_match,
        "recommended_hospital_id": next((c["hospital_id"] for c in candidates if c["eligible"]), None),
        "candidates": candidates,
        "no_match_guidance": (
            None
            if has_match
            else "No hospital currently satisfies all required capabilities and live bed availability. "
            "Clinician review required: consider relaxing non-critical criteria, stabilizing locally, or contacting regional escalation."
        ),
        "matching_rule": "Capabilities + live DB bed availability filtered STRICTLY BEFORE distance ranking.",
    }

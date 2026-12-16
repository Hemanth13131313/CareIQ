"""Deterministic synthetic demo dataset seeder for CareIQ.

STRICTLY FICTIONAL DATA ONLY. Never run against a non-demo database.
Idempotent: running multiple times creates zero duplicates.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Allow running directly as `python seed.py` from backend/
if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db_runtime, utc_iso
from app.core.settings_defaults import DEFAULT_SYSTEM_SETTINGS
from app.models import (
    Ambulance,
    Bed,
    BedEvent,
    CapacityHistory,
    ClinicalNote,
    ClinicalProcedure,
    ConsentRecord,
    DemandInput,
    Department,
    DischargeInvestigation,
    DischargePlan,
    DoctorDirectory,
    DoctorRegistration,
    EmergencyCase,
    EmergencyStatusHistory,
    Encounter,
    Hospital,
    InfectionEvent,
    MedicationPlanItem,
    Notification,
    Observation,
    Patient,
    PatientRegistration,
    Referral,
    ReferralEvent,
    SystemSetting,
    User,
    UserRole,
    Ward,
)
from app.security.passwords import hash_password
from app.services.audit import record_audit_event

DEMO_PASSWORD_DEFAULT = "CareIQ@Demo2026!"


def _ref_dt(days_offset: int = 0, hour: int = 9, minute: int = 0) -> datetime:
    d = get_settings().reference_date + timedelta(days=days_offset)
    return datetime(d.year, d.month, d.day, hour, minute, tzinfo=timezone.utc)


def _ensure(db: Session, model, pk: str, **kwargs):
    obj = db.get(model, pk)
    if obj is None:
        obj = model(id=pk, **kwargs)
        db.add(obj)
        db.flush()
    return obj


def seed_database(db: Session, *, allow_non_demo: bool = False) -> dict[str, int]:
    settings = get_settings()
    if not settings.careiq_demo_mode and not allow_non_demo:
        raise RuntimeError(
            "Refusing to seed demo data when CAREIQ_DEMO_MODE=false. "
            "Set CAREIQ_DEMO_MODE=true for synthetic demo environments."
        )

    counts: dict[str, int] = {}
    ref_date = settings.reference_date
    now_iso = utc_iso(_ref_dt(0, 10, 0))

    # 1. System settings (illustrative thresholds)
    for key, (value, desc) in DEFAULT_SYSTEM_SETTINGS.items():
        if db.get(SystemSetting, key) is None:
            db.add(
                SystemSetting(
                    key=key,
                    value_json=json.dumps(value),
                    description=desc,
                    updated_at_utc=now_iso,
                )
            )
    db.flush()

    # 2. Hospitals (mirroring PDF pp. 5, 11, 14, 40)
    hospitals_spec = [
        {
            "id": "hosp-rural-01",
            "code": "RHC-01",
            "name": "Nalgonda Rural Health Centre (Demo)",
            "level": "LOCAL",
            "address": "Sector 1, Demo Rural Block",
            "latitude": 17.0542,
            "longitude": 79.2671,
            "distance_km_from_rural": 0.0,
            "has_emergency": False,
            "has_icu": False,
            "has_isolation": False,
            "is_demo": True,
            "last_updated_utc": now_iso,
        },
        {
            "id": "hosp-dist-a",
            "code": "HOSP-A",
            "name": "District General Hospital A (Demo)",
            "level": "DISTRICT",
            "address": "Ring Road, 2 km from Rural Centre (Demo)",
            "latitude": 17.0680,
            "longitude": 79.2750,
            "distance_km_from_rural": 2.0,
            "has_emergency": True,
            "has_icu": True,
            "has_isolation": True,
            "is_demo": True,
            "last_updated_utc": now_iso,
        },
        {
            "id": "hosp-spec-b",
            "code": "HOSP-B",
            "name": "Regional Cardiac & Specialist Hospital B (Demo)",
            "level": "SPECIALIST",
            "address": "Medical Hub Avenue, 8 km from Rural Centre (Demo)",
            "latitude": 17.1050,
            "longitude": 79.3100,
            "distance_km_from_rural": 8.0,
            "has_emergency": True,
            "has_icu": True,
            "has_isolation": True,
            "is_demo": True,
            "last_updated_utc": now_iso,
        },
        {
            "id": "hosp-dist-c",
            "code": "HOSP-C",
            "name": "Metro Community Hospital C (Demo)",
            "level": "DISTRICT",
            "address": "East Highway, 12 km from Rural Centre (Demo)",
            "latitude": 17.1300,
            "longitude": 79.3600,
            "distance_km_from_rural": 12.0,
            "has_emergency": True,
            "has_icu": True,
            "has_isolation": False,
            "is_demo": True,
            "last_updated_utc": now_iso,
        },
    ]
    for spec in hospitals_spec:
        _ensure(db, Hospital, spec["id"], **{k: v for k, v in spec.items() if k != "id"})
    counts["hospitals"] = len(hospitals_spec)

    # 3. Departments (Note: Hospital C intentionally lacks CARDIOLOGY to demonstrate PDF p. 5)
    depts_spec = [
        ("dept-rhc-gen", "hosp-rural-01", "GENERAL", "Primary Care & Observation"),
        ("dept-a-gen", "hosp-dist-a", "GENERAL", "General Medicine"),
        ("dept-a-card", "hosp-dist-a", "CARDIOLOGY", "Cardiology"),
        ("dept-a-emg", "hosp-dist-a", "EMERGENCY", "Emergency Medicine"),
        ("dept-a-icu", "hosp-dist-a", "ICU", "Critical Care ICU"),
        ("dept-a-iso", "hosp-dist-a", "ISOLATION", "Isolation Unit"),
        ("dept-b-gen", "hosp-spec-b", "GENERAL", "General Medicine"),
        ("dept-b-card", "hosp-spec-b", "CARDIOLOGY", "Cardiology & Heart Care"),
        ("dept-b-emg", "hosp-spec-b", "EMERGENCY", "Emergency & Trauma"),
        ("dept-b-icu", "hosp-spec-b", "ICU", "Intensive Care Unit"),
        ("dept-b-ped", "hosp-spec-b", "PEDIATRIC", "Pediatrics"),
        ("dept-b-mat", "hosp-spec-b", "MATERNITY", "Maternity & OB"),
        ("dept-b-iso", "hosp-spec-b", "ISOLATION", "Infectious Disease Isolation"),
        ("dept-c-gen", "hosp-dist-c", "GENERAL", "General Medicine"),
        ("dept-c-emg", "hosp-dist-c", "EMERGENCY", "Emergency Care"),
        ("dept-c-icu", "hosp-dist-c", "ICU", "Intensive Care Unit"),
    ]
    for did, hid, code, name in depts_spec:
        _ensure(db, Department, did, hospital_id=hid, code=code, name=name, is_active=True)

    # 4. Wards
    wards_spec = [
        ("ward-rhc-g1", "hosp-rural-01", "dept-rhc-gen", "RHC-G1", "Rural Observation", "GENERAL", "G", 0, 0),
        ("ward-a-g1", "hosp-dist-a", "dept-a-gen", "A-G1", "Hospital A General 1", "GENERAL", "1", 0, 0),
        ("ward-a-icu", "hosp-dist-a", "dept-a-icu", "A-ICU", "Hospital A ICU", "ICU", "2", 0, 0),
        ("ward-a-emg", "hosp-dist-a", "dept-a-emg", "A-EMG", "Hospital A Emergency", "EMERGENCY", "G", 1, 0),
        ("ward-a-iso", "hosp-dist-a", "dept-a-iso", "A-ISO", "Hospital A Isolation", "ISOLATION", "3", 0, 1),
        ("ward-b-g1", "hosp-spec-b", "dept-b-gen", "G-1", "General Ward G-1", "GENERAL", "1", 0, 0),
        ("ward-b-g2", "hosp-spec-b", "dept-b-gen", "G-2", "General Ward G-2", "GENERAL", "2", 0, 0),
        ("ward-b-icu", "hosp-spec-b", "dept-b-icu", "ICU-1", "Cardiac & Medical ICU", "ICU", "3", 1, 0),
        ("ward-b-ped", "hosp-spec-b", "dept-b-ped", "PED-1", "Pediatric Ward", "PEDIATRIC", "2", 0, 0),
        ("ward-b-mat", "hosp-spec-b", "dept-b-mat", "MAT-1", "Maternity Ward", "MATERNITY", "2", 0, 0),
        ("ward-b-iso", "hosp-spec-b", "dept-b-iso", "ISO-1", "Isolation Ward", "ISOLATION", "4", 0, 2),
        ("ward-b-emg", "hosp-spec-b", "dept-b-emg", "EMG-1", "Emergency Bay", "EMERGENCY", "G", 3, 0),
        ("ward-c-g1", "hosp-dist-c", "dept-c-gen", "C-G1", "Hospital C General", "GENERAL", "1", 0, 0),
        ("ward-c-icu", "hosp-dist-c", "dept-c-icu", "C-ICU", "Hospital C ICU", "ICU", "2", 0, 0),
    ]
    for wid, hid, did, code, name, btype, floor, pe, pi in wards_spec:
        _ensure(
            db,
            Ward,
            wid,
            hospital_id=hid,
            department_id=did,
            code=code,
            name=name,
            bed_type=btype,
            floor=floor,
            protected_emergency_count=pe,
            protected_isolation_count=pi,
        )

    # 5. Users (CR-03 Admin-Only Login: non-admin legacy rows kept inactive for FK integrity only!)
    users_spec = [
        ("usr-sender", "dr.sender", "Dr. Kavya Rao (Rural Sender — Legacy Record)", "dr.sender@demo.careiq.local", "GENERAL", [("sending_clinician", "hosp-rural-01")], False),
        (
            "usr-receiver",
            "dr.receiver",
            "Dr. Arjun Nair (Specialist Hosp B — Legacy Record)",
            "dr.receiver@demo.careiq.local",
            "CARDIOLOGY",
            [("receiving_clinician", "hosp-spec-b"), ("discharge_clinician", "hosp-spec-b")],
            False,
        ),
        ("usr-hospa", "dr.hospa", "Dr. Vikram Patel (Hospital A — Legacy Record)", "dr.hospa@demo.careiq.local", "EMERGENCY", [("receiving_clinician", "hosp-dist-a")], False),
        ("usr-bedmgr", "mgr.beds", "Priya Sharma (Bed Manager — Legacy Record)", "mgr.beds@demo.careiq.local", "GENERAL", [("bed_manager", "hosp-spec-b"), ("bed_manager", "hosp-dist-a")], False),
        ("usr-ic", "ic.reviewer", "Dr. Neha Menon (Infection Control — Legacy Record)", "ic.reviewer@demo.careiq.local", "ISOLATION", [("infection_reviewer", "hosp-spec-b")], False),
        (
            "usr-admin",
            "admin.careiq",
            "CareIQ Demo Administrator",
            "admin@demo.careiq.local",
            "GENERAL",
            [("admin", "hosp-spec-b"), ("admin", "hosp-rural-01"), ("admin", "hosp-dist-a"), ("admin", "hosp-dist-c")],
            True,
        ),
    ]
    for uid, uname, dname, email, dept_code, role_pairs, active_flag in users_spec:
        user = db.get(User, uid)
        if user is None:
            user = User(
                id=uid,
                username=uname,
                display_name=dname,
                email=email,
                password_hash=hash_password(DEMO_PASSWORD_DEFAULT),
                department_code=dept_code,
                is_active=active_flag,
                is_demo_account=True,
                created_at_utc=now_iso,
            )
            db.add(user)
            db.flush()
        else:
            # Enforce CR-03 admin-only login even when upgrading pre-CR database
            user.is_active = active_flag
        for role_name, hosp_id in role_pairs:
            existing = (
                db.query(UserRole)
                .filter(UserRole.user_id == uid, UserRole.role == role_name, UserRole.hospital_id == hosp_id)
                .first()
            )
            if existing is None:
                db.add(UserRole(id=f"ur-{uid}-{role_name}-{hosp_id}", user_id=uid, role=role_name, hospital_id=hosp_id))
    db.flush()
    counts["users"] = len(users_spec)

    # 6. Beds
    # Hospital B: EXACTLY 100 beds (mirroring PDF p. 11: 85 occupied/non-free -> 15 AVAILABLE)
    # G-1: 23 (19 OCC, 2 AVAIL, 1 CLEAN, 1 RES) -> G-2: 22 (18 OCC, 3 AVAIL, 1 CLEAN) => Total GENERAL 45 (5 AVAIL)
    # ICU-1: 16 (11 OCC, 3 AVAIL, 1 CLEAN, 1 RES) [1 protected emergency]
    # PED-1: 12 (9 OCC, 2 AVAIL, 1 CLEAN)
    # MAT-1: 10 (8 OCC, 1 AVAIL, 1 CLEAN)
    # ISO-1: 7 (4 OCC, 2 AVAIL, 1 CLEAN) [2 protected isolation]
    # EMG-1: 10 (7 OCC, 2 AVAIL, 1 MAINT) [3 protected emergency]
    # Total Hosp B: 45+16+12+10+7+10 = 100! AVAILABLE = 5+3+2+1+2+2 = 15!
    bed_plan = [
        # Rural Centre (4 general)
        ("hosp-rural-01", "ward-rhc-g1", "RHC-G", "GENERAL", ["OCCUPIED", "AVAILABLE", "AVAILABLE", "AVAILABLE"], 0, 0),
        # Hospital A — ALL ICU beds OCCUPIED or CLEANING so 0 AVAILABLE (closest hospital exclusion demo!)
        ("hosp-dist-a", "ward-a-g1", "A-G", "GENERAL", ["OCCUPIED"] * 6 + ["AVAILABLE"] * 3 + ["CLEANING"], 0, 0),
        ("hosp-dist-a", "ward-a-icu", "A-ICU", "ICU", ["OCCUPIED"] * 5 + ["CLEANING"], 0, 0),
        ("hosp-dist-a", "ward-a-emg", "A-EMG", "EMERGENCY", ["OCCUPIED"] * 2 + ["AVAILABLE"] * 2, 1, 0),
        ("hosp-dist-a", "ward-a-iso", "A-ISO", "ISOLATION", ["OCCUPIED"] * 2 + ["AVAILABLE"], 0, 1),
        # Hospital B (100 beds total, 15 AVAILABLE)
        ("hosp-spec-b", "ward-b-g1", "B-G1", "GENERAL", ["OCCUPIED"] * 19 + ["CLEANING", "RESERVED"] + ["AVAILABLE"] * 2, 0, 0),
        ("hosp-spec-b", "ward-b-g2", "B-G2", "GENERAL", ["OCCUPIED"] * 18 + ["CLEANING"] + ["AVAILABLE"] * 3, 0, 0),
        ("hosp-spec-b", "ward-b-icu", "B-ICU", "ICU", ["OCCUPIED"] * 11 + ["CLEANING", "RESERVED"] + ["AVAILABLE"] * 3, 1, 0),
        ("hosp-spec-b", "ward-b-ped", "B-PED", "PEDIATRIC", ["OCCUPIED"] * 9 + ["CLEANING"] + ["AVAILABLE"] * 2, 0, 0),
        ("hosp-spec-b", "ward-b-mat", "B-MAT", "MATERNITY", ["OCCUPIED"] * 8 + ["CLEANING"] + ["AVAILABLE"], 0, 0),
        ("hosp-spec-b", "ward-b-iso", "B-ISO", "ISOLATION", ["OCCUPIED"] * 4 + ["CLEANING"] + ["AVAILABLE"] * 2, 0, 2),
        ("hosp-spec-b", "ward-b-emg", "B-EMG", "EMERGENCY", ["OCCUPIED"] * 7 + ["MAINTENANCE"] + ["AVAILABLE"] * 2, 3, 0),
        # Hospital C (no Cardiology, has General & ICU available)
        ("hosp-dist-c", "ward-c-g1", "C-G", "GENERAL", ["OCCUPIED"] * 4 + ["AVAILABLE"] * 4, 0, 0),
        ("hosp-dist-c", "ward-c-icu", "C-ICU", "ICU", ["OCCUPIED"] * 2 + ["AVAILABLE"] * 2, 0, 0),
    ]
    total_beds_created = 0
    for hid, wid, prefix, btype, statuses, prot_emg, prot_iso in bed_plan:
        for idx, status in enumerate(statuses, start=1):
            bid = f"bed-{prefix.lower()}-{idx:02d}"
            bcode = f"{prefix}-{idx:02d}"
            is_pe = status == "AVAILABLE" and idx > len(statuses) - prot_emg
            is_pi = status == "AVAILABLE" and idx > len(statuses) - prot_iso
            clean_start = utc_iso(_ref_dt(0, 9, 30)) if status == "CLEANING" else None
            exp_ready = utc_iso(_ref_dt(0, 10, 15)) if status == "CLEANING" else None
            if db.get(Bed, bid) is None:
                db.add(
                    Bed(
                        id=bid,
                        hospital_id=hid,
                        ward_id=wid,
                        bed_code=bcode,
                        bed_type=btype,
                        status=status,
                        cleaning_started_at_utc=clean_start,
                        expected_ready_at_utc=exp_ready,
                        is_protected_emergency=is_pe,
                        is_protected_isolation=is_pi,
                        updated_at_utc=now_iso,
                    )
                )
                db.add(
                    BedEvent(
                        id=f"bev-seed-{bid}",
                        bed_id=bid,
                        hospital_id=hid,
                        from_status=None,
                        to_status=status,
                        actor_id="usr-bedmgr",
                        reason="Initial deterministic demo seed",
                        created_at_utc=now_iso,
                    )
                )
            total_beds_created += 1
    db.flush()
    counts["beds"] = total_beds_created

    # 7. Fictional Patients & Encounters
    patients_spec = [
        ("pat-ravi", "SYN-1001", "Ravi Kumar", 56, "M", "te", ["Penicillin"], ["Type 2 Diabetes", "Hypertension"], "hosp-rural-01", "usr-sender"),
        ("pat-lakshmi", "SYN-1002", "Lakshmi Devi", 64, "F", "te", [], ["Coronary Artery Disease"], "hosp-rural-01", "usr-sender"),
        ("pat-suresh", "SYN-1003", "Suresh Babu", 48, "M", "en", ["Sulfa"], ["Community-acquired Pneumonia"], "hosp-spec-b", "usr-receiver"),
        ("pat-anitha", "SYN-1004", "Anitha Reddy", 32, "F", "en", [], ["Renal Calculi"], "hosp-spec-b", "usr-receiver"),
        ("pat-kiran", "SYN-1005", "Kiran Rao", 41, "M", "en", [], ["Post-op Observation"], "hosp-spec-b", "usr-receiver"),
        ("pat-meena", "SYN-1006", "Meena Kumari", 38, "F", "te", [], ["Viral Syndrome"], "hosp-spec-b", "usr-receiver"),
        ("pat-prakash", "SYN-1007", "Prakash Varma", 52, "M", "en", [], ["COPD Exacerbation"], "hosp-spec-b", "usr-receiver"),
        ("pat-swathi", "SYN-1008", "Swathi Iyer", 29, "F", "en", [], ["Normal Delivery Observation"], "hosp-spec-b", "usr-receiver"),
        ("pat-mahesh", "SYN-1009", "Mahesh Goud", 67, "M", "te", ["NSAID"], ["Chronic Kidney Disease"], "hosp-dist-a", "usr-hospa"),
        ("pat-divya", "SYN-1010", "Divya Menon", 8, "F", "en", [], ["Acute Asthma"], "hosp-spec-b", "usr-receiver"),
        ("pat-harish", "SYN-1011", "Harish Naidu", 71, "M", "en", [], ["Atrial Fibrillation"], "hosp-spec-b", "usr-receiver"),
        ("pat-padma", "SYN-1012", "Padma Latha", 44, "F", "te", [], ["Control Patient — Routine Check"], "hosp-spec-b", "usr-receiver"),
    ]
    for pid, mrn, name, age, sex, lang, allergies, history, ohid, creator in patients_spec:
        _ensure(
            db,
            Patient,
            pid,
            mrn=mrn,
            full_name=name,
            age=age,
            sex=sex,
            phone_synthetic=f"555-01{mrn[-2:]}",
            address_synthetic="Fictional Demo Address (Synthetic Data)",
            preferred_language=lang,
            is_synthetic=True,
            known_allergies_json=json.dumps(allergies),
            medical_history_json=json.dumps(history),
            origin_hospital_id=ohid,
            created_by_id=creator,
            created_at_utc=utc_iso(_ref_dt(-2, 8, 0)),
            updated_at_utc=now_iso,
        )
    db.flush()
    counts["patients"] = len(patients_spec)

    # Encounters (note: unique index on beds.current_encounter_id respected)
    encounters_spec = [
        ("enc-ravi", "pat-ravi", "hosp-rural-01", "dept-rhc-gen", "ward-rhc-g1", None, "usr-sender", "Chest discomfort, dizziness, low BP and low oxygen", "OPEN", -1, None),
        ("enc-lakshmi", "pat-lakshmi", "hosp-rural-01", "dept-rhc-gen", "ward-rhc-g1", None, "usr-sender", "Shortness of breath with ECG changes", "REFERRED", -1, None),
        ("enc-suresh", "pat-suresh", "hosp-spec-b", "dept-b-gen", "ward-b-g1", "bed-b-g1-01", "usr-receiver", "Recovering pneumonia ready for discharge checklist", "DISCHARGE_READY", -4, ref_date.isoformat()),
        ("enc-anitha", "pat-anitha", "hosp-spec-b", "dept-b-gen", "ward-b-g1", "bed-b-g1-02", "usr-receiver", "Flank pain; evaluating imaging vs note laterality", "ADMITTED", -2, (ref_date + timedelta(days=2)).isoformat()),
        ("enc-kiran", "pat-kiran", "hosp-spec-b", "dept-b-gen", "ward-b-g2", "bed-b-g2-01", "usr-receiver", "High-grade fever after ward procedure", "ADMITTED", -3, (ref_date + timedelta(days=3)).isoformat()),
        ("enc-meena", "pat-meena", "hosp-spec-b", "dept-b-gen", "ward-b-g2", "bed-b-g2-02", "usr-receiver", "Persistent fever and chills in Ward G-2", "ADMITTED", -2, (ref_date + timedelta(days=2)).isoformat()),
        ("enc-prakash", "pat-prakash", "hosp-spec-b", "dept-b-gen", "ward-b-g2", "bed-b-g2-03", "usr-receiver", "New fever spike on Day 2 in Ward G-2", "ADMITTED", -3, (ref_date + timedelta(days=4)).isoformat()),
        ("enc-swathi", "pat-swathi", "hosp-spec-b", "dept-b-mat", "ward-b-mat", "bed-b-mat-01", "usr-receiver", "Post-delivery routine observation", "ADMITTED", -1, (ref_date + timedelta(days=1)).isoformat()),
        ("enc-divya", "pat-divya", "hosp-spec-b", "dept-b-ped", "ward-b-ped", "bed-b-ped-01", "usr-receiver", "Wheezing improving on nebulization", "ADMITTED", -2, (ref_date + timedelta(days=1)).isoformat()),
        ("enc-harish", "pat-harish", "hosp-spec-b", "dept-b-icu", "ward-b-icu", "bed-b-icu-01", "usr-receiver", "ICU rhythm monitoring", "ADMITTED", -2, (ref_date + timedelta(days=3)).isoformat()),
        ("enc-padma", "pat-padma", "hosp-spec-b", "dept-b-gen", "ward-b-g1", "bed-b-g1-03", "usr-receiver", "Unrelated routine inpatient observation", "ADMITTED", -1, (ref_date + timedelta(days=2)).isoformat()),
        ("enc-mahesh", "pat-mahesh", "hosp-dist-a", "dept-a-gen", "ward-a-g1", "bed-a-g-01", "usr-hospa", "Renal follow-up at Hospital A", "ADMITTED", -2, (ref_date + timedelta(days=2)).isoformat()),
    ]
    for eid, pid, hid, did, wid, bid, doc_id, cc, status, adm_off, exp_dis in encounters_spec:
        _ensure(
            db,
            Encounter,
            eid,
            patient_id=pid,
            hospital_id=hid,
            department_id=did,
            ward_id=wid,
            bed_id=bid,
            attending_clinician_id=doc_id,
            chief_complaint=cc,
            status=status,
            admitted_at_utc=utc_iso(_ref_dt(adm_off, 9, 0)),
            expected_discharge_date=exp_dis,
            created_at_utc=utc_iso(_ref_dt(adm_off, 9, 0)),
        )
        if bid:
            bed = db.get(Bed, bid)
            if bed and bed.current_encounter_id is None:
                bed.current_encounter_id = eid
    db.flush()

    # 8. Seeded Observations & Notes for Ravi (mirrors PDF p. 22) + Anitha (laterality)
    obs_seed = [
        ("obs-ravi-bp-rep", "pat-ravi", "enc-ravi", "VITAL", "blood_pressure", "Blood Pressure", "90/60", 90.0, "mmHg", None, False, _ref_dt(0, 8, 30), "MANUAL", "Incoming Lab/Triage Report", "UNVERIFIED", "usr-sender"),
        ("obs-ravi-bp-note", "pat-ravi", "enc-ravi", "VITAL", "blood_pressure", "Blood Pressure", "120/80", 120.0, "mmHg", None, False, _ref_dt(-1, 16, 0), "MANUAL", "Doctor Note (Older)", "UNVERIFIED", "usr-sender"),
        ("obs-ravi-hb-rep", "pat-ravi", "enc-ravi", "LAB", "hemoglobin", "Hemoglobin", "9.0", 9.0, "g/dL", None, False, _ref_dt(0, 8, 30), "MANUAL", "Blood Test Report", "UNVERIFIED", "usr-sender"),
        ("obs-ravi-hb-note", "pat-ravi", "enc-ravi", "LAB", "hemoglobin", "Hemoglobin", "12.0", 12.0, "g/dL", None, False, _ref_dt(0, 9, 0), "MANUAL", "Doctor Note", "UNVERIFIED", "usr-sender"),
        ("obs-ravi-spo2", "pat-ravi", "enc-ravi", "VITAL", "spo2", "SpO2", "88", 88.0, "%", None, False, _ref_dt(0, 8, 30), "MANUAL", "Incoming Triage", "VERIFIED", "usr-sender"),
        ("obs-ravi-hr", "pat-ravi", "enc-ravi", "VITAL", "heart_rate", "Heart Rate", "124", 124.0, "bpm", None, False, _ref_dt(0, 8, 30), "MANUAL", "Incoming Triage", "VERIFIED", "usr-sender"),
        ("obs-ravi-ks-rep", "pat-ravi", "enc-ravi", "LATERALITY", "kidney_stone", "Kidney Stone", "Right kidney stone", None, None, "RIGHT", False, _ref_dt(-2, 10, 0), "MANUAL", "Ultrasound Report", "VERIFIED", "usr-sender"),
        ("obs-ravi-ks-note", "pat-ravi", "enc-ravi", "LATERALITY", "kidney_stone", "Kidney Stone", "Right kidney stone", None, None, "RIGHT", False, _ref_dt(0, 9, 0), "MANUAL", "Doctor Note", "VERIFIED", "usr-sender"),
        ("obs-ravi-allergy", "pat-ravi", "enc-ravi", "ALLERGY", "allergy_penicillin", "Drug Allergy", "Penicillin allergy", None, None, None, False, _ref_dt(-10, 12, 0), "MANUAL", "Patient History Record", "VERIFIED", "usr-sender"),
        ("obs-ravi-rx", "pat-ravi", "enc-ravi", "MEDICATION", "amoxicillin", "Proposed Prescription", "Amoxicillin 500 mg PO", 500.0, "mg", None, False, _ref_dt(0, 9, 15), "MANUAL", "Draft Prescription", "UNVERIFIED", "usr-sender"),
        ("obs-ravi-dx", "pat-ravi", "enc-ravi", "DIAGNOSIS", "diabetes", "Diabetes", "Type 2 Diabetes Mellitus", None, None, None, False, _ref_dt(-10, 12, 0), "MANUAL", "Patient History Record", "VERIFIED", "usr-sender"),
        # Anitha laterality conflict
        ("obs-ani-ks-scan", "pat-anitha", "enc-anitha", "LATERALITY", "kidney_stone", "Kidney Stone", "Left kidney stone 6mm", 6.0, "mm", "LEFT", False, _ref_dt(-1, 11, 0), "MANUAL", "CT Scan Report", "UNVERIFIED", "usr-receiver"),
        ("obs-ani-ks-note", "pat-anitha", "enc-anitha", "LATERALITY", "kidney_stone", "Kidney Stone", "Right kidney stone", None, None, "RIGHT", False, _ref_dt(0, 8, 30), "MANUAL", "Admission Note", "UNVERIFIED", "usr-receiver"),
    ]
    for oid, pid, eid, cat, code, label, vtext, vnum, unit, lat, neg, obs_dt, stype, slabel, vstatus, author in obs_seed:
        _ensure(
            db,
            Observation,
            oid,
            patient_id=pid,
            encounter_id=eid,
            category=cat,
            concept_code=code,
            concept_label=label,
            value_text=vtext,
            value_numeric=vnum,
            unit=unit,
            normalized_value=vnum,
            normalized_unit=unit,
            laterality=lat,
            negated=neg,
            observed_at_utc=utc_iso(obs_dt),
            source_type=stype,
            source_label=slabel,
            verification_status=vstatus,
            created_by_id=author,
            created_at_utc=utc_iso(obs_dt),
        )

    _ensure(
        db,
        ClinicalNote,
        "note-ravi-01",
        patient_id="pat-ravi",
        encounter_id="enc-ravi",
        note_type="PROGRESS",
        title="Rural Clinic Triage Note",
        body="Synthetic Case: Ravi Kumar, 56M, presents with chest pain, abnormal ECG noted, SpO2 88%, BP 90/60 mmHg, HR 124 bpm. Prior note listed BP 120/80 and Hb 12 g/dL, current blood test Hb 9 g/dL. History: Penicillin allergy, Type 2 Diabetes, Right kidney stone.",
        authored_by_id="usr-sender",
        authored_at_utc=utc_iso(_ref_dt(0, 9, 0)),
        created_at_utc=utc_iso(_ref_dt(0, 9, 0)),
    )

    # 9. Seeded Referral (Lakshmi — active SENT emergency case so receiving queue has realistic data)
    if db.get(Referral, "ref-seed-001") is None:
        db.add(
            Referral(
                id="ref-seed-001",
                referral_code="REF-2026-0001",
                patient_id="pat-lakshmi",
                encounter_id="enc-lakshmi",
                sending_hospital_id="hosp-rural-01",
                receiving_hospital_id="hosp-spec-b",
                required_department_code="CARDIOLOGY",
                required_care_level="SPECIALIST",
                required_bed_type="ICU",
                needs_emergency=True,
                needs_icu=True,
                needs_isolation=False,
                priority_suggested="CRITICAL",
                priority_final="CRITICAL",
                priority_reasons_json=json.dumps(["SpO2 89% (< 90% illustrative critical threshold)", "Abnormal ECG reported"]),
                missing_info_json=json.dumps([]),
                is_emergency_escalated=True,
                intake_snapshot_json=json.dumps(
                    {
                        "chief_complaint": "Shortness of breath with abnormal ECG",
                        "vitals": {"bp": "96/62", "spo2": 89, "hr": 118, "temp_c": 37.1, "rr": 26},
                        "history": ["Coronary Artery Disease"],
                        "medications": ["Aspirin 75 mg"],
                        "allergies": [],
                    }
                ),
                referral_summary="Synthetic Demo Referral: 64F with CAD, shortness of breath, SpO2 89%, abnormal ECG requiring specialist cardiology ICU evaluation.",
                treatment_given_so_far="Supplemental oxygen started (demo).",
                reason_for_referral="Requires specialist Cardiology & ICU capability unavailable at local centre.",
                state="SENT",
                approver_id="usr-sender",
                approved_at_utc=utc_iso(_ref_dt(0, 7, 30)),
                created_by_id="usr-sender",
                created_at_utc=utc_iso(_ref_dt(0, 7, 0)),
                updated_at_utc=utc_iso(_ref_dt(0, 7, 35)),
            )
        )
        db.add(
            ReferralEvent(
                id="rev-seed-001",
                referral_id="ref-seed-001",
                from_state=None,
                to_state="SENT",
                actor_id="usr-sender",
                actor_role="sending_clinician",
                hospital_id="hosp-rural-01",
                reason="Initial demo emergency referral sent to Hospital B",
                created_at_utc=utc_iso(_ref_dt(0, 7, 35)),
            )
        )

    # 10. Seeded PS-002 Demand Inputs (next 7 days for Hospital B — causes ICU & Isolation Watch/Shortage by Day 3-4!)
    demand_plan = [
        # (offset, bed_type, discharges, planned_adm, emergencies, isolation)
        (1, "GENERAL", 4, 3, 4, 0),
        (2, "GENERAL", 3, 4, 4, 0),
        (3, "GENERAL", 2, 5, 4, 0),
        (4, "GENERAL", 2, 6, 4, 0),
        (5, "GENERAL", 4, 3, 3, 0),
        (6, "GENERAL", 5, 2, 2, 0),
        (7, "GENERAL", 4, 2, 3, 0),
        # ICU: starts with 11 OCC + 1 RES + 1 CLEAN, 16 total (only 3 AVAIL now)
        (1, "ICU", 2, 2, 2, 0),
        (2, "ICU", 1, 2, 3, 0),
        (3, "ICU", 1, 3, 3, 0),
        (4, "ICU", 1, 4, 3, 0),
        (5, "ICU", 3, 2, 2, 0),
        (6, "ICU", 2, 1, 1, 0),
        (7, "ICU", 2, 1, 2, 0),
        # ISOLATION: 7 total, 4 OCC, 1 CLEAN, 2 AVAIL
        (1, "ISOLATION", 1, 0, 1, 1),
        (2, "ISOLATION", 0, 0, 0, 2),
        (3, "ISOLATION", 0, 0, 0, 2),
        (4, "ISOLATION", 1, 0, 0, 3),
        (5, "ISOLATION", 2, 0, 0, 1),
        (6, "ISOLATION", 1, 0, 0, 1),
        (7, "ISOLATION", 1, 0, 0, 1),
        # EMERGENCY: 10 total, 7 OCC, 1 MAINT, 2 AVAIL
        (1, "EMERGENCY", 2, 0, 3, 0),
        (2, "EMERGENCY", 2, 0, 3, 0),
        (3, "EMERGENCY", 2, 0, 4, 0),
        (4, "EMERGENCY", 2, 0, 3, 0),
        (5, "EMERGENCY", 3, 0, 2, 0),
        (6, "EMERGENCY", 2, 0, 2, 0),
        (7, "EMERGENCY", 2, 0, 2, 0),
        # PEDIATRIC & MATERNITY
        (1, "PEDIATRIC", 2, 1, 1, 0),
        (2, "PEDIATRIC", 1, 2, 1, 0),
        (3, "PEDIATRIC", 2, 1, 1, 0),
        (4, "PEDIATRIC", 2, 1, 1, 0),
        (5, "PEDIATRIC", 1, 1, 1, 0),
        (6, "PEDIATRIC", 2, 1, 0, 0),
        (7, "PEDIATRIC", 1, 1, 1, 0),
        (1, "MATERNITY", 1, 1, 1, 0),
        (2, "MATERNITY", 2, 1, 1, 0),
        (3, "MATERNITY", 1, 2, 0, 0),
        (4, "MATERNITY", 1, 1, 1, 0),
        (5, "MATERNITY", 2, 1, 0, 0),
        (6, "MATERNITY", 1, 1, 1, 0),
        (7, "MATERNITY", 1, 1, 1, 0),
    ]
    for offset, btype, dis, adm, emg, iso in demand_plan:
        tdate = (ref_date + timedelta(days=offset)).isoformat()
        existing = (
            db.query(DemandInput)
            .filter(
                DemandInput.hospital_id == "hosp-spec-b",
                DemandInput.bed_type == btype,
                DemandInput.target_date_iso == tdate,
            )
            .first()
        )
        if existing is None:
            db.add(
                DemandInput(
                    id=f"din-b-{btype.lower()}-{offset}",
                    hospital_id="hosp-spec-b",
                    bed_type=btype,
                    target_date_iso=tdate,
                    expected_discharges=dis,
                    planned_admissions=adm,
                    expected_emergencies=emg,
                    expected_isolation=iso,
                    notes="Deterministic synthetic demo planning input",
                    entered_by_id="usr-bedmgr",
                    updated_at_utc=now_iso,
                )
            )

    # 11. Capacity history (past 14 days for Hospital B trend chart)
    history_base = {
        "GENERAL": (45, 34, 2, 2),
        "ICU": (16, 9, 1, 1),
        "PEDIATRIC": (12, 8, 0, 1),
        "MATERNITY": (10, 7, 0, 1),
        "ISOLATION": (7, 3, 0, 1),
        "EMERGENCY": (10, 6, 0, 0),
    }
    for days_ago in range(14, 0, -1):
        sdate = (ref_date - timedelta(days=days_ago)).isoformat()
        for btype, (tot, base_occ, res, cln) in history_base.items():
            # Gentle upward ICU/General trend for realistic chart
            drift = (14 - days_ago) // 4 if btype in ("ICU", "GENERAL") else (days_ago % 2)
            occ = min(tot - res - cln - 1, base_occ + (drift % 3))
            avail = max(0, tot - occ - res - cln)
            cid = f"ch-b-{btype.lower()}-{days_ago:02d}"
            if db.get(CapacityHistory, cid) is None:
                db.add(
                    CapacityHistory(
                        id=cid,
                        hospital_id="hosp-spec-b",
                        bed_type=btype,
                        snapshot_date_iso=sdate,
                        total_beds=tot,
                        occupied=occ,
                        available=avail,
                        reserved=res,
                        cleaning=cln,
                    )
                )

    # 12. Seeded PS9 Discharge Plan for Suresh (enc-suresh)
    if db.get(DischargePlan, "dpl-suresh") is None:
        db.add(
            DischargePlan(
                id="dpl-suresh",
                encounter_id="enc-suresh",
                patient_id="pat-suresh",
                hospital_id="hosp-spec-b",
                status="IN_PROGRESS",
                expected_discharge_date=ref_date.isoformat(),
                investigations_confirmed=False,
                medications_confirmed=False,
                instructions_reviewed=False,
                followup_required=True,
                checklist_json=json.dumps(
                    {
                        "identity_verified": False,
                        "warning_signs_explained": False,
                        "discharge_documents_ready": False,
                    }
                ),
                updated_at_utc=now_iso,
            )
        )
        db.flush()
        db.add(
            DischargeInvestigation(
                id="dinv-suresh-1",
                discharge_plan_id="dpl-suresh",
                name="Follow-up Chest X-Ray",
                category="IMAGING",
                is_required=True,
                status="COMPLETED",
                priority="HIGH",
                requested_date_iso=(ref_date - timedelta(days=1)).isoformat(),
                result_summary="Improving bilateral consolidation; synthetic demo finding.",
                updated_by_id="usr-receiver",
                updated_at_utc=now_iso,
            )
        )
        db.flush()
        db.add(
            DischargeInvestigation(
                id="dinv-suresh-2",
                discharge_plan_id="dpl-suresh",
                name="Repeat CBC & CRP",
                category="LAB",
                is_required=True,
                status="PENDING",
                priority="HIGH",
                requested_date_iso=ref_date.isoformat(),
                notes="Awaiting morning sample verification before finalizing discharge.",
                updated_by_id="usr-receiver",
                updated_at_utc=now_iso,
            )
        )
        db.flush()
        db.add(
            MedicationPlanItem(
                id="med-suresh-1",
                discharge_plan_id="dpl-suresh",
                medicine_name="Azithromycin",
                dose="500 mg",
                frequency="Once daily",
                timing="After food",
                duration="3 days",
                action="CONTINUE",
                patient_instructions="Complete full prescribed course after breakfast.",
                sort_order=1,
                created_by_id="usr-receiver",
                updated_at_utc=now_iso,
            )
        )

    # 13. Seeded PS10 Infection Events & Procedures (3 distinct patients in Ward G-2 within 48h + unrelated controls)
    procedures_seed = [
        ("proc-kiran-1", "hosp-spec-b", "ward-b-g2", "pat-kiran", "enc-kiran", "IV_LINE", "Peripheral IV Cannulation", _ref_dt(-2, 10, 0), "NEEDS_INVESTIGATION"),
        ("proc-meena-1", "hosp-spec-b", "ward-b-g2", "pat-meena", "enc-meena", "IV_LINE", "Peripheral IV Cannulation", _ref_dt(-1, 14, 0), "NEEDS_INVESTIGATION"),
        ("proc-prakash-1", "hosp-spec-b", "ward-b-g2", "pat-prakash", "enc-prakash", "IV_LINE", "Peripheral IV Cannulation", _ref_dt(-1, 9, 0), "NOT_FLAGGED"),
        ("proc-padma-1", "hosp-spec-b", "ward-b-g1", "pat-padma", "enc-padma", "ROUTINE", "Routine Blood Draw", _ref_dt(-1, 8, 0), "NOT_FLAGGED"),
    ]
    for pr_id, hid, wid, pid, eid, pcat, pname, pdt, rstat in procedures_seed:
        _ensure(
            db,
            ClinicalProcedure,
            pr_id,
            hospital_id=hid,
            ward_id=wid,
            patient_id=pid,
            encounter_id=eid,
            procedure_category=pcat,
            procedure_name=pname,
            performed_at_utc=utc_iso(pdt),
            performer_synthetic="Ward Nursing Team (Demo)",
            review_status=rstat,
        )

    inf_events_seed = [
        ("ie-g2-kiran", "hosp-spec-b", "ward-b-g2", "pat-kiran", "enc-kiran", "ev-kiran-fever-d1", "FEVER_CLUSTER", "HIGH", "Fever 39.1 C within 24h of IV cannulation (synthetic)", _ref_dt(-1, 8, 0)),
        ("ie-g2-meena", "hosp-spec-b", "ward-b-g2", "pat-meena", "enc-meena", "ev-meena-fever-d1", "FEVER_CLUSTER", "HIGH", "Fever 38.9 C with chills in Ward G-2 (synthetic)", _ref_dt(0, 2, 0)),
        ("ie-g2-prakash", "hosp-spec-b", "ward-b-g2", "pat-prakash", "enc-prakash", "ev-prakash-fever-d0", "FEVER_CLUSTER", "MODERATE", "New fever spike 38.7 C in Ward G-2 (synthetic)", _ref_dt(0, 6, 30)),
        # Unrelated control in a different ward & category (must NOT merge with G-2 cluster!)
        ("ie-g1-padma", "hosp-spec-b", "ward-b-g1", "pat-padma", "enc-padma", "ev-padma-gi-d0", "GI_DIARRHEA", "LOW", "Isolated mild GI upset in Ward G-1 (control event)", _ref_dt(0, 5, 0)),
        # Historical baseline events for trend chart
        ("ie-hist-1", "hosp-spec-b", "ward-b-icu", "pat-harish", "enc-harish", "ev-harish-resp-d5", "RESPIRATORY", "MODERATE", "Mild cough note (synthetic baseline)", _ref_dt(-5, 11, 0)),
        ("ie-hist-2", "hosp-spec-b", "ward-b-ped", "pat-divya", "enc-divya", "ev-divya-resp-d4", "RESPIRATORY", "LOW", "Viral wheeze admission (synthetic baseline)", _ref_dt(-4, 15, 0)),
    ]
    for ie_id, hid, wid, pid, eid, ekey, cat, sev, summ, edt in inf_events_seed:
        _ensure(
            db,
            InfectionEvent,
            ie_id,
            hospital_id=hid,
            ward_id=wid,
            patient_id=pid,
            encounter_id=eid,
            event_key=ekey,
            category=cat,
            severity=sev,
            summary=summ,
            occurred_at_utc=utc_iso(edt),
            review_status="NEEDS_REVIEW" if wid == "ward-b-g2" else "REVIEWED",
            review_decision=None if wid == "ward-b-g2" else "NO_CONCERN",
            created_at_utc=utc_iso(edt),
        )

    # 14. CR-02..CR-05 Synthetic Fictional Records (Registrations, Doctor Directory, Ambulances, Emergency Cases, Notifications)
    # NOTE: All phone numbers use strictly fictional non-dialable 00000 prefixes.
    doc_dir_seed = [
        ("docd-demo-101", "Dr. Kavya Rao", "+91-00000-00301", "kavya.rao@demo.careiq.local", "MBBS, MD (Internal Medicine)", "General Medicine", "DEMO-TSMC-1001", "Academic Demo Council", "hosp-rural-01", "Nalgonda Rural Health Centre (Demo)", "GENERAL", 8, "Sector 1, Demo Rural Block", "Nalgonda", "Telangana", "AVAILABLE"),
        ("docd-demo-102", "Dr. Arjun Nair", "+91-00000-00302", "arjun.nair@demo.careiq.local", "MBBS, MD, DM (Cardiology)", "Cardiology", "DEMO-TSMC-1002", "Academic Demo Council", "hosp-spec-b", "Regional Cardiac & Specialist Hospital B (Demo)", "CARDIOLOGY", 14, "Medical Hub Avenue, Demo City", "Nalgonda", "Telangana", "ON_CALL"),
        ("docd-demo-103", "Dr. Vikram Patel", "+91-00000-00303", "vikram.patel@demo.careiq.local", "MBBS, MD (Emergency Medicine)", "Emergency Medicine", "DEMO-TSMC-1003", "Academic Demo Council", "hosp-dist-a", "District General Hospital A (Demo)", "EMERGENCY", 10, "Ring Road, Demo City", "Nalgonda", "Telangana", "AVAILABLE"),
        ("docd-demo-104", "Dr. Neha Menon", "+91-00000-00304", "neha.menon@demo.careiq.local", "MBBS, MD (Microbiology)", "Infection Control", "DEMO-TSMC-1004", "Academic Demo Council", "hosp-spec-b", "Regional Cardiac & Specialist Hospital B (Demo)", "ISOLATION", 9, "Medical Hub Avenue, Demo City", "Nalgonda", "Telangana", "AVAILABLE"),
    ]
    for did, fname, phone, email, qual, spec, regno, council, hid, hname, dept, exp, addr, city, state, avail in doc_dir_seed:
        _ensure(
            db,
            DoctorDirectory,
            did,
            full_name=fname,
            mobile_number=phone,
            email=email,
            qualification=qual,
            specialization=spec,
            medical_registration_number=regno,
            registration_council=council,
            hospital_id=hid,
            hospital_or_clinic_name=hname,
            department=dept,
            years_experience=exp,
            professional_address=addr,
            city=city,
            state=state,
            availability_status=avail,
            availability_notes="Synthetic academic demo availability",
            last_availability_update_utc=now_iso,
            is_active=True,
            verification_status="ADMIN_REVIEWED_ACADEMIC",
            created_at_utc=now_iso,
            updated_at_utc=now_iso,
        )
    counts["doctor_directory"] = len(doc_dir_seed)

    pat_regs_seed = [
        ("preg-demo-01", "CREG-PAT-2026-0001", "Ananya Reddy (Demo)", "1992-05-14", 34, "F", "+91-00000-00201", "ananya.demo@example.invalid", "12 Sample Lane, Fictional Nagar", "Nalgonda", "Nalgonda", "Telangana", "508001", "hosp-spec-b", "Ramesh Reddy (Demo)", "+91-00000-00201", "General Consultation Request", "Intermittent fatigue for 1 week (synthetic)", "PENDING_REVIEW", _ref_dt(0, 7, 15)),
        ("preg-demo-02", "CREG-PAT-2026-0002", "Rohan Reddy (Demo — Shared Family Phone)", "2018-09-20", 8, "M", "+91-00000-00201", None, "12 Sample Lane, Fictional Nagar", "Nalgonda", "Nalgonda", "Telangana", "508001", "hosp-spec-b", "Ananya Reddy (Demo)", "+91-00000-00201", "Pediatric Review Request", "Mild cough and seasonal cold (synthetic)", "UNDER_REVIEW", _ref_dt(0, 8, 5)),
    ]
    for pid, rcode, fname, dob, age, gen, mob, email, addr, city, dist, st, pin, phid, ecname, ecnum, purp, conc, status, cdt in pat_regs_seed:
        _ensure(
            db,
            PatientRegistration,
            pid,
            reference_code=rcode,
            full_name=fname,
            dob_iso=dob,
            age=age,
            gender=gen,
            mobile_number=mob,
            email=email,
            address=addr,
            city_or_village=city,
            district=dist,
            state=st,
            pin_code=pin,
            preferred_hospital_id=phid,
            emergency_contact_name=ecname,
            emergency_contact_number=ecnum,
            registration_purpose=purp,
            brief_health_concern=conc,
            status=status,
            created_at_utc=utc_iso(cdt),
            updated_at_utc=utc_iso(cdt),
        )
        _ensure(
            db,
            ConsentRecord,
            f"con-{pid}",
            subject_type="PATIENT_REG",
            subject_id=pid,
            consent_version="1.0-academic",
            privacy_acknowledged=True,
            emergency_disclaimer_acknowledged=False,
            created_at_utc=utc_iso(cdt),
        )
    counts["patient_registrations"] = len(pat_regs_seed)

    doc_regs_seed = [
        ("dreg-demo-01", "CREG-DOC-2026-0001", "Dr. Siddharth Verma (Demo)", "+91-00000-00311", "siddharth.demo@example.invalid", "Hyderabad", "Telangana", "MBBS, MD (Pulmonology)", "Pulmonology", "DEMO-TSMC-2001", "Academic Demo Council", "Metro Community Hospital C (Demo)", "GENERAL", 7, "East Highway Demo Clinic", "Weekday mornings 09:00–13:00 (demo)", "PENDING_VERIFICATION", _ref_dt(0, 6, 40)),
        ("dreg-demo-02", "CREG-DOC-2026-0002", "Dr. Meera Iyer (Demo)", "+91-00000-00312", "meera.demo@example.invalid", "Nalgonda", "Telangana", "MBBS, DGO", "Obstetrics & Gynecology", "DEMO-TSMC-2002", "Academic Demo Council", "District General Hospital A (Demo)", "MATERNITY", 11, "Demo Ring Road Health Block", "On-call rotation (demo)", "ADDITIONAL_INFO_REQUIRED", _ref_dt(-1, 16, 15)),
    ]
    for drid, rcode, fname, mob, email, city, st, qual, spec, regno, council, hname, dept, exp, addr, anotes, status, cdt in doc_regs_seed:
        _ensure(
            db,
            DoctorRegistration,
            drid,
            reference_code=rcode,
            full_name=fname,
            mobile_number=mob,
            email=email,
            city=city,
            state=st,
            qualification=qual,
            specialization=spec,
            medical_registration_number=regno,
            registration_council=council,
            hospital_or_clinic_name=hname,
            department=dept,
            years_experience=exp,
            professional_address=addr,
            availability_notes=anotes,
            status=status,
            verification_notes="Awaiting academic admin review of registration number" if status == "ADDITIONAL_INFO_REQUIRED" else None,
            created_at_utc=utc_iso(cdt),
            updated_at_utc=utc_iso(cdt),
        )
        _ensure(
            db,
            ConsentRecord,
            f"con-{drid}",
            subject_type="DOCTOR_REG",
            subject_id=drid,
            consent_version="1.0-academic",
            privacy_acknowledged=True,
            emergency_disclaimer_acknowledged=False,
            created_at_utc=utc_iso(cdt),
        )
    counts["doctor_registrations"] = len(doc_regs_seed)

    ambulances_seed = [
        ("amb-demo-101", "AMB-DRV-101", "Srinivas Rao (Fictional Demo)", "+91-00000-00101", "+91-00000-00111", "TS-00-DEMO-101", "CareIQ Demo Fleet", "hosp-spec-b", "Central Hub & Ward Zone", "Nalgonda", "ALS", "AVAILABLE", True, True, "Authorized for public academic demo listing."),
        ("amb-demo-102", "AMB-DRV-102", "Venkatesh K (Fictional Demo)", "+91-00000-00102", None, "TS-00-DEMO-102", "CareIQ Demo Fleet", "hosp-dist-a", "Ring Road & Rural Highway", "Nalgonda", "BLS", "AVAILABLE", True, True, "Authorized for public academic demo listing."),
        ("amb-demo-103", "AMB-DRV-103", "Farhan Ali (Fictional Demo)", "+91-00000-00103", None, "TS-00-DEMO-103", "Regional Demo EMS", "hosp-spec-b", "Cardiac & Inter-Hospital Corridor", "Nalgonda", "CRITICAL_CARE", "AVAILABLE", False, True, "Private driver contact — admin directory only."),
        ("amb-demo-104", "AMB-DRV-104", "Pradeep Kumar (Fictional Demo)", "+91-00000-00104", None, "TS-00-DEMO-104", "Rural Shuttle Demo", "hosp-rural-01", "Sector 1 Rural Villages", "Nalgonda", "PATIENT_TRANSPORT", "UNDER_MAINTENANCE", False, True, "Scheduled routine brake check (synthetic)."),
        ("amb-demo-105", "AMB-DRV-105", "Raju Naik (Fictional Demo)", "+91-00000-00105", None, "TS-00-DEMO-105", "District Demo Reserve", "hosp-dist-c", "East Highway", "Nalgonda", "OTHER", "UNKNOWN", False, True, "Status last verified over 24h ago (demo)."),
    ]
    for aid, dcode, dname, p1, p2, vreg, prov, hid, area, city, atype, astat, pub, active, notes in ambulances_seed:
        _ensure(
            db,
            Ambulance,
            aid,
            driver_code=dcode,
            driver_name=dname,
            primary_phone=p1,
            alt_phone=p2,
            vehicle_reg_no=vreg,
            service_provider=prov,
            hospital_id=hid,
            service_area=area,
            city_or_district=city,
            ambulance_type=atype,
            availability_status=astat,
            is_publicly_listed=pub,
            is_active=active,
            is_synthetic_demo=True,
            admin_notes=notes,
            last_availability_update_utc=utc_iso(_ref_dt(-1, 14, 0)) if astat == "UNKNOWN" else utc_iso(_ref_dt(0, 9, 30)),
            created_at_utc=now_iso,
            updated_at_utc=now_iso,
        )
    counts["ambulances"] = len(ambulances_seed)

    emg_seed = [
        ("emg-demo-01", "EMG-2026-0001", "PUBLIC_REQUEST", None, "Lakshmi Devi (Demo)", "+91-00000-00401", "PHONE", "Demo Market Crossroad, Sector 2", "Sudden dizziness and shortness of breath (synthetic emergency request)", "CRITICAL", "HIGH", None, None, None, "CREATED", _ref_dt(0, 9, 25)),
        ("emg-demo-02", "EMG-2026-0002", "ADMIN_CREATED", "pat-ravi", "Nalgonda Rural Health Centre (Demo)", "+91-00000-00402", "PHONE", "RHC-01 Observation Ward", "Acute chest discomfort with elevated troponin — escalated for specialist evaluation (synthetic)", "CRITICAL", "HIGH", "HIGH", "Dr. Kavya Rao", "hosp-spec-b", "UNDER_REVIEW", _ref_dt(0, 8, 50)),
    ]
    for eid, code, src, patid, reqn, phone, method, loc, conc, urg, sysp, clinp, cname, dhid, status, cdt in emg_seed:
        _ensure(
            db,
            EmergencyCase,
            eid,
            case_code=code,
            source_type=src,
            patient_id=patid,
            requester_name=reqn,
            contact_number=phone,
            preferred_contact_method=method,
            location_text=loc,
            reported_concern=conc,
            reported_urgency=urg,
            system_suggested_priority=sysp,
            clinician_reviewed_priority=clinp,
            responsible_clinician_name=cname,
            destination_hospital_id=dhid,
            status=status,
            last_note="Initial synthetic demonstration entry." if status == "CREATED" else "Awaiting ambulance assignment decision (demo).",
            created_at_utc=utc_iso(cdt),
            updated_at_utc=utc_iso(cdt),
        )
        _ensure(
            db,
            EmergencyStatusHistory,
            f"esh-{eid}-init",
            emergency_case_id=eid,
            from_status=None,
            to_status="CREATED",
            actor_admin_id="usr-admin" if src == "ADMIN_CREATED" else None,
            responsible_clinician_name=cname,
            notes="Case opened (synthetic demo seed).",
            created_at_utc=utc_iso(cdt),
        )
        if status == "UNDER_REVIEW":
            _ensure(
                db,
                EmergencyStatusHistory,
                f"esh-{eid}-rev",
                emergency_case_id=eid,
                from_status="CREATED",
                to_status="UNDER_REVIEW",
                actor_admin_id="usr-admin",
                responsible_clinician_name=cname,
                notes="Admin logged clinical review initiated on behalf of Dr. Kavya Rao.",
                created_at_utc=utc_iso(cdt + timedelta(minutes=5)),
            )
        if src == "PUBLIC_REQUEST":
            _ensure(
                db,
                ConsentRecord,
                f"con-{eid}",
                subject_type="EMERGENCY_REQ",
                subject_id=eid,
                consent_version="1.0-academic",
                privacy_acknowledged=True,
                emergency_disclaimer_acknowledged=True,
                created_at_utc=utc_iso(cdt),
            )
    counts["emergency_cases"] = len(emg_seed)

    notifs_seed = [
        ("ntf-demo-01", "EMERGENCY_CASE", "CRITICAL", "New Public Emergency Request: EMG-2026-0001", "Lakshmi Devi (Demo) reported sudden dizziness and shortness of breath. Human review required.", "emergency_case", "emg-demo-01", "/admin/emergency", False, _ref_dt(0, 9, 25)),
        ("ntf-demo-02", "PATIENT_REGISTRATION", "INFO", "Pending Patient Registration: CREG-PAT-2026-0001", "Ananya Reddy (Demo) submitted a public patient registration awaiting admin review.", "patient_registration", "preg-demo-01", "/admin/registrations/patients", False, _ref_dt(0, 7, 15)),
        ("ntf-demo-03", "DOCTOR_REGISTRATION", "WARNING", "Doctor Verification Pending: CREG-DOC-2026-0001", "Dr. Siddharth Verma (Demo) submitted credentials for academic directory review.", "doctor_registration", "dreg-demo-01", "/admin/registrations/doctors", False, _ref_dt(0, 6, 40)),
        ("ntf-demo-04", "INFECTION", "URGENT", "Ward G-2 Fever Cluster Monitoring", "3 distinct synthetic patient fever events detected in Ward G-2 within 48h window.", "ward", "ward-b-g2", "/admin/infection", False, _ref_dt(0, 6, 35)),
    ]
    for nid, cat, sev, title, msg, etype, eid, aurl, read, cdt in notifs_seed:
        _ensure(
            db,
            Notification,
            nid,
            category=cat,
            severity=sev,
            title=title,
            message=msg,
            entity_type=etype,
            entity_id=eid,
            action_url=aurl,
            is_read=read,
            created_at_utc=utc_iso(cdt),
        )
    counts["notifications"] = len(notifs_seed)

    record_audit_event(
        db,
        entity_type="system",
        entity_id="demo-seed",
        event_type="SEED_VERIFIED",
        actor_id="usr-admin",
        actor_role="admin",
        hospital_id="hosp-spec-b",
        reason="Deterministic synthetic demo seed completed idempotently (CR-02..CR-05)",
        diff=counts,
    )
    db.commit()
    return counts


def main() -> None:
    settings = get_settings()
    settings.ensure_runtime_dirs()
    init_db_runtime(settings.database_url)
    factory = get_session_factory()
    with factory() as db:
        counts = seed_database(db)
        print("CareIQ synthetic demo seed completed:", json.dumps(counts))


if __name__ == "__main__":
    main()

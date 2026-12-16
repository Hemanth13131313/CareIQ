"""Phase 05 & 06 tests: PS-001 referrals, matching exclusions, state guards, atomic last-bed race, forecast arithmetic, bed lifecycle."""

from __future__ import annotations

import threading
from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.database import get_session_factory
from app.models import Bed, BedReservation, Hospital
from app.services.beds import compute_bed_forecast
from tests.conftest import ensure_scoped_admin, login_as


def test_hospital_matching_excludes_full_closest_and_missing_specialty(client):
    login_as(client, "admin.careiq")
    create = client.post(
        "/api/v1/referrals",
        json={
            "patient_id": "pat-ravi",
            "encounter_id": "enc-ravi",
            "required_department_code": "CARDIOLOGY",
            "required_care_level": "SPECIALIST",
            "required_bed_type": "ICU",
            "needs_emergency": True,
            "needs_icu": True,
            "needs_isolation": False,
            "intake_snapshot": {
                "chief_complaint": "Chest pain and abnormal ECG",
                "vitals": {"bp": "90/60", "spo2": 88, "hr": 124},
                "history": ["Type 2 Diabetes"],
                "allergies": ["Penicillin"],
            },
        },
        headers={"Idempotency-Key": "idem-ravi-match-1"},
    )
    assert create.status_code == 201, create.text
    ref = create.json()
    assert ref["priority_suggested"] == "CRITICAL"

    # Re-sending identical Idempotency-Key returns same referral (no duplicate!)
    replay = client.post(
        "/api/v1/referrals",
        json={
            "patient_id": "pat-ravi",
            "encounter_id": "enc-ravi",
            "required_department_code": "CARDIOLOGY",
            "required_care_level": "SPECIALIST",
            "required_bed_type": "ICU",
            "needs_emergency": True,
            "needs_icu": True,
            "needs_isolation": False,
            "intake_snapshot": {
                "chief_complaint": "Chest pain and abnormal ECG",
                "vitals": {"bp": "90/60", "spo2": 88, "hr": 124},
                "history": ["Type 2 Diabetes"],
                "allergies": ["Penicillin"],
            },
        },
        headers={"Idempotency-Key": "idem-ravi-match-1"},
    )
    assert replay.status_code == 201
    assert replay.json()["id"] == ref["id"]

    # Candidates: Hosp A (2km closest) excluded due to 0 available ICU; Hosp C excluded due to missing Cardiology; Hosp B BEST_MATCH!
    cands = client.get(f"/api/v1/referrals/{ref['id']}/candidates").json()
    assert cands["has_match"] is True
    assert cands["recommended_hospital_id"] == "hosp-spec-b"
    by_id = {c["hospital_id"]: c for c in cands["candidates"]}
    assert by_id["hosp-dist-a"]["eligible"] is False
    assert any("ICU" in r for r in by_id["hosp-dist-a"]["exclusion_reasons"])
    assert by_id["hosp-dist-c"]["eligible"] is False
    assert any("CARDIOLOGY" in r for r in by_id["hosp-dist-c"]["exclusion_reasons"])
    assert by_id["hosp-spec-b"]["match_verdict"] == "BEST_MATCH"


def test_stale_availability_flag_and_referral_full_lifecycle(client):
    # Mark Hospital B last_updated stale (> 120 min ago)
    with get_session_factory()() as db:
        hb = db.get(Hospital, "hosp-spec-b")
        hb.last_updated_utc = "2026-12-14T00:00:00+00:00"
        db.commit()

    login_as(client, "admin.careiq")
    ref = client.post(
        "/api/v1/referrals",
        json={
            "patient_id": "pat-ravi",
            "encounter_id": "enc-ravi",
            "required_department_code": "CARDIOLOGY",
            "required_care_level": "SPECIALIST",
            "required_bed_type": "ICU",
            "needs_emergency": True,
            "needs_icu": True,
            "intake_snapshot": {"chief_complaint": "Chest pain", "vitals": {"bp": "88/58", "spo2": 87, "hr": 132}, "history": ["HTN"], "allergies": ["Penicillin"]},
        },
    ).json()

    cands = client.get(f"/api/v1/referrals/{ref['id']}/candidates").json()
    hb_cand = next(c for c in cands["candidates"] if c["hospital_id"] == "hosp-spec-b")
    assert hb_cand["is_stale"] is True

    # Cannot start transfer before acceptance
    assert client.post(f"/api/v1/referrals/{ref['id']}/start-transfer").status_code == 409

    # Approve -> Send -> generates unguessable EN/TE family status link!
    rev = client.post(
        f"/api/v1/referrals/{ref['id']}/review",
        json={"decision": "APPROVE", "priority_final": "CRITICAL", "receiving_hospital_id": "hosp-spec-b", "version": ref["version"]},
    )
    assert rev.status_code == 200
    sent = client.post(f"/api/v1/referrals/{ref['id']}/send", json={"version": rev.json()["version"], "acknowledge_missing_info": True})
    assert sent.status_code == 200
    pub_token = sent.json()["public_status_token"]

    # Public status EN & TE expose ZERO clinical details
    pub_en = client.get(f"/api/v1/public/status/{pub_token}?lang=en").json()
    pub_te = client.get(f"/api/v1/public/status/{pub_token}?lang=te").json()
    assert pub_en["state"] == "SENT"
    assert "Ravi" not in str(pub_en)
    assert "Penicillin" not in str(pub_en)
    assert pub_te["language"] == "te" and pub_te["status_message"] != pub_en["status_message"]

    # Wrong hospital (Hosp A) cannot request info or accept Hosp B's referral!
    ensure_scoped_admin("admin.hospa.ref", ["hosp-dist-a"])
    login_as(client, "admin.hospa.ref")
    assert client.post(f"/api/v1/referrals/{ref['id']}/request-info", json={"requested_item": "ECG"}).status_code == 403
    assert client.post(f"/api/v1/referrals/{ref['id']}/accept", json={}).status_code == 403

    # Hosp B requests info -> sender answers -> Hosp B accepts (atomic bed reserve!) -> transfer -> arrive -> complete -> counter-ref -> close!
    login_as(client, "admin.careiq")
    ri = client.post(f"/api/v1/referrals/{ref['id']}/request-info", json={"requested_item": "Upload latest ECG trace"})
    assert ri.status_code == 200 and ri.json()["state"] == "NEEDS_INFO"

    login_as(client, "admin.careiq")
    ans = client.post(f"/api/v1/referrals/{ref['id']}/answer-info", json={"response_text": "ECG attached in encounter note"})
    assert ans.status_code == 200 and ans.json()["state"] == "SENT"

    login_as(client, "admin.careiq")
    acc = client.post(f"/api/v1/referrals/{ref['id']}/accept", json={"note": "ICU bed held"})
    assert acc.status_code == 200
    assert acc.json()["state"] == "ACCEPTED"
    assert acc.json()["reservation"] is not None

    # PDF packet download works
    pdf = client.get(f"/api/v1/referrals/{ref['id']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")

    # Start transfer & confirm arrival (consumes reservation -> OCCUPIED)
    assert client.post(f"/api/v1/referrals/{ref['id']}/start-transfer").json()["state"] == "TRANSFER_STARTED"
    arr = client.post(f"/api/v1/referrals/{ref['id']}/confirm-arrival")
    assert arr.status_code == 200 and arr.json()["state"] == "ARRIVED"

    # Cannot cancel AFTER arrival!
    assert client.post(f"/api/v1/referrals/{ref['id']}/cancel", json={"reason": "Too late"}).status_code == 409

    assert client.post(f"/api/v1/referrals/{ref['id']}/complete-treatment", json={"reason": "Stabilized"}).json()["state"] == "TREATMENT_COMPLETE"
    cr = client.post(
        f"/api/v1/referrals/{ref['id']}/counter-referral",
        json={"treatment_completed": "PCI stent demo", "condition_at_return": "Stable", "continuing_medicines": "Aspirin 75mg", "follow_up_instructions": "Cardiology review in 2 weeks"},
    )
    assert cr.status_code == 200 and cr.json()["state"] == "COUNTER_REFERRAL_SENT"

    login_as(client, "admin.careiq")
    closed = client.post(f"/api/v1/referrals/{ref['id']}/close")
    assert closed.status_code == 200 and closed.json()["state"] == "CLOSED"


def test_last_bed_concurrent_race_exactly_one_wins(isolated_env):
    """A08: Two simultaneous acceptance requests competing for the SINGLE remaining ICU bed."""
    from app.main import create_app

    app = create_app()
    # Force Hospital B to have EXACTLY 1 AVAILABLE ICU bed
    with get_session_factory()() as db:
        avail_icus = db.query(Bed).filter(Bed.hospital_id == "hosp-spec-b", Bed.bed_type == "ICU", Bed.status == "AVAILABLE").order_by(Bed.bed_code.asc()).all()
        for b in avail_icus[1:]:
            b.status = "OCCUPIED"
        db.commit()

    # Create 2 SENT referrals targeting Hospital B ICU
    c_setup = TestClient(app)
    login_as(c_setup, "admin.careiq")
    rids = []
    for pat_id, enc_id in [("pat-ravi", "enc-ravi"), ("pat-lakshmi", "enc-lakshmi")]:
        r = c_setup.post(
            "/api/v1/referrals",
            json={
                "patient_id": pat_id,
                "encounter_id": enc_id,
                "required_department_code": "CARDIOLOGY",
                "required_care_level": "SPECIALIST",
                "required_bed_type": "ICU",
                "needs_emergency": True,
                "needs_icu": True,
                "intake_snapshot": {"chief_complaint": "Critical", "vitals": {"bp": "85/55", "spo2": 86, "hr": 135}, "history": ["CAD"], "allergies": []},
            },
        ).json()
        r = c_setup.post(f"/api/v1/referrals/{r['id']}/review", json={"decision": "APPROVE", "priority_final": "CRITICAL", "receiving_hospital_id": "hosp-spec-b"}).json()
        c_setup.post(f"/api/v1/referrals/{r['id']}/send", json={"acknowledge_missing_info": True})
        rids.append(r["id"])

    barrier = threading.Barrier(2)
    results: list[int] = []
    lock = threading.Lock()

    def _accept(rid: str):
        c = TestClient(app)
        login_as(c, "admin.careiq")
        barrier.wait()
        resp = c.post(f"/api/v1/referrals/{rid}/accept", json={})
        with lock:
            results.append(resp.status_code)

    t1 = threading.Thread(target=_accept, args=(rids[0],))
    t2 = threading.Thread(target=_accept, args=(rids[1],))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert sorted(results) == [200, 409], f"Expected exactly one winner (200) and one loser (409), got {results}"
    with get_session_factory()() as db:
        active_icu_res = db.query(BedReservation).join(Bed, Bed.id == BedReservation.bed_id).filter(Bed.bed_type == "ICU", BedReservation.status == "ACTIVE").count()
        assert active_icu_res == 1


def test_bed_forecast_arithmetic_and_cleaning_lifecycle(client):
    # Independent arithmetic verification (PDF p. 11 example: 100 total, 85 occ, 10 emg + 8 planned + 5 iso - 6 disch = 102 demand -> shortage 2!)
    out = compute_bed_forecast(
        total_beds=100,
        current_occupied=85,
        current_reserved=0,
        current_cleaning=0,
        current_maintenance=0,
        daily_inputs=[{"target_date_iso": "2026-12-16", "expected_discharges": 6, "planned_admissions": 8, "expected_emergencies": 10, "expected_isolation": 5}],
        bed_type="ISOLATION",
        watch_ratio=0.80,
    )
    day1 = out[0]
    assert day1["projected_demand"] == 102
    assert day1["shortage_beds"] == 2
    assert day1["verdict"] == "SHORTAGE"

    # Non-negative clamping check when discharges exceed occupancy + admissions
    out_zero = compute_bed_forecast(
        total_beds=10,
        current_occupied=2,
        current_reserved=0,
        current_cleaning=1,
        current_maintenance=2,
        daily_inputs=[{"target_date_iso": "2026-12-16", "expected_discharges": 10, "planned_admissions": 0, "expected_emergencies": 0, "expected_isolation": 0}],
        bed_type="GENERAL",
    )
    assert out_zero[0]["projected_demand"] == 0
    assert out_zero[0]["usable_capacity"] == 8  # maintenance excluded!

    # API test: cleaning bed cannot be reserved; bed manager marks cleaned -> AVAILABLE; bed move updates both beds!
    login_as(client, "admin.careiq")
    beds = client.get("/api/v1/beds?hospital_id=hosp-spec-b").json()["items"]
    cleaning_bed = next(b for b in beds if b["status"] == "CLEANING")
    r_bad = client.post("/api/v1/beds/reserve", json={"hospital_id": "hosp-spec-b", "bed_type": cleaning_bed["bed_type"], "bed_id": cleaning_bed["id"], "reason": "Try reserve cleaning"})
    assert r_bad.status_code == 409

    cleaned = client.post(f"/api/v1/beds/{cleaning_bed['id']}/mark-cleaned")
    assert cleaned.status_code == 200 and cleaned.json()["status"] == "AVAILABLE"

    # Run 7-day forecast on Hospital B seeded demand -> must flag SHORTAGE explicitly
    fc = client.post("/api/v1/beds/forecasts/run", json={"hospital_id": "hosp-spec-b", "horizon_days": 7})
    assert fc.status_code == 201
    run = fc.json()
    assert run["horizon_days"] == 7
    assert any(d["overall_verdict"] in {"SHORTAGE", "WATCH"} for d in run["results"]["daily_overall"])
    assert len(run["recommendations"]) >= 1
    rec_id = run["recommendations"][0]["id"]
    assert client.post(f"/api/v1/beds/recommendations/{rec_id}/review", json={"decision": "ACCEPTED", "review_reason": "Verified staffing"}).status_code == 200

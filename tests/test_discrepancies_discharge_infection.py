"""Phases 07, 08, 09 tests: PS-003 discrepancies/allergy/Before You Act, PS9 discharge guards/PDF/bed cleaning, PS10 clusters/dedup."""

from __future__ import annotations

from app.core.database import get_session_factory
from app.models import Bed, Encounter, Observation
from tests.conftest import login_as


def test_ps003_discrepancy_allergy_units_laterality_and_non_destructive_correction(client):
    login_as(client, "admin.careiq")
    # Run detection on seeded Ravi (BP 90/60 vs 120/80 older, Hb 9 vs 12, Penicillin allergy vs Amoxicillin!)
    res = client.post("/api/v1/patients/pat-ravi/discrepancies/run")
    assert res.status_code == 200
    body = res.json()
    types = {d["discrepancy_type"] for d in body["items"]}
    assert "ALLERGY_CONCERN" in types
    assert "LAB_VALUE" in types
    assert body["record_health"]["status"] == "ATTENTION_REQUIRED"
    assert body["record_health"]["before_you_act_blocked"] is True

    # Before You Act endpoint flags blocker
    bya = client.post("/api/v1/patients/pat-ravi/before-you-act").json()
    assert bya["blocked"] is True

    # Correct Hemoglobin discrepancy — original observations stay UNMODIFIED!
    hb_disc = next(d for d in body["items"] if d["discrepancy_type"] == "LAB_VALUE" and d["concept_code"] == "hemoglobin")
    with get_session_factory()() as db:
        orig_count = db.query(Observation).filter(Observation.patient_id == "pat-ravi").count()

    corr = client.post(
        f"/api/v1/discrepancies/{hb_disc['id']}/review",
        json={"decision": "CORRECT", "reason": "Confirmed fresh blood draw 9.0 g/dL", "corrected_value_text": "9.0", "corrected_value_numeric": 9.0, "corrected_unit": "g/dL"},
    )
    assert corr.status_code == 200
    assert corr.json()["discrepancy"]["status"] == "CORRECTED"
    with get_session_factory()() as db:
        after_count = db.query(Observation).filter(Observation.patient_id == "pat-ravi").count()
        assert after_count == orig_count + 1  # appended, never overwritten!

    # Test Anitha laterality conflict
    login_as(client, "admin.careiq")
    ani = client.post("/api/v1/patients/pat-anitha/discrepancies/run").json()
    assert any(d["discrepancy_type"] == "SCAN_LATERALITY" for d in ani["items"])

    # Test incompatible unit warning & equivalent unit non-conflict (9.0 g/dL == 90 g/L!)
    p = client.post("/api/v1/patients", json={"full_name": "Unit Test Patient", "age": 30, "sex": "F", "is_synthetic_confirmed": True}).json()
    pid = p["id"]
    client.post(f"/api/v1/patients/{pid}/observations", json={"category": "LAB", "concept_code": "hemoglobin", "concept_label": "Hemoglobin", "value_text": "9.0", "value_numeric": 9.0, "unit": "g/dL", "source_label": "Lab A"})
    client.post(f"/api/v1/patients/{pid}/observations", json={"category": "LAB", "concept_code": "hemoglobin", "concept_label": "Hemoglobin", "value_text": "90", "value_numeric": 90.0, "unit": "g/L", "source_label": "Lab B"})
    eq_run = client.post(f"/api/v1/patients/{pid}/discrepancies/run").json()
    assert eq_run["total"] == 0, f"Equivalent units 9.0 g/dL vs 90 g/L should NOT conflict: {eq_run['items']}"

    client.post(f"/api/v1/patients/{pid}/observations", json={"category": "LAB", "concept_code": "hemoglobin", "concept_label": "Hemoglobin", "value_text": "5.5", "value_numeric": 5.5, "unit": "mmol/unknown", "source_label": "Lab C"})
    mm_run = client.post(f"/api/v1/patients/{pid}/discrepancies/run").json()
    assert any(d["discrepancy_type"] == "UNIT_MISMATCH" for d in mm_run["items"])


def test_ps9_discharge_blocks_incomplete_invalidates_on_edit_prevents_double_slot_and_cleans_bed(client):
    login_as(client, "admin.careiq")
    plan = client.get("/api/v1/discharge/enc-suresh").json()
    plan_id = plan["id"]
    assert plan["progress"]["pending_required_investigations"] == 1

    # Direct API finalize MUST fail (409) when required investigation is PENDING
    assert client.post(f"/api/v1/discharge/{plan_id}/finalize").status_code == 409

    # NOT_REQUIRED without reason MUST fail (422)
    pending_inv = next(i for i in plan["investigations"] if i["status"] == "PENDING")
    assert client.post(f"/api/v1/discharge/{plan_id}/investigations/{pending_inv['id']}", json={"status": "NOT_REQUIRED", "not_required_reason": ""}).status_code == 422

    # Complete investigation & confirm all areas
    assert client.post(f"/api/v1/discharge/{plan_id}/investigations/{pending_inv['id']}", json={"status": "COMPLETED", "result_summary": "CBC normalizing"}).status_code == 200
    assert client.post(f"/api/v1/discharge/{plan_id}/confirm-investigations").status_code == 200
    assert client.post(f"/api/v1/discharge/{plan_id}/confirm-medications", json={"instructions_reviewed": True}).status_code == 200
    fup = client.post(
        f"/api/v1/discharge/{plan_id}/follow-up",
        json={"followup_required": True, "department_code": "GENERAL", "clinician_id": "usr-receiver", "slot_date_iso": "2026-12-22", "slot_time_hhmm": "10:00", "visit_reason": "Post-pneumonia review"},
    )
    assert fup.status_code == 200

    # Double booking same clinician slot for another patient MUST fail (409 SLOT_UNAVAILABLE)!
    other_plan = client.get("/api/v1/discharge/enc-padma").json()
    dup_slot = client.post(
        f"/api/v1/discharge/{other_plan['id']}/follow-up",
        json={"followup_required": True, "department_code": "GENERAL", "clinician_id": "usr-receiver", "slot_date_iso": "2026-12-22", "slot_time_hhmm": "10:00", "visit_reason": "Conflict check"},
    )
    assert dup_slot.status_code == 409 and dup_slot.json()["code"] == "SLOT_UNAVAILABLE"

    # Tick checklist -> READY_FOR_REVIEW
    ready = client.post(f"/api/v1/discharge/{plan_id}/checklist", json={"identity_verified": True, "warning_signs_explained": True, "discharge_documents_ready": True}).json()
    assert ready["status"] == "READY_FOR_REVIEW"

    # Adding a medication AFTER confirmation MUST invalidate prior confirmation!
    edited = client.post(
        f"/api/v1/discharge/{plan_id}/medications",
        json={"medicine_name": "Paracetamol", "dose": "500 mg", "frequency": "As directed", "timing": "After food", "duration": "3 days", "action": "CONTINUE", "patient_instructions": "For fever"},
    ).json()
    assert edited["status"] == "IN_PROGRESS"
    assert edited["medications_confirmed"] is False
    assert client.post(f"/api/v1/discharge/{plan_id}/finalize").status_code == 409

    # Re-confirm meds & checklist -> finalize succeeds -> bed goes to CLEANING -> PDF downloadable!
    client.post(f"/api/v1/discharge/{plan_id}/confirm-medications", json={"instructions_reviewed": True})
    client.post(f"/api/v1/discharge/{plan_id}/checklist", json={"identity_verified": True, "warning_signs_explained": True, "discharge_documents_ready": True})
    fin = client.post(f"/api/v1/discharge/{plan_id}/finalize")
    assert fin.status_code == 200, fin.text
    assert fin.json()["status"] == "FINALIZED"

    with get_session_factory()() as db:
        enc = db.get(Encounter, "enc-suresh")
        bed = db.get(Bed, enc.bed_id)
        assert enc.status == "DISCHARGED"
        assert bed.status == "CLEANING"
        assert bed.expected_ready_at_utc is not None

    pdf = client.get(f"/api/v1/discharge/{plan_id}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")


def test_ps10_cluster_detection_idempotency_unrelated_control_and_review(client):
    login_as(client, "admin.careiq")
    run1 = client.post("/api/v1/infection/detect?hospital_id=hosp-spec-b").json()
    assert run1["cluster_count"] == 1  # Ward G-2 3-patient fever cluster; unrelated G-1 GI control NOT grouped!

    # Repeated rerun MUST NOT duplicate cluster!
    run2 = client.post("/api/v1/infection/detect?hospital_id=hosp-spec-b").json()
    assert run2["cluster_count"] == 1
    assert run2["cluster_ids"] == run1["cluster_ids"]

    cid = run1["cluster_ids"][0]
    detail = client.get(f"/api/v1/infection/clusters/{cid}").json()
    assert detail["distinct_patient_count"] == 3
    assert detail["priority"] == "REVIEW_NEEDED"
    assert "NOT a confirmed outbreak" in detail["common_details"]["note"]

    # Record investigation decision, notes, actions, and next review date
    rev = client.post(
        f"/api/v1/infection/clusters/{cid}/review",
        json={"decision": "MONITOR", "notes": "Reviewed IV line protocols in Ward G-2; continue monitoring.", "actions": ["Hand hygiene audit", "IV site inspection"], "next_review_date_iso": "2026-12-17"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "MONITORING"
    assert rev.json()["next_review_date_iso"] == "2026-12-17"
    assert len(rev.json()["reviews"]) == 1

    # AI summary draft (honest manual template mode)
    ai_sum = client.post("/api/v1/ai/tasks", json={"task_type": "SUMMARIZE_CLUSTER", "entity_id": cid}).json()
    assert ai_sum["status"] == "SUCCEEDED"
    assert ai_sum["mode"] == "MANUAL_TEMPLATE"
    assert "not a confirmed outbreak" in ai_sum["artifact"]["output"]["summary"].lower()

    # Duplicate event_key deduped
    ev_dup = client.post(
        "/api/v1/infection/ward-events",
        json={"ward_id": "ward-b-g2", "patient_id": "pat-kiran", "event_key": "ev-kiran-fever-d1", "category": "FEVER_CLUSTER", "severity": "HIGH", "summary": "Duplicate"},
    ).json()
    assert ev_dup["deduplicated"] is True

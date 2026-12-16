"""Phase 11 / A22: Full Page-40 connected end-to-end journey on a brand-new synthetic patient across ALL 5 modules."""

from __future__ import annotations

import pymupdf

from app.core.database import get_session_factory
from app.models import Bed, Encounter, Referral
from tests.conftest import ensure_scoped_admin, login_as


def _pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def test_complete_page_40_journey_new_synthetic_patient(client):
    # 1. Sender (Rural Health Centre) logs new fictional patient + uploads unseen PDF report + creates critical Cardiology/ICU referral
    ensure_scoped_admin("admin.rural.e2e", ["hosp-rural-01"])
    login_as(client, "admin.rural.e2e")
    pat = client.post(
        "/api/v1/patients",
        json={
            "full_name": "Journey Demo Patient",
            "age": 61,
            "sex": "M",
            "preferred_language": "te",
            "known_allergies": ["Penicillin"],
            "medical_history": ["Hypertension"],
            "chief_complaint": "Chest pain, low BP, low oxygen",
            "is_synthetic_confirmed": True,
        },
    ).json()
    pid = pat["id"]
    enc_id = pat["initial_encounter"]["id"]

    up = client.post(
        f"/api/v1/patients/{pid}/documents",
        files={"file": ("journey_report.pdf", _pdf("Date: 2026-12-15\nHemoglobin: 8.5 g/dL\nBP: 86/56 mmHg\nSpO2: 87 %\nAllergy: Penicillin"), "application/pdf")},
        data={"doc_type": "BLOOD_TEST", "encounter_id": enc_id},
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    # Extract & review (manual template mode)
    job = client.post("/api/v1/ai/tasks", json={"task_type": "EXTRACT_DOCUMENT", "patient_id": pid, "document_ids": [doc_id]}).json()
    assert job["mode"] == "MANUAL_TEMPLATE"
    client.post(f"/api/v1/ai/artifacts/{job['artifact']['id']}/review", json={"decision": "APPROVED", "review_notes": "Checked", "promote_facts_to_observations": True})

    # PS-001: create, assess, match (Hosp A full excluded -> Hosp B selected!), approve, send
    ref = client.post(
        "/api/v1/referrals",
        json={
            "patient_id": pid,
            "encounter_id": enc_id,
            "required_department_code": "CARDIOLOGY",
            "required_care_level": "SPECIALIST",
            "required_bed_type": "ICU",
            "needs_emergency": True,
            "needs_icu": True,
            "intake_snapshot": {"chief_complaint": "Chest pain, low BP, low oxygen", "vitals": {"bp": "86/56", "spo2": 87, "hr": 128}, "history": ["Hypertension"], "allergies": ["Penicillin"]},
        },
    ).json()
    assert ref["priority_suggested"] == "CRITICAL"
    cands = client.get(f"/api/v1/referrals/{ref['id']}/candidates").json()
    assert cands["recommended_hospital_id"] == "hosp-spec-b"
    rev = client.post(f"/api/v1/referrals/{ref['id']}/review", json={"decision": "APPROVE", "priority_final": "CRITICAL", "receiving_hospital_id": "hosp-spec-b"}).json()
    sent = client.post(f"/api/v1/referrals/{ref['id']}/send", json={"acknowledge_missing_info": True}).json()
    assert sent["state"] == "SENT"

    # 2. PS-002: Hospital B accepts (atomic bed reserve!) + transfer + arrival
    ensure_scoped_admin("admin.b.e2e", ["hosp-spec-b"])
    login_as(client, "admin.b.e2e")
    acc = client.post(f"/api/v1/referrals/{ref['id']}/accept", json={}).json()
    assert acc["state"] == "ACCEPTED"
    assert acc["reservation"]["status"] == "ACTIVE"
    assert client.post(f"/api/v1/referrals/{ref['id']}/start-transfer").json()["state"] == "TRANSFER_STARTED"
    arr = client.post(f"/api/v1/referrals/{ref['id']}/confirm-arrival").json()
    assert arr["state"] == "ARRIVED"

    # 3. PS-003: Receiving hospital logs conflicting Hb + Amoxicillin Rx -> Before You Act BLOCKS discharge finalize!
    client.post(f"/api/v1/patients/{pid}/observations", json={"encounter_id": enc_id, "category": "LAB", "concept_code": "hemoglobin", "concept_label": "Hemoglobin", "value_text": "12.0", "value_numeric": 12.0, "unit": "g/dL", "source_label": "Hospital B Local Note"})
    client.post(f"/api/v1/patients/{pid}/observations", json={"encounter_id": enc_id, "category": "MEDICATION", "concept_code": "amoxicillin", "concept_label": "Proposed Rx", "value_text": "Amoxicillin 500 mg", "source_label": "Hospital B Rx Draft"})
    disc_res = client.post(f"/api/v1/patients/{pid}/discrepancies/run").json()
    assert disc_res["record_health"]["before_you_act_blocked"] is True

    # 4. PS9: Complete discharge checklist -> STILL BLOCKED by PS-003 Before You Act until resolved!
    plan = client.get(f"/api/v1/discharge/{enc_id}").json()
    client.post(f"/api/v1/discharge/{plan['id']}/confirm-investigations")
    client.post(f"/api/v1/discharge/{plan['id']}/medications", json={"medicine_name": "Azithromycin", "dose": "500 mg", "frequency": "Once daily", "timing": "After food", "duration": "5 days", "action": "CONTINUE", "patient_instructions": "Safe non-penicillin alternative entered by clinician"})
    client.post(f"/api/v1/discharge/{plan['id']}/confirm-medications", json={"instructions_reviewed": True})
    client.post(f"/api/v1/discharge/{plan['id']}/follow-up", json={"followup_required": True, "department_code": "CARDIOLOGY", "clinician_id": "usr-receiver", "slot_date_iso": "2026-12-23", "slot_time_hhmm": "11:00", "visit_reason": "Post-discharge cardiac check"})
    client.post(f"/api/v1/discharge/{plan['id']}/checklist", json={"identity_verified": True, "warning_signs_explained": True, "discharge_documents_ready": True})

    blocked_fin = client.post(f"/api/v1/discharge/{plan['id']}/finalize")
    assert blocked_fin.status_code == 409 and blocked_fin.json()["code"] == "BEFORE_YOU_ACT_BLOCKED"

    # Resolve blocking discrepancies -> finalize now succeeds, bed -> CLEANING, counter-referral auto-issued!
    for d in disc_res["items"]:
        if d["blocks_before_you_act"]:
            client.post(f"/api/v1/discrepancies/{d['id']}/review", json={"decision": "DISMISS", "reason": "Reviewed and switched to non-penicillin antibiotic"})

    fin = client.post(f"/api/v1/discharge/{plan['id']}/finalize")
    assert fin.status_code == 200 and fin.json()["status"] == "FINALIZED"
    assert fin.json()["counter_referral_id"] == ref["id"]

    # 5. PS10: Surveillance runs concurrently in Hospital B without interference
    login_as(client, "admin.careiq")
    det = client.post("/api/v1/infection/detect?hospital_id=hosp-spec-b").json()
    assert det["cluster_count"] >= 1

    # 6. Sender receives counter-referral & closes loop!
    login_as(client, "admin.rural.e2e")
    closed = client.post(f"/api/v1/referrals/{ref['id']}/close")
    assert closed.status_code == 200 and closed.json()["state"] == "CLOSED"

    # Verify bed moved to CLEANING & unified timeline spans modules
    with get_session_factory()() as db:
        enc = db.get(Encounter, enc_id)
        bed = db.get(Bed, enc.bed_id)
        assert bed.status == "CLEANING"
        assert db.get(Referral, ref["id"]).counter_referral_json is not None

    tl = client.get(f"/api/v1/patients/{pid}/timeline").json()
    modules = {ev["module"] for ev in tl["items"]}
    assert {"ENCOUNTER", "DOCUMENT", "PS-001", "PS-002", "PS-003"}.issubset(modules)

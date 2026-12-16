"""Comprehensive CR-01..CR-10 & Supervised Agentic AI + ML Registry verification tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.agents.orchestrator import _invoke_tool
from app.core.database import get_session_factory
from app.core.errors import CareIQError
from app.models import AgentExecution, Bed, Notification
from app.security.auth import public_rate_limiter
from tests.conftest import login_as


def test_public_patient_reg_shared_phone_idempotency_and_conversion(client):
    public_rate_limiter._buckets.clear()
    payload = {
        "full_name": "Kiran Family One (Test)",
        "age": 41,
        "gender": "M",
        "mobile_number": "+91-00000-00777",
        "address": "10 Demo Street",
        "city_or_village": "Nalgonda",
        "district": "Nalgonda",
        "state": "Telangana",
        "pin_code": "508001",
        "preferred_hospital_id": "hosp-spec-b",
        "registration_purpose": "General Consultation Request",
        "privacy_acknowledged": True,
    }
    # Missing consent blocked
    bad = client.post("/api/v1/public/registrations/patient", json={**payload, "privacy_acknowledged": False})
    assert bad.status_code == 422

    r1 = client.post("/api/v1/public/registrations/patient", json=payload, headers={"Idempotency-Key": "idem-pat-1"})
    assert r1.status_code == 201
    ref1 = r1.json()["reference_code"]
    assert r1.json()["status"] == "PENDING_REVIEW"

    # Idempotency replay returns same reference code
    r_dup = client.post("/api/v1/public/registrations/patient", json=payload, headers={"Idempotency-Key": "idem-pat-1"})
    assert r_dup.status_code == 201 and r_dup.json()["duplicate_replay"] is True and r_dup.json()["reference_code"] == ref1

    # Family member sharing the SAME phone number MUST succeed
    r_fam = client.post(
        "/api/v1/public/registrations/patient",
        json={**payload, "full_name": "Kiran Family Two (Child)", "age": 9},
        headers={"Idempotency-Key": "idem-pat-2"},
    )
    assert r_fam.status_code == 201 and r_fam.json()["reference_code"] != ref1

    # Admin reviews, approves, and converts to active Patient record
    login_as(client, "admin.careiq")
    regs = client.get("/api/v1/registrations/patients").json()["items"]
    reg_row = next(r for r in regs if r["reference_code"] == ref1)
    assert reg_row["shared_phone_count"] >= 2

    rev = client.post(
        f"/api/v1/registrations/patients/{reg_row['id']}/review",
        json={"decision": "APPROVED", "notes": "Reviewed for demo", "version": reg_row["version"]},
    )
    assert rev.status_code == 200 and rev.json()["registration"]["status"] == "APPROVED"

    conv = client.post(f"/api/v1/registrations/patients/{reg_row['id']}/convert-to-patient", json={})
    assert conv.status_code == 201
    pat_id = conv.json()["patient_id"]

    # Unified timeline contains registration link!
    tl = client.get(f"/api/v1/intelligence/patients/{pat_id}/timeline")
    assert tl.status_code == 200
    assert any(e["module"] == "REGISTRATION" for e in tl.json()["events"])

    # Notification exists
    notifs = client.get("/api/v1/notifications").json()["items"]
    assert any(ref1 in n["title"] for n in notifs)


def test_public_doctor_registration_proof_upload_private_and_approval(client):
    public_rate_limiter._buckets.clear()
    fake_pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    data = {
        "full_name": "Dr. Test Proof (Demo)",
        "mobile_number": "+91-00000-00355",
        "email": "drproof@example.invalid",
        "city": "Hyderabad",
        "state": "Telangana",
        "qualification": "MBBS, MD",
        "specialization": "Cardiology",
        "medical_registration_number": "DEMO-PROOF-9001",
        "registration_council": "Academic Demo Council",
        "hospital_or_clinic_name": "Demo Clinic",
        "department": "CARDIOLOGY",
        "years_experience": "6",
        "professional_address": "123 Demo Ave",
        "privacy_acknowledged": "true",
    }
    # Bad disguised executable rejected 415
    bad = client.post(
        "/api/v1/public/registrations/doctor",
        data=data,
        files={"proof_document": ("evil.pdf", b"MZ\x90\x00notpdf", "application/pdf")},
    )
    assert bad.status_code == 415

    ok = client.post(
        "/api/v1/public/registrations/doctor",
        data=data,
        files={"proof_document": ("cred.pdf", fake_pdf, "application/pdf")},
    )
    assert ok.status_code == 201 and ok.json()["proof_uploaded"] is True
    ref_code = ok.json()["reference_code"]

    # Unauthenticated user cannot read doctor registrations or download proof
    assert client.get("/api/v1/registrations/doctors").status_code == 401

    login_as(client, "admin.careiq")
    drow = next(r for r in client.get("/api/v1/registrations/doctors").json()["items"] if r["reference_code"] == ref_code)
    assert client.get(f"/api/v1/registrations/doctors/{drow['id']}/proof/download").status_code == 200

    # Approve -> creates DoctorDirectory record (academic review only, zero login account created)
    appr = client.post(
        f"/api/v1/registrations/doctors/{drow['id']}/review",
        json={"decision": "APPROVED", "notes": "Academic demo verification", "version": drow["version"]},
    )
    assert appr.status_code == 200 and appr.json()["directory_doctor_id"] is not None
    docs = client.get("/api/v1/doctors").json()["items"]
    assert any(d["medical_registration_number"] == "DEMO-PROOF-9001" and d["verification_status"] == "ADMIN_REVIEWED_ACADEMIC" for d in docs)


def test_public_emergency_privacy_and_controlled_workflow(client):
    public_rate_limiter._buckets.clear()
    pub_contacts = client.get("/api/v1/public/emergency-contacts").json()
    codes = {a["driver_code"] for a in pub_contacts["authorized_demo_ambulances"]}
    assert "AMB-DRV-101" in codes
    assert "AMB-DRV-103" not in codes  # Private admin-only ambulance MUST NOT leak!

    # Submit public emergency request without full patient registration
    req = client.post(
        "/api/v1/public/emergency-requests",
        json={
            "requester_name": "Demo Bystander",
            "contact_number": "+91-00000-00455",
            "location_text": "Demo Junction 5",
            "reported_concern": "Severe chest pain and collapse (synthetic)",
            "reported_urgency": "CRITICAL",
            "privacy_acknowledged": True,
            "emergency_disclaimer_acknowledged": True,
        },
    )
    assert req.status_code == 201
    ccode = req.json()["case_code"]

    login_as(client, "admin.careiq")
    ec = next(c for c in client.get("/api/v1/emergency").json()["items"] if c["case_code"] == ccode)
    assert ec["clinician_reviewed_priority"] is None  # Reported urgency != clinician priority

    # Invalid jump CREATED -> CLOSED blocked
    bad_jump = client.post(f"/api/v1/emergency/{ec['id']}/transition", json={"to_status": "CLOSED", "notes": "Skip"})
    assert bad_jump.status_code == 409

    # Valid transition CREATED -> UNDER_REVIEW -> HOSPITAL_IDENTIFIED -> HOSPITAL_ACCEPTED (requires clinician name!)
    t1 = client.post(
        f"/api/v1/emergency/{ec['id']}/transition",
        json={"to_status": "UNDER_REVIEW", "clinician_reviewed_priority": "CRITICAL", "notes": "Triage opened"},
    )
    assert t1.status_code == 200
    t2 = client.post(
        f"/api/v1/emergency/{ec['id']}/transition",
        json={"to_status": "HOSPITAL_IDENTIFIED", "destination_hospital_id": "hosp-spec-b", "notes": "Hospital B ICU available"},
    )
    assert t2.status_code == 200
    no_clin = client.post(f"/api/v1/emergency/{ec['id']}/transition", json={"to_status": "HOSPITAL_ACCEPTED", "notes": "Missing clinician"})
    assert no_clin.status_code == 422
    t3 = client.post(
        f"/api/v1/emergency/{ec['id']}/transition",
        json={"to_status": "HOSPITAL_ACCEPTED", "responsible_clinician_name": "Dr. Arjun Nair", "notes": "Admin logged acceptance"},
    )
    assert t3.status_code == 200


def test_concurrent_ambulance_assignment_exactly_one_wins(isolated_env):
    from app.main import create_app

    app = create_app()
    results: list[int] = []

    def try_assign(case_id: str) -> int:
        with TestClient(app) as c:
            login_as(c, "admin.careiq")
            r = c.post(
                "/api/v1/ambulances/amb-demo-101/assign",
                json={"emergency_case_id": case_id, "dispatch_confirmed": False, "notes": "race test"},
            )
            return r.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = sorted(pool.map(try_assign, ["emg-demo-01", "emg-demo-02"]))

    assert results == [201, 409], f"Expected strictly one success and one 409 conflict, got {results}"


def test_agentic_scenarios_a_b_c_and_guardrails(client):
    login_as(client, "admin.careiq")

    # Scenario A: Hospital A has 0 free ICU -> adaptive replan to Hospital B -> approval request created
    sa = client.post("/api/v1/intelligence/demo/run-scenario", json={"scenario_id": "SCENARIO_A_ADAPTIVE_REPLAN"}).json()
    assert sa["status"] == "AWAITING_APPROVAL"
    assert sa["replan_count"] >= 1
    det_a = client.get(f"/api/v1/agents/executions/{sa['execution_id']}").json()
    assert any(tc["is_replan_trigger"] for tc in det_a["tool_calls"])
    appr_id = det_a["approvals"][0]["id"]
    proposed_bed_id = det_a["approvals"][0]["parameters"]["bed_id"]

    # Scenario C (State Conflict): Reserve that exact bed externally BEFORE approving!
    r_ext = client.post(
        "/api/v1/beds/reserve",
        json={"hospital_id": "hosp-spec-b", "bed_type": "ICU", "bed_id": proposed_bed_id, "reason": "External race"},
    )
    assert r_ext.status_code == 201
    # Approving stale proposal MUST catch state conflict & NOT double-book!
    dec = client.post(
        f"/api/v1/agents/approvals/{appr_id}/decide",
        json={"decision": "APPROVED", "responsible_clinician_name": "Dr. Arjun Nair", "notes": "Attempt approve stale"},
    ).json()
    assert dec["approval"]["status"] == "CONFLICT_REPLAN_REQUIRED"

    # Scenario B: Safe termination when no eligible hospital exists
    sb = client.post("/api/v1/intelligence/demo/run-scenario", json={"scenario_id": "SCENARIO_B_SAFE_TERMINATION"}).json()
    assert sb["status"] == "TERMINATED_NO_ELIGIBLE_OPTION"

    # Scenario C (Human Rejection): Propose ambulance assignment and reject -> respected cleanly
    sc = client.post("/api/v1/intelligence/demo/run-scenario", json={"scenario_id": "SCENARIO_C_APPROVAL_CONFLICT"}).json()
    assert sc["status"] == "AWAITING_APPROVAL"
    det_c = client.get(f"/api/v1/agents/executions/{sc['execution_id']}").json()
    rej = client.post(
        f"/api/v1/agents/approvals/{det_c['approvals'][0]['id']}/decide",
        json={"decision": "REJECTED", "responsible_clinician_name": "Dr. Vikram Patel", "notes": "Use standby unit"},
    ).json()
    assert rej["approval"]["status"] == "REJECTED"

    # Guardrail: Disallowed tool rejected & logged BLOCKED
    with get_session_factory()() as db:
        ex = db.get(AgentExecution, sb["execution_id"])
        blocked = False
        try:
            _invoke_tool(db, ex, "search_available_ambulances", {})  # Not allowed for REFERRAL_INTELLIGENCE!
        except CareIQError as exc:
            blocked = exc.code == "AGENT_TOOL_BLOCKED"
        assert blocked is True


def test_registries_system_health_and_real_ml_lab_inference(client):
    login_as(client, "admin.careiq")
    ds = client.get("/api/v1/intelligence/datasets").json()["datasets"]
    assert any(d["id"] == "DS-03-UCI-HEART" and d["status"] == "DOWNLOADED_AND_TRAINED" for d in ds)

    mods = client.get("/api/v1/intelligence/models").json()["models"]
    assert any(m["id"] == "MOD-RES02-HEART" and m["status"] == "TRAINED_AND_AVAILABLE" for m in mods)
    assert any(m["id"] == "MOD-RES04-ALZ-LONG" and "BLOCKED" in m["status"] for m in mods)

    health = client.get("/api/v1/intelligence/system-health").json()
    assert health["overall_status"] in ("OPERATIONAL", "DEGRADED")
    assert "gemini_api_key=" not in str(health).lower()

    # Real UCI Heart Disease inference must produce different probabilities for different profiles
    low = client.post(
        "/api/v1/intelligence/lab/heart-predict",
        json={"age": 38, "sex": 0, "cp": 1, "trestbps": 115, "chol": 180, "fbs": 0, "restecg": 0, "thalach": 175, "exang": 0, "oldpeak": 0.0, "slope": 1, "ca": 0, "thal": 3},
    ).json()
    high = client.post(
        "/api/v1/intelligence/lab/heart-predict",
        json={"age": 66, "sex": 1, "cp": 4, "trestbps": 165, "chol": 295, "fbs": 1, "restecg": 2, "thalach": 112, "exang": 1, "oldpeak": 3.1, "slope": 3, "ca": 3, "thal": 7},
    ).json()
    assert high["positive_probability"] > low["positive_probability"]

    # Real Bed Ridge inference changes with inputs
    b1 = client.post("/api/v1/intelligence/lab/bed-ridge-predict", json={"current_occ": 8, "planned_adm": 1, "emergencies": 0, "expected_disch": 3, "is_weekend": True}).json()
    b2 = client.post("/api/v1/intelligence/lab/bed-ridge-predict", json={"current_occ": 14, "planned_adm": 3, "emergencies": 3, "expected_disch": 0, "is_weekend": False}).json()
    assert b2["predicted_next_day_occupancy"] > b1["predicted_next_day_occupancy"]

    # Global admin search & dashboard DB metrics
    srch = client.get("/api/v1/dashboard/search?q=Ravi").json()
    assert len(srch["patients"]) >= 1
    ov = client.get("/api/v1/dashboard/overview").json()
    assert ov["kpis"]["beds_total"] == 100
    assert ov["kpis"]["active_emergency_cases"] >= 2


def test_post_cr_audit_idor_and_scope_guards(client):
    from tests.conftest import ensure_scoped_admin

    ensure_scoped_admin("admin.audit.hospa", ["hosp-dist-a"])
    login_as(client, "admin.audit.hospa")
    # Hospital A scoped admin cannot view Rural patient Ravi's unified timeline!
    assert client.get("/api/v1/intelligence/patients/pat-ravi/timeline").status_code == 403

    # Full admin creates referral for Ravi, then emergency case for another patient cannot link Ravi's referral
    login_as(client, "admin.careiq")
    ref_ravi = client.post(
        "/api/v1/referrals",
        json={
            "patient_id": "pat-ravi",
            "encounter_id": "enc-ravi",
            "required_department_code": "CARDIOLOGY",
            "required_care_level": "SPECIALIST",
            "required_bed_type": "ICU",
            "intake_snapshot": {"chief_complaint": "Chest pain"},
        },
    ).json()
    emg_other = client.post(
        "/api/v1/emergency",
        json={
            "patient_id": "pat-suresh",
            "requester_name": "Ward Check",
            "contact_number": "+91-00000-00911",
            "location_text": "Ward G-1",
            "reported_concern": "Mismatch test",
            "reported_urgency": "MODERATE",
        },
    ).json()["case"]
    mm = client.post(
        f"/api/v1/emergency/{emg_other['id']}/transition",
        json={"to_status": "UNDER_REVIEW", "referral_id": ref_ravi["id"], "notes": "Cross-patient link"},
    )
    assert mm.status_code == 422 and mm.json()["code"] == "PATIENT_MISMATCH"

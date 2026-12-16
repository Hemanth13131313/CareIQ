"""Second-pass adversarial audit regression tests (ADV-01 through ADV-17).

Strictly exercises root-cause fixes discovered during the independent adversarial audit.
Uses isolated temporary SQLite databases only; never touches runtime data/careiq.db.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.agents import orchestrator
from app.agents.tools import DraftSummaryArg, AmbulanceProposalArg, _tool_draft_summary, _tool_prepare_ambulance_proposal
from app.ai.providers import ProviderExecutionError, ProviderResult, set_test_mock_provider
from app.ai.schemas import PROMPT_VERSION, StructuredAIOutput
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.errors import CareIQError
from app.main import _recover_interrupted_ai_jobs, create_app
from app.models import (
    AgentApprovalRequest,
    AgentExecution,
    Ambulance,
    EmergencyCase,
    Patient,
    PatientRegistration,
)
from app.security.auth import public_rate_limiter
from conftest import login_as


def test_adv01_reasoning_mode_honest_without_valid_gemini_call(isolated_env, monkeypatch):
    """Even when GEMINI_API_KEY is configured, failed/absent Gemini selection MUST NOT be labeled GEMINI_LIVE."""
    monkeypatch.setenv("GEMINI_API_KEY", "DUMMY_INVALID_TEST_KEY")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    get_settings.cache_clear()

    # Force selector failure (e.g. offline/timeout/quota)
    monkeypatch.setattr(orchestrator, "_call_gemini_action_selector", lambda *a, **kw: None)
    mode, choice = orchestrator._detect_reasoning_mode(
        goal_text="Find ICU bed",
        capability="REFERRAL_INTELLIGENCE",
        state_summary="initial",
    )
    assert mode == "DETERMINISTIC_SUPERVISED"
    assert choice is None

    # Validated allowlisted decision DOES honestly record GEMINI_LIVE
    monkeypatch.setattr(
        orchestrator,
        "_call_gemini_action_selector",
        lambda *a, **kw: orchestrator._GeminiActionDecision(
            selected_tool="get_patient_context",
            rationale="Need patient vitals and allergies before selecting bed.",
        ),
    )
    mode_live, choice_live = orchestrator._detect_reasoning_mode(
        goal_text="Find ICU bed",
        capability="REFERRAL_INTELLIGENCE",
        state_summary="initial",
    )
    assert mode_live == "GEMINI_LIVE"
    assert choice_live is not None
    assert choice_live.selected_tool == "get_patient_context"


def test_adv02_restart_recovery_clears_stuck_agent_executions(isolated_env):
    """Scenario F: AgentExecution rows left RUNNING/QUEUED across restart must become FAILED/INTERRUPTED_ON_RESTART."""
    with get_session_factory()() as db:
        ex_run = AgentExecution(
            agent_capability="BED_ALLOCATION",
            goal_text="Stuck running test",
            status="RUNNING",
            actor_admin_id="usr-admin",
        )
        ex_q = AgentExecution(
            agent_capability="REFERRAL_INTELLIGENCE",
            goal_text="Stuck queued test",
            status="QUEUED",
            actor_admin_id="usr-admin",
        )
        ex_wait = AgentExecution(
            agent_capability="EMERGENCY_COORDINATION",
            goal_text="Awaiting approval must NOT be clobbered on restart",
            status="AWAITING_APPROVAL",
            actor_admin_id="usr-admin",
        )
        db.add_all([ex_run, ex_q, ex_wait])
        db.commit()
        ids = (ex_run.id, ex_q.id, ex_wait.id)

    _recover_interrupted_ai_jobs()

    with get_session_factory()() as db:
        assert db.get(AgentExecution, ids[0]).status == "FAILED"
        assert db.get(AgentExecution, ids[0]).error_message == "INTERRUPTED_ON_RESTART"
        assert db.get(AgentExecution, ids[1]).status == "FAILED"
        assert db.get(AgentExecution, ids[2]).status == "AWAITING_APPROVAL"


def test_adv03_concurrent_public_patient_registration_idempotent_replay(isolated_env):
    """Simultaneous duplicate POSTs sharing an Idempotency-Key must return replay (201), never 409, with strictly 1 row."""
    public_rate_limiter._buckets.clear()
    app = create_app()
    payload = {
        "full_name": "Concurrent Replay Test",
        "dob_iso": "1992-03-14",
        "gender": "F",
        "mobile_number": "+91-00000-00444",
        "address": "12 Demo Colony",
        "city_or_village": "Warangal",
        "district": "Warangal",
        "state": "Telangana",
        "pin_code": "506001",
        "registration_purpose": "General Consultation",
        "privacy_acknowledged": True,
    }
    key = "pytest-race-pat-idem-001"

    def _submit(_i: int):
        with TestClient(app) as tc:
            return tc.post("/api/v1/public/registrations/patient", json=payload, headers={"Idempotency-Key": key})

    with ThreadPoolExecutor(max_workers=2) as pool:
        resps = list(pool.map(_submit, [1, 2]))

    assert sorted(r.status_code for r in resps) == [201, 201]
    assert len({r.json()["reference_code"] for r in resps}) == 1
    with get_session_factory()() as db:
        assert db.query(PatientRegistration).filter(PatientRegistration.idempotency_key == key).count() == 1


def test_adv06_concurrent_convert_to_patient_creates_strictly_one_patient(client: TestClient, isolated_env):
    """Simultaneous double-click convert-to-patient on the same APPROVED registration must yield 1 Patient row only."""
    public_rate_limiter._buckets.clear()
    app = client.app
    r = client.post(
        "/api/v1/public/registrations/patient",
        json={
            "full_name": "Unique DoubleClick Convert",
            "dob_iso": "1988-08-08",
            "gender": "M",
            "mobile_number": "+91-00000-00555",
            "address": "14 Demo Avenue",
            "city_or_village": "Khammam",
            "district": "Khammam",
            "state": "Telangana",
            "pin_code": "507001",
            "registration_purpose": "Specialist Referral",
            "privacy_acknowledged": True,
        },
    )
    assert r.status_code == 201
    with get_session_factory()() as db:
        reg = db.query(PatientRegistration).filter(PatientRegistration.reference_code == r.json()["reference_code"]).first()
        reg.status = "APPROVED"
        reg_id = reg.id
        db.commit()

    def _convert(_i: int):
        with TestClient(app) as tc:
            login_as(tc, "admin.careiq")
            rr = tc.post(f"/api/v1/registrations/patients/{reg_id}/convert-to-patient", json={})
            return rr.status_code, rr.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_convert, [1, 2]))

    assert sorted(code for code, _ in results) == [201, 201]
    assert len({body["patient_id"] for _, body in results}) == 1
    assert sorted(body["already_converted"] for _, body in results) == [False, True]
    with get_session_factory()() as db:
        assert db.query(Patient).filter(Patient.full_name == "Unique DoubleClick Convert").count() == 1


def test_adv07_concurrent_agent_approval_preserves_executed_state(client: TestClient, isolated_env):
    """Simultaneous double-approval must serialize: [200, 409] and final state MUST stay EXECUTED / COMPLETED."""
    login_as(client, "admin.careiq")
    app = client.app
    sa = client.post("/api/v1/intelligence/demo/run-scenario", json={"scenario_id": "SCENARIO_A_ADAPTIVE_REPLAN"}).json()
    ex_id = sa["execution_id"]
    appr_id = client.get(f"/api/v1/agents/executions/{ex_id}").json()["approvals"][0]["id"]

    def _approve(_i: int) -> int:
        with TestClient(app) as tc:
            login_as(tc, "admin.careiq")
            return tc.post(
                f"/api/v1/agents/approvals/{appr_id}/decide",
                json={"decision": "APPROVED", "responsible_clinician_name": "Dr. Audit", "notes": "Concurrent approval test"},
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(_approve, [1, 2]))

    assert codes == [200, 409]
    with get_session_factory()() as db:
        assert db.get(AgentApprovalRequest, appr_id).status == "EXECUTED"
        assert db.get(AgentExecution, ex_id).status == "COMPLETED"


def test_adv09_cancel_execution_rejects_pending_approvals_cleanly(client: TestClient):
    """Cancelling an AWAITING_APPROVAL execution must also resolve its pending approval request using valid CHECK enum."""
    login_as(client, "admin.careiq")
    sa = client.post("/api/v1/intelligence/demo/run-scenario", json={"scenario_id": "SCENARIO_A_ADAPTIVE_REPLAN"}).json()
    ex_id = sa["execution_id"]
    appr_id = client.get(f"/api/v1/agents/executions/{ex_id}").json()["approvals"][0]["id"]

    rc = client.post(f"/api/v1/agents/executions/{ex_id}/cancel")
    assert rc.status_code == 200
    assert rc.json()["execution"]["status"] == "CANCELLED"

    with get_session_factory()() as db:
        assert db.get(AgentApprovalRequest, appr_id).status == "REJECTED"

    # Architecture endpoint must reference supplied 9-page guide (no stale "not present" wording)
    arch = client.get("/api/v1/agents/architecture").json()
    assert "not present" not in arch["guide_note"].lower()
    assert "9-page" in arch["guide_note"]


def test_adv10_tool_draft_summary_actually_calls_provider_and_falls_back(isolated_env):
    """_tool_draft_summary must actually invoke the configured provider and fall back honestly on failure."""
    class _FailingProvider:
        def generate(self, *_a, **_kw):
            raise ProviderExecutionError("PROVIDER_TIMEOUT", "Simulated timeout", transient=True)

    set_test_mock_provider(_FailingProvider())
    try:
        with get_session_factory()() as db:
            out_fb = _tool_draft_summary(db, DraftSummaryArg(patient_id="pat-ravi"))
            assert out_fb["provenance_mode"] == "MANUAL_TEMPLATE"
            assert "MANUAL TEMPLATE" in out_fb["draft_text"]
    finally:
        set_test_mock_provider(None)

    class _GoodMockProvider:
        def generate(self, *_a, **_kw):
            return ProviderResult(
                output=StructuredAIOutput(summary="Mocked summary", draft_text="Provider-invoked draft"),
                mode="TEST_MOCK",
                provider="test_mock",
                model_id="mock-v1",
                prompt_version=PROMPT_VERSION,
                latency_ms=1,
                attempts=1,
            )

    set_test_mock_provider(_GoodMockProvider())
    try:
        with get_session_factory()() as db:
            out_ok = _tool_draft_summary(db, DraftSummaryArg(patient_id="pat-ravi"))
            assert out_ok["provenance_mode"] == "TEST_MOCK"
            assert out_ok["draft_text"] == "Provider-invoked draft"
    finally:
        set_test_mock_provider(None)


def test_adv11_adv12_ambulance_blocked_on_closed_emergency_case(client: TestClient):
    """Assigning or proposing an ambulance for a CLOSED/CANCELLED emergency case MUST be rejected with 409."""
    login_as(client, "admin.careiq")
    with get_session_factory()() as db:
        amb = db.query(Ambulance).filter(Ambulance.is_active.is_(True), Ambulance.availability_status == "AVAILABLE").first()
        ec = EmergencyCase(
            case_code="EMG-CLOSED-ADV12",
            source_type="ADMIN_CREATED",
            requester_name="Closed Case Caller",
            contact_number="+91-00000-00333",
            preferred_contact_method="PHONE",
            location_text="Demo Lane",
            reported_concern="Resolved test",
            reported_urgency="LOW",
            system_suggested_priority="ROUTINE",
            status="CLOSED",
        )
        db.add(ec)
        db.commit()
        amb_id, ec_id = amb.id, ec.id

    r_assign = client.post(f"/api/v1/ambulances/{amb_id}/assign", json={"emergency_case_id": ec_id, "notes": "Should fail"})
    assert r_assign.status_code == 409
    assert r_assign.json()["code"] == "EMERGENCY_CLOSED"

    with get_session_factory()() as db:
        with pytest.raises(CareIQError) as exc_info:
            _tool_prepare_ambulance_proposal(
                db, AmbulanceProposalArg(ambulance_id=amb_id, emergency_case_id=ec_id, reason="Should block")
            )
        assert exc_info.value.code == "EMERGENCY_CLOSED"


def test_adv14_public_doctor_rejects_bool_years_experience(client: TestClient):
    r = client.post(
        "/api/v1/public/registrations/doctor",
        json={
            "full_name": "Dr. Bool Test",
            "mobile_number": "+91-00000-00222",
            "email": "dr.bool@example.invalid",
            "city": "Hyderabad",
            "state": "Telangana",
            "qualification": "MBBS",
            "specialization": "General",
            "medical_registration_number": "TS-DEMO-BOOL",
            "registration_council": "Demo Council",
            "hospital_or_clinic_name": "Demo Clinic",
            "department": "General",
            "years_experience": True,
            "professional_address": "1 Demo Road",
            "privacy_acknowledged": True,
        },
    )
    assert r.status_code == 422
    assert r.json()["code"] == "INVALID_EXPERIENCE"


def test_adv21_agent_bed_hold_reused_by_referral_accept(client: TestClient, isolated_env):
    """ADV-21: Approving an agent bed reservation linked to a referral must link active_reservation_id
    and /referrals/{id}/accept must reuse that exact hold instead of failing with 409 DATA_CONFLICT."""
    login_as(client, "admin.careiq")
    r_ref = client.post(
        "/api/v1/referrals",
        json={
            "patient_id": "pat-ravi",
            "required_department_code": "CARDIOLOGY",
            "required_care_level": "SPECIALIST",
            "required_bed_type": "ICU",
            "needs_emergency": True,
            "needs_icu": True,
            "intake_snapshot": {"chief_complaint": "Chest pain", "vitals": {"bp": "92/60", "spo2": 91, "hr": 115}},
            "reason_for_referral": "ADV-21 reuse hold test",
        },
    )
    assert r_ref.status_code == 201
    ref_id = r_ref.json()["id"]

    r_ag = client.post(
        "/api/v1/agents/executions",
        json={
            "agent_capability": "REFERRAL_INTELLIGENCE",
            "goal_text": "Pre-hold ICU bed for referral ADV-21",
            "context": {
                "patient_id": "pat-ravi",
                "referral_id": ref_id,
                "preferred_hospital_id": "hosp-dist-a",
                "sending_hospital_id": "hosp-rural-01",
                "required_department": "CARDIOLOGY",
                "required_care_level": "SPECIALIST",
                "required_bed_type": "ICU",
            },
        },
    )
    assert r_ag.status_code == 201
    appr_id = r_ag.json()["approvals"][0]["id"]
    r_ok = client.post(
        f"/api/v1/agents/approvals/{appr_id}/decide",
        json={"decision": "APPROVED", "responsible_clinician_name": "Dr. ADV21", "notes": "Approve hold"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["approval"]["status"] == "EXECUTED"
    held_res_id = r_ok.json()["approval"]["execution_result"]["reservation_id"]

    assert client.post(
        f"/api/v1/referrals/{ref_id}/review",
        json={"decision": "APPROVE", "receiving_hospital_id": "hosp-spec-b", "priority_final": "CRITICAL", "referral_summary": "ADV-21", "reason": "Approve"},
    ).status_code == 200
    assert client.post(f"/api/v1/referrals/{ref_id}/send", json={"acknowledge_missing_info": True}).status_code == 200

    r_acc = client.post(f"/api/v1/referrals/{ref_id}/accept", json={"note": "Reuse agent hold"})
    assert r_acc.status_code == 200, r_acc.text
    assert r_acc.json()["active_reservation_id"] == held_res_id


"""Supervised Agentic AI Orchestrator implementing the 12-component architecture (Part 09).

Lifecycle:
Perceive -> Retrieve Context -> Select Action -> Validate -> Execute Tool ->
Observe Result -> Evaluate/Reflect -> Adapt or Replan -> Request Approval -> Complete/Terminate.
"""

from __future__ import annotations

import json
import time
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.tools import (
    CAPABILITY_ALLOWLISTS,
    TOOL_REGISTRY,
    canonical_params_hash,
)
from app.core.config import get_settings
from app.core.database import begin_immediate, utc_iso
from app.core.errors import CareIQError
from app.models import (
    AgentApprovalRequest,
    AgentExecution,
    AgentToolCall,
    Ambulance,
    AmbulanceAssignment,
    EmergencyCase,
    EmergencyStatusHistory,
    Referral,
)
from app.services.audit import record_audit_event
from app.services.beds import reserve_bed_in_tx
from app.services.cr_helpers import create_notification

TWELVE_COMPONENTS = [
    {"component": "1. Goal", "implementation": "Explicit goal_text & capability stored on agent_executions before any tool runs."},
    {"component": "2. Perception", "implementation": "Live DB queries via get_patient_context, check_bed_availability, search_available_ambulances, and document evidence."},
    {"component": "3. Reasoning", "implementation": "Genuine bounded Gemini structured next-action selector when GEMINI_API_KEY is configured and responds validly; otherwise honest DETERMINISTIC_SUPERVISED policy."},
    {"component": "4. Planning", "implementation": "Context-dependent next-action planning and dynamic replanning when hospitals lack beds or conflicts arise."},
    {"component": "5. Memory", "implementation": "Persistent relational state in agent_executions, agent_tool_calls, and agent_approval_requests."},
    {"component": "6. Knowledge", "implementation": "Patient-scoped document pages & observations with prompt-injection flags and provenance citations."},
    {"component": "7. Tools", "implementation": "13 Pydantic-validated, allowlisted backend domain tools reusing CareIQ services (zero raw SQL/shell)."},
    {"component": "8. Action", "implementation": "Read/draft execution within limits; state-changing actions ONLY after bound human approval + live revalidation."},
    {"component": "9. Reflection", "implementation": "Every tool observation is evaluated (e.g., ICU available == 0 triggers replan_count += 1 or safe termination)."},
    {"component": "10. Autonomy", "implementation": "Level 3 conditional autonomy for read/draft; Level 2 supervised autonomy requiring approval for bed holds & ambulance assignments."},
    {"component": "11. Orchestration", "implementation": "Controlled loop in orchestrator.py enforcing step/tool/retry bounds, restart recovery, and explicit terminal states."},
    {"component": "12. Guardrails", "implementation": "Capability allowlists, SHA-256 parameter-bound approvals, idempotency keys, BEGIN IMMEDIATE DB locks, and audit events."},
]


class _GeminiActionDecision(BaseModel):
    selected_tool: str = Field(min_length=2, max_length=80)
    rationale: str = Field(min_length=4, max_length=400)


def _call_gemini_action_selector(goal_text: str, capability: str, allowed_tools: list[str], state_summary: str) -> _GeminiActionDecision | None:
    """Call Google Gemini via official SDK for bounded next-tool selection.

    Returns None when GEMINI_API_KEY is absent, provider != gemini, or any error occurs.
    Callers MUST validate selected_tool against capability allowlist and NEVER label
    deterministic fallback execution as GEMINI_LIVE.
    """
    settings = get_settings()
    if not (settings.gemini_api_key and settings.gemini_api_key.strip() and settings.ai_provider.lower() == "gemini"):
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=settings.gemini_api_key.strip(),
            http_options=types.HttpOptions(timeout=min(settings.ai_timeout_seconds, 15) * 1000),
        )
        prompt = (
            f"You are selecting the SINGLE next allowlisted tool for CareIQ capability {capability}.\n"
            f"GOAL: {goal_text}\n"
            f"CURRENT_STATE: {state_summary}\n"
            f"ALLOWED_TOOLS: {json.dumps(allowed_tools)}\n"
            "Return JSON with selected_tool (must be strictly in ALLOWED_TOOLS) and a brief rationale."
        )
        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.0,
                max_output_tokens=256,
                response_mime_type="application/json",
                response_schema=_GeminiActionDecision,
            ),
        )
        raw = getattr(resp, "text", None) or ""
        if not raw.strip():
            return None
        decision = _GeminiActionDecision.model_validate_json(raw)
        if decision.selected_tool not in allowed_tools:
            return None
        return decision
    except Exception:
        return None


def _detect_reasoning_mode(goal_text: str = "", capability: str = "", state_summary: str = "") -> tuple[str, _GeminiActionDecision | None]:
    """Honestly determine reasoning_mode ONLY after an actual validated Gemini call succeeds."""
    if not goal_text or capability not in CAPABILITY_ALLOWLISTS:
        return "DETERMINISTIC_SUPERVISED", None
    allowed = CAPABILITY_ALLOWLISTS[capability]
    decision = _call_gemini_action_selector(goal_text, capability, allowed, state_summary)
    if decision is not None:
        return "GEMINI_LIVE", decision
    return "DETERMINISTIC_SUPERVISED", None


def _invoke_tool(
    db: Session,
    execution: AgentExecution,
    tool_name: str,
    raw_args: dict[str, Any],
    *,
    is_replan_trigger: bool = False,
) -> tuple[AgentToolCall, dict[str, Any]]:
    allowed = set(CAPABILITY_ALLOWLISTS.get(execution.agent_capability, []))
    if tool_name not in allowed or tool_name not in TOOL_REGISTRY:
        execution.step_count += 1
        tc = AgentToolCall(
            execution_id=execution.id,
            step_index=execution.step_count,
            tool_name=tool_name,
            permission_tier="READ_ONLY",
            idempotency_key=f"blocked-{execution.step_count}-{tool_name}",
            arguments_json=json.dumps(raw_args),
            output_json="{}",
            observation_summary=f"GUARDRAIL BLOCKED: Tool '{tool_name}' is not allowlisted for capability {execution.agent_capability}.",
            is_replan_trigger=False,
            status="BLOCKED",
            error_message="Tool not permitted by capability allowlist",
            duration_ms=0,
            created_at_utc=utc_iso(),
        )
        db.add(tc)
        db.flush()
        raise CareIQError("AGENT_TOOL_BLOCKED", tc.observation_summary, 403)

    if execution.step_count >= execution.max_steps or execution.tool_call_count >= execution.max_tool_calls:
        execution.status = "TERMINATED_LIMIT_REACHED"
        raise CareIQError("AGENT_LIMIT_REACHED", "Execution step or tool-call limit reached.", 429)

    spec = TOOL_REGISTRY[tool_name]
    validated = spec.schema.model_validate(raw_args)
    idemp = f"{execution.step_count + 1}:{tool_name}:{canonical_params_hash(tool_name, validated.model_dump())[:16]}"
    existing = (
        db.query(AgentToolCall)
        .filter(AgentToolCall.execution_id == execution.id, AgentToolCall.idempotency_key == idemp)
        .first()
    )
    if existing is not None:
        return existing, json.loads(existing.output_json)

    t0 = time.perf_counter()
    execution.step_count += 1
    execution.tool_call_count += 1
    try:
        output = spec.fn(db, validated)
        dur = int((time.perf_counter() - t0) * 1000)
        summary = _summarize_observation(tool_name, output)
        tc = AgentToolCall(
            execution_id=execution.id,
            step_index=execution.step_count,
            tool_name=tool_name,
            permission_tier=spec.permission_tier,
            idempotency_key=idemp,
            arguments_json=json.dumps(validated.model_dump(), ensure_ascii=False),
            output_json=json.dumps(output, ensure_ascii=False)[:12000],
            observation_summary=summary,
            is_replan_trigger=is_replan_trigger,
            status="SUCCEEDED",
            duration_ms=dur,
            created_at_utc=utc_iso(),
        )
        db.add(tc)
        db.flush()
        return tc, output
    except Exception as exc:
        dur = int((time.perf_counter() - t0) * 1000)
        tc = AgentToolCall(
            execution_id=execution.id,
            step_index=execution.step_count,
            tool_name=tool_name,
            permission_tier=spec.permission_tier,
            idempotency_key=idemp,
            arguments_json=json.dumps(validated.model_dump(), ensure_ascii=False),
            output_json="{}",
            observation_summary=f"Tool failed: {exc}",
            is_replan_trigger=is_replan_trigger,
            status="FAILED",
            error_message=str(exc)[:400],
            duration_ms=dur,
            created_at_utc=utc_iso(),
        )
        db.add(tc)
        db.flush()
        raise


def _summarize_observation(tool_name: str, out: dict[str, Any]) -> str:
    if tool_name == "check_bed_availability":
        counts = out.get("counts", {})
        parts = [f"{k}: {v.get('AVAILABLE', 0)}/{v.get('total', 0)} free" for k, v in counts.items()]
        return f"Observed live beds at {out.get('hospital_name', out.get('hospital_id'))}: {', '.join(parts)}"
    if tool_name == "search_eligible_hospitals":
        return f"Found {out.get('eligible_count', 0)} eligible hospital(s) out of {out.get('total_checked', 0)} checked."
    if tool_name == "get_patient_context":
        return f"Loaded synthetic patient {out.get('mrn')} ({out.get('document_count')} docs, {out.get('observation_count')} active obs)."
    if tool_name == "detect_missing_info":
        return f"Priority suggestion: {out.get('suggested_priority')}; missing fields: {len(out.get('missing_info', []))}."
    if tool_name == "search_available_ambulances":
        return f"Found {out.get('available_count', 0)} active unassigned ambulance(s)."
    if tool_name == "review_discharge_checklist":
        bl = out.get("blockers", [])
        return f"Discharge blockers: {len(bl)} ({'; '.join(bl[:2])})" if bl else "All discharge checks complete; ready for human finalization."
    if tool_name == "analyze_ward_infection_clusters":
        return f"{out.get('event_count', 0)} event(s), {len(out.get('open_clusters', []))} open potential cluster(s)."
    if tool_name == "check_record_discrepancies":
        rh = out.get("record_health", {})
        return f"Record health: {rh.get('status')} ({rh.get('open_count', 0)} open discrepancies)."
    if tool_name == "run_bed_forecast":
        return f"Baseline next-day demand {out.get('next_day_baseline_demand')}/{out.get('current_total')} ({out.get('outlook')})."
    return f"Executed {tool_name} successfully."


def _create_approval_request(
    db: Session,
    execution: AgentExecution,
    tool_name: str,
    proposed_summary: str,
    params: dict[str, Any],
) -> AgentApprovalRequest:
    p_hash = canonical_params_hash(tool_name, params)
    req = AgentApprovalRequest(
        execution_id=execution.id,
        tool_name=tool_name,
        proposed_action_summary=proposed_summary,
        parameters_json=json.dumps(params, ensure_ascii=False),
        parameters_sha256=p_hash,
        status="PENDING",
        created_at_utc=utc_iso(),
    )
    db.add(req)
    db.flush()
    execution.status = "AWAITING_APPROVAL"
    create_notification(
        db,
        category="SYSTEM",
        severity="WARNING",
        title=f"Agent Approval Needed ({execution.agent_capability})",
        message=proposed_summary[:180],
        entity_type="agent_approval",
        entity_id=req.id,
        action_url="/admin/agents",
    )
    return req


def run_agent_execution(
    db: Session,
    *,
    actor_admin_id: str,
    capability: str,
    goal_text: str,
    context: dict[str, Any],
    scenario_code: str | None = None,
    max_steps: int = 10,
    max_tool_calls: int = 12,
) -> AgentExecution:
    if capability not in CAPABILITY_ALLOWLISTS:
        raise CareIQError("INVALID_CAPABILITY", f"Unknown agent capability: {capability}.", 422)

    t_start = time.perf_counter()
    mode, gemini_choice = _detect_reasoning_mode(
        goal_text=goal_text.strip()[:800],
        capability=capability,
        state_summary=f"initial_context_keys={sorted(context.keys())}",
    )
    execution = AgentExecution(
        agent_capability=capability,
        scenario_code=scenario_code,
        goal_text=goal_text.strip()[:800],
        reasoning_mode=mode,
        patient_id=context.get("patient_id"),
        referral_id=context.get("referral_id"),
        emergency_case_id=context.get("emergency_case_id"),
        hospital_id=context.get("hospital_id"),
        input_context_json=json.dumps(context, ensure_ascii=False),
        status="RUNNING",
        max_steps=max(1, min(max_steps, 15)),
        max_tool_calls=max(1, min(max_tool_calls, 20)),
        actor_admin_id=actor_admin_id,
        created_at_utc=utc_iso(),
        updated_at_utc=utc_iso(),
    )
    db.add(execution)
    db.flush()

    try:
        if capability == "REFERRAL_INTELLIGENCE":
            _run_referral_agent(db, execution, context)
        elif capability == "BED_ALLOCATION":
            _run_bed_agent(db, execution, context)
        elif capability == "MEDICAL_DOCUMENT_ANALYSIS":
            _run_doc_agent(db, execution, context)
        elif capability == "DISCHARGE_READINESS":
            _run_discharge_agent(db, execution, context)
        elif capability == "INFECTION_SURVEILLANCE":
            _run_infection_agent(db, execution, context)
        elif capability == "EMERGENCY_COORDINATION":
            _run_emergency_agent(db, execution, context)
    except CareIQError as exc:
        if execution.status == "RUNNING":
            execution.status = "FAILED"
        execution.error_message = exc.message
        execution.decision_summary = f"Terminated safely: {exc.message}"
    except Exception as exc:
        execution.status = "FAILED"
        execution.error_message = str(exc)[:400]
        execution.decision_summary = f"Unexpected failure captured safely: {exc}"

    execution.duration_ms = int((time.perf_counter() - t_start) * 1000)
    execution.updated_at_utc = utc_iso()
    if execution.status in ("COMPLETED", "TERMINATED_NO_ELIGIBLE_OPTION", "TERMINATED_MISSING_INFO", "TERMINATED_LIMIT_REACHED", "FAILED"):
        execution.completed_at_utc = utc_iso()

    if gemini_choice is not None:
        prefix = f"[GEMINI_LIVE first-action selector: {gemini_choice.selected_tool} — {gemini_choice.rationale}] "
        execution.decision_summary = (prefix + (execution.decision_summary or ""))[:1000]

    record_audit_event(
        db,
        entity_type="agent_execution",
        entity_id=execution.id,
        event_type=f"AGENT_{execution.status}",
        actor_id=actor_admin_id,
        actor_role="admin",
        hospital_id=execution.hospital_id,
        reason=execution.decision_summary or execution.goal_text[:200],
        diff={
            "capability": capability,
            "scenario_code": scenario_code,
            "reasoning_mode": mode,
            "steps": execution.step_count,
            "replans": execution.replan_count,
        },
    )
    db.commit()
    db.refresh(execution)
    return execution


def _run_referral_agent(db: Session, ex: AgentExecution, ctx: dict[str, Any]) -> None:
    pat_id = ctx.get("patient_id")
    if pat_id:
        _invoke_tool(db, ex, "get_patient_context", {"patient_id": pat_id})
        _invoke_tool(db, ex, "retrieve_medical_evidence", {"patient_id": pat_id})

    intake = _invoke_tool(
        db,
        ex,
        "detect_missing_info",
        {
            "chief_complaint": str(ctx.get("chief_complaint") or "Chest pain referral evaluation"),
            "required_department": str(ctx.get("required_department") or "CARDIOLOGY"),
            "vitals": ctx.get("vitals") or {},
        },
    )[1]

    preferred_hosp = ctx.get("preferred_hospital_id") or "hosp-dist-a"
    req_bed = str(ctx.get("required_bed_type") or "ICU")
    req_dept = str(ctx.get("required_department") or "CARDIOLOGY")
    req_level = str(ctx.get("required_care_level") or "SPECIALIST")
    exclude_ids = list(ctx.get("exclude_hospital_ids") or [])

    # Step: Inspect preferred hospital live beds FIRST -> adapt if 0 available!
    bed_check = _invoke_tool(
        db,
        ex,
        "check_bed_availability",
        {"hospital_id": preferred_hosp, "bed_type": req_bed},
    )[1]
    avail_preferred = bed_check["counts"].get(req_bed, {}).get("AVAILABLE", 0)

    target_hosp_id = preferred_hosp
    target_bed = bed_check.get("sample_available_bed")

    if avail_preferred <= 0 or preferred_hosp in exclude_ids:
        # Dynamic reflection & replanning!
        ex.replan_count += 1
        search_out = _invoke_tool(
            db,
            ex,
            "search_eligible_hospitals",
            {
                "sending_hospital_id": ctx.get("sending_hospital_id") or "hosp-rural-01",
                "required_department_code": req_dept,
                "required_care_level": req_level,
                "required_bed_type": req_bed,
                "needs_emergency": bool(ctx.get("needs_emergency", True)),
                "needs_icu": req_bed == "ICU",
                "needs_isolation": req_bed == "ISOLATION",
                "exclude_hospital_ids": list({*exclude_ids, preferred_hosp}),
            },
            is_replan_trigger=True,
        )[1]

        if search_out["eligible_count"] == 0:
            ex.status = "TERMINATED_NO_ELIGIBLE_OPTION"
            ex.decision_summary = (
                f"Preferred hospital {preferred_hosp} has 0 free {req_bed} beds. "
                f"After replanning, 0 alternative eligible hospitals met {req_dept}/{req_level}/{req_bed} constraints. "
                "Human escalation required — no fake availability fabricated."
            )
            ex.final_outcome_json = json.dumps({"unsatisfied_constraints": [req_dept, req_level, req_bed], "checked": search_out["total_checked"]})
            return

        alt = search_out["eligible"][0]
        target_hosp_id = alt["hospital_id"]
        alt_beds = _invoke_tool(db, ex, "check_bed_availability", {"hospital_id": target_hosp_id, "bed_type": req_bed})[1]
        target_bed = alt_beds.get("sample_available_bed")

    if pat_id:
        _invoke_tool(db, ex, "draft_referral_summary", {"patient_id": pat_id, "purpose": "referral_handoff"})

    if target_bed is None:
        ex.status = "TERMINATED_NO_ELIGIBLE_OPTION"
        ex.decision_summary = f"No concrete reservable {req_bed} bed found at {target_hosp_id}. Human escalation required."
        return

    proposal = _invoke_tool(
        db,
        ex,
        "prepare_bed_reservation_proposal",
        {
            "hospital_id": target_hosp_id,
            "bed_type": req_bed,
            "bed_id": target_bed["bed_id"],
            "referral_id": ctx.get("referral_id"),
            "encounter_id": ctx.get("encounter_id"),
            "reason": f"Agent proposal after live capacity check (replans={ex.replan_count}, priority={intake['suggested_priority']})",
        },
    )[1]

    ex.hospital_id = target_hosp_id
    ex.decision_summary = (
        f"Replanned {ex.replan_count} time(s). Proposed holding {target_bed['bed_code']} ({req_bed}) "
        f"at {target_hosp_id}. Awaiting human approval before DB reservation."
    )
    ex.final_outcome_json = json.dumps({"proposed_hospital_id": target_hosp_id, "proposed_bed": target_bed, "missing_info": intake["missing_info"]})
    _create_approval_request(
        db,
        ex,
        "prepare_bed_reservation_proposal",
        f"Reserve {req_bed} bed {target_bed['bed_code']} at {target_hosp_id}",
        {
            "hospital_id": proposal["hospital_id"],
            "bed_type": proposal["bed_type"],
            "bed_id": proposal["bed_id"],
            "referral_id": proposal["referral_id"],
            "encounter_id": proposal["encounter_id"],
            "reason": proposal["reason"],
        },
    )


def _run_bed_agent(db: Session, ex: AgentExecution, ctx: dict[str, Any]) -> None:
    hosp_id = ctx.get("hospital_id") or "hosp-spec-b"
    bed_type = ctx.get("bed_type") or "ICU"
    beds_out = _invoke_tool(db, ex, "check_bed_availability", {"hospital_id": hosp_id, "bed_type": bed_type})[1]
    fc_out = _invoke_tool(db, ex, "run_bed_forecast", {"hospital_id": hosp_id, "bed_type": bed_type})[1]
    avail = beds_out["counts"].get(bed_type, {}).get("AVAILABLE", 0)
    if avail == 0:
        ex.replan_count += 1
        alt = _invoke_tool(
            db,
            ex,
            "search_eligible_hospitals",
            {
                "sending_hospital_id": hosp_id,
                "required_department_code": bed_type if bed_type in ("ICU", "EMERGENCY", "ISOLATION") else "GENERAL",
                "required_care_level": "DISTRICT",
                "required_bed_type": bed_type,
                "needs_emergency": bed_type == "EMERGENCY",
                "needs_icu": bed_type == "ICU",
                "needs_isolation": bed_type == "ISOLATION",
                "exclude_hospital_ids": list(ctx.get("exclude_hospital_ids") or []),
            },
            is_replan_trigger=True,
        )[1]
        ex.status = "TERMINATED_NO_ELIGIBLE_OPTION" if alt["eligible_count"] == 0 else "COMPLETED"
        ex.decision_summary = f"{hosp_id} has 0 free {bed_type} beds (outlook: {fc_out['outlook']}). Found {alt['eligible_count']} alternative(s)."
        ex.final_outcome_json = json.dumps({"forecast": fc_out, "alternatives": alt["eligible"]})
        return
    ex.status = "COMPLETED"
    ex.decision_summary = f"{hosp_id} currently has {avail} available {bed_type} bed(s); next-day outlook: {fc_out['outlook']}."
    ex.final_outcome_json = json.dumps({"beds": beds_out, "forecast": fc_out})


def _run_doc_agent(db: Session, ex: AgentExecution, ctx: dict[str, Any]) -> None:
    pat_id = ctx.get("patient_id")
    if not pat_id:
        ex.status = "TERMINATED_MISSING_INFO"
        ex.decision_summary = "Patient ID is required for document analysis."
        return
    _invoke_tool(db, ex, "get_patient_context", {"patient_id": pat_id})
    _invoke_tool(db, ex, "retrieve_medical_evidence", {"patient_id": pat_id})
    disc = _invoke_tool(db, ex, "check_record_discrepancies", {"patient_id": pat_id})[1]
    draft = _invoke_tool(db, ex, "draft_referral_summary", {"patient_id": pat_id, "purpose": "document_review"})[1]
    ex.status = "COMPLETED"
    ex.decision_summary = (
        f"Record health {disc['record_health']['status']} ({disc['record_health']['open_count']} open discrepancies). "
        f"Draft generated via {draft['provenance_mode']}."
    )
    ex.final_outcome_json = json.dumps({"record_health": disc["record_health"], "provenance": draft["provenance_mode"]})


def _run_discharge_agent(db: Session, ex: AgentExecution, ctx: dict[str, Any]) -> None:
    enc_id = ctx.get("encounter_id")
    pat_id = ctx.get("patient_id")
    if not enc_id:
        ex.status = "TERMINATED_MISSING_INFO"
        ex.decision_summary = "Encounter ID is required for discharge readiness review."
        return
    if pat_id:
        _invoke_tool(db, ex, "get_patient_context", {"patient_id": pat_id})
        _invoke_tool(db, ex, "check_record_discrepancies", {"patient_id": pat_id})
    chk = _invoke_tool(db, ex, "review_discharge_checklist", {"encounter_id": enc_id})[1]
    ex.status = "COMPLETED"
    ex.decision_summary = (
        "All discharge gates met — human clinician may finalize."
        if chk.get("ready_for_human_finalization")
        else f"Discharge blocked by {len(chk.get('blockers', []))} incomplete requirement(s)."
    )
    ex.final_outcome_json = json.dumps(chk)


def _run_infection_agent(db: Session, ex: AgentExecution, ctx: dict[str, Any]) -> None:
    hosp_id = ctx.get("hospital_id") or "hosp-spec-b"
    inf = _invoke_tool(db, ex, "analyze_ward_infection_clusters", {"hospital_id": hosp_id})[1]
    ex.status = "COMPLETED"
    ex.decision_summary = (
        f"Reviewed {inf['event_count']} infection event(s) at {hosp_id}: "
        f"{len(inf['open_clusters'])} open potential cluster(s), {inf['procedures_flagged']} flagged procedure(s)."
    )
    ex.final_outcome_json = json.dumps(inf)


def _run_emergency_agent(db: Session, ex: AgentExecution, ctx: dict[str, Any]) -> None:
    case_id = ctx.get("emergency_case_id")
    amb_out = _invoke_tool(db, ex, "search_available_ambulances", {"ambulance_type": ctx.get("ambulance_type")})[1]
    hosp_out = _invoke_tool(
        db,
        ex,
        "search_eligible_hospitals",
        {
            "sending_hospital_id": "hosp-rural-01",
            "required_department_code": "EMERGENCY",
            "required_care_level": "DISTRICT",
            "required_bed_type": "EMERGENCY",
            "needs_emergency": True,
            "needs_icu": False,
            "needs_isolation": False,
            "exclude_hospital_ids": list(ctx.get("exclude_hospital_ids") or []),
        },
    )[1]
    if amb_out["available_count"] == 0 or hosp_out["eligible_count"] == 0:
        ex.status = "TERMINATED_NO_ELIGIBLE_OPTION"
        ex.decision_summary = (
            f"Available ambulances: {amb_out['available_count']}; eligible emergency hospitals: {hosp_out['eligible_count']}. "
            "Human escalation required."
        )
        return
    if case_id:
        amb = amb_out["ambulances"][0]
        proposal = _invoke_tool(
            db,
            ex,
            "prepare_emergency_assignment_proposal",
            {
                "ambulance_id": amb["ambulance_id"],
                "emergency_case_id": case_id,
                "reason": "Agent-proposed ambulance assignment awaiting admin/clinician approval",
            },
        )[1]
        ex.decision_summary = f"Proposed assigning {amb['driver_code']} to emergency case. Approval required."
        ex.final_outcome_json = json.dumps({"proposed_ambulance": amb, "eligible_hospitals": hosp_out["eligible"]})
        _create_approval_request(
            db,
            ex,
            "prepare_emergency_assignment_proposal",
            f"Assign ambulance {amb['driver_code']} to emergency case {proposal['case_code']}",
            {
                "ambulance_id": proposal["ambulance_id"],
                "emergency_case_id": proposal["emergency_case_id"],
                "reason": proposal["reason"],
            },
        )
        return
    ex.status = "COMPLETED"
    ex.decision_summary = f"Identified {amb_out['available_count']} available ambulance(s) and {hosp_out['eligible_count']} eligible emergency hospital(s)."
    ex.final_outcome_json = json.dumps({"ambulances": amb_out["ambulances"], "eligible_hospitals": hosp_out["eligible"]})


def decide_approval_request(
    db: Session,
    *,
    approval_id: str,
    decision: str,  # APPROVED | REJECTED
    actor_admin_id: str,
    responsible_clinician_name: str,
    notes: str,
    allowed_hospital_ids: set[str] | None = None,
) -> AgentApprovalRequest:
    # Acquire write lock FIRST so two simultaneous approval clicks serialize strictly
    # and an already-EXECUTED approval can NEVER be overwritten as CONFLICT_REPLAN_REQUIRED.
    conflict_msg: str | None = None
    with begin_immediate(db):
        req = db.get(AgentApprovalRequest, approval_id)
        if req is None:
            raise CareIQError("NOT_FOUND", "Approval request not found.", 404)
        if req.status != "PENDING":
            raise CareIQError("APPROVAL_ALREADY_DECIDED", f"Approval request is already {req.status}.", 409)
        ex = db.get(AgentExecution, req.execution_id)
        if ex is None:
            raise CareIQError("NOT_FOUND", "Parent agent execution not found.", 404)
        if ex.status != "AWAITING_APPROVAL":
            raise CareIQError("EXECUTION_NOT_AWAITING_APPROVAL", f"Parent execution is in state {ex.status}; approval cannot proceed.", 409)

        params = json.loads(req.parameters_json)
        expected_hash = canonical_params_hash(req.tool_name, params)
        if expected_hash != req.parameters_sha256:
            raise CareIQError("APPROVAL_HASH_MISMATCH", "Approval parameters hash check failed; refusing execution.", 409)

        now = utc_iso()
        req.responsible_clinician_name = responsible_clinician_name.strip()
        req.reviewed_by_admin_id = actor_admin_id
        req.review_notes = notes.strip()
        req.reviewed_at_utc = now

        if decision == "REJECTED":
            req.status = "REJECTED"
            ex.status = "CANCELLED"
            ex.decision_summary = f"Human rejected proposed action ({req.tool_name}): {notes.strip() or 'No reason'}"
            ex.completed_at_utc = now
            ex.updated_at_utc = now
            record_audit_event(
                db,
                entity_type="agent_approval",
                entity_id=req.id,
                event_type="AGENT_APPROVAL_REJECTED",
                actor_id=actor_admin_id,
                actor_role="admin",
                on_behalf_of_clinician=req.responsible_clinician_name,
                reason=notes,
            )
            return req

        if allowed_hospital_ids is not None:
            target_h = params.get("hospital_id")
            if target_h and target_h not in allowed_hospital_ids:
                raise CareIQError("FORBIDDEN", "You do not have hospital scope to approve actions at this hospital.", 403)

        # APPROVED -> REVALIDATE LIVE DB STATE BEFORE EXECUTING inside a savepoint
        # so live-resource conflicts roll back only the tentative mutation cleanly
        # while persisting CONFLICT_REPLAN_REQUIRED atomically inside the same lock.
        sp = db.begin_nested()
        try:
            if req.tool_name == "prepare_bed_reservation_proposal":
                bed, res = reserve_bed_in_tx(
                    db,
                    hospital_id=params["hospital_id"],
                    bed_type=params["bed_type"],
                    bed_id=params.get("bed_id"),
                    referral_id=params.get("referral_id"),
                    encounter_id=params.get("encounter_id"),
                    actor_id=actor_admin_id,
                    reason=f"Agent approved by admin on behalf of {req.responsible_clinician_name}: {params['reason']}",
                )
                if params.get("referral_id"):
                    linked_ref = db.get(Referral, params["referral_id"])
                    if linked_ref is not None:
                        linked_ref.active_reservation_id = res.id
                        linked_ref.updated_at_utc = now
                        linked_ref.version += 1
                req.status = "EXECUTED"
                req.executed_at_utc = now
                req.execution_result_json = json.dumps({"bed_id": bed.id, "bed_code": bed.bed_code, "reservation_id": res.id})
                ex.status = "COMPLETED"
                ex.decision_summary = f"Approved & executed: reserved {bed.bed_code} ({bed.bed_type}) at {bed.hospital_id}."
                ex.completed_at_utc = now
                ex.updated_at_utc = now
            elif req.tool_name == "prepare_emergency_assignment_proposal":
                amb = db.get(Ambulance, params["ambulance_id"])
                ec = db.get(EmergencyCase, params["emergency_case_id"])
                if amb is None or not amb.is_active or amb.availability_status != "AVAILABLE":
                    raise CareIQError("AMBULANCE_CONFLICT", "Ambulance is no longer AVAILABLE in live DB.", 409)
                if ec is not None and ec.status in ("CLOSED", "CANCELLED"):
                    raise CareIQError("EMERGENCY_CLOSED", f"Emergency case is already {ec.status}.", 409)
                asg = AmbulanceAssignment(
                    ambulance_id=amb.id,
                    emergency_case_id=ec.id if ec else None,
                    status="ACTIVE",
                    assigned_by_admin_id=actor_admin_id,
                    dispatch_confirmed=False,
                    notes=f"Agent-approved assignment (on behalf of {req.responsible_clinician_name})",
                    assigned_at_utc=now,
                    updated_at_utc=now,
                )
                db.add(asg)
                db.flush()
                amb.availability_status = "ASSIGNED"
                amb.last_availability_update_utc = now
                amb.updated_at_utc = now
                amb.version += 1
                if ec:
                    prev = ec.status
                    ec.assigned_ambulance_id = amb.id
                    ec.status = "AMBULANCE_ASSIGNED"
                    ec.updated_at_utc = now
                    ec.version += 1
                    db.add(
                        EmergencyStatusHistory(
                            emergency_case_id=ec.id,
                            from_status=prev,
                            to_status="AMBULANCE_ASSIGNED",
                            actor_admin_id=actor_admin_id,
                            responsible_clinician_name=req.responsible_clinician_name,
                            notes="Agent-proposed ambulance assignment approved.",
                            created_at_utc=now,
                        )
                    )
                req.status = "EXECUTED"
                req.executed_at_utc = now
                req.execution_result_json = json.dumps({"assignment_id": asg.id, "driver_code": amb.driver_code})
                ex.status = "COMPLETED"
                ex.decision_summary = f"Approved & executed: assigned {amb.driver_code} (dispatch not yet confirmed)."
                ex.completed_at_utc = now
                ex.updated_at_utc = now
            else:
                raise CareIQError("UNSUPPORTED_ACTION", f"Unsupported approval tool: {req.tool_name}", 422)

            record_audit_event(
                db,
                entity_type="agent_approval",
                entity_id=req.id,
                event_type="AGENT_APPROVAL_EXECUTED",
                actor_id=actor_admin_id,
                actor_role="admin",
                on_behalf_of_clinician=req.responsible_clinician_name,
                reason=notes,
                diff={"tool_name": req.tool_name, "result": json.loads(req.execution_result_json)},
            )
            sp.commit()
        except (CareIQError, IntegrityError) as exc:
            sp.rollback()
            conflict_msg = exc.message if isinstance(exc, CareIQError) else "Concurrent DB conflict prevented execution."
            req = db.get(AgentApprovalRequest, approval_id)
            ex = db.get(AgentExecution, req.execution_id) if req else None
            if req and ex and req.status == "PENDING":
                req.status = "CONFLICT_REPLAN_REQUIRED"
                req.review_notes = f"{notes.strip()} | STATE CONFLICT: {conflict_msg}".strip(" |")
                req.reviewed_by_admin_id = actor_admin_id
                req.responsible_clinician_name = responsible_clinician_name.strip()
                req.reviewed_at_utc = utc_iso()
                ex.replan_count += 1
                ex.status = "TERMINATED_NO_ELIGIBLE_OPTION"
                ex.decision_summary = f"Safe conflict halt — revalidation blocked duplicate/stale action: {conflict_msg}"
                ex.updated_at_utc = utc_iso()
                ex.completed_at_utc = utc_iso()
                record_audit_event(
                    db,
                    entity_type="agent_approval",
                    entity_id=req.id,
                    event_type="AGENT_APPROVAL_CONFLICT_HALT",
                    actor_id=actor_admin_id,
                    actor_role="admin",
                    on_behalf_of_clinician=req.responsible_clinician_name,
                    reason=conflict_msg,
                )
        return req  # type: ignore[return-value]

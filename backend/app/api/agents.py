"""Admin-protected Supervised Agentic AI API endpoints."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.orchestrator import (
    TWELVE_COMPONENTS,
    decide_approval_request,
    run_agent_execution,
)
from app.agents.tools import CAPABILITY_ALLOWLISTS, list_tool_metadata
from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import AgentApprovalRequest, AgentExecution, AgentToolCall
from app.security.auth import AuthenticatedUser, require_roles

router = APIRouter(prefix="/api/v1/agents", tags=["agents"])


class RunAgentRequest(BaseModel):
    agent_capability: str
    goal_text: str = Field(min_length=4, max_length=800)
    context: dict[str, Any] = Field(default_factory=dict)
    scenario_code: str | None = Field(default=None, max_length=40)
    max_steps: int = Field(default=10, ge=1, le=15)
    max_tool_calls: int = Field(default=12, ge=1, le=20)


class ApprovalDecisionPayload(BaseModel):
    decision: str = Field(pattern="^(APPROVED|REJECTED)$")
    responsible_clinician_name: str = Field(min_length=2, max_length=160)
    notes: str = Field(default="", max_length=600)


def _serialize_execution(e: AgentExecution) -> dict:
    return {
        "id": e.id,
        "agent_capability": e.agent_capability,
        "scenario_code": e.scenario_code,
        "goal_text": e.goal_text,
        "reasoning_mode": e.reasoning_mode,
        "patient_id": e.patient_id,
        "referral_id": e.referral_id,
        "emergency_case_id": e.emergency_case_id,
        "hospital_id": e.hospital_id,
        "status": e.status,
        "step_count": e.step_count,
        "max_steps": e.max_steps,
        "tool_call_count": e.tool_call_count,
        "max_tool_calls": e.max_tool_calls,
        "replan_count": e.replan_count,
        "retry_count": e.retry_count,
        "decision_summary": e.decision_summary,
        "final_outcome": json.loads(e.final_outcome_json or "{}"),
        "error_message": e.error_message,
        "duration_ms": e.duration_ms,
        "actor_admin_id": e.actor_admin_id,
        "created_at_utc": e.created_at_utc,
        "updated_at_utc": e.updated_at_utc,
        "completed_at_utc": e.completed_at_utc,
    }


def _serialize_approval(a: AgentApprovalRequest) -> dict:
    return {
        "id": a.id,
        "execution_id": a.execution_id,
        "tool_name": a.tool_name,
        "proposed_action_summary": a.proposed_action_summary,
        "parameters": json.loads(a.parameters_json or "{}"),
        "parameters_sha256": a.parameters_sha256,
        "status": a.status,
        "responsible_clinician_name": a.responsible_clinician_name,
        "reviewed_by_admin_id": a.reviewed_by_admin_id,
        "review_notes": a.review_notes,
        "execution_result": json.loads(a.execution_result_json or "{}"),
        "created_at_utc": a.created_at_utc,
        "reviewed_at_utc": a.reviewed_at_utc,
        "executed_at_utc": a.executed_at_utc,
    }


@router.get("/architecture")
def get_agent_architecture(_auth: AuthenticatedUser = Depends(require_roles("admin"))) -> dict:
    return {
        "components": TWELVE_COMPONENTS,
        "capabilities": CAPABILITY_ALLOWLISTS,
        "tools": list_tool_metadata(),
        "guide_note": (
            "Mapped directly to the supplied 9-page Agentic AI System Learning Guide "
            "(p. 2 twelve components, p. 5 Autonomy 0-5 scale, p. 6 lifecycle & stopping conditions, "
            "p. 7 essential vs optional capabilities, and p. 9 twelve-item assessment checklist)."
        ),
    }


@router.get("/executions")
def list_agent_executions(
    capability: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    q = db.query(AgentExecution)
    if capability and capability != "ALL":
        q = q.filter(AgentExecution.agent_capability == capability)
    if status and status != "ALL":
        q = q.filter(AgentExecution.status == status)
    rows = q.order_by(AgentExecution.created_at_utc.desc()).limit(limit).all()
    pending_approvals = (
        db.query(AgentApprovalRequest)
        .filter(AgentApprovalRequest.status == "PENDING")
        .order_by(AgentApprovalRequest.created_at_utc.desc())
        .all()
    )
    return {
        "items": [_serialize_execution(r) for r in rows],
        "pending_approvals": [_serialize_approval(a) for a in pending_approvals],
    }


@router.get("/executions/{execution_id}")
def get_agent_execution_detail(
    execution_id: str,
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    ex = db.get(AgentExecution, execution_id)
    if ex is None:
        raise CareIQError("NOT_FOUND", "Agent execution not found.", 404)
    tools = (
        db.query(AgentToolCall)
        .filter(AgentToolCall.execution_id == ex.id)
        .order_by(AgentToolCall.step_index.asc())
        .all()
    )
    approvals = (
        db.query(AgentApprovalRequest)
        .filter(AgentApprovalRequest.execution_id == ex.id)
        .order_by(AgentApprovalRequest.created_at_utc.asc())
        .all()
    )
    return {
        "execution": _serialize_execution(ex),
        "tool_calls": [
            {
                "id": t.id,
                "step_index": t.step_index,
                "tool_name": t.tool_name,
                "permission_tier": t.permission_tier,
                "arguments": json.loads(t.arguments_json or "{}"),
                "output": json.loads(t.output_json or "{}"),
                "observation_summary": t.observation_summary,
                "is_replan_trigger": t.is_replan_trigger,
                "status": t.status,
                "error_message": t.error_message,
                "duration_ms": t.duration_ms,
                "created_at_utc": t.created_at_utc,
            }
            for t in tools
        ],
        "approvals": [_serialize_approval(a) for a in approvals],
    }


@router.post("/executions", status_code=201)
def create_and_run_agent(
    payload: RunAgentRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    ex = run_agent_execution(
        db,
        actor_admin_id=auth.id,
        capability=payload.agent_capability,
        goal_text=payload.goal_text,
        context=payload.context,
        scenario_code=payload.scenario_code,
        max_steps=payload.max_steps,
        max_tool_calls=payload.max_tool_calls,
    )
    return get_agent_execution_detail(ex.id, auth, db)


@router.post("/executions/{execution_id}/cancel")
def cancel_agent_execution(
    execution_id: str,
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    ex = db.get(AgentExecution, execution_id)
    if ex is None:
        raise CareIQError("NOT_FOUND", "Agent execution not found.", 404)
    if ex.status in ("COMPLETED", "FAILED", "CANCELLED"):
        raise CareIQError("ALREADY_TERMINAL", f"Execution is already {ex.status}.", 409)
    now = utc_iso()
    ex.status = "CANCELLED"
    ex.decision_summary = "Cancelled by administrator."
    ex.completed_at_utc = now
    ex.updated_at_utc = now
    for pending_req in (
        db.query(AgentApprovalRequest)
        .filter(AgentApprovalRequest.execution_id == ex.id, AgentApprovalRequest.status == "PENDING")
        .all()
    ):
        pending_req.status = "REJECTED"
        pending_req.review_notes = "Parent execution cancelled by administrator."
        pending_req.reviewed_at_utc = now
    db.commit()
    return {"execution": _serialize_execution(ex)}


@router.post("/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionPayload,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    req = decide_approval_request(
        db,
        approval_id=approval_id,
        decision=payload.decision,
        actor_admin_id=auth.id,
        responsible_clinician_name=payload.responsible_clinician_name,
        notes=payload.notes,
        allowed_hospital_ids=auth.hospital_ids,
    )
    return {"approval": _serialize_approval(req)}

"""GenAI jobs, artifacts, cancellation, and human review API."""

from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.providers import ProviderExecutionError, resolve_provider
from app.ai.schemas import PROMPT_VERSION, SCHEMA_VERSION, TaskType
from app.ai.verifier import SourceChunk, verify_structured_output
from app.core.config import get_settings
from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import (
    AIArtifact,
    AIJob,
    ClinicalNote,
    Discrepancy,
    Document,
    ExtractedFact,
    InfectionCluster,
    Observation,
    Patient,
)
from app.security.auth import (
    AuthenticatedUser,
    ai_rate_limiter,
    can_view_patient,
    get_current_user,
    require_roles,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])


class RunAITaskRequest(BaseModel):
    task_type: TaskType
    patient_id: str | None = None
    document_ids: list[str] = Field(default_factory=list)
    note_ids: list[str] = Field(default_factory=list)
    entity_id: str | None = None
    mode_preference: str = Field(default="auto", pattern="^(auto|manual_template)$")
    metadata: dict = Field(default_factory=dict)


def _serialize_job(job: AIJob, artifact: AIArtifact | None = None) -> dict:
    payload = {
        "id": job.id,
        "task_type": job.task_type,
        "mode": job.mode,
        "provider": job.provider,
        "model_id": job.model_id,
        "prompt_version": job.prompt_version,
        "patient_id": job.patient_id,
        "source_ids": json.loads(job.source_ids_json or "[]"),
        "input_hash": job.input_hash,
        "status": job.status,
        "attempt_count": job.attempt_count,
        "latency_ms": job.latency_ms,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "created_at_utc": job.created_at_utc,
        "completed_at_utc": job.completed_at_utc,
    }
    if artifact is not None:
        payload["artifact"] = {
            "id": artifact.id,
            "schema_version": artifact.schema_version,
            "output": json.loads(artifact.output_json),
            "validation_report": json.loads(artifact.validation_report_json or "{}"),
            "review_status": artifact.review_status,
            "reviewed_by_id": artifact.reviewed_by_id,
            "review_notes": artifact.review_notes,
            "reviewed_at_utc": artifact.reviewed_at_utc,
            "created_at_utc": artifact.created_at_utc,
        }
    return payload


@router.post("/tasks", status_code=201)
def run_ai_task(
    payload: RunAITaskRequest,
    auth: AuthenticatedUser = Depends(
        require_roles("sending_clinician", "receiving_clinician", "discharge_clinician", "infection_reviewer")
    ),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    if not ai_rate_limiter.check_and_record(f"ai:{auth.id}", settings.ai_rate_limit_per_minute, 60):
        raise CareIQError(
            "RATE_LIMITED",
            "AI task rate limit exceeded. Please wait briefly before retrying.",
            429,
        )

    chunks: list[SourceChunk] = []
    source_ids: list[str] = []
    # Allow-list metadata keys per task type (never inject arbitrary client keys into prompt!)
    _ALLOWED_META_KEYS = {
        "DRAFT_REFERRAL": {"patient_name", "age", "sex", "chief_complaint", "priority", "reasons", "target_hospital", "department", "treatment_given"},
        "DRAFT_DISCHARGE": {"patient_name", "investigations_summary", "medications", "followup_summary"},
        "SUMMARIZE_CLUSTER": {"ward", "category", "distinct_patients", "event_count", "window_hours", "why_flagged"},
        "EXPLAIN_DISCREPANCY": {"title", "explanation_deterministic", "possible_explanation"},
    }
    allowed_keys = _ALLOWED_META_KEYS.get(payload.task_type, set())
    meta = {k: v for k, v in (payload.metadata or {}).items() if k in allowed_keys}

    if payload.patient_id:
        patient = db.get(Patient, payload.patient_id)
        if patient is None:
            raise CareIQError("NOT_FOUND", "Patient not found.", 404)
        if not can_view_patient(db, auth, patient.id, patient.origin_hospital_id):
            raise CareIQError("FORBIDDEN", "Not authorized for this patient.", 403)
        meta.setdefault("patient_name", patient.full_name)
        meta.setdefault("age", patient.age)
        meta.setdefault("sex", patient.sex)

    # Load specified documents
    for did in payload.document_ids:
        doc = db.get(Document, did)
        if doc is None:
            continue
        if payload.patient_id and doc.patient_id != payload.patient_id:
            raise CareIQError("FORBIDDEN", "Document does not belong to specified patient.", 403)
        pat = db.get(Patient, doc.patient_id)
        if pat is None or not can_view_patient(db, auth, pat.id, pat.origin_hospital_id):
            raise CareIQError("FORBIDDEN", "Not authorized for document.", 403)
        source_ids.append(doc.id)
        for pg in doc.pages:
            chunks.append(
                SourceChunk(
                    source_id=doc.id,
                    page=pg.page_number,
                    label=doc.original_filename_sanitized,
                    text=pg.text_content,
                )
            )

    # Load specified notes
    for nid in payload.note_ids:
        note = db.get(ClinicalNote, nid)
        if note is None:
            continue
        if payload.patient_id and note.patient_id != payload.patient_id:
            raise CareIQError("FORBIDDEN", "Note does not belong to specified patient.", 403)
        pat = db.get(Patient, note.patient_id)
        if pat is None or not can_view_patient(db, auth, pat.id, pat.origin_hospital_id):
            raise CareIQError("FORBIDDEN", "Not authorized for note.", 403)
        source_ids.append(note.id)
        chunks.append(SourceChunk(source_id=note.id, page=1, label=note.title, text=note.body))

    # Optional entity enrichment for discrepancy or cluster explanations (strictly authorized!)
    authorized_disc_id: str | None = None
    authorized_cluster_id: str | None = None
    if payload.task_type == "EXPLAIN_DISCREPANCY" and payload.entity_id:
        disc = db.get(Discrepancy, payload.entity_id)
        if disc is None:
            raise CareIQError("NOT_FOUND", "Discrepancy not found.", 404)
        if payload.patient_id and disc.patient_id != payload.patient_id:
            raise CareIQError("FORBIDDEN", "Discrepancy does not belong to specified patient.", 403)
        disc_pat = db.get(Patient, disc.patient_id)
        if disc_pat is None or not can_view_patient(db, auth, disc_pat.id, disc_pat.origin_hospital_id):
            raise CareIQError("FORBIDDEN", "Not authorized to access this discrepancy.", 403)
        authorized_disc_id = disc.id
        meta["title"] = disc.title
        meta["explanation_deterministic"] = disc.explanation_deterministic
        meta["possible_explanation"] = disc.possible_explanation or ""
        source_ids.append(disc.id)
        chunks.append(
            SourceChunk(
                source_id=disc.id,
                page=1,
                label=disc.title,
                text=f"{disc.explanation_deterministic} | A={disc.source_a_ref_json} | B={disc.source_b_ref_json}",
            )
        )
    elif payload.task_type == "SUMMARIZE_CLUSTER" and payload.entity_id:
        cluster = db.get(InfectionCluster, payload.entity_id)
        if cluster is None:
            raise CareIQError("NOT_FOUND", "Cluster not found.", 404)
        if not auth.can_access_hospital(cluster.hospital_id):
            raise CareIQError("FORBIDDEN", "Not authorized for this hospital's cluster.", 403)
        authorized_cluster_id = cluster.id
        meta["category"] = cluster.category
        meta["distinct_patients"] = cluster.distinct_patient_count
        meta["event_count"] = cluster.event_count
        meta["why_flagged"] = cluster.why_flagged
        source_ids.append(cluster.id)
        chunks.append(
            SourceChunk(
                source_id=cluster.id,
                page=1,
                label=f"Cluster {cluster.id}",
                text=cluster.why_flagged,
            )
        )

    # If SUMMARIZE_PATIENT and no explicit docs/notes provided, gather patient's documents/notes
    if payload.task_type == "SUMMARIZE_PATIENT" and payload.patient_id and not chunks:
        for d in db.query(Document).filter(Document.patient_id == payload.patient_id).all():
            source_ids.append(d.id)
            for pg in d.pages:
                if pg.text_content.strip():
                    chunks.append(SourceChunk(source_id=d.id, page=pg.page_number, label=d.original_filename_sanitized, text=pg.text_content))
        for n in db.query(ClinicalNote).filter(ClinicalNote.patient_id == payload.patient_id).all():
            source_ids.append(n.id)
            chunks.append(SourceChunk(source_id=n.id, page=1, label=n.title, text=n.body))

    input_hash = hashlib.sha256(
        json.dumps({"task": payload.task_type, "sources": source_ids, "meta": meta}, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    provider = resolve_provider(payload.mode_preference)
    provisional_mode = (
        "LIVE"
        if provider.__class__.__name__ == "GeminiProvider"
        else "TEST_MOCK"
        if "Mock" in provider.__class__.__name__
        else "MANUAL_TEMPLATE"
    )
    job = AIJob(
        task_type=payload.task_type,
        mode=provisional_mode,
        provider=provider.__class__.__name__,
        model_id=getattr(provider, "model_id", "deterministic-template-v1"),
        prompt_version=PROMPT_VERSION,
        patient_id=payload.patient_id,
        source_ids_json=json.dumps(source_ids),
        input_hash=input_hash,
        status="RUNNING",
        attempt_count=1,
        requested_by_id=auth.id,
        hospital_id=auth.primary_hospital_id,
        created_at_utc=utc_iso(),
    )
    db.add(job)
    db.commit()

    try:
        result = provider.generate(payload.task_type, chunks, meta)
        verified_output, validation_report = verify_structured_output(result.output, chunks)
        job.mode = result.mode
        job.provider = result.provider
        job.model_id = result.model_id
        job.prompt_version = result.prompt_version
        job.status = "SUCCEEDED"
        job.attempt_count = result.attempts
        job.latency_ms = result.latency_ms
        job.completed_at_utc = utc_iso()

        artifact = AIArtifact(
            ai_job_id=job.id,
            schema_version=SCHEMA_VERSION,
            output_json=verified_output.model_dump_json(),
            validation_report_json=json.dumps(validation_report, ensure_ascii=False),
            review_status="DRAFT",
            created_at_utc=utc_iso(),
        )
        db.add(artifact)
        db.flush()

        # Persist extracted facts for document extraction tasks
        if payload.task_type == "EXTRACT_DOCUMENT":
            for f in verified_output.facts:
                if db.get(Document, f.source_id) is not None:
                    db.add(
                        ExtractedFact(
                            document_id=f.source_id,
                            ai_job_id=job.id,
                            concept=f.concept,
                            raw_value=f.value,
                            unit=f.unit,
                            observed_at_raw=f.observed_at,
                            page_number=f.page,
                            evidence_quote=f.evidence_quote,
                            quote_verified=True,
                            missing_flag=f.value is None,
                            extraction_version=PROMPT_VERSION,
                            review_status="DRAFT",
                            created_at_utc=utc_iso(),
                        )
                    )

        # Link artifact to strictly authorized discrepancy / cluster only
        if authorized_disc_id:
            disc = db.get(Discrepancy, authorized_disc_id)
            if disc is not None:
                disc.ai_explanation_artifact_id = artifact.id
        elif authorized_cluster_id:
            cluster = db.get(InfectionCluster, authorized_cluster_id)
            if cluster is not None:
                cluster.ai_summary_artifact_id = artifact.id

        record_audit_event(
            db,
            entity_type="ai_job",
            entity_id=job.id,
            event_type="AI_JOB_SUCCEEDED",
            actor_id=auth.id,
            actor_role=auth.primary_role,
            hospital_id=auth.primary_hospital_id,
            diff={
                "task_type": job.task_type,
                "mode": job.mode,
                "model_id": job.model_id,
                "verified_facts": validation_report["verified_facts_count"],
                "rejected_facts": validation_report["rejected_facts_count"],
            },
        )
        db.commit()
        return _serialize_job(job, artifact)

    except ProviderExecutionError as exc:
        job.status = "FAILED"
        job.error_code = exc.code
        job.error_message = exc.message
        job.completed_at_utc = utc_iso()
        record_audit_event(
            db,
            entity_type="ai_job",
            entity_id=job.id,
            event_type="AI_JOB_FAILED",
            actor_id=auth.id,
            actor_role=auth.primary_role,
            hospital_id=auth.primary_hospital_id,
            reason=exc.code,
        )
        db.commit()
        return _serialize_job(job, None)


@router.get("/jobs")
def list_ai_jobs(
    patient_id: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    q = db.query(AIJob).filter(AIJob.hospital_id.in_(list(auth.hospital_ids)))
    if patient_id:
        q = q.filter(AIJob.patient_id == patient_id)
    total = q.count()
    jobs = q.order_by(AIJob.created_at_utc.desc()).offset((page - 1) * page_size).limit(page_size).all()
    items = []
    for j in jobs:
        art = db.query(AIArtifact).filter(AIArtifact.ai_job_id == j.id).first()
        items.append(_serialize_job(j, art))
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/jobs/{job_id}")
def get_ai_job(
    job_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    job = db.get(AIJob, job_id)
    if job is None:
        raise CareIQError("NOT_FOUND", "AI job not found.", 404)
    if job.hospital_id not in auth.hospital_ids:
        raise CareIQError("FORBIDDEN", "Not authorized to inspect this AI job.", 403)
    art = db.query(AIArtifact).filter(AIArtifact.ai_job_id == job.id).first()
    return _serialize_job(job, art)


@router.post("/jobs/{job_id}/cancel")
def cancel_ai_job(
    job_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    job = db.get(AIJob, job_id)
    if job is None:
        raise CareIQError("NOT_FOUND", "AI job not found.", 404)
    if job.hospital_id not in auth.hospital_ids:
        raise CareIQError("FORBIDDEN", "Not authorized to cancel this AI job.", 403)
    if job.status not in {"QUEUED", "RUNNING"}:
        raise CareIQError("INVALID_STATE", f"Job in state '{job.status}' cannot be cancelled.", 409)
    job.status = "CANCELLED"
    job.completed_at_utc = utc_iso()
    db.commit()
    return _serialize_job(job, None)


class ReviewArtifactRequest(BaseModel):
    decision: str = Field(pattern="^(APPROVED|EDITED|REJECTED)$")
    review_notes: str = Field(default="", max_length=1000)
    edited_summary: str | None = None
    promote_facts_to_observations: bool = False


@router.post("/artifacts/{artifact_id}/review")
def review_ai_artifact(
    artifact_id: str,
    payload: ReviewArtifactRequest,
    auth: AuthenticatedUser = Depends(
        require_roles("sending_clinician", "receiving_clinician", "discharge_clinician", "infection_reviewer")
    ),
    db: Session = Depends(get_db),
) -> dict:
    art = db.get(AIArtifact, artifact_id)
    if art is None:
        raise CareIQError("NOT_FOUND", "AI artifact not found.", 404)
    job = db.get(AIJob, art.ai_job_id)
    if job is None or job.hospital_id not in auth.hospital_ids:
        raise CareIQError("FORBIDDEN", "Not authorized to review this AI artifact.", 403)

    output_data = json.loads(art.output_json)
    if payload.decision == "EDITED" and payload.edited_summary is not None:
        output_data["summary"] = payload.edited_summary
        output_data["draft_text"] = payload.edited_summary
        art.output_json = json.dumps(output_data, ensure_ascii=False)

    art.review_status = payload.decision
    art.reviewed_by_id = auth.id
    art.review_notes = payload.review_notes
    art.reviewed_at_utc = utc_iso()

    promoted = 0
    if payload.decision in {"APPROVED", "EDITED"} and payload.promote_facts_to_observations and job.patient_id:
        facts = db.query(ExtractedFact).filter(ExtractedFact.ai_job_id == job.id, ExtractedFact.quote_verified.is_(True)).all()
        for ef in facts:
            ef.review_status = payload.decision
            ef.reviewed_by_id = auth.id
            ef.reviewed_at_utc = utc_iso()
            if ef.raw_value is None:
                continue
            cat = (
                "ALLERGY" if "allergy" in ef.concept else
                "MEDICATION" if "medication" in ef.concept else
                "LATERALITY" if "laterality" in ef.concept else
                "DIAGNOSIS" if "diagnosis" in ef.concept else
                "VITAL" if ef.concept in {"blood_pressure", "spo2", "heart_rate", "temperature", "respiratory_rate"} else
                "DEMOGRAPHIC" if ef.concept == "age" else
                "LAB"
            )
            num_val = None
            try:
                num_val = float(ef.raw_value.split("/")[0].strip())
            except Exception:
                pass
            doc = db.get(Document, ef.document_id)
            lat = None
            lv = ef.raw_value.lower()
            if "left" in lv:
                lat = "LEFT"
            elif "right" in lv:
                lat = "RIGHT"
            elif "bilateral" in lv:
                lat = "BILATERAL"
            db.add(
                Observation(
                    patient_id=job.patient_id,
                    encounter_id=doc.encounter_id if doc else None,
                    category=cat,
                    concept_code="kidney_stone" if "kidney_stone" in ef.concept else ef.concept,
                    concept_label=ef.concept.replace("_", " ").title(),
                    value_text=ef.raw_value,
                    value_numeric=num_val,
                    unit=ef.unit,
                    normalized_value=num_val,
                    normalized_unit=ef.unit,
                    laterality=lat if cat == "LATERALITY" else None,
                    observed_at_utc=doc.document_date_utc if doc and doc.document_date_utc else utc_iso(),
                    source_type="EXTRACTED",
                    source_label=doc.original_filename_sanitized if doc else "Extracted Document",
                    source_doc_id=ef.document_id,
                    source_page=ef.page_number,
                    evidence_quote=ef.evidence_quote,
                    verification_status="VERIFIED",
                    created_by_id=auth.id,
                    created_at_utc=utc_iso(),
                )
            )
            promoted += 1

    record_audit_event(
        db,
        entity_type="ai_artifact",
        entity_id=art.id,
        event_type=f"AI_ARTIFACT_{payload.decision}",
        actor_id=auth.id,
        actor_role=auth.primary_role,
        hospital_id=auth.primary_hospital_id,
        reason=payload.review_notes,
        diff={"promoted_observations": promoted},
    )
    db.commit()
    return {
        "artifact_id": art.id,
        "review_status": art.review_status,
        "promoted_observations": promoted,
    }

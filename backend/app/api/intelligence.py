"""Admin Intelligence API: Dataset Registry, Model Registry, Evaluations, System Health,
Unified Patient Timeline, AI Lab live model inference, and Demo Center scenarios.

ZERO fabricated metrics, ZERO hardcoded predictions.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import APP_VERSION
from app.agents.orchestrator import run_agent_execution
from app.core.config import PROJECT_ROOT, get_settings
from app.core.database import get_db
from app.core.errors import CareIQError
from app.services.storage import is_blob_storage_enabled, storage_backend_name
from app.models import (
    AIJob,
    Ambulance,
    AmbulanceAssignment,
    AuditEvent,
    BedEvent,
    DischargePlan,
    Discrepancy,
    Document,
    EmergencyCase,
    Encounter,
    FollowupAppointment,
    InfectionEvent,
    Patient,
    PatientRegistration,
    Referral,
    ReferralEvent,
)
from app.security.auth import AuthenticatedUser, can_view_patient, require_roles
from app.services.ml_registry import (
    BED_MODEL_SPECS,
    HEART_MODEL_SPECS,
    get_bed_model_info,
    get_heart_model_info,
    predict_bed_occupancy,
    predict_heart_risk,
)

router = APIRouter(prefix="/api/v1/intelligence", tags=["intelligence"])

EVAL_RESULTS_PATH = PROJECT_ROOT / "evaluation" / "results.json"


def _models_dir() -> Path:
    return get_settings().models_dir


def _datasets_dir() -> Path:
    return get_settings().datasets_dir


class HeartPredictRequest(BaseModel):
    age: float = Field(ge=1, le=120)
    sex: float = Field(ge=0, le=1)
    cp: float = Field(ge=0, le=4)
    trestbps: float = Field(ge=0, le=260)  # 0 allowed so v2/v3 clean_impossible_zeros can convert -> NaN
    chol: float = Field(ge=0, le=700)      # 0 allowed so v2/v3 clean_impossible_zeros can convert -> NaN
    fbs: float | None = Field(default=None, ge=0, le=1)
    restecg: float | None = Field(default=None, ge=0, le=2)
    thalach: float | None = Field(default=None, ge=40, le=250)
    exang: float | None = Field(default=None, ge=0, le=1)
    oldpeak: float | None = Field(default=None, ge=0, le=10)
    slope: float | None = Field(default=None, ge=0, le=3)
    ca: float | None = Field(default=None, ge=0, le=4)
    thal: float | None = Field(default=None, ge=0, le=7)
    model_version: str | None = Field(default=None, pattern="^(v1|v2|v3)$")
    threshold_mode: str = Field(default="default", pattern="^(default|youden|screening_sens85)$")


class BedRidgePredictRequest(BaseModel):
    current_occ: float = Field(ge=0, le=200)
    planned_adm: float = Field(ge=0, le=50)
    emergencies: float = Field(ge=0, le=50)
    expected_disch: float = Field(ge=0, le=50)
    is_weekend: bool = False
    capacity: float | None = Field(default=None, ge=1, le=500)
    model_version: str | None = Field(default=None, pattern="^(v1|v2)$")


class DemoScenarioRunRequest(BaseModel):
    scenario_id: str


def _safe_load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


@router.get("/datasets")
def get_dataset_registry(_auth: AuthenticatedUser = Depends(require_roles("admin"))) -> dict:
    heart_meta = _safe_load_json(_models_dir() / "heart_disease_metrics.json")
    heart_zip = _datasets_dir() / "uci_heart_disease" / "heart_disease.zip"
    unseen_pdf = _datasets_dir() / "synthetic_pdfs" / "unseen_demo_report.pdf"
    return {
        "datasets": [
            {
                "id": "DS-01-SYNTH-OPS",
                "name": "CareIQ Synthetic Hospital Operational Dataset",
                "publisher": "CareIQ Local Deterministic Seeder (seed.py)",
                "url": "local://backend/seed.py",
                "version": "2.0-CR",
                "license": "Academic Synthetic Data — No PHI",
                "status": "ACTIVE_IN_DB",
                "size": "SQLite local database (12 patients, 139 beds, 4 hospitals, 5 demo ambulances)",
                "restrictions": "Fictional demonstration data only. Not representative of real patient epidemiology.",
                "intended_use": "End-to-end workflows, PS-001/PS-002/PS-003/PS9/PS10, CR intake, emergency & agentic demos.",
                "limitations": "Non-clinical synthetic distributions; fictional non-dialable phone placeholders.",
            },
            {
                "id": "DS-02-SYNTH-BED90",
                "name": "Synthetic 90-Day ICU Occupancy Time Series",
                "publisher": "CareIQ training/train_bed_forecast.py (seed=2026)",
                "url": "local://training/train_bed_forecast.py",
                "version": "1.0",
                "license": "Academic Synthetic Data",
                "status": "USED_FOR_TRAINING",
                "size": "90 chronological daily rows (60 train / 30 test)",
                "restrictions": "Stationary synthetic Poisson/Gaussian series.",
                "intended_use": "Reproducible Ridge vs Persistence forecasting benchmark.",
                "limitations": "Does not capture real seasonal surges, holidays, or multi-ward shocks.",
            },
            {
                "id": "DS-03-UCI-HEART",
                "name": "UCI Heart Disease — Cleveland Cohort (id=45)",
                "publisher": "UCI Machine Learning Repository",
                "url": "https://archive.ics.uci.edu/dataset/45/heart+disease",
                "version": "id=45 (processed.cleveland.data)",
                "license": "CC BY 4.0",
                "status": "DOWNLOADED_AND_TRAINED" if heart_meta else "NOT_DOWNLOADED",
                "size": f"{heart_zip.stat().st_size} bytes (zip)" if heart_zip.is_file() else "Not downloaded",
                "sha256": heart_meta["dataset"]["sha256_processed_cleveland"] if heart_meta else None,
                "restrictions": "Academic ML comparison only — NOT for clinical diagnosis.",
                "intended_use": "Research Track B tabular classification (LogReg vs RandomForest vs MLP).",
                "limitations": "Small historical cohort (n=303, 6 missing cells); lacks external multi-hospital validation.",
            },
            {
                "id": "DS-04-UNSEEN-PDF",
                "name": "Unseen Synthetic Medical Report Fixture",
                "publisher": "scripts/generate_unseen_fixture.py",
                "url": "local://datasets/synthetic_pdfs/unseen_demo_report.pdf",
                "version": "1.0",
                "license": "Academic Synthetic Data",
                "status": "AVAILABLE" if unseen_pdf.is_file() else "MISSING",
                "size": f"{unseen_pdf.stat().st_size} bytes" if unseen_pdf.is_file() else "N/A",
                "restrictions": "Synthetic demonstration PDF for live upload testing.",
                "intended_use": "Live extraction & discrepancy evaluation during academic viva.",
                "limitations": "Digital text PDF (not scanned image OCR sample).",
            },
            {
                "id": "DS-05-GENOMIC-BENCH",
                "name": "Genomic Benchmarks (DNA Regulatory Sequences)",
                "publisher": "ML-Bioinfo-CEITEC",
                "url": "https://github.com/ML-Bioinfo-CEITEC/genomic_benchmarks",
                "version": "Unconfirmed / external",
                "license": "Varies per sub-dataset",
                "status": "BLOCKED_UNCONFIRMED_SCOPE",
                "size": "Not downloaded",
                "restrictions": "Research track A unconfirmed mandatory scope; PyTorch not installed.",
                "intended_use": "Planned regulatory sequence classification experiment (NOT pathogenic mutation diagnosis).",
                "limitations": "No model trained; honestly marked unimplemented.",
            },
            {
                "id": "DS-06-CBIS-DDSM",
                "name": "CBIS-DDSM / Histopathology WSI Candidate (PDF p. 38)",
                "publisher": "The Cancer Imaging Archive / External Pathology Archives",
                "url": "https://www.cancerimagingarchive.net/collection/cbis-ddsm/",
                "version": "External large DICOM/WSI archives",
                "license": "CC BY 3.0 (CBIS-DDSM); varies for WSI datasets",
                "status": "BLOCKED_LARGE_DOWNLOAD",
                "size": "Multi-GB external archive (not downloaded)",
                "restrictions": "Original PDF p. 38 highlights Histopathological Computer Vision (WSIs, MIL, Macenko stain normalization, DenseNet121, DDPM/StyleGAN3) plus mammography/ultrasound; large storage/GPU required.",
                "intended_use": "Research Track C — intentionally NOT substituted silently with tabular UCI id=17.",
                "limitations": "No WSI or mammography imaging model trained in this CPU-lightweight delivery.",
            },
            {
                "id": "DS-07-OASIS3",
                "name": "OASIS-3 Longitudinal MRI Dataset",
                "publisher": "Washington University / OASIS",
                "url": "https://sites.wustl.edu/oasisbrains/home/oasis-3/",
                "version": "Restricted longitudinal cohort",
                "license": "DUA / Credentialed Research Access",
                "status": "BLOCKED_RESTRICTED_ACCESS",
                "size": "Not downloaded",
                "restrictions": "Requires individual approved DUA; cannot be bypassed.",
                "intended_use": "Research Track D longitudinal Alzheimer's progression modeling.",
                "limitations": "No longitudinal progression model trained.",
            },
            {
                "id": "DS-08-MIMIC-IV",
                "name": "MIMIC-IV Clinical Database / Demo",
                "publisher": "MIT / PhysioNet",
                "url": "https://physionet.org/content/mimic-iv-demo/2.2/",
                "version": "2.2",
                "license": "PhysioNet Credentialed / Demo Terms",
                "status": "BLOCKED_UNSUITABLE_OR_CREDENTIALED",
                "size": "Not downloaded",
                "restrictions": "Demo too small for hospital-wide occupancy forecasting; full MIMIC requires CITI credentialing.",
                "intended_use": "Reference hospital operational dataset.",
                "limitations": "Synthetic bed series used instead for PS-002 baseline evaluation.",
            },
        ]
    }


@router.get("/models")
def get_model_registry(_auth: AuthenticatedUser = Depends(require_roles("admin"))) -> dict:
    settings = get_settings()
    active_heart = get_heart_model_info()
    active_bed = get_bed_model_info()
    available_heart_versions = [
        {
            "version_key": k,
            "artifact_path": info["artifact_path"],
            "exists": info["exists"],
            "sha256": info["sha256"],
            "display_name": HEART_MODEL_SPECS[k]["display_name"],
            "load_compatible": info["load_compatible"],
            "sklearn_runtime_version": info["sklearn_runtime_version"],
            "version_warnings": info["version_warnings"],
            "load_error": info["load_error"],
        }
        for k in ("v1", "v2", "v3")
        for info in [get_heart_model_info(k)]
    ]
    available_bed_versions = [
        {
            "version_key": k,
            "artifact_path": info["artifact_path"],
            "exists": info["exists"],
            "sha256": info["sha256"],
            "display_name": BED_MODEL_SPECS[k]["display_name"],
            "load_compatible": info["load_compatible"],
            "sklearn_runtime_version": info["sklearn_runtime_version"],
            "version_warnings": info["version_warnings"],
            "load_error": info["load_error"],
        }
        for k in ("v1", "v2")
        for info in [get_bed_model_info(k)]
    ]
    gemini_configured = bool(settings.gemini_api_key)
    return {
        "active_versions": {
            "heart": active_heart["version_key"],
            "bed": active_bed["version_key"],
        },
        "available_heart_versions": available_heart_versions,
        "available_bed_versions": available_bed_versions,
        "models": [
            {
                "id": "MOD-GENAI-GEMINI",
                "name": f"Google Gemini ({settings.gemini_model})",
                "category": "PRETRAINED_GENAI_API",
                "status": "CONFIGURED_LIVE" if gemini_configured else "NOT_CONFIGURED_MISSING_API_KEY",
                "artifact": "Remote API (google-genai SDK v3.9.0)",
                "version": settings.gemini_model,
                "key_metrics": None,
                "limitations": "Requires GEMINI_API_KEY in .env; gemini-2.5-flash deprecated Dec 1 2026 → gemini-3.5-flash-lite. Synthetic data only.",
            },
            {
                "id": "MOD-FALLBACK-MANUAL",
                "name": "CareIQ Deterministic Template & Regex Extractor",
                "category": "DETERMINISTIC_ALGORITHM",
                "status": "OPERATIONAL",
                "artifact": "backend/app/ai/providers.py",
                "version": "1.1",
                "key_metrics": {"eval_source": "evaluation/results.json"},
                "limitations": "Explicitly labeled MANUAL / TEMPLATE (Not AI). Used honestly when Gemini key is absent or offline.",
            },
            {
                "id": "MOD-PS002-RIDGE",
                "name": active_bed["display_name"],
                "category": "LOCALLY_TRAINED_ML",
                "status": "TRAINED_AND_AVAILABLE" if active_bed["exists"] else "MISSING_ARTIFACT",
                "artifact": active_bed["artifact_path"],
                "version": f"{active_bed['version_key']} ({active_bed['sha256'][:12]})" if active_bed["sha256"] else active_bed["version_key"],
                "key_metrics": active_bed["metrics"],
                "limitations": active_bed["limitations"],
            },
            {
                "id": "MOD-RES02-HEART",
                "name": active_heart["display_name"],
                "category": "LOCALLY_TRAINED_ML",
                "status": "TRAINED_AND_AVAILABLE" if active_heart["exists"] else "MISSING_ARTIFACT",
                "artifact": active_heart["artifact_path"],
                "version": f"{active_heart['version_key']} ({active_heart['sha256'][:12]})" if active_heart["sha256"] else active_heart["version_key"],
                "key_metrics": active_heart["metrics"],
                "limitations": active_heart["limitations"],
            },
            {
                "id": "MOD-RULES-PS001-PS003-PS10",
                "name": "Triage, Discrepancy & Infection Rule Engines",
                "category": "DETERMINISTIC_ALGORITHM",
                "status": "OPERATIONAL",
                "artifact": "backend/app/services/{referrals,discrepancies,infection}.py",
                "version": "1.0",
                "key_metrics": {"eval_source": "evaluation/results.json"},
                "limitations": "Illustrative configurable academic thresholds; human clinician review required.",
            },
            {
                "id": "MOD-RES01-DNA",
                "name": "Research Track A — Genomic Sequence Classifier",
                "category": "BLOCKED_RESEARCH_MODEL",
                "status": "NOT_IMPLEMENTED_SCOPE_UNCONFIRMED",
                "artifact": None,
                "version": None,
                "key_metrics": None,
                "limitations": "Dataset not downloaded; PyTorch not installed; regulatory sequence task != pathogenic mutation diagnosis.",
            },
            {
                "id": "MOD-RES03-BREAST-IMG",
                "name": "Research Track C — Breast Histopathology WSI / Mammography (PDF p. 38)",
                "category": "BLOCKED_RESEARCH_MODEL",
                "status": "BLOCKED_LARGE_DOWNLOAD",
                "artifact": None,
                "version": None,
                "key_metrics": None,
                "limitations": "CBIS-DDSM (~163.6 GB) exceeds free disk; BreaKHis needs PyTorch/GPU. Tabular/ultrasound surrogates NOT substituted.",
            },
            {
                "id": "MOD-RES04-ALZ-LONG",
                "name": "Research Track D — OASIS-2/3 Longitudinal Progression",
                "category": "BLOCKED_RESEARCH_MODEL",
                "status": "BLOCKED_RESTRICTED_ACCESS",
                "artifact": None,
                "version": None,
                "key_metrics": None,
                "limitations": "Requires approved DUA access from Washington University / OASIS (or ADNI).",
            },
        ],
    }


@router.get("/evaluations")
def get_evaluations(_auth: AuthenticatedUser = Depends(require_roles("admin"))) -> dict:
    models_dir = _models_dir()
    return {
        "core_eval": _safe_load_json(EVAL_RESULTS_PATH),
        "bed_forecast_ml": _safe_load_json(models_dir / "bed_forecast_metrics.json"),
        "bed_forecast_v2_ml": _safe_load_json(models_dir / "bed_forecast_v2_metrics.json"),
        "heart_disease_ml": _safe_load_json(models_dir / "heart_disease_metrics.json"),
        "heart_disease_v2_ml": _safe_load_json(models_dir / "heart_disease_v2_metrics.json"),
        "heart_disease_v3_ml": _safe_load_json(models_dir / "heart_disease_v3_metrics.json"),
        "honesty_notice": "All metrics are loaded directly from reproducible evaluation JSON artifacts on disk. Nothing is hardcoded.",
    }


@router.get("/system-health")
def get_system_health(
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    checks: list[dict[str, Any]] = []

    # 1. Database integrity (supports both SQLite and PostgreSQL)
    db_status = "OPERATIONAL"
    if settings.is_postgres:
        db_component = "Database (PostgreSQL)"
        db_detail = "PostgreSQL connected"
        try:
            tables = db.execute(
                text("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
            ).scalar()
            triggers = db.execute(
                text("SELECT count(*) FROM information_schema.triggers WHERE trigger_schema = 'public'")
            ).scalar()
            db_detail = f"connected • {tables} tables • {triggers} triggers"
        except Exception as exc:
            db_status = "UNAVAILABLE"
            db_detail = f"DB error: {exc}"
    else:
        db_component = "Database (SQLite + WAL)"
        db_detail = f"SQLite connected ({settings.db_path.name})"
        try:
            conn = sqlite3.connect(str(settings.db_path), timeout=2)
            res = conn.execute("PRAGMA quick_check").fetchone()
            tables = conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            triggers = conn.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger'").fetchone()[0]
            conn.close()
            if res and res[0] == "ok":
                db_detail = f"quick_check=ok • {tables} tables • {triggers} append-only audit triggers"
            else:
                db_status = "DEGRADED"
                db_detail = f"quick_check={res}"
        except Exception as exc:
            db_status = "UNAVAILABLE"
            db_detail = f"DB error: {exc}"
    checks.append({"component": db_component, "status": db_status, "detail": db_detail})

    # 2. Gemini GenAI API Configuration
    has_key = bool(settings.gemini_api_key)
    checks.append({
        "component": f"Generative AI ({settings.gemini_model})",
        "status": "OPERATIONAL" if has_key else "NOT_CONFIGURED",
        "detail": "GEMINI_API_KEY configured (live mode available)" if has_key else "GEMINI_API_KEY missing in .env — running labeled MANUAL / TEMPLATE & DETERMINISTIC_SUPERVISED mode.",
        "action": None if has_key else "Add GEMINI_API_KEY to .env and restart to enable LIVE Gemini inference.",
    })

    # 3. OCR Dependency
    ocr_cmd = settings.resolved_tesseract_cmd
    checks.append({
        "component": "OCR Engine (Tesseract)",
        "status": "OPERATIONAL" if ocr_cmd else "UNAVAILABLE",
        "detail": f"Found at {ocr_cmd}" if ocr_cmd else "Tesseract not on PATH — digital PDFs work via PyMuPDF; scanned image-only PDFs report OCR_UNAVAILABLE.",
    })

    # 4. Model Artifacts (active version check)
    active_bed = get_bed_model_info()
    active_heart = get_heart_model_info()
    checks.append({
        "component": "Trained ML Model Artifacts",
        "status": "OPERATIONAL" if (active_bed["exists"] and active_heart["exists"]) else "DEGRADED",
        "detail": (
            f"bed[{active_bed['version_key']}]={active_bed['artifact_path']}({'OK' if active_bed['exists'] else 'MISSING'}) • "
            f"heart[{active_heart['version_key']}]={active_heart['artifact_path']}({'OK' if active_heart['exists'] else 'MISSING'})"
        ),
    })

    # 5. File storage & disk space
    if is_blob_storage_enabled():
        checks.append({
            "component": "Uploads & Backup Storage",
            "status": "OPERATIONAL",
            "detail": f"storage_backend={storage_backend_name()} (private Vercel Blob configured)",
        })
    else:
        disk_root = settings.upload_dir if settings.upload_dir.exists() else PROJECT_ROOT
        try:
            disk = shutil.disk_usage(str(disk_root))
            free_gb = round(disk.free / (1024**3), 2)
        except OSError:
            free_gb = 0.0
        checks.append({
            "component": "Uploads & Backup Storage",
            "status": "OPERATIONAL" if settings.upload_dir.is_dir() and free_gb >= 1.0 else "DEGRADED",
            "detail": f"storage_backend={storage_backend_name()} • upload_dir exists={settings.upload_dir.is_dir()} • backup_dir exists={settings.backup_dir.is_dir()} • free disk={free_gb} GB",
        })

    # 6. Admin-only security settings
    checks.append({
        "component": "Authentication & Demo Mode",
        "status": "OPERATIONAL",
        "detail": f"Admin-only login enforced • demo_mode={settings.careiq_demo_mode} • app_version={APP_VERSION}",
    })

    overall = "OPERATIONAL"
    if any(c["status"] == "UNAVAILABLE" and "Database" in c["component"] for c in checks):
        overall = "UNAVAILABLE"
    elif any(c["status"] in ("DEGRADED", "NOT_CONFIGURED", "UNAVAILABLE") for c in checks):
        overall = "DEGRADED"

    return {"overall_status": overall, "app_version": APP_VERSION, "checks": checks}


@router.get("/patients/{patient_id}/timeline")
def get_unified_patient_timeline(
    patient_id: str,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    """Chronological timeline across EVERY persisted CareIQ module for a single patient."""
    pat = db.get(Patient, patient_id)
    if pat is None:
        raise CareIQError("NOT_FOUND", "Patient not found.", 404)
    if not can_view_patient(db, auth, pat.id, pat.origin_hospital_id):
        raise CareIQError("FORBIDDEN", "You do not have access to this patient's timeline.", 403)

    events: list[dict[str, Any]] = []

    def add(ts: str, module: str, event_type: str, title: str, detail: str, ref_id: str) -> None:
        events.append({"timestamp_utc": ts, "module": module, "event_type": event_type, "title": title, "detail": detail, "ref_id": ref_id})

    # Registration link
    for reg in db.query(PatientRegistration).filter(PatientRegistration.converted_patient_id == pat.id).all():
        add(reg.created_at_utc, "REGISTRATION", "PUBLIC_REG", f"Public Registration {reg.reference_code}", f"Status: {reg.status} • Purpose: {reg.registration_purpose}", reg.id)

    add(pat.created_at_utc, "PATIENT", "CHART_CREATED", f"Patient Chart Created ({pat.mrn})", f"{pat.full_name} ({pat.age}y/{pat.sex})", pat.id)

    # Emergency Cases & Ambulances
    for ec in db.query(EmergencyCase).filter(EmergencyCase.patient_id == pat.id).all():
        add(ec.created_at_utc, "EMERGENCY", ec.status, f"Emergency Case {ec.case_code}", f"Urgency: {ec.reported_urgency} • {ec.reported_concern[:140]}", ec.id)
        for asg in db.query(AmbulanceAssignment).filter(AmbulanceAssignment.emergency_case_id == ec.id).all():
            amb = db.get(Ambulance, asg.ambulance_id)
            add(asg.assigned_at_utc, "AMBULANCE", asg.status, f"Ambulance {amb.driver_code if amb else asg.ambulance_id}", f"Dispatch confirmed: {asg.dispatch_confirmed}", asg.id)

    # Documents & AI Jobs
    for doc in db.query(Document).filter(Document.patient_id == pat.id).all():
        add(doc.created_at_utc, "DOCUMENTS", doc.extraction_status, f"Document: {doc.original_filename_sanitized}", f"Type: {doc.doc_type} • Pages: {doc.page_count}", doc.id)
    for job in db.query(AIJob).filter(AIJob.patient_id == pat.id).all():
        add(job.created_at_utc, "GENAI", job.mode, f"AI Job ({job.task_type})", f"Status: {job.status} • Model: {job.model_id}", job.id)

    # Referrals & Bed Events
    for ref in db.query(Referral).filter(Referral.patient_id == pat.id).all():
        add(ref.created_at_utc, "PS-001 REFERRAL", ref.state, f"Referral {ref.referral_code} ({ref.required_department_code})", f"Priority: {ref.priority_final or ref.priority_suggested or 'unassessed'} • {(ref.reason_for_referral or '')[:120]}", ref.id)
        for rev in db.query(ReferralEvent).filter(ReferralEvent.referral_id == ref.id).all():
            add(rev.created_at_utc, "PS-001 REFERRAL", rev.to_state, f"Referral → {rev.to_state}", rev.reason or "", rev.id)
        for bev in db.query(BedEvent).filter(BedEvent.referral_id == ref.id).all():
            add(bev.created_at_utc, "PS-002 BEDS", bev.to_status, f"Bed {bev.bed_id} → {bev.to_status}", bev.reason or "", bev.id)

    # Discrepancies
    for d in db.query(Discrepancy).filter(Discrepancy.patient_id == pat.id).all():
        add(d.created_at_utc, "PS-003 DISCREPANCY", d.severity, f"Discrepancy: {d.title}", f"Status: {d.status}", d.id)

    # Infection Events
    for ie in db.query(InfectionEvent).filter(InfectionEvent.patient_id == pat.id).all():
        add(ie.occurred_at_utc, "PS10 INFECTION", ie.severity, f"Surveillance Event ({ie.category})", ie.summary, ie.id)

    # Discharge & Follow-up
    for enc in db.query(Encounter).filter(Encounter.patient_id == pat.id).all():
        plan = db.query(DischargePlan).filter(DischargePlan.encounter_id == enc.id).first()
        if plan:
            add(plan.updated_at_utc, "PS9 DISCHARGE", plan.status, f"Discharge Plan ({plan.status})", f"Investigations={plan.investigations_confirmed}, Meds={plan.medications_confirmed}", plan.id)
            fup = db.query(FollowupAppointment).filter(FollowupAppointment.discharge_plan_id == plan.id).first()
            if fup:
                add(fup.created_at_utc, "FOLLOW-UP", fup.status, f"Follow-up Booked ({fup.slot_date_iso} {fup.slot_time_hhmm})", fup.visit_reason, fup.id)

    events.sort(key=lambda e: e["timestamp_utc"])
    return {"patient_id": pat.id, "patient_name": pat.full_name, "mrn": pat.mrn, "event_count": len(events), "events": events}


# Active ML model loading centralized in app.services.ml_registry


@router.post("/lab/heart-predict")
def predict_heart_disease(
    payload: HeartPredictRequest,
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
) -> dict:
    """Real inference using active (or explicitly requested) UCI Heart Disease sklearn pipeline."""
    vals = {
        k: getattr(payload, k)
        for k in ("age", "sex", "cp", "trestbps", "chol", "fbs", "restecg", "thalach", "exang", "oldpeak", "slope", "ca", "thal")
    }
    return predict_heart_risk(vals, version_override=payload.model_version, threshold_mode=payload.threshold_mode)


@router.post("/lab/bed-ridge-predict")
def predict_bed_ridge(
    payload: BedRidgePredictRequest,
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
) -> dict:
    return predict_bed_occupancy(
        current_occ=payload.current_occ,
        planned_adm=payload.planned_adm,
        emergencies=payload.emergencies,
        expected_disch=payload.expected_disch,
        is_weekend=payload.is_weekend,
        capacity=payload.capacity,
        version_override=payload.model_version,
    )


@router.post("/demo/run-scenario")
def run_demo_scenario(
    payload: DemoScenarioRunRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    """Execute reproducible academic Agentic / CareIQ scenarios against REAL DB & tools."""
    sid = payload.scenario_id
    if sid == "SCENARIO_A_ADAPTIVE_REPLAN":
        ex = run_agent_execution(
            db,
            actor_admin_id=auth.id,
            capability="REFERRAL_INTELLIGENCE",
            scenario_code="SCENARIO_A_ADAPTIVE_REPLAN",
            goal_text="Find eligible ICU bed for acute cardiac referral (prefers Hospital A first, adapts dynamically when full).",
            context={
                "patient_id": "pat-ravi",
                "preferred_hospital_id": "hosp-dist-a",
                "sending_hospital_id": "hosp-rural-01",
                "required_department": "CARDIOLOGY",
                "required_care_level": "SPECIALIST",
                "required_bed_type": "ICU",
                "chief_complaint": "Acute chest pain with elevated troponin (synthetic Scenario A)",
                "vitals": {"bp": "92/60", "spo2": 91, "hr": 116},
            },
        )
        return {"scenario_id": sid, "execution_id": ex.id, "status": ex.status, "replan_count": ex.replan_count, "summary": ex.decision_summary}

    if sid == "SCENARIO_B_SAFE_TERMINATION":
        ex = run_agent_execution(
            db,
            actor_admin_id=auth.id,
            capability="REFERRAL_INTELLIGENCE",
            scenario_code="SCENARIO_B_SAFE_TERMINATION",
            goal_text="Locate ICU bed when all specialist hospitals are unavailable (must safely halt and escalate).",
            context={
                "patient_id": "pat-ravi",
                "preferred_hospital_id": "hosp-dist-a",
                "exclude_hospital_ids": ["hosp-spec-b", "hosp-dist-c"],
                "required_department": "CARDIOLOGY",
                "required_care_level": "SPECIALIST",
                "required_bed_type": "ICU",
                "chief_complaint": "No-capacity escalation test (synthetic Scenario B)",
            },
        )
        return {"scenario_id": sid, "execution_id": ex.id, "status": ex.status, "replan_count": ex.replan_count, "summary": ex.decision_summary}

    if sid == "SCENARIO_C_APPROVAL_CONFLICT":
        ex = run_agent_execution(
            db,
            actor_admin_id=auth.id,
            capability="EMERGENCY_COORDINATION",
            scenario_code="SCENARIO_C_APPROVAL_CONFLICT",
            goal_text="Propose ambulance assignment for emergency intake; test approval rejection or state conflict before execution.",
            context={"emergency_case_id": "emg-demo-01"},
        )
        return {"scenario_id": sid, "execution_id": ex.id, "status": ex.status, "replan_count": ex.replan_count, "summary": ex.decision_summary}

    if sid == "SCENARIO_DISCHARGE_BLOCKED":
        ex = run_agent_execution(
            db,
            actor_admin_id=auth.id,
            capability="DISCHARGE_READINESS",
            scenario_code="SCENARIO_DISCHARGE_BLOCKED",
            goal_text="Audit Suresh Kumar discharge readiness blockers without finalizing.",
            context={"patient_id": "pat-suresh", "encounter_id": "enc-suresh"},
        )
        return {"scenario_id": sid, "execution_id": ex.id, "status": ex.status, "replan_count": ex.replan_count, "summary": ex.decision_summary}

    if sid == "SCENARIO_INFECTION_CLUSTER":
        ex = run_agent_execution(
            db,
            actor_admin_id=auth.id,
            capability="INFECTION_SURVEILLANCE",
            scenario_code="SCENARIO_INFECTION_CLUSTER",
            goal_text="Inspect Hospital B Ward G-2 potential fever cluster.",
            context={"hospital_id": "hosp-spec-b"},
        )
        return {"scenario_id": sid, "execution_id": ex.id, "status": ex.status, "replan_count": ex.replan_count, "summary": ex.decision_summary}

    raise CareIQError("UNKNOWN_SCENARIO", f"Scenario '{sid}' is not defined.", 404)

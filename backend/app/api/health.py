"""Health check and AI provider status endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import APP_VERSION
from app.core.config import get_settings
from app.core.database import check_db_health, get_db, utc_iso
from app.security.auth import AuthenticatedUser, get_current_user

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    db_ok = check_db_health(db)
    settings = get_settings()
    return {
        "status": "ok" if db_ok else "degraded",
        "db_ok": db_ok,
        "app_version": APP_VERSION,
        "mode": "demo_synthetic" if settings.careiq_demo_mode else "local_restricted",
        "timestamp_utc": utc_iso(),
    }


@router.get("/api/v1/ai/status")
def ai_status(_auth: AuthenticatedUser = Depends(get_current_user)) -> dict:
    settings = get_settings()
    key_configured = bool(settings.gemini_api_key and settings.gemini_api_key.strip())
    return {
        "provider": settings.ai_provider,
        "model_id": settings.gemini_model,
        "configured": key_configured,
        "active_mode": "LIVE" if key_configured else "MANUAL_TEMPLATE",
        "ocr_available": settings.resolved_tesseract_cmd is not None,
        "ocr_note": (
            "Tesseract OCR detected."
            if settings.resolved_tesseract_cmd is not None
            else "Tesseract OCR not installed on host; text PDFs parse natively via PyMuPDF and scanned PDFs flag manual review."
        ),
        "timeout_seconds": settings.ai_timeout_seconds,
        "max_retries": settings.ai_max_retries,
        "synthetic_data_only": True,
    }

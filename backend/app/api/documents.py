"""Secure document upload, metadata/pages viewing, and authenticated download API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import Document, DocumentPage, Patient
from app.security.auth import AuthenticatedUser, can_view_patient, get_current_user, require_roles
from app.services.audit import record_audit_event
from app.services.documents import resolve_stored_file, validate_and_extract_document

router = APIRouter(prefix="/api/v1", tags=["documents"])


def _serialize_doc(d: Document, include_pages: bool = False) -> dict:
    payload = {
        "id": d.id,
        "patient_id": d.patient_id,
        "encounter_id": d.encounter_id,
        "doc_type": d.doc_type,
        "original_filename_sanitized": d.original_filename_sanitized,
        "mime_type": d.mime_type,
        "size_bytes": d.size_bytes,
        "sha256": d.sha256,
        "page_count": d.page_count,
        "extraction_status": d.extraction_status,
        "extraction_error": d.extraction_error,
        "document_date_utc": d.document_date_utc,
        "created_at_utc": d.created_at_utc,
    }
    if include_pages:
        payload["pages"] = [
            {
                "id": p.id,
                "page_number": p.page_number,
                "text_content": p.text_content,
                "char_offset_start": p.char_offset_start,
                "char_offset_end": p.char_offset_end,
                "ocr_used": p.ocr_used,
                "needs_manual_review": p.needs_manual_review,
            }
            for p in d.pages
        ]
    return payload


@router.post("/patients/{patient_id}/documents", status_code=201)
async def upload_document(
    patient_id: str,
    file: UploadFile = File(...),
    doc_type: str = Form("BLOOD_TEST"),
    encounter_id: str | None = Form(None),
    document_date_utc: str | None = Form(None),
    auth: AuthenticatedUser = Depends(require_roles("sending_clinician", "receiving_clinician", "discharge_clinician")),
    db: Session = Depends(get_db),
) -> dict:
    allowed_types = {
        "BLOOD_TEST",
        "ECG",
        "IMAGING_REPORT",
        "PRESCRIPTION",
        "DOCTOR_NOTE",
        "PREVIOUS_RECORD",
        "DISCHARGE_SUMMARY",
        "REFERRAL_PACKET",
        "OTHER",
    }
    if doc_type not in allowed_types:
        raise CareIQError("VALIDATION_ERROR", f"Invalid doc_type '{doc_type}'.", 422)

    patient = db.get(Patient, patient_id)
    if patient is None:
        raise CareIQError("NOT_FOUND", "Patient not found.", 404)
    if not can_view_patient(db, auth, patient.id, patient.origin_hospital_id):
        raise CareIQError("FORBIDDEN", "Not authorized to upload documents for this patient.", 403)

    if encounter_id:
        from app.models import Encounter
        enc = db.get(Encounter, encounter_id)
        if enc is None or enc.patient_id != patient.id:
            raise CareIQError("VALIDATION_ERROR", "Specified encounter does not belong to this patient.", 422)

    raw_bytes = await file.read(10 * 1024 * 1024 + 1)
    result = validate_and_extract_document(file.filename or "", raw_bytes)

    def _unlink_new_file() -> None:
        try:
            resolve_stored_file(result.storage_key).unlink(missing_ok=True)
        except Exception:
            pass

    dup = (
        db.query(Document)
        .filter(Document.patient_id == patient.id, Document.sha256 == result.sha256)
        .first()
    )
    if dup is not None:
        _unlink_new_file()
        raise CareIQError(
            "DUPLICATE_DOCUMENT",
            f"Identical document already exists for this patient ('{dup.original_filename_sanitized}', ID {dup.id}). Original retained untouched.",
            409,
        )

    now = utc_iso()
    doc = Document(
        patient_id=patient.id,
        encounter_id=encounter_id or None,
        doc_type=doc_type,
        original_filename_sanitized=result.sanitized_filename,
        storage_key=result.storage_key,
        mime_type=result.mime_type,
        size_bytes=result.size_bytes,
        sha256=result.sha256,
        page_count=result.page_count,
        extraction_status=result.extraction_status,
        extraction_error=result.extraction_error,
        uploaded_by_id=auth.id,
        document_date_utc=document_date_utc or now,
        created_at_utc=now,
    )
    try:
        db.add(doc)
        db.flush()

        for pg in result.pages:
            db.add(
                DocumentPage(
                    document_id=doc.id,
                    page_number=pg.page_number,
                    text_content=pg.text_content,
                    char_offset_start=pg.char_offset_start,
                    char_offset_end=pg.char_offset_end,
                    ocr_used=pg.ocr_used,
                    needs_manual_review=pg.needs_manual_review,
                )
            )

        record_audit_event(
            db,
            entity_type="document",
            entity_id=doc.id,
            event_type="DOCUMENT_UPLOADED",
            actor_id=auth.id,
            actor_role=auth.primary_role,
            hospital_id=auth.primary_hospital_id,
            diff={
                "patient_id": patient.id,
                "doc_type": doc.doc_type,
                "size_bytes": doc.size_bytes,
                "sha256": doc.sha256[:16],
                "extraction_status": doc.extraction_status,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        _unlink_new_file()
        raise
    db.refresh(doc)
    return _serialize_doc(doc, include_pages=True)


@router.get("/patients/{patient_id}/documents")
def list_patient_documents(
    patient_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise CareIQError("NOT_FOUND", "Patient not found.", 404)
    if not can_view_patient(db, auth, patient.id, patient.origin_hospital_id):
        raise CareIQError("FORBIDDEN", "Not authorized to view this patient's documents.", 403)
    rows = db.query(Document).filter(Document.patient_id == patient_id).order_by(Document.created_at_utc.desc()).all()
    return {"items": [_serialize_doc(d, include_pages=False) for d in rows], "total": len(rows)}


@router.get("/documents/{doc_id}")
def get_document(
    doc_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise CareIQError("NOT_FOUND", "Document not found.", 404)
    patient = db.get(Patient, doc.patient_id)
    if patient is None or not can_view_patient(db, auth, patient.id, patient.origin_hospital_id):
        raise CareIQError("FORBIDDEN", "Not authorized to access this document.", 403)
    return _serialize_doc(doc, include_pages=True)


@router.get("/documents/{doc_id}/download")
def download_document(
    doc_id: str,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise CareIQError("NOT_FOUND", "Document not found.", 404)
    patient = db.get(Patient, doc.patient_id)
    if patient is None or not can_view_patient(db, auth, patient.id, patient.origin_hospital_id):
        raise CareIQError("FORBIDDEN", "Not authorized to download this document.", 403)
    path = resolve_stored_file(doc.storage_key)
    record_audit_event(
        db,
        entity_type="document",
        entity_id=doc.id,
        event_type="DOCUMENT_DOWNLOADED",
        actor_id=auth.id,
        actor_role=auth.primary_role,
        hospital_id=auth.primary_hospital_id,
    )
    db.commit()
    return FileResponse(
        path=str(path),
        media_type=doc.mime_type,
        filename=doc.original_filename_sanitized,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.original_filename_sanitized}"',
            "X-Content-Type-Options": "nosniff",
        },
    )

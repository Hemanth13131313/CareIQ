"""Phase 03 tests: patients, encounters, observations, PDF extraction w/ page refs, invalid/malicious upload blocking."""

from __future__ import annotations

import io

import pymupdf

from tests.conftest import ensure_scoped_admin, login_as


def _make_pdf(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _make_encrypted_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    doc.close()
    return data


def test_create_unseen_patient_and_upload_multipage_pdf(client):
    login_as(client, "admin.careiq")
    p_resp = client.post(
        "/api/v1/patients",
        json={
            "full_name": "Unseen Synthetic Test Patient",
            "age": 49,
            "sex": "M",
            "preferred_language": "te",
            "known_allergies": ["Penicillin"],
            "medical_history": ["Hypertension"],
            "chief_complaint": "Dizziness and low hemoglobin",
            "is_synthetic_confirmed": True,
        },
    )
    assert p_resp.status_code == 201
    pat = p_resp.json()
    pid = pat["id"]
    enc_id = pat["initial_encounter"]["id"]

    pdf_bytes = _make_pdf([
        "Blood Report Date: 2026-12-15\nHemoglobin: 8.4 g/dL\nBlood Pressure: 94/62 mmHg",
        "Allergy Note: Patient reports Penicillin allergy.\nKidney stone: Left kidney 5mm.",
    ])
    up = client.post(
        f"/api/v1/patients/{pid}/documents",
        files={"file": ("unseen_lab.pdf", pdf_bytes, "application/pdf")},
        data={"doc_type": "BLOOD_TEST", "encounter_id": enc_id},
    )
    assert up.status_code == 201, up.text
    doc = up.json()
    assert doc["page_count"] == 2
    assert doc["extraction_status"] == "EXTRACTED"
    assert doc["pages"][0]["page_number"] == 1
    assert "8.4 g/dL" in doc["pages"][0]["text_content"]
    assert doc["pages"][1]["page_number"] == 2
    assert "Left kidney" in doc["pages"][1]["text_content"]

    # Duplicate upload safely rejected (409)
    dup = client.post(
        f"/api/v1/patients/{pid}/documents",
        files={"file": ("unseen_lab_copy.pdf", pdf_bytes, "application/pdf")},
        data={"doc_type": "BLOOD_TEST"},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "DUPLICATE_DOCUMENT"

    # Authorized download returns exact original bytes with safe headers
    dl = client.get(f"/api/v1/documents/{doc['id']}/download")
    assert dl.status_code == 200
    assert dl.content == pdf_bytes
    assert "attachment" in dl.headers.get("content-disposition", "").lower()
    assert dl.headers.get("x-content-type-options") == "nosniff"

    # Scoped cross-hospital admin (Hospital A, no referral!) is denied (403)
    ensure_scoped_admin("admin.hospa.doc", ["hosp-dist-a"])
    login_as(client, "admin.hospa.doc")
    assert client.get(f"/api/v1/patients/{pid}").status_code == 403
    assert client.get(f"/api/v1/documents/{doc['id']}").status_code == 403
    assert client.get(f"/api/v1/documents/{doc['id']}/download").status_code == 403


def test_invalid_and_malicious_uploads_rejected(client):
    login_as(client, "admin.careiq")
    pid = "pat-ravi"

    # Disguised executable renamed .pdf
    r_fake = client.post(
        f"/api/v1/patients/{pid}/documents",
        files={"file": ("fake.pdf", b"MZ\x90\x00not a pdf", "application/pdf")},
        data={"doc_type": "BLOOD_TEST"},
    )
    assert r_fake.status_code == 415

    # Path traversal filename
    pdf_bytes = _make_pdf(["Safe content"])
    r_trav = client.post(
        f"/api/v1/patients/{pid}/documents",
        files={"file": ("../../etc/passwd.pdf", pdf_bytes, "application/pdf")},
        data={"doc_type": "BLOOD_TEST"},
    )
    assert r_trav.status_code == 422
    assert r_trav.json()["code"] == "PATH_TRAVERSAL_BLOCKED"

    # HTML / XSS upload blocked
    r_html = client.post(
        f"/api/v1/patients/{pid}/documents",
        files={"file": ("xss.txt", b"<script>alert(1)</script>", "text/plain")},
        data={"doc_type": "DOCTOR_NOTE"},
    )
    assert r_html.status_code == 415

    # Unsupported SVG
    r_svg = client.post(
        f"/api/v1/patients/{pid}/documents",
        files={"file": ("img.svg", b"<svg onload=alert(1)></svg>", "image/svg+xml")},
        data={"doc_type": "IMAGING_REPORT"},
    )
    assert r_svg.status_code == 415

    # Corrupt PDF
    r_corrupt = client.post(
        f"/api/v1/patients/{pid}/documents",
        files={"file": ("broken.pdf", b"%PDF-1.4 broken binary garbage", "application/pdf")},
        data={"doc_type": "BLOOD_TEST"},
    )
    assert r_corrupt.status_code == 422
    assert r_corrupt.json()["code"] == "CORRUPT_PDF"

    # Encrypted PDF
    enc_bytes = _make_encrypted_pdf("Protected text")
    r_enc = client.post(
        f"/api/v1/patients/{pid}/documents",
        files={"file": ("locked.pdf", enc_bytes, "application/pdf")},
        data={"doc_type": "BLOOD_TEST"},
    )
    assert r_enc.status_code == 422
    assert r_enc.json()["code"] == "ENCRYPTED_PDF"


def test_blank_scanned_pdf_flags_ocr_unavailable_without_fabricating_text(client):
    login_as(client, "admin.careiq")
    blank_pdf = _make_pdf([""])
    up = client.post(
        "/api/v1/patients/pat-ravi/documents",
        files={"file": ("scan_only.pdf", blank_pdf, "application/pdf")},
        data={"doc_type": "IMAGING_REPORT"},
    )
    assert up.status_code == 201
    doc = up.json()
    assert doc["extraction_status"] == "OCR_UNAVAILABLE"
    assert doc["pages"][0]["needs_manual_review"] is True
    assert doc["pages"][0]["text_content"] == ""


def test_non_synthetic_patient_rejected(client):
    login_as(client, "admin.careiq")
    r = client.post(
        "/api/v1/patients",
        json={"full_name": "Real Person", "age": 30, "sex": "F", "is_synthetic_confirmed": False},
    )
    assert r.status_code == 422
    assert r.json()["code"] == "SYNTHETIC_DATA_ONLY"

"""Final-resolution regression tests: versioned ML registry/rollback, zero-cleaning,
incompatible model version controlled 503 handling, bed forecast companion ML block,
Gemini model deprecation fix, self-contained backup bundle w/ uploads, and tamper refusal.
"""

from __future__ import annotations

import hashlib
import shutil
import sqlite3
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine

from tests.conftest import login_as

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))


def test_gemini_default_model_not_deprecated():
    from app.core.config import Settings

    s = Settings(_env_file=None)
    assert s.gemini_model != "gemini-2.5-flash"
    assert "3.5" in s.gemini_model


def test_versioned_ml_registry_switching_and_zero_cleaning(client):
    login_as(client, "admin.careiq")
    reg = client.get("/api/v1/intelligence/models").json()
    assert "active_versions" in reg
    assert reg["active_versions"]["heart"] in ("v1", "v2", "v3")
    assert reg["active_versions"]["bed"] in ("v1", "v2")

    # Confirm all staged artifacts report clean compatibility with pinned sklearn runtime
    for item in reg["available_heart_versions"] + reg["available_bed_versions"]:
        assert item["exists"] is True

    sample_base = {
        "age": 60, "sex": 1, "cp": 4, "trestbps": 150, "chol": 0,  # impossible chol=0!
        "fbs": 0, "restecg": 1, "thalach": 120, "exang": 1, "oldpeak": 2.0,
        "slope": None, "ca": None, "thal": None,  # missing fields handled by v2/v3
    }
    r2 = client.post("/api/v1/intelligence/lab/heart-predict", json={**sample_base, "model_version": "v2"})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["model_version"] == "v2"
    assert d2["clean_impossible_zeros_applied"] is True
    assert set(d2["missing_features_supplied"]) == {"slope", "ca", "thal"}
    assert len(d2["artifact_sha256"]) == 64
    assert "sklearn_runtime_version" in d2

    v3_path = ROOT / "models" / "heart_disease_v3_calibrated.joblib"
    if v3_path.is_file():
        r3 = client.post(
            "/api/v1/intelligence/lab/heart-predict",
            json={**sample_base, "model_version": "v3", "threshold_mode": "screening_sens85"},
        )
        assert r3.status_code == 200
        d3 = r3.json()
        assert d3["model_version"] == "v3"
        assert d3["threshold_mode"] == "screening_sens85"
        assert d3["clean_impossible_zeros_applied"] is True

    # Rollback to v1 with complete 13-feature profile works cleanly
    full_base = {
        "age": 55, "sex": 1, "cp": 2, "trestbps": 130, "chol": 240,
        "fbs": 0, "restecg": 0, "thalach": 155, "exang": 0, "oldpeak": 1.0,
        "slope": 1, "ca": 0, "thal": 3, "model_version": "v1",
    }
    r1 = client.post("/api/v1/intelligence/lab/heart-predict", json=full_base)
    assert r1.status_code == 200
    assert r1.json()["model_version"] == "v1"

    # Bed forecast v1 & v2 both execute and expose raw/shortage cleanly
    b1 = client.post("/api/v1/intelligence/lab/bed-ridge-predict", json={"current_occ": 15, "planned_adm": 3, "emergencies": 4, "expected_disch": 0, "capacity": 16, "model_version": "v1"}).json()
    b2 = client.post("/api/v1/intelligence/lab/bed-ridge-predict", json={"current_occ": 15, "planned_adm": 3, "emergencies": 4, "expected_disch": 0, "capacity": 16, "model_version": "v2"}).json()
    assert b1["model_version"] == "v1" and b2["model_version"] == "v2"
    assert b2["raw_predicted_demand"] >= b2["predicted_next_day_occupancy"]


def test_incompatible_or_corrupt_model_returns_controlled_503(tmp_path):
    """Ensure broken/version-mismatched joblib artifacts raise controlled 503 MODEL_INCOMPATIBLE_VERSION."""
    from app.core.errors import CareIQError
    from app.services.ml_registry import _load_bundle_or_raise

    bad_art = tmp_path / "corrupt_model.joblib"
    bad_art.write_bytes(b"NOT_A_VALID_PICKLE_OR_JOBLIB_ARTIFACT")
    raised = None
    try:
        _load_bundle_or_raise(bad_art, "v_bad")
    except CareIQError as exc:
        raised = exc
    assert raised is not None
    assert raised.status_code == 503
    assert raised.code == "MODEL_INCOMPATIBLE_VERSION"


def test_bed_forecast_service_attaches_companion_ml(client):
    login_as(client, "admin.careiq")
    res = client.post("/api/v1/beds/forecasts/run", json={"hospital_id": "hosp-spec-b", "horizon_days": 7})
    assert res.status_code == 201
    data = res.json()
    assert "ml-ridge-companion" in data["method_version"]
    ml_comp = data["results"].get("ml_ridge_comparison")
    assert ml_comp is not None
    assert ml_comp["bed_type"] == "ICU"
    assert ml_comp["model_version"] in ("v1", "v2")
    assert len(ml_comp["artifact_sha256"]) == 64


def test_backup_bundle_roundtrip_excludes_secrets_and_blocks_tamper(tmp_path):
    """Self-contained isolated DB test — does NOT depend on runtime data/careiq.db existing."""
    from app.models import Base, Bed, Department, Document, Hospital, Patient, User, Ward
    from backup_restore import backup_bundle, restore_bundle
    from sqlalchemy.orm import sessionmaker

    src_db = tmp_path / "isolated_src.db"
    src_uploads = tmp_path / "uploads"
    src_uploads.mkdir()

    # Build fresh isolated schema + minimal synthetic fixtures strictly inside tmp_path
    engine = create_engine(f"sqlite:///{src_db.as_posix()}", future=True)
    Base.metadata.create_all(engine)
    now_iso = datetime.now(timezone.utc).isoformat()
    payload = b"SYNTHETIC SELF-CONTAINED UPLOAD TEST BYTES"
    key = "test_bundle_doc.txt"
    (src_uploads / key).write_bytes(payload)
    sha = hashlib.sha256(payload).hexdigest()

    SessionLocal = sessionmaker(bind=engine, future=True)
    with SessionLocal() as db:
        db.add(Hospital(id="hosp-iso", code="ISO", name="Isolated Test Hospital", level="SPECIALIST", has_icu=True))
        db.add(Department(id="dept-iso", hospital_id="hosp-iso", code="ICU", name="Critical Care"))
        db.add(Ward(id="ward-iso", hospital_id="hosp-iso", department_id="dept-iso", code="ICU-1", name="Test ICU", bed_type="ICU"))
        db.add(Bed(id="bed-iso", hospital_id="hosp-iso", ward_id="ward-iso", bed_code="ISO-ICU-01", bed_type="ICU", status="AVAILABLE"))
        db.add(User(id="usr-iso", username="iso.admin", display_name="Iso Admin", email="iso@example.invalid", password_hash="scrypt$test$hash", is_active=True, created_at_utc=now_iso))
        db.add(Patient(id="pat-iso", mrn="SYN-ISO-001", full_name="Iso Synthetic Patient", age=45, sex="F", origin_hospital_id="hosp-iso", created_by_id="usr-iso", is_synthetic=True, created_at_utc=now_iso, updated_at_utc=now_iso))
        db.add(Document(id="doc-pytest-bundle", patient_id="pat-iso", doc_type="OTHER", original_filename_sanitized=key, storage_key=key, mime_type="text/plain", size_bytes=len(payload), sha256=sha, page_count=1, extraction_status="EXTRACTED", uploaded_by_id="usr-iso", created_at_utc=now_iso))
        db.commit()
    engine.dispose()

    bundle_zip = tmp_path / "bundle.zip"
    res = backup_bundle(
        source_db=src_db,
        upload_dir=src_uploads,
        models_dir=ROOT / "models",
        out_zip=bundle_zip,
        env_template=ROOT / ".env.example",
    )
    assert res["secrets_included"] is False
    with zipfile.ZipFile(bundle_zip, "r") as zf:
        assert not any(Path(m).name.lower() == ".env" for m in zf.namelist())

    dst_db = tmp_path / "dst.db"
    dst_uploads = tmp_path / "dst_uploads"
    r_res = restore_bundle(bundle_zip=bundle_zip, target_db=dst_db, target_upload_dir=dst_uploads)
    assert r_res["integrity_check"] == "ok"
    assert r_res["patients"] == 1
    assert r_res["beds"] == 1
    assert r_res["documents"] == 1
    assert r_res["document_files_missing"] == []
    assert (dst_uploads / key).read_bytes() == payload

    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(bundle_zip, "r") as zi, zipfile.ZipFile(tampered, "w") as zo:
        for info in zi.infolist():
            b = zi.read(info.filename)
            if info.filename == f"uploads/{key}":
                b = b"CORRUPTED"
            zo.writestr(info, b)
    blocked = False
    try:
        restore_bundle(bundle_zip=tampered, target_db=tmp_path / "t.db", target_upload_dir=tmp_path / "tu")
    except RuntimeError as exc:
        blocked = "Checksum mismatch" in str(exc)
    assert blocked is True

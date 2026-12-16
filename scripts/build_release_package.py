"""Assembles CAREIQ_FINAL_DELIVERY/ and creates + verifies the 3 release ZIP archives.

Strictly excludes: .env, data/, .venv/, node_modules/, __pycache__/, .git/, *.db, *.pyc, .pytest_cache/.
Tests extraction + Alembic migrate + seed + FastAPI /health startup in a space-containing temp path.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
DELIV = ROOT / "CAREIQ_FINAL_DELIVERY"
RELEASE_DIR = ROOT / "release"
RELEASE_DIR.mkdir(parents=True, exist_ok=True)

SKIP_DIRS = {".venv", "node_modules", "__pycache__", ".pytest_cache", ".git", ".mypy_cache", ".ruff_cache"}
SKIP_FILES = {".env", ".env.local", ".env.production", "Thumbs.db", ".DS_Store"}
SKIP_EXTS = {".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".tmp"}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_clean_tree(src: Path, dst: Path) -> int:
    count = 0
    for item in src.rglob("*"):
        if any(part in SKIP_DIRS for part in item.relative_to(src).parts):
            continue
        if item.is_dir():
            continue
        if item.name in SKIP_FILES or item.suffix.lower() in SKIP_EXTS:
            continue
        target = dst / item.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        count += 1
    return count


def copy_file(src: Path, dst: Path) -> None:
    if not src.is_file():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def make_zip(src_root: Path, zip_path: Path, base_prefix: str = "") -> dict:
    if zip_path.exists():
        zip_path.unlink()
    file_count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(src_root.rglob("*")):
            if item.is_file():
                rel = item.relative_to(src_root).as_posix()
                arc = f"{base_prefix}{rel}" if base_prefix else rel
                zf.write(item, arcname=arc)
                file_count += 1
    # Verify ZIP integrity & zero secret leaks
    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"ZIP integrity failed on {zip_path.name}: corrupt member {bad}")
        names = zf.namelist()
        forbidden = [
            n for n in names
            if Path(n).name.lower() in {".env", ".env.local", ".env.production"}
            or "/node_modules/" in f"/{n}"
            or "/.venv/" in f"/{n}"
            or "/__pycache__/" in f"/{n}"
            or n.lower().endswith((".db", ".sqlite", ".sqlite3"))
        ]
        if forbidden:
            raise RuntimeError(f"Forbidden files leaked into {zip_path.name}: {forbidden[:10]}")
    return {
        "name": zip_path.name,
        "path": str(zip_path.relative_to(ROOT)),
        "size_bytes": zip_path.stat().st_size,
        "size_mb": round(zip_path.stat().st_size / (1024 * 1024), 2),
        "file_count": file_count,
        "sha256": sha256_file(zip_path),
        "crc_testzip_ok": True,
        "forbidden_members": [],
    }


def main() -> None:
    # Rebuild 01_APPLICATION and copy curated docs while preserving already-written report files in 02/03/04/06/09/10!
    app_dir = DELIV / "01_APPLICATION"
    if app_dir.exists():
        shutil.rmtree(app_dir)
    app_dir.mkdir(parents=True, exist_ok=True)

    # 1. Populate 01_APPLICATION/
    for folder in ("backend", "frontend", "models", "scripts", "tests", "training", "evaluation", "datasets"):
        src = ROOT / folder
        if src.is_dir():
            copy_clean_tree(src, app_dir / folder)
    for root_file in (
        ".env.example", ".gitignore", "README.md", "START_HERE.md",
        "INSTALL.bat", "INSTALL_CAREIQ.bat", "START_CAREIQ.bat", "STOP_CAREIQ.bat",
        "CHECK_SYSTEM.bat", "CONFIGURE_AI.bat", "BACKUP_CAREIQ.bat", "BACKUP_DATA.bat",
        "RESTORE_CAREIQ.bat", "RESET_DEMO.bat", "RUN_TESTS.bat",
    ):
        copy_file(ROOT / root_file, app_dir / root_file)

    # 2. Populate 02_INSTALLATION_GUIDE/
    copy_file(ROOT / "START_HERE.md", DELIV / "02_INSTALLATION_GUIDE" / "START_HERE.md")
    copy_file(ROOT / ".env.example", DELIV / "02_INSTALLATION_GUIDE" / ".env.example")

    # 3. Populate 03_PROJECT_DOCUMENTATION/
    docs_keep = [
        "SRS.md", "ARCHITECTURE.md", "ARCHITECTURE_DECISIONS.md", "ERD.md",
        "STATE_MACHINES.md", "API_CONTRACT.md", "THREAT_MODEL.md", "UX_FLOWS.md",
        "DATASET_REGISTRY.md", "MODEL_REGISTRY.md", "REQUIREMENT_TRACEABILITY.md",
        "AGENTIC_REQUIREMENTS_TRACEABILITY.md", "KNOWN_LIMITATIONS.md", "RESEARCH_SCOPE.md",
    ]
    for fn in docs_keep:
        copy_file(ROOT / "docs" / fn, DELIV / "03_PROJECT_DOCUMENTATION" / "specs" / fn)

    # 4. Populate 05_VIVA_PREPARATION/
    copy_file(ROOT / "docs" / "DEMO_AND_VIVA_GUIDE.md", DELIV / "05_VIVA_PREPARATION" / "DEMO_AND_VIVA_GUIDE.md")

    # 5. Populate 06_DEMO_DOCUMENTS/
    copy_file(ROOT / "datasets" / "synthetic_pdfs" / "unseen_demo_report.pdf", DELIV / "06_DEMO_DOCUMENTS" / "unseen_demo_report.pdf")

    # 6. Populate 07_MODEL_TRAINING_AND_EVALUATION/
    copy_clean_tree(ROOT / "training", DELIV / "07_MODEL_TRAINING_AND_EVALUATION" / "training")
    for fn in ("heart_disease_metrics.json", "heart_disease_v2_metrics.json", "heart_disease_v3_metrics.json", "bed_forecast_metrics.json", "bed_forecast_v2_metrics.json"):
        copy_file(ROOT / "models" / fn, DELIV / "07_MODEL_TRAINING_AND_EVALUATION" / "metrics" / fn)
    copy_file(ROOT / "evaluation" / "results.json", DELIV / "07_MODEL_TRAINING_AND_EVALUATION" / "metrics" / "core_eval_results.json")
    copy_file(ROOT / "final_resolution" / "evidence" / "rigorous_ml_report.json", DELIV / "07_MODEL_TRAINING_AND_EVALUATION" / "metrics" / "rigorous_ml_report.json")
    copy_file(ROOT / "verification" / "evidence" / "ml_verification_report.json", DELIV / "07_MODEL_TRAINING_AND_EVALUATION" / "metrics" / "ml_verification_report.json")

    # 7. Populate 08_TESTING_REPORTS/
    copy_clean_tree(ROOT / "final_resolution", DELIV / "08_TESTING_REPORTS" / "final_resolution")
    # Also copy pytest log explicitly as .txt so readable everywhere
    copy_file(ROOT / "final_resolution" / "evidence" / "pytest_full_final.log", DELIV / "08_TESTING_REPORTS" / "pytest_full_final.txt")
    copy_file(ROOT / "audit" / "22_FINAL_ACCEPTANCE_REPORT.md", DELIV / "08_TESTING_REPORTS" / "audit_22_FINAL_ACCEPTANCE_REPORT.md")

    # 8. Build the 3 exact release ZIPs!
    doc_stage = Path(tempfile.mkdtemp(prefix="careiq_doc_stage_"))
    try:
        for sub in (
            "02_INSTALLATION_GUIDE", "03_PROJECT_DOCUMENTATION", "04_PRESENTATION",
            "05_VIVA_PREPARATION", "06_DEMO_DOCUMENTS", "07_MODEL_TRAINING_AND_EVALUATION",
            "08_TESTING_REPORTS", "09_SOURCE_REFERENCES", "10_FINAL_HANDOVER_REPORT",
        ):
            copy_clean_tree(DELIV / sub, doc_stage / sub)
        z_app = make_zip(app_dir, RELEASE_DIR / "CAREIQ_FINAL_APPLICATION.zip", base_prefix="CareIQ_App/")
        z_doc = make_zip(doc_stage, RELEASE_DIR / "CAREIQ_ACADEMIC_DOCUMENTATION.zip", base_prefix="CareIQ_Docs/")
        z_all = make_zip(DELIV, RELEASE_DIR / "CAREIQ_COMPLETE_DELIVERY.zip", base_prefix="CAREIQ_FINAL_DELIVERY/")
    finally:
        shutil.rmtree(doc_stage, ignore_errors=True)

    # 9. Test extracting CAREIQ_FINAL_APPLICATION.zip into a path WITH SPACES and booting FastAPI!
    extract_parent = Path(tempfile.mkdtemp(prefix="CareIQ Extract Test "))
    extract_res = {"path_has_spaces": " " in str(extract_parent)}
    try:
        with zipfile.ZipFile(RELEASE_DIR / "CAREIQ_FINAL_APPLICATION.zip", "r") as zf:
            zf.extractall(extract_parent)
        ext_app = extract_parent / "CareIQ_App"
        ext_db = ext_app / "data" / "careiq.db"
        env = os.environ.copy()
        env["CAREIQ_DB_PATH"] = str(ext_db)
        env["CAREIQ_UPLOAD_DIR"] = str(ext_app / "data" / "uploads")
        env["CAREIQ_BACKUP_DIR"] = str(ext_app / "data" / "backups")
        env["CAREIQ_DEMO_MODE"] = "true"
        env["CAREIQ_COOKIE_SECURE"] = "false"

        py_exe = str(ROOT / "backend" / ".venv" / "Scripts" / "python.exe")
        alembic_exe = str(ROOT / "backend" / ".venv" / "Scripts" / "alembic.exe")
        r_mig = subprocess.run([alembic_exe, "upgrade", "head"], cwd=str(ext_app / "backend"), env=env, capture_output=True, text=True, timeout=60)
        r_seed = subprocess.run([py_exe, "seed.py"], cwd=str(ext_app / "backend"), env=env, capture_output=True, text=True, timeout=60)
        extract_res["alembic_exit"] = r_mig.returncode
        extract_res["seed_exit"] = r_seed.returncode

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = int(s.getsockname()[1])
        uv = subprocess.Popen(
            [py_exe, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(ext_app / "backend"), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            dl = time.monotonic() + 20.0
            health_ok = False
            while time.monotonic() < dl:
                try:
                    resp = httpx.get(f"http://127.0.0.1:{port}/health", timeout=2.0)
                    if resp.status_code == 200:
                        health_ok = True
                        extract_res["health_status"] = resp.status_code
                        extract_res["health_body"] = resp.json()
                        break
                except Exception:
                    pass
                time.sleep(0.3)
            unauth = httpx.get(f"http://127.0.0.1:{port}/api/v1/auth/me", timeout=2.0)
            spa = httpx.get(f"http://127.0.0.1:{port}/", timeout=2.0)
            extract_res["health_ok"] = health_ok
            extract_res["unauth_me_status"] = unauth.status_code
            extract_res["spa_root_status"] = spa.status_code
            extract_res["test_scope_note"] = "Extracted archive tested on SAME Windows host reusing backend/.venv (clean separate VM not available)."
        finally:
            uv.terminate()
            try:
                uv.wait(timeout=5)
            except Exception:
                uv.kill()
    finally:
        shutil.rmtree(extract_parent, ignore_errors=True)

    manifest = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "archives": [z_app, z_doc, z_all],
        "extraction_startup_test": extract_res,
    }
    (RELEASE_DIR / "RELEASE_MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (DELIV / "10_FINAL_HANDOVER_REPORT" / "RELEASE_MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()

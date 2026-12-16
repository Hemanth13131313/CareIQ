"""Assembles the single final student-ready CareIQ delivery folder & ZIP archive:
    C:\\Users\\heman\\Documents\\Charan FYP\\release\\CAREIQ_COMPLETE_PROJECT.zip

- Strictly excludes .env, .venv, node_modules, __pycache__, .git, *.db, *.pyc, caches,
  and internal development prompts/audit conversations.
- Preserves exact relative paths so 01_APPLICATION runs cleanly after extraction.
- Verifies CRC integrity, SHA-256 checksum, secret scan, and extraction startup
  inside a Windows path containing spaces.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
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
STAGE = ROOT / "CAREIQ_RELEASE_STAGE" / "CAREIQ"
RELEASE_DIR = ROOT / "release"
ARCHIVE_OLD = RELEASE_DIR / "_previous_releases"
FINAL_ZIP = RELEASE_DIR / "CAREIQ_COMPLETE_PROJECT.zip"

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
    if src.is_file():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def scan_for_secrets_and_junk(base: Path) -> list[str]:
    issues: list[str] = []
    # Check for real Google API keys (AIza...) or forbidden files
    ai_key_pat = re.compile(r"AIza[0-9A-Za-z\-_]{35}")
    for p in base.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(base).as_posix()
        name_l = p.name.lower()
        if name_l in {".env", ".env.local", ".env.production"}:
            issues.append(f"FORBIDDEN_ENV: {rel}")
        if name_l.endswith((".db", ".sqlite", ".sqlite3")):
            issues.append(f"FORBIDDEN_DB: {rel}")
        if any(seg in rel for seg in ("/node_modules/", "/.venv/", "/__pycache__/", "/.git/")):
            issues.append(f"FORBIDDEN_DIR: {rel}")
        if p.suffix.lower() in {".py", ".ts", ".tsx", ".js", ".json", ".md", ".bat", ".example", ".txt"} and p.stat().st_size < 2_000_000:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if ai_key_pat.search(txt):
                issues.append(f"POSSIBLE_GEMINI_KEY: {rel}")
    return issues


def main() -> None:
    # 1. Populate 01_APPLICATION cleanly (preserving 02..09 already built)
    app_dir = STAGE / "01_APPLICATION"
    if app_dir.exists():
        shutil.rmtree(app_dir)
    app_dir.mkdir(parents=True, exist_ok=True)

    for folder in ("backend", "frontend", "models", "datasets", "training", "tests", "scripts"):
        src = ROOT / folder
        if src.is_dir():
            copy_clean_tree(src, app_dir / folder)

    for root_file in (
        ".env.example", ".gitignore", "README.md",
        "INSTALL.bat", "INSTALL_CAREIQ.bat", "CONFIGURE_AI.bat",
        "START_CAREIQ.bat", "STOP_CAREIQ.bat", "CHECK_SYSTEM.bat",
        "BACKUP_CAREIQ.bat", "RESTORE_CAREIQ.bat",
        "RESET_SAMPLE_RECORDS.bat", "RUN_TESTS.bat",
    ):
        copy_file(ROOT / root_file, app_dir / root_file)

    # 2. Populate Application Screenshots (15 verified post-load PNGs)
    shots_dst = STAGE / "06_DIAGRAMS_AND_SCREENSHOTS" / "Application_Screenshots"
    if shots_dst.exists():
        shutil.rmtree(shots_dst)
    shots_dst.mkdir(parents=True, exist_ok=True)
    for png in sorted((ROOT / "final_resolution" / "evidence" / "screenshots").glob("*.png")):
        if png.stat().st_size > 35000:
            copy_file(png, shots_dst / png.name)

    # 3. Populate 08_DATASETS_AND_MODEL_RESEARCH/
    nb_dst = STAGE / "08_DATASETS_AND_MODEL_RESEARCH" / "Research_Notebooks"
    if nb_dst.exists():
        shutil.rmtree(nb_dst)
    copy_clean_tree(ROOT / "training" / "notebooks", nb_dst)

    ev_dst = STAGE / "08_DATASETS_AND_MODEL_RESEARCH" / "Evaluation_Results"
    if ev_dst.exists():
        shutil.rmtree(ev_dst)
    ev_dst.mkdir(parents=True, exist_ok=True)
    for fn in (
        "heart_disease_metrics.json", "heart_disease_v2_metrics.json",
        "heart_disease_v3_metrics.json", "bed_forecast_metrics.json",
        "bed_forecast_v2_metrics.json",
    ):
        copy_file(ROOT / "models" / fn, ev_dst / fn)
    copy_file(ROOT / "evaluation" / "results.json", ev_dst / "core_eval_results.json")
    copy_file(ROOT / "final_resolution" / "evidence" / "rigorous_ml_report.json", ev_dst / "rigorous_ml_report.json")
    copy_file(ROOT / "verification" / "evidence" / "ml_verification_report.json", ev_dst / "ml_verification_report.json")

    lic_dst = STAGE / "08_DATASETS_AND_MODEL_RESEARCH" / "Dataset_Sources_and_Licenses"
    lic_dst.mkdir(parents=True, exist_ok=True)
    lic_text = """# Dataset Sources & Licenses

1. **UCI Machine Learning Repository — Heart Disease (`id=45`)**
   - Source: https://archive.ics.uci.edu/dataset/45/heart+disease
   - License: Creative Commons Attribution 4.0 International (**CC BY 4.0**)
   - Cohorts used: Cleveland (303), Hungarian (294 raw / 293 unique), Switzerland (123), VA Long Beach (200 raw / 199 unique).
   - Citation: Detrano, R. et al. (1989). *Am. J. Cardiol.*, 64(5), 304–310.

2. **Synthetic CareIQ Operational Dataset & 365-Day Bed Demand Series**
   - Generated programmatically inside `01_APPLICATION/backend/seed.py` and `01_APPLICATION/training/`.
   - Strictly fictional sample data (zero real patient information).

3. **External Research Notebook References (NOT Redistributed / NOT Executed Locally)**
   - **Genomic Benchmarks (`human_nontata_promoters`):** Apache-2.0 — https://github.com/ML-Bioinfo-CEITEC/genomic_benchmarks
   - **BreaKHis v1.0 (Breast Histopathology):** Academic research citation required — Spanhol et al. (2016)
   - **OASIS-2 / OASIS-3 (Longitudinal Neuroimaging):** Individual signed Data Use Agreement (DUA) required at https://sites.wustl.edu/oasisbrains/

4. **Software Frameworks & Pretrained APIs**
   - React, Vite, TypeScript, Tailwind CSS, Recharts, Lucide React, FastAPI, SQLAlchemy, Alembic, SQLite, Scikit-learn, SciPy, NumPy, Joblib, PyMuPDF, Pillow, ReportLab — see respective open-source licenses.
   - Google Gemini API (`google-genai` SDK) — governed by Google AI Studio Terms of Service (user supplies own API key).
"""
    (lic_dst / "SOURCES_AND_LICENSES.md").write_text(lic_text, encoding="utf-8")

    # 4. Run automated secret & forbidden-file scan BEFORE zipping
    issues = scan_for_secrets_and_junk(STAGE)
    if issues:
        raise RuntimeError(f"Release scan FAILED with {len(issues)} issue(s): {issues[:10]}")

    # 5. Archive any older competing ZIPs inside release/ so only ONE final archive remains
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    for old_zip in RELEASE_DIR.glob("*.zip"):
        if old_zip.name != FINAL_ZIP.name:
            ARCHIVE_OLD.mkdir(parents=True, exist_ok=True)
            target = ARCHIVE_OLD / old_zip.name
            if target.exists():
                target.unlink()
            shutil.move(str(old_zip), str(target))
    if FINAL_ZIP.exists():
        FINAL_ZIP.unlink()

    # 6. Build single final ZIP archive: CAREIQ/...
    file_count = 0
    with zipfile.ZipFile(FINAL_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(STAGE.rglob("*")):
            if item.is_file():
                arc = f"CAREIQ/{item.relative_to(STAGE).as_posix()}"
                zf.write(item, arcname=arc)
                file_count += 1

    with zipfile.ZipFile(FINAL_ZIP, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"ZIP CRC integrity check failed on member: {bad}")
        names = zf.namelist()

    # Verify required deliverables inside ZIP
    required_inside = [
        "CAREIQ/START_HERE.pdf",
        "CAREIQ/README.md",
        "CAREIQ/01_APPLICATION/frontend/dist/index.html",
        "CAREIQ/01_APPLICATION/INSTALL_CAREIQ.bat",
        "CAREIQ/01_APPLICATION/CONFIGURE_AI.bat",
        "CAREIQ/01_APPLICATION/START_CAREIQ.bat",
        "CAREIQ/01_APPLICATION/STOP_CAREIQ.bat",
        "CAREIQ/01_APPLICATION/CHECK_SYSTEM.bat",
        "CAREIQ/01_APPLICATION/BACKUP_CAREIQ.bat",
        "CAREIQ/01_APPLICATION/RESTORE_CAREIQ.bat",
        "CAREIQ/01_APPLICATION/RESET_SAMPLE_RECORDS.bat",
        "CAREIQ/01_APPLICATION/RUN_TESTS.bat",
        "CAREIQ/01_APPLICATION/scripts/setup_admin.py",
        "CAREIQ/02_INSTALLATION_AND_USER_GUIDES/CAREIQ_INSTALLATION_AND_SETUP_GUIDE.pdf",
        "CAREIQ/02_INSTALLATION_AND_USER_GUIDES/CAREIQ_USER_MANUAL.pdf",
        "CAREIQ/02_INSTALLATION_AND_USER_GUIDES/CAREIQ_TROUBLESHOOTING_GUIDE.pdf",
        "CAREIQ/03_ACADEMIC_DOCUMENTATION/CAREIQ_PROJECT_BRIEF.pdf",
        "CAREIQ/03_ACADEMIC_DOCUMENTATION/CAREIQ_PROJECT_REPORT.docx",
        "CAREIQ/03_ACADEMIC_DOCUMENTATION/CAREIQ_PROJECT_REPORT.pdf",
        "CAREIQ/03_ACADEMIC_DOCUMENTATION/CAREIQ_TECHNICAL_LEARNING_GUIDE.pdf",
        "CAREIQ/04_PRESENTATION/CAREIQ_PROJECT_PRESENTATION.pptx",
        "CAREIQ/04_PRESENTATION/CAREIQ_APPLICATION_WALKTHROUGH.pdf",
        "CAREIQ/05_VIVA_PREPARATION/CAREIQ_VIVA_QUESTIONS_AND_ANSWERS.pdf",
        "CAREIQ/06_DIAGRAMS_AND_SCREENSHOTS/Architecture/01_system_architecture.png",
        "CAREIQ/06_DIAGRAMS_AND_SCREENSHOTS/Database/15_database_er_diagram.png",
        "CAREIQ/06_DIAGRAMS_AND_SCREENSHOTS/Application_Screenshots/05_admin_dashboard.png",
        "CAREIQ/07_SAMPLE_MEDICAL_RECORDS/09_Scanned_Medical_Report_OCR_Test.pdf",
        "CAREIQ/08_DATASETS_AND_MODEL_RESEARCH/CAREIQ_DATASET_AND_MODEL_REPORT.pdf",
        "CAREIQ/08_DATASETS_AND_MODEL_RESEARCH/Research_Notebooks/README.md",
        "CAREIQ/09_TESTING_AND_VERIFICATION/CAREIQ_TESTING_REPORT.pdf",
        "CAREIQ/09_TESTING_AND_VERIFICATION/REQUIREMENT_COMPLIANCE.pdf",
        "CAREIQ/09_TESTING_AND_VERIFICATION/FINAL_RELEASE_STATUS.pdf",
    ]
    missing = [r for r in required_inside if r not in names]
    if missing:
        raise RuntimeError(f"Missing required files inside ZIP: {missing}")

    # 7. Extract into a Windows temp directory WITH SPACES and verify full DB init + model check + HTTP boot!
    extract_parent = Path(tempfile.mkdtemp(prefix="CareIQ Final Release Test "))
    extract_res: dict = {"path_has_spaces": " " in str(extract_parent)}
    try:
        with zipfile.ZipFile(FINAL_ZIP, "r") as zf:
            zf.extractall(extract_parent)
        ext_app = extract_parent / "CAREIQ" / "01_APPLICATION"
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
        r_mod = subprocess.run(
            [py_exe, "-c", "import sys; sys.path.insert(0,'backend'); from app.services.ml_registry import get_heart_model_info, get_bed_model_info; h=get_heart_model_info(); b=get_bed_model_info(); assert h['load_compatible'] and b['load_compatible']; print('OK', h['version_key'], b['version_key'], h['sklearn_runtime_version'])"],
            cwd=str(ext_app), env=env, capture_output=True, text=True, timeout=60,
        )
        extract_res["alembic_exit"] = r_mig.returncode
        extract_res["seed_exit"] = r_seed.returncode
        extract_res["model_check_exit"] = r_mod.returncode
        extract_res["model_check_out"] = r_mod.stdout.strip()

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = int(s.getsockname()[1])
        uv = subprocess.Popen(
            [py_exe, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(ext_app / "backend"), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            dl = time.monotonic() + 25.0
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
            extract_res["scope_note"] = "Tested on same Windows host reusing backend/.venv (separate clean VM unavailable)."
        finally:
            uv.terminate()
            try:
                uv.wait(timeout=5)
            except Exception:
                uv.kill()
    finally:
        shutil.rmtree(extract_parent, ignore_errors=True)

    summary = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "zip_name": FINAL_ZIP.name,
        "zip_path": str(FINAL_ZIP),
        "size_bytes": FINAL_ZIP.stat().st_size,
        "size_mb": round(FINAL_ZIP.stat().st_size / (1024 * 1024), 2),
        "file_count": file_count,
        "sha256": sha256_file(FINAL_ZIP),
        "crc_testzip_ok": True,
        "secret_scan_issues": [],
        "required_deliverables_present": len(required_inside),
        "extraction_startup_test": extract_res,
    }
    (RELEASE_DIR / "FINAL_RELEASE_MANIFEST.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

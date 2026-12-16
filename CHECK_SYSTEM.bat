@echo off
setlocal
cd /d "%~dp0"
echo === CareIQ System Check ===
if exist "backend\.venv\Scripts\python.exe" (
  echo [OK] Python venv found
  backend\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'backend'); import sqlite3, pathlib; from app.core.config import get_settings; s=get_settings(); p=s.db_path; c=sqlite3.connect(str(p)) if p.exists() else None; print('[OK] DB:', p.name, 'quick_check=' + str(c.execute('PRAGMA quick_check').fetchone()[0]) if c else '[WARN] DB missing'); print('[INFO] GEMINI_API_KEY configured:', bool(s.gemini_api_key and s.gemini_api_key.strip()), '| model:', s.gemini_model); print('[INFO] Tesseract OCR:', s.resolved_tesseract_cmd or 'NOT INSTALLED (optional: winget install --id UB-Mannheim.TesseractOCR -e)'); print('[INFO] Active ML versions: heart=' + s.careiq_heart_model_version + ' bed=' + s.careiq_bed_model_version)"
) else (
  echo [ERROR] backend\.venv missing. Run INSTALL_CAREIQ.bat first.
)
if exist "frontend\dist\index.html" (echo [OK] frontend\dist built) else (echo [WARN] frontend\dist missing)
for %%M in (heart_disease_best.joblib heart_disease_v2_multicohort.joblib heart_disease_v3_calibrated.joblib bed_forecast_ridge.joblib bed_forecast_v2_ridge365.joblib) do (
  if exist "models\%%M" (echo [OK] models\%%M found) else (echo [WARN] models\%%M missing)
)
endlocal

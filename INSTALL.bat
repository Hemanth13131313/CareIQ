@echo off
setlocal
echo === CareIQ Windows Installer (Healthcare Intelligence Academic Prototype) ===
cd /d "%~dp0"

if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo [OK] Created .env from .env.example. Run CONFIGURE_AI.bat to add your GEMINI_API_KEY.
) else (
  echo [OK] Existing .env preserved.
)

set PY_CMD=
py -3.12 --version >nul 2>&1
if not errorlevel 1 (
  set PY_CMD=py -3.12
) else if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
  set PY_CMD="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
) else (
  where python >nul 2>&1
  if errorlevel 1 (
    echo [ERROR] Python 3.12+ not found. Download Python 3.12 from https://www.python.org/downloads/ and check "Add Python to PATH".
    exit /b 1
  )
  set PY_CMD=python
)

if not exist "backend\.venv\Scripts\python.exe" (
  echo Creating Python virtual environment in backend\.venv using %PY_CMD% ...
  %PY_CMD% -m venv backend\.venv || exit /b 1
)

echo Installing pinned backend dependencies...
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt || exit /b 1

set DB_EXISTED=0
if exist "data\careiq.db" set DB_EXISTED=1

echo Running Alembic database migrations...
pushd backend
.\.venv\Scripts\alembic.exe upgrade head || (popd & exit /b 1)
if "%DB_EXISTED%"=="0" (
  echo Initializing synthetic sample records ^(fresh database^)...
  .\.venv\Scripts\python.exe seed.py || (popd & exit /b 1)
) else (
  echo [OK] Existing database preserved ^(data\careiq.db not overwritten^).
)
popd

echo Verifying trained model artifacts...
backend\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'backend'); from app.services.ml_registry import get_heart_model_info, get_bed_model_info; h=get_heart_model_info(); b=get_bed_model_info(); print('[OK] Heart', h['version_key'], 'compatible=' + str(h['load_compatible']), '| Bed', b['version_key'], 'compatible=' + str(b['load_compatible']), '| sklearn=' + str(h['sklearn_runtime_version']))" || echo [WARN] Model artifact verification reported an issue. Run CHECK_SYSTEM.bat for details.

if not exist "frontend\dist\index.html" (
  echo [INFO] Prebuilt frontend\dist missing - Node.js / npm required to build the UI.
  where npm >nul 2>&1
  if errorlevel 1 (
    echo [ERROR] Node.js / npm not found on PATH. Install Node.js 20 LTS from https://nodejs.org/ to build frontend\dist.
    exit /b 1
  )
  echo Installing frontend dependencies and building production bundle...
  call npm --prefix frontend ci --no-audit --no-fund || exit /b 1
  call npm --prefix frontend run build || exit /b 1
) else (
  echo [OK] Prebuilt frontend\dist found. Node.js/npm is NOT required unless you choose to rebuild the UI.
)

echo.
echo [RECOMMENDED] Set your own administrator password securely:
echo   backend\.venv\Scripts\python.exe scripts\setup_admin.py
echo [OPTIONAL] Configure your Google Gemini API key:
echo   CONFIGURE_AI.bat
echo [OPTIONAL] Enable scanned PDF / image OCR:
echo   winget install --id UB-Mannheim.TesseractOCR -e
echo === CareIQ installation complete. Run START_CAREIQ.bat to launch ===
endlocal

@echo off
setlocal
echo === Starting CareIQ ^(http://127.0.0.1:8000 - Academic Prototype^) ===
cd /d "%~dp0"

if not exist ".env" (
  echo [ERROR] .env configuration missing. Run INSTALL_CAREIQ.bat first.
  exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
  echo [ERROR] Virtual environment missing. Run INSTALL_CAREIQ.bat first.
  exit /b 1
)

if not exist "data\careiq.db" (
  echo [ERROR] Database data\careiq.db not found. Run INSTALL_CAREIQ.bat first.
  exit /b 1
)

backend\.venv\Scripts\python.exe -c "import socket, sys; s=socket.socket(); r=s.connect_ex(('127.0.0.1', 8000)); s.close(); sys.exit(1 if r==0 else 0)"
if errorlevel 1 (
  echo [ERROR] Port 8000 is already in use. Run STOP_CAREIQ.bat first, then retry START_CAREIQ.bat.
  exit /b 1
)

if not exist "frontend\dist\index.html" (
  echo [WARN] frontend\dist missing. Attempting frontend build ^(requires Node.js/npm^)...
  call npm --prefix frontend run build || exit /b 1
)

pushd backend
echo Running pending migrations ^(no model retraining occurs at startup^)...
.\.venv\Scripts\alembic.exe upgrade head || (popd & exit /b 1)
echo Starting server and opening browser once ready...
start "" /b powershell -NoProfile -Command "for($i=0;$i -lt 40;$i++){try{$r=Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/health -TimeoutSec 2;if($r.StatusCode -eq 200){Start-Process 'http://127.0.0.1:8000';break}}catch{};Start-Sleep -Milliseconds 500}"
echo Press Ctrl+C in this window to stop CareIQ ^(or run STOP_CAREIQ.bat^).
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
popd
endlocal

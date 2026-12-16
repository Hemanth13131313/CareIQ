@echo off
setlocal
cd /d "%~dp0"
echo === Running CareIQ Regression Tests (Pytest + Frontend Build) ===
if not exist "backend\.venv\Scripts\python.exe" (
  echo [ERROR] backend\.venv missing. Run INSTALL_CAREIQ.bat first.
  exit /b 1
)
backend\.venv\Scripts\python.exe -m pytest tests\ -v --override-ini=asyncio_default_fixture_loop_scope=function || exit /b 1

if exist "frontend\package.json" (
  where npm >nul 2>&1
  if errorlevel 1 (
    echo [WARN] Node.js / npm not found on PATH - skipping frontend rebuild check (prebuilt frontend\dist preserved).
  ) else (
    if not exist "frontend\node_modules" (
      echo Installing frontend dependencies before production rebuild...
      call npm --prefix frontend ci --no-audit --no-fund || exit /b 1
    )
    echo Running frontend production build check...
    call npm --prefix frontend run build || exit /b 1
  )
)
echo === All automated checks passed ===
endlocal

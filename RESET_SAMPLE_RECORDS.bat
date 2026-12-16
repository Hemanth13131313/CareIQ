@echo off
setlocal
cd /d "%~dp0"
echo === Reset CareIQ Sample Records ===
echo IMPORTANT: Stop CareIQ first (run STOP_CAREIQ.bat) so SQLite WAL files are not locked.
echo A safety backup of the current database is created automatically before resetting.
echo.
if not exist "backend\.venv\Scripts\python.exe" (
  echo [ERROR] Virtual environment missing. Run INSTALL_CAREIQ.bat first.
  exit /b 1
)
backend\.venv\Scripts\python.exe backend\reset_demo.py --confirm-demo-reset
endlocal

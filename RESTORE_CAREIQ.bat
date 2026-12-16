@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
  echo Usage: RESTORE_CAREIQ.bat path\to\backup.zip^|backup.db [target.db] [target_uploads_dir]
  exit /b 1
)
set SRC=%~1
set TARGET=%~2
if "%TARGET%"=="" set TARGET=data\careiq_restored.db
set TARGET_UP=%~3
if "%TARGET_UP%"=="" set TARGET_UP=data\uploads_restored
if /I "%~x1"==".zip" (
  backend\.venv\Scripts\python.exe scripts\backup_restore.py restore-bundle --bundle "%SRC%" --target-db "%TARGET%" --target-uploads "%TARGET_UP%"
) else (
  backend\.venv\Scripts\python.exe scripts\backup_restore.py restore --backup "%SRC%" --target "%TARGET%"
)
endlocal

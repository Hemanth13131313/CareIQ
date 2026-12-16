@echo off
setlocal
cd /d "%~dp0"
echo === Creating Full CareIQ Backup Bundle (DB + uploads + models + .env.example, NO secrets) ===
backend\.venv\Scripts\python.exe scripts\backup_restore.py backup-bundle
endlocal

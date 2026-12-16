@echo off
setlocal
echo === Stopping CareIQ server listening on 127.0.0.1:8000 (uvicorn app.main:app) ===
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $_.OwningProcess); if ($p.CommandLine -match 'uvicorn|app\.main:app') { Stop-Process -Id $_.OwningProcess -Force; Write-Host ('Stopped CareIQ PID ' + $_.OwningProcess) } else { Write-Host ('Skipped non-CareIQ PID ' + $_.OwningProcess) } }"
endlocal

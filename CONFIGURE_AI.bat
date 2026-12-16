@echo off
setlocal
cd /d "%~dp0"
echo === CareIQ Secure Gemini API Key Configuration ===
echo Your API key is read with masked input, NEVER echoed on screen, and saved locally in .env (gitignored).
echo Leave blank to keep CareIQ in honest MANUAL_TEMPLATE / DETERMINISTIC_SUPERVISED mode.
echo.

if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Created .env from .env.example.
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$envPath = Join-Path (Get-Location) '.env'; $sec = Read-Host 'Enter your GEMINI_API_KEY (press Enter to skip)' -AsSecureString; $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec); try { $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }; if ([string]::IsNullOrWhiteSpace($plain)) { Write-Host '[INFO] No key entered. .env left in MANUAL_TEMPLATE mode.'; exit 0 }; $lines = Get-Content $envPath; $out = @(); $foundKey = $false; $foundModel = $false; foreach ($l in $lines) { if ($l -match '^GEMINI_API_KEY=') { $out += ('GEMINI_API_KEY=' + $plain.Trim()); $foundKey = $true } elseif ($l -match '^GEMINI_MODEL=') { $out += $l; $foundModel = $true } else { $out += $l } }; if (-not $foundKey) { $out += ('GEMINI_API_KEY=' + $plain.Trim()) }; if (-not $foundModel) { $out += 'GEMINI_MODEL=gemini-3.5-flash-lite' }; Set-Content -Path $envPath -Value $out -Encoding UTF8; Write-Host '[OK] GEMINI_API_KEY saved locally to .env (value not printed).'"

echo.
if exist "backend\.venv\Scripts\python.exe" (
  choice /C YN /M "Run live Gemini connectivity check (scripts\verify_live_genai.py) now?"
  if not errorlevel 2 (
    backend\.venv\Scripts\python.exe scripts\verify_live_genai.py
  )
) else (
  echo [INFO] Run INSTALL_CAREIQ.bat first, then run scripts\verify_live_genai.py to test live Gemini calls.
)
endlocal

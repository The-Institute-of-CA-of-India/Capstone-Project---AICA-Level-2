@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run setup_windows.bat first.
 pause
 exit /b 1
)
powershell -NoProfile -Command "$s=Read-Host 'Enter your Google AI Studio API key (hidden)' -AsSecureString; $p=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($s); try { $env:GEMINI_API_KEY=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($p); & '.\.venv\Scripts\python.exe' app.py } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($p); Remove-Item Env:GEMINI_API_KEY -ErrorAction SilentlyContinue }"
if errorlevel 1 pause

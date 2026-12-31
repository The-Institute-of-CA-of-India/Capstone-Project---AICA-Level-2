@echo off
setlocal
cd /d "%~dp0"
"%~dp0runtime\node.exe" start-tailscale.mjs
pause

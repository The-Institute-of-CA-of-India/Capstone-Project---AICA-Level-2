@echo off
setlocal
cd /d "%~dp0"
"%~dp0runtime\node.exe" share-sample.mjs
if errorlevel 1 pause

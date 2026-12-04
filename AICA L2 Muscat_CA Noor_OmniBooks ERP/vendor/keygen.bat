@echo off
title OmniBooks vendor tool (licence keys)
cd /d "%~dp0"
set PY=%~dp0..\OmniBooks\.venv\Scripts\python.exe
if not exist "%PY%" (echo Python environment not found at %PY% - run OmniBooks\setup_windows.bat first. & pause & exit /b 1)
"%PY%" keygen.py %*
if "%~1"=="" pause

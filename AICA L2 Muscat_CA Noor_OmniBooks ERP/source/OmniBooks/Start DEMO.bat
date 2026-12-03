@echo off
title OmniBooks DEMO - by CA Noor (noor36399@gmail.com)
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Run setup_windows.bat first. & pause & exit /b 1)
set OMNIBOOKS_PORT=5001
.venv\Scripts\python.exe run.py --demo
pause

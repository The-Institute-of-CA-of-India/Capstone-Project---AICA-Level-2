@echo off
title FinSight AI
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel% equ 0 (
  py -3 launch.py --with-claude
) else (
  where python >nul 2>&1
  if errorlevel 1 (
    echo Python is not installed. Install 64-bit Python 3.13 from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  ) else (
    python launch.py --with-claude
  )
)
pause

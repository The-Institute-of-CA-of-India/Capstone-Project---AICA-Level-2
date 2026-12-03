@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\activate.bat (
  echo Create the environment first using INSTALL_AND_RUN.bat.
  pause
  exit /b 1
)
call .venv\Scripts\activate
py -m unittest discover -s tests -v
pause

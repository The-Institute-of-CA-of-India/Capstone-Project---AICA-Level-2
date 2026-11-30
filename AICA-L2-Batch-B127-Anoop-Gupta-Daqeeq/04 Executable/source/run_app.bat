@echo off
REM Runs the app from source without building an exe.
if /i not "%~1"=="__run" (
  start "Daqeeq" cmd /k call "%~f0" __run
  goto :eof
)
cd /d "%~dp0"
set "VPY=%SystemDrive%\DaqeeqBuild\venv\Scripts\python.exe"
if exist "%VPY%" (
  "%VPY%" app\daqeeq_main.py
) else (
  echo Run build_exe.bat once first; it installs the libraries this needs.
)

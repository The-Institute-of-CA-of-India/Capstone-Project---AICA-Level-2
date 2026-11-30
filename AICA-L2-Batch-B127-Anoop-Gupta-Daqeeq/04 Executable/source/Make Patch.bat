@echo off
REM ============================================================
REM  Daqeeq - make a patch (.dqp) from this source folder
REM  Use after a full build (build_exe.bat or Make Release Package.bat) on this PC,
REM  because the patch is sealed with the signing key that build created.
REM  The patch version is __version__ in fawtara_readiness\__init__.py (for example 3.2.1).
REM ============================================================
if /i not "%~1"=="__run" (
  start "Daqeeq - make patch" cmd /k call "%~f0" __run
  goto :eof
)
cd /d "%~dp0"
set "VPY=%SystemDrive%\DaqeeqBuild\venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo  Run build_exe.bat once first: it sets up the build environment and the signing key.
  goto :eof
)
set /p NOTES=One line describing the changes in this patch: 
"%VPY%" tools\patch_tool.py make --notes "%NOTES%"
if errorlevel 1 goto :eof
echo.
echo  Send the .dqp file in the dist folder to users. They install it in Settings, Software updates.
explorer "%~dp0dist"

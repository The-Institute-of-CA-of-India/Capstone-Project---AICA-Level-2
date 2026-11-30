@echo off
REM ============================================================
REM  Daqeeq 3.2 - make the release package
REM  Builds the single-file Daqeeq.exe, then creates Daqeeq-3_2_0.zip with:
REM    READ ME FIRST.txt, Licence terms.txt, Daqeeq User Manual.md,
REM    Daqeeq User Manual.pdf, Daqeeq.exe   (flat, no folders)
REM  Double-click this file. Run it from a local folder, not OneDrive.
REM ============================================================
if /i not "%~1"=="__run" (
  start "Daqeeq - release package" cmd /k call "%~f0" __run
  goto :eof
)
cd /d "%~dp0"
call "%~dp0build_exe.bat" __run onefile
if not exist "%~dp0dist\Daqeeq.exe" (
  echo.
  echo  The exe was not created, so the release package was not made. See the messages above.
  goto :eof
)
echo.
echo [Release] Assembling Daqeeq-3_2_0.zip ...
set "STAGE=%~dp0release_stage"
if exist "%STAGE%" rmdir /S /Q "%STAGE%"
mkdir "%STAGE%"
copy /Y "%~dp0release_docs\READ ME FIRST.txt" "%STAGE%\" >nul
copy /Y "%~dp0release_docs\Licence terms.txt" "%STAGE%\" >nul
copy /Y "%~dp0release_docs\Daqeeq User Manual.md" "%STAGE%\" >nul
copy /Y "%~dp0release_docs\Daqeeq User Manual.pdf" "%STAGE%\" >nul
copy /Y "%~dp0dist\Daqeeq.exe" "%STAGE%\" >nul
if exist "%~dp0Daqeeq-3_2_0.zip" del /Q "%~dp0Daqeeq-3_2_0.zip"
powershell -NoProfile -Command "Compress-Archive -Path '%STAGE%\*' -DestinationPath '%~dp0Daqeeq-3_2_0.zip'"
rmdir /S /Q "%STAGE%"
if exist "%~dp0Daqeeq-3_2_0.zip" (
  echo.
  echo  Done: %~dp0Daqeeq-3_2_0.zip
  echo  It contains 5 files at the top level: READ ME FIRST.txt, Licence terms.txt,
  echo  Daqeeq User Manual.md, Daqeeq User Manual.pdf and Daqeeq.exe.
  explorer /select,"%~dp0Daqeeq-3_2_0.zip"
) else (
  echo  The zip could not be created. The exe is at dist\Daqeeq.exe.
)

@echo off
REM ---------------------------------------------------------------------------
REM  Split a big file (e.g. the built .exe zip) into parts of 20 MB, so each part
REM  can be uploaded on the GitHub website (limit 25 MB per file; 20 MB parts stay safely below it).
REM
REM  Use:  Split_For_GitHub.bat                      (splits dist\GSTR9_8A_Reconciliation_Windows.zip)
REM        or drag any file onto this .bat
REM  Result: folder "github_parts" with  <name>.part001, .part002 ...,
REM          <name>.sha256 (check value) and Join_Parts.bat (to rebuild the file)
REM ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0"
set "SRC=%~1"
if "%SRC%"=="" set "SRC=dist\GSTR9_8A_Reconciliation_Windows.zip"
if not exist "%SRC%" (
    echo File not found: %SRC%
    echo Build the .exe first ^(build_exe.bat^), or drag the file onto this .bat.
    pause
    exit /b 1
)
set "OUT=%~dp0github_parts"
if exist "%OUT%" rmdir /s /q "%OUT%"
mkdir "%OUT%"
echo Splitting %SRC% into 20 MB parts ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$src=(Resolve-Path -LiteralPath $env:SRC).Path; $out=$env:OUT; $name=[IO.Path]::GetFileName($src); $size=20MB; $buf=New-Object byte[] $size; $in=[IO.File]::OpenRead($src); $i=1; try { while(($n=$in.Read($buf,0,$size)) -gt 0) { $p=Join-Path $out ('{0}.part{1:D3}' -f $name,$i); $fs=[IO.File]::Create($p); $fs.Write($buf,0,$n); $fs.Close(); Write-Host ('  ' + [IO.Path]::GetFileName($p) + '   ' + [math]::Round($n/1MB,1) + ' MB'); $i++ } } finally { $in.Close() }; (Get-FileHash -Algorithm SHA256 -LiteralPath $src).Hash | Set-Content -Encoding ascii -LiteralPath (Join-Path $out ($name + '.sha256'))"
if errorlevel 1 (
    echo Splitting failed.
    pause
    exit /b 1
)
copy /Y "%~dp0Join_Parts.bat" "%OUT%\" >nul
echo.
echo Done. Upload EVERYTHING in this folder to GitHub:
echo   %OUT%
echo (all .partNNN files, the .sha256 file and Join_Parts.bat)
explorer "%OUT%"
pause

@echo off
REM ---------------------------------------------------------------------------
REM  Rebuild the original file from its parts (made by Split_For_GitHub.bat).
REM  Put ALL .partNNN files, the .sha256 file and this .bat in one folder and
REM  double-click this .bat. The rebuilt file is checked against the .sha256 value.
REM ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0"
set "FIRST="
for %%F in (*.part001) do set "FIRST=%%F"
if not defined FIRST (
    echo No .part001 file found in this folder: %CD%
    echo Put all downloaded parts in the same folder as this .bat.
    pause
    exit /b 1
)
set "NAME=%FIRST:.part001=%"
echo Rebuilding %NAME% ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$name=$env:NAME; $parts=@(Get-ChildItem -LiteralPath . -Filter ($name + '.part*') | Sort-Object Name); $want=''; if (Test-Path -LiteralPath ($name + '.sha256')) { $want=(Get-Content -LiteralPath ($name + '.sha256') | Select-Object -First 1).Trim() }; $out=[IO.File]::Create((Join-Path (Get-Location) $name)); foreach ($p in $parts) { $b=[IO.File]::ReadAllBytes($p.FullName); $out.Write($b,0,$b.Length); Write-Host ('  added ' + $p.Name) }; $out.Close(); $got=(Get-FileHash -Algorithm SHA256 -LiteralPath $name).Hash; if ($want -and $want -ne $got) { Write-Host 'CHECK FAILED - a part is missing or damaged. Download all parts again.' -ForegroundColor Red; exit 1 } elseif ($want) { Write-Host ('OK - ' + $name + ' rebuilt and verified (' + $parts.Count + ' parts).') -ForegroundColor Green } else { Write-Host ('Rebuilt ' + $name + ' (no .sha256 file, so it could not be verified).') -ForegroundColor Yellow }"
if errorlevel 1 (
    pause
    exit /b 1
)
echo.
echo Now unzip %NAME% and double-click GSTR9_8A_Reconciliation.exe inside it.
echo The .partNNN files can be deleted.
pause

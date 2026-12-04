# Builds OmniBooks.exe (PyInstaller) and then OmniBooks_Setup_<ver>.exe (Inno Setup), and copies the Setup file
# one level above the project folder (the ERP delivery folder).
# Run:  powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1   [-SkipTests]
param([switch]$SkipTests)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root '.venv\Scripts\python.exe'
$Iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw 'Inno Setup 6 not found (winget install JRSoftware.InnoSetup)' }

if (-not $SkipTests) {
    Write-Host '[1/4] Tests'
    & $Py -m pytest -q (Join-Path $Root 'tests')
    if ($LASTEXITCODE -ne 0) { throw 'tests failed' }
}

Write-Host '[2/4] Demo database'
$demo = Join-Path $Root 'data_demo\demo.db'
if (-not (Test-Path $demo)) {
    Push-Location $Root
    & $Py -m app.demo
    Pop-Location
    if ($LASTEXITCODE -ne 0) { throw 'demo build failed' }
}

Write-Host '[3/4] PyInstaller'
Remove-Item (Join-Path $Root 'dist\OmniBooks') -Recurse -Force -ErrorAction SilentlyContinue
& $Py -m PyInstaller (Join-Path $Root 'packaging\OmniBooks.spec') --noconfirm --distpath (Join-Path $Root 'dist') --workpath (Join-Path $Root 'build')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }

Write-Host '[4/4] Inno Setup'
& $Iscc (Join-Path $Root 'packaging\OmniBooks.iss')
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup failed' }
$Deliver = Split-Path -Parent $Root
Get-ChildItem (Join-Path $Root 'dist\installer\*.exe') | ForEach-Object {
    $h = (Get-FileHash $_.FullName -Algorithm SHA256).Hash
    "$h  $($_.Name)" | Set-Content -Encoding ascii ($_.FullName + '.sha256')
    Copy-Item $_.FullName (Join-Path $Deliver $_.Name) -Force
    Copy-Item ($_.FullName + '.sha256') (Join-Path $Deliver ($_.Name + '.sha256')) -Force
    Write-Host ("Built {0}  ({1:N1} MB) -> copied to {2}" -f $_.Name, ($_.Length / 1MB), $Deliver)
}

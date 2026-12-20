# Builds Payroll_Client.exe and Payroll_CA.exe with PyInstaller (Windows PowerShell).
# Usage (from the project root):   powershell -ExecutionPolicy Bypass -File build_scripts\build.ps1
# Output: dist\Payroll_Client\Payroll_Client.exe and dist\Payroll_CA\Payroll_CA.exe
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "Running the automated tests first..."
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest -q tests
if ($LASTEXITCODE -ne 0) { throw "Tests failed - build stopped." }
Remove-Item Env:\QT_QPA_PLATFORM

foreach ($spec in "Payroll_Client.spec", "Payroll_CA.spec") {
    Write-Host "Building $spec ..."
    python -m PyInstaller --noconfirm --clean --distpath dist --workpath build "build_scripts\$spec"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed for $spec" }
}
Get-ChildItem dist\*\*.exe | Select-Object FullName, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 1) } }

# Headless self-test of each packaged executable (synthetic data, temporary folder)
foreach ($app in "Payroll_Client", "Payroll_CA") {
    $out = Join-Path $env:TEMP "$app-selftest.json"
    $p = Start-Process -FilePath "dist\$app\$app.exe" -ArgumentList "--selftest", "`"$out`"" -Wait -PassThru
    Write-Host "$app self-test exit code: $($p.ExitCode)  (details: $out)"
    if ($p.ExitCode -ne 0) { throw "$app self-test failed - see $out" }
}
Write-Host "Done. Distribute each folder under dist\ as a whole (zip it); the .exe needs the files beside it."

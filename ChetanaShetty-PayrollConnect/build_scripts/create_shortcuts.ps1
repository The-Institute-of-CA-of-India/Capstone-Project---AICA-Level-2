# Creates desktop shortcuts for the Payroll Connect executables.
# Usage (from the folder that holds the Payroll_Client and/or Payroll_CA folders):
#   powershell -ExecutionPolicy Bypass -File create_shortcuts.ps1 -InstallDir "C:\Program Files\PayrollConnect"
param([string]$InstallDir = (Join-Path $PSScriptRoot "..\dist"))

$InstallDir = (Resolve-Path $InstallDir).Path
$desktop = [Environment]::GetFolderPath("Desktop")
$shell = New-Object -ComObject WScript.Shell
foreach ($app in @(@{Exe = "Payroll_Client"; Name = "Payroll Connect - Client"},
                   @{Exe = "Payroll_CA"; Name = "Payroll Connect - CA"})) {
    $target = Join-Path $InstallDir "$($app.Exe)\$($app.Exe).exe"
    if (-not (Test-Path $target)) { Write-Host "Skipped (not found): $target"; continue }
    $lnk = $shell.CreateShortcut((Join-Path $desktop "$($app.Name).lnk"))
    $lnk.TargetPath = $target
    $lnk.WorkingDirectory = Split-Path $target
    $lnk.IconLocation = "$target,0"
    $lnk.Description = "Payroll Connect - Intelligent Payroll & Tax Compliance System"
    $lnk.Save()
    Write-Host "Created shortcut: $($app.Name)"
}

# Compliance Desk - start automatically when you log in to Windows.
# Puts a shortcut in YOUR Startup folder (no Administrator rights needed). The shortcut starts the
# program in the background (it has no window) without opening the browser. Undo with remove_autostart.ps1.
#
# Why "when you log in" and not "before log-in": the Google Drive backup folder only exists while
# you are logged in (Google Drive for desktop runs inside your session). Lock the PC with Win+L
# instead of logging off.
param(
    [string]$ExePath = (Join-Path $PSScriptRoot "Compliance Desk.exe"),
    [string]$StartupFolder = [Environment]::GetFolderPath("Startup")
)

if (-not (Test-Path $ExePath)) {
    Write-Host "Could not find '$ExePath'. Keep this file in the same folder as Compliance Desk.exe."
    exit 1
}

$shortcutPath = Join-Path $StartupFolder "Compliance Desk.lnk"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = (Resolve-Path $ExePath).Path
$shortcut.Arguments = "--no-browser"
$shortcut.WorkingDirectory = Split-Path (Resolve-Path $ExePath).Path
$shortcut.WindowStyle = 7          # 7 = minimised (Compliance Desk has no window, so nothing appears)
$shortcut.Description = "Starts Compliance Desk when you log in"
$shortcut.Save()

Write-Host "Done. Compliance Desk will start in the background every time you log in to Windows."
Write-Host "Shortcut: $shortcutPath"

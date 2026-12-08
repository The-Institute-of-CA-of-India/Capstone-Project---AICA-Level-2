# Compliance Desk - stop starting automatically when you log in. Only removes the shortcut;
# the program and its data are not touched.
param(
    [string]$StartupFolder = [Environment]::GetFolderPath("Startup")
)

$shortcutPath = Join-Path $StartupFolder "Compliance Desk.lnk"
if (Test-Path $shortcutPath) {
    Remove-Item $shortcutPath
    Write-Host "Done. Compliance Desk will no longer start automatically."
} else {
    Write-Host "Compliance Desk was not set to start automatically - nothing to remove."
}

# Starts n8n so the incident intake workflow can call the local AI API.
#
#   powershell -ExecutionPolicy Bypass -File n8n\start_n8n.ps1
#
# 1. SSRF protection. n8n blocks HTTP Request nodes from calling private and
#    loopback addresses, including the AI API on http://localhost:8000. This
#    script keeps that protection on and allows only this computer's loopback
#    address (127.0.0.1 and ::1). Every other private range stays blocked. The
#    setting applies only to the n8n started by this script.
#
# 2. Node version. n8n is built for Node 24. On Node 26 some of its native parts
#    have no prebuilt binaries and fail to install. If a separate Node 24 and an
#    n8n installed with it are found in the folders below, they are used.
#    One-time setup (about 15 minutes):
#      npm.cmd install --prefix "$HOME\node24" node@24
#      & "$HOME\node24\node_modules\node\bin\node.exe" "C:\Program Files\nodejs\node_modules\npm\bin\npm-cli.js" install --prefix "$HOME\n8n-app" n8n
#    Otherwise it falls back to npx with the default Node.

$env:N8N_SSRF_ALLOWED_IP_RANGES = "127.0.0.1/32,::1/128"

$node24 = Join-Path $HOME "node24\node_modules\node\bin\node.exe"
$n8nBin = Join-Path $HOME "n8n-app\node_modules\n8n\bin\n8n"

Write-Host "Starting n8n with loopback (localhost) allowed for HTTP Request nodes..." -ForegroundColor Green
Write-Host "Open http://localhost:5678 when it says the editor is accessible. Keep this window open." -ForegroundColor Green

if ((Test-Path $node24) -and (Test-Path $n8nBin)) {
    # Put Node 24 first on PATH so anything n8n starts also uses it.
    $env:Path = (Split-Path $node24) + ";" + $env:Path
    & $node24 $n8nBin start
} else {
    # npx.cmd, not npx: Windows PowerShell may block npx.ps1 when script execution is disabled.
    npx.cmd --yes n8n
}

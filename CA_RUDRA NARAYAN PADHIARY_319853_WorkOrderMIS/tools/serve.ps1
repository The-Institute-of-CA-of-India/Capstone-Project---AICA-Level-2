# WO MIS - minimal local web server for development and testing (no installation needed).
# Serves the kit folder on http://localhost:<Port>/ . Close the window or press Ctrl+C to stop.
param(
  [string]$Root = (Split-Path -Parent $PSScriptRoot),
  [int]$Port = 8080
)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path $Root).Path.TrimEnd('\')
$types = @{
  '.html' = 'text/html; charset=utf-8'; '.htm' = 'text/html; charset=utf-8'; '.css' = 'text/css; charset=utf-8'
  '.js' = 'application/javascript; charset=utf-8'; '.json' = 'application/json; charset=utf-8'; '.png' = 'image/png'
  '.jpg' = 'image/jpeg'; '.svg' = 'image/svg+xml'; '.ico' = 'image/x-icon'; '.txt' = 'text/plain; charset=utf-8'
  '.md' = 'text/plain; charset=utf-8'; '.csv' = 'text/csv; charset=utf-8'; '.pdf' = 'application/pdf'
  '.xlsx' = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
}
$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://localhost:$Port/")
try { $listener.Start() } catch {
  Write-Host "Could not start the server on port $Port. Another program may be using it." -ForegroundColor Red
  Write-Host $_.Exception.Message
  exit 1
}
Write-Host ""
Write-Host "  WO MIS local server running" -ForegroundColor Green
Write-Host "  App   : http://localhost:$Port/app/index.html"
Write-Host "  Demo  : http://localhost:$Port/app/demo.html"
Write-Host "  Tests : http://localhost:$Port/tests/test.html"
Write-Host "  Folder: $Root"
Write-Host "  Close this window to stop the server."
Write-Host ""
try {
  while ($listener.IsListening) {
    $ctx = $listener.GetContext()
    $req = $ctx.Request; $res = $ctx.Response
    try {
      $rel = [System.Uri]::UnescapeDataString($req.Url.AbsolutePath).TrimStart('/')
      if ($rel -eq '') { $rel = 'app/index.html' }
      $path = [System.IO.Path]::GetFullPath((Join-Path $Root $rel))
      if (-not $path.StartsWith($Root, [System.StringComparison]::OrdinalIgnoreCase)) { $res.StatusCode = 403 }
      elseif (Test-Path $path -PathType Container) { $res.StatusCode = 302; $res.RedirectLocation = '/' + $rel.TrimEnd('/') + '/index.html' }
      elseif (Test-Path $path -PathType Leaf) {
        $ext = [System.IO.Path]::GetExtension($path).ToLower()
        $res.ContentType = $(if ($types.ContainsKey($ext)) { $types[$ext] } else { 'application/octet-stream' })
        $res.Headers.Add('Cache-Control', 'no-store')
        $bytes = [System.IO.File]::ReadAllBytes($path)
        $res.ContentLength64 = $bytes.Length
        $res.OutputStream.Write($bytes, 0, $bytes.Length)
      } else { $res.StatusCode = 404 }
      Write-Host ("{0}  {1}  {2}" -f (Get-Date -Format 'HH:mm:ss'), $res.StatusCode, $req.Url.AbsolutePath)
    } catch { $res.StatusCode = 500 } finally { $res.Close() }
  }
} finally { $listener.Stop() }

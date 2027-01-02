# Builds "NCE Financials <version>.zip" (runs without Python) from nce_financials.py. Needs Python 3.13 or later and internet the first time.
# The version comes from APP_VERSION in nce_financials.py.
param([string]$Work = "$env:TEMP\nce_build")
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot; $app = (Resolve-Path "$here\..\..").Path; $src = "$app\nce_financials.py"
$ver = [regex]::Match([IO.File]::ReadAllText($src), 'APP_VERSION = "([\d.]+)"').Groups[1].Value
New-Item -ItemType Directory -Force $Work | Out-Null
$py = "$Work\venv\Scripts\python.exe"; $env:PYTHONDONTWRITEBYTECODE = '1'
function Invoke-Step($what, $exe, $list) {
    $ErrorActionPreference = 'Continue'; & $exe @list *> "$Work\last.log"
    if ($LASTEXITCODE) { Get-Content "$Work\last.log" -Tail 25; throw "$what failed" } }
if (-not (Test-Path $py)) {
    $v = if ((py -0p) -match '-V:3\.13[ *]') { '-3.13' } else { '-3' }  # 3.13 if installed, else the newest
    Invoke-Step 'Environment' 'py' @($v, '-m', 'venv', "$Work\venv") }
Invoke-Step 'Libraries' $py @('-m', 'pip', 'install', 'pyinstaller', 'PySide6_Essentials==6.12.1', 'PySide6_Addons==6.12.1', 'PySide6_WebEngine==6.12.1.140', 'openpyxl==3.1.5', 'XlsxWriter==3.3.7', 'python-docx==1.2.0', 'reportlab==5.2.0', 'defusedxml==0.7.1', 'pypdf==7.4.2')
Invoke-Step 'Icon' $py @("$here\icon.py", $Work, $app)
$v4 = "($($ver.Replace('.', ',')),0)"
[IO.File]::WriteAllText("$Work\ver.txt", "VSVersionInfo(ffi=FixedFileInfo(filevers=$v4,prodvers=$v4),kids=[StringFileInfo([StringTable('040904B0',[StringStruct('FileDescription','NCE Financials'),StringStruct('ProductName','NCE Financials'),StringStruct('FileVersion','$ver'),StringStruct('ProductVersion','$ver')])]),VarFileInfo([VarStruct('Translation',[1033,1200])])])")
Invoke-Step 'Program' $py @('-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed', '--onedir', '--name', 'NCE Financials', '--icon', "$Work\app.ico", '--version-file', "$Work\ver.txt",
    '--collect-data', 'docx', '--collect-data', 'reportlab', '--hidden-import', 'reportlab.pdfbase.ttfonts', '--exclude-module', 'tkinter', '--hidden-import', 'PySide6.QtWebEngineWidgets',
    '--distpath', "$Work\dist", '--workpath', "$Work\work", '--specpath', $Work, $src)
$dist = "$Work\dist\NCE Financials"
$p = Start-Process "$dist\NCE Financials.exe" '--selftest' -Wait -PassThru
if ($p.ExitCode) { throw 'The built program failed its self-test' }
$p = Start-Process "$dist\NCE Financials.exe" '--check-web' -Wait -PassThru
if ($p.ExitCode) { throw 'The built-in browser does not work in the built program' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$out = "$app\Installer\NCE Financials $ver.zip"
Remove-Item $out -ErrorAction SilentlyContinue
[IO.Compression.ZipFile]::CreateFromDirectory($dist, $out, 'Optimal', $true)
"Built $out ({0:N0} MB)" -f ((Get-Item $out).Length / 1MB)
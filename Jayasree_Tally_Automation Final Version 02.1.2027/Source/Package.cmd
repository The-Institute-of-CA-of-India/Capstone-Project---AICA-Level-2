@echo off
cd /d "%~dp0"
python -c "import shutil;shutil.make_archive('payload','zip','dist/Jayasree')"
set fx=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319
"%fx%\csc.exe" /nologo /target:winexe /win32manifest:Setup.manifest /out:Install_Jayasree.exe /resource:payload.zip,payload /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /r:Microsoft.CSharp.dll Setup.cs

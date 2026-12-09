@echo off
cd /d "%~dp0dist\v3\JewelleryInvoiceMaker"
JewelleryInvoiceMaker.exe --selftest > "%~dp0exe_selftest.txt" 2>&1
echo exit=%errorlevel% >> "%~dp0exe_selftest.txt"

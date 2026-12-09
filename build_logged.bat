@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --onedir --windowed --name JewelleryInvoiceMaker --distpath dist\v3 jewellery_invoice_maker.py > build_log.txt 2>&1
echo FINISHED exit=%errorlevel% >> build_log.txt

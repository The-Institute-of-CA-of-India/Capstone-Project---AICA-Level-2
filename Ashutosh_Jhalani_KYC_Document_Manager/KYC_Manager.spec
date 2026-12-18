# PyInstaller spec – build with:  pyinstaller KYC_Manager.spec
# Produces dist\KYC_Manager.exe (single file, no console window).

block_cipher = None

a = Analysis(
    ["run_kyc_manager.py"],
    pathex=["."],
    binaries=[],
    datas=[("kyc_manager/assets", "kyc_manager/assets")],
    hiddenimports=["pillow_heif", "reportlab.graphics.barcode.common", "reportlab.graphics.barcode.code128"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest"],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="KYC_Manager",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon="kyc_manager/assets/icon.ico",
)

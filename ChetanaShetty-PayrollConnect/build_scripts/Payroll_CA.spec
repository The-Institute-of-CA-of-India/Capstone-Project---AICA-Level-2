# PyInstaller specification - Payroll_CA.exe
# Build:  pyinstaller --noconfirm build_scripts\Payroll_CA.spec
import os

exec(open(os.path.join(SPECPATH, "payroll_common.spec.py"), encoding="utf-8").read())  # noqa: S102

a = Analysis([os.path.join(ROOT, "Payroll_CA.py")], pathex=[ROOT], binaries=BINARIES, datas=DATAS, hiddenimports=HIDDEN,
             excludes=EXCLUDES, noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Payroll_CA", console=False,
          icon=os.path.join(ROOT, "assets", "ca.ico"), version=None, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Payroll_CA", upx=False)

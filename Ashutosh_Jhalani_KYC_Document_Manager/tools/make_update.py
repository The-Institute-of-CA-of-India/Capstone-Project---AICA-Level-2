"""Build a .kycupdate file from the current source.

Usage: python tools/make_update.py "What's new text" [output_dir]
"""
import re
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
version = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', (root / "kyc_manager" / "__init__.py").read_text()).group(1)
notes = sys.argv[1] if len(sys.argv) > 1 else ""
out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else root / "dist"
out_dir.mkdir(parents=True, exist_ok=True)
out = out_dir / f"KYC_Update_v{version}.kycupdate"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted((root / "kyc_manager").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            z.write(p, p.relative_to(root).as_posix())
    z.writestr("UPDATE_NOTES.txt", notes)
print(out)

"""Render the WorkPulse icon to assets/icon.png, assets/icon.ico and extension/icon128.png."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> None:
    from PySide6.QtWidgets import QApplication
    from workpulse.ui.main_window import icon_pixmap
    from PIL import Image

    QApplication.instance() or QApplication([])
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    png = assets / "icon.png"
    icon_pixmap("active", 256).save(str(png), "PNG")
    icon_pixmap("active", 128).save(str(ROOT / "extension" / "icon128.png"), "PNG")
    Image.open(png).save(assets / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icons written to", assets)


if __name__ == "__main__":
    main()

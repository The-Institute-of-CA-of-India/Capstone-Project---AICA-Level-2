"""Point pytesseract at the installed Tesseract (Windows installs it outside PATH)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kyc_manager.core import ocr  # noqa: E402
from kyc_manager.core.config import default_tesseract_path  # noqa: E402

ocr.configure(default_tesseract_path())

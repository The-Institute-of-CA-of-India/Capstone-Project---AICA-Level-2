import importlib.metadata
import importlib.util
import platform
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

REQUIRED_PACKAGES = [
    ("streamlit", "streamlit>=1.50.0"),
    ("pandas", "pandas"),
    ("numpy", "numpy"),
    ("plotly", "plotly"),
    ("pymupdf", "pymupdf"),
    ("pdfplumber", "pdfplumber"),
    ("sklearn", "scikit-learn"),
    ("rapidfuzz", "rapidfuzz"),
    ("openpyxl", "openpyxl"),
    ("jinja2", "jinja2"),
    ("PIL", "pillow"),
]


def _needs_streamlit_upgrade() -> bool:
    try:
        ver = importlib.metadata.version("streamlit")
        parts = [int(p) for p in ver.split(".")[:2]]
        return tuple(parts) < (1, 50)
    except Exception:
        return True


def _has_python_ocr() -> bool:
    if importlib.util.find_spec("rapidocr_onnxruntime") is not None:
        return True
    if importlib.util.find_spec("rapidocr") is not None:
        if (
            importlib.util.find_spec("onnxruntime") is not None
            or importlib.util.find_spec("openvino") is not None
        ):
            return True
    return False


def _ensure_ocr() -> None:
    if _has_python_ocr():
        return

    is_64bit = platform.architecture()[0] == "64bit"
    py_ver = sys.version_info[:2]

    # Pick an OCR inference backend that actually ships wheels for this Python version
    if is_64bit and py_ver <= (3, 14):
        ocr_specs = ["onnxruntime", "rapidocr"]
    elif is_64bit and py_ver >= (3, 15):
        # onnxruntime has no cp315 wheels yet; OpenVINO ships cp315 wheels and RapidOCR supports it natively
        ocr_specs = ["openvino", "rapidocr"]
    else:
        ocr_specs = []

    if ocr_specs:
        print(f"Installing offline OCR engine ({', '.join(ocr_specs)})...")
        res = subprocess.run(
            [sys.executable, "-m", "pip", "install", *ocr_specs],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            print("Offline OCR engine installed successfully.")
            return

    if sys.platform == "win32":
        print(
            "Using built-in Windows Native Offline OCR (Windows.Media.Ocr) for scanned PDFs "
            "— no extra OCR package needed."
        )
    else:
        print(
            "Note: Optional Python OCR backend not installed. Digital PDFs will work normally."
        )


def ensure_packages() -> None:
    missing_core = []
    for import_name, pip_spec in REQUIRED_PACKAGES:
        if importlib.util.find_spec(import_name) is None:
            missing_core.append(pip_spec)
        elif import_name == "streamlit" and _needs_streamlit_upgrade():
            missing_core.append(pip_spec)

    if missing_core:
        print(f"Installing / updating required libraries (first run only): {', '.join(missing_core)}")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--upgrade", *missing_core]
        )

    _ensure_ocr()


def main() -> None:
    ensure_packages()
    app_path = Path(__file__).resolve().parent / "app.py"
    url = "http://localhost:8501"
    print(f"Launching FinInsight Corporate Analyzer at {url} ...")
    threading.Timer(2.5, webbrowser.open, args=[url]).start()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(app_path),
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
        ],
        check=False,
    )


if __name__ == "__main__":
    main()

"""
PDF Studio Pro - Local GST Notice Reader, Extractor, Analyzer & Dashboard
========================================================================
Single-file PyQt6 desktop application designed for safe, local-first review
of GST notices (digital and scanned PDFs).

Key Capabilities:
1. Read digital & scanned/image-based PDFs (PyMuPDF + OCR fallback + review flags)
2. Extract structured GST notice fields with source pages & supporting excerpts
3. Categorize notices across standard GST categories with user override
4. Explain & analyze notices: plain-language summary, Officer Statements vs.
   Taxpayer-Confirmed Facts, individual issue breakdown, investigation questions,
   and legal suggestions marked for verification
5. Identify supporting evidence per issue with Available/Unavailable/N/A tracking
6. Interactive Dashboard with KPI cards, QPainter charts, filters & deadline alerts

Reliability & Protection:
- 100% local processing & SQLite storage (no external API uploads)
- Treats PDF text as untrusted plain text (escaped/plain rendering only)
- Never invents missing facts, amounts, deadlines, or citations
- Never submits or sends responses to tax authorities
- Includes prominent informational review disclaimer
"""

from __future__ import annotations

import datetime
import hashlib
import importlib.util
import io
import json
import multiprocessing
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple


# ==============================================================================
# 1. FIRST-RUN DEPENDENCY BOOTSTRAP (Skipped automatically in .exe builds)
# ==============================================================================

APP_NAME = "PDF Studio Pro"
APP_VERSION = "1.0.0"
APP_DATA_DIR = os.path.join(os.path.expanduser("~"), ".pdf_studio_pro")
DEPS_MARKER_PATH = os.path.join(APP_DATA_DIR, ".deps_installed_v1")
DB_PATH = os.path.join(APP_DATA_DIR, "pdf_studio_pro.db")

REQUIRED_PACKAGES = [
    ("PyQt6", "PyQt6"),
    ("fitz", "PyMuPDF"),
    ("PIL", "Pillow"),
    ("pytesseract", "pytesseract"),
]

OPTIONAL_OCR_PACKAGES = [
    ("rapidocr_onnxruntime", "rapidocr-onnxruntime"),
]


def _is_frozen_executable() -> bool:
    """Return True when packaged as a standalone executable (e.g. PyInstaller)."""
    return bool(getattr(sys, "frozen", False) or hasattr(sys, "_MEIPASS"))


def _pip_install(packages: List[str], quiet: bool = True) -> bool:
    """Install pip packages safely without flashing console windows on Windows."""
    if not packages:
        return True
    cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"]
    if quiet:
        cmd.append("--quiet")
    cmd.extend(packages)
    kwargs: Dict[str, Any] = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        result = subprocess.run(cmd, check=False, **kwargs)
        return result.returncode == 0
    except Exception:
        return False


def ensure_dependencies() -> None:
    """
    Auto-install required libraries once on first run when executed as a .py script.
    When packaged as an .exe via PyInstaller, skip installation completely.
    """
    if _is_frozen_executable():
        return

    os.makedirs(APP_DATA_DIR, exist_ok=True)
    missing_pip = [
        pip_name
        for import_name, pip_name in REQUIRED_PACKAGES
        if importlib.util.find_spec(import_name) is None
    ]

    if not missing_pip:
        if not os.path.exists(DEPS_MARKER_PATH):
            try:
                with open(DEPS_MARKER_PATH, "w", encoding="utf-8") as fh:
                    fh.write("ok\n")
            except OSError:
                pass
        return

    print(f"[{APP_NAME}] First-run setup: installing required libraries: {', '.join(missing_pip)}")
    print(f"[{APP_NAME}] Please wait a moment...")
    ok = _pip_install(missing_pip, quiet=False)

    # Best-effort zero-setup OCR fallback package if Tesseract binary is not installed
    if ok and not os.path.exists(DEPS_MARKER_PATH):
        has_tesseract_exe = bool(shutil.which("tesseract"))
        if not has_tesseract_exe:
            for import_name, pip_name in OPTIONAL_OCR_PACKAGES:
                if importlib.util.find_spec(import_name) is None:
                    print(f"[{APP_NAME}] Installing optional built-in OCR fallback ({pip_name})...")
                    _pip_install([pip_name], quiet=True)

    still_missing = [
        pip_name
        for import_name, pip_name in REQUIRED_PACKAGES
        if importlib.util.find_spec(import_name) is None
    ]

    if not still_missing:
        try:
            with open(DEPS_MARKER_PATH, "w", encoding="utf-8") as fh:
                fh.write("ok\n")
        except OSError:
            pass
        print(f"[{APP_NAME}] Setup complete. Launching application...")
    else:
        msg = (
            f"{APP_NAME} could not install required libraries: {', '.join(still_missing)}.\n"
            f"Please ensure Python has internet access and pip works, then run:\n"
            f"pip install {' '.join(still_missing)}"
        )
        print(msg)
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(f"{APP_NAME} - Setup Error", msg)
            root.destroy()
        except Exception:
            pass
        sys.exit(1)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    ensure_dependencies()


# ==============================================================================
# 2. THIRD-PARTY IMPORTS (Guaranteed available after bootstrap / in .exe)
# ==============================================================================

import fitz  # PyMuPDF
from PIL import Image

try:
    import pytesseract
except Exception:
    pytesseract = None

try:
    from rapidocr_onnxruntime import RapidOCR
except Exception:
    RapidOCR = None

from PyQt6.QtCore import Qt, QDate, QRectF, QPointF
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


# ==============================================================================
# 3. THEME & CONSTANTS (Vibrant White, Blue & Red Colour Palette)
# ==============================================================================

THEME = {
    "bg_canvas": "#F4F7FC",
    "bg_white": "#FFFFFF",
    "bg_soft_blue": "#EFF6FF",
    "bg_soft_red": "#FEF2F2",
    "blue_dark": "#0F2A5F",
    "blue_primary": "#1D4ED8",
    "blue_hover": "#1E40AF",
    "blue_light": "#DBEAFE",
    "blue_mid": "#3B82F6",
    "red_primary": "#DC2626",
    "red_hover": "#B91C1C",
    "red_light": "#FEE2E2",
    "red_dark": "#991B1B",
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#64748B",
    "border": "#CBD5E1",
    "border_light": "#E2E8F0",
}

DISCLAIMER_TEXT = (
    "DISCLAIMER: PDF Studio Pro is an informational review aid only. Software-extracted values, "
    "categorizations, issue breakdowns, and legal/evidence suggestions must be independently "
    "verified against the original official notice. Consult a qualified GST professional before acting. "
    "All processing is 100% local; this application never sends notices to external services or tax authorities."
)

NOTICE_CATEGORIES = [
    "ITC Issue",
    "Return Mismatch",
    "Tax Short Payment",
    "Registration Matter",
    "Refund Matter",
    "Audit or Scrutiny",
    "Demand or Recovery",
    "Penalty or Late Fee",
    "Other",
]

REVIEW_STATUSES = [
    "Pending Review",
    "In Review",
    "Reviewed",
    "Needs Attention",
]

EVIDENCE_STATUSES = [
    "Not Checked",
    "Available",
    "Unavailable",
    "Not Applicable",
]

FIELD_DEFINITIONS = [
    ("gstin", "GSTIN"),
    ("taxpayer_name", "Taxpayer / Business Name"),
    ("notice_number", "Notice / Reference / DIN Number"),
    ("notice_date", "Notice Date"),
    ("financial_year", "Financial Year"),
    ("tax_period", "Tax Period"),
    ("notice_type", "Notice Type / Form"),
    ("sections_rules", "Sections & Rules Cited"),
    ("response_due_date", "Response Due Date"),
    ("hearing_date", "Personal Hearing Date"),
    ("tax_amount", "Tax Amount"),
    ("interest_amount", "Interest Amount"),
    ("penalty_amount", "Penalty Amount"),
    ("late_fee_amount", "Late Fee Amount"),
    ("total_amount", "Total Amount"),
    ("allegations_summary", "Allegations (Key Excerpts)"),
    ("requested_documents", "Requested Documents"),
]


# ==============================================================================
# 4. DATA MODELS
# ==============================================================================

@dataclass
class PageData:
    page_number: int
    text: str
    extraction_method: str  # "Digital Text", "Tesseract OCR", "RapidOCR", "Windows OCR", "OCR Unavailable"
    needs_review: bool
    review_reason: str = ""


@dataclass
class ExtractedField:
    key: str
    label: str
    value: str
    status: str         # "Extracted", "Needs review", "Not found"
    provenance: str     # "Stated in Notice", "Software-Extracted", "User-Confirmed"
    source_page: Optional[int] = None
    supporting_text: str = ""
    numeric_value: Optional[float] = None


@dataclass
class NoticeIssue:
    issue_id: str
    title: str
    allegation: str
    relevant_period: str
    amount_text: str
    source_page: Optional[int]
    supporting_excerpt: str
    investigation_questions: List[str] = field(default_factory=list)
    suggested_provisions: List[str] = field(default_factory=list)


@dataclass
class EvidenceItem:
    item_id: str
    issue_id: str
    issue_title: str
    document_name: str
    document_category: str
    relevance_reason: str
    status: str = "Not Checked"  # Not Checked | Available | Unavailable | Not Applicable


# ==============================================================================
# 5. OCR & PDF READING ENGINE
# ==============================================================================

class OCREngineManager:
    """Detects available local OCR engines without requiring complex setup."""

    def __init__(self) -> None:
        self._rapid_ocr_instance = None
        self.tesseract_path = self._find_tesseract_exe()

    @staticmethod
    def _find_tesseract_exe() -> Optional[str]:
        found = shutil.which("tesseract")
        if found:
            return found
        common_paths = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            os.path.join(os.path.expanduser("~"), "AppData", "Local", "Programs", "Tesseract-OCR", "tesseract.exe"),
        ]
        for path in common_paths:
            if os.path.isfile(path):
                return path
        return None

    def get_status_summary(self) -> str:
        engines: List[str] = []
        if pytesseract is not None and self.tesseract_path:
            engines.append(f"Tesseract OCR ({self.tesseract_path})")
        if RapidOCR is not None:
            engines.append("RapidOCR (Built-in ONNX)")
        if sys.platform == "win32":
            engines.append("Windows Built-in OCR (Fallback)")
        if not engines:
            return "No local OCR engine detected (Digital PDFs still work fully)."
        return "Available: " + " -> ".join(engines)

    def ocr_pil_image(self, image: Image.Image) -> Tuple[str, str]:
        """
        Attempt OCR on a PIL Image using local engines only.
        Returns (extracted_text, engine_used).
        """
        # 1. Try Tesseract if installed
        if pytesseract is not None and self.tesseract_path:
            try:
                pytesseract.pytesseract.tesseract_cmd = self.tesseract_path
                txt = pytesseract.image_to_string(image)
                if txt and txt.strip():
                    return txt.strip(), "Tesseract OCR"
            except Exception:
                pass

        # 2. Try RapidOCR (zero-external-binary pip fallback)
        if RapidOCR is not None:
            try:
                if self._rapid_ocr_instance is None:
                    self._rapid_ocr_instance = RapidOCR()
                buf = io.BytesIO()
                image.save(buf, format="PNG")
                result, _ = self._rapid_ocr_instance(buf.getvalue())
                if result:
                    lines = [entry[1] for entry in result if len(entry) >= 2 and entry[1]]
                    joined = "\n".join(lines).strip()
                    if joined:
                        return joined, "RapidOCR"
            except Exception:
                pass

        # 3. Try Windows built-in WinRT OCR via PowerShell on Windows
        if sys.platform == "win32":
            win_txt = self._windows_ocr_fallback(image)
            if win_txt:
                return win_txt, "Windows OCR"

        return "", "OCR Unavailable"

    @staticmethod
    def _windows_ocr_fallback(image: Image.Image) -> str:
        """Invoke built-in Windows.Media.Ocr via PowerShell without external installs."""
        tmp_path = ""
        try:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                tmp_path = tf.name
            image.save(tmp_path, format="PNG")
            ps_script = f"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
function Await($WinRtTask, $ResultType) {{
    $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    }})[0]
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}}
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{tmp_path.replace("'", "''")}')) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -ne $engine) {{
    $res = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    Write-Output $res.Text
}}
$stream.Dispose()
"""
            kwargs: Dict[str, Any] = {
                "capture_output": True,
                "text": True,
                "timeout": 25,
            }
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                **kwargs,
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout.strip()
        except Exception:
            pass
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
        return ""


OCR_MANAGER = OCREngineManager()


def compute_file_sha256(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_pdf_notice(
    file_path: str,
    password_callback=None,
    progress_callback=None,
) -> Tuple[List[PageData], str]:
    """
    Read a PDF file page by page.
    Detects scanned/image-based pages and applies local OCR.
    Raises ValueError with clear user-friendly messages on corrupt/locked/unreadable PDFs.
    Returns (pages_data, pdf_summary_status).
    """
    if not os.path.isfile(file_path):
        raise ValueError("The selected PDF file does not exist or cannot be accessed.")

    try:
        doc = fitz.open(file_path)
    except Exception as exc:
        raise ValueError(
            f"Unable to open PDF. The file may be corrupted or not a valid PDF.\nDetails: {exc}"
        ) from exc

    try:
        if doc.needs_pass:
            authenticated = False
            if password_callback is not None:
                pwd = password_callback(os.path.basename(file_path))
                if pwd is not None:
                    authenticated = bool(doc.authenticate(pwd))
            if not authenticated:
                raise ValueError(
                    "This PDF is password-protected. Please unlock it or provide the correct password."
                )

        if len(doc) == 0:
            raise ValueError("The PDF contains 0 pages and cannot be analyzed.")

        pages: List[PageData] = []
        ocr_pages_count = 0
        flagged_pages_count = 0
        total_pages = len(doc)

        for idx in range(total_pages):
            if progress_callback is not None:
                progress_callback(idx + 1, total_pages)

            page = doc[idx]
            raw_text = (page.get_text("text") or "").strip()
            images_on_page = page.get_images(full=True)

            # Heuristic: little/no text with images or completely blank text -> likely scanned
            is_likely_scanned = len(raw_text) < 40 and (len(images_on_page) > 0 or len(raw_text) == 0)

            if is_likely_scanned:
                ocr_pages_count += 1
                pix = page.get_pixmap(dpi=220)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_text, engine_name = OCR_MANAGER.ocr_pil_image(img)

                if ocr_text:
                    flagged_pages_count += 1
                    pages.append(
                        PageData(
                            page_number=idx + 1,
                            text=ocr_text,
                            extraction_method=engine_name,
                            needs_review=True,
                            review_reason=(
                                f"Scanned/image-based page read via {engine_name}. "
                                "Verify OCR text accuracy against original PDF."
                            ),
                        )
                    )
                else:
                    flagged_pages_count += 1
                    pages.append(
                        PageData(
                            page_number=idx + 1,
                            text=raw_text or "[No extractable text found on this scanned/image page]",
                            extraction_method="OCR Unavailable",
                            needs_review=True,
                            review_reason=(
                                "Scanned/image-based page detected, but no local OCR engine "
                                "succeeded. Install Tesseract OCR or review the page manually."
                            ),
                        )
                    )
            elif len(raw_text) < 80:
                flagged_pages_count += 1
                pages.append(
                    PageData(
                        page_number=idx + 1,
                        text=raw_text,
                        extraction_method="Digital Text",
                        needs_review=True,
                        review_reason="Very low text density on page. Verify whether page contains embedded images.",
                    )
                )
            else:
                pages.append(
                    PageData(
                        page_number=idx + 1,
                        text=raw_text,
                        extraction_method="Digital Text",
                        needs_review=False,
                        review_reason="",
                    )
                )

        if ocr_pages_count > 0 and ocr_pages_count == total_pages:
            pdf_status = f"Scanned PDF ({total_pages} page(s) processed via OCR — Review recommended)"
        elif ocr_pages_count > 0:
            pdf_status = f"Mixed Digital & Scanned PDF ({ocr_pages_count}/{total_pages} page(s) OCR)"
        elif flagged_pages_count > 0:
            pdf_status = f"Digital PDF ({flagged_pages_count} page(s) flagged for review)"
        else:
            pdf_status = f"Digital PDF ({total_pages} page(s) extracted cleanly)"

        return pages, pdf_status
    finally:
        doc.close()


# ==============================================================================
# 6. NOTICE EXTRACTION, CATEGORIZATION & ANALYSIS ENGINE
# ==============================================================================

def parse_indian_amount(amount_str: str) -> Optional[float]:
    """Parse numeric string like '12,34,567.50' safely into float."""
    if not amount_str:
        return None
    cleaned = re.sub(r"[^\d.]", "", amount_str.replace(",", ""))
    if not cleaned or cleaned.count(".") > 1:
        return None
    try:
        val = float(cleaned)
        return val
    except ValueError:
        return None


def format_inr(amount: Optional[float]) -> str:
    """Format float into readable Indian Rupee representation."""
    if amount is None:
        return "Not found"
    neg = amount < 0
    amount = abs(amount)
    integer_part, dec_part = f"{amount:.2f}".split(".")
    if len(integer_part) > 3:
        last3 = integer_part[-3:]
        rest = integer_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted_int = ",".join(reversed(groups)) + "," + last3
    else:
        formatted_int = integer_part
    prefix = "-Rs. " if neg else "Rs. "
    return f"{prefix}{formatted_int}.{dec_part}"


def normalize_date_str(raw_date: str) -> Optional[str]:
    """Parse common Indian notice date formats into YYYY-MM-DD, or return None."""
    if not raw_date:
        return None
    s = re.sub(r"\s+", " ", raw_date.strip()).replace(",", "")
    formats = [
        "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
        "%d/%m/%y", "%d-%m-%y", "%d.%m.%y",
        "%Y-%m-%d",
        "%d %b %Y", "%d %B %Y",
        "%d-%b-%Y", "%d-%B-%Y",
    ]
    for fmt in formats:
        try:
            dt = datetime.datetime.strptime(s, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _snippet_around(text: str, start: int, end: int, radius: int = 70) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    snippet = text[lo:hi].replace("\n", " ")
    snippet = re.sub(r"\s+", " ", snippet).strip()
    if lo > 0:
        snippet = "..." + snippet
    if hi < len(text):
        snippet = snippet + "..."
    return snippet


def _search_pages(
    pages: List[PageData],
    patterns: List[str],
    flags: int = re.IGNORECASE,
) -> List[Tuple[str, int, str, bool]]:
    """Return list of (matched_group, page_number, excerpt, page_needs_review)."""
    hits: List[Tuple[str, int, str, bool]] = []
    for p in pages:
        if not p.text:
            continue
        for pat in patterns:
            for m in re.finditer(pat, p.text, flags):
                val = m.group(1) if m.lastindex and m.lastindex >= 1 else m.group(0)
                val = re.sub(r"\s+", " ", val).strip(" :-,.\t\r\n")
                if val:
                    excerpt = _snippet_around(p.text, m.start(), m.end())
                    hits.append((val, p.page_number, excerpt, p.needs_review))
    return hits


def _make_field_from_hits(
    key: str,
    label: str,
    hits: List[Tuple[str, int, str, bool]],
    postprocess=None,
    is_amount: bool = False,
) -> ExtractedField:
    if not hits:
        return ExtractedField(
            key=key,
            label=label,
            value="Not found",
            status="Not found",
            provenance="Software-Extracted",
            source_page=None,
            supporting_text="",
            numeric_value=None,
        )

    # Deduplicate by normalized value preserving first seen order
    seen = {}
    for val, pg, exc, needs_rev in hits:
        norm = postprocess(val) if postprocess else val
        if not norm:
            continue
        if norm not in seen:
            seen[norm] = (pg, exc, needs_rev)

    if not seen:
        return ExtractedField(
            key=key,
            label=label,
            value="Not found",
            status="Not found",
            provenance="Software-Extracted",
        )

    first_val = next(iter(seen.keys()))
    pg, exc, needs_rev = seen[first_val]
    ambiguous = len(seen) > 1
    status = "Needs review" if (needs_rev or ambiguous) else "Extracted"
    note = ""
    if ambiguous:
        others = ", ".join(list(seen.keys())[1:3])
        note = f" [Multiple values found; verify against notice: {others}]"
    elif needs_rev:
        note = " [Extracted from OCR/flagged page; verify accuracy]"

    num_val = parse_indian_amount(first_val) if is_amount else None
    display_val = format_inr(num_val) if (is_amount and num_val is not None) else first_val

    return ExtractedField(
        key=key,
        label=label,
        value=display_val,
        status=status,
        provenance="Stated in Notice" if not needs_rev else "Software-Extracted",
        source_page=pg,
        supporting_text=exc + note,
        numeric_value=num_val,
    )


def extract_notice_fields(pages: List[PageData]) -> Dict[str, ExtractedField]:
    """
    Extract GST notice details strictly from observed document text.
    Marks uncertain values as 'Needs review' and missing values as 'Not found'.
    Never invents information.
    """
    fields: Dict[str, ExtractedField] = {}

    # 1. GSTIN
    gstin_hits = _search_pages(
        pages,
        [r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b"],
        flags=0,
    )
    fields["gstin"] = _make_field_from_hits("gstin", "GSTIN", gstin_hits)

    # 2. Taxpayer / Business Name
    name_hits = _search_pages(
        pages,
        [
            r"(?:Legal\s*Name(?:\s*of\s*Business)?|Trade\s*Name|Name\s*of\s*(?:the\s*)?Taxpayer|Taxpayer\s*Name)\s*[:\-]\s*([^\n\r]{3,90})",
            r"\b(M/s\.?\s+[A-Z][A-Za-z0-9&.,\-\s]{2,70})",
        ],
    )
    fields["taxpayer_name"] = _make_field_from_hits(
        "taxpayer_name", "Taxpayer / Business Name", name_hits
    )

    # 3. Notice Number / Reference / DIN
    notice_no_hits = _search_pages(
        pages,
        [
            r"(?:Notice\s*(?:No\.?|Number)|SCN\s*(?:No\.?|Number)|Reference\s*(?:No\.?|Number)|Ref\.?\s*No\.?)\s*[:\-]\s*([A-Z0-9][A-Z0-9/\-_]{3,45})",
            r"\bDIN\s*[:\-]\s*([A-Z0-9][A-Z0-9/\-_]{6,35})",
        ],
    )
    fields["notice_number"] = _make_field_from_hits(
        "notice_number", "Notice / Reference / DIN Number", notice_no_hits
    )

    # 4. Notice Date
    date_pat = r"(\d{1,2}[./\-]\d{1,2}[./\-]\d{2,4}|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*,?\s+\d{4})"
    notice_date_hits = _search_pages(
        pages,
        [
            rf"(?:Date\s*of\s*Issue|Notice\s*Date|Issue\s*Date|Dated)\s*[:\-]?\s*{date_pat}",
        ],
    )
    fields["notice_date"] = _make_field_from_hits(
        "notice_date",
        "Notice Date",
        notice_date_hits,
        postprocess=lambda s: normalize_date_str(s) or s,
    )

    # 5. Financial Year
    fy_hits = _search_pages(
        pages,
        [
            r"(?:F\.?\s*Y\.?|Financial\s*Year)\s*[:\-]?\s*(20\d{2}\s*[-–/]\s*(?:20)?\d{2})",
        ],
    )

    def _norm_fy(raw: str) -> str:
        m = re.match(r"(20\d{2})\s*[-–/]\s*(?:20)?(\d{2})", raw.strip())
        return f"{m.group(1)}-{m.group(2)}" if m else raw

    fields["financial_year"] = _make_field_from_hits(
        "financial_year", "Financial Year", fy_hits, postprocess=_norm_fy
    )

    # 6. Tax Period
    period_hits = _search_pages(
        pages,
        [
            r"(?:Tax\s*Period|Period\s*(?:Covered|Involved))\s*[:\-]\s*([^\n\r;]{3,75})",
        ],
    )
    fields["tax_period"] = _make_field_from_hits("tax_period", "Tax Period", period_hits)

    # 7. Notice Type / Form
    type_hits = _search_pages(
        pages,
        [
            r"(?:FORM\s*GST\s*(?:DRC-01A|DRC-01|DRC-07|ASMT-10|ASMT-11|ADT-01|REG-17|REG-31|RFD-08|MOV-07))",
            r"(Show\s*Cause\s*Notice|Intimation\s*of\s*Tax\s*Ascertained|Scrutiny\s*Notice|Audit\s*Intimation|Demand\s*Notice)",
        ],
    )
    fields["notice_type"] = _make_field_from_hits("notice_type", "Notice Type / Form", type_hits)

    # 8. Sections & Rules Cited (aggregate unique mentions across all pages)
    sec_hits = _search_pages(
        pages,
        [
            r"((?:Section|Sec\.?|u/s)\s*\d+(?:\(\d+\))?(?:\([a-z]+\))?(?:\s*(?:read\s*with|of)\s*(?:CGST|SGST|IGST|UGST)\s*Act(?:,\s*2017)?)?)",
            r"(Rule\s*\d+(?:\(\d+\))?(?:\([a-z]+\))?(?:\s*of\s*(?:CGST|SGST|IGST)\s*Rules)?)",
        ],
    )
    if sec_hits:
        unique_secs: List[str] = []
        first_pg = sec_hits[0][1]
        any_ocr = any(h[3] for h in sec_hits)
        excerpts: List[str] = []
        for val, pg, exc, _ in sec_hits:
            norm = re.sub(r"\s+", " ", val).strip()
            if norm.lower() not in [u.lower() for u in unique_secs]:
                unique_secs.append(norm)
                if len(excerpts) < 2:
                    excerpts.append(f"[P.{pg}] {exc}")
        fields["sections_rules"] = ExtractedField(
            key="sections_rules",
            label="Sections & Rules Cited",
            value="; ".join(unique_secs[:12]),
            status="Needs review" if any_ocr else "Extracted",
            provenance="Stated in Notice" if not any_ocr else "Software-Extracted",
            source_page=first_pg,
            supporting_text=" | ".join(excerpts),
        )
    else:
        fields["sections_rules"] = ExtractedField(
            key="sections_rules",
            label="Sections & Rules Cited",
            value="Not found",
            status="Not found",
            provenance="Software-Extracted",
        )

    # 9. Response Due Date
    due_hits = _search_pages(
        pages,
        [
            rf"(?:Reply\s*Due\s*Date|Response\s*Due\s*Date|Due\s*Date\s*for\s*(?:Reply|Submission|Response)|Last\s*Date\s*for\s*Reply|Submit\s*(?:your\s*)?(?:reply|explanation)\s*(?:on\s*or\s*)?by)\s*[:\-]?\s*{date_pat}",
        ],
    )
    fields["response_due_date"] = _make_field_from_hits(
        "response_due_date",
        "Response Due Date",
        due_hits,
        postprocess=lambda s: normalize_date_str(s) or s,
    )

    # 10. Personal Hearing Date
    hearing_hits = _search_pages(
        pages,
        [
            rf"(?:Personal\s*Hearing\s*(?:Date)?|Date\s*of\s*(?:Personal\s*)?Hearing|Hearing\s*(?:is\s*)?(?:fixed|scheduled)\s*(?:on|for))\s*[:\-]?\s*{date_pat}",
        ],
    )
    fields["hearing_date"] = _make_field_from_hits(
        "hearing_date",
        "Personal Hearing Date",
        hearing_hits,
        postprocess=lambda s: normalize_date_str(s) or s,
    )

    # 11-15. Amounts (Tax, Interest, Penalty, Late Fee, Total)
    amt_num = r"(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)"
    tax_hits = _search_pages(
        pages,
        [
            rf"(?:Total\s*Tax(?:\s*Demanded|\s*Short\s*Paid|\s*Liability)?|Tax\s*(?:Amount|Demanded|Payable|Liability))\s*[:\-]?\s*{amt_num}",
        ],
    )
    fields["tax_amount"] = _make_field_from_hits(
        "tax_amount", "Tax Amount", tax_hits, is_amount=True
    )

    int_hits = _search_pages(
        pages,
        [rf"Interest(?:\s*Amount|\s*u/s\s*50)?\s*[:\-]?\s*{amt_num}"],
    )
    fields["interest_amount"] = _make_field_from_hits(
        "interest_amount", "Interest Amount", int_hits, is_amount=True
    )

    pen_hits = _search_pages(
        pages,
        [rf"Penalty(?:\s*Amount|\s*Proposed)?\s*[:\-]?\s*{amt_num}"],
    )
    fields["penalty_amount"] = _make_field_from_hits(
        "penalty_amount", "Penalty Amount", pen_hits, is_amount=True
    )

    late_hits = _search_pages(
        pages,
        [rf"Late\s*Fee(?:\s*Amount)?\s*[:\-]?\s*{amt_num}"],
    )
    fields["late_fee_amount"] = _make_field_from_hits(
        "late_fee_amount", "Late Fee Amount", late_hits, is_amount=True
    )

    tot_hits = _search_pages(
        pages,
        [
            rf"(?:Total\s*(?:Demand|Amount\s*Payable|Liability|Proposed\s*Demand)|Grand\s*Total)\s*[:\-]?\s*{amt_num}",
        ],
    )
    fields["total_amount"] = _make_field_from_hits(
        "total_amount", "Total Amount", tot_hits, is_amount=True
    )

    # 16. Allegations (Key Excerpts)
    allegation_keywords = re.compile(
        r"(discrepanc|mismatch|excess\s*itc|short\s*paid|inadmissible|contraven|alleged|show\s*cause|liable\s*to\s*pay|wrongly\s*availed|non[\-\s]?fil)",
        re.IGNORECASE,
    )
    alleged_lines: List[Tuple[str, int]] = []
    for p in pages:
        for line in re.split(r"(?<=[.!?])\s+|\n+", p.text):
            clean = re.sub(r"\s+", " ", line).strip()
            if len(clean) >= 25 and allegation_keywords.search(clean):
                if clean not in [a[0] for a in alleged_lines]:
                    alleged_lines.append((clean, p.page_number))
            if len(alleged_lines) >= 6:
                break
        if len(alleged_lines) >= 6:
            break

    if alleged_lines:
        any_ocr_al = any(p.needs_review for p in pages)
        fields["allegations_summary"] = ExtractedField(
            key="allegations_summary",
            label="Allegations (Key Excerpts)",
            value=f"{len(alleged_lines)} allegation statement(s) extracted",
            status="Needs review" if any_ocr_al else "Extracted",
            provenance="Stated in Notice",
            source_page=alleged_lines[0][1],
            supporting_text=" | ".join(f"[P.{pg}] {txt}" for txt, pg in alleged_lines[:3]),
        )
    else:
        fields["allegations_summary"] = ExtractedField(
            key="allegations_summary",
            label="Allegations (Key Excerpts)",
            value="Not found",
            status="Not found",
            provenance="Software-Extracted",
        )

    # 17. Requested Documents
    doc_kw = re.compile(
        r"(submit|produce|furnish|enclose|supporting\s*documents|invoices|reconciliation|ledger|bank\s*statement|e[\-\s]?way\s*bill|challan|gstr)",
        re.IGNORECASE,
    )
    req_lines: List[Tuple[str, int]] = []
    for p in pages:
        for line in p.text.splitlines():
            clean = re.sub(r"\s+", " ", line).strip()
            if len(clean) >= 18 and doc_kw.search(clean):
                if clean not in [r[0] for r in req_lines]:
                    req_lines.append((clean, p.page_number))
            if len(req_lines) >= 8:
                break
        if len(req_lines) >= 8:
            break

    if req_lines:
        fields["requested_documents"] = ExtractedField(
            key="requested_documents",
            label="Requested Documents",
            value=" | ".join(t for t, _ in req_lines[:4]),
            status="Needs review" if any(p.needs_review for p in pages) else "Extracted",
            provenance="Stated in Notice",
            source_page=req_lines[0][1],
            supporting_text=" | ".join(f"[P.{pg}] {t}" for t, pg in req_lines[:4]),
        )
    else:
        fields["requested_documents"] = ExtractedField(
            key="requested_documents",
            label="Requested Documents",
            value="Not found",
            status="Not found",
            provenance="Software-Extracted",
        )

    return fields


def categorize_notice(pages: List[PageData], fields: Dict[str, ExtractedField]) -> str:
    """Suggest the best-matching GST category based on notice text & extracted fields."""
    full_text = "\n".join(p.text for p in pages).lower()
    ntype = fields.get("notice_type", ExtractedField("", "", "", "", "")).value.lower()
    secs = fields.get("sections_rules", ExtractedField("", "", "", "", "")).value.lower()

    if "reg-17" in ntype or "reg-31" in ntype or "cancellation of registration" in full_text or "section 29" in secs:
        return "Registration Matter"
    if "rfd-08" in ntype or "refund" in full_text or "section 54" in secs:
        return "Refund Matter"
    if "adt-01" in ntype or "section 65" in secs or "audit" in ntype:
        return "Audit or Scrutiny"
    if any(k in full_text for k in ["excess itc", "input tax credit", "gstr-2b", "gstr-2a", "section 16", "17(5)", "rule 36"]):
        return "ITC Issue"
    if "asmt-10" in ntype or any(k in full_text for k in ["gstr-1 vs gstr-3b", "mismatch", "discrepancy", "section 61"]):
        return "Return Mismatch"
    if any(k in full_text for k in ["short payment", "short paid", "under-declared", "tax not paid"]):
        return "Tax Short Payment"
    if any(k in ntype for k in ["drc-01", "drc-07", "demand"]) or any(k in secs for k in ["section 73", "section 74", "section 79"]):
        return "Demand or Recovery"
    if any(k in full_text for k in ["late fee", "section 47", "section 122", "section 125", "penalty only"]):
        return "Penalty or Late Fee"
    return "Other"


def extract_officer_statements(pages: List[PageData]) -> List[Dict[str, Any]]:
    """Extract distinct statements/claims made by the officer in the notice."""
    claim_re = re.compile(
        r"(it\s*is\s*(?:observed|noticed|alleged|found|revealed)|discrepanc|mismatch|excess\s*itc|short\s*paid|inadmissible|liable\s*to\s*(?:pay|be)|contravention|failed\s*to|you\s*are\s*(?:hereby\s*)?called\s*upon)",
        re.IGNORECASE,
    )
    statements: List[Dict[str, Any]] = []
    seen = set()
    for p in pages:
        for sent in re.split(r"(?<=[.!?])\s+|\n+", p.text):
            clean = re.sub(r"\s+", " ", sent).strip()
            if len(clean) >= 28 and claim_re.search(clean) and clean not in seen:
                seen.add(clean)
                statements.append(
                    {
                        "id": str(uuid.uuid4())[:8],
                        "page": p.page_number,
                        "statement": clean,
                        "source_tag": "Stated by Officer in Notice (Unverified Claim)",
                    }
                )
            if len(statements) >= 12:
                return statements
    return statements


def analyze_notice_issues(
    pages: List[PageData],
    fields: Dict[str, ExtractedField],
) -> Tuple[str, List[NoticeIssue], List[EvidenceItem]]:
    """
    Generate:
    - Plain-language overview summary (marked as generated)
    - Individual issue breakdown with investigation questions & suggested provisions
    - Supporting evidence checklist per issue
    """
    period_val = fields["tax_period"].value
    fy_val = fields["financial_year"].value
    relevant_period = period_val if period_val != "Not found" else (f"FY {fy_val}" if fy_val != "Not found" else "Not specified in notice")

    issue_rules = [
        {
            "key": "itc_mismatch",
            "title": "Excess / Unmatched Input Tax Credit (GSTR-3B vs GSTR-2A/2B)",
            "regex": r"(excess\s*itc|gstr[\-\s]?2[ab]|rule\s*36\(4\)|16\(2\)\(aa\)|itc\s*availed\s*in\s*gstr[\-\s]?3b)",
            "plain": "The officer alleges that Input Tax Credit (ITC) claimed in GSTR-3B exceeds the eligible credit auto-populated in GSTR-2A/2B.",
            "questions": [
                "Are all underlying supplier tax invoices physically/digitally available and genuine?",
                "Did the suppliers file GSTR-1 late (after the GSTR-2B cut-off date) or report invoices under B2C/wrong GSTIN?",
                "Are there timing differences (e.g., March invoices claimed in April/May) or ISD/import IGST credits not reflected in standard 2B rows?",
                "Were payments made to suppliers within 180 days as required under Rule 37?",
            ],
            "provisions": [
                "Section 16(2)(a), (aa), (b), (c) of CGST Act, 2017 [Verify]",
                "Rule 36(4) of CGST Rules, 2017 [Verify applicability by period]",
                "CBIC Circular 183/15/2022-GST / 193/05/2023-GST (for FY 2017-18 to 2019-20 mismatches) [Verify]",
            ],
            "evidence": [
                ("GSTR-2B / GSTR-2A & GSTR-3B Returns", "Returns", "Compare supplier-wise credit auto-populated against ITC claimed in GSTR-3B."),
                ("Purchase Register & Invoice-wise ITC Reconciliation", "Reconciliation Statements", "Identify exact invoice-level variances, timing differences, or import IGST entries."),
                ("Original Tax Invoices & Debit Notes", "Invoices", "Substantiate possession of valid tax-paying documents under Section 16(2)(a)."),
                ("Bank Statements / Payment Proofs to Suppliers", "Bank Statements", "Demonstrate payment of value + tax within 180 days (Rule 37 compliance)."),
                ("E-Way Bills & Lorry/Transport Receipts", "E-Way Bills", "Prove actual receipt of goods as required under Section 16(2)(b)."),
            ],
        },
        {
            "key": "blocked_cancelled_itc",
            "title": "Ineligible / Blocked Credit or Non-Compliant / Cancelled Suppliers",
            "regex": r"(blocked\s*credit|17\(5\)|cancelled\s*(?:suo[\-\s]?moto|registration)|non[\-\s]?existent|bogus|fake\s*invoice|16\(2\)\(c\))",
            "plain": "The notice questions ITC related to blocked categories (e.g., Section 17(5)) or purchases from suppliers whose GST registration was cancelled or who defaulted on tax payment.",
            "questions": [
                "Was the supplier's GSTIN active on the actual date of invoice and supply?",
                "Do purchase orders, e-way bills, weighment slips, and bank transfers prove genuine movement of goods/services?",
                "Does the expense fall under an exception to Section 17(5) (e.g., further supply, plant & machinery)?",
            ],
            "provisions": [
                "Section 17(5) of CGST Act, 2017 (Blocked Credits) [Verify]",
                "Section 16(2)(c) & Rule 37A of CGST Rules, 2017 [Verify]",
                "Section 74 / Section 73 applicability (fraud vs. bona fide error) [Verify]",
            ],
            "evidence": [
                ("Supplier GSTIN Status & Filing History Screenshots", "Returns", "Verify supplier registration was active at the time of transaction."),
                ("Purchase Orders, Contracts & Delivery Challans", "Contracts", "Establish commercial substance and bona fide business transaction."),
                ("E-Way Bills & Transporter/Toll/Weighbridge Records", "E-Way Bills", "Corroborate physical movement and receipt of goods."),
                ("Bank Account Statements (RTGS/NEFT/UPI Trails)", "Bank Statements", "Prove payment through normal banking channels."),
                ("General Ledger & Fixed Asset / Expense Ledgers", "Ledgers", "Demonstrate accounting treatment and whether item is eligible plant/machinery or input."),
            ],
        },
        {
            "key": "output_mismatch",
            "title": "Output Tax Liability / GSTR-1 vs GSTR-3B Short Payment",
            "regex": r"(gstr[\-\s]?1\s*vs\s*gstr[\-\s]?3b|short\s*paid|under[\-\s]?declared|output\s*tax|tax\s*liability\s*declared\s*in\s*gstr[\-\s]?1)",
            "plain": "The officer alleges that outward tax liability reported in GSTR-1 (or e-way bills/books) exceeds the tax actually discharged in GSTR-3B.",
            "questions": [
                "Were any invoices duplicated, cancelled, or amended via credit notes in subsequent months?",
                "Was any tax already paid through Form DRC-03 or adjusted in later GSTR-3B returns?",
                "Are exempt, zero-rated, or RCM supplies misclassified in GSTR-1 vs GSTR-3B?",
            ],
            "provisions": [
                "Section 37 & Section 39 of CGST Act, 2017 [Verify]",
                "Section 73 / Section 75(12) (Self-assessed tax) [Verify]",
                "Rule 88C of CGST Rules, 2017 (DRC-01B intimation) [Verify]",
            ],
            "evidence": [
                ("GSTR-1 & GSTR-3B Monthly Summaries", "Returns", "Compare outward taxable value and tax breakups month-by-month."),
                ("Outward Tax & Sales Register Reconciliation", "Reconciliation Statements", "Trace credit notes, amendments (Table 9A), or clerical reporting errors."),
                ("Sales Invoices & Credit Notes", "Invoices", "Verify correct tax rate, HSN, and cancelled/amended invoices."),
                ("Form DRC-03 / PMT-06 Payment Challans & Electronic Cash/Credit Ledger", "Payment Challans", "Prove any voluntary payment or discharge already made."),
            ],
        },
        {
            "key": "interest_penalty_latefee",
            "title": "Interest, Penalty, or Late Fee Computation",
            "regex": r"(interest\s*u/s\s*50|section\s*50|rule\s*88b|late\s*fee|section\s*47|section\s*122|penalty\s*(?:u/s|proposed))",
            "plain": "The notice proposes recovery of statutory interest, late fee, or penalty on alleged delayed filings, delayed tax payments, or tax shortfalls.",
            "questions": [
                "Was interest calculated only on the net cash tax liability (proviso to Section 50(1)) rather than gross tax?",
                "Was sufficient balance available in the Electronic Credit Ledger during the period (Rule 88B)?",
                "Are penalty sections invoked proportionate (Section 73 vs 74 — fraud/suppression threshold)?",
            ],
            "provisions": [
                "Section 50(1) Proviso & Section 50(3) of CGST Act, 2017 [Verify]",
                "Rule 88B of CGST Rules, 2017 (Manner of calculating interest) [Verify]",
                "Section 73(5)/(6)/(8) (Penalty waiver if tax+interest paid within timelines) [Verify]",
            ],
            "evidence": [
                ("Electronic Cash & Credit Ledger Statements", "Ledgers", "Check available ITC balance to determine net cash vs credit utilization under Rule 88B."),
                ("GSTR-3B Filing Date & Challan Date Proofs (PMT-06 / DRC-03)", "Payment Challans", "Verify exact delay days and any prior interest/late fee already remitted."),
                ("Interest & Late Fee Re-computation Sheet", "Reconciliation Statements", "Recalculate interest strictly on net cash liability / wrongly utilized ITC."),
            ],
        },
        {
            "key": "registration_refund_audit",
            "title": "Registration / Refund / Audit Observation",
            "regex": r"(reg[\-\s]?17|cancellation\s*of\s*registration|rfd[\-\s]?08|refund\s*(?:claim|rejection)|adt[\-\s]?01|audit\s*observation)",
            "plain": "The notice raises procedural or substantive compliance queries concerning GST registration validity, a pending refund claim, or statutory audit observations.",
            "questions": [
                "Are principal and additional places of business accurately updated on the GST portal with rent/ownership proof?",
                "For refund claims, do export/inverted duty workings match GSTR-2B, shipping bills, and FIRC/BRC?",
                "Were all audit queries supported by reconciliation between audited financial statements (GSTR-9C) and returns?",
            ],
            "provisions": [
                "Section 29 & Rule 21/22 (Registration) OR Section 54 & Rule 89 (Refund) OR Section 65 (Audit) [Verify]",
            ],
            "evidence": [
                ("GST Registration Certificate, Rent Agreement & Electricity Bill", "Contracts", "Prove genuine existence and possession of registered premises."),
                ("Audited Financial Statements, Trial Balance & GSTR-9/9C", "Reconciliation Statements", "Reconcile turnover, tax, and ITC with books of accounts."),
                ("Export Shipping Bills / FIRC / BRC or Refund Statement", "Invoices", "Substantiate refund eligibility and realization of proceeds."),
                ("Bank Statements & Payment Challans", "Bank Statements", "Corroborate business receipts, supplier payments, and tax deposits."),
            ],
        },
    ]

    issues: List[NoticeIssue] = []
    evidence_items: List[EvidenceItem] = []

    for rule in issue_rules:
        pat = re.compile(rule["regex"], re.IGNORECASE)
        matched_page: Optional[int] = None
        matched_excerpt = ""
        matched_amount = "Not separately stated (check notice table)"

        for p in pages:
            m = pat.search(p.text)
            if m:
                matched_page = p.page_number
                matched_excerpt = _snippet_around(p.text, m.start(), m.end(), radius=95)
                # Try finding an amount near the match in the same snippet
                amt_m = re.search(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d{1,2})?)", matched_excerpt)
                if amt_m:
                    parsed = parse_indian_amount(amt_m.group(1))
                    if parsed is not None:
                        matched_amount = format_inr(parsed)
                break

        if matched_page is not None:
            iid = f"ISS-{len(issues) + 1:02d}"
            issues.append(
                NoticeIssue(
                    issue_id=iid,
                    title=rule["title"],
                    allegation=rule["plain"],
                    relevant_period=relevant_period,
                    amount_text=matched_amount,
                    source_page=matched_page,
                    supporting_excerpt=matched_excerpt,
                    investigation_questions=list(rule["questions"]),
                    suggested_provisions=list(rule["provisions"]),
                )
            )
            for doc_name, doc_cat, reason in rule["evidence"]:
                evidence_items.append(
                    EvidenceItem(
                        item_id=str(uuid.uuid4())[:8],
                        issue_id=iid,
                        issue_title=rule["title"],
                        document_name=doc_name,
                        document_category=doc_cat,
                        relevance_reason=reason,
                        status="Not Checked",
                    )
                )

    # Fallback general issue if no specific pattern fired
    if not issues:
        first_page = pages[0].page_number if pages else None
        first_excerpt = (pages[0].text[:240].replace("\n", " ").strip() + "...") if pages and pages[0].text else "No readable text found."
        iid = "ISS-01"
        issues.append(
            NoticeIssue(
                issue_id=iid,
                title="General Notice Query / Show Cause Issue",
                allegation="The document appears to raise GST compliance queries or directions. Review the extracted text carefully as specific standard patterns were not matched automatically.",
                relevant_period=relevant_period,
                amount_text=fields["total_amount"].value,
                source_page=first_page,
                supporting_excerpt=first_excerpt,
                investigation_questions=[
                    "What exact statutory provision or discrepancy has the officer cited?",
                    "What is the exact reply deadline and whether a personal hearing has been offered?",
                    "Do the books of accounts and filed returns align with the figures stated in the notice?",
                ],
                suggested_provisions=[
                    "Verify sections explicitly quoted in the notice text [Verify]",
                ],
            )
        )
        for doc_name, doc_cat, reason in [
            ("Filed GST Returns (GSTR-1, GSTR-3B, GSTR-2B, GSTR-9)", "Returns", "Baseline check of reported turnover, tax, and ITC."),
            ("Books of Accounts & Reconciliation Statements", "Reconciliation Statements", "Compare accounting records against GST portal figures."),
            ("Tax Invoices, Payment Challans & Bank Statements", "Invoices", "Substantiate underlying transactions and tax payments."),
        ]:
            evidence_items.append(
                EvidenceItem(
                    item_id=str(uuid.uuid4())[:8],
                    issue_id=iid,
                    issue_title="General Notice Query / Show Cause Issue",
                    document_name=doc_name,
                    document_category=doc_cat,
                    relevance_reason=reason,
                    status="Not Checked",
                )
            )

    # Build plain-language summary (clearly marked as generated)
    ntype = fields["notice_type"].value
    nnum = fields["notice_number"].value
    taxpayer = fields["taxpayer_name"].value
    tot = fields["total_amount"].value
    due = fields["response_due_date"].value

    summary_parts = [
        f"[GENERATED SUMMARY - VERIFY AGAINST ORIGINAL NOTICE]",
        f"This appears to be a {ntype if ntype != 'Not found' else 'GST notice'} "
        f"(Ref: {nnum}) concerning {taxpayer if taxpayer != 'Not found' else 'the taxpayer'} "
        f"for {relevant_period}.",
        f"Total alleged/proposed demand noted: {tot}. Response due date extracted: {due}.",
        f"Software detected {len(issues)} distinct issue area(s): "
        + "; ".join(iss.title for iss in issues)
        + ".",
    ]
    plain_summary = "\n".join(summary_parts)

    return plain_summary, issues, evidence_items


# ==============================================================================
# 7. BUILT-IN SAMPLE MOCK NOTICE (Text & Local PDF Generator)
# ==============================================================================

SAMPLE_MOCK_NOTICE_PAGES = [
    """GOVERNMENT OF INDIA - OFFICE OF THE ASSISTANT COMMISSIONER OF STATE TAX
FORM GST DRC-01
Show Cause Notice under Section 73 of the CGST/SGST Act, 2017

Notice No: SCN/GST/2026-27/0482
Notice Date: 18/11/2026
DIN: 20261173ZZ00048219A

To,
Legal Name of Business: M/s Apex Precision Components Pvt. Ltd.
GSTIN: 27AABCA4829K1Z5
Financial Year: 2022-23
Tax Period: April 2022 to March 2023

Subject: Intimation and Show Cause Notice for excess ITC availed and short payment of output tax u/s 73 read with Rule 36(4) & Section 50.

1. During scrutiny of returns filed in Form GSTR-3B vis-a-vis Form GSTR-2B and Form GSTR-1 for FY 2022-23, the following discrepancies were observed:

Issue A - Excess Input Tax Credit (ITC) Availed:
It is observed that the taxpayer availed ITC of Rs. 8,45,000.00 in Form GSTR-3B whereas eligible ITC reflected in Form GSTR-2B is Rs. 6,15,000.00, resulting in excess ITC claim of Rs. 2,30,000.00 in contravention of Section 16(2)(aa) and Rule 36(4) of CGST Rules, 2017. Furthermore, ITC of Rs. 70,000.00 pertains to M/s Sunrise Traders whose GST registration was cancelled suo-moto w.e.f. 01/06/2022, attracting Section 16(2)(c).

Issue B - Output Tax Liability Mismatch (GSTR-1 vs GSTR-3B):
It is noticed that outward tax declared in GSTR-1 exceeded tax discharged in GSTR-3B by Rs. 1,25,000.00 for October 2022 and December 2022, leading to short payment of tax.""",

    """2. Computation of Proposed Demand (FY 2022-23):
Tax Amount: Rs. 4,25,000.00
Interest u/s 50: Rs. 1,14,750.00
Penalty Proposed u/s 73(9): Rs. 42,500.00
Late Fee: Rs. 2,000.00
Total Demand: Rs. 5,84,250.00

3. Documents Required for Verification:
You are hereby called upon to submit your written reply along with the following supporting documents:
- Invoice-wise reconciliation statement of GSTR-2B vs GSTR-3B and Purchase Register.
- Copies of original tax invoices, e-way bills, and transport receipts for disputed ITC.
- Bank statements proving payment to suppliers within 180 days.
- GSTR-1 vs GSTR-3B outward supply reconciliation and DRC-03 challans, if any tax already paid.

4. Hearing & Reply Timeline:
Response Due Date: 20/12/2026
Personal Hearing Date: 28/12/2026

You are requested to show cause why the above tax, interest u/s 50, and penalty should not be demanded and recovered under Section 73 of the CGST Act, 2017.""",
]


def create_sample_mock_pdf(output_path: str) -> None:
    """Create a real 2-page sample mock GST notice PDF locally using PyMuPDF."""
    doc = fitz.open()
    try:
        for page_text in SAMPLE_MOCK_NOTICE_PAGES:
            page = doc.new_page(width=595, height=842)
            rect = fitz.Rect(42, 42, 553, 800)
            page.insert_textbox(rect, page_text, fontsize=10, fontname="helv")
        doc.save(output_path)
    finally:
        doc.close()


# ==============================================================================
# 8. LOCAL SQLITE STORAGE MANAGER
# ==============================================================================

class DatabaseManager:
    """100% local SQLite storage for notices, edits, facts, and evidence status."""

    def __init__(self, db_path: str = DB_PATH) -> None:
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notices (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_path TEXT,
                    file_hash TEXT,
                    uploaded_at TEXT NOT NULL,
                    pdf_status TEXT NOT NULL,
                    category TEXT NOT NULL,
                    review_status TEXT NOT NULL,
                    plain_summary TEXT NOT NULL,
                    pages_json TEXT NOT NULL,
                    fields_json TEXT NOT NULL,
                    officer_statements_json TEXT NOT NULL,
                    taxpayer_facts_json TEXT NOT NULL,
                    issues_json TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    notes TEXT DEFAULT ''
                )
                """
            )
            conn.commit()

    def list_notices(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notices ORDER BY uploaded_at DESC"
            ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def get_notice(self, notice_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM notices WHERE id = ?", (notice_id,)
            ).fetchone()
        return self._row_to_record(row) if row else None

    def save_notice(self, record: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO notices (
                    id, filename, file_path, file_hash, uploaded_at, pdf_status,
                    category, review_status, plain_summary,
                    pages_json, fields_json, officer_statements_json,
                    taxpayer_facts_json, issues_json, evidence_json, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    filename=excluded.filename,
                    file_path=excluded.file_path,
                    pdf_status=excluded.pdf_status,
                    category=excluded.category,
                    review_status=excluded.review_status,
                    plain_summary=excluded.plain_summary,
                    pages_json=excluded.pages_json,
                    fields_json=excluded.fields_json,
                    officer_statements_json=excluded.officer_statements_json,
                    taxpayer_facts_json=excluded.taxpayer_facts_json,
                    issues_json=excluded.issues_json,
                    evidence_json=excluded.evidence_json,
                    notes=excluded.notes
                """,
                (
                    record["id"],
                    record["filename"],
                    record.get("file_path", ""),
                    record.get("file_hash", ""),
                    record["uploaded_at"],
                    record["pdf_status"],
                    record["category"],
                    record["review_status"],
                    record["plain_summary"],
                    json.dumps([asdict(p) if isinstance(p, PageData) else p for p in record["pages"]]),
                    json.dumps(
                        {
                            k: (asdict(v) if isinstance(v, ExtractedField) else v)
                            for k, v in record["fields"].items()
                        }
                    ),
                    json.dumps(record["officer_statements"]),
                    json.dumps(record["taxpayer_facts"]),
                    json.dumps([asdict(i) if isinstance(i, NoticeIssue) else i for i in record["issues"]]),
                    json.dumps([asdict(e) if isinstance(e, EvidenceItem) else e for e in record["evidence"]]),
                    record.get("notes", ""),
                ),
            )
            conn.commit()

    def delete_notice(self, notice_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM notices WHERE id = ?", (notice_id,))
            conn.commit()

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> Dict[str, Any]:
        pages = [PageData(**p) for p in json.loads(row["pages_json"])]
        raw_fields = json.loads(row["fields_json"])
        fields = {k: ExtractedField(**v) for k, v in raw_fields.items()}
        issues = [NoticeIssue(**i) for i in json.loads(row["issues_json"])]
        evidence = [EvidenceItem(**e) for e in json.loads(row["evidence_json"])]
        return {
            "id": row["id"],
            "filename": row["filename"],
            "file_path": row["file_path"] or "",
            "file_hash": row["file_hash"] or "",
            "uploaded_at": row["uploaded_at"],
            "pdf_status": row["pdf_status"],
            "category": row["category"],
            "review_status": row["review_status"],
            "plain_summary": row["plain_summary"],
            "pages": pages,
            "fields": fields,
            "officer_statements": json.loads(row["officer_statements_json"]),
            "taxpayer_facts": json.loads(row["taxpayer_facts_json"]),
            "issues": issues,
            "evidence": evidence,
            "notes": row["notes"] or "",
        }


def build_notice_record(
    filename: str,
    file_path: str,
    file_hash: str,
    pages: List[PageData],
    pdf_status: str,
) -> Dict[str, Any]:
    """Run extraction, categorization, issue analysis, and evidence mapping for a PDF."""
    fields = extract_notice_fields(pages)
    category = categorize_notice(pages, fields)
    officer_statements = extract_officer_statements(pages)
    plain_summary, issues, evidence = analyze_notice_issues(pages, fields)

    has_flagged_page = any(p.needs_review for p in pages)
    has_missing_core = any(
        fields[k].status in ("Not found", "Needs review")
        for k in ("gstin", "notice_number", "response_due_date")
    )
    initial_status = "Needs Attention" if (has_flagged_page or has_missing_core) else "Pending Review"

    return {
        "id": str(uuid.uuid4())[:12],
        "filename": filename,
        "file_path": file_path,
        "file_hash": file_hash,
        "uploaded_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "pdf_status": pdf_status,
        "category": category,
        "review_status": initial_status,
        "plain_summary": plain_summary,
        "pages": pages,
        "fields": fields,
        "officer_statements": officer_statements,
        "taxpayer_facts": [],
        "issues": issues,
        "evidence": evidence,
        "notes": "",
    }


# ==============================================================================
# 9. CUSTOM VIBRANT CHARTS (White / Blue / Red Native QPainter Widgets)
# ==============================================================================

class BarChartWidget(QFrame):
    """Crisp native PyQt6 bar chart using White, Royal Blue, and Crimson Red."""

    def __init__(self, title: str, subtitle: str = "", value_is_currency: bool = False) -> None:
        super().__init__()
        self.title = title
        self.subtitle = subtitle
        self.value_is_currency = value_is_currency
        self.items: List[Tuple[str, float, str]] = []  # (label, value, hex_color)
        self.setMinimumHeight(250)
        self.setObjectName("ChartCard")

    def set_data(self, items: List[Tuple[str, float, str]]) -> None:
        self.items = items
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        rect = self.rect()
        pad_x = 18
        pad_top = 14

        # Title
        painter.setPen(QColor(THEME["blue_dark"]))
        title_font = QFont("Segoe UI", 10, QFont.Weight.Bold)
        painter.setFont(title_font)
        painter.drawText(QRectF(pad_x, pad_top, rect.width() - 2 * pad_x, 22), Qt.AlignmentFlag.AlignLeft, self.title)

        if self.subtitle:
            painter.setPen(QColor(THEME["text_muted"]))
            sub_font = QFont("Segoe UI", 8)
            painter.setFont(sub_font)
            painter.drawText(QRectF(pad_x, pad_top + 20, rect.width() - 2 * pad_x, 16), Qt.AlignmentFlag.AlignLeft, self.subtitle)

        chart_top = pad_top + (44 if self.subtitle else 30)
        chart_bottom = rect.height() - 48
        chart_left = pad_x + 8
        chart_right = rect.width() - pad_x - 8
        chart_h = max(40.0, float(chart_bottom - chart_top))
        chart_w = max(80.0, float(chart_right - chart_left))

        # Baseline
        painter.setPen(QPen(QColor(THEME["border"]), 1.2))
        painter.drawLine(QPointF(chart_left, chart_bottom), QPointF(chart_right, chart_bottom))

        if not self.items or all(v <= 0 for _, v, _ in self.items):
            painter.setPen(QColor(THEME["text_muted"]))
            painter.setFont(QFont("Segoe UI", 9))
            painter.drawText(
                QRectF(chart_left, chart_top, chart_w, chart_h),
                Qt.AlignmentFlag.AlignCenter,
                "No data for current filter selection",
            )
            return

        max_val = max(v for _, v, _ in self.items)
        if max_val <= 0:
            max_val = 1.0

        # Subtle horizontal grid lines
        grid_pen = QPen(QColor(THEME["border_light"]), 1, Qt.PenStyle.DashLine)
        for frac in (0.25, 0.5, 0.75, 1.0):
            y = chart_bottom - chart_h * frac
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(chart_left, y), QPointF(chart_right, y))

        n = len(self.items)
        slot_w = chart_w / max(1, n)
        bar_w = min(48.0, max(14.0, slot_w * 0.56))

        label_font = QFont("Segoe UI", 8)
        val_font = QFont("Segoe UI", 8, QFont.Weight.Bold)
        fm = QFontMetrics(label_font)

        for idx, (label, val, color_hex) in enumerate(self.items):
            cx = chart_left + slot_w * (idx + 0.5)
            bar_h = (val / max_val) * (chart_h - 18.0) if val > 0 else 0.0
            bx = cx - bar_w / 2.0
            by = chart_bottom - bar_h

            if bar_h > 0:
                path = QPainterPath()
                path.addRoundedRect(QRectF(bx, by, bar_w, bar_h), 5, 5)
                painter.fillPath(path, QBrush(QColor(color_hex)))

            # Value label above bar
            val_text = self._short_currency(val) if self.value_is_currency else f"{int(val) if val == int(val) else val:.1f}"
            painter.setPen(QColor(THEME["text_primary"]))
            painter.setFont(val_font)
            painter.drawText(
                QRectF(cx - slot_w / 2.0, max(chart_top - 4, by - 20), slot_w, 18),
                Qt.AlignmentFlag.AlignCenter,
                val_text,
            )

            # X-axis label
            elided = fm.elidedText(label, Qt.TextElideMode.ElideRight, int(slot_w - 4))
            painter.setPen(QColor(THEME["text_secondary"]))
            painter.setFont(label_font)
            painter.drawText(
                QRectF(cx - slot_w / 2.0, chart_bottom + 6, slot_w, 32),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                elided,
            )

    @staticmethod
    def _short_currency(val: float) -> str:
        if val >= 10000000:
            return f"{val / 10000000:.2f}Cr"
        if val >= 100000:
            return f"{val / 100000:.2f}L"
        if val >= 1000:
            return f"{val / 1000:.1f}K"
        return f"{val:.0f}"


class HorizontalBreakdownWidget(QFrame):
    """Horizontal stacked/progress breakdown chart in White, Blue & Red."""

    def __init__(self, title: str, subtitle: str = "") -> None:
        super().__init__()
        self.title = title
        self.subtitle = subtitle
        self.items: List[Tuple[str, float, str]] = []
        self.setMinimumHeight(250)
        self.setObjectName("ChartCard")

    def set_data(self, items: List[Tuple[str, float, str]]) -> None:
        self.items = items
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        rect = self.rect()
        pad_x = 18
        pad_top = 14

        painter.setPen(QColor(THEME["blue_dark"]))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.drawText(QRectF(pad_x, pad_top, rect.width() - 2 * pad_x, 22), Qt.AlignmentFlag.AlignLeft, self.title)

        if self.subtitle:
            painter.setPen(QColor(THEME["text_muted"]))
            painter.setFont(QFont("Segoe UI", 8))
            painter.drawText(QRectF(pad_x, pad_top + 20, rect.width() - 2 * pad_x, 16), Qt.AlignmentFlag.AlignLeft, self.subtitle)

        y_start = pad_top + (46 if self.subtitle else 34)
        avail_h = max(40.0, float(rect.height() - y_start - 14))
        total = sum(v for _, v, _ in self.items)

        if not self.items or total <= 0:
            painter.setPen(QColor(THEME["text_muted"]))
            painter.setFont(QFont("Segoe UI", 9))
            painter.drawText(
                QRectF(pad_x, y_start, rect.width() - 2 * pad_x, avail_h),
                Qt.AlignmentFlag.AlignCenter,
                "No data for current filter selection",
            )
            return

        row_h = min(40.0, avail_h / max(1, len(self.items)))
        bar_left = pad_x
        bar_w = max(80.0, float(rect.width() - 2 * pad_x))

        for idx, (label, val, color_hex) in enumerate(self.items):
            y = y_start + idx * row_h
            pct = (val / total) * 100.0 if total > 0 else 0.0

            painter.setPen(QColor(THEME["text_primary"]))
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
            painter.drawText(QRectF(bar_left, y, bar_w * 0.72, 18), Qt.AlignmentFlag.AlignLeft, label)

            painter.setPen(QColor(THEME["text_secondary"]))
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            painter.drawText(
                QRectF(bar_left, y, bar_w, 18),
                Qt.AlignmentFlag.AlignRight,
                f"{int(val)} ({pct:.0f}%)",
            )

            track_y = y + 20
            track_h = 10.0
            track_path = QPainterPath()
            track_path.addRoundedRect(QRectF(bar_left, track_y, bar_w, track_h), 5, 5)
            painter.fillPath(track_path, QBrush(QColor(THEME["border_light"])))

            fill_w = max(6.0 if val > 0 else 0.0, (val / total) * bar_w)
            if fill_w > 0:
                fill_path = QPainterPath()
                fill_path.addRoundedRect(QRectF(bar_left, track_y, fill_w, track_h), 5, 5)
                painter.fillPath(fill_path, QBrush(QColor(color_hex)))


# ==============================================================================
# 10. DIALOGS (Field Editor & Disclaimer)
# ==============================================================================

class EditFieldDialog(QDialog):
    """Allow the user to edit/confirm an extracted notice field and its source page."""

    def __init__(self, field_obj: ExtractedField, max_pages: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Review / Confirm Field - {field_obj.label}")
        self.setMinimumWidth(480)
        self.field_obj = field_obj

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.value_edit = QLineEdit(field_obj.value)
        form.addRow("Field Value:", self.value_edit)

        self.page_combo = QComboBox()
        self.page_combo.addItem("Not specified", None)
        for pg in range(1, max(1, max_pages) + 1):
            self.page_combo.addItem(f"Page {pg}", pg)
        if field_obj.source_page:
            idx = self.page_combo.findData(field_obj.source_page)
            if idx >= 0:
                self.page_combo.setCurrentIndex(idx)
        form.addRow("Source Page:", self.page_combo)

        self.status_combo = QComboBox()
        self.status_combo.addItems(["Extracted", "Needs review", "Not found"])
        idx_s = self.status_combo.findText(field_obj.status)
        if idx_s >= 0:
            self.status_combo.setCurrentIndex(idx_s)
        form.addRow("Review Status:", self.status_combo)

        self.excerpt_edit = QPlainTextEdit(field_obj.supporting_text)
        self.excerpt_edit.setMaximumHeight(90)
        form.addRow("Supporting Excerpt:", self.excerpt_edit)

        layout.addLayout(form)

        info_lbl = QLabel("Saving a reviewed value marks its provenance as 'User-Confirmed'.")
        info_lbl.setStyleSheet(f"color: {THEME['blue_primary']}; font-size: 11px;")
        layout.addWidget(info_lbl)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def apply_to_field(self) -> ExtractedField:
        new_val = self.value_edit.text().strip() or "Not found"
        new_status = self.status_combo.currentText()
        if new_val == "Not found":
            new_status = "Not found"
        elif new_status == "Not found":
            new_status = "Extracted"

        is_amount = self.field_obj.key.endswith("_amount")
        num_val = parse_indian_amount(new_val) if is_amount else None
        if is_amount and num_val is not None:
            new_val = format_inr(num_val)

        return ExtractedField(
            key=self.field_obj.key,
            label=self.field_obj.label,
            value=new_val,
            status=new_status,
            provenance="User-Confirmed" if new_val != "Not found" else "Software-Extracted",
            source_page=self.page_combo.currentData(),
            supporting_text=self.excerpt_edit.toPlainText().strip(),
            numeric_value=num_val,
        )


# ==============================================================================
# 11. MAIN APPLICATION WINDOW: PDF STUDIO PRO
# ==============================================================================

class PDFStudioProWindow(QMainWindow):
    """Main desktop window for PDF Studio Pro."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — GST Notice Analyzer & Working Paper Workspace")
        self.resize(1360, 860)
        self.setMinimumSize(1080, 700)

        self.db = DatabaseManager()
        self.notices: List[Dict[str, Any]] = []
        self.current_notice_id: Optional[str] = None

        self._apply_stylesheet()
        self._build_ui()
        self._reload_data()

    # --------------------------------------------------------------------------
    # Stylesheet (White, Blue & Red Vibrant Professional Theme)
    # --------------------------------------------------------------------------
    def _apply_stylesheet(self) -> None:
        qss = f"""
        QMainWindow, QWidget {{
            background-color: {THEME['bg_canvas']};
            color: {THEME['text_primary']};
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 13px;
        }}
        #TopHeader {{
            background-color: {THEME['blue_dark']};
            border-bottom: 4px solid {THEME['red_primary']};
        }}
        #BrandBadge {{
            background-color: {THEME['red_primary']};
            color: #FFFFFF;
            font-weight: 800;
            font-size: 14px;
            padding: 5px 10px;
            border-radius: 6px;
        }}
        #BrandTitle {{
            color: #FFFFFF;
            font-weight: 700;
            font-size: 18px;
            background: transparent;
        }}
        #BrandSub {{
            color: {THEME['blue_light']};
            font-size: 11px;
            background: transparent;
        }}
        #Sidebar {{
            background-color: {THEME['bg_white']};
            border-right: 1px solid {THEME['border_light']};
        }}
        QPushButton#NavBtn {{
            text-align: left;
            padding: 12px 16px;
            border: none;
            border-left: 4px solid transparent;
            background-color: transparent;
            color: {THEME['text_secondary']};
            font-weight: 600;
            font-size: 13px;
        }}
        QPushButton#NavBtn:hover {{
            background-color: {THEME['bg_soft_blue']};
            color: {THEME['blue_primary']};
        }}
        QPushButton#NavBtn[active="true"] {{
            background-color: {THEME['bg_soft_blue']};
            color: {THEME['blue_primary']};
            border-left: 4px solid {THEME['red_primary']};
            font-weight: 700;
        }}
        QPushButton#PrimaryBlueBtn {{
            background-color: {THEME['blue_primary']};
            color: #FFFFFF;
            border: none;
            border-radius: 7px;
            padding: 8px 15px;
            font-weight: 600;
        }}
        QPushButton#PrimaryBlueBtn:hover {{
            background-color: {THEME['blue_hover']};
        }}
        QPushButton#PrimaryRedBtn {{
            background-color: {THEME['red_primary']};
            color: #FFFFFF;
            border: none;
            border-radius: 7px;
            padding: 8px 15px;
            font-weight: 600;
        }}
        QPushButton#PrimaryRedBtn:hover {{
            background-color: {THEME['red_hover']};
        }}
        QPushButton#OutlineBlueBtn {{
            background-color: #FFFFFF;
            color: {THEME['blue_primary']};
            border: 1.5px solid {THEME['blue_primary']};
            border-radius: 7px;
            padding: 7px 13px;
            font-weight: 600;
        }}
        QPushButton#OutlineBlueBtn:hover {{
            background-color: {THEME['bg_soft_blue']};
        }}
        QPushButton#OutlineRedBtn {{
            background-color: #FFFFFF;
            color: {THEME['red_primary']};
            border: 1.5px solid {THEME['red_primary']};
            border-radius: 7px;
            padding: 7px 13px;
            font-weight: 600;
        }}
        QPushButton#OutlineRedBtn:hover {{
            background-color: {THEME['bg_soft_red']};
        }}
        #DisclaimerBar {{
            background-color: {THEME['bg_soft_red']};
            border-left: 5px solid {THEME['red_primary']};
            border-bottom: 1px solid {THEME['red_light']};
        }}
        #Card, #ChartCard {{
            background-color: {THEME['bg_white']};
            border: 1px solid {THEME['border_light']};
            border-radius: 10px;
        }}
        #KpiCardBlue {{
            background-color: {THEME['bg_white']};
            border: 1px solid {THEME['border_light']};
            border-top: 4px solid {THEME['blue_primary']};
            border-radius: 10px;
        }}
        #KpiCardNavy {{
            background-color: {THEME['bg_white']};
            border: 1px solid {THEME['border_light']};
            border-top: 4px solid {THEME['blue_dark']};
            border-radius: 10px;
        }}
        #KpiCardRed {{
            background-color: {THEME['bg_white']};
            border: 1px solid {THEME['border_light']};
            border-top: 4px solid {THEME['red_primary']};
            border-radius: 10px;
        }}
        QTableWidget {{
            background-color: #FFFFFF;
            alternate-background-color: #F8FAFC;
            border: 1px solid {THEME['border_light']};
            border-radius: 8px;
            gridline-color: {THEME['border_light']};
            selection-background-color: {THEME['blue_light']};
            selection-color: {THEME['blue_dark']};
        }}
        QHeaderView::section {{
            background-color: {THEME['blue_dark']};
            color: #FFFFFF;
            padding: 8px 10px;
            border: none;
            font-weight: 600;
            font-size: 12px;
        }}
        QTabWidget::pane {{
            border: 1px solid {THEME['border_light']};
            background-color: {THEME['bg_white']};
            border-radius: 8px;
        }}
        QTabBar::tab {{
            background-color: {THEME['bg_canvas']};
            color: {THEME['text_secondary']};
            padding: 9px 16px;
            border-top-left-radius: 7px;
            border-top-right-radius: 7px;
            margin-right: 4px;
            font-weight: 600;
        }}
        QTabBar::tab:selected {{
            background-color: {THEME['blue_primary']};
            color: #FFFFFF;
        }}
        QTabBar::tab:hover:!selected {{
            background-color: {THEME['blue_light']};
            color: {THEME['blue_dark']};
        }}
        QComboBox, QLineEdit, QDateEdit, QPlainTextEdit, QTextEdit {{
            background-color: #FFFFFF;
            border: 1px solid {THEME['border']};
            border-radius: 6px;
            padding: 5px 8px;
            color: {THEME['text_primary']};
        }}
        QComboBox:focus, QLineEdit:focus, QDateEdit:focus, QPlainTextEdit:focus {{
            border: 1.5px solid {THEME['blue_primary']};
        }}
        QGroupBox {{
            background-color: #FFFFFF;
            border: 1px solid {THEME['border_light']};
            border-radius: 8px;
            margin-top: 12px;
            font-weight: 700;
            color: {THEME['blue_dark']};
            padding-top: 10px;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            left: 12px;
            padding: 0 6px;
        }}
        """
        self.setStyleSheet(qss)

    # --------------------------------------------------------------------------
    # UI Skeleton
    # --------------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Top Header Bar
        header = QFrame()
        header.setObjectName("TopHeader")
        header.setFixedHeight(66)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(18, 10, 18, 10)
        h_layout.setSpacing(12)

        badge = QLabel("PDF")
        badge.setObjectName("BrandBadge")
        h_layout.addWidget(badge)

        brand_box = QVBoxLayout()
        brand_box.setSpacing(1)
        title_lbl = QLabel(APP_NAME)
        title_lbl.setObjectName("BrandTitle")
        sub_lbl = QLabel("Local GST Notice Reader, Analyzer & Compliance Working Paper Suite")
        sub_lbl.setObjectName("BrandSub")
        brand_box.addWidget(title_lbl)
        brand_box.addWidget(sub_lbl)
        h_layout.addLayout(brand_box)

        h_layout.addStretch()

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(160)
        self.progress_bar.setVisible(False)
        self.progress_bar.setStyleSheet(
            f"QProgressBar {{ background: #FFFFFF; border-radius: 6px; text-align: center; color: {THEME['blue_dark']}; }}"
            f"QProgressBar::chunk {{ background: {THEME['red_primary']}; border-radius: 6px; }}"
        )
        h_layout.addWidget(self.progress_bar)

        btn_sample_pdf = QPushButton("Save Sample PDF")
        btn_sample_pdf.setObjectName("OutlineBlueBtn")
        btn_sample_pdf.clicked.connect(self.on_save_sample_pdf)
        h_layout.addWidget(btn_sample_pdf)

        btn_load_mock = QPushButton("Load Sample Notice")
        btn_load_mock.setObjectName("PrimaryBlueBtn")
        btn_load_mock.clicked.connect(self.on_load_sample_mock)
        h_layout.addWidget(btn_load_mock)

        btn_open_pdf = QPushButton("+ Open PDF Notice(s)")
        btn_open_pdf.setObjectName("PrimaryRedBtn")
        btn_open_pdf.clicked.connect(self.on_open_pdfs)
        h_layout.addWidget(btn_open_pdf)

        root_layout.addWidget(header)

        # 2. Persistent Reliability Disclaimer Bar
        disc_bar = QFrame()
        disc_bar.setObjectName("DisclaimerBar")
        d_layout = QHBoxLayout(disc_bar)
        d_layout.setContentsMargins(16, 6, 16, 6)
        disc_lbl = QLabel(DISCLAIMER_TEXT)
        disc_lbl.setWordWrap(True)
        disc_lbl.setTextFormat(Qt.TextFormat.PlainText)
        disc_lbl.setStyleSheet(f"color: {THEME['red_dark']}; font-size: 11px; font-weight: 600; background: transparent;")
        d_layout.addWidget(disc_lbl)
        root_layout.addWidget(disc_bar)

        # 3. Body: Sidebar + Stacked Pages
        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        s_layout = QVBoxLayout(sidebar)
        s_layout.setContentsMargins(0, 14, 0, 14)
        s_layout.setSpacing(4)

        self.nav_buttons: List[QPushButton] = []
        nav_specs = [
            ("Dashboard", 0),
            ("Notice Workspace", 1),
            ("All Notices", 2),
            ("Capstone & Safeguards", 3),
        ]
        for label, idx in nav_specs:
            btn = QPushButton(f"  {label}")
            btn.setObjectName("NavBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, i=idx: self.switch_page(i))
            s_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        s_layout.addStretch()

        side_info = QFrame()
        side_info.setStyleSheet(
            f"background: {THEME['bg_soft_blue']}; border: 1px solid {THEME['blue_light']}; "
            f"border-radius: 8px; margin: 10px;"
        )
        si_layout = QVBoxLayout(side_info)
        si_title = QLabel("Local-Only Mode")
        si_title.setStyleSheet(f"color: {THEME['blue_dark']}; font-weight: 700; font-size: 12px; background: transparent;")
        si_text = QLabel("Storage: Local SQLite\nNetwork Uploads: Disabled\nAuto-Submit: Blocked")
        si_text.setStyleSheet(f"color: {THEME['text_secondary']}; font-size: 11px; background: transparent;")
        si_layout.addWidget(si_title)
        si_layout.addWidget(si_text)
        s_layout.addWidget(side_info)

        body_layout.addWidget(sidebar)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_dashboard_page())
        self.stack.addWidget(self._build_workspace_page())
        self.stack.addWidget(self._build_all_notices_page())
        self.stack.addWidget(self._build_about_page())

        body_layout.addWidget(self.stack, 1)
        root_layout.addWidget(body, 1)

        self.switch_page(0)

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for idx, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", "true" if idx == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    # --------------------------------------------------------------------------
    # Page 0: Dashboard
    # --------------------------------------------------------------------------
    def _build_dashboard_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 18, 20, 20)
        layout.setSpacing(14)

        # Filter Bar
        filter_card = QFrame()
        filter_card.setObjectName("Card")
        fl = QHBoxLayout(filter_card)
        fl.setContentsMargins(14, 10, 14, 10)
        fl.setSpacing(10)

        fl.addWidget(QLabel("FY:"))
        self.f_fy = QComboBox()
        self.f_fy.currentIndexChanged.connect(self._refresh_dashboard)
        fl.addWidget(self.f_fy)

        fl.addWidget(QLabel("Category:"))
        self.f_cat = QComboBox()
        self.f_cat.addItem("All Categories")
        self.f_cat.addItems(NOTICE_CATEGORIES)
        self.f_cat.currentIndexChanged.connect(self._refresh_dashboard)
        fl.addWidget(self.f_cat)

        fl.addWidget(QLabel("Status:"))
        self.f_status = QComboBox()
        self.f_status.addItem("All Statuses")
        self.f_status.addItems(REVIEW_STATUSES)
        self.f_status.currentIndexChanged.connect(self._refresh_dashboard)
        fl.addWidget(self.f_status)

        fl.addWidget(QLabel("Due Date:"))
        self.f_due_mode = QComboBox()
        self.f_due_mode.addItems(["All Due Dates", "Overdue", "Due Next 7 Days", "Due Next 30 Days", "Custom Range"])
        self.f_due_mode.currentIndexChanged.connect(self._on_due_filter_changed)
        fl.addWidget(self.f_due_mode)

        self.f_due_from = QDateEdit()
        self.f_due_from.setCalendarPopup(True)
        self.f_due_from.setDate(QDate.currentDate().addMonths(-3))
        self.f_due_from.dateChanged.connect(self._refresh_dashboard)
        self.f_due_from.setVisible(False)
        fl.addWidget(self.f_due_from)

        self.f_due_to = QDateEdit()
        self.f_due_to.setCalendarPopup(True)
        self.f_due_to.setDate(QDate.currentDate().addMonths(3))
        self.f_due_to.dateChanged.connect(self._refresh_dashboard)
        self.f_due_to.setVisible(False)
        fl.addWidget(self.f_due_to)

        btn_reset = QPushButton("Reset")
        btn_reset.setObjectName("OutlineBlueBtn")
        btn_reset.clicked.connect(self._reset_dashboard_filters)
        fl.addWidget(btn_reset)
        fl.addStretch()

        layout.addWidget(filter_card)

        # KPI Cards Row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)

        kpi_card_1, self.kpi_total_notices, self.kpi_total_sub = self._make_kpi_card("Total Notices", "KpiCardBlue", THEME["blue_primary"])
        kpi_card_2, self.kpi_total_amount, self.kpi_amount_sub = self._make_kpi_card("Alleged Demand", "KpiCardNavy", THEME["blue_dark"])
        kpi_card_3, self.kpi_deadlines, self.kpi_deadlines_sub = self._make_kpi_card("Overdue / Upcoming", "KpiCardRed", THEME["red_primary"])
        kpi_card_4, self.kpi_uncertain, self.kpi_uncertain_sub = self._make_kpi_card("Missing / Uncertain Info", "KpiCardRed", THEME["red_dark"])

        for card in (kpi_card_1, kpi_card_2, kpi_card_3, kpi_card_4):
            kpi_row.addWidget(card, 1)

        layout.addLayout(kpi_row)

        # Charts Row
        charts_row = QHBoxLayout()
        charts_row.setSpacing(12)

        self.chart_category = BarChartWidget("Notices by Category", "Filtered distribution across GST categories")
        self.chart_fy = BarChartWidget("Notices by Financial Year", "FY extracted from notice text")
        self.chart_status = HorizontalBreakdownWidget("Notices by Review Status", "Current review workflow progress")
        self.chart_amounts = BarChartWidget("Amount Breakdown (Rs.)", "Tax, Interest, Penalty & Late Fee", value_is_currency=True)

        charts_row.addWidget(self.chart_category, 1)
        charts_row.addWidget(self.chart_fy, 1)
        charts_row.addWidget(self.chart_status, 1)
        charts_row.addWidget(self.chart_amounts, 1)
        layout.addLayout(charts_row)

        # Action Tables Row
        tables_row = QHBoxLayout()
        tables_row.setSpacing(12)

        # Upcoming & Overdue Deadlines Table
        dl_card = QFrame()
        dl_card.setObjectName("Card")
        dl_layout = QVBoxLayout(dl_card)
        dl_title = QLabel("Upcoming & Overdue Due Dates")
        dl_title.setStyleSheet(f"color: {THEME['red_primary']}; font-weight: 700; font-size: 14px;")
        dl_layout.addWidget(dl_title)

        self.tbl_deadlines = QTableWidget(0, 5)
        self.tbl_deadlines.setHorizontalHeaderLabels(["Notice No.", "Taxpayer", "Due Date", "Status", "Action"])
        self.tbl_deadlines.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_deadlines.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_deadlines.setAlternatingRowColors(True)
        self.tbl_deadlines.setMinimumHeight(210)
        dl_layout.addWidget(self.tbl_deadlines)

        # Missing / Uncertain Info Table
        miss_card = QFrame()
        miss_card.setObjectName("Card")
        miss_layout = QVBoxLayout(miss_card)
        miss_title = QLabel("Notices with Missing or Uncertain Information")
        miss_title.setStyleSheet(f"color: {THEME['blue_dark']}; font-weight: 700; font-size: 14px;")
        miss_layout.addWidget(miss_title)

        self.tbl_missing = QTableWidget(0, 4)
        self.tbl_missing.setHorizontalHeaderLabels(["Notice / File", "Missing / Review Count", "Key Gaps", "Action"])
        self.tbl_missing.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_missing.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_missing.setAlternatingRowColors(True)
        self.tbl_missing.setMinimumHeight(210)
        miss_layout.addWidget(self.tbl_missing)

        tables_row.addWidget(dl_card, 1)
        tables_row.addWidget(miss_card, 1)
        layout.addLayout(tables_row)

        scroll.setWidget(container)
        return scroll

    @staticmethod
    def _make_kpi_card(title: str, obj_name: str, accent_color: str) -> Tuple[QFrame, QLabel, QLabel]:
        card = QFrame()
        card.setObjectName(obj_name)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(4)

        lbl_title = QLabel(title)
        lbl_title.setStyleSheet(f"color: {THEME['text_secondary']}; font-size: 12px; font-weight: 700; background: transparent;")
        lbl_val = QLabel("0")
        lbl_val.setStyleSheet(f"color: {accent_color}; font-size: 24px; font-weight: 800; background: transparent;")
        lbl_sub = QLabel("-")
        lbl_sub.setWordWrap(True)
        lbl_sub.setStyleSheet(f"color: {THEME['text_muted']}; font-size: 11px; background: transparent;")

        cl.addWidget(lbl_title)
        cl.addWidget(lbl_val)
        cl.addWidget(lbl_sub)
        return card, lbl_val, lbl_sub

    # --------------------------------------------------------------------------
    # Page 1: Notice Workspace
    # --------------------------------------------------------------------------
    def _build_workspace_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        # Workspace Notice Header Bar
        top_card = QFrame()
        top_card.setObjectName("Card")
        tc_layout = QHBoxLayout(top_card)
        tc_layout.setContentsMargins(14, 10, 14, 10)
        tc_layout.setSpacing(12)

        self.ws_notice_selector = QComboBox()
        self.ws_notice_selector.setMinimumWidth(260)
        self.ws_notice_selector.currentIndexChanged.connect(self._on_ws_notice_selected)
        tc_layout.addWidget(QLabel("Active Notice:"))
        tc_layout.addWidget(self.ws_notice_selector, 1)

        tc_layout.addWidget(QLabel("Category:"))
        self.ws_cat_combo = QComboBox()
        self.ws_cat_combo.addItems(NOTICE_CATEGORIES)
        self.ws_cat_combo.currentTextChanged.connect(self._on_ws_category_changed)
        tc_layout.addWidget(self.ws_cat_combo)

        tc_layout.addWidget(QLabel("Review Status:"))
        self.ws_status_combo = QComboBox()
        self.ws_status_combo.addItems(REVIEW_STATUSES)
        self.ws_status_combo.currentTextChanged.connect(self._on_ws_status_changed)
        tc_layout.addWidget(self.ws_status_combo)

        btn_export = QPushButton("Export Review Summary")
        btn_export.setObjectName("OutlineBlueBtn")
        btn_export.clicked.connect(self.on_export_notice_summary)
        tc_layout.addWidget(btn_export)

        layout.addWidget(top_card)

        self.ws_banner_lbl = QLabel("No notice loaded yet. Click '+ Open PDF Notice(s)' or 'Load Sample Notice' above.")
        self.ws_banner_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.ws_banner_lbl.setWordWrap(True)
        self.ws_banner_lbl.setStyleSheet(
            f"background: {THEME['bg_soft_blue']}; color: {THEME['blue_dark']}; "
            f"border: 1px solid {THEME['blue_light']}; border-radius: 7px; padding: 8px 12px; font-weight: 600;"
        )
        layout.addWidget(self.ws_banner_lbl)

        # Workspace Tabs
        self.ws_tabs = QTabWidget()
        self.ws_tabs.addTab(self._build_tab_extracted_details(), "1. Extracted Details & Provenance")
        self.ws_tabs.addTab(self._build_tab_pdf_text(), "2. PDF Text & OCR Review")
        self.ws_tabs.addTab(self._build_tab_explain_analyze(), "3. Explain & Analyze Issues")
        self.ws_tabs.addTab(self._build_tab_evidence(), "4. Supporting Evidence")
        self.ws_tabs.addTab(self._build_tab_notes(), "5. Working Notes & Audit Info")

        layout.addWidget(self.ws_tabs, 1)
        return page

    def _build_tab_extracted_details(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(12, 12, 12, 12)
        vl.setSpacing(8)

        hint = QLabel(
            "Every extracted item shows its source page, supporting text, status ('Extracted', 'Needs review', or 'Not found'), "
            "and provenance ('Stated in Notice', 'Software-Extracted', or 'User-Confirmed'). Double-click a row or click Edit/Confirm to review."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {THEME['text_secondary']}; font-size: 12px;")
        vl.addWidget(hint)

        self.tbl_fields = QTableWidget(0, 7)
        self.tbl_fields.setHorizontalHeaderLabels([
            "Field", "Extracted Value", "Status", "Provenance", "Page", "Supporting Excerpt", "Action"
        ])
        hdr = self.tbl_fields.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.tbl_fields.setColumnWidth(1, 220)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_fields.setAlternatingRowColors(True)
        self.tbl_fields.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_fields.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tbl_fields.cellDoubleClicked.connect(self._on_field_double_clicked)
        vl.addWidget(self.tbl_fields, 1)
        return w

    def _build_tab_pdf_text(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(12, 12, 12, 12)
        vl.setSpacing(8)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_panel = QWidget()
        ll = QVBoxLayout(left_panel)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("PDF Pages & OCR Review Flags:"))
        self.tbl_pages = QTableWidget(0, 3)
        self.tbl_pages.setHorizontalHeaderLabels(["Page", "Method", "Review Flag"])
        self.tbl_pages.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_pages.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tbl_pages.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_pages.currentCellChanged.connect(self._on_page_row_changed)
        ll.addWidget(self.tbl_pages, 1)

        right_panel = QWidget()
        rl = QVBoxLayout(right_panel)
        rl.setContentsMargins(0, 0, 0, 0)
        self.lbl_page_status = QLabel("Select a page to inspect extracted text.")
        self.lbl_page_status.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_page_status.setWordWrap(True)
        self.lbl_page_status.setStyleSheet(
            f"background: {THEME['bg_soft_blue']}; color: {THEME['blue_dark']}; padding: 8px; border-radius: 6px; font-weight: 600;"
        )
        rl.addWidget(self.lbl_page_status)

        self.txt_page_content = QPlainTextEdit()
        self.txt_page_content.setReadOnly(True)
        self.txt_page_content.setFont(QFont("Consolas", 10))
        rl.addWidget(self.txt_page_content, 1)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 5)
        vl.addWidget(splitter, 1)
        return w

    def _build_tab_explain_analyze(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        vl = QVBoxLayout(container)
        vl.setContentsMargins(12, 12, 12, 12)
        vl.setSpacing(12)

        # Plain-Language Summary Card
        sum_group = QGroupBox("Plain-Language Summary (Generated Aid — Verify Against Original Notice)")
        sg_l = QVBoxLayout(sum_group)
        self.lbl_plain_summary = QLabel("-")
        self.lbl_plain_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_plain_summary.setWordWrap(True)
        self.lbl_plain_summary.setStyleSheet("padding: 4px; line-height: 1.4;")
        sg_l.addWidget(self.lbl_plain_summary)
        vl.addWidget(sum_group)

        # Separation: Officer Statements vs Taxpayer-Confirmed Facts
        split_row = QHBoxLayout()
        split_row.setSpacing(12)

        # Left: Officer Statements
        off_group = QGroupBox("Officer's Allegations & Statements (Unverified Claims in Notice)")
        off_group.setStyleSheet(f"QGroupBox {{ border: 1.5px solid {THEME['red_light']}; color: {THEME['red_dark']}; }}")
        ol = QVBoxLayout(off_group)
        self.tbl_officer_claims = QTableWidget(0, 2)
        self.tbl_officer_claims.setHorizontalHeaderLabels(["Page", "Officer Statement"])
        self.tbl_officer_claims.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_officer_claims.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_officer_claims.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_officer_claims.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tbl_officer_claims.setMinimumHeight(180)
        ol.addWidget(self.tbl_officer_claims)

        btn_promote_fact = QPushButton("Confirm Selected Claim as Verified Fact ->")
        btn_promote_fact.setObjectName("OutlineBlueBtn")
        btn_promote_fact.clicked.connect(self.on_promote_officer_claim)
        ol.addWidget(btn_promote_fact)

        # Right: Taxpayer-Confirmed Facts
        tax_group = QGroupBox("Taxpayer-Confirmed Facts (Verified by User)")
        tax_group.setStyleSheet(f"QGroupBox {{ border: 1.5px solid {THEME['blue_light']}; color: {THEME['blue_dark']}; }}")
        tl = QVBoxLayout(tax_group)
        self.tbl_taxpayer_facts = QTableWidget(0, 2)
        self.tbl_taxpayer_facts.setHorizontalHeaderLabels(["Confirmed At", "Verified Fact"])
        self.tbl_taxpayer_facts.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_taxpayer_facts.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_taxpayer_facts.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_taxpayer_facts.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tbl_taxpayer_facts.setMinimumHeight(180)
        tl.addWidget(self.tbl_taxpayer_facts)

        fact_btn_row = QHBoxLayout()
        btn_add_fact = QPushButton("+ Add Confirmed Fact")
        btn_add_fact.setObjectName("PrimaryBlueBtn")
        btn_add_fact.clicked.connect(self.on_add_taxpayer_fact)
        btn_del_fact = QPushButton("Remove Selected")
        btn_del_fact.setObjectName("OutlineRedBtn")
        btn_del_fact.clicked.connect(self.on_remove_taxpayer_fact)
        fact_btn_row.addWidget(btn_add_fact)
        fact_btn_row.addWidget(btn_del_fact)
        tl.addLayout(fact_btn_row)

        split_row.addWidget(off_group, 1)
        split_row.addWidget(tax_group, 1)
        vl.addLayout(split_row)

        # Individual Issues Breakdown Container
        issues_hdr = QLabel("Individual Issues Breakdown (With Investigation Questions & Legal Suggestions Marked for Verification)")
        issues_hdr.setStyleSheet(f"color: {THEME['blue_dark']}; font-size: 14px; font-weight: 700; margin-top: 6px;")
        vl.addWidget(issues_hdr)

        self.issues_container = QWidget()
        self.issues_layout = QVBoxLayout(self.issues_container)
        self.issues_layout.setContentsMargins(0, 0, 0, 0)
        self.issues_layout.setSpacing(10)
        vl.addWidget(self.issues_container)
        vl.addStretch()

        scroll.setWidget(container)
        return scroll

    def _build_tab_evidence(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(12, 12, 12, 12)
        vl.setSpacing(10)

        top_row = QHBoxLayout()
        self.lbl_evidence_stats = QLabel("Evidence Checklist Status: -")
        self.lbl_evidence_stats.setStyleSheet(f"color: {THEME['blue_dark']}; font-weight: 700;")
        top_row.addWidget(self.lbl_evidence_stats)
        top_row.addStretch()

        top_row.addWidget(QLabel("Filter by Issue:"))
        self.ev_issue_filter = QComboBox()
        self.ev_issue_filter.currentIndexChanged.connect(self._render_evidence_table)
        top_row.addWidget(self.ev_issue_filter)
        vl.addLayout(top_row)

        self.tbl_evidence = QTableWidget(0, 5)
        self.tbl_evidence.setHorizontalHeaderLabels([
            "Issue", "Suggested Document", "Category", "Why Relevant", "Availability Status"
        ])
        eh = self.tbl_evidence.horizontalHeader()
        eh.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.tbl_evidence.setColumnWidth(0, 210)
        eh.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.tbl_evidence.setColumnWidth(1, 230)
        eh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        eh.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        eh.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_evidence.setAlternatingRowColors(True)
        self.tbl_evidence.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        vl.addWidget(self.tbl_evidence, 1)
        return w

    def _build_tab_notes(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(12, 12, 12, 12)
        vl.setSpacing(10)

        self.lbl_audit_meta = QLabel("-")
        self.lbl_audit_meta.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_audit_meta.setWordWrap(True)
        self.lbl_audit_meta.setStyleSheet(
            f"background: {THEME['bg_soft_blue']}; border: 1px solid {THEME['blue_light']}; "
            f"border-radius: 7px; padding: 10px; color: {THEME['blue_dark']};"
        )
        vl.addWidget(self.lbl_audit_meta)

        vl.addWidget(QLabel("Working Paper / Reviewer Notes (Saved Locally):"))
        self.txt_notes = QPlainTextEdit()
        self.txt_notes.setPlaceholderText("Enter verification notes, reconciliation observations, or follow-up points...")
        vl.addWidget(self.txt_notes, 1)

        btn_save_notes = QPushButton("Save Notes Locally")
        btn_save_notes.setObjectName("PrimaryBlueBtn")
        btn_save_notes.clicked.connect(self.on_save_notes)
        vl.addWidget(btn_save_notes, alignment=Qt.AlignmentFlag.AlignLeft)
        return w

    # --------------------------------------------------------------------------
    # Page 2: All Notices Repository
    # --------------------------------------------------------------------------
    def _build_all_notices_page(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(20, 18, 20, 18)
        vl.setSpacing(12)

        hdr_row = QHBoxLayout()
        title = QLabel("All Saved GST Notices (Local SQLite Repository)")
        title.setStyleSheet(f"color: {THEME['blue_dark']}; font-size: 16px; font-weight: 700;")
        hdr_row.addWidget(title)
        hdr_row.addStretch()

        self.repo_search = QLineEdit()
        self.repo_search.setPlaceholderText("Search by GSTIN, Taxpayer, Notice No, or Filename...")
        self.repo_search.setMinimumWidth(300)
        self.repo_search.textChanged.connect(self._refresh_all_notices_table)
        hdr_row.addWidget(self.repo_search)

        btn_del = QPushButton("Delete Selected Notice")
        btn_del.setObjectName("OutlineRedBtn")
        btn_del.clicked.connect(self.on_delete_selected_notice)
        hdr_row.addWidget(btn_del)
        vl.addLayout(hdr_row)

        self.tbl_all_notices = QTableWidget(0, 9)
        self.tbl_all_notices.setHorizontalHeaderLabels([
            "Notice No.", "Taxpayer", "GSTIN", "FY", "Category", "Review Status", "Due Date", "Total Demand", "Action"
        ])
        self.tbl_all_notices.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_all_notices.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tbl_all_notices.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_all_notices.setAlternatingRowColors(True)
        vl.addWidget(self.tbl_all_notices, 1)
        return w

    # --------------------------------------------------------------------------
    # Page 3: Capstone Overview, Architecture & Safeguards
    # --------------------------------------------------------------------------
    def _build_about_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(22, 18, 22, 22)
        vl.setSpacing(12)

        overview_card = QFrame()
        overview_card.setObjectName("Card")
        ol = QVBoxLayout(overview_card)
        ol.setContentsMargins(18, 16, 18, 16)
        ol.setSpacing(8)

        h1 = QLabel(f"{APP_NAME} — Project Overview & Architecture (Capstone Reference)")
        h1.setStyleSheet(f"color: {THEME['blue_dark']}; font-size: 17px; font-weight: 800;")
        ol.addWidget(h1)

        ocr_lbl = QLabel(f"Local OCR Engine Status: {OCR_MANAGER.get_status_summary()}")
        ocr_lbl.setTextFormat(Qt.TextFormat.PlainText)
        ocr_lbl.setWordWrap(True)
        ocr_lbl.setStyleSheet(
            f"background: {THEME['bg_soft_blue']}; color: {THEME['blue_primary']}; padding: 8px; border-radius: 6px; font-weight: 600;"
        )
        ol.addWidget(ocr_lbl)

        arch_text = (
            "1. PROJECT OVERVIEW\n"
            "PDF Studio Pro is a local-first Python PyQt6 desktop application built to assist taxpayers, students, and "
            "practitioners in reading, organizing, and reviewing GST notices without sending sensitive tax documents "
            "to external cloud servers.\n\n"
            "2. SINGLE-FILE MODULAR ARCHITECTURE\n"
            "• Layer 1 — Dependency Bootstrap: Auto-installs required packages once when run as a .py script; skips installation when frozen as an .exe.\n"
            "• Layer 2 — PDF & OCR Ingestion Engine: Uses PyMuPDF (fitz) for fast digital extraction and page rendering, flagging low-text or scanned pages and invoking local OCR (Tesseract / RapidOCR / Windows OCR fallback).\n"
            "• Layer 3 — Rule-Based Notice Extractor: Extracts GSTIN, Taxpayer Name, Notice No., Dates, FY, Sections/Rules, Amounts, Allegations, and Requested Documents with source page numbers and supporting text snippets.\n"
            "• Layer 4 — Categorizer, Issue Analyzer & Evidence Advisor: Classifies notices, separates unverified Officer Statements from User-Confirmed Facts, decomposes notices into discrete issues, and builds an interactive supporting evidence checklist.\n"
            "• Layer 5 — Local SQLite Persistence: Stores all notices, provenance edits, confirmed facts, and checklist statuses in ~/.pdf_studio_pro/pdf_studio_pro.db.\n"
            "• Layer 6 — PyQt6 White/Blue/Red Dashboard & Workspace: Native QPainter charts, multi-criteria filtering, deadline tracking, and missing-field alerts.\n\n"
            "3. RELIABILITY & USER PROTECTION SAFEGUARDS\n"
            "• Strict Provenance Tracking: Distinguishes Stated in Notice, Software-Extracted, User-Confirmed, and Generated Suggestions.\n"
            "• Zero Fabrication Policy: Missing values are marked 'Not found'; OCR or ambiguous matches are marked 'Needs review'.\n"
            "• Untrusted Input Handling: Extracted PDF content is rendered strictly as plain/escaped text and never executed.\n"
            "• No Automated Submissions: Does not connect to or submit filings/replies to GSTN or any tax authority."
        )
        body_lbl = QLabel(arch_text)
        body_lbl.setTextFormat(Qt.TextFormat.PlainText)
        body_lbl.setWordWrap(True)
        body_lbl.setStyleSheet(f"color: {THEME['text_primary']}; line-height: 1.45;")
        ol.addWidget(body_lbl)

        vl.addWidget(overview_card)
        vl.addStretch()
        scroll.setWidget(w)
        return scroll

    # --------------------------------------------------------------------------
    # Actions: Import PDFs, Sample Mock Notice, Sample PDF Export
    # --------------------------------------------------------------------------
    def on_open_pdfs(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select GST Notice PDF File(s)",
            os.path.expanduser("~"),
            "PDF Files (*.pdf)",
        )
        if not files:
            return

        self.progress_bar.setVisible(True)
        imported_id = None

        try:
            for file_path in files:
                try:
                    def _ask_pwd(fname: str) -> Optional[str]:
                        pwd, ok = QInputDialog.getText(
                            self,
                            "Password-Protected PDF",
                            f"'{fname}' is password-protected.\nEnter PDF password:",
                            QLineEdit.EchoMode.Password,
                        )
                        return pwd if ok else None

                    def _prog(cur: int, tot: int) -> None:
                        self.progress_bar.setMaximum(tot)
                        self.progress_bar.setValue(cur)
                        QApplication.processEvents()

                    pages, pdf_status = read_pdf_notice(
                        file_path,
                        password_callback=_ask_pwd,
                        progress_callback=_prog,
                    )
                    file_hash = compute_file_sha256(file_path)
                    rec = build_notice_record(
                        filename=os.path.basename(file_path),
                        file_path=file_path,
                        file_hash=file_hash,
                        pages=pages,
                        pdf_status=pdf_status,
                    )
                    self.db.save_notice(rec)
                    imported_id = rec["id"]
                except Exception as exc:
                    QMessageBox.warning(
                        self,
                        f"{APP_NAME} — PDF Read Error",
                        f"Could not read '{os.path.basename(file_path)}':\n\n{exc}",
                    )
        finally:
            self.progress_bar.setVisible(False)

        if imported_id:
            self._reload_data(select_id=imported_id)
            self.switch_page(1)

    def on_load_sample_mock(self) -> None:
        pages = [
            PageData(
                page_number=idx + 1,
                text=txt.strip(),
                extraction_method="Sample Mock Notice",
                needs_review=False,
                review_reason="",
            )
            for idx, txt in enumerate(SAMPLE_MOCK_NOTICE_PAGES)
        ]
        rec = build_notice_record(
            filename="SAMPLE_DRC01_Apex_Precision.pdf (Built-in Mock)",
            file_path="[Built-in Capstone Sample]",
            file_hash="sample-mock-drc01",
            pages=pages,
            pdf_status="Built-in Mock Notice (2 digital pages)",
        )
        self.db.save_notice(rec)
        self._reload_data(select_id=rec["id"])
        self.switch_page(1)
        QMessageBox.information(
            self,
            APP_NAME,
            "Sample mock GST notice (Form GST DRC-01) loaded into the workspace for demonstration.",
        )

    def on_save_sample_pdf(self) -> None:
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Sample Mock GST Notice PDF",
            os.path.join(os.path.expanduser("~"), "Sample_GST_Notice_DRC01.pdf"),
            "PDF Files (*.pdf)",
        )
        if not out_path:
            return
        try:
            create_sample_mock_pdf(out_path)
            QMessageBox.information(
                self,
                APP_NAME,
                f"Sample 2-page GST notice PDF created successfully at:\n{out_path}\n\n"
                "You can now test opening it with '+ Open PDF Notice(s)'.",
            )
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, f"Failed to create sample PDF:\n{exc}")

    # --------------------------------------------------------------------------
    # Data Refresh & Dashboard Filtering
    # --------------------------------------------------------------------------
    def _reload_data(self, select_id: Optional[str] = None) -> None:
        self.notices = self.db.list_notices()

        # Refresh FY filter options
        prev_fy = self.f_fy.currentText() if self.f_fy.count() else "All Financial Years"
        fys = sorted(
            {
                n["fields"]["financial_year"].value
                for n in self.notices
                if n["fields"]["financial_year"].value != "Not found"
            }
        )
        self.f_fy.blockSignals(True)
        self.f_fy.clear()
        self.f_fy.addItem("All Financial Years")
        self.f_fy.addItems(fys)
        idx_fy = self.f_fy.findText(prev_fy)
        if idx_fy >= 0:
            self.f_fy.setCurrentIndex(idx_fy)
        self.f_fy.blockSignals(False)

        # Refresh Workspace Notice Selector
        self.ws_notice_selector.blockSignals(True)
        self.ws_notice_selector.clear()
        for n in self.notices:
            nno = n["fields"]["notice_number"].value
            label = f"{nno if nno != 'Not found' else n['filename']} — {n['category']}"
            self.ws_notice_selector.addItem(label, n["id"])
        self.ws_notice_selector.blockSignals(False)

        target_id = select_id or self.current_notice_id
        if target_id and any(n["id"] == target_id for n in self.notices):
            self.current_notice_id = target_id
        elif self.notices:
            self.current_notice_id = self.notices[0]["id"]
        else:
            self.current_notice_id = None

        if self.current_notice_id:
            idx = self.ws_notice_selector.findData(self.current_notice_id)
            if idx >= 0:
                self.ws_notice_selector.blockSignals(True)
                self.ws_notice_selector.setCurrentIndex(idx)
                self.ws_notice_selector.blockSignals(False)

        self._refresh_dashboard()
        self._refresh_all_notices_table()
        self._render_current_notice()

    def _on_due_filter_changed(self) -> None:
        is_custom = self.f_due_mode.currentText() == "Custom Range"
        self.f_due_from.setVisible(is_custom)
        self.f_due_to.setVisible(is_custom)
        self._refresh_dashboard()

    def _reset_dashboard_filters(self) -> None:
        self.f_fy.setCurrentIndex(0)
        self.f_cat.setCurrentIndex(0)
        self.f_status.setCurrentIndex(0)
        self.f_due_mode.setCurrentIndex(0)
        self._refresh_dashboard()

    def _get_filtered_notices(self) -> List[Dict[str, Any]]:
        fy_sel = self.f_fy.currentText()
        cat_sel = self.f_cat.currentText()
        st_sel = self.f_status.currentText()
        due_sel = self.f_due_mode.currentText()
        today = datetime.date.today()

        out: List[Dict[str, Any]] = []
        for n in self.notices:
            if fy_sel != "All Financial Years" and n["fields"]["financial_year"].value != fy_sel:
                continue
            if cat_sel != "All Categories" and n["category"] != cat_sel:
                continue
            if st_sel != "All Statuses" and n["review_status"] != st_sel:
                continue

            if due_sel != "All Due Dates":
                due_norm = normalize_date_str(n["fields"]["response_due_date"].value)
                if not due_norm:
                    continue
                due_dt = datetime.date.fromisoformat(due_norm)
                delta = (due_dt - today).days
                if due_sel == "Overdue" and delta >= 0:
                    continue
                if due_sel == "Due Next 7 Days" and not (0 <= delta <= 7):
                    continue
                if due_sel == "Due Next 30 Days" and not (0 <= delta <= 30):
                    continue
                if due_sel == "Custom Range":
                    qd1 = self.f_due_from.date()
                    qd2 = self.f_due_to.date()
                    d1 = datetime.date(qd1.year(), qd1.month(), qd1.day())
                    d2 = datetime.date(qd2.year(), qd2.month(), qd2.day())
                    if not (d1 <= due_dt <= d2):
                        continue
            out.append(n)
        return out

    def _refresh_dashboard(self) -> None:
        filtered = self._get_filtered_notices()
        today = datetime.date.today()

        # KPI 1: Total Notices
        self.kpi_total_notices.setText(str(len(filtered)))
        reviewed_cnt = sum(1 for n in filtered if n["review_status"] == "Reviewed")
        self.kpi_total_sub.setText(f"{reviewed_cnt} reviewed • {len(filtered) - reviewed_cnt} open")

        # KPI 2: Amounts
        tax_sum = sum(n["fields"]["tax_amount"].numeric_value or 0.0 for n in filtered)
        int_sum = sum(n["fields"]["interest_amount"].numeric_value or 0.0 for n in filtered)
        pen_sum = sum(n["fields"]["penalty_amount"].numeric_value or 0.0 for n in filtered)
        late_sum = sum(n["fields"]["late_fee_amount"].numeric_value or 0.0 for n in filtered)
        total_sum = sum(n["fields"]["total_amount"].numeric_value or 0.0 for n in filtered)
        if total_sum == 0.0:
            total_sum = tax_sum + int_sum + pen_sum + late_sum

        self.kpi_total_amount.setText(format_inr(total_sum) if filtered else "Rs. 0.00")
        self.kpi_amount_sub.setText(
            f"Tax: {format_inr(tax_sum)} | Int: {format_inr(int_sum)} | Pen: {format_inr(pen_sum)}"
        )

        # KPI 3: Deadlines
        overdue_cnt = 0
        upcoming_cnt = 0
        deadline_rows: List[Tuple[int, Dict[str, Any], str, str]] = []
        for n in filtered:
            due_raw = n["fields"]["response_due_date"].value
            due_norm = normalize_date_str(due_raw)
            if due_norm:
                due_dt = datetime.date.fromisoformat(due_norm)
                delta = (due_dt - today).days
                if delta < 0:
                    overdue_cnt += 1
                    deadline_rows.append((delta, n, due_norm, f"Overdue by {abs(delta)} day(s)"))
                elif delta <= 30:
                    upcoming_cnt += 1
                    deadline_rows.append((delta, n, due_norm, f"Due in {delta} day(s)"))
                else:
                    deadline_rows.append((delta, n, due_norm, f"In {delta} day(s)"))

        deadline_rows.sort(key=lambda x: x[0])
        self.kpi_deadlines.setText(f"{overdue_cnt} / {upcoming_cnt}")
        self.kpi_deadlines_sub.setText(f"{overdue_cnt} overdue • {upcoming_cnt} due within 30 days")

        # KPI 4: Missing / Uncertain Info
        missing_rows: List[Tuple[Dict[str, Any], int, str]] = []
        for n in filtered:
            gaps = [
                f.label
                for f in n["fields"].values()
                if f.status in ("Not found", "Needs review")
            ]
            flagged_pages = sum(1 for p in n["pages"] if p.needs_review)
            if gaps or flagged_pages:
                gap_summary = ", ".join(gaps[:3]) + (f" (+{len(gaps) - 3} more)" if len(gaps) > 3 else "")
                if flagged_pages:
                    gap_summary = f"{flagged_pages} flagged page(s); " + gap_summary
                missing_rows.append((n, len(gaps) + flagged_pages, gap_summary.strip("; ")))

        self.kpi_uncertain.setText(str(len(missing_rows)))
        self.kpi_uncertain_sub.setText("Notices with 'Not found' or 'Needs review' items")

        # Charts
        cat_counts: Dict[str, int] = {}
        fy_counts: Dict[str, int] = {}
        st_counts: Dict[str, int] = {s: 0 for s in REVIEW_STATUSES}
        for n in filtered:
            cat_counts[n["category"]] = cat_counts.get(n["category"], 0) + 1
            fy = n["fields"]["financial_year"].value
            fy_key = fy if fy != "Not found" else "Unknown"
            fy_counts[fy_key] = fy_counts.get(fy_key, 0) + 1
            st_counts[n["review_status"]] = st_counts.get(n["review_status"], 0) + 1

        palette = [THEME["blue_primary"], THEME["red_primary"], THEME["blue_dark"], THEME["blue_mid"], THEME["red_dark"]]
        self.chart_category.set_data(
            [(k, float(v), palette[i % len(palette)]) for i, (k, v) in enumerate(sorted(cat_counts.items(), key=lambda x: -x[1])[:6])]
        )
        self.chart_fy.set_data(
            [(k, float(v), THEME["blue_primary"] if k != "Unknown" else THEME["red_primary"]) for k, v in sorted(fy_counts.items())]
        )
        status_colors = {
            "Pending Review": THEME["blue_mid"],
            "In Review": THEME["blue_primary"],
            "Reviewed": THEME["blue_dark"],
            "Needs Attention": THEME["red_primary"],
        }
        self.chart_status.set_data(
            [(s, float(st_counts.get(s, 0)), status_colors.get(s, THEME["blue_primary"])) for s in REVIEW_STATUSES]
        )
        self.chart_amounts.set_data(
            [
                ("Tax", tax_sum, THEME["blue_dark"]),
                ("Interest", int_sum, THEME["blue_primary"]),
                ("Penalty", pen_sum, THEME["red_primary"]),
                ("Late Fee", late_sum, THEME["red_dark"]),
            ]
        )

        # Deadlines Table
        self.tbl_deadlines.setRowCount(0)
        for delta, n, due_norm, msg in deadline_rows:
            r = self.tbl_deadlines.rowCount()
            self.tbl_deadlines.insertRow(r)
            nno = n["fields"]["notice_number"].value
            taxp = n["fields"]["taxpayer_name"].value
            self.tbl_deadlines.setItem(r, 0, QTableWidgetItem(nno if nno != "Not found" else n["filename"]))
            self.tbl_deadlines.setItem(r, 1, QTableWidgetItem(taxp))
            self.tbl_deadlines.setItem(r, 2, QTableWidgetItem(due_norm))
            st_item = QTableWidgetItem(msg)
            if delta < 0:
                st_item.setForeground(QBrush(QColor(THEME["red_primary"])))
            elif delta <= 7:
                st_item.setForeground(QBrush(QColor(THEME["red_dark"])))
            else:
                st_item.setForeground(QBrush(QColor(THEME["blue_primary"])))
            self.tbl_deadlines.setItem(r, 3, st_item)

            btn_open = QPushButton("Open")
            btn_open.setObjectName("OutlineBlueBtn")
            btn_open.clicked.connect(lambda _, nid=n["id"]: self._open_notice_in_workspace(nid))
            self.tbl_deadlines.setCellWidget(r, 4, btn_open)

        # Missing / Uncertain Table
        self.tbl_missing.setRowCount(0)
        for n, cnt, gaps_txt in missing_rows:
            r = self.tbl_missing.rowCount()
            self.tbl_missing.insertRow(r)
            nno = n["fields"]["notice_number"].value
            self.tbl_missing.setItem(r, 0, QTableWidgetItem(nno if nno != "Not found" else n["filename"]))
            cnt_item = QTableWidgetItem(str(cnt))
            cnt_item.setForeground(QBrush(QColor(THEME["red_primary"])))
            self.tbl_missing.setItem(r, 1, cnt_item)
            self.tbl_missing.setItem(r, 2, QTableWidgetItem(gaps_txt))

            btn_open = QPushButton("Review")
            btn_open.setObjectName("OutlineRedBtn")
            btn_open.clicked.connect(lambda _, nid=n["id"]: self._open_notice_in_workspace(nid))
            self.tbl_missing.setCellWidget(r, 3, btn_open)

    def _open_notice_in_workspace(self, notice_id: str) -> None:
        self.current_notice_id = notice_id
        idx = self.ws_notice_selector.findData(notice_id)
        if idx >= 0:
            self.ws_notice_selector.blockSignals(True)
            self.ws_notice_selector.setCurrentIndex(idx)
            self.ws_notice_selector.blockSignals(False)
        self._render_current_notice()
        self.switch_page(1)

    # --------------------------------------------------------------------------
    # All Notices Repository Table
    # --------------------------------------------------------------------------
    def _refresh_all_notices_table(self) -> None:
        q = self.repo_search.text().strip().lower() if hasattr(self, "repo_search") else ""
        self.tbl_all_notices.setRowCount(0)

        for n in self.notices:
            nno = n["fields"]["notice_number"].value
            taxp = n["fields"]["taxpayer_name"].value
            gstin = n["fields"]["gstin"].value
            fy = n["fields"]["financial_year"].value
            due = n["fields"]["response_due_date"].value
            tot = n["fields"]["total_amount"].value

            blob = " ".join([n["filename"], nno, taxp, gstin, n["category"], fy]).lower()
            if q and q not in blob:
                continue

            r = self.tbl_all_notices.rowCount()
            self.tbl_all_notices.insertRow(r)
            it0 = QTableWidgetItem(nno if nno != "Not found" else n["filename"])
            it0.setData(Qt.ItemDataRole.UserRole, n["id"])
            self.tbl_all_notices.setItem(r, 0, it0)
            self.tbl_all_notices.setItem(r, 1, QTableWidgetItem(taxp))
            self.tbl_all_notices.setItem(r, 2, QTableWidgetItem(gstin))
            self.tbl_all_notices.setItem(r, 3, QTableWidgetItem(fy))
            self.tbl_all_notices.setItem(r, 4, QTableWidgetItem(n["category"]))
            st_item = QTableWidgetItem(n["review_status"])
            if n["review_status"] == "Needs Attention":
                st_item.setForeground(QBrush(QColor(THEME["red_primary"])))
            else:
                st_item.setForeground(QBrush(QColor(THEME["blue_primary"])))
            self.tbl_all_notices.setItem(r, 5, st_item)
            self.tbl_all_notices.setItem(r, 6, QTableWidgetItem(due))
            self.tbl_all_notices.setItem(r, 7, QTableWidgetItem(tot))

            btn_open = QPushButton("Open")
            btn_open.setObjectName("PrimaryBlueBtn")
            btn_open.clicked.connect(lambda _, nid=n["id"]: self._open_notice_in_workspace(nid))
            self.tbl_all_notices.setCellWidget(r, 8, btn_open)

    def on_delete_selected_notice(self) -> None:
        row = self.tbl_all_notices.currentRow()
        if row < 0:
            QMessageBox.information(self, APP_NAME, "Select a notice row to delete.")
            return
        item = self.tbl_all_notices.item(row, 0)
        if not item:
            return
        nid = item.data(Qt.ItemDataRole.UserRole)
        confirm = QMessageBox.question(
            self,
            "Delete Notice",
            "Remove this notice and its local review notes from PDF Studio Pro?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.db.delete_notice(nid)
            if self.current_notice_id == nid:
                self.current_notice_id = None
            self._reload_data()

    # --------------------------------------------------------------------------
    # Workspace Rendering & Editing
    # --------------------------------------------------------------------------
    def _get_current_notice(self) -> Optional[Dict[str, Any]]:
        if not self.current_notice_id:
            return None
        for n in self.notices:
            if n["id"] == self.current_notice_id:
                return n
        return None

    def _on_ws_notice_selected(self) -> None:
        nid = self.ws_notice_selector.currentData()
        if nid:
            self.current_notice_id = nid
            self._render_current_notice()

    def _on_ws_category_changed(self, new_cat: str) -> None:
        n = self._get_current_notice()
        if not n or n["category"] == new_cat:
            return
        n["category"] = new_cat
        self.db.save_notice(n)
        self._refresh_dashboard()
        self._refresh_all_notices_table()

    def _on_ws_status_changed(self, new_status: str) -> None:
        n = self._get_current_notice()
        if not n or n["review_status"] == new_status:
            return
        n["review_status"] = new_status
        self.db.save_notice(n)
        self._refresh_dashboard()
        self._refresh_all_notices_table()

    def _render_current_notice(self) -> None:
        n = self._get_current_notice()
        if not n:
            self.ws_banner_lbl.setText("No notice loaded yet. Click '+ Open PDF Notice(s)' or 'Load Sample Notice' above.")
            self.tbl_fields.setRowCount(0)
            self.tbl_pages.setRowCount(0)
            self.txt_page_content.clear()
            self.lbl_plain_summary.setText("-")
            self.tbl_officer_claims.setRowCount(0)
            self.tbl_taxpayer_facts.setRowCount(0)
            self.tbl_evidence.setRowCount(0)
            self.txt_notes.clear()
            return

        self.ws_cat_combo.blockSignals(True)
        self.ws_cat_combo.setCurrentText(n["category"])
        self.ws_cat_combo.blockSignals(False)

        self.ws_status_combo.blockSignals(True)
        self.ws_status_combo.setCurrentText(n["review_status"])
        self.ws_status_combo.blockSignals(False)

        flagged_cnt = sum(1 for p in n["pages"] if p.needs_review)
        self.ws_banner_lbl.setText(
            f"File: {n['filename']}  |  {n['pdf_status']}  |  Flagged Pages: {flagged_cnt}  |  Uploaded: {n['uploaded_at']}"
        )

        # Tab 1: Extracted Fields
        self.tbl_fields.setRowCount(0)
        for key, _label in FIELD_DEFINITIONS:
            f = n["fields"][key]
            r = self.tbl_fields.rowCount()
            self.tbl_fields.insertRow(r)

            k_item = QTableWidgetItem(f.label)
            k_item.setData(Qt.ItemDataRole.UserRole, key)
            self.tbl_fields.setItem(r, 0, k_item)
            self.tbl_fields.setItem(r, 1, QTableWidgetItem(f.value))

            st_item = QTableWidgetItem(f.status)
            if f.status == "Not found":
                st_item.setForeground(QBrush(QColor(THEME["red_primary"])))
            elif f.status == "Needs review":
                st_item.setForeground(QBrush(QColor(THEME["red_dark"])))
            else:
                st_item.setForeground(QBrush(QColor(THEME["blue_primary"])))
            self.tbl_fields.setItem(r, 2, st_item)

            prov_item = QTableWidgetItem(f.provenance)
            if f.provenance == "User-Confirmed":
                prov_item.setForeground(QBrush(QColor(THEME["blue_dark"])))
            self.tbl_fields.setItem(r, 3, prov_item)

            pg_txt = f"Page {f.source_page}" if f.source_page else "-"
            self.tbl_fields.setItem(r, 4, QTableWidgetItem(pg_txt))
            self.tbl_fields.setItem(r, 5, QTableWidgetItem(f.supporting_text or "-"))

            btn_edit = QPushButton("Edit / Confirm")
            btn_edit.setObjectName("OutlineBlueBtn")
            btn_edit.clicked.connect(lambda _, fk=key: self._edit_field(fk))
            self.tbl_fields.setCellWidget(r, 6, btn_edit)

        # Tab 2: PDF Pages & Text
        self.tbl_pages.setRowCount(0)
        for p in n["pages"]:
            r = self.tbl_pages.rowCount()
            self.tbl_pages.insertRow(r)
            self.tbl_pages.setItem(r, 0, QTableWidgetItem(f"Page {p.page_number}"))
            self.tbl_pages.setItem(r, 1, QTableWidgetItem(p.extraction_method))
            flag_item = QTableWidgetItem("Needs Review" if p.needs_review else "Clean")
            flag_item.setForeground(
                QBrush(QColor(THEME["red_primary"] if p.needs_review else THEME["blue_primary"]))
            )
            self.tbl_pages.setItem(r, 2, flag_item)

        if n["pages"]:
            self.tbl_pages.selectRow(0)
            self._show_page_text(0)

        # Tab 3: Explain & Analyze
        self.lbl_plain_summary.setText(n["plain_summary"])
        self._render_claims_and_facts(n)
        self._render_issues_cards(n)

        # Tab 4: Supporting Evidence
        self.ev_issue_filter.blockSignals(True)
        self.ev_issue_filter.clear()
        self.ev_issue_filter.addItem("All Issues", "ALL")
        for iss in n["issues"]:
            self.ev_issue_filter.addItem(f"{iss.issue_id}: {iss.title}", iss.issue_id)
        self.ev_issue_filter.blockSignals(False)
        self._render_evidence_table()

        # Tab 5: Notes & Metadata
        self.lbl_audit_meta.setText(
            f"Record ID: {n['id']}\n"
            f"Source Path: {n['file_path']}\n"
            f"SHA-256 Hash: {n['file_hash']}\n"
            f"PDF Read Status: {n['pdf_status']}\n"
            f"OCR Environment: {OCR_MANAGER.get_status_summary()}"
        )
        self.txt_notes.setPlainText(n.get("notes", ""))

    def _on_field_double_clicked(self, row: int, _col: int) -> None:
        item = self.tbl_fields.item(row, 0)
        if item:
            self._edit_field(item.data(Qt.ItemDataRole.UserRole))

    def _edit_field(self, field_key: str) -> None:
        n = self._get_current_notice()
        if not n or field_key not in n["fields"]:
            return
        dlg = EditFieldDialog(n["fields"][field_key], len(n["pages"]), self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            n["fields"][field_key] = dlg.apply_to_field()
            self.db.save_notice(n)
            self._reload_data(select_id=n["id"])

    def _on_page_row_changed(self, row: int, _col: int, _prev_r: int, _prev_c: int) -> None:
        if row >= 0:
            self._show_page_text(row)

    def _show_page_text(self, row: int) -> None:
        n = self._get_current_notice()
        if not n or row < 0 or row >= len(n["pages"]):
            return
        p = n["pages"][row]
        if p.needs_review:
            self.lbl_page_status.setText(
                f"Page {p.page_number} | Method: {p.extraction_method} | NEEDS REVIEW: {p.review_reason}"
            )
            self.lbl_page_status.setStyleSheet(
                f"background: {THEME['bg_soft_red']}; color: {THEME['red_dark']}; padding: 8px; border-radius: 6px; font-weight: 700;"
            )
        else:
            self.lbl_page_status.setText(f"Page {p.page_number} | Method: {p.extraction_method} | Extracted cleanly")
            self.lbl_page_status.setStyleSheet(
                f"background: {THEME['bg_soft_blue']}; color: {THEME['blue_dark']}; padding: 8px; border-radius: 6px; font-weight: 600;"
            )
        self.txt_page_content.setPlainText(p.text)

    def _render_claims_and_facts(self, n: Dict[str, Any]) -> None:
        self.tbl_officer_claims.setRowCount(0)
        for st in n["officer_statements"]:
            r = self.tbl_officer_claims.rowCount()
            self.tbl_officer_claims.insertRow(r)
            pg_it = QTableWidgetItem(f"P.{st.get('page', '?')}")
            pg_it.setData(Qt.ItemDataRole.UserRole, st)
            self.tbl_officer_claims.setItem(r, 0, pg_it)
            self.tbl_officer_claims.setItem(r, 1, QTableWidgetItem(st.get("statement", "")))

        self.tbl_taxpayer_facts.setRowCount(0)
        for fct in n["taxpayer_facts"]:
            r = self.tbl_taxpayer_facts.rowCount()
            self.tbl_taxpayer_facts.insertRow(r)
            dt_it = QTableWidgetItem(fct.get("confirmed_at", ""))
            dt_it.setData(Qt.ItemDataRole.UserRole, fct.get("id"))
            self.tbl_taxpayer_facts.setItem(r, 0, dt_it)
            self.tbl_taxpayer_facts.setItem(r, 1, QTableWidgetItem(fct.get("fact", "")))

    def on_promote_officer_claim(self) -> None:
        n = self._get_current_notice()
        row = self.tbl_officer_claims.currentRow()
        if not n or row < 0:
            QMessageBox.information(self, APP_NAME, "Select an officer statement on the left first.")
            return
        st = self.tbl_officer_claims.item(row, 0).data(Qt.ItemDataRole.UserRole)
        text, ok = QInputDialog.getText(
            self,
            "Confirm Verified Fact",
            "Verify/edit the fact confirmed by the taxpayer:",
            text=f"[Confirmed re: P.{st.get('page', '?')}] {st.get('statement', '')}",
        )
        if ok and text.strip():
            n["taxpayer_facts"].append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "confirmed_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "fact": text.strip(),
                }
            )
            self.db.save_notice(n)
            self._render_claims_and_facts(n)

    def on_add_taxpayer_fact(self) -> None:
        n = self._get_current_notice()
        if not n:
            return
        text, ok = QInputDialog.getText(
            self,
            "Add Taxpayer-Confirmed Fact",
            "Enter a verified fact confirmed from taxpayer records:",
        )
        if ok and text.strip():
            n["taxpayer_facts"].append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "confirmed_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "fact": text.strip(),
                }
            )
            self.db.save_notice(n)
            self._render_claims_and_facts(n)

    def on_remove_taxpayer_fact(self) -> None:
        n = self._get_current_notice()
        row = self.tbl_taxpayer_facts.currentRow()
        if not n or row < 0:
            return
        fid = self.tbl_taxpayer_facts.item(row, 0).data(Qt.ItemDataRole.UserRole)
        n["taxpayer_facts"] = [f for f in n["taxpayer_facts"] if f.get("id") != fid]
        self.db.save_notice(n)
        self._render_claims_and_facts(n)

    def _render_issues_cards(self, n: Dict[str, Any]) -> None:
        while self.issues_layout.count():
            child = self.issues_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        for iss in n["issues"]:
            card = QFrame()
            card.setObjectName("Card")
            card.setStyleSheet(
                f"QFrame#Card {{ background: #FFFFFF; border: 1px solid {THEME['border_light']}; "
                f"border-left: 5px solid {THEME['blue_primary']}; border-radius: 9px; }}"
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(6)

            title = QLabel(f"{iss.issue_id} — {iss.title}")
            title.setTextFormat(Qt.TextFormat.PlainText)
            title.setWordWrap(True)
            title.setStyleSheet(f"color: {THEME['blue_dark']}; font-size: 14px; font-weight: 700; background: transparent;")
            cl.addWidget(title)

            meta = QLabel(
                f"Period: {iss.relevant_period}   |   Amount: {iss.amount_text}   |   Source Page: {iss.source_page or 'Not specified'}"
            )
            meta.setTextFormat(Qt.TextFormat.PlainText)
            meta.setWordWrap(True)
            meta.setStyleSheet(
                f"background: {THEME['bg_soft_blue']}; color: {THEME['blue_primary']}; "
                f"padding: 5px 8px; border-radius: 5px; font-weight: 600; font-size: 12px;"
            )
            cl.addWidget(meta)

            alleg = QLabel(f"Allegation (Plain Language): {iss.allegation}")
            alleg.setTextFormat(Qt.TextFormat.PlainText)
            alleg.setWordWrap(True)
            cl.addWidget(alleg)

            exc = QLabel(f"Supporting Notice Excerpt: {iss.supporting_excerpt}")
            exc.setTextFormat(Qt.TextFormat.PlainText)
            exc.setWordWrap(True)
            exc.setStyleSheet(f"color: {THEME['text_secondary']}; font-size: 12px; font-style: italic;")
            cl.addWidget(exc)

            q_txt = "Questions to Investigate:\n" + "\n".join(f"  • {q}" for q in iss.investigation_questions)
            q_lbl = QLabel(q_txt)
            q_lbl.setTextFormat(Qt.TextFormat.PlainText)
            q_lbl.setWordWrap(True)
            cl.addWidget(q_lbl)

            prov_txt = (
                "Suggested Potentially Relevant Provisions (MARKED FOR VERIFICATION — NOT LEGAL ADVICE):\n"
                + "\n".join(f"  • {p}" for p in iss.suggested_provisions)
            )
            prov_lbl = QLabel(prov_txt)
            prov_lbl.setTextFormat(Qt.TextFormat.PlainText)
            prov_lbl.setWordWrap(True)
            prov_lbl.setStyleSheet(
                f"background: {THEME['bg_soft_red']}; color: {THEME['red_dark']}; "
                f"padding: 7px 10px; border-radius: 6px; font-size: 12px; font-weight: 600;"
            )
            cl.addWidget(prov_lbl)

            self.issues_layout.addWidget(card)

    def _render_evidence_table(self) -> None:
        n = self._get_current_notice()
        self.tbl_evidence.setRowCount(0)
        if not n:
            self.lbl_evidence_stats.setText("Evidence Checklist Status: -")
            return

        selected_issue = self.ev_issue_filter.currentData() or "ALL"
        counts = {s: 0 for s in EVIDENCE_STATUSES}
        for ev in n["evidence"]:
            counts[ev.status] = counts.get(ev.status, 0) + 1
            if selected_issue != "ALL" and ev.issue_id != selected_issue:
                continue

            r = self.tbl_evidence.rowCount()
            self.tbl_evidence.insertRow(r)
            self.tbl_evidence.setItem(r, 0, QTableWidgetItem(f"{ev.issue_id}: {ev.issue_title}"))
            self.tbl_evidence.setItem(r, 1, QTableWidgetItem(ev.document_name))
            self.tbl_evidence.setItem(r, 2, QTableWidgetItem(ev.document_category))
            self.tbl_evidence.setItem(r, 3, QTableWidgetItem(ev.relevance_reason))

            cmb = QComboBox()
            cmb.addItems(EVIDENCE_STATUSES)
            cmb.setCurrentText(ev.status)
            cmb.currentTextChanged.connect(lambda val, eid=ev.item_id: self._on_evidence_status_changed(eid, val))
            self.tbl_evidence.setCellWidget(r, 4, cmb)

        self.lbl_evidence_stats.setText(
            f"Available: {counts['Available']}  |  Unavailable: {counts['Unavailable']}  |  "
            f"Not Applicable: {counts['Not Applicable']}  |  Not Checked: {counts['Not Checked']}"
        )

    def _on_evidence_status_changed(self, item_id: str, new_status: str) -> None:
        n = self._get_current_notice()
        if not n:
            return
        for ev in n["evidence"]:
            if ev.item_id == item_id:
                ev.status = new_status
                break
        self.db.save_notice(n)
        counts = {s: 0 for s in EVIDENCE_STATUSES}
        for ev in n["evidence"]:
            counts[ev.status] = counts.get(ev.status, 0) + 1
        self.lbl_evidence_stats.setText(
            f"Available: {counts['Available']}  |  Unavailable: {counts['Unavailable']}  |  "
            f"Not Applicable: {counts['Not Applicable']}  |  Not Checked: {counts['Not Checked']}"
        )

    def on_save_notes(self) -> None:
        n = self._get_current_notice()
        if not n:
            return
        n["notes"] = self.txt_notes.toPlainText()
        self.db.save_notice(n)
        QMessageBox.information(self, APP_NAME, "Working notes saved locally.")

    def on_export_notice_summary(self) -> None:
        n = self._get_current_notice()
        if not n:
            QMessageBox.information(self, APP_NAME, "No notice selected to export.")
            return
        default_name = f"Review_Summary_{n['id']}.txt"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Local Review Summary",
            os.path.join(os.path.expanduser("~"), default_name),
            "Text Report (*.txt)",
        )
        if not out_path:
            return

        lines = [
            f"{APP_NAME} - LOCAL WORKING PAPER REVIEW SUMMARY",
            "=" * 70,
            DISCLAIMER_TEXT,
            "=" * 70,
            f"File: {n['filename']}",
            f"Category: {n['category']} | Review Status: {n['review_status']}",
            f"PDF Read Status: {n['pdf_status']}",
            "",
            "1. EXTRACTED NOTICE DETAILS",
            "-" * 40,
        ]
        for key, _ in FIELD_DEFINITIONS:
            f = n["fields"][key]
            pg = f"Page {f.source_page}" if f.source_page else "N/A"
            lines.append(f"- {f.label}: {f.value} [{f.status} | {f.provenance} | {pg}]")
            if f.supporting_text:
                lines.append(f"  Excerpt: {f.supporting_text}")

        lines.extend(["", "2. PLAIN-LANGUAGE SUMMARY (GENERATED)", "-" * 40, n["plain_summary"], ""])
        lines.extend(["3. OFFICER CLAIMS VS TAXPAYER-CONFIRMED FACTS", "-" * 40, "Officer Statements (Unverified):"])
        for st in n["officer_statements"]:
            lines.append(f"  [P.{st.get('page', '?')}] {st.get('statement', '')}")
        lines.append("Taxpayer-Confirmed Facts:")
        for fct in n["taxpayer_facts"]:
            lines.append(f"  [{fct.get('confirmed_at', '')}] {fct.get('fact', '')}")

        lines.extend(["", "4. ISSUES & SUGGESTED EVIDENCE", "-" * 40])
        for iss in n["issues"]:
            lines.append(f"* {iss.issue_id}: {iss.title} (Page {iss.source_page or '?'}) | Amount: {iss.amount_text}")
            lines.append(f"  Allegation: {iss.allegation}")
            lines.append("  Suggested Provisions (Verify): " + "; ".join(iss.suggested_provisions))
        lines.append("")
        lines.append("Evidence Checklist:")
        for ev in n["evidence"]:
            lines.append(f"  - [{ev.status}] {ev.document_name} ({ev.issue_id}) — {ev.relevance_reason}")

        if n.get("notes"):
            lines.extend(["", "5. REVIEWER NOTES", "-" * 40, n["notes"]])

        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))

        QMessageBox.information(self, APP_NAME, f"Review summary exported locally to:\n{out_path}")


# ==============================================================================
# 12. ENTRY POINT
# ==============================================================================

def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("PDF Studio Pro")
    window = PDFStudioProWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

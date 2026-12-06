#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DocStudio  -  local document toolkit (capstone edition)
=======================================================
Browse / drag-drop PDFs and images, preview, crop, comment, delete pages,
manual + smart (PAN / GSTIN / Aadhaar / bank a/c ...) redaction, OCR text
copy, merge / split / compress, re-order files, choose output format,
open password-protected files and save the result with or without a password.

Install:
    pip install pymupdf pillow customtkinter tkinterdnd2 pytesseract
    (+ the Tesseract OCR engine itself for scanned documents / OCR)

Run:
    python docstudio.py              # start the app
    python docstudio.py --selftest   # run headless tests of the core logic

Architecture (kept in ONE file for easy download, but layered):
    1. helpers / settings          5. export engine (merge/split/compress)
    2. PII detection engine        6. GUI  (customtkinter)
    3. OCR engine                  7. self-tests + entry point
    4. document model + loaders
"""
from __future__ import annotations

import argparse
import io
import json
import logging
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

# --------------------------------------------------------------------------
# Optional third-party imports (checked at start-up with a friendly message)
# --------------------------------------------------------------------------
try:
    import pymupdf as fitz  # PyMuPDF (new import name, no deprecation warning)
except ImportError:
    try:
        import fitz  # older PyMuPDF versions
    except ImportError:  # pragma: no cover
        fitz = None
try:
    from PIL import Image, ImageOps, ImageTk
except ImportError:  # pragma: no cover
    Image = ImageOps = ImageTk = None
try:
    import pytesseract
except ImportError:  # pragma: no cover
    pytesseract = None
try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    import customtkinter as ctk
except ImportError:  # pragma: no cover
    tk = ttk = filedialog = messagebox = ctk = None
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:  # pragma: no cover
    DND_FILES = TkinterDnD = None

APP_NAME, APP_VERSION = "DocStudio", "1.1.1"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp"}
OTHER_EXT = {".xps", ".epub", ".svg", ".cbz"}          # MuPDF can open these
SUPPORTED_EXT = {".pdf"} | IMAGE_EXT | OTHER_EXT
SETTINGS_FILE = Path.home() / ".docstudio_settings.json"

try:
    logging.basicConfig(filename=str(Path.home() / ".docstudio.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
except OSError:  # pragma: no cover
    logging.basicConfig(level=logging.INFO)
LOG = logging.getLogger(APP_NAME)


# ==========================================================================
# 1. HELPERS / SETTINGS
# ==========================================================================
class UserCancelled(Exception):
    """Raised when the user cancels a dialog (e.g. password prompt)."""


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{int(n)} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(data: dict) -> None:
    try:
        SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        LOG.warning("could not save settings")


def unique_path(folder: Path, stem: str, ext: str) -> Path:
    """Never overwrite: report.pdf -> report_1.pdf -> report_2.pdf ..."""
    p, i = folder / f"{stem}{ext}", 1
    while p.exists():
        p = folder / f"{stem}_{i}{ext}"
        i += 1
    return p


def clean_filename(text: str, default: str = "output") -> str:
    """Make a safe file name: strips illegal characters and a typed extension."""
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", (text or "").strip())
    t = re.sub(r"\.(pdf|jpe?g|png)$", "", t, flags=re.I).strip(" .")
    return t or default


def parse_page_ranges(text: str, total: int) -> list[list[int]]:
    """'1-3, 5, 8-' -> [[0,1,2],[4],[7..total-1]]  (0-based page indexes)."""
    groups = []
    for part in (p.strip() for p in text.split(",")):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)\s*-\s*(\d*)", part)
        if m and (m.group(1) or m.group(2)):
            a, b = int(m.group(1) or 1), int(m.group(2) or total)
        elif part.isdigit():
            a = b = int(part)
        else:
            raise ValueError(f"Invalid range: '{part}'")
        if a < 1 or b > total or a > b:
            raise ValueError(f"Range '{part}' is outside 1-{total}")
        groups.append(list(range(a - 1, b)))
    if not groups:
        raise ValueError("Enter at least one page range, e.g. 1-3,5")
    return groups


def split_plan(mode: str, total: int, text: str = "") -> list[list[int]]:
    if mode == "Every page":
        return [[i] for i in range(total)]
    if mode == "Page ranges":
        return parse_page_ranges(text, total)
    if mode == "Every N pages":
        n = int(text)
        if n < 1:
            raise ValueError("N must be at least 1")
        return [list(range(i, min(i + n, total))) for i in range(0, total, n)]
    raise ValueError("Unknown split mode")


def page_size_label(rect) -> str:
    w, h = rect.width * 25.4 / 72, rect.height * 25.4 / 72
    for name, (a, b) in {"A4": (210, 297), "A3": (297, 420), "A5": (148, 210),
                         "Letter": (215.9, 279.4), "Legal": (215.9, 355.6)}.items():
        if (abs(w - a) < 3 and abs(h - b) < 3) or (abs(w - b) < 3 and abs(h - a) < 3):
            return f"{name} ({w:.0f} x {h:.0f} mm)"
    return f"{w:.0f} x {h:.0f} mm"


# ==========================================================================
# 2. PII DETECTION ENGINE  (regex + checksum validation)
# ==========================================================================
_VD = [[0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],[3,4,0,1,2,8,9,5,6,7],
       [4,0,1,2,3,9,5,6,7,8],[5,9,8,7,6,0,4,3,2,1],[6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],
       [8,7,6,5,9,3,2,1,0,4],[9,8,7,6,5,4,3,2,1,0]]
_VP = [[0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],[8,9,1,6,0,4,3,5,2,7],
       [9,4,5,3,1,2,6,8,7,0],[4,2,8,6,5,7,3,9,0,1],[2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8]]


def verhoeff_ok(number: str) -> bool:
    """Aadhaar uses the Verhoeff checksum - removes most false positives."""
    digits = re.sub(r"\D", "", number)
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _VD[c][_VP[i % 8][int(ch)]]
    return c == 0


def luhn_ok(number: str) -> bool:
    digits = [int(c) for c in re.sub(r"\D", "", number)]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
    return total % 10 == 0


class PIIPattern:
    def __init__(self, key, label, regex, validator=None):
        self.key, self.label = key, label
        self.regex = re.compile(regex)
        self.validator = validator


PII_PATTERNS = [
    PIIPattern("pan", "PAN number", r"\b[A-Z]{3}[PCHFATBLJG][A-Z]\d{4}[A-Z]\b"),
    PIIPattern("gstin", "GST number (GSTIN)", r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b"),
    PIIPattern("aadhaar", "Aadhaar number", r"(?<!\d)[2-9]\d{3}\s?\d{4}\s?\d{4}(?!\d)", verhoeff_ok),
    PIIPattern("bank", "Bank account (9-18 digits - may over-match)", r"(?<!\d)\d{9,18}(?!\d)"),
    PIIPattern("ifsc", "IFSC code", r"\b[A-Z]{4}0[A-Z0-9]{6}\b"),
    PIIPattern("card", "Credit / debit card", r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{1,7}(?!\d)", luhn_ok),
    PIIPattern("phone", "Mobile number", r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{9}(?!\d)"),
    PIIPattern("email", "E-mail address", r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
    PIIPattern("passport", "Passport number", r"\b[A-PR-WY][1-9]\d\s?\d{4}[1-9]\b"),
    PIIPattern("voter", "Voter ID (EPIC)", r"\b[A-Z]{3}\d{7}\b"),
    PIIPattern("dob", "Date of birth / dd-mm-yyyy", r"\b\d{2}[/-]\d{2}[/-]\d{4}\b"),
]


def find_pii(words: list, keys: set) -> list[tuple[str, str, list]]:
    """words = [(Rect, text)]. Returns [(pattern_key, matched_text, [Rects])].
    Words are joined with spaces so numbers split across words (e.g. Aadhaar
    '1234 5678 9012') are still found, then mapped back to word rectangles."""
    text, spans = "", []
    for rect, w in words:
        if text:
            text += " "
        spans.append((len(text), len(text) + len(w), rect))
        text += w
    hits = []
    for p in PII_PATTERNS:
        if p.key not in keys:
            continue
        for m in p.regex.finditer(text):
            if p.validator and not p.validator(m.group()):
                continue
            rects = [r for s, e, r in spans if s < m.end() and e > m.start()]
            if rects:
                hits.append((p.key, m.group(), rects))
    return hits


# ==========================================================================
# 3. OCR ENGINE  (Tesseract via pytesseract)
# ==========================================================================
OCR_HELP = ("No OCR engine was found. Install ONE of these:\n\n"
            "A) Tesseract (recommended - best accuracy, many languages)\n"
            "   Windows installer: https://github.com/UB-Mannheim/tesseract/wiki\n"
            "   plus:  py -m pip install pytesseract\n"
            "   Installed but not detected?  Tools > OCR setup / test > locate tesseract.exe\n\n"
            "B) Pure-pip alternative (no separate program needed):\n"
            "   py -m pip install rapidocr-onnxruntime\n\n"
            "Then restart DocStudio.")

_TESS = {"path": None, "ok": False}
_RAPID = {"engine": None}


def set_tesseract_path(path: Optional[str]) -> None:
    _TESS["path"], _TESS["ok"] = (path or None), False


def _tess_candidates() -> list:
    c = [_TESS["path"], shutil.which("tesseract")]
    for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA", "PROGRAMDATA"):
        base = os.environ.get(env)
        if base:
            c += [os.path.join(base, "Tesseract-OCR", "tesseract.exe"),
                  os.path.join(base, "Programs", "Tesseract-OCR", "tesseract.exe")]
    c += ["/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract", "/usr/bin/tesseract"]
    return [x for x in c if x]


def tesseract_ok(force: bool = False) -> bool:
    if _TESS["ok"] and not force:
        return True
    _TESS["ok"] = False
    if pytesseract is None:
        return False
    for cand in _tess_candidates():
        if Path(cand).exists():
            pytesseract.pytesseract.tesseract_cmd = cand
            try:
                pytesseract.get_tesseract_version()
                _TESS["ok"] = True
                return True
            except Exception:
                continue
    return False


def rapid_available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def _rapid_run(img) -> list:
    """RapidOCR fallback -> [(box, text, score)]."""
    import numpy as np
    if _RAPID["engine"] is None:
        from rapidocr_onnxruntime import RapidOCR
        _RAPID["engine"] = RapidOCR()
    res, _ = _RAPID["engine"](np.array(img))
    return res or []


def ocr_engine() -> Optional[str]:
    if tesseract_ok():
        return "tesseract"
    return "rapid" if rapid_available() else None


def ocr_available() -> bool:
    return ocr_engine() is not None


def ocr_diagnose() -> str:
    ok = tesseract_ok(True)
    lines = [f"pytesseract package : {'installed' if pytesseract else 'NOT installed  (py -m pip install pytesseract)'}"]
    if ok:
        try:
            langs = ", ".join(pytesseract.get_languages(config=""))
        except Exception:
            langs = "?"
        lines += [f"Tesseract program   : FOUND  ({pytesseract.pytesseract.tesseract_cmd})",
                  f"  version           : {pytesseract.get_tesseract_version()}",
                  f"  languages         : {langs}"]
    else:
        lines.append("Tesseract program   : NOT found")
    lines.append(f"RapidOCR fallback   : {'installed' if rapid_available() else 'not installed  (py -m pip install rapidocr-onnxruntime)'}")
    lines.append(f"\nActive OCR engine   : {ocr_engine() or 'NONE'}")
    return "\n".join(lines)


def _tess_lang(lang: str) -> str:
    """Fall back gracefully if a requested language pack is not installed."""
    try:
        have = set(pytesseract.get_languages(config=""))
    except Exception:
        return lang
    want = [x for x in lang.split("+") if x in have]
    if want:
        return "+".join(want)
    rest = sorted(have - {"osd"})
    return "eng" if "eng" in have else (rest[0] if rest else lang)


def _prep(img):
    return ImageOps.autocontrast(img.convert("L"))


def _page_image(page, zoom: float, clip=None):
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def page_has_text(page) -> bool:
    return len(page.get_text("text").strip()) > 15


def _split_line(x0, y0, x1, y1, text) -> list:
    """RapidOCR gives whole lines; estimate per-word boxes from character positions."""
    w = (x1 - x0) / max(len(text), 1)
    return [(fitz.Rect(x0 + m.start() * w, y0, x0 + m.end() * w, y1), m.group())
            for m in re.finditer(r"\S+", text)]


def ocr_words(page, lang="eng", zoom=3.0) -> list:
    """OCR a page image -> [(Rect in page coordinates, word)]."""
    img = _page_image(page, zoom)
    engine = ocr_engine()
    out = []
    if engine == "tesseract":
        d = pytesseract.image_to_data(_prep(img), lang=_tess_lang(lang), output_type=pytesseract.Output.DICT)
        for i, w in enumerate(d["text"]):
            w = (w or "").strip()
            try:
                conf = float(d["conf"][i])
            except (ValueError, TypeError):
                conf = -1
            if w and conf >= 30:
                x, y, ww, hh = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
                out.append((fitz.Rect(x / zoom, y / zoom, (x + ww) / zoom, (y + hh) / zoom), w))
    elif engine == "rapid":
        for box, text, score in _rapid_run(img):
            if float(score) < 0.3:
                continue
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            out += _split_line(min(xs) / zoom, min(ys) / zoom, max(xs) / zoom, max(ys) / zoom, text)
    return out


def page_words(page, use_ocr=True, lang="eng") -> list:
    """Words with boxes: text layer when present, OCR for scanned pages."""
    if page_has_text(page):
        return [(fitz.Rect(w[:4]), w[4]) for w in page.get_text("words")]
    return ocr_words(page, lang) if use_ocr and ocr_available() else []


def extract_text(page, clip=None, lang="eng") -> str:
    """Text layer if present, otherwise OCR. Errors are raised so the user sees the real reason."""
    txt = (page.get_text("text", clip=clip) if clip else page.get_text("text")).strip()
    if len(txt) > 15:
        return txt
    engine = ocr_engine()
    if engine is None:
        if txt:
            return txt
        raise RuntimeError(OCR_HELP)
    img = _page_image(page, 4.0 if clip else 3.0, clip)
    if engine == "tesseract":
        return pytesseract.image_to_string(_prep(img), lang=_tess_lang(lang),
                                           config="--psm 6" if clip else "").strip()
    return "\n".join(t for _b, t, _s in _rapid_run(img)).strip()


# ==========================================================================
# 4. DOCUMENT MODEL + LOADERS
#    Every input is normalised into an in-memory, decrypted PDF so that all
#    editing / redaction / export code works on one representation.
# ==========================================================================
class SourceDoc:
    MAX_UNDO = 8

    def __init__(self, path: Path, doc, kind: str, was_encrypted=False, img_info=None):
        self.path, self.doc, self.kind = Path(path), doc, kind
        self.was_encrypted = was_encrypted
        self.img_info = img_info or {}          # {'px': (w, h), 'dpi': .., 'format': ..}
        self.size = self.path.stat().st_size
        self.pending: dict[int, list] = {}      # page -> [Rect] marked for redaction
        self.history: list[bytes] = []

    @property
    def name(self):
        return self.path.name

    @property
    def img_scale(self):
        """Pixels per PDF point, so image-sourced docs export at original resolution."""
        px = self.img_info.get("px")
        if px and len(self.doc):
            r = self.doc[0].rect
            return px[0] / r.width if r.width else None
        return None

    def snapshot(self):
        self.history.append(self.doc.tobytes())
        del self.history[:-self.MAX_UNDO]

    def undo(self) -> bool:
        if not self.history:
            return False
        data = self.history.pop()
        self.doc.close()
        self.doc = fitz.open(stream=data, filetype="pdf")
        self.pending.clear()
        return True

    def nature(self) -> str:
        if self.kind == "image":
            return f"Image ({self.img_info.get('format', '?')})"
        text_pages = img_pages = 0
        for i in range(min(3, len(self.doc))):
            pg = self.doc[i]
            if page_has_text(pg):
                text_pages += 1
            elif pg.get_images():
                img_pages += 1
        if text_pages and img_pages:
            return "Mixed (text + scanned)"
        if img_pages:
            return "Scanned / image-only"
        return "Text-based" if text_pages else "Blank / vector"

    def describe(self) -> str:
        d, m = self.doc, self.doc.metadata or {}
        lines = [f"Name      : {self.name}", f"Location  : {self.path.parent}",
                 f"Type      : {self.path.suffix.upper().lstrip('.')}  ({self.kind})",
                 f"File size : {human_size(self.size)}", f"Pages     : {len(d)}"]
        if len(d):
            lines.append(f"Page size : {page_size_label(d[0].rect)}")
        if self.kind == "image":
            px = self.img_info.get("px")
            lines.append(f"Pixels    : {px[0]} x {px[1]}" if px else "")
            if self.img_info.get("dpi"):
                lines.append(f"Image DPI : {self.img_info['dpi']}")
        lines += [f"Nature    : {self.nature()}",
                  f"Protected : {'Yes (unlocked for editing)' if self.was_encrypted else 'No'}"]
        for k in ("title", "author", "creator", "producer", "creationDate"):
            if m.get(k):
                lines.append(f"{k:<10}: {m[k]}")
        if self.history:
            lines.append(f"Unsaved edits: {len(self.history)} (Ctrl+Z to undo)")
        return "\n".join(x for x in lines if x)


def image_to_pdf_doc(path: Path):
    """Image (any Pillow format, multi-frame TIFF/GIF too) -> one-page-per-frame PDF."""
    out = fitz.open()
    info = {}
    with Image.open(path) as im:
        info = {"format": (im.format or path.suffix.strip(".")).upper(), "px": im.size}
        dpi = im.info.get("dpi")
        if dpi:
            info["dpi"] = int(round(float(dpi[0])))
        is_jpeg = (im.format or "").upper() == "JPEG"
        for i in range(getattr(im, "n_frames", 1)):
            im.seek(i)
            frame = ImageOps.exif_transpose(im.copy())
            if frame.mode not in ("RGB", "L"):
                frame = frame.convert("RGB")
            if i == 0:
                info["px"] = frame.size
            buf = io.BytesIO()
            frame.save(buf, "JPEG", quality=95) if is_jpeg else frame.save(buf, "PNG")
            w, h = frame.size
            box_w, box_h = (842, 595) if w > h else (595, 842)       # fit onto A4
            s = min(box_w / w, box_h / h)
            page = out.new_page(width=w * s, height=h * s)
            page.insert_image(page.rect, stream=buf.getvalue())
    return out, info


def load_source(path, ask_password: Callable[[str, int], Optional[str]]) -> SourceDoc:
    p = Path(path)
    ext = p.suffix.lower()
    if ext in IMAGE_EXT:
        doc, info = image_to_pdf_doc(p)
        return SourceDoc(p, doc, "image", img_info=info)
    doc, was_enc = fitz.open(str(p)), False
    if doc.needs_pass:
        was_enc = True
        for attempt in range(3):
            pw = ask_password(p.name, attempt)
            if pw is None:
                raise UserCancelled()
            if doc.authenticate(pw):
                break
        else:
            raise ValueError("Incorrect password (3 attempts).")
    if doc.is_pdf:     # normalise: re-open a decrypted, clean copy in memory
        data = doc.tobytes(encryption=fitz.PDF_ENCRYPT_NONE)
        doc = fitz.open(stream=data, filetype="pdf")
        return SourceDoc(p, doc, "pdf", was_encrypted=was_enc)
    return SourceDoc(p, fitz.open(stream=doc.convert_to_pdf(), filetype="pdf"), "other")


# ==========================================================================
# 5. EDIT / EXPORT ENGINE
# ==========================================================================
COMPRESS_LEVELS = {            # preset -> (target_dpi, jpeg_quality); the user can type any values
    "Low - best quality": (150, 85),
    "Medium - balanced": (110, 70),
    "High - smallest file": (72, 50),
}
TARGET_SIZE_MODE = "Target file size (PDF)"
TARGET_SIZE_PROFILES = ((200, 88), *COMPRESS_LEVELS.values(), (60, 35), (45, 25), (30, 10))
FORMATS = ["Original format (keep as is)", "PDF", "JPEG image(s)", "PNG image(s)"]


def apply_redactions(sd: SourceDoc) -> int:
    """Permanently remove marked areas: text, vector and image pixels underneath."""
    count = 0
    for pno, rects in sd.pending.items():
        page = sd.doc[pno]
        for r in rects:
            page.add_redact_annot(r, fill=(0, 0, 0))
            count += 1
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_PIXELS)
    sd.pending.clear()
    return count


def mark_pii(sd: SourceDoc, pages: list[int], keys: set, use_ocr: bool, lang: str,
             progress=lambda t: None):
    """Detect sensitive items -> returns ({pno: [Rect]}, {label: count})."""
    labels = {p.key: p.label.split(" (")[0] for p in PII_PATTERNS}
    found, counts = {}, {}
    for n, pno in enumerate(pages, 1):
        progress(f"Scanning {sd.name} - page {pno + 1} ({n}/{len(pages)})")
        words = page_words(sd.doc[pno], use_ocr, lang)
        for key, _txt, rects in find_pii(words, keys):
            found.setdefault(pno, []).extend(r + (-1, -1, 1, 1) for r in rects)   # 1pt padding
            counts[labels[key]] = counts.get(labels[key], 0) + 1
    return found, counts


def save_pdf(doc, path: Path, password: Optional[str] = None, strip_meta=True):
    if strip_meta:
        doc.set_metadata({})
        try:
            doc.del_xml_metadata()
        except Exception:
            pass
    kw = dict(garbage=4, deflate=True, clean=True)
    if password:
        kw.update(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password)
    else:                                   # explicitly drop any inherited password
        kw["encryption"] = fitz.PDF_ENCRYPT_NONE
    doc.save(str(path), **kw)


def export_compressed_pdf(doc, out: Path, password, strip_meta, compress, target_bytes, progress):
    """Keep the smallest candidate, stopping once a target is met."""
    profiles = TARGET_SIZE_PROFILES if target_bytes is not None else (compress,)
    progress("Compressing PDF - optimizing the original...")
    source = doc.tobytes()
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        best = Path(tmp) / "best.pdf"
        candidate = Path(tmp) / "candidate.pdf"
        with fitz.open(stream=source, filetype="pdf") as work:
            save_pdf(work, best, password, strip_meta)
        best_size = best.stat().st_size
        for step, (dpi, quality) in enumerate(profiles, 1):
            if target_bytes is not None and best_size <= target_bytes:
                break
            progress(f"Compressing PDF - pass {step}/{len(profiles)} "
                     f"({dpi} DPI, JPEG quality {quality})...")
            with fitz.open(stream=source, filetype="pdf") as work:
                if not hasattr(work, "rewrite_images"):
                    raise RuntimeError("PDF image compression requires a newer PyMuPDF. "
                                       "Upgrade it with: python -m pip install --upgrade pymupdf")
                work.rewrite_images(dpi_threshold=dpi + 1, dpi_target=dpi, quality=quality)
                save_pdf(work, candidate, password, strip_meta)
            size = candidate.stat().st_size
            if size < best_size:
                candidate.replace(best)
                best_size = size
            else:
                candidate.unlink()
        progress("Compressing PDF - saving the best result...")
        best.replace(out)


def export_document(doc, folder: Path, stem: str, fmt: str, *, password=None, strip_meta=True,
                    dpi=200, scale=None, compress: Optional[tuple] = None, target_bytes=None,
                    progress=lambda _: None) -> list[Path]:
    """Export from a copy so the editable document stays untouched."""
    if target_bytes is not None and (fmt != "pdf" or target_bytes <= 0 or compress is not None):
        raise ValueError("Target file size requires PDF output and a positive size.")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if fmt == "pdf" and (compress or target_bytes is not None):
        out = unique_path(folder, stem, ".pdf")
        export_compressed_pdf(doc, out, password, strip_meta, compress, target_bytes, progress)
        return [out]
    work = fitz.open(stream=doc.tobytes(), filetype="pdf")
    quality = compress[1] if compress else 90
    if fmt == "pdf":
        out = unique_path(folder, stem, ".pdf")
        with work:
            save_pdf(work, out, password, strip_meta)
        return [out]
    ext = ".jpg" if fmt == "jpeg" else ".png"
    zoom = scale or dpi / 72
    if compress:
        zoom = min(zoom, compress[0] / 72)        # down-size only, never up-size
    outs = []
    for i, page in enumerate(work):
        progress(f"Exporting {fmt.upper()} - page {i + 1}/{len(work)}...")
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        name = stem if len(work) == 1 else f"{stem}_p{i + 1:03d}"
        out = unique_path(folder, name, ext)
        pix.save(str(out), jpg_quality=quality) if fmt == "jpeg" else pix.save(str(out))
        outs.append(out)
    work.close()
    return outs


def compress_in_process(doc, folder, stem, fmt, progress, **options):
    """Isolate native compression so it cannot block Tk's event loop."""
    progress("Compressing - preparing the document...")
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as errors:
        source = Path(tmp) / "source.pdf"
        source.write_bytes(doc.tobytes())
        request = dict(source=str(source), folder=str(folder), stem=stem, fmt=fmt, options=options)
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        with subprocess.Popen(
            [sys.executable, "-B", "-u", str(Path(__file__).resolve()), "--compression-worker"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
            text=True, encoding="utf-8", env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as worker:
            worker.stdin.write(json.dumps(request) + "\n")
            worker.stdin.close()
            result = None
            for line in worker.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    LOG.warning("Compression worker: %s", line.rstrip())
                    continue
                if "status" in event:
                    progress(event["status"])
                else:
                    result = event
            code = worker.wait()
            if result and "error" in result:
                raise RuntimeError(result["error"])
            if code or not result:
                errors.seek(0)
                LOG.error("Compression worker exited with code %s: %s", code,
                          errors.read().decode("utf-8", errors="replace").strip())
                raise RuntimeError("The compression worker stopped before returning a result.")
            return [Path(path) for path in result["paths"]]


def compression_worker():
    def send(**event):
        print(json.dumps(event), flush=True)

    try:
        request = json.load(sys.stdin)
        with fitz.open(request["source"]) as doc:
            paths = export_document(doc, request["folder"], request["stem"], request["fmt"],
                                    progress=lambda status: send(status=status), **request["options"])
        send(paths=[str(path) for path in paths])
    except Exception as exc:
        LOG.exception("Compression worker failed")
        send(error=str(exc))
        return 1
    return 0


def merge_docs(docs: list):
    merged = fitz.open()
    for d in docs:
        merged.insert_pdf(d)
    return merged


def extract_pages(doc, pages: list[int]):
    part = fitz.open()
    for p in pages:
        part.insert_pdf(doc, from_page=p, to_page=p)
    return part


# ==========================================================================
# 6. GUI
# ==========================================================================
SCROLL_TOOL = "Drag to scroll"
TOOLS = [SCROLL_TOOL, "Redact", "Crop", "Comment", "OCR region"]
TOOL_COLOR = {"Redact": "#e11d48", "Crop": "#2563eb", "Comment": "#d97706", "OCR region": "#16a34a"}
_BASES = (ctk.CTk,) + ((TkinterDnD.DnDWrapper,) if (ctk and TkinterDnD) else ()) if ctk else (object,)


_FrameBase = ctk.CTkFrame if ctk else object


class FlowFrame(_FrameBase):                            # type: ignore[misc]
    """Toolbar that wraps its children onto extra rows instead of clipping them on small windows."""

    def __init__(self, master, **kw):
        super().__init__(master, fg_color="transparent", width=10, height=40, **kw)
        self._items, self._last_w = [], 0
        self.bind("<Configure>", self._on_cfg)

    def add(self, w):
        self._items.append(w)
        tk.Misc.bind(w, "<Configure>", lambda _: self.reflow(), add="+")
        self.after_idle(self.reflow)
        return w

    def _on_cfg(self, e):
        if abs(e.width - self._last_w) > 2:
            self._last_w = e.width
            self.reflow()

    def reflow(self):
        width = self.winfo_width()
        if width < 50 or not self._items:
            return
        # Tk measures requested sizes in physical pixels. CTk scales place()
        # arguments, so use Tk for placement and convert the frame height once.
        x = y = rowh = 0
        for w in self._items:
            rw, rh = w.winfo_reqwidth() + 6, w.winfo_reqheight() + 6
            if x and x + rw > width:
                x, y, rowh = 0, y + rowh, 0
            tk.Place.place_configure(w, x=x + 3, y=y + 3)
            x += rw
            rowh = max(rowh, rh)
        tk.Frame.configure(self, height=y + rowh)



class App(*_BASES):                                     # type: ignore[misc]
    def __init__(self):
        self.settings = load_settings()
        set_tesseract_path(self.settings.get("tesseract_path"))
        ctk.set_appearance_mode(self.settings.get("appearance", "System"))     # Colour theme: Auto
        ctk.set_default_color_theme(self.settings.get("color", "blue"))        # Style: Auto/default
        super().__init__()
        self.fs = int(self.settings.get("font_size", 15))              # readable default font size
        self.ui_font = ctk.CTkFont(size=self.fs)
        self.menu_font = ("Segoe UI", self.fs)
        self.flows, self._btns = [], []
        self._mark_fill = {} if sys.platform == "darwin" else {"fill": "#e11d48", "stipple": "gray25"}
        self.dnd_ok = False
        if TkinterDnD:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
                self.dnd_ok = True
            except Exception as exc:
                LOG.warning("drag & drop unavailable: %s", exc)
        self.title(f"{APP_NAME} {APP_VERSION}")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1320, int(sw * .88)), min(820, int(sh * .88))
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 3)}")
        self.minsize(min(760, sw - 40), min(520, sh - 80))                       # works on small screens
        self.report_callback_exception = self._on_tk_error

        self.docs: list[SourceDoc] = []
        self.by_iid: dict[str, SourceDoc] = {}
        self.sd: Optional[SourceDoc] = None
        self.pno, self._zoom, self._off, self._drag = 0, 1.0, (0, 0), None
        self._drag_iid, self._photo, self._resize_job = None, None, None
        self.busy, self._q = False, queue.Queue()
        self._preview_dirty = False
        self.out_password: Optional[str] = None
        self.tool = tk.StringVar(value=SCROLL_TOOL)
        self.fmt_var = tk.StringVar(value=self.settings.get("fmt", FORMATS[0]))
        self.fit_var = tk.BooleanVar(value=True)
        self.all_pages_var = tk.BooleanVar(value=False)
        self.strip_var = tk.BooleanVar(value=self.settings.get("strip", True))
        self.dpi_var = tk.IntVar(value=self.settings.get("dpi", 200))
        self.theme_var = tk.StringVar(value=self.settings.get("appearance", "System"))

        self._build_menu()
        self._build_ui()
        self._style_widgets()
        self._bind_keys()
        if self.dnd_ok:
            for wdg in (self, self.tree, self.canvas):
                wdg.drop_target_register(DND_FILES)
                wdg.dnd_bind("<<Drop>>", self._on_drop)
        self.after(100, self._poll)
        self.after(2000, self._watch_theme)
        self.protocol("WM_DELETE_WINDOW", self._quit)
        self.set_status("Ready - add files with the button, the File menu"
                        + (" or drag & drop them here." if self.dnd_ok else "."))

    # ------------------------------------------------------------ utilities
    def _on_tk_error(self, exc, val, tb):
        LOG.error("UI error", exc_info=(exc, val, tb))
        messagebox.showerror("Unexpected error", f"{val}\n\nDetails were written to ~/.docstudio.log")

    def set_status(self, text):
        self.status.configure(text=text)

    def _persist(self):
        self.settings.update(fmt=self.fmt_var.get(), strip=self.strip_var.get(), dpi=self.dpi_var.get(),
                             appearance=self.theme_var.get())
        save_settings(self.settings)

    def _quit(self):
        self._persist()
        self.destroy()

    def _center(self, dlg):
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - dlg.winfo_reqwidth()) // 2
        y = self.winfo_y() + (self.winfo_height() - dlg.winfo_reqheight()) // 3
        dlg.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _modal(self, dlg):
        dlg.transient(self)
        self._center(dlg)

        def _grab():
            try:
                dlg.grab_set()
                dlg.focus_force()
            except tk.TclError:
                pass
        dlg.after(150, _grab)
        self.wait_window(dlg)

    def guard(self) -> bool:
        """True if the app is busy (and tells the user)."""
        return self.busy

    def run_bg(self, work, done, msg="Working..."):
        if self.busy:
            return
        self.busy = True
        self.progress.start()
        self.set_status(msg)

        def target():
            try:
                res, err = work(lambda t: self._q.put(("status", t))), None
            except Exception as exc:
                LOG.exception("background task failed")
                res, err = None, exc
            self._q.put(("done", done, res, err))
        threading.Thread(target=target, daemon=True).start()

    def _poll(self):
        try:
            while True:
                item = self._q.get_nowait()
                if item[0] == "status":
                    self.set_status(item[1])
                    continue
                _, done, res, err = item
                self.busy = False
                self.progress.stop()
                self.progress.set(0)
                if self._preview_dirty:
                    self.render_page()
                if err:
                    self.set_status("Failed.")
                    messagebox.showerror("Operation failed", str(err))
                else:
                    done(res)
        except queue.Empty:
            pass
        self.after(100, self._poll)

    # ---------------------------------------------------------------- dialogs
    def ask_text(self, title, prompt, show=None, initial="") -> Optional[str]:
        dlg = ctk.CTkToplevel(self)
        dlg.title(title)
        dlg.resizable(False, False)
        res = {"v": None}
        ctk.CTkLabel(dlg, text=prompt, wraplength=380, justify="left").pack(padx=18, pady=(18, 6))
        var = tk.StringVar(value=initial)
        ent = ctk.CTkEntry(dlg, textvariable=var, width=340, show=show or "")
        ent.pack(padx=18, pady=6)

        def ok(*_):
            res["v"] = var.get()
            dlg.destroy()
        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(pady=14)
        ctk.CTkButton(row, text="OK", width=90, command=ok).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Cancel", width=90, fg_color="gray45", command=dlg.destroy).pack(side="left", padx=6)
        dlg.bind("<Return>", ok)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.after(200, ent.focus_set)
        self._modal(dlg)
        return res["v"]

    def ask_choice(self, title, prompt, options, entry_label=None, entry_default=""):
        """Radio-button dialog with optional text entry -> (choice, text) or None."""
        dlg = ctk.CTkToplevel(self)
        dlg.title(title)
        dlg.resizable(False, False)
        res = {"v": None}
        ctk.CTkLabel(dlg, text=prompt, wraplength=380, justify="left").pack(padx=18, pady=(18, 8), anchor="w")
        choice = tk.StringVar(value=options[0])
        for o in options:
            ctk.CTkRadioButton(dlg, text=o, variable=choice, value=o).pack(anchor="w", padx=26, pady=3)
        var = tk.StringVar(value=entry_default)
        if entry_label:
            ctk.CTkLabel(dlg, text=entry_label, wraplength=380, justify="left").pack(padx=18, pady=(12, 2), anchor="w")
            ctk.CTkEntry(dlg, textvariable=var, width=340).pack(padx=18, pady=2)

        def ok(*_):
            res["v"] = (choice.get(), var.get().strip())
            dlg.destroy()
        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(pady=14)
        ctk.CTkButton(row, text="OK", width=90, command=ok).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Cancel", width=90, fg_color="gray45", command=dlg.destroy).pack(side="left", padx=6)
        dlg.bind("<Return>", ok)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        self._modal(dlg)
        return res["v"]

    def ask_name(self, default, prompt="Output file name (extension is added automatically):"):
        v = self.ask_text("Output file name", prompt, initial=default)
        return None if v is None else clean_filename(v, default)

    def ask_compress(self):
        """Return export options for the selected compression mode."""
        dlg = ctk.CTkToplevel(self)
        dlg.title("Compress / downsize")
        dlg.resizable(False, False)
        res = {"v": None}
        F = self.ui_font
        ctk.CTkLabel(dlg, font=F, justify="left", wraplength=470,
                     text="Choose a preset, enter DPI and JPEG quality, or set a maximum PDF size. "
                          "Lower DPI and quality can make scanned text harder to read."
                     ).pack(padx=18, pady=(16, 8), anchor="w")
        choice, dpi_var, q_var = tk.StringVar(value="Medium - balanced"), tk.StringVar(), tk.StringVar()

        size_var, unit_var = tk.StringVar(value="10"), tk.StringVar(value="MB")

        def fill(*_):
            target_mode = choice.get() == TARGET_SIZE_MODE
            dpi_entry.configure(state="normal")
            quality_entry.configure(state="normal")
            size_entry.configure(state="normal" if target_mode else "disabled")
            size_unit.configure(state="normal" if target_mode else "disabled")
            if target_mode:
                dpi_entry.configure(state="disabled")
                quality_entry.configure(state="disabled")
            if choice.get() in COMPRESS_LEVELS:
                d, q = COMPRESS_LEVELS[choice.get()]
                dpi_var.set(str(d))
                q_var.set(str(q))
        for o in list(COMPRESS_LEVELS) + ["Custom (use the values below)", TARGET_SIZE_MODE]:
            ctk.CTkRadioButton(dlg, text=o, variable=choice, value=o, command=fill, font=F).pack(anchor="w", padx=26, pady=3)
        grid = ctk.CTkFrame(dlg, fg_color="transparent")
        grid.pack(padx=18, pady=(10, 2), anchor="w")
        ctk.CTkLabel(grid, text="Target resolution (DPI, 30-600):", font=F).grid(row=0, column=0, sticky="w", pady=3)
        dpi_entry = ctk.CTkEntry(grid, textvariable=dpi_var, width=80, font=F)
        dpi_entry.grid(row=0, column=1, padx=8)
        ctk.CTkLabel(grid, text="JPEG quality (10-95):", font=F).grid(row=1, column=0, sticky="w", pady=3)
        quality_entry = ctk.CTkEntry(grid, textvariable=q_var, width=80, font=F)
        quality_entry.grid(row=1, column=1, padx=8)
        ctk.CTkLabel(grid, text="Maximum PDF size", font=F).grid(row=2, column=0, sticky="w", pady=3)
        size_entry = ctk.CTkEntry(grid, textvariable=size_var, width=80, font=F)
        size_entry.grid(row=2, column=1, padx=8)
        size_unit = ctk.CTkOptionMenu(grid, variable=unit_var, values=["KB", "MB"], width=75, font=F)
        size_unit.grid(row=2, column=2)
        fill()

        def ok(*_):
            if choice.get() == TARGET_SIZE_MODE:
                try:
                    multiplier = 1024 if unit_var.get() == "KB" else 1024 ** 2
                    max_bytes = int(float(size_var.get()) * multiplier)
                    if max_bytes <= 0:
                        raise ValueError
                except (ValueError, OverflowError):
                    messagebox.showerror("Compress", "Enter a positive file size.", parent=dlg)
                    return
                res["v"] = {"target_bytes": max_bytes}
                dlg.destroy()
                return
            try:
                d, q = int(dpi_var.get()), int(q_var.get())
            except ValueError:
                messagebox.showerror("Compress", "Enter whole numbers for DPI and quality.", parent=dlg)
                return
            if not (30 <= d <= 600 and 10 <= q <= 95):
                messagebox.showerror("Compress", "DPI must be 30-600 and quality 10-95.", parent=dlg)
                return
            res["v"] = {"compress": (d, q)}
            dlg.destroy()
        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(pady=14)
        ctk.CTkButton(row, text="OK", width=100, command=ok, font=F).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Cancel", width=100, fg_color="gray45", command=dlg.destroy, font=F).pack(side="left", padx=6)
        dlg.bind("<Return>", ok)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        self._modal(dlg)
        return res["v"]

    def _ask_password(self, name, attempt):
        msg = f"'{name}' is password-protected.\nEnter the password to open it:"
        if attempt:
            msg = "Incorrect password - try again.\n" + msg
        return self.ask_text("Password required", msg, show="*")

    def show_text_window(self, title, text):
        win = ctk.CTkToplevel(self)
        win.title(title)
        win.geometry("640x460")
        box = ctk.CTkTextbox(win, wrap="word")
        box.pack(fill="both", expand=True, padx=10, pady=(10, 4))
        box.insert("1.0", text)

        def copy():
            self.clipboard_clear()
            self.clipboard_append(box.get("1.0", "end-1c"))
            self.set_status("Text copied to clipboard.")

        def save():
            f = filedialog.asksaveasfilename(parent=win, defaultextension=".txt", filetypes=[("Text", "*.txt")])
            if f:
                Path(f).write_text(box.get("1.0", "end-1c"), encoding="utf-8")
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(pady=8)
        ctk.CTkButton(row, text="Copy all", command=copy, width=100).pack(side="left", padx=5)
        ctk.CTkButton(row, text="Save .txt", command=save, width=100).pack(side="left", padx=5)
        ctk.CTkButton(row, text="Close", command=win.destroy, width=100, fg_color="gray45").pack(side="left", padx=5)
        self._center(win)

    # ------------------------------------------------------------------- menu
    def _build_menu(self):
        self.menus = {}
        f = self._mk()
        f.add_command(label="Add files...        Ctrl+O", command=self.cmd_add_files)
        f.add_command(label="Add folder...", command=self.cmd_add_folder)
        f.add_command(label="Remove selected file", command=self.cmd_remove_file)
        f.add_command(label="Clear all", command=self.cmd_clear)
        f.add_separator()
        f.add_command(label="Export selected...   Ctrl+S", command=lambda: self.cmd_export(False))
        f.add_command(label="Export all files...", command=lambda: self.cmd_export(True))
        f.add_separator()
        f.add_command(label="Exit", command=self._quit)
        self.menus["File"] = f

        e = self._mk()
        e.add_command(label="Undo              Ctrl+Z", command=self.cmd_undo)
        e.add_command(label="Delete current page", command=self.cmd_delete_page)
        e.add_command(label="Rotate page 90 deg", command=self.cmd_rotate)
        e.add_command(label="Move page up / earlier", command=lambda: self.cmd_move_page(-1))
        e.add_command(label="Move page down / later", command=lambda: self.cmd_move_page(1))
        self.menus["Edit"] = e

        t = self._mk()
        t.add_command(label="Merge files...        Ctrl+M", command=self.cmd_merge)
        t.add_command(label="Split file...", command=self.cmd_split)
        t.add_command(label="Compress...", command=self.cmd_compress)
        t.add_separator()
        t.add_command(label="Smart redaction...", command=self.cmd_smart_redact)
        t.add_command(label="Apply redactions", command=self.cmd_apply_redactions)
        t.add_command(label="Clear redaction marks", command=self.cmd_clear_marks)
        t.add_separator()
        t.add_command(label="Extract text - current page", command=lambda: self.cmd_extract(False))
        t.add_command(label="Extract text - whole file", command=lambda: self.cmd_extract(True))
        t.add_command(label="OCR language...", command=self.cmd_ocr_lang)
        t.add_command(label="OCR setup / test...", command=self.cmd_ocr_setup)
        self.menus["Tools"] = t

        o = self._mk()
        for fmt in FORMATS:
            o.add_radiobutton(label=fmt, variable=self.fmt_var, value=fmt, command=self._persist)
        o.add_separator()
        o.add_command(label="Protect output with a password...", command=self.cmd_set_password)
        o.add_command(label="Save output WITHOUT password", command=self.cmd_clear_password)
        o.add_checkbutton(label="Strip metadata (author, dates)", variable=self.strip_var, command=self._persist)
        d = self._mk()
        for v in (100, 150, 200, 300):
            d.add_radiobutton(label=f"{v} dpi", variable=self.dpi_var, value=v, command=self._persist)
        o.add_cascade(label="Image export resolution", menu=d)
        o.add_command(label="Set default output folder...", command=self.cmd_default_folder)
        self.menus["Output"] = o

        v = self._mk()
        for label, val in (("Theme: Auto (follow system)", "System"), ("Theme: Light", "Light"), ("Theme: Dark", "Dark")):
            v.add_radiobutton(label=label, variable=self.theme_var, value=val, command=self.cmd_theme)
        sc = self._mk()
        for pct in (80, 90, 100, 110, 125, 150):
            sc.add_command(label=f"{pct}%", command=lambda p=pct: self.cmd_scale(p))
        v.add_cascade(label="Interface scale", menu=sc)
        cc = self._mk()
        for c in ("blue", "green", "dark-blue"):
            cc.add_command(label=c, command=lambda c=c: self.cmd_color(c))
        v.add_cascade(label="Accent style (restart)", menu=cc)
        fm = self._mk()
        for n in (12, 14, 15, 16, 18, 20, 22):
            fm.add_command(label=f"{n} pt", command=lambda n=n: self.cmd_font(n))
        v.add_cascade(label="Menu / text size", menu=fm)
        v.add_separator()
        v.add_command(label="Zoom in", command=lambda: self.cmd_zoom(1.25))
        v.add_command(label="Zoom out", command=lambda: self.cmd_zoom(0.8))
        v.add_checkbutton(label="Fit page to width", variable=self.fit_var, command=self.render_page)
        self.menus["View"] = v

        h = self._mk()
        h.add_command(label="Shortcuts", command=lambda: messagebox.showinfo(
            "Shortcuts", "Ctrl+O add files\nCtrl+S export\nCtrl+M merge\nCtrl+Z undo\n"
                         "Left / Right  previous / next page\nCtrl + mouse wheel  zoom\n"
                         "Right-click a red box  remove that redaction mark"))
        h.add_command(label="About", command=lambda: messagebox.showinfo(
            "About", f"{APP_NAME} {APP_VERSION}\nLocal, offline document toolkit.\n"
                     "Nothing is uploaded anywhere."))
        self.menus["Help"] = h

    # --------------------------------------------------------------------- UI
    def _mk(self):
        return tk.Menu(self, tearoff=0, font=self.menu_font, activebackground="#1f6aa5", activeforeground="white")

    def _post_menu(self, name, btn):
        menu = self.menus[name]
        try:
            menu.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())
        finally:
            menu.grab_release()

    def _bw(self, text):
        return max(44 if len(text) <= 2 else 64, int(self.fs * 0.62 * len(text)) + 28)

    def _btn(self, parent, text, cmd, width=None, **kw):
        b = ctk.CTkButton(parent, text=text, command=cmd, width=self._bw(text), height=int(self.fs * 2.3),
                          font=self.ui_font, **kw)
        parent.add(b)
        self._btns.append((b, text))
        return b

    def _lbl(self, parent, text, **kw):
        lb = ctk.CTkLabel(parent, text=text, font=self.ui_font, **kw)
        parent.add(lb)
        return lb

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)
        F = self.ui_font

        # ----- menu bar (custom, so its font size can be changed)
        mbar = ctk.CTkFrame(self, corner_radius=0)
        mbar.grid(row=0, column=0, sticky="ew")
        for name in ("File", "Edit", "Tools", "Output", "View", "Help"):
            b = ctk.CTkButton(mbar, text=name, width=self._bw(name), height=int(self.fs * 2.2), corner_radius=4,
                              fg_color="transparent", text_color=("gray10", "gray90"),
                              hover_color=("gray78", "gray30"), font=F)
            b.configure(command=lambda n=name, w=b: self._post_menu(n, w))
            b.pack(side="left", padx=2, pady=2)

        # ----- main toolbar
        top = FlowFrame(self)
        top.grid(row=1, column=0, sticky="ew", padx=6, pady=(6, 0))
        self.flows.append(top)
        self._btn(top, "+ Add files", self.cmd_add_files)
        self._btn(top, "Remove", self.cmd_remove_file, fg_color="gray45")
        self._btn(top, "Up", lambda: self.cmd_move_file(-1), fg_color="gray45")
        self._btn(top, "Down", lambda: self.cmd_move_file(1), fg_color="gray45")
        self._btn(top, "Merge", self.cmd_merge)
        self._btn(top, "Split", self.cmd_split)
        self._btn(top, "Compress", self.cmd_compress)
        self._lbl(top, "Output:")
        top.add(ctk.CTkOptionMenu(top, values=FORMATS, variable=self.fmt_var, width=int(self.fs * 17), font=F,
                                  dropdown_font=F, height=int(self.fs * 2.3), command=lambda _: self._persist()))
        self._btn(top, "Export selected", lambda: self.cmd_export(False), fg_color="#16a34a", hover_color="#15803d")
        self._btn(top, "Export all", lambda: self.cmd_export(True), fg_color="#16a34a", hover_color="#15803d")

        self.paned = ttk.PanedWindow(self, orient="horizontal")
        self.paned.grid(row=2, column=0, sticky="nsew", padx=6, pady=6)

        # ----- left: file list + properties
        left = ctk.CTkFrame(self.paned, width=380)
        left.grid_rowconfigure(1, weight=3)
        left.grid_rowconfigure(3, weight=2)
        left.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(left, text="Files  (drag to re-order" + (", drop files here)" if self.dnd_ok else ")"),
                     anchor="w", font=F).grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 2))
        cols = ("name", "type", "size", "pages", "nature", "prot")
        heads = ("Name", "Type", "Size", "Pages", "Nature", "Locked")
        tf = tk.Frame(left)
        tf.grid(row=1, column=0, sticky="nsew", padx=6)
        tf.grid_rowconfigure(0, weight=1)
        tf.grid_columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(tf, columns=cols, show="headings", selectmode="browse")
        for c, h_, w_ in zip(cols, heads, (150, 48, 70, 50, 120, 55)):
            self.tree.heading(c, text=h_)
            self.tree.column(c, width=w_, minwidth=40, stretch=(c == "name"))
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tf, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=sb.set, xscrollcommand=hsb.set)
        hsb.grid(row=1, column=0, sticky="ew")
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<ButtonPress-1>", self._tree_press, add="+")
        self.tree.bind("<B1-Motion>", self._tree_drag)
        self.tree.bind("<ButtonRelease-1>", self._tree_release, add="+")
        ctk.CTkLabel(left, text="Properties", anchor="w", font=F).grid(row=2, column=0, sticky="ew", padx=8, pady=(8, 2))
        self.props = ctk.CTkTextbox(left, wrap="none", font=("Consolas", max(10, self.fs - 2)), state="disabled", height=120)
        self.props.grid(row=3, column=0, sticky="nsew", padx=6, pady=(0, 6))
        self.paned.add(left, weight=1)

        # ----- right: page tools + preview
        right = ctk.CTkFrame(self.paned)
        right.grid_rowconfigure(2, weight=1)
        right.grid_columnconfigure(0, weight=1)
        tools = FlowFrame(right)
        tools.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=(4, 0))
        self.flows.append(tools)
        self.tool_buttons = {}
        for tool in TOOLS:
            self.tool_buttons[tool] = self._btn(tools, tool, lambda name=tool: self._select_tool(name))
        self._btn(tools, "Mark area to redact", self._pick_redact, fg_color="#e11d48", hover_color="#be123c")
        tools.add(ctk.CTkCheckBox(tools, text="Same box on all pages", variable=self.all_pages_var, font=F))
        self._btn(tools, "Smart redact", self.cmd_smart_redact, fg_color="#e11d48", hover_color="#be123c")
        self._btn(tools, "Apply redactions", self.cmd_apply_redactions, fg_color="#e11d48", hover_color="#be123c")
        self._btn(tools, "Clear marks", self.cmd_clear_marks, fg_color="gray45")
        self._btn(tools, "Delete page", self.cmd_delete_page, fg_color="gray45")
        self._btn(tools, "Rotate", self.cmd_rotate, fg_color="gray45")
        self._btn(tools, "Undo", self.cmd_undo, fg_color="gray45")
        self._btn(tools, "Copy text (page)", lambda: self.cmd_extract(False), fg_color="#0d9488", hover_color="#0f766e")
        self.hint = ctk.CTkLabel(right, text="", anchor="w", justify="left", font=F, text_color=("gray30", "gray70"))
        self.hint.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10)
        right.bind("<Configure>", lambda e: self.hint.configure(wraplength=max(200, e.width - 30)))

        self.canvas = tk.Canvas(right, highlightthickness=0, cursor="arrow")
        vs = ttk.Scrollbar(right, orient="vertical", command=self.canvas.yview)
        hs = ttk.Scrollbar(right, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.canvas.grid(row=2, column=0, sticky="nsew", padx=(6, 0))
        vs.grid(row=2, column=1, sticky="ns")
        hs.grid(row=3, column=0, sticky="ew", padx=(6, 0))
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Button-2>", self._on_right_click)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self._on_wheel(e, 1))
        self.canvas.bind("<Button-5>", lambda e: self._on_wheel(e, -1))
        self.canvas.bind("<Configure>", self._on_canvas_resize)

        nav = FlowFrame(right)
        nav.grid(row=4, column=0, columnspan=2, sticky="ew", padx=4, pady=(0, 4))
        self.flows.append(nav)
        self._btn(nav, "<", lambda: self.goto(self.pno - 1))
        self.page_lbl = self._lbl(nav, "Page - / -", width=int(self.fs * 7))
        self._btn(nav, ">", lambda: self.goto(self.pno + 1))
        self.goto_entry = ctk.CTkEntry(nav, width=int(self.fs * 4.5), placeholder_text="go to", font=F)
        nav.add(self.goto_entry)
        self.goto_entry.bind("<Return>", lambda e: self._goto_entry())
        self._btn(nav, "-", lambda: self.cmd_zoom(0.8))
        self.zoom_lbl = self._lbl(nav, "Fit", width=int(self.fs * 3.5))
        self._btn(nav, "+", lambda: self.cmd_zoom(1.25))
        nav.add(ctk.CTkCheckBox(nav, text="Fit width", variable=self.fit_var, command=self.render_page, font=F))
        self.paned.add(right, weight=4)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 6))
        bottom.grid_columnconfigure(0, weight=1)
        self.status = ctk.CTkLabel(bottom, text="", anchor="w", font=F)
        self.status.grid(row=0, column=0, sticky="ew")
        self.progress = ctk.CTkProgressBar(bottom, mode="indeterminate", width=160)
        self.progress.grid(row=0, column=1, padx=6)
        self.progress.set(0)
        self._on_tool()

        def _initial_split():                       # file list gets ~1/3 of the width
            try:
                self.paned.sashpos(0, int(self.winfo_width() * 0.34))
            except Exception:
                pass
        self.after(300, _initial_split)

    def _style_widgets(self):
        dark = ctk.get_appearance_mode() == "Dark"
        bg, fg, sel = ("#262626", "#e5e5e5", "#1f6aa5") if dark else ("#ffffff", "#1a1a1a", "#3b8ed0")
        st = ttk.Style()
        st.theme_use("default")
        st.configure("Treeview", background=bg, foreground=fg, fieldbackground=bg, borderwidth=0,
                     font=("Segoe UI", self.fs - 1), rowheight=int(self.fs * 2.1))
        st.configure("Treeview.Heading", background="#333" if dark else "#e4e4e4", foreground=fg, relief="flat",
                     font=("Segoe UI", self.fs - 1, "bold"))
        st.map("Treeview", background=[("selected", sel)], foreground=[("selected", "white")])
        self.canvas.configure(bg="#3a3a3a" if dark else "#d9d9d9")
        self._theme_seen = ctk.get_appearance_mode()

    def _watch_theme(self):                        # follows OS light/dark switch when on "Auto"
        if ctk.get_appearance_mode() != self._theme_seen:
            self._style_widgets()
        self.after(2000, self._watch_theme)

    def _bind_keys(self):
        self.bind("<Control-o>", lambda e: self.cmd_add_files())
        self.bind("<Control-s>", lambda e: self.cmd_export(False))
        self.bind("<Control-m>", lambda e: self.cmd_merge())
        self.bind("<Control-z>", lambda e: self.cmd_undo())
        self.bind("<Left>", lambda e: self._key_nav(-1))
        self.bind("<Right>", lambda e: self._key_nav(1))
        self.bind("<Prior>", lambda e: self._key_nav(-1))
        self.bind("<Next>", lambda e: self._key_nav(1))

    def _key_nav(self, d):
        if not isinstance(self.focus_get(), (tk.Entry, tk.Text)) and "entry" not in str(self.focus_get()).lower():
            self.goto(self.pno + d)

    # ------------------------------------------------------------ file list
    def _on_drop(self, event):
        self.add_paths(self.tk.splitlist(event.data))

    def cmd_add_files(self):
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXT))
        paths = filedialog.askopenfilenames(parent=self, title="Select files", filetypes=[
            ("Supported files", exts), ("PDF", "*.pdf"),
            ("Images", " ".join(f"*{e}" for e in sorted(IMAGE_EXT))), ("All files", "*.*")])
        if paths:
            self.add_paths(paths)

    def cmd_add_folder(self):
        d = filedialog.askdirectory(parent=self, title="Select folder")
        if d:
            self.add_paths([d])

    def add_paths(self, paths):
        if self.guard():
            return
        added, skipped = 0, []
        for raw in paths:
            p = Path(raw)
            if p.is_dir():
                self.add_paths(sorted(x for x in p.iterdir() if x.suffix.lower() in SUPPORTED_EXT))
                continue
            if p.suffix.lower() not in SUPPORTED_EXT:
                skipped.append(p.name)
                continue
            try:
                sd = load_source(p, self._ask_password)
            except UserCancelled:
                continue
            except Exception as exc:
                LOG.exception("open failed: %s", p)
                messagebox.showerror("Cannot open file", f"{p.name}\n\n{exc}")
                continue
            iid = str(id(sd))
            self.docs.append(sd)
            self.by_iid[iid] = sd
            self.tree.insert("", "end", iid=iid, values=self._row(sd))
            added += 1
            self.tree.selection_set(iid)
        msg = f"Added {added} file(s)."
        if skipped:
            msg += f"  Skipped unsupported: {', '.join(skipped[:3])}{'...' if len(skipped) > 3 else ''}"
        self.set_status(msg)

    @staticmethod
    def _row(sd):
        return (sd.name, sd.path.suffix.upper().lstrip("."), human_size(sd.size), len(sd.doc),
                sd.nature(), "Yes" if sd.was_encrypted else "No")

    def _refresh_row(self, sd):
        iid = str(id(sd))
        if iid in self.by_iid:
            self.tree.item(iid, values=self._row(sd))
        self._show_props()

    def _show_props(self):
        self.props.configure(state="normal")
        self.props.delete("1.0", "end")
        self.props.insert("1.0", self.sd.describe() if self.sd else "No file selected.")
        self.props.configure(state="disabled")

    def _on_select(self, _e=None):
        sel = self.tree.selection()
        self.sd = self.by_iid.get(sel[0]) if sel else None
        self.pno = 0
        self._show_props()
        self.render_page()

    def cmd_remove_file(self):
        if self.guard() or not self.sd:
            return
        iid = str(id(self.sd))
        self.tree.delete(iid)
        self.docs.remove(self.sd)
        self.by_iid.pop(iid, None)
        self.sd = None
        self._on_select()

    def cmd_clear(self):
        if self.guard():
            return
        for iid in list(self.by_iid):
            self.tree.delete(iid)
        self.docs.clear()
        self.by_iid.clear()
        self.sd = None
        self._on_select()

    def cmd_move_file(self, delta):
        sel = self.tree.selection()
        if not sel:
            return
        idx = self.tree.index(sel[0]) + delta
        if 0 <= idx < len(self.docs):
            self.tree.move(sel[0], "", idx)
            self._sync_order()

    def _sync_order(self):
        self.docs = [self.by_iid[i] for i in self.tree.get_children()]

    def _tree_press(self, e):
        self._drag_iid = self.tree.identify_row(e.y) or None

    def _tree_drag(self, e):
        if self._drag_iid:
            target = self.tree.identify_row(e.y)
            if target and target != self._drag_iid:
                self.tree.move(self._drag_iid, "", self.tree.index(target))

    def _tree_release(self, _e):
        if self._drag_iid:
            self._sync_order()
        self._drag_iid = None

    # -------------------------------------------------------------- preview
    def _pick_redact(self):
        self._select_tool("Redact")

    def _select_tool(self, name):
        if not self.guard():
            self.tool.set(name)
            self._on_tool()

    def _on_tool(self, *_):
        colors = ctk.ThemeManager.theme["CTkButton"]
        for name, button in self.tool_buttons.items():
            button.configure(fg_color=colors["fg_color"] if name == self.tool.get() else "gray45")
        hints = {SCROLL_TOOL: "Drag to scroll the page. Ctrl + wheel to zoom.",
                 "Redact": "Drag a box over the area to hide. Boxes stay red until you press 'Apply redactions'. Right-click a box to remove it.",
                 "Crop": "Drag the area you want to KEEP on this page.",
                 "Comment": "Click (or drag a box) where the comment should appear.",
                 "OCR region": "Drag around text in a scanned image; the text is read and copied to the clipboard."}
        self.hint.configure(text=hints[self.tool.get()])
        self.canvas.configure(cursor="fleur" if self.tool.get() == SCROLL_TOOL else "crosshair")
        if self.tool.get() == "Redact":
            self.set_status("Redact tool ON - drag a box over the area to hide, then press 'Apply redactions'.")

    def _on_canvas_resize(self, _e):
        if self.fit_var.get() and self.sd:
            if self._resize_job:
                self.after_cancel(self._resize_job)
            self._resize_job = self.after(180, self.render_page)

    def render_page(self):
        self._preview_dirty = self.busy
        if self.busy:
            return
        self.canvas.delete("all")
        if not self.sd or not len(self.sd.doc):
            self.page_lbl.configure(text="Page - / -")
            return
        self.pno = max(0, min(self.pno, len(self.sd.doc) - 1))
        page = self.sd.doc[self.pno]
        cw = max(self.canvas.winfo_width(), 200)
        z = (cw - 24) / page.rect.width if self.fit_var.get() else self._zoom
        z = max(0.1, min(z, 6.0))
        while page.rect.width * page.rect.height * z * z > 40e6 and z > 0.1:   # memory guard
            z *= 0.8
        self._zoom = z
        pix = page.get_pixmap(matrix=fitz.Matrix(z, z), alpha=False)
        self._photo = ImageTk.PhotoImage(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
        ox = max(0, (cw - pix.width) // 2)
        self._off = (ox, 8)
        self.canvas.create_image(ox, 8, anchor="nw", image=self._photo)
        self.canvas.configure(scrollregion=(0, 0, max(cw, pix.width + 2 * ox), pix.height + 16))
        self.page_lbl.configure(text=f"Page {self.pno + 1} / {len(self.sd.doc)}")
        self.zoom_lbl.configure(text=f"{int(z * 100)}%")
        self._draw_marks()

    def _draw_marks(self):
        self.canvas.delete("mark")
        if not self.sd:
            return
        z, (ox, oy) = self._zoom, self._off
        for r in self.sd.pending.get(self.pno, []):
            self.canvas.create_rectangle(r.x0 * z + ox, r.y0 * z + oy, r.x1 * z + ox, r.y1 * z + oy,
                                         outline="#e11d48", width=2, dash=(5, 2), tags="mark", **self._mark_fill)

    def goto(self, n):
        if self.sd and 0 <= n < len(self.sd.doc) and not self.busy:
            self.pno = n
            self.render_page()
            self.canvas.yview_moveto(0)

    def _goto_entry(self):
        try:
            self.goto(int(self.goto_entry.get()) - 1)
        except ValueError:
            pass

    def cmd_zoom(self, factor):
        self.fit_var.set(False)
        self._zoom = max(0.1, min(self._zoom * factor, 6.0))
        self.render_page()

    def _on_wheel(self, e, direction=None):
        d = direction if direction is not None else (1 if e.delta > 0 else -1)
        if e.state & 0x4:                                  # Ctrl held -> zoom
            self.cmd_zoom(1.15 if d > 0 else 0.87)
        else:
            self.canvas.yview_scroll(-d * 3, "units")

    # --- mouse interaction on the page
    def _cxy(self, e):
        return self.canvas.canvasx(e.x), self.canvas.canvasy(e.y)

    def _to_page_rect(self, a, b):
        z, (ox, oy) = self._zoom, self._off
        r = fitz.Rect((min(a[0], b[0]) - ox) / z, (min(a[1], b[1]) - oy) / z,
                      (max(a[0], b[0]) - ox) / z, (max(a[1], b[1]) - oy) / z)
        return r & self.sd.doc[self.pno].rect

    def _on_press(self, e):
        if not self.sd or self.busy:
            return
        self._drag = self._cxy(e)
        if self.tool.get() == SCROLL_TOOL:
            self.canvas.scan_mark(e.x, e.y)

    def _on_motion(self, e):
        if not self._drag:
            return
        tool = self.tool.get()
        if tool == SCROLL_TOOL:
            self.canvas.scan_dragto(e.x, e.y, gain=1)
            return
        x0, y0 = self._drag
        x1, y1 = self._cxy(e)
        self.canvas.delete("rubber")
        self.canvas.create_rectangle(x0, y0, x1, y1, outline=TOOL_COLOR[tool], width=2, dash=(4, 3), tags="rubber")

    def _on_release(self, e):
        start, self._drag = self._drag, None
        self.canvas.delete("rubber")
        tool = self.tool.get()
        if not start or not self.sd or tool == SCROLL_TOOL or self.busy:
            return
        end = self._cxy(e)
        click = abs(end[0] - start[0]) < 5 and abs(end[1] - start[1]) < 5
        if tool == "Comment" and click:
            z, (ox, oy) = self._zoom, self._off
            px, py = (start[0] - ox) / z, (start[1] - oy) / z
            rect = fitz.Rect(px, py, px + 190, py + 56) & self.sd.doc[self.pno].rect
        else:
            rect = self._to_page_rect(start, end)
        if click and tool != "Comment" or rect.is_empty:
            return
        {"Redact": self._do_mark, "Crop": self._do_crop, "Comment": self._do_comment,
         "OCR region": self._do_ocr_region}[tool](rect)

    def _on_right_click(self, e):
        if not self.sd:
            return
        z, (ox, oy) = self._zoom, self._off
        cx, cy = self._cxy(e)
        p = fitz.Point((cx - ox) / z, (cy - oy) / z)
        marks = self.sd.pending.get(self.pno, [])
        for r in list(marks):
            if p in r:
                marks.remove(r)
                self._draw_marks()
                self.set_status("Redaction mark removed.")
                break

    def _do_mark(self, rect):
        if self.all_pages_var.get():                       # same area on every page (stamps, headers, ID boxes)
            for pno in range(len(self.sd.doc)):
                r = rect & self.sd.doc[pno].rect
                if not r.is_empty:
                    self.sd.pending.setdefault(pno, []).append(r)
        else:
            self.sd.pending.setdefault(self.pno, []).append(rect)
        self._draw_marks()
        n = sum(len(v) for v in self.sd.pending.values())
        self.set_status(f"{n} area(s) marked. Press 'Apply redactions' to permanently remove them.")

    def _do_crop(self, rect):
        if rect.width < 10 or rect.height < 10:
            return
        if messagebox.askyesno("Crop page", "Crop this page to the selected area?\n"
                                            "(Crop only changes the visible area - use Redact to destroy sensitive data.)"):
            page = self.sd.doc[self.pno]
            self.sd.snapshot()
            page.set_cropbox(rect * page.derotation_matrix)
            self.sd.pending.pop(self.pno, None)
            self.render_page()
            self._refresh_row(self.sd)

    def _do_comment(self, rect):
        txt = self.ask_text("Add comment", "Comment text (appears as a note on the page):")
        if txt and txt.strip():
            self.sd.snapshot()
            self.sd.doc[self.pno].add_freetext_annot(rect, txt.strip(), fontsize=10,
                                                     text_color=(0.7, 0, 0), fill_color=(1, 1, 0.75))
            self.render_page()
            self._refresh_row(self.sd)

    def _do_ocr_region(self, rect):
        self._extract_job(self.sd, [self.pno], rect, "Text from selected region")

    # ----------------------------------------------------------- page edits
    def cmd_delete_page(self):
        if self.guard() or not self.sd:
            return
        if len(self.sd.doc) <= 1:
            messagebox.showinfo("Delete page", "This is the only page. Use 'Remove' to take the file off the list.")
            return
        if messagebox.askyesno("Delete page", f"Delete page {self.pno + 1} of '{self.sd.name}'?"):
            self.sd.snapshot()
            self.sd.doc.delete_page(self.pno)
            self.sd.pending.clear()
            self.pno = min(self.pno, len(self.sd.doc) - 1)
            self.render_page()
            self._refresh_row(self.sd)

    def cmd_rotate(self):
        if self.guard() or not self.sd:
            return
        self.sd.snapshot()
        pg = self.sd.doc[self.pno]
        pg.set_rotation((pg.rotation + 90) % 360)
        self.sd.pending.pop(self.pno, None)
        self.render_page()

    def cmd_move_page(self, delta):
        if self.guard() or not self.sd:
            return
        n, p = len(self.sd.doc), self.pno
        q = p + delta
        if not 0 <= q < n:
            return
        self.sd.snapshot()
        self.sd.doc.move_page(p, q if delta < 0 else (q + 1 if q + 1 < n else -1))
        self.sd.pending.clear()
        self.pno = q
        self.render_page()

    def cmd_undo(self):
        if self.guard() or not self.sd:
            return
        if self.sd.undo():
            self.pno = min(self.pno, len(self.sd.doc) - 1)
            self.render_page()
            self._refresh_row(self.sd)
            self.set_status("Undone.")
        else:
            self.set_status("Nothing to undo.")

    # ------------------------------------------------------------- redaction
    def cmd_clear_marks(self):
        if self.sd:
            self.sd.pending.clear()
            self._draw_marks()
            self.set_status("All redaction marks cleared.")

    def _pending_total(self, docs=None):
        return sum(len(v) for sd in (docs or self.docs) for v in sd.pending.values())

    def cmd_apply_redactions(self):
        if self.guard() or not self.sd:
            return
        if not self._pending_total([self.sd]):
            messagebox.showinfo("Redaction", "No areas are marked. Use the Redact tool or Smart redact first.")
            return
        if messagebox.askyesno("Apply redactions", "Permanently remove all marked areas (text and image pixels)?\n"
                                                   "You can still Undo until you export."):
            self.sd.snapshot()
            n = apply_redactions(self.sd)
            self.render_page()
            self._refresh_row(self.sd)
            self.set_status(f"{n} area(s) redacted.")

    def _resolve_pending(self, docs) -> bool:
        """Before exporting: never silently export un-applied redaction marks."""
        with_marks = [sd for sd in docs if sd.pending]
        if not with_marks:
            return True
        ans = messagebox.askyesnocancel("Unapplied redactions",
                                        f"{self._pending_total(with_marks)} marked area(s) have not been applied yet.\n\n"
                                        "Yes = apply them now      No = export without them      Cancel = go back")
        if ans is None:
            return False
        if ans:
            for sd in with_marks:
                sd.snapshot()
                apply_redactions(sd)
            self.render_page()
        return True

    def cmd_smart_redact(self):
        if self.guard() or not self.docs or not self.sd:
            messagebox.showinfo("Smart redaction", "Add and select a file first.")
            return
        dlg = ctk.CTkToplevel(self)
        dlg.title("Smart redaction - find personal information")
        ctk.CTkLabel(dlg, text="Tick what to look for. Matches are only MARKED (red boxes) so you can review them.",
                     wraplength=420, justify="left").pack(padx=16, pady=(14, 6), anchor="w")
        vars_ = {}
        for p in PII_PATTERNS:
            vars_[p.key] = tk.BooleanVar(value=p.key not in ("dob", "voter"))
            ctk.CTkCheckBox(dlg, text=p.label, variable=vars_[p.key]).pack(anchor="w", padx=26, pady=2)
        scope = tk.StringVar(value="Current file (all pages)")
        ctk.CTkOptionMenu(dlg, values=["Current page", "Current file (all pages)", "All files"],
                          variable=scope, width=250).pack(padx=16, pady=(10, 4), anchor="w")
        use_ocr = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(dlg, text="Use OCR on scanned pages / images (slower)", variable=use_ocr).pack(anchor="w", padx=16, pady=4)

        def go():
            keys = {k for k, v in vars_.items() if v.get()}
            sc, ocr = scope.get(), use_ocr.get()
            dlg.destroy()
            if not keys:
                return
            if ocr and not ocr_available():
                messagebox.showwarning("OCR not available", OCR_HELP + "\n\nText-based pages will still be scanned.")
            targets = ([(self.sd, [self.pno])] if sc == "Current page" else
                       [(self.sd, list(range(len(self.sd.doc))))] if sc.startswith("Current file") else
                       [(d, list(range(len(d.doc)))) for d in self.docs])
            lang = self.settings.get("ocr_lang", "eng")

            def work(progress):
                return [(sd, *mark_pii(sd, pages, keys, ocr, lang, progress)) for sd, pages in targets]

            def done(results):
                total, summary = 0, {}
                for sd, found, counts in results:
                    for pno, rects in found.items():
                        cur = sd.pending.setdefault(pno, [])
                        cur.extend(r for r in rects if r not in cur)
                        total += len(rects)
                    for k, v in counts.items():
                        summary[k] = summary.get(k, 0) + v
                self._draw_marks()
                txt = ", ".join(f"{k}: {v}" for k, v in summary.items()) or "nothing found"
                self.set_status(f"Smart redaction marked {total} area(s) ({txt}). Review, then 'Apply redactions'.")
                if not total:
                    messagebox.showinfo("Smart redaction", "No matching personal information was found.")
            self.run_bg(work, done, "Scanning for personal information...")
        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(pady=14)
        ctk.CTkButton(row, text="Find & mark", command=go).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Cancel", fg_color="gray45", command=dlg.destroy).pack(side="left", padx=6)
        self._modal(dlg)

    # ------------------------------------------------------------------- OCR
    def cmd_ocr_lang(self):
        v = self.ask_text("OCR language", "Tesseract language code(s), e.g. eng, hin, eng+hin\n"
                                          "(language packs must be installed):", initial=self.settings.get("ocr_lang", "eng"))
        if v:
            self.settings["ocr_lang"] = v.strip()
            save_settings(self.settings)

    def cmd_ocr_setup(self):
        info = ocr_diagnose()
        if ocr_available() and tesseract_ok():
            messagebox.showinfo("OCR setup / test", info)
            return
        if messagebox.askyesno("OCR setup / test", info + "\n\nLocate tesseract.exe manually now?"):
            f = filedialog.askopenfilename(parent=self, title="Select tesseract.exe",
                                           filetypes=[("Tesseract", "tesseract*"), ("All files", "*.*")])
            if f:
                set_tesseract_path(f)
                self.settings["tesseract_path"] = f
                save_settings(self.settings)
                messagebox.showinfo("OCR setup / test", ocr_diagnose())

    def cmd_extract(self, whole_file):
        if self.guard() or not self.sd:
            return
        pages = list(range(len(self.sd.doc))) if whole_file else [self.pno]
        self._extract_job(self.sd, pages, None, "Extracted text")

    def _extract_job(self, sd, pages, clip, title):
        if self.guard():
            return
        lang = self.settings.get("ocr_lang", "eng")
        needs_ocr = any(not page_has_text(sd.doc[p]) for p in pages)
        if needs_ocr and not ocr_available():
            messagebox.showwarning("OCR not available", OCR_HELP)
            return

        def work(progress):
            parts = []
            for i, p in enumerate(pages, 1):
                progress(f"Reading text - page {p + 1} ({i}/{len(pages)})")
                t = extract_text(sd.doc[p], clip, lang)
                parts.append(t if len(pages) == 1 else f"--- Page {p + 1} ---\n{t}")
            return "\n\n".join(parts)

        def done(text):
            if not text.strip():
                self.set_status("No text found.")
                messagebox.showinfo("Text extraction", "No readable text was found.")
                return
            self.clipboard_clear()
            self.clipboard_append(text)
            self.set_status("Text extracted and copied to the clipboard.")
            self.show_text_window(title, text)
        self.run_bg(work, done, "Reading text...")

    # ------------------------------------------------- output / export tasks
    def cmd_set_password(self):
        a = self.ask_text("Protect output", "Password for saved PDF files (AES-256):", show="*")
        if a:
            b = self.ask_text("Protect output", "Re-enter the password:", show="*")
            if a == b:
                self.out_password = a
                self.set_status("Output PDFs will be password-protected.")
            else:
                messagebox.showerror("Password", "The passwords do not match.")

    def cmd_clear_password(self):
        self.out_password = None
        self.set_status("Output files will be saved WITHOUT a password.")

    def cmd_default_folder(self):
        d = filedialog.askdirectory(parent=self, title="Default output folder",
                                    initialdir=self.settings.get("out_dir") or str(Path.home()))
        if d:
            self.settings["out_dir"] = d
            save_settings(self.settings)

    def choose_output(self, summary: str) -> Optional[Path]:
        """Ask for the folder AND confirm it, as required."""
        folder = filedialog.askdirectory(parent=self, title="Choose the folder for the output file(s)",
                                         initialdir=self.settings.get("out_dir") or str(Path.home()))
        if not folder:
            return None
        pw = "password-protected" if self.out_password else "WITHOUT a password"
        if not messagebox.askyesno("Confirm output location", f"{summary}\nPassword: files will be saved {pw}.\n\n"
                                                              f"Save to:\n{folder}\n\nProceed?"):
            return None
        self.settings["out_dir"] = folder
        save_settings(self.settings)
        return Path(folder)

    def _fmt_for(self, sd=None) -> str:
        v = self.fmt_var.get()
        if v == "PDF":
            return "pdf"
        if v.startswith("JPEG"):
            return "jpeg"
        if v.startswith("PNG"):
            return "png"
        if sd is not None and sd.kind == "image":                     # keep images as images
            return "jpeg" if sd.img_info.get("format") == "JPEG" else "png"
        return "pdf"

    def _opts(self):
        return dict(password=self.out_password, strip_meta=self.strip_var.get(), dpi=self.dpi_var.get())

    def _finish(self, outs, summary=""):
        if not outs:
            return
        self.set_status(summary or f"Saved {len(outs)} file(s) to {outs[0].parent}")
        messagebox.showinfo("Done", "Saved:\n" + "\n".join(p.name for p in outs[:12]) +
                            ("\n..." if len(outs) > 12 else "") + f"\n\nFolder: {outs[0].parent}" +
                            (f"\n\n{summary}" if summary else ""))

    def cmd_export(self, all_files):
        if self.guard() or not self.docs:
            return
        self._sync_order()
        targets = self.docs if all_files else ([self.sd] if self.sd else [])
        if not targets or not self._resolve_pending(targets):
            return
        if len(targets) == 1:
            nm = self.ask_name(f"{targets[0].path.stem}_edited")
            if nm is None:
                return
            names = {id(targets[0]): nm}
        else:
            suf = self.ask_text("Output names", "Text added to the end of each file name (e.g. _edited).\n"
                                                "Leave empty to keep the original names:", initial="_edited")
            if suf is None:
                return
            suf = clean_filename(suf, "") if suf.strip() else ""
            names = {id(sd): f"{sd.path.stem}{suf}" for sd in targets}
        folder = self.choose_output(f"{len(targets)} file(s) will be exported as: {self.fmt_var.get()}")
        if not folder:
            return

        def work(progress):
            outs = []
            for sd in targets:
                progress(f"Exporting {sd.name}...")
                scale = sd.img_scale if sd.kind == "image" and self._fmt_for(sd) != "pdf" else None
                outs += export_document(sd.doc, folder, names[id(sd)], self._fmt_for(sd), scale=scale, **self._opts())
            return outs
        self.run_bg(work, self._finish, "Exporting...")

    def cmd_merge(self):
        if self.guard():
            return
        self._sync_order()
        if len(self.docs) < 2:
            messagebox.showinfo("Merge", "Add at least two files. Merge order = order in the list (use Up/Down or drag).")
            return
        if not self._resolve_pending(self.docs):
            return
        name = self.ask_name("merged", "Name for the merged file (extension is added automatically):")
        if not name:
            return
        folder = self.choose_output(f"{len(self.docs)} files will be merged in list order.")
        if not folder:
            return
        fmt = self._fmt_for(None)

        def work(progress):
            progress("Merging...")
            merged = merge_docs([d.doc for d in self.docs])
            outs = export_document(merged, folder, name.strip() or "merged", fmt, **self._opts())
            merged.close()
            return outs
        self.run_bg(work, self._finish, "Merging...")

    def cmd_split(self):
        if self.guard() or not self.sd:
            return
        if not self._resolve_pending([self.sd]):
            return
        n = len(self.sd.doc)
        r = self.ask_choice("Split", f"'{self.sd.name}' has {n} page(s). How should it be split?",
                            ["Every page", "Page ranges", "Every N pages"],
                            "Ranges (e.g. 1-3,5,8-)  or  N (for 'Every N pages'):", "1-3,4-")
        if not r:
            return
        mode, text = r
        try:
            plan = split_plan(mode, n, text)
        except ValueError as exc:
            messagebox.showerror("Split", str(exc))
            return
        base = self.ask_name(self.sd.path.stem, "Base name for the split files (parts get _part01, _part02 ...):")
        if base is None:
            return
        folder = self.choose_output(f"'{self.sd.name}' will be split into {len(plan)} file(s) named {base}_partNN.")
        if not folder:
            return
        sd, fmt = self.sd, self._fmt_for(self.sd)

        def work(progress):
            outs = []
            for i, pages in enumerate(plan, 1):
                progress(f"Writing part {i}/{len(plan)}")
                part = extract_pages(sd.doc, pages)
                outs += export_document(part, folder, f"{base}_part{i:02d}", fmt, **self._opts())
                part.close()
            return outs
        self.run_bg(work, self._finish, "Splitting...")

    def cmd_compress(self):
        if self.guard() or not self.sd:
            return
        if not self._resolve_pending([self.sd]):
            return
        spec = self.ask_compress()
        if not spec:
            return
        name = self.ask_name(f"{self.sd.path.stem}_compressed")
        if name is None:
            return
        sd = self.sd
        target_bytes = spec.get("target_bytes")
        fmt = "pdf" if target_bytes is not None else self._fmt_for(sd)
        if target_bytes is not None:
            description = f"PDF with a target size of {human_size(target_bytes)}"
        else:
            dpi, quality = spec["compress"]
            description = f"{dpi} DPI (JPEG quality {quality})"
        folder = self.choose_output(f"'{sd.name}' will be compressed using {description} and saved as '{name}'.")
        if not folder:
            return
        opts = self._opts()

        def work(progress):
            return compress_in_process(sd.doc, folder, name, fmt, progress, **spec, **opts)

        def done(outs):
            new = sum(p.stat().st_size for p in outs)
            summary = f"{human_size(sd.size)} to {human_size(new)}"
            if target_bytes is not None:
                if new > target_bytes:
                    summary += f" | Target of {human_size(target_bytes)} could not be reached."
                else:
                    summary += f" | Target of {human_size(target_bytes)} met."
            elif new >= sd.size:
                summary += " | No size reduction."
            self._finish(outs, summary)
        self.run_bg(work, done, "Compressing...")

    # --------------------------------------------------------------- display
    def cmd_theme(self):
        ctk.set_appearance_mode(self.theme_var.get())
        self.after(100, self._style_widgets)
        self._persist()

    def cmd_font(self, n):
        self.fs = n
        self.ui_font.configure(size=n)                      # updates every widget that uses ui_font
        self.menu_font = ("Segoe UI", n)
        self.settings["font_size"] = n
        save_settings(self.settings)
        self._build_menu()
        self._style_widgets()
        self.props.configure(font=("Consolas", max(10, n - 2)))
        for b, text in self._btns:
            b.configure(width=self._bw(text), height=int(n * 2.3))
        for fl in self.flows:
            fl.reflow()

    def cmd_scale(self, pct):
        ctk.set_widget_scaling(pct / 100)
        ctk.set_window_scaling(pct / 100)

    def cmd_color(self, name):
        self.settings["color"] = name
        save_settings(self.settings)
        messagebox.showinfo("Accent style", "Restart the app to apply the new accent colour.")


# ==========================================================================
# 7. SELF-TESTS + ENTRY POINT
# ==========================================================================
def _selftest() -> int:
    ok = True

    def check(name, cond):
        nonlocal ok
        print(("PASS  " if cond else "FAIL  ") + name)
        ok &= bool(cond)

    check("Verhoeff valid", verhoeff_ok("2363") and not verhoeff_ok("2364"))
    check("Luhn valid", luhn_ok("4111 1111 1111 1111") and not luhn_ok("4111 1111 1111 1112"))
    check("clean file name", clean_filename('a/b:c.pdf') == "a_b_c" and clean_filename("  ") == "output")
    check("page ranges", parse_page_ranges("1-2, 4, 6-", 8) == [[0, 1], [3], [5, 6, 7]])
    check("split every N", split_plan("Every N pages", 5, "2") == [[0, 1], [2, 3], [4]])
    for bad in ("0-2", "9", "x", ""):
        try:
            parse_page_ranges(bad, 8)
            check(f"bad range rejected: {bad!r}", False)
        except ValueError:
            check(f"bad range rejected: {bad!r}", True)

    class R:                                       # stand-in for fitz.Rect in the pure test
        def __init__(self, i): self.i = i
    sample = "PAN ABCPE1234F GSTIN 27ABCPE1234F1Z5 IFSC HDFC0001234 Mobile 9876543210 mail a.b@x.com".split()
    hits = find_pii([(R(i), w) for i, w in enumerate(sample)], {p.key for p in PII_PATTERNS})
    found = {h[0] for h in hits}
    check("detects PAN/GST/IFSC/phone/email", {"pan", "gstin", "ifsc", "phone", "email"} <= found)
    check("PAN not matched inside GSTIN", sum(1 for h in hits if h[0] == "pan") == 1)

    if fitz is None:
        print("SKIP  PyMuPDF not installed - document tests skipped")
    else:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = fitz.open()
            for n in range(3):
                pg = src.new_page()
                pg.insert_text((72, 100), f"Page {n + 1} PAN ABCPE1234F GSTIN 27ABCPE1234F1Z5 Acct 123456789012")
            sp = tmp / "in.pdf"
            src.save(str(sp), encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="secret")
            check("encrypted file asks for password", fitz.open(str(sp)).needs_pass)
            sd = load_source(sp, lambda name, i: "secret")
            check("opens with password, flagged as protected", sd.was_encrypted and len(sd.doc) == 3)
            found, counts = mark_pii(sd, [0, 1, 2], {"pan", "gstin", "bank"}, False, "eng")
            check("smart redaction marks items", sum(counts.values()) >= 6)
            sd.pending = found
            apply_redactions(sd)
            check("redacted text is really gone", "ABCPE1234F" not in sd.doc[0].get_text())
            out = export_document(sd.doc, tmp, "plain", "pdf")[0]
            check("saved WITHOUT password", not fitz.open(str(out)).needs_pass)
            out2 = export_document(sd.doc, tmp, "locked", "pdf", password="pw2")[0]
            check("saved WITH password", fitz.open(str(out2)).needs_pass)
            merged = merge_docs([sd.doc, sd.doc])
            check("merge", len(merged) == 6)
            check("split", len(extract_pages(sd.doc, [0, 2])) == 2)
            pngs = export_document(sd.doc, tmp, "img", "png")
            check("pdf -> png (one file per page)", len(pngs) == 3 and all(p.exists() for p in pngs))
            with fitz.open() as scan:
                page = scan.new_page(width=288, height=288)
                pixels = bytes(range(256)) * (1536 * 1536 * 3 // 256)
                pix = fitz.Pixmap(fitz.csRGB, 1536, 1536, pixels, False)
                page.insert_image(page.rect, pixmap=pix)
                page.insert_text((12, 20), "Searchable text")
                baseline = export_document(scan, tmp, "scan", "pdf")[0]
                small = export_document(scan, tmp, "small", "pdf", compress=(72, 50))[0]
                check("scan compression reduces file size", small.stat().st_size < baseline.stat().st_size)
                limit = baseline.stat().st_size - 1
                targeted = export_document(scan, tmp, "target", "pdf", target_bytes=limit)[0]
                check("target size is met", targeted.stat().st_size <= limit)
                with fitz.open(targeted) as result:
                    check("target output preserves searchable text", result[0].get_text().strip() == "Searchable text")
                missed = export_document(scan, tmp, "tiny", "pdf", target_bytes=1)[0]
                check("unreachable target keeps smallest output", 1 < missed.stat().st_size <= small.stat().st_size)
    print("\nALL TESTS PASSED" if ok else "\nSOME TESTS FAILED")
    return 0 if ok else 1


def main() -> int:
    if sys.argv[1:] == ["--compression-worker"]:
        return compression_worker()
    ap = argparse.ArgumentParser(description=APP_NAME)
    ap.add_argument("--selftest", action="store_true", help="run headless tests and exit")
    ap.add_argument("files", nargs="*", help="files to open at start-up")
    args = ap.parse_args()
    if args.selftest:
        return _selftest()
    missing = [n for n, m in (("pymupdf", fitz), ("pillow", Image), ("customtkinter", ctk)) if m is None]
    if missing:
        print("Missing packages:", ", ".join(missing))
        print("Install with:  pip install pymupdf pillow customtkinter tkinterdnd2 pytesseract")
        return 1
    app = App()
    if args.files:
        app.after(300, lambda: app.add_paths(args.files))
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

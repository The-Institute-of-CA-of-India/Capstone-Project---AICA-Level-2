import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import pdfplumber
import pymupdf

from ai_mapper import CODE_META, map_raw_label

UNIT_MULTIPLIERS: Dict[str, float] = {
    "INR Crores": 1.0,
    "INR Lakhs": 0.01,
    "INR Millions": 0.1,
    "INR Thousands": 0.0001,
    "Absolute INR": 1e-7,
}

_OCR_ENGINE = None
_OCR_BACKEND = None

_WIN_OCR_PS1 = r"""
param([string]$ImagePath)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Storage.FileAccessMode, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType = WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function AwaitOp($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}

$file = AwaitOp ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImagePath)) ([Windows.Storage.StorageFile])
$stream = AwaitOp ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = AwaitOp ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = AwaitOp ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) {
    $lang = New-Object Windows.Globalization.Language("en-US")
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
}
$result = AwaitOp ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$words = @()
foreach ($line in $result.Lines) {
    foreach ($word in $line.Words) {
        $r = $word.BoundingRect
        $words += [pscustomobject]@{
            x = [double]$r.X
            y = [double]($r.Y + ($r.Height / 2.0))
            t = [string]$word.Text
        }
    }
}
$stream.Dispose()
$words | ConvertTo-Json -Compress
"""


def _get_ocr_engine():
    global _OCR_ENGINE, _OCR_BACKEND
    if _OCR_BACKEND is not None:
        return _OCR_ENGINE, _OCR_BACKEND

    # 1. RapidOCR v3 with ONNX Runtime (Python <= 3.14)
    if (
        importlib.util.find_spec("rapidocr") is not None
        and importlib.util.find_spec("onnxruntime") is not None
    ):
        from rapidocr import RapidOCR

        _OCR_ENGINE = RapidOCR()
        _OCR_BACKEND = "rapidocr_v3"
        return _OCR_ENGINE, _OCR_BACKEND

    # 2. RapidOCR v3 with OpenVINO (supports Python 3.15 x64 too)
    if (
        importlib.util.find_spec("rapidocr") is not None
        and importlib.util.find_spec("openvino") is not None
    ):
        from rapidocr import EngineType, RapidOCR

        _OCR_ENGINE = RapidOCR(
            params={
                "Det.engine_type": EngineType.OPENVINO,
                "Cls.engine_type": EngineType.OPENVINO,
                "Rec.engine_type": EngineType.OPENVINO,
            }
        )
        _OCR_BACKEND = "rapidocr_v3"
        return _OCR_ENGINE, _OCR_BACKEND

    # 3. Legacy rapidocr-onnxruntime
    if importlib.util.find_spec("rapidocr_onnxruntime") is not None:
        from rapidocr_onnxruntime import RapidOCR

        _OCR_ENGINE = RapidOCR()
        _OCR_BACKEND = "rapidocr_legacy"
        return _OCR_ENGINE, _OCR_BACKEND

    # 4. Windows 10/11 built-in native offline OCR (zero pip dependencies)
    if sys.platform == "win32":
        _OCR_ENGINE = None
        _OCR_BACKEND = "windows_native"
        return _OCR_ENGINE, _OCR_BACKEND

    raise RuntimeError(
        "No offline OCR engine available. Install `pip install rapidocr openvino` (or `onnxruntime` on Python <= 3.14)."
    )


def _run_windows_native_ocr(img_bytes: bytes) -> List[Tuple[float, float, str]]:
    """Invokes Windows 10/11 built-in Windows.Media.Ocr engine completely offline."""
    img_path = None
    ps_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf_img:
            tf_img.write(img_bytes)
            img_path = tf_img.name
        with tempfile.NamedTemporaryFile(mode="w", suffix=".ps1", delete=False, encoding="utf-8") as tf_ps:
            tf_ps.write(_WIN_OCR_PS1)
            ps_path = tf_ps.name

        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                ps_path,
                "-ImagePath",
                img_path,
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        out = (proc.stdout or "").strip()
        if proc.returncode != 0 or not out:
            return []
        parsed = json.loads(out)
        if isinstance(parsed, dict):
            parsed = [parsed]
        items: List[Tuple[float, float, str]] = []
        for w in parsed:
            txt = str(w.get("t", "")).strip()
            if txt:
                items.append((float(w.get("x", 0.0)), float(w.get("y", 0.0)), txt))
        return items
    finally:
        for p in (img_path, ps_path):
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass


def parse_indian_number(token: str) -> Optional[float]:
    """Parses accounting strings like (1,23,456.78) or 450.25 into float."""
    if not token:
        return None
    s = str(token).strip().replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
    if s in {"-", "--", "nil", "Nil", "NIL", ""}:
        return 0.0
    if re.search(r"[A-Za-z]", s) or s.count(".") > 1 or "/" in s:
        return None
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()
    elif s.startswith("-"):
        negative = True
        s = s[1:].strip()
    s = s.replace(",", "").replace(" ", "").replace("₹", "").replace("Rs.", "")
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        return None
    val = float(s)
    return -val if negative else val


def detect_unit_from_text(text: str) -> str:
    head = text[:1800].lower()
    if re.search(r"in\s*(?:₹|rs\.?|inr)?\s*crore|crores|₹\s*crore", head):
        return "INR Crores"
    if re.search(r"in\s*(?:₹|rs\.?|inr)?\s*lakh|lakhs|lacs|₹\s*lakh", head):
        return "INR Lakhs"
    if re.search(r"in\s*(?:₹|rs\.?|inr)?\s*million|millions", head):
        return "INR Millions"
    if re.search(r"in\s*(?:₹|rs\.?|inr)?\s*thousand|thousands", head):
        return "INR Thousands"
    return "INR Crores"


def extract_years_from_text(text: str) -> List[str]:
    """Finds fiscal years like 'March 31, 2025' -> 'FY25' in left-to-right header order."""
    head = text[:1600]
    found: List[str] = []
    matches = re.findall(
        r"(?:31[\s\./-]*(?:mar(?:ch)?|03)[\s\.,/-]*|mar(?:ch)?[\s\.]*31[\s,\.]*|fy[\s-]*)(20\d{2}|\d{2})\b",
        head,
        flags=re.IGNORECASE,
    )
    for m in matches:
        yr = m[-2:]
        fy = f"FY{yr}"
        if fy not in found:
            found.append(fy)
    if not found:
        for yr in re.findall(r"\b20([12]\d)\b", head):
            fy = f"FY{yr}"
            if fy not in found:
                found.append(fy)
    return found[:2]


def detect_pdf_profile(pdf_bytes: bytes) -> Dict:
    """Fast scan of an Annual Report to detect digital vs scanned and locate BS/PL/CF pages."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    total_pages = len(doc)
    sample_indices = list(range(min(total_pages, 12)))
    if total_pages > 20:
        sample_indices += [total_pages // 2, total_pages // 2 + 1, total_pages - 2]
    text_lengths = [len(doc[i].get_text("text").strip()) for i in set(sample_indices)]
    is_scanned = (sum(1 for l in text_lengths if l < 45) / max(len(text_lengths), 1)) > 0.65

    candidates = {
        "Consolidated": {"BS": [], "PL": [], "CF": []},
        "Standalone": {"BS": [], "PL": [], "CF": []},
    }
    detected_unit = "INR Crores"
    unit_found = False

    if not is_scanned:
        for idx in range(total_pages):
            txt = doc[idx].get_text("text")
            if len(txt.strip()) < 80:
                continue
            top = txt[:900].lower()
            full_low = txt.lower()

            if top.count("....") > 3 or "table of contents" in top:
                continue

            is_cons = "consolidated" in top
            is_stand = "standalone" in top
            basis = "Consolidated" if is_cons else ("Standalone" if is_stand else "Consolidated")

            if ("balance sheet" in top) and (
                "non-current assets" in full_low
                or "equity and liabilities" in full_low
                or "total assets" in full_low
            ):
                candidates[basis]["BS"].append(idx + 1)
                if not unit_found:
                    detected_unit = detect_unit_from_text(txt)
                    unit_found = True

            if (
                "statement of profit and loss" in top or "statement of profit & loss" in top
            ) and ("revenue from operations" in full_low or "profit before tax" in full_low):
                candidates[basis]["PL"].append(idx + 1)
                if not unit_found:
                    detected_unit = detect_unit_from_text(txt)
                    unit_found = True

            if (
                "cash flow" in top or "cash flows" in top
            ) and ("operating activities" in full_low or "investing activities" in full_low):
                candidates[basis]["CF"].append(idx + 1)

    doc.close()

    for b in candidates:
        for s in candidates[b]:
            if len(candidates[b][s]) > 2:
                candidates[b][s] = candidates[b][s][:2]

    has_consolidated = any(candidates["Consolidated"].values())
    has_standalone = any(candidates["Standalone"].values())

    return {
        "total_pages": total_pages,
        "is_scanned": is_scanned,
        "detected_unit": detected_unit,
        "candidates": candidates,
        "has_consolidated": has_consolidated,
        "has_standalone": has_standalone,
    }


def _ocr_page_to_rows(page: pymupdf.Page) -> Tuple[str, List[List[str]]]:
    """Renders scanned page at 220 DPI and reconstructs tabular rows via Y-coordinate clustering."""
    ocr, backend = _get_ocr_engine()
    pix = page.get_pixmap(dpi=220)
    img_bytes = pix.tobytes("png")

    items: List[Tuple[float, float, str]] = []
    if backend == "rapidocr_v3":
        output = ocr(img_bytes)
        if output is None or getattr(output, "boxes", None) is None or getattr(output, "txts", None) is None:
            return "", []
        boxes = output.boxes.tolist() if hasattr(output.boxes, "tolist") else output.boxes
        for box, text in zip(boxes, output.txts):
            xs = [pt[0] for pt in box]
            ys = [pt[1] for pt in box]
            items.append((min(xs), sum(ys) / 4.0, str(text).strip()))
    elif backend == "rapidocr_legacy":
        result, _ = ocr(img_bytes)
        if not result:
            return "", []
        for box, text, _score in result:
            xs = [pt[0] for pt in box]
            ys = [pt[1] for pt in box]
            items.append((min(xs), sum(ys) / 4.0, str(text).strip()))
    elif backend == "windows_native":
        items = _run_windows_native_ocr(img_bytes)
        if not items:
            return "", []

    items.sort(key=lambda x: (x[1], x[0]))
    rows_grouped: List[List[Tuple[float, float, str]]] = []
    y_tol = 16.0
    for x, y, txt in items:
        if not rows_grouped or abs(y - rows_grouped[-1][0][1]) > y_tol:
            rows_grouped.append([(x, y, txt)])
        else:
            rows_grouped[-1].append((x, y, txt))

    clean_rows: List[List[str]] = []
    raw_lines: List[str] = []
    for grp in rows_grouped:
        sorted_cells = sorted(grp, key=lambda t: t[0])
        # For word-level Windows OCR, group adjacent words into text/number cells while splitting wide column gaps
        if backend == "windows_native":
            cells: List[str] = []
            prev_x = None
            buf: List[str] = []
            for x, _y, txt in sorted_cells:
                if prev_x is not None and (x - prev_x) > 95.0 and buf:
                    cells.append(" ".join(buf))
                    buf = [txt]
                else:
                    buf.append(txt)
                prev_x = x + len(txt) * 10.0
            if buf:
                cells.append(" ".join(buf))
        else:
            cells = [c[2] for c in sorted_cells]
        clean_rows.append(cells)
        raw_lines.append("  ".join(cells))
    return "\n".join(raw_lines), clean_rows


def _extract_digital_rows(page: pymupdf.Page, pdf_bytes: bytes, page_idx: int) -> Tuple[str, List[List[str]]]:
    text = page.get_text("text")
    rows: List[List[str]] = []

    try:
        tf = page.find_tables()
        for tbl in tf.tables:
            for r in tbl.extract():
                cleaned = [str(c).replace("\n", " ").strip() if c else "" for c in r]
                if any(cleaned):
                    rows.append(cleaned)
    except Exception:
        pass

    if len(rows) < 6:
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                p = pdf.pages[page_idx]
                for tbl in p.extract_tables() or []:
                    for r in tbl:
                        cleaned = [str(c).replace("\n", " ").strip() if c else "" for c in r]
                        if any(cleaned):
                            rows.append(cleaned)
        except Exception:
            pass

    if len(rows) < 6:
        for line in text.splitlines():
            parts = re.split(r"\s{2,}", line.strip())
            if len(parts) >= 2:
                rows.append(parts)

    return text, rows


def _classify_statement_page(text: str, default_stmt: str = "BS") -> str:
    low = text[:1200].lower()
    if "cash flow" in low or "operating activities" in low:
        return "CF"
    if "profit and loss" in low or "profit & loss" in low or "revenue from operations" in low:
        return "PL"
    if "balance sheet" in low or "equity and liabilities" in low or "non-current assets" in low:
        return "BS"
    return default_stmt


def _parse_rows_to_records(
    rows: List[List[str]],
    statement: str,
    years: List[str],
    multiplier: float,
    label_memory: Optional[Dict],
) -> List[Dict]:
    records: List[Dict] = []
    section_hint = ""
    y1 = years[0] if len(years) >= 1 else "FY_Curr"
    y2 = years[1] if len(years) >= 2 else None

    for row in rows:
        non_empty = [c.strip() for c in row if c and str(c).strip()]
        if len(non_empty) < 2:
            if non_empty:
                low_head = non_empty[0].lower()
                if "non-current" in low_head or "non current" in low_head:
                    section_hint = "non current"
                elif "current" in low_head:
                    section_hint = "current"
            continue

        numeric_vals: List[float] = []
        label_parts: List[str] = []
        for cell in non_empty:
            val = parse_indian_number(cell)
            if val is not None:
                numeric_vals.append(val)
            else:
                label_parts.append(cell)

        label = " ".join(label_parts).strip()
        if not label:
            continue

        low_lbl = label.lower()
        if "non-current" in low_lbl or "non current" in low_lbl:
            section_hint = "non current"
        elif low_lbl.startswith("current "):
            section_hint = "current"

        if not numeric_vals:
            continue

        if len(numeric_vals) >= 3 and abs(numeric_vals[0]) < 100 and float(numeric_vals[0]).is_integer():
            numeric_vals = numeric_vals[1:]

        curr_val = numeric_vals[0] * multiplier
        prev_val = numeric_vals[1] * multiplier if len(numeric_vals) >= 2 else None

        code, conf = map_raw_label(label, statement, section_hint, label_memory)
        if code == "UNMAPPED":
            continue

        records.append(
            {
                "statement": statement,
                "canonical_code": code,
                "standard_name": CODE_META[code]["label"],
                "raw_label": label,
                "confidence": conf,
                "year_curr": y1,
                "val_curr": round(curr_val, 2),
                "year_prev": y2,
                "val_prev": round(prev_val, 2) if prev_val is not None else np.nan,
            }
        )
    return records


def parse_page_range_string(page_str: str, max_pages: int) -> List[int]:
    """Converts '142-148, 151' into sorted 1-based page numbers."""
    pages: List[int] = []
    for part in page_str.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            bounds = part.split("-", 1)
            try:
                start, end = int(bounds[0]), int(bounds[1])
                for p in range(max(1, start), min(max_pages, end) + 1):
                    if p not in pages:
                        pages.append(p)
            except ValueError:
                continue
        else:
            try:
                p = int(part)
                if 1 <= p <= max_pages and p not in pages:
                    pages.append(p)
            except ValueError:
                continue
    return sorted(pages)


def extract_financials_from_pdf(
    pdf_bytes: bytes,
    preferred_basis: str = "Consolidated",
    unit_override: Optional[str] = None,
    manual_pages: Optional[str] = None,
    force_ocr: bool = False,
    label_memory: Optional[Dict] = None,
    fallback_year: str = "FY25",
) -> Tuple[pd.DataFrame, Dict]:
    """Extracts and maps BS, P&L, and CF line items from one PDF into a clean review DataFrame."""
    profile = detect_pdf_profile(pdf_bytes)
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    total_pages = len(doc)

    page_plan: List[Tuple[int, str]] = []
    if manual_pages and manual_pages.strip():
        for p in parse_page_range_string(manual_pages, total_pages):
            page_plan.append((p, "AUTO"))
    elif not profile["is_scanned"] and not force_ocr:
        basis_bucket = profile["candidates"].get(preferred_basis, {})
        if not any(basis_bucket.values()):
            alt = "Standalone" if preferred_basis == "Consolidated" else "Consolidated"
            basis_bucket = profile["candidates"].get(alt, {})
        for stmt in ["BS", "PL", "CF"]:
            for p in basis_bucket.get(stmt, []):
                page_plan.append((p, stmt))
        if not page_plan and total_pages <= 12:
            page_plan = [(i + 1, "AUTO") for i in range(total_pages)]
    else:
        limit = min(total_pages, 8)
        page_plan = [(i + 1, "AUTO") for i in range(limit)]

    unit_used = unit_override or profile["detected_unit"] or "INR Crores"
    multiplier = UNIT_MULTIPLIERS.get(unit_used, 1.0)

    all_records: List[Dict] = []
    detected_years_global: List[str] = []
    used_ocr = False

    for page_no, stmt_hint in page_plan:
        page = doc[page_no - 1]
        raw_txt = page.get_text("text").strip()
        if force_ocr or len(raw_txt) < 45:
            used_ocr = True
            text, rows = _ocr_page_to_rows(page)
        else:
            text, rows = _extract_digital_rows(page, pdf_bytes, page_no - 1)

        if not rows:
            continue

        if unit_override is None:
            page_unit = detect_unit_from_text(text)
            multiplier = UNIT_MULTIPLIERS.get(page_unit, multiplier)
            unit_used = page_unit

        years = extract_years_from_text(text)
        if not years:
            years = detected_years_global or [fallback_year]
        else:
            detected_years_global = years

        stmt = _classify_statement_page(text) if stmt_hint == "AUTO" else stmt_hint
        recs = _parse_rows_to_records(rows, stmt, years, multiplier, label_memory)
        all_records.extend(recs)

    doc.close()

    if not all_records:
        return pd.DataFrame(), {
            "pages_parsed": [p for p, _ in page_plan],
            "unit_used": unit_used,
            "used_ocr": used_ocr,
            "years": detected_years_global,
            "profile": profile,
        }

    raw_df = pd.DataFrame(all_records)
    raw_df = (
        raw_df.sort_values("confidence", ascending=False)
        .drop_duplicates(subset=["canonical_code"], keep="first")
        .reset_index(drop=True)
    )

    y_curr = raw_df["year_curr"].dropna().iloc[0]
    y_prev_series = raw_df["year_prev"].dropna()
    y_prev = y_prev_series.iloc[0] if not y_prev_series.empty else None

    out = raw_df[["statement", "canonical_code", "standard_name", "raw_label", "confidence"]].copy()
    if y_prev and y_prev != y_curr:
        out[y_prev] = raw_df["val_prev"]
    out[y_curr] = raw_df["val_curr"]

    meta = {
        "pages_parsed": [p for p, _ in page_plan],
        "unit_used": unit_used,
        "used_ocr": used_ocr,
        "years": [y for y in [y_prev, y_curr] if y],
        "profile": profile,
    }
    return out, meta


def merge_multi_pdf_extractions(dfs: List[pd.DataFrame]) -> pd.DataFrame:
    """Merges 1 to 5+ extracted PDF DataFrames; newer fiscal reports override comparative columns."""
    valid = [d for d in dfs if d is not None and not d.empty]
    if not valid:
        return pd.DataFrame()

    meta_cols = ["statement", "canonical_code", "standard_name", "raw_label", "confidence"]

    def _latest_yr(d: pd.DataFrame) -> str:
        yr_cols = [c for c in d.columns if c not in meta_cols]
        return max(yr_cols) if yr_cols else "FY00"

    valid.sort(key=_latest_yr)

    merged: Dict[str, Dict] = {}
    all_years: set = set()

    for df in valid:
        yr_cols = [c for c in df.columns if c not in meta_cols]
        all_years.update(yr_cols)
        for _, row in df.iterrows():
            code = row["canonical_code"]
            if code not in merged:
                merged[code] = {
                    "statement": row["statement"],
                    "canonical_code": code,
                    "standard_name": row["standard_name"],
                    "raw_label": row["raw_label"],
                    "confidence": row["confidence"],
                }
            else:
                if float(row["confidence"]) >= float(merged[code]["confidence"]):
                    merged[code]["raw_label"] = row["raw_label"]
                    merged[code]["confidence"] = row["confidence"]
            for yc in yr_cols:
                val = row[yc]
                if pd.notna(val):
                    merged[code][yc] = float(val)

    sorted_years = sorted(all_years)
    rows_list = []
    for code, data in merged.items():
        rec = {k: data[k] for k in meta_cols}
        for yc in sorted_years:
            rec[yc] = data.get(yc, np.nan)
        rows_list.append(rec)

    out = pd.DataFrame(rows_list)
    order_map = {c: i for i, c in enumerate(CODE_META.keys())}
    out["_ord"] = out["canonical_code"].map(lambda x: order_map.get(x, 999))
    out = out.sort_values("_ord").drop(columns=["_ord"]).reset_index(drop=True)
    return out

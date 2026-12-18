"""Offline OCR: Tesseract + PyMuPDF + OpenCV clean-up.  Nothing leaves the computer."""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

try:  # optional HEIC support
    import pillow_heif  # type: ignore

    pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover
    pass

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf", ".tif", ".tiff", ".bmp",
                        ".heic", ".heif", ".webp"}
MAX_PDF_PAGES = 4


class OCRUnavailable(RuntimeError):
    pass


@dataclass
class OCRResult:
    text: str = ""
    pages: int = 0
    images: list = field(default_factory=list)  # PIL images used for preview / rescan
    error: str = ""


def configure(tesseract_path: str | None) -> None:
    import pytesseract

    if tesseract_path:
        pytesseract.pytesseract.tesseract_cmd = tesseract_path


def available_languages() -> str:
    import pytesseract

    try:
        langs = set(pytesseract.get_languages(config=""))
    except Exception as exc:  # tesseract missing
        raise OCRUnavailable(
            "Tesseract OCR is not installed or its path is wrong. Set it in Settings."
        ) from exc
    return "eng+hin" if "hin" in langs else "eng"


def load_images(path: str | Path) -> tuple[list[Image.Image], str]:
    """Return page images and any text embedded in a PDF."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {ext}")
    if ext == ".pdf":
        import fitz

        images, embedded = [], []
        with fitz.open(path) as pdf:
            for i, page in enumerate(pdf):
                if i >= MAX_PDF_PAGES:
                    break
                embedded.append(page.get_text())
                pix = page.get_pixmap(dpi=250)
                images.append(Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB"))
        return images, "\n".join(embedded)
    img = Image.open(path)
    frames = []
    try:
        for i in range(getattr(img, "n_frames", 1)):
            img.seek(i)
            frames.append(ImageOps.exif_transpose(img.copy()).convert("RGB"))
            if i + 1 >= MAX_PDF_PAGES:
                break
    except EOFError:
        pass
    return frames or [img.convert("RGB")], ""


def preprocess(img: Image.Image) -> Image.Image:
    """Grayscale, upscale small scans, denoise, deskew, threshold."""
    import cv2

    arr = np.array(img.convert("L"))
    h, w = arr.shape
    if max(h, w) < 1600:
        scale = 1600 / max(h, w)
        arr = cv2.resize(arr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    arr = cv2.fastNlMeansDenoising(arr, h=10)
    # deskew using the angle of the text pixels
    inv = cv2.bitwise_not(arr)
    thresh = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) > 50:
        angle = cv2.minAreaRect(coords)[-1]
        angle = -(90 + angle) if angle < -45 else -angle
        if angle > 45:
            angle -= 90
        if 0.5 < abs(angle) < 15:
            (hh, ww) = arr.shape
            m = cv2.getRotationMatrix2D((ww // 2, hh // 2), angle, 1.0)
            arr = cv2.warpAffine(arr, m, (ww, hh), flags=cv2.INTER_CUBIC,
                                 borderMode=cv2.BORDER_REPLICATE)
    arr = cv2.adaptiveThreshold(arr, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                cv2.THRESH_BINARY, 31, 15)
    return Image.fromarray(arr)


def ocr_image(img: Image.Image, lang: str) -> str:
    import pytesseract

    raw = pytesseract.image_to_string(img, lang=lang, config="--psm 3")
    cleaned = pytesseract.image_to_string(preprocess(img), lang=lang, config="--psm 3")
    # keep both readings; detection works on the union
    return cleaned + "\n" + raw


def run(path: str | Path, rotate: int = 0, crop: tuple[int, int, int, int] | None = None) -> OCRResult:
    """OCR a file.  rotate/crop are used by the Rescan button."""
    result = OCRResult()
    try:
        images, embedded = load_images(path)
    except Exception as exc:
        result.error = f"Could not open the file: {exc}"
        return result
    if rotate:
        images = [im.rotate(-rotate, expand=True) for im in images]
    if crop and images:
        images[0] = images[0].crop(crop)
    result.images = images
    result.pages = len(images)
    texts = [embedded] if embedded.strip() else []
    try:
        lang = available_languages()
        for im in images:
            texts.append(ocr_image(im, lang))
    except OCRUnavailable as exc:
        result.error = str(exc)
    except Exception as exc:  # unreadable scan
        result.error = f"The scan could not be read: {exc}"
    result.text = "\n".join(texts)
    if not result.error and len(result.text.strip()) < 10:
        result.error = "Very little text could be read. Try Rescan after rotating or cropping."
    return result

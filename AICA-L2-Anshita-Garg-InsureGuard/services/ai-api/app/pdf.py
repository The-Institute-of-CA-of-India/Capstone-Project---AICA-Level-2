"""Upload validation and per-page text extraction with pdfplumber."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

import pdfplumber
from fastapi import UploadFile
from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect
from pdfplumber.utils.exceptions import PdfminerException

from .errors import ApiError

PDF_MAGIC = b"%PDF-"
ACCEPTED_TYPES = {"application/pdf", "application/x-pdf", "application/octet-stream", ""}
CHUNK = 1024 * 1024


@dataclass
class PdfDocument:
    filename: str
    size_bytes: int
    sha256: str
    pages: list[str]  # text of page 1 at index 0

    def as_prompt(self) -> str:
        """Page-marked text for the model. Page numbers are 1-based."""
        return "\n".join(f"=== PAGE {i} ===\n{text}" for i, text in enumerate(self.pages, start=1))

    def meta(self) -> dict:
        return {"filename": self.filename, "pages": len(self.pages), "size_bytes": self.size_bytes, "sha256": self.sha256}


async def read_pdf_upload(upload: UploadFile | None, field: str, max_bytes: int) -> bytes:
    """Read an upload, enforcing type and size before the whole file is in memory."""
    if upload is None or not upload.filename:
        raise ApiError(400, "file_missing", f"Upload a PDF in the '{field}' form field.")
    name = upload.filename
    ctype = (upload.content_type or "").split(";")[0].strip().lower()
    if not name.lower().endswith(".pdf") or ctype not in ACCEPTED_TYPES:
        raise ApiError(415, "unsupported_file_type", f"'{name}' is not a PDF. Upload a .pdf file.")

    data = bytearray()
    while chunk := await upload.read(CHUNK):
        data.extend(chunk)
        if len(data) > max_bytes:
            raise ApiError(413, "file_too_large", f"'{name}' is larger than {max_bytes // (1024 * 1024)} MB.")
    if not data:
        raise ApiError(400, "file_empty", f"'{name}' is empty.")
    if PDF_MAGIC not in bytes(data[:1024]):
        raise ApiError(415, "unsupported_file_type", f"'{name}' does not look like a PDF (no %PDF header).")
    return bytes(data)


def extract_pages(data: bytes, filename: str, max_pages: int) -> PdfDocument:
    """Text of every page. Runs pdfplumber synchronously; call it in a worker thread."""
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) == 0:
                raise ApiError(422, "pdf_unreadable", f"'{filename}' has no pages.")
            if len(pdf.pages) > max_pages:
                raise ApiError(413, "too_many_pages", f"'{filename}' has {len(pdf.pages)} pages; the limit is {max_pages}.")
            pages = [(page.extract_text() or "").strip() for page in pdf.pages]
    except ApiError:
        raise
    except Exception as e:  # pdfminer raises a wide range of errors on damaged files
        # pdfplumber wraps pdfminer errors in PdfminerException(original).
        cause = e.args[0] if isinstance(e, PdfminerException) and e.args else e
        if isinstance(cause, (PDFPasswordIncorrect, PDFEncryptionError)):
            raise ApiError(422, "pdf_encrypted", f"'{filename}' is password-protected. Upload an unlocked copy.")
        raise ApiError(422, "pdf_unreadable", f"'{filename}' could not be read as a PDF.")

    if not any(pages):
        raise ApiError(
            422,
            "pdf_no_text",
            f"'{filename}' has no text layer (it may be a scanned image). Upload a text-based PDF or run OCR first.",
        )
    return PdfDocument(filename=filename, size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), pages=pages)

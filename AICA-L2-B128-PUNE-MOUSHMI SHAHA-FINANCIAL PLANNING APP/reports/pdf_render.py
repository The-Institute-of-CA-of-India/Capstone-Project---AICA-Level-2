"""Show and print a PDF exactly as saved: pages are drawn from the PDF file itself
(pypdfium2), so the screen preview, the printout and the PDF always match."""
from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtPrintSupport import QPrinter


def _to_qimage(page: pdfium.PdfPage, scale: float) -> QImage:
    pil = page.render(scale=scale).to_pil().convert("RGB")
    data = pil.tobytes("raw", "RGB")
    img = QImage(data, pil.width, pil.height, pil.width * 3, QImage.Format.Format_RGB888)
    return img.copy()    # own the pixels (the bytes object goes away)


def page_count(path: Path) -> int:
    doc = pdfium.PdfDocument(str(path))
    try:
        return len(doc)
    finally:
        doc.close()


def render_pages(path: Path, scale: float = 1.4) -> list[QImage]:
    """All pages as images (scale 1 = 72 dpi)."""
    doc = pdfium.PdfDocument(str(path))
    try:
        return [_to_qimage(doc[i], scale) for i in range(len(doc))]
    finally:
        doc.close()


def print_pdf(path: Path, printer: QPrinter, max_dpi: int = 300) -> int:
    """Print every page (or the range chosen in the print dialog).
    Returns the number of pages in one copy."""
    doc = pdfium.PdfDocument(str(path))
    painter = QPainter()
    printed = 0
    copies = 1
    try:
        n = len(doc)
        first, last = 1, n
        if printer.printRange() == QPrinter.PrintRange.PageRange and printer.fromPage() > 0:
            first, last = max(1, printer.fromPage()), min(n, printer.toPage() or n)
        # Most printer drivers make the copies themselves; otherwise repeat the pages here.
        if printer.copyCount() > 1 and not printer.supportsMultipleCopies():
            copies = printer.copyCount()
        grey = printer.colorMode() == QPrinter.ColorMode.GrayScale
        if not painter.begin(printer):
            raise RuntimeError("The printer could not be started. Please check that it is "
                               "switched on, connected and has paper.")
        dpi = min(printer.resolution(), max_dpi)
        pages = [i for _c in range(copies) for i in range(first - 1, last)]
        for i in pages:
            if printed:
                printer.newPage()
            img = _to_qimage(doc[i], dpi / 72.0)
            if grey:
                img = img.convertToFormat(QImage.Format.Format_Grayscale8)
            target = QRectF(painter.viewport())
            # keep the page's shape; centre it on the paper
            ratio = min(target.width() / img.width(), target.height() / img.height())
            w, h = img.width() * ratio, img.height() * ratio
            rect = QRectF(target.x() + (target.width() - w) / 2,
                          target.y() + (target.height() - h) / 2, w, h)
            painter.drawImage(rect, img)
            printed += 1
    finally:
        if painter.isActive():
            painter.end()
        doc.close()
    return printed // copies if printed else 0

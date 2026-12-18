"""Printer support: list printers, remember the preferred printer / copies / colour,
print a PDF (with or without the Windows Print dialog) and confirm what was printed."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from PyQt6.QtGui import QPageLayout, QPageSize
from PyQt6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox, QWidget
from PyQt6.QtCore import Qt

from reports.pdf_render import print_pdf

log = logging.getLogger(__name__)

PRINT_DEFAULTS: dict[str, Any] = {
    "printer": "",        # blank = the Windows default printer
    "copies": 1,
    "color": True,        # False = black & white (saves colour ink)
    "ask": True,          # show the Windows Print dialog every time
}


def printer_names() -> list[str]:
    return [p.printerName() for p in QPrinterInfo.availablePrinters()]


def windows_default_printer() -> str:
    info = QPrinterInfo.defaultPrinter()
    return "" if info.isNull() else info.printerName()


def load_prefs(storage: Any | None) -> dict[str, Any]:
    prefs = dict(PRINT_DEFAULTS)
    if storage is not None:
        try:
            prefs.update(storage.load_settings().get("printing") or {})
        except Exception:      # unreadable settings: just use the defaults
            log.exception("Could not read printer settings")
    return prefs


def chosen_printer(prefs: dict[str, Any]) -> str:
    """The printer to use: the saved choice if it still exists, else Windows' default."""
    names = printer_names()
    if prefs.get("printer") in names:
        return prefs["printer"]
    default = windows_default_printer()
    return default or (names[0] if names else "")


def make_printer(prefs: dict[str, Any] | None = None, name: str | None = None,
                 copies: int | None = None, color: bool | None = None) -> QPrinter:
    """A4 portrait printer set up from the saved preferences (or the values given)."""
    prefs = prefs or dict(PRINT_DEFAULTS)
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    target = name if name is not None else chosen_printer(prefs)
    if target:
        printer.setPrinterName(target)
    printer.setFullPage(True)    # the PDF already has its own margins
    printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    printer.setPageOrientation(QPageLayout.Orientation.Portrait)
    printer.setCopyCount(max(1, int(copies if copies is not None else prefs.get("copies", 1))))
    use_color = prefs.get("color", True) if color is None else color
    printer.setColorMode(QPrinter.ColorMode.Color if use_color
                         else QPrinter.ColorMode.GrayScale)
    return printer


def send_to_printer(parent: QWidget | None, path: Path, printer: QPrinter,
                    confirm: bool = True) -> bool:
    """Print the PDF on *printer* and tell the user where it went. True if printed."""
    if not printer_names() and printer.outputFormat() == QPrinter.OutputFormat.NativeFormat:
        QMessageBox.warning(parent, "No printer",
                            "No printer is installed on this computer.\n\nAdd a printer in "
                            "Windows Settings > Bluetooth & devices > Printers & scanners, or "
                            "use 'Save PDF' instead.")
        return False
    printer.setDocName(path.stem)
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        n = print_pdf(path, printer)
    except Exception as exc:      # printer offline, driver error ...
        QApplication.restoreOverrideCursor()
        log.exception("Printing failed on %s", printer.printerName())
        QMessageBox.critical(parent, "Printing failed",
                             f"The report could not be printed on "
                             f"'{printer.printerName()}'.\n\n{exc}\n\nThe PDF is saved at:\n"
                             f"{path}")
        return False
    QApplication.restoreOverrideCursor()
    copies = printer.copyCount()
    where = printer.printerName() or "the printer"
    if printer.outputFormat() == QPrinter.OutputFormat.PdfFormat:
        where = printer.outputFileName()
    log.info("Printed %s on %s (%d pages, %d copies)", path.name, where, n, copies)
    if confirm:
        pages = n
        QMessageBox.information(
            parent, "Sent to printer",
            f"{pages} page{'s' if pages != 1 else ''}"
            + (f" × {copies} copies" if copies > 1 else "")
            + f" sent to:\n{where}"
            + ("\n(black & white)" if printer.colorMode() == QPrinter.ColorMode.GrayScale
               else "")
            + "\n\nIf nothing comes out, check that the printer is switched on and has paper.")
    return True


def print_with_dialog(parent: QWidget | None, path: Path,
                      prefs: dict[str, Any] | None = None,
                      printer: QPrinter | None = None) -> bool:
    """Show the Windows Print dialog (printer, pages, copies, properties), then print."""
    printer = printer or make_printer(prefs)
    printer.setDocName(path.stem)
    dlg = QPrintDialog(printer, parent)
    dlg.setWindowTitle(f"Print – {path.name}")
    dlg.setOption(QPrintDialog.PrintDialogOption.PrintPageRange, True)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        log.info("Printing cancelled")
        return False
    return send_to_printer(parent, path, printer)


def print_file(parent: QWidget | None, path: Path, storage: Any | None) -> bool:
    """Print using the saved printer settings: with the Windows dialog if 'ask' is on,
    otherwise straight to the chosen printer."""
    prefs = load_prefs(storage)
    if prefs.get("ask", True):
        return print_with_dialog(parent, path, prefs)
    return send_to_printer(parent, path, make_printer(prefs))

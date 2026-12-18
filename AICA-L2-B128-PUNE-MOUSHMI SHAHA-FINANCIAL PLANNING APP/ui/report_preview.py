"""Report Preview window and printing. Both draw the pages of the very same PDF file."""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
from typing import Callable
from pathlib import Path

from PyQt6.QtCore import Qt
from typing import Any

from PyQt6.QtGui import QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import (QApplication, QCheckBox, QDialog, QHBoxLayout,
                             QLabel, QMessageBox, QScrollArea, QSpinBox, QVBoxLayout,
                             QWidget)

from reports.pdf_render import render_pages
from ui.dropdown import DropDown
from ui.printing import (chosen_printer, load_prefs, make_printer, print_file,
                         print_with_dialog, printer_names, send_to_printer)
from ui.base_page import action_button, secondary_button
from ui.dialogs import open_folder

log = logging.getLogger(__name__)


def open_pdf_externally(path: Path) -> None:
    os.startfile(str(path))  # type: ignore[attr-defined]  (Windows only)


class ReportPreviewDialog(QDialog):
    """Pages of the PDF with zoom, Save PDF and Print.

    *pdf* may be a temporary file: then 'Save PDF' (and printing) copies it to *save_to*.
    """

    ZOOMS = [0.6, 0.8, 1.0, 1.2, 1.5, 2.0]

    def __init__(self, pdf: Path, save_to: Path | None = None,
                 parent: QWidget | None = None, title: str = "",
                 storage: Any | None = None) -> None:
        super().__init__(parent)
        self.prefs = load_prefs(storage)
        self.pdf = Path(pdf)
        self.save_to = save_to
        self.saved_path: Path | None = None if save_to else self.pdf
        self.zoom_idx = 2
        self.setWindowTitle(f"Print Preview – {title or self.pdf.stem}")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(980, 820)
        lay = QVBoxLayout(self)

        bar = QHBoxLayout()
        self.btn_print = action_button("Print", "Print now on the printer chosen below "
                                                "(Ctrl+P)")
        self.btn_print.clicked.connect(self.print_report)
        self.btn_setup = secondary_button("Printer Setup…",
                                          "Open the Windows Print dialog: choose pages, "
                                          "paper tray, printer properties")
        self.btn_setup.clicked.connect(self.print_setup)
        self.btn_save = secondary_button("Save PDF", "Save this report in the client's "
                                                     "reports folder")
        self.btn_save.clicked.connect(self.save_pdf)
        self.btn_open = secondary_button("Open in PDF Viewer",
                                         "Open the PDF in your usual PDF program")
        self.btn_open.clicked.connect(lambda: open_pdf_externally(self.pdf))
        self.btn_folder = secondary_button("Open Folder", "Show the folder with the saved PDF")
        self.btn_folder.clicked.connect(self._open_folder)
        zoom_out = secondary_button("–", "Zoom out")
        zoom_out.setFixedWidth(40)
        zoom_out.clicked.connect(lambda: self._zoom(-1))
        zoom_in = secondary_button("+", "Zoom in")
        zoom_in.setFixedWidth(40)
        zoom_in.clicked.connect(lambda: self._zoom(1))
        self.zoom_lbl = QLabel()
        self.zoom_lbl.setMinimumWidth(48)
        self.zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        close = secondary_button("Close", "Close the preview")
        close.clicked.connect(self.accept)
        for w in (self.btn_print, self.btn_setup, self.btn_save, self.btn_open,
                  self.btn_folder):
            bar.addWidget(w)
        bar.addStretch(1)
        for w in (zoom_out, self.zoom_lbl, zoom_in):
            bar.addWidget(w)
        bar.addSpacing(16)
        bar.addWidget(close)
        lay.addLayout(bar)

        # ---- printer choice
        prow = QHBoxLayout()
        prow.addWidget(QLabel("Printer:"))
        self.printer_combo = DropDown()
        self.printer_combo.setMinimumWidth(300)
        self.printer_combo.setToolTip("Printer to use (default set in Settings > Printer)")
        names = printer_names()
        self.printer_combo.addItems(names or ["(no printer installed)"])
        current = chosen_printer(self.prefs)
        if current in names:
            self.printer_combo.setCurrentText(current)
        prow.addWidget(self.printer_combo)
        prow.addSpacing(12)
        prow.addWidget(QLabel("Copies:"))
        self.copies = QSpinBox()
        self.copies.setRange(1, 50)
        self.copies.setValue(int(self.prefs.get("copies", 1)))
        self.copies.setToolTip("Number of copies to print")
        prow.addWidget(self.copies)
        prow.addSpacing(12)
        self.bw = QCheckBox("Black && white")
        self.bw.setChecked(not self.prefs.get("color", True))
        self.bw.setToolTip("Print without colour (saves colour ink)")
        prow.addWidget(self.bw)
        prow.addStretch(1)
        lay.addLayout(prow)
        if not names:
            for w in (self.btn_print, self.btn_setup, self.printer_combo):
                w.setEnabled(False)

        self.info = QLabel()
        self.info.setStyleSheet("color:#5B6B7F;")
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.info)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea{background:#5A6475;border:none;}")
        self.pages_widget = QWidget()
        self.pages_widget.setStyleSheet("background:#5A6475;")
        self.pages_lay = QVBoxLayout(self.pages_widget)
        self.pages_lay.setSpacing(14)
        self.pages_lay.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.scroll.setWidget(self.pages_widget)
        lay.addWidget(self.scroll, 1)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Print), self, self.print_report)
        QShortcut(QKeySequence(QKeySequence.StandardKey.ZoomIn), self, lambda: self._zoom(1))
        QShortcut(QKeySequence(QKeySequence.StandardKey.ZoomOut), self, lambda: self._zoom(-1))
        self.images = render_pages(self.pdf, scale=2.0)
        self._show_pages()
        self._update_info()

    # ------------------------------------------------------------------
    def _show_pages(self) -> None:
        while self.pages_lay.count():
            w = self.pages_lay.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()
        z = self.ZOOMS[self.zoom_idx]
        width = int(595 * 1.33 * z)       # A4 width in points -> screen pixels
        for img in self.images:
            lbl = QLabel()
            lbl.setPixmap(QPixmap.fromImage(img).scaledToWidth(
                width, Qt.TransformationMode.SmoothTransformation))
            lbl.setStyleSheet("background:white;border:1px solid #2B3340;")
            self.pages_lay.addWidget(lbl, 0, Qt.AlignmentFlag.AlignHCenter)
        self.zoom_lbl.setText(f"{int(z * 100)}%")

    def _zoom(self, step: int) -> None:
        new = max(0, min(len(self.ZOOMS) - 1, self.zoom_idx + step))
        if new != self.zoom_idx:
            self.zoom_idx = new
            self._show_pages()

    def _update_info(self) -> None:
        n = len(self.images)
        if self.saved_path:
            self.info.setText(f"{n} page{'s' if n != 1 else ''}   •   Saved as: "
                              f"{self.saved_path}")
        else:
            self.info.setText(f"{n} page{'s' if n != 1 else ''}   •   Not saved yet – click "
                              "'Save PDF' or print to keep a copy in the reports folder.")
        self.btn_save.setEnabled(self.saved_path is None)
        self.btn_folder.setEnabled(self.saved_path is not None)

    def _open_folder(self) -> None:
        if self.saved_path:
            open_folder(self.saved_path.parent)

    # ------------------------------------------------------------------
    def save_pdf(self, quiet: bool = False) -> Path | None:
        if self.saved_path:
            return self.saved_path
        assert self.save_to is not None
        try:
            self.save_to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.pdf, self.save_to)
        except OSError as exc:
            QMessageBox.critical(self, "Could not save", f"The PDF could not be saved:\n{exc}")
            return None
        self.saved_path = self.save_to
        log.info("Report saved: %s", self.save_to)
        self._update_info()
        if not quiet:
            QMessageBox.information(self, "PDF saved", f"Report saved as:\n{self.save_to}")
        return self.saved_path

    def _printer(self) -> Any:
        return make_printer(self.prefs, name=self.printer_combo.currentText(),
                            copies=self.copies.value(), color=not self.bw.isChecked())

    def print_report(self) -> None:
        """Print straight away on the printer chosen in the window."""
        path = self.save_pdf(quiet=True)    # a printed report is always kept as PDF too
        if path and send_to_printer(self, path, self._printer()):
            self.info.setText(self.info.text() + "   •   Sent to printer ✔")

    def print_setup(self) -> None:
        """Windows Print dialog (pages, printer properties), then print."""
        path = self.save_pdf(quiet=True)
        if path and print_with_dialog(self, path, printer=self._printer()):
            self.info.setText(self.info.text() + "   •   Sent to printer ✔")


def produce(parent: QWidget | None, action: str, build: Callable[[Path], Path],
            final_path: Path, title: str = "", storage: Any | None = None) -> Path | None:
    """Make a PDF with *build(path)* and act on it.

    export_pdf -> save to *final_path*;  print -> save and print;
    preview    -> temporary file shown in the preview (saved only if the user asks).
    Returns the saved path (None if only previewed or something failed).
    """
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    tmp: Path | None = None
    try:
        if action == "preview":
            fd, name = tempfile.mkstemp(suffix=".pdf", prefix="sa_preview_")
            os.close(fd)
            tmp = Path(name)
            path = build(tmp)
        else:
            path = build(final_path)
    except Exception as exc:
        QApplication.restoreOverrideCursor()
        log.exception("Report could not be created")
        QMessageBox.critical(parent, "Report not created",
                             f"The report could not be created.\n\n{exc}\n\nDetails are in "
                             "the error log (Settings > Data & Backups).")
        if tmp and tmp.exists():
            tmp.unlink(missing_ok=True)
        return None
    QApplication.restoreOverrideCursor()
    log.info("Report created: %s", path)
    if action == "preview":
        dlg = ReportPreviewDialog(path, save_to=final_path, parent=parent, title=title,
                                  storage=storage)
        dlg.exec()
        saved = dlg.saved_path
        dlg.images.clear()
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        return saved
    if action == "print":
        print_file(parent, path, storage)
        return path
    box = QMessageBox(parent)
    box.setWindowTitle("PDF saved")
    box.setIcon(QMessageBox.Icon.Information)
    box.setText(f"Report saved as:\n{path}")
    b_prev = box.addButton("Print Preview", QMessageBox.ButtonRole.ActionRole)
    b_dir = box.addButton("Open Folder", QMessageBox.ButtonRole.ActionRole)
    box.addButton(QMessageBox.StandardButton.Ok)
    box.exec()
    if box.clickedButton() is b_prev:
        ReportPreviewDialog(path, parent=parent, title=title, storage=storage).exec()
    elif box.clickedButton() is b_dir:
        open_folder(path.parent)
    return path


__all__ = ["ReportPreviewDialog", "print_with_dialog", "make_printer", "open_pdf_externally",
           "produce", "print_file"]
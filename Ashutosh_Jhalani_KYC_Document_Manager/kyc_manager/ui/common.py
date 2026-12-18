"""Shared widgets, styles and helpers for the desktop interface."""
from __future__ import annotations

import io
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QProgressBar, QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..core.detect import display_date, parse_date
from ..core.security import password_problems, password_strength

STYLE = """
QWidget { font-family: 'Segoe UI', 'Noto Sans', Arial; font-size: 10pt; color: #1d2733; }
QMainWindow, QDialog { background: #f5f7fa; }
QListWidget#nav { background: #1f3a5f; color: #e8eef6; border: none; font-size: 10.5pt; }
QListWidget#nav::item { padding: 10px 14px; }
QListWidget#nav::item:selected { background: #2f5d8f; color: white; }
QPushButton { background: #ffffff; border: 1px solid #b9c4d1; border-radius: 4px; padding: 6px 12px; }
QPushButton:hover { background: #eef3f9; }
QPushButton#primary { background: #1f5fa8; color: white; border: 1px solid #1f5fa8; }
QPushButton#primary:hover { background: #2a6fbe; }
QPushButton#danger { color: #a4262c; border-color: #d9a3a6; }
QPushButton:disabled { color: #9aa5b1; }
QLineEdit, QComboBox, QTextEdit, QPlainTextEdit, QSpinBox { background: white; border: 1px solid #b9c4d1;
    border-radius: 4px; padding: 4px 6px; }
QLineEdit:focus, QComboBox:focus { border-color: #1f5fa8; }
QLineEdit[invalid="true"] { border: 1px solid #c62828; background: #fff5f5; }
QTableWidget { background: white; gridline-color: #e3e8ee; selection-background-color: #d6e6f8;
    selection-color: #1d2733; }
QHeaderView::section { background: #e9eef4; padding: 5px; border: none; border-right: 1px solid #d5dde6;
    font-weight: 600; }
QGroupBox { border: 1px solid #d5dde6; border-radius: 6px; margin-top: 14px; background: white; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; font-weight: 600; }
QTabWidget::pane { border: 1px solid #d5dde6; background: white; }
QTabBar::tab { padding: 7px 16px; }
QTabBar::tab:selected { background: white; font-weight: 600; }
QLabel#h1 { font-size: 15pt; font-weight: 600; }
QLabel#muted { color: #5f6b7a; }
QLabel#badge { background: #fde7e9; color: #a4262c; border-radius: 9px; padding: 2px 9px; font-weight: 600; }
QLabel#okbadge { background: #e4f4e7; color: #1e6b33; border-radius: 9px; padding: 2px 9px; font-weight: 600; }
QFrame#card { background: white; border: 1px solid #d5dde6; border-radius: 8px; }
QLabel#cardvalue { font-size: 20pt; font-weight: 600; color: #1f3a5f; }
"""


# ------------------------------------------------------------------ messages
def info(parent, text: str, title: str = "KYC Document Manager") -> None:
    QMessageBox.information(parent, title, text)


def warn(parent, text: str, title: str = "Please check") -> None:
    QMessageBox.warning(parent, title, text)


def error(parent, exc: Exception | str, title: str = "Something went wrong") -> None:
    QMessageBox.critical(parent, title, str(exc))


def confirm(parent, text: str, title: str = "Confirm") -> bool:
    return QMessageBox.question(parent, title, text,
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes


def open_path(path: str | Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


# ------------------------------------------------------------------ background work
class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class Worker(QRunnable):
    """Run a slow function (OCR) off the UI thread."""

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = _Signals()

    def run(self):
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # pragma: no cover
            traceback.print_exc()
            self.signals.failed.emit(str(exc))
        else:
            self.signals.done.emit(result)


def run_async(fn, on_done, on_fail=None, *args, **kwargs) -> Worker:
    w = Worker(fn, *args, **kwargs)
    w.signals.done.connect(on_done)
    if on_fail:
        w.signals.failed.connect(on_fail)
    QThreadPool.globalInstance().start(w)
    return w


def busy(on: bool) -> None:
    if on:
        QApplication.setOverrideCursor(Qt.WaitCursor)
    else:
        QApplication.restoreOverrideCursor()


# ------------------------------------------------------------------ images
def pil_to_pixmap(img, max_w: int = 520, max_h: int = 380) -> QPixmap:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    qimg = QImage.fromData(buf.getvalue())
    return QPixmap.fromImage(qimg).scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def file_thumbnail(path: str | Path, w: int = 90, h: int = 64) -> QPixmap | None:
    path = Path(path)
    try:
        if path.suffix.lower() == ".pdf":
            import fitz

            with fitz.open(path) as pdf:
                pix = pdf[0].get_pixmap(dpi=40)
                qimg = QImage.fromData(pix.tobytes("png"))
        else:
            from PIL import Image

            with Image.open(path) as im:
                im.thumbnail((w * 2, h * 2))
                buf = io.BytesIO()
                im.convert("RGB").save(buf, format="PNG")
                qimg = QImage.fromData(buf.getvalue())
        return QPixmap.fromImage(qimg).scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    except Exception:
        return None


# ------------------------------------------------------------------ small widgets
class DateEdit(QLineEdit):
    """DD/MM/YYYY text box that returns ISO dates."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("DD/MM/YYYY")
        self.setInputMask("")
        self.setMaximumWidth(140)

    def set_iso(self, value: str | None) -> None:
        self.setText(display_date(value) if value else "")

    def iso(self) -> str:
        t = self.text().strip()
        if not t:
            return ""
        d = parse_date(t)
        return d.isoformat() if d else t  # invalid text is passed on so validation can report it


class PasswordBox(QWidget):
    """Password field with rules and a strength meter."""

    def __init__(self, parent=None, show_rules: bool = True):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.Password)
        self.meter = QProgressBar()
        self.meter.setRange(0, 100)
        self.meter.setTextVisible(False)
        self.meter.setFixedHeight(6)
        self.rules = QLabel()
        self.rules.setObjectName("muted")
        self.rules.setWordWrap(True)
        lay.addWidget(self.edit)
        if show_rules:
            lay.addWidget(self.meter)
            lay.addWidget(self.rules)
        self.edit.textChanged.connect(self._update)
        self._update("")

    def _update(self, text: str) -> None:
        problems = password_problems(text)
        score = password_strength(text)
        self.meter.setValue(score)
        color = "#c62828" if score < 50 else ("#f9a825" if score < 80 else "#2e7d32")
        self.meter.setStyleSheet(f"QProgressBar::chunk {{ background: {color}; }}")
        self.rules.setText("Needs: " + ", ".join(problems) if problems else "Strong password ✓")

    def text(self) -> str:
        return self.edit.text()


def badge(text: str, ok: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("okbadge" if ok else "badge")
    lbl.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    return lbl


def stat_card(title: str, value: str) -> tuple[QFrame, QLabel]:
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    t = QLabel(title)
    t.setObjectName("muted")
    v = QLabel(value)
    v.setObjectName("cardvalue")
    lay.addWidget(t)
    lay.addWidget(v)
    return frame, v


def primary(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName("primary")
    return b


def danger(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName("danger")
    return b


def make_table(headers: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def set_rows(table: QTableWidget, rows: list[list], data: list | None = None) -> None:
    table.setRowCount(0)
    table.setSortingEnabled(False)
    for r, values in enumerate(rows):
        table.insertRow(r)
        for c, v in enumerate(values):
            item = QTableWidgetItem("" if v is None else str(v))
            if c == 0 and data is not None:
                item.setData(Qt.UserRole, data[r])
            table.setItem(r, c, item)
    table.resizeColumnsToContents()


def hbox(*widgets, stretch_end: bool = True) -> QHBoxLayout:
    lay = QHBoxLayout()
    for w in widgets:
        if isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    if stretch_end:
        lay.addStretch(1)
    return lay

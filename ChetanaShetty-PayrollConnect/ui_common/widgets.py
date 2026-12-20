"""Reusable Qt widgets: table model, page scaffold, dialogs and pickers."""
from __future__ import annotations

import traceback
from contextlib import contextmanager
from datetime import date
from decimal import Decimal, InvalidOperation

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal, QSortFilterProxyModel
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
                               QTableView, QVBoxLayout, QWidget, QCheckBox, QAbstractItemView)

from core.fy import MONTH_NAMES, fy_label, fy_of
from core.money import inr

# ------------------------------------------------------------------ simple mode
# Set by the main window from the 'ui_mode' setting. In simple mode no reason is asked for edits; the change is
# still written to the audit trail with SIMPLE_REASON.
SIMPLE = False
SIMPLE_REASON = "Edited in simple mode"

# ------------------------------------------------------------------ messages


def info(parent, text: str, title: str = "Payroll Connect") -> None:
    QMessageBox.information(parent, title, text)


def error(parent, text: str, title: str = "Payroll Connect") -> None:
    QMessageBox.critical(parent, title, str(text))


def warn(parent, text: str, title: str = "Payroll Connect") -> None:
    QMessageBox.warning(parent, title, text)


def ask(parent, text: str, title: str = "Please confirm") -> bool:
    return QMessageBox.question(parent, title, text, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.Yes


@contextmanager
def busy():
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


def guarded(fn):
    """Decorator for slots: any exception is shown to the user instead of crashing the app."""
    def wrapper(self, *a, **kw):
        try:
            with busy():
                return fn(self, *a[:fn.__code__.co_argcount - 1], **kw)
        except Exception as exc:  # noqa: BLE001 - shown to the user
            QApplication.restoreOverrideCursor()
            traceback.print_exc()
            error(self, str(exc) or exc.__class__.__name__)
    wrapper.__name__ = fn.__name__
    return wrapper


def button(text: str, slot=None, kind: str | None = None, tip: str = "") -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    if slot:
        b.clicked.connect(slot)
    if tip:
        b.setToolTip(tip)
    return b


def hbox(*widgets, stretch_end: bool = True) -> QHBoxLayout:
    lay = QHBoxLayout()
    for w in widgets:
        if w is None:
            lay.addStretch(1)
        elif isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    if stretch_end:
        lay.addStretch(1)
    return lay


# ------------------------------------------------------------------ table model
class Column:
    def __init__(self, key: str, label: str, kind: str = "text", editable: bool = False, width: int | None = None,
                 fmt=None, tooltip: str = ""):
        self.key, self.label, self.kind, self.editable, self.width = key, label, kind, editable, width
        self.fmt, self.tooltip = fmt, tooltip


class DictTableModel(QAbstractTableModel):
    """Rows are dicts; money columns are Decimal and right-aligned in Indian format."""
    edited = Signal(int, str, object)   # row index, key, new value

    def __init__(self, columns: list[Column], rows: list[dict] | None = None, parent=None):
        super().__init__(parent)
        self.columns = columns
        self.rows = rows or []
        self.row_colors: dict[int, str] = {}
        self.cell_tips: dict[tuple[int, str], str] = {}

    def set_rows(self, rows: list[dict]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.row_colors = {}
        self.cell_tips = {}
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                return self.columns[section].label
            if role == Qt.ToolTipRole:
                return self.columns[section].tooltip or self.columns[section].label
        elif role == Qt.DisplayRole:
            return section + 1
        return None

    def _display(self, col: Column, v):
        if col.fmt:
            return col.fmt(v)
        if v is None:
            return ""
        if col.kind == "money":
            try:
                return inr(Decimal(str(v)))
            except (InvalidOperation, ValueError):
                return str(v)
        if col.kind == "bool":
            return "Yes" if v else "No"
        if isinstance(v, Decimal):
            return f"{v.normalize():f}"
        return str(v)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        col = self.columns[index.column()]
        v = row.get(col.key)
        if role == Qt.DisplayRole:
            return self._display(col, v)
        if role == Qt.EditRole:
            return "" if v is None else str(v)
        if role == Qt.TextAlignmentRole and col.kind in ("money", "number"):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if role == Qt.BackgroundRole:
            c = self.row_colors.get(index.row())
            if c:
                return QBrush(QColor(c))
            if col.editable:
                return QBrush(QColor("#fffdf0"))
        if role == Qt.ToolTipRole:
            return self.cell_tips.get((index.row(), col.key))
        if role == Qt.UserRole:            # sort key
            if col.kind in ("money", "number"):
                try:
                    return float(v or 0)
                except (TypeError, ValueError):
                    return 0.0
            return "" if v is None else str(v)
        return None

    def flags(self, index):
        f = super().flags(index)
        if index.isValid() and self.columns[index.column()].editable:
            f |= Qt.ItemIsEditable
        return f

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or not index.isValid():
            return False
        col = self.columns[index.column()]
        if col.kind in ("money", "number"):
            try:
                value = Decimal(str(value).replace(",", "").strip() or "0")
            except InvalidOperation:
                return False
        self.rows[index.row()][col.key] = value
        self.dataChanged.emit(index, index)
        self.edited.emit(index.row(), col.key, value)
        return True

    def selected_row(self, view: QTableView) -> dict | None:
        idx = view.currentIndex()
        if not idx.isValid():
            return None
        model = view.model()
        if isinstance(model, QSortFilterProxyModel):
            idx = model.mapToSource(idx)
        return self.rows[idx.row()] if 0 <= idx.row() < len(self.rows) else None


def make_table(model: DictTableModel, sortable: bool = True) -> QTableView:
    view = QTableView()
    if sortable:
        proxy = QSortFilterProxyModel(view)
        proxy.setSourceModel(model)
        proxy.setSortRole(Qt.UserRole)
        proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        proxy.setFilterKeyColumn(-1)
        view.setModel(proxy)
        view.setSortingEnabled(True)
        view.sortByColumn(-1, Qt.AscendingOrder)       # keep the model's own order until the user sorts
        view.horizontalHeader().setSortIndicatorShown(False)
        view.horizontalHeader().sectionClicked.connect(
            lambda *_: view.horizontalHeader().setSortIndicatorShown(True))
    else:
        view.setModel(model)
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setSelectionMode(QAbstractItemView.SingleSelection)
    view.verticalHeader().setDefaultSectionSize(26)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    view.horizontalHeader().setStretchLastSection(True)
    for i, c in enumerate(model.columns):
        view.setColumnWidth(i, c.width or max(110 if c.kind == "money" else 130, len(c.label) * 8 + 24))
    view.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed |
                         QAbstractItemView.AnyKeyPressed)
    return view


# ------------------------------------------------------------------ page scaffold
class Page(QWidget):
    """Base class for a navigation page."""
    title = "Page"
    hint = ""

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(22, 16, 22, 16)
        t = QLabel(self.title)
        t.setObjectName("PageTitle")
        self.root.addWidget(t)
        self._hint_label = None
        if self.hint:
            h = QLabel(self.hint)
            h.setObjectName("PageHint")
            h.setWordWrap(True)
            self.root.addWidget(h)
            self._hint_label = h

    def hint_label_text(self, text: str) -> None:
        """Replace the hint shown under the page title."""
        if self._hint_label is not None:
            self._hint_label.setText(text)

    @property
    def repo(self):
        return self.ctx.session.repo

    def refresh(self) -> None:
        """Called whenever the page is shown."""


def card(value: str, label: str) -> QFrame:
    f = QFrame()
    f.setObjectName("Card")
    lay = QVBoxLayout(f)
    v = QLabel(value)
    v.setObjectName("CardValue")
    l = QLabel(label)
    l.setObjectName("CardLabel")
    lay.addWidget(v)
    lay.addWidget(l)
    f.value_label = v
    return f


def banner(text: str, warn_style: bool = False) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Warn" if warn_style else "Banner")
    lab.setWordWrap(True)
    lab.setTextFormat(Qt.RichText)
    return lab


# ------------------------------------------------------------------ pickers
class PeriodPicker(QWidget):
    """Financial year + payroll month."""
    changed = Signal()

    def __init__(self, parent=None, start_year: int | None = None, month_index: int | None = None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        today = date.today()
        self.fy = QComboBox()
        cur = fy_of(today)
        for y in range(cur - 3, cur + 2):
            self.fy.addItem(fy_label(y), y)
        self.fy.setCurrentIndex(self.fy.findData(start_year or cur))
        self.month = QComboBox()
        for i, m in enumerate(MONTH_NAMES, start=1):
            self.month.addItem(m, i)
        self.month.setCurrentIndex((month_index or ((today.month - 4) % 12 + 1)) - 1)
        lay.addWidget(QLabel("Financial year"))
        lay.addWidget(self.fy)
        lay.addWidget(QLabel("Month"))
        lay.addWidget(self.month)
        self.fy.currentIndexChanged.connect(self.changed)
        self.month.currentIndexChanged.connect(self.changed)

    @property
    def start_year(self) -> int:
        return self.fy.currentData()

    @property
    def month_index(self) -> int:
        return self.month.currentData()

    def set(self, start_year: int, month_index: int) -> None:
        self.fy.blockSignals(True)
        self.month.blockSignals(True)
        i = self.fy.findData(start_year)
        if i < 0:
            self.fy.addItem(fy_label(start_year), start_year)
            i = self.fy.count() - 1
        self.fy.setCurrentIndex(i)
        self.month.setCurrentIndex(month_index - 1)
        self.fy.blockSignals(False)
        self.month.blockSignals(False)
        self.changed.emit()


class CompanyPicker(QComboBox):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setMinimumWidth(280)
        self.reload()

    def reload(self) -> None:
        cur = self.currentData()
        self.blockSignals(True)
        self.clear()
        for c in self.ctx.session.repo.list_companies(active_only=True):
            self.addItem(f"{c['code']} - {c['name']}", c["id"])
        if cur is not None and self.findData(cur) >= 0:
            self.setCurrentIndex(self.findData(cur))
        elif self.ctx.company_id is not None and self.findData(self.ctx.company_id) >= 0:
            self.setCurrentIndex(self.findData(self.ctx.company_id))
        self.blockSignals(False)

    @property
    def company_id(self) -> int | None:
        return self.currentData()


# ------------------------------------------------------------------ dialogs
class ReasonDialog(QDialog):
    def __init__(self, parent, title: str, prompt: str, extra_fields: list[tuple[str, str, str]] | None = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lab = QLabel(prompt)
        lab.setWordWrap(True)
        lay.addWidget(lab)
        form = QFormLayout()
        self.fields = {}
        for key, label, default in extra_fields or []:
            e = QLineEdit(default)
            form.addRow(label, e)
            self.fields[key] = e
        self.reason = QPlainTextEdit()
        self.reason.setPlaceholderText("Reason (mandatory, recorded in the audit trail)")
        self.reason.setFixedHeight(80)
        if SIMPLE:
            self.reason.setPlainText(SIMPLE_REASON)
            self.reason.setVisible(False)
        else:
            form.addRow("Reason", self.reason)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        if not self.reason.toPlainText().strip():
            warn(self, "Please enter a reason.")
            return
        self.accept()

    def values(self) -> dict:
        return {k: e.text().strip() for k, e in self.fields.items()} | {"reason": self.reason.toPlainText().strip()}


def get_reason(parent, title: str, prompt: str, extra_fields=None) -> dict | None:
    """Ask for a reason (and any extra fields). In simple mode no reason is asked: with no extra fields the
    action goes ahead at once, otherwise only the extra fields are shown."""
    if SIMPLE and not extra_fields:
        return {"reason": SIMPLE_REASON}
    dlg = ReasonDialog(parent, title, prompt, extra_fields)
    return dlg.values() if dlg.exec() == QDialog.Accepted else None


class FormDialog(QDialog):
    """Generic form: spec = [(key, label, kind, options)] with kind text|combo|check|int|password|multiline."""

    def __init__(self, parent, title: str, spec: list[tuple], values: dict | None = None, note: str = ""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        values = values or {}
        lay = QVBoxLayout(self)
        if note:
            n = QLabel(note)
            n.setWordWrap(True)
            n.setObjectName("PageHint")
            lay.addWidget(n)
        form = QFormLayout()
        self.widgets = {}
        for key, label, kind, *opt in spec:
            options = opt[0] if opt else None
            v = values.get(key)
            if kind == "combo":
                w = QComboBox()
                for o in options:
                    if isinstance(o, tuple):
                        w.addItem(o[1], o[0])
                    else:
                        w.addItem(str(o), o)
                i = w.findData(v)
                if i >= 0:
                    w.setCurrentIndex(i)
            elif kind == "check":
                w = QCheckBox()
                w.setChecked(bool(v))
            elif kind == "int":
                w = QSpinBox()
                w.setRange(*(options or (0, 100000)))
                w.setValue(int(v or 0))
            elif kind == "multiline":
                w = QPlainTextEdit("" if v is None else str(v))
                w.setFixedHeight(70)
            else:
                w = QLineEdit("" if v is None else str(v))
                if kind == "password":
                    w.setEchoMode(QLineEdit.Password)
                if options:
                    w.setPlaceholderText(str(options))
            form.addRow(label, w)
            self.widgets[key] = (kind, w)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self) -> dict:
        out = {}
        for key, (kind, w) in self.widgets.items():
            if kind == "combo":
                out[key] = w.currentData()
            elif kind == "check":
                out[key] = w.isChecked()
            elif kind == "int":
                out[key] = w.value()
            elif kind == "multiline":
                out[key] = w.toPlainText().strip()
            else:
                out[key] = w.text().strip()
        return out


def form(parent, title: str, spec: list[tuple], values: dict | None = None, note: str = "") -> dict | None:
    dlg = FormDialog(parent, title, spec, values, note)
    return dlg.values() if dlg.exec() == QDialog.Accepted else None


def ask_file_password(parent, title: str, note: str, confirm: bool = False) -> tuple[str, bool] | None:
    """Ask for the file password agreed between client and CA. Returns (password, remember) or None."""
    spec = [("pw", "File password", "password")]
    if confirm:
        spec.append(("pw2", "Confirm password", "password"))
    spec.append(("remember", "Remember it for this company", "check"))
    while True:
        v = form(parent, title, spec, {"remember": True}, note=note)
        if not v:
            return None
        if len(v["pw"]) < 6:
            warn(parent, "Use at least 6 characters.")
            continue
        if confirm and v["pw"] != v.get("pw2"):
            warn(parent, "The two passwords do not match.")
            continue
        return v["pw"], bool(v["remember"])


class TextDialog(QDialog):
    def __init__(self, parent, title: str, text: str, rich: bool = False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(820, 600)
        lay = QVBoxLayout(self)
        from PySide6.QtWidgets import QTextBrowser
        t = QTextBrowser()
        t.setOpenExternalLinks(False)
        if rich:
            t.setHtml(text)
        else:
            t.setPlainText(text)
        lay.addWidget(t)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.accept)
        lay.addWidget(bb)


def search_box(proxy_view: QTableView, placeholder: str = "Search...") -> QLineEdit:
    e = QLineEdit()
    e.setPlaceholderText(placeholder)
    e.setClearButtonEnabled(True)
    e.setMaximumWidth(280)
    model = proxy_view.model()
    if isinstance(model, QSortFilterProxyModel):
        e.textChanged.connect(model.setFilterFixedString)
    return e

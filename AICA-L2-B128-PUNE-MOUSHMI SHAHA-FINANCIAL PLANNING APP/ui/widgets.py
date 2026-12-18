"""Reusable input widgets and the matplotlib chart used across screens."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402
from PyQt6.QtCore import QLocale, Qt, pyqtSignal  # noqa: E402
from PyQt6.QtWidgets import (QAbstractItemView, QDoubleSpinBox,  # noqa: E402
                             QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox,
                             QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import config  # noqa: E402
from core.calculations import Column  # noqa: E402
from core.formatting import (axis_amount, format_value, group_indian, inr,  # noqa: E402
                             lakh_crore)
from ui.dropdown import DropDown  # noqa: E402

INDIAN_LOCALE = QLocale(QLocale.Language.English, QLocale.Country.India)
CHART_COLOURS = [config.NAVY, config.ORANGE, config.GREEN, config.GOLD, "#7B5EA7"]


class AmountInput(QWidget):
    """Rupee amount box with Indian grouping and a 'Lakh / Crore' hint beside it."""

    def __init__(self, value: float = 0, maximum: float = 1e11, tooltip: str = "") -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.spin = QDoubleSpinBox()
        self.spin.setLocale(INDIAN_LOCALE)
        self.spin.setGroupSeparatorShown(True)
        self.spin.setDecimals(0)
        self.spin.setRange(0, maximum)
        self.spin.setSingleStep(1000)
        self.spin.setPrefix("₹ ")
        self.spin.setValue(value)
        self.spin.setMinimumWidth(150)
        self.spin.setToolTip(tooltip)
        self.hint = QLabel()
        self.hint.setStyleSheet("color:#5B6B7F; font-size:9pt;")
        self.hint.setMinimumWidth(80)
        lay.addWidget(self.spin, 1)
        lay.addWidget(self.hint)
        self.valueChanged = self.spin.valueChanged
        self.spin.valueChanged.connect(self._update_hint)
        self._update_hint(value)

    def _update_hint(self, v: float) -> None:
        self.hint.setText(lakh_crore(v) if v >= 1e5 else "")

    def value(self) -> float:
        return self.spin.value()

    def setValue(self, v: float) -> None:
        self.spin.setValue(v)


def percent_input(value: float, tooltip: str = "", minimum: float = -50,
                  maximum: float = 100) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(2)
    s.setSingleStep(0.5)
    s.setSuffix(" %")
    s.setValue(value)
    s.setToolTip(tooltip)
    return s


def int_input(value: int, minimum: int, maximum: int, suffix: str = "",
              tooltip: str = "") -> QSpinBox:
    s = QSpinBox()
    s.setRange(minimum, maximum)
    s.setValue(value)
    if suffix:
        s.setSuffix(suffix)
    s.setToolTip(tooltip)
    return s


class DateInput(QLineEdit):
    """DD-MM-YYYY box that puts in the hyphens while typing: 15061985 -> 15-06-1985."""

    def __init__(self) -> None:
        super().__init__()
        self.setMaxLength(10)
        self.setPlaceholderText("DD-MM-YYYY")
        self.setMinimumWidth(115)         # always room for the whole date
        # Text before the current edit. Qt sends textEdited BEFORE textChanged, so while
        # _format runs this still holds the previous text.
        self._last = ""
        self.textChanged.connect(self._remember)
        self.textEdited.connect(self._format)

    def _remember(self, _text: str) -> None:
        # Use the box's real text: after _format calls setText, Qt still sends one late
        # textChanged carrying the old, unformatted text.
        self._last = self.text()

    def _format(self, text: str) -> None:
        if len(text) < len(self._last):
            return                        # deleting: leave the rest exactly as it is
        head = self._clean(text[:self.cursorPosition()])
        tail = self._clean(text[self.cursorPosition():])
        # A separator typed after a single digit (or a pasted date) means 5- -> 05-
        if head.endswith("-") or len(text) - len(self._last) > 1:
            head = re.sub(r"(?<!\d)(\d)-", r"0\1-", head)
        before = self._hyphenate(head)
        if not tail:
            new = before
        else:
            new = self._hyphenate((head + tail).replace("--", "-"))
            if not new.startswith(before):
                before = before.rstrip("-")
        self.setText(new)
        self.setCursorPosition(len(before))

    @staticmethod
    def _clean(text: str) -> str:
        """Digits and single hyphens only ('/', '.' and space also count as hyphens)."""
        return re.sub(r"-+", "-", re.sub(r"[/. ]", "-", re.sub(r"[^\d/. -]", "", text)))

    @staticmethod
    def _hyphenate(text: str) -> str:
        """Keep 2, 2 and 4 digits per part; extra digits move on to the next part."""
        parts = (text.split("-") + ["", ""])[:3]
        hyphens = text.count("-")
        for i in (0, 1):
            if len(parts[i]) > 2:
                parts[i + 1] = parts[i][2:] + parts[i + 1]
                parts[i] = parts[i][:2]
            if len(parts[i]) == 2 or parts[i + 1]:
                hyphens = max(hyphens, i + 1)
        return "-".join(parts[:min(hyphens, 2) + 1])[:10]


@dataclass
class TableCol:
    key: str
    title: str
    kind: str = "text"        # text, choice, amount, int, pct, date
    choices: list[str] = field(default_factory=list)
    tip: str = ""


NUMERIC_KINDS = ("amount", "int", "pct")


class EditableTable(QWidget):
    """Small spreadsheet-like table with Add / Remove buttons and a total line.

    rows() returns a list of dicts keyed by column key; amounts become numbers.
    """

    changed = pyqtSignal()

    def __init__(self, cols: list[TableCol], total_keys: tuple[str, ...] = (),
                 add_label: str = "Add Row", min_height: int = 120) -> None:
        super().__init__()
        self.cols = cols
        self.total_keys = total_keys
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.table = QTableWidget(0, len(cols))
        self.table.setHorizontalHeaderLabels([c.title for c in cols])
        for i, c in enumerate(cols):
            hi = self.table.horizontalHeaderItem(i)
            if hi is not None and c.tip:
                hi.setToolTip(c.tip)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(min_height)
        self.table.itemChanged.connect(self._item_changed)
        lay.addWidget(self.table)
        row = QHBoxLayout()
        add = QPushButton(add_label)
        add.setProperty("secondary", True)
        add.setToolTip("Add a new line")
        add.clicked.connect(lambda: self.add_row())
        rem = QPushButton("Remove Row")
        rem.setProperty("secondary", True)
        rem.setToolTip("Remove the selected line")
        rem.clicked.connect(self.remove_row)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch(1)
        self.total_lbl = QLabel()
        self.total_lbl.setStyleSheet(f"font-weight:bold;color:{config.NAVY};")
        row.addWidget(self.total_lbl)
        lay.addLayout(row)
        self._update_total()

    # ---------------------------------------------------------------- editing
    def add_row(self, values: dict[str, Any] | None = None) -> None:
        values = values or {}
        self.table.blockSignals(True)
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c_idx, col in enumerate(self.cols):
            val = values.get(col.key, "")
            if col.kind == "choice":
                combo = DropDown()
                combo.addItems(col.choices)
                if val and val not in col.choices:
                    combo.addItem(str(val))
                combo.setCurrentText(str(val) if val else col.choices[0])
                combo.setToolTip(col.tip)
                combo.currentTextChanged.connect(lambda _: self._emit())
                self.table.setCellWidget(r, c_idx, combo)
            else:
                item = QTableWidgetItem(self._display(col, val))
                item.setToolTip(col.tip)
                if col.kind in NUMERIC_KINDS:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight |
                                          Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(r, c_idx, item)
        self.table.blockSignals(False)
        self._emit()

    def remove_row(self) -> None:
        r = self.table.currentRow()
        if r < 0:
            r = self.table.rowCount() - 1
        if r >= 0:
            self.table.removeRow(r)
            self._emit()

    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.blockSignals(False)
        for r in rows:
            self.add_row(r)
        self._update_total()

    @staticmethod
    def _display(col: TableCol, val: Any) -> str:
        if val in ("", None):
            return ""
        if col.kind == "amount":
            try:
                return group_indian(float(val))
            except (TypeError, ValueError):
                return str(val)
        if col.kind == "pct":
            try:
                return f"{float(val):g}"
            except (TypeError, ValueError):
                return str(val)
        return str(val)

    @staticmethod
    def _parse(col: TableCol, text: str) -> Any:
        t = text.replace(",", "").replace("₹", "").replace("%", "").strip()
        if t == "":
            return 0 if col.kind in NUMERIC_KINDS else ""
        if col.kind == "amount" or col.kind == "pct":
            return float(t)
        if col.kind == "int":
            return int(float(t))
        return text.strip()

    def _item_changed(self, item: QTableWidgetItem) -> None:
        col = self.cols[item.column()]
        if col.kind == "amount":
            try:
                v = self._parse(col, item.text())
                self.table.blockSignals(True)
                item.setText(group_indian(v) if item.text().strip() else "")
                item.setBackground(Qt.GlobalColor.white)
                self.table.blockSignals(False)
            except ValueError:
                item.setBackground(Qt.GlobalColor.yellow)
        self._emit()

    def _emit(self) -> None:
        self._update_total()
        self.changed.emit()

    # ---------------------------------------------------------------- reading
    def rows(self) -> list[dict[str, Any]]:
        """Values of all non-blank rows. Raises ValueError with a friendly message."""
        out = []
        for r in range(self.table.rowCount()):
            rec: dict[str, Any] = {}
            blank = True
            for c_idx, col in enumerate(self.cols):
                if col.kind == "choice":
                    rec[col.key] = self.table.cellWidget(r, c_idx).currentText()
                    continue
                item = self.table.item(r, c_idx)
                text = item.text() if item else ""
                if text.strip():
                    blank = False
                try:
                    rec[col.key] = self._parse(col, text)
                except ValueError:
                    raise ValueError(f"Row {r + 1}, '{col.title}': please enter a number."
                                     ) from None
            if not blank:
                out.append(rec)
        return out

    def _update_total(self) -> None:
        if not self.total_keys:
            return
        parts = []
        for key in self.total_keys:
            col = next(c for c in self.cols if c.key == key)
            c_idx = self.cols.index(col)
            total = 0.0
            for r in range(self.table.rowCount()):
                item = self.table.item(r, c_idx)
                try:
                    total += float(self._parse(col, item.text() if item else "") or 0)
                except ValueError:
                    pass
            parts.append(f"{col.title}: {inr(total)}")
        self.total_lbl.setText("Total  " + "   |   ".join(parts))


class ResultTable(QTableWidget):
    """Read-only table that formats values by column type (₹, %, dates…)."""

    def __init__(self) -> None:
        super().__init__(0, 0)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

    def show_rows(self, columns: list[Column], rows: list[list[Any]]) -> None:
        self.clear()
        self.setColumnCount(len(columns))
        self.setHorizontalHeaderLabels([c.title for c in columns])
        self.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for col, (val, spec) in enumerate(zip(row, columns)):
                item = QTableWidgetItem(format_value(val, spec.fmt))
                if spec.fmt in ("inr", "inr2", "pct", "num", "int"):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight |
                                          Qt.AlignmentFlag.AlignVCenter)
                    if isinstance(val, (int, float)) and val < 0:
                        item.setForeground(Qt.GlobalColor.darkRed)
                else:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.setItem(r, col, item)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)


class ChartCanvas(FigureCanvasQTAgg):
    """Line chart with rupee axis labels (50K, 12.5L, 1.2Cr)."""

    def __init__(self) -> None:
        self.fig = Figure(figsize=(5, 3.5), dpi=100, facecolor="white")
        super().__init__(self.fig)
        self.ax = self.fig.add_subplot(111)
        self.setMinimumSize(320, 260)

    def plot(self, x: list[float], series: dict[str, Any], title: str = "",
             xlabel: str = "Year", dashed: tuple[str, ...] = ()) -> None:
        """*series* values may be lists aligned with x, or (xs, ys) tuples."""
        ax = self.ax
        ax.clear()
        for idx, (name, data) in enumerate(series.items()):
            xs, ys = data if isinstance(data, tuple) else (x, data)
            style = "--" if name in dashed or name.lower().startswith(
                ("amount invested", "total invested", "goal amount")) else "-"
            ax.plot(xs, ys, style, label=name, linewidth=2.2,
                    color=CHART_COLOURS[idx % len(CHART_COLOURS)],
                    marker="o" if len(xs) <= 15 else None, markersize=3.5)
        ax.set_title(title, color=config.NAVY, fontsize=11, fontweight="bold")
        ax.set_xlabel(xlabel, fontsize=9)
        ax.yaxis.set_major_formatter(FuncFormatter(axis_amount))
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.grid(True, alpha=0.3)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.tick_params(labelsize=8.5)
        if series:
            ax.legend(fontsize=8.5, frameon=False)
        self.fig.tight_layout()
        self.draw_idle()

    def plot_bars(self, labels: list[str], values: list[float], title: str = "",
                  line_value: float | None = None, line_label: str = "") -> None:
        """Horizontal bars (e.g. SIP per goal) with an optional reference line."""
        ax = self.ax
        ax.clear()
        y = list(range(len(labels)))
        bars = ax.barh(y, values, color=config.NAVY, height=0.55)
        ax.set_yticks(y, labels, fontsize=8.5)
        ax.invert_yaxis()
        for b, v in zip(bars, values):
            ax.text(b.get_width(), b.get_y() + b.get_height() / 2, " " + axis_amount(v),
                    va="center", fontsize=8, color=config.NAVY)
        if line_value is not None:
            ax.axvline(line_value, color=config.ORANGE, linewidth=2, linestyle="--",
                       label=line_label)
            ax.legend(fontsize=8.5, frameon=True, loc="best")
        ax.xaxis.set_major_formatter(FuncFormatter(axis_amount))
        ax.set_title(title, color=config.NAVY, fontsize=11, fontweight="bold")
        ax.grid(True, axis="x", alpha=0.3)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.tick_params(labelsize=8.5)
        self.fig.tight_layout()
        self.draw_idle()

    def plot_pie(self, labels: list[str], values: list[float], title: str = "") -> None:
        """Donut chart of an allocation (zero slices are left out)."""
        ax = self.ax
        ax.clear()
        pairs = [(l, v) for l, v in zip(labels, values) if v > 0]
        if not pairs:
            self.clear_chart("Nothing allocated yet")
            return
        colours = {"Equity": config.NAVY, "Debt": config.GREEN, "Hybrid": config.ORANGE,
                   "Gold": config.GOLD, "Other": "#7B5EA7"}
        ls, vs = zip(*pairs)
        ax.pie(vs, labels=[f"{l}\n{v / sum(vs) * 100:.0f}%" for l, v in pairs],
               colors=[colours.get(l, "#8A96A8") for l in ls], startangle=90,
               counterclock=False, wedgeprops={"width": 0.42, "edgecolor": "white"},
               textprops={"fontsize": 9})
        ax.set_title(title, color=config.NAVY, fontsize=11, fontweight="bold", pad=18)
        ax.axis("equal")
        self.fig.tight_layout()
        self.draw_idle()

    def clear_chart(self, message: str = "") -> None:
        self.ax.clear()
        self.ax.set_axis_off()
        if message:
            self.ax.text(0.5, 0.5, message, ha="center", va="center", color="#8A96A8",
                         transform=self.ax.transAxes, wrap=True)
        self.draw_idle()   # ax.clear() in plot() switches the axes back on

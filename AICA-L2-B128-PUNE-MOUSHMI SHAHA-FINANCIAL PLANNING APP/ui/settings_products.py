"""Settings tabs: Allocation Rules editor and Product Master editor."""
from __future__ import annotations

import copy
import logging
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox,
                             QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                             QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QScrollArea,
                             QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout,
                             QWidget)

import config
from core.app_context import AppContext
from data import products as pr
from ui.base_page import action_button, secondary_button, section_title
from ui.dropdown import DropDown
from ui.widgets import AmountInput, int_input, percent_input

log = logging.getLogger(__name__)
HORIZON_LABELS = {"Short": "Short term (less than 3 years)",
                  "Medium": "Medium term (3 to 5 years)",
                  "Long": "Long term (more than 5 years)"}


# ======================================================================
class AllocationRulesTab(QWidget):
    """Three tables (short / medium / long) of % per risk category and asset class."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.dirty = False
        self._loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 12)
        intro = QLabel("Recommended mix of asset classes for each risk category and goal "
                       "period. Each row must add up to 100%. These rules drive the "
                       "Recommendations screen.")
        intro.setWordWrap(True)
        outer.addWidget(intro)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        self.tables: dict[str, QTableWidget] = {}
        for h in pr.HORIZONS:
            lay.addWidget(section_title(HORIZON_LABELS[h]))
            t = QTableWidget(len(pr.CATEGORY_ORDER), len(pr.ASSET_CLASSES) + 1)
            t.setHorizontalHeaderLabels([f"{a} %" for a in pr.ASSET_CLASSES] + ["Total"])
            t.setVerticalHeaderLabels(pr.CATEGORY_ORDER)
            t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            t.setFixedHeight(36 + 31 * len(pr.CATEGORY_ORDER))
            t.setToolTip("Type the percentage for each asset class")
            t.itemChanged.connect(lambda item, tb=t: self._changed(tb, item))
            self.tables[h] = t
            lay.addWidget(t)
        lay.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)
        row = QHBoxLayout()
        save = action_button("Save Allocation Rules", "Check totals and save")
        save.clicked.connect(self.save)
        reset = secondary_button("Restore Defaults", "Go back to the built-in rules")
        reset.clicked.connect(self.reset)
        row.addWidget(save)
        row.addWidget(reset)
        row.addStretch(1)
        outer.addLayout(row)
        ctx.data_dir_changed.connect(self.load)
        self.load()

    def load(self, rules: dict[str, Any] | None = None) -> None:
        rules = rules or pr.ProductStore(self.ctx.storage).allocation_rules()
        self._loading = True
        for h, t in self.tables.items():
            for r, cat in enumerate(pr.CATEGORY_ORDER):
                for c, ac in enumerate(pr.ASSET_CLASSES):
                    item = QTableWidgetItem(f"{rules[h][cat].get(ac, 0):g}")
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    t.setItem(r, c, item)
                self._update_total(t, r)
        self._loading = False
        self.dirty = False

    def _update_total(self, t: QTableWidget, row: int) -> float:
        total = 0.0
        for c in range(len(pr.ASSET_CLASSES)):
            try:
                total += float(t.item(row, c).text() or 0)
            except (ValueError, AttributeError):
                total = float("nan")
                break
        t.blockSignals(True)
        item = QTableWidgetItem("?" if total != total else f"{total:g}%")
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        ok = abs(total - 100) < 0.01
        item.setForeground(QColor(config.GREEN if ok else config.RED))
        t.setItem(row, len(pr.ASSET_CLASSES), item)
        t.blockSignals(False)
        return total

    def _changed(self, t: QTableWidget, item: QTableWidgetItem) -> None:
        if self._loading or item.column() >= len(pr.ASSET_CLASSES):
            return
        self.dirty = True
        self._update_total(t, item.row())

    def save(self) -> bool:
        rules: dict[str, Any] = {}
        problems = []
        for h, t in self.tables.items():
            rules[h] = {}
            for r, cat in enumerate(pr.CATEGORY_ORDER):
                vals = {}
                for c, ac in enumerate(pr.ASSET_CLASSES):
                    try:
                        v = float(t.item(r, c).text() or 0)
                    except ValueError:
                        problems.append(f"{h}, {cat}, {ac}: not a number")
                        v = 0
                    if v < 0:
                        problems.append(f"{h}, {cat}, {ac}: cannot be negative")
                    vals[ac] = v
                if abs(sum(vals.values()) - 100) > 0.01:
                    problems.append(f"{HORIZON_LABELS[h]} – {cat}: adds up to "
                                    f"{sum(vals.values()):g}%, should be 100%")
                rules[h][cat] = vals
        if problems:
            QMessageBox.warning(self, "Please correct", "\n".join("• " + p for p in problems))
            return False
        pr.ProductStore(self.ctx.storage).save_allocation_rules(rules)
        self.dirty = False
        self.ctx.settings_changed.emit()
        log.info("Allocation rules saved")
        QMessageBox.information(self, "Saved", "Allocation rules saved.")
        return True

    def reset(self) -> None:
        if QMessageBox.question(self, "Restore defaults",
                                "Replace the rules on screen with the built-in defaults? "
                                "(Click Save to keep them.)") == QMessageBox.StandardButton.Yes:
            self.load(copy.deepcopy(pr.DEFAULT_ALLOCATION))
            self.dirty = True


# ======================================================================
class ProductMasterTab(QWidget):
    """List of product categories with an edit form."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.products: list[dict[str, Any]] = []
        self.cur = -1
        self.dirty = False
        self._loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 12)
        note = QLabel("⚠  Returns, rates and tax notes are starting values only – please "
                      "verify current figures and edit them here. The app never assumes "
                      "today's rates.")
        note.setWordWrap(True)
        note.setStyleSheet("background:#FFF6DB;color:#9A6B00;padding:6px;border-radius:4px;"
                           "font-weight:bold;")
        outer.addWidget(note)
        split = QSplitter(Qt.Orientation.Horizontal)
        outer.addWidget(split, 1)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 6, 0)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Product category", "Asset class", "Risk",
                                              "Return %", "Period"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.currentCellChanged.connect(lambda r, *_: self._select(r))
        ll.addWidget(self.table, 1)
        b = QHBoxLayout()
        add = secondary_button("Add Product", "Add a new product category")
        add.clicked.connect(self.add)
        dele = secondary_button("Delete Product", "Remove the selected product category")
        dele.clicked.connect(self.delete)
        reset = secondary_button("Restore Default List", "Replace with the built-in list")
        reset.clicked.connect(self.reset)
        for w in (add, dele, reset):
            b.addWidget(w)
        ll.addLayout(b)
        split.addWidget(left)

        right = QWidget()
        form = QFormLayout(right)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.f: dict[str, Any] = {}

        def reg(key: str, label: str, w: Any) -> None:
            self.f[key] = w
            if label:
                form.addRow(label + ":", w)
            else:
                form.addRow("", w)
            for sig in ("textEdited", "valueChanged", "currentTextChanged", "toggled",
                        "textChanged"):
                if hasattr(w, sig) and not (isinstance(w, QLineEdit) and sig == "textChanged"):
                    getattr(w, sig).connect(self._field_changed)
                    break

        def combo(items: list[str], tip: str) -> QComboBox:
            cb = DropDown()
            cb.addItems(items)
            cb.setToolTip(tip)
            return cb

        def line(tip: str) -> QLineEdit:
            e = QLineEdit()
            e.setToolTip(tip)
            return e

        reg("name", "Name", line("Product category name, e.g. 'Flexi Cap Fund'"))
        reg("asset_class", "Asset class", combo(pr.PRODUCT_CLASSES,
                                                "Used to match the asset allocation"))
        reg("risk_level", "Risk level", combo(pr.RISK_LEVELS, "Riskometer level"))
        rr = QHBoxLayout()
        self.f["return_min"] = percent_input(0, "Lowest expected annual return", 0, 50)
        self.f["return_max"] = percent_input(0, "Highest expected annual return", 0, 50)
        for k in ("return_min", "return_max"):
            self.f[k].valueChanged.connect(self._field_changed)
        rr.addWidget(self.f["return_min"])
        rr.addWidget(QLabel("to"))
        rr.addWidget(self.f["return_max"])
        form.addRow("Expected return:", rr)
        reg("lock_in", "Lock-in", line("Lock-in period, e.g. '3 years' or 'None'"))
        reg("liquidity", "Liquidity", combo(pr.LIQUIDITY, "How quickly money can be taken out"))
        reg("tax", "Tax treatment", line("Short note on taxation (verify current rules)"))
        reg("min_investment", "Minimum investment", AmountInput(
            0, tooltip="Minimum SIP / investment amount"))
        hz = QHBoxLayout()
        self.hz_checks: dict[str, QCheckBox] = {}
        for h in pr.HORIZONS:
            cb = QCheckBox(h)
            cb.setToolTip(HORIZON_LABELS[h])
            cb.toggled.connect(self._field_changed)
            self.hz_checks[h] = cb
            hz.addWidget(cb)
        form.addRow("Suitable for:", hz)
        reg("min_category", "Lowest risk profile", combo(
            pr.CATEGORY_ORDER, "Not suggested to clients with a more cautious profile"))
        rs = QHBoxLayout()
        self.res_checks: dict[str, QCheckBox] = {}
        for s in pr.RESIDENTIAL:
            cb = QCheckBox(s)
            cb.setToolTip(f"Allowed for {s} investors")
            cb.toggled.connect(self._field_changed)
            self.res_checks[s] = cb
            rs.addWidget(cb)
        form.addRow("Who can invest:", rs)
        reg("requires", "Special condition", combo(
            pr.REQUIREMENTS, "Extra eligibility rule, e.g. SSY needs a girl child below 10"))
        ages = QHBoxLayout()
        self.f["min_age"] = int_input(0, 0, 100, " yrs", "Minimum investor age (0 = none)")
        self.f["max_age"] = int_input(0, 0, 120, " yrs", "Maximum investor age (0 = none)")
        for k in ("min_age", "max_age"):
            self.f[k].valueChanged.connect(self._field_changed)
        ages.addWidget(self.f["min_age"])
        ages.addWidget(QLabel("to"))
        ages.addWidget(self.f["max_age"])
        form.addRow("Investor age:", ages)
        reg("goal_types", "Only for goals", line(
            "Leave blank for any goal, or list goal types separated by commas, e.g. "
            "'Retirement'"))
        reg("priority", "Priority", int_input(5, 1, 99, "", "Lower number = suggested first"))
        reg("active", "", QCheckBox("Active (use in recommendations)"))
        notes = QPlainTextEdit()
        notes.setFixedHeight(54)
        notes.setToolTip("Any remarks shown with the product")
        reg("notes", "Notes", notes)
        save = action_button("Save Product Master", "Save all product categories")
        save.clicked.connect(self.save)
        form.addRow(save)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(right)
        split.addWidget(scroll)
        split.setSizes([560, 560])
        ctx.data_dir_changed.connect(self.load)
        self.load()

    # ------------------------------------------------------------------
    def load(self) -> None:
        self.products = pr.ProductStore(self.ctx.storage).load()
        self._fill_table()
        self._select(0)
        self.dirty = False

    def _fill_table(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.products))
        for r, p in enumerate(self.products):
            ret = (f"{p['return_min']:g}–{p['return_max']:g}"
                   if p.get("return_max") else "-")
            vals = [p["name"], p["asset_class"], p["risk_level"], ret,
                    ", ".join(p.get("horizons", []))]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if not p.get("active", True):
                    it.setForeground(QColor("#9AA5B4"))
                self.table.setItem(r, c, it)
        self.table.blockSignals(False)

    def _select(self, row: int) -> None:
        self.cur = row if 0 <= row < len(self.products) else -1
        if self.cur < 0:
            return
        if self.table.currentRow() != self.cur:
            self.table.blockSignals(True)
            self.table.selectRow(self.cur)
            self.table.blockSignals(False)
        p = self.products[self.cur]
        self._loading = True
        for k, w in self.f.items():
            v = p.get(k)
            if isinstance(w, QLineEdit):
                w.setText(", ".join(v) if isinstance(v, list) else str(v or ""))
            elif isinstance(w, QComboBox):
                w.setCurrentText(str(v or ""))
            elif isinstance(w, QCheckBox):
                w.setChecked(bool(v))
            elif isinstance(w, QPlainTextEdit):
                w.setPlainText(str(v or ""))
            elif isinstance(w, QDoubleSpinBox) or isinstance(w, AmountInput):
                w.setValue(float(v or 0))
            else:
                w.setValue(int(v or 0))
        for h, cb in self.hz_checks.items():
            cb.setChecked(h in p.get("horizons", []))
        for s, cb in self.res_checks.items():
            cb.setChecked(s in p.get("residential", []))
        self._loading = False

    def _field_changed(self, *_: Any) -> None:
        if self._loading or self.cur < 0:
            return
        p = self.products[self.cur]
        for k, w in self.f.items():
            if isinstance(w, QLineEdit):
                txt = w.text().strip()
                p[k] = [t.strip() for t in txt.split(",") if t.strip()] \
                    if k == "goal_types" else txt
            elif isinstance(w, QComboBox):
                p[k] = w.currentText()
            elif isinstance(w, QCheckBox):
                p[k] = w.isChecked()
            elif isinstance(w, QPlainTextEdit):
                p[k] = w.toPlainText()
            else:
                p[k] = w.value()
        p["horizons"] = [h for h, cb in self.hz_checks.items() if cb.isChecked()]
        p["residential"] = [s for s, cb in self.res_checks.items() if cb.isChecked()]
        self.dirty = True
        cur = self.cur
        self._fill_table()
        self.table.blockSignals(True)
        self.table.selectRow(cur)
        self.table.blockSignals(False)

    def add(self) -> None:
        p = pr._p("New product", "Equity", "Moderate", 0, 0, "None", "High", "", 500,
                  ["Long"])
        self.products.append(p)
        self.dirty = True
        self._fill_table()
        self._select(len(self.products) - 1)
        self.f["name"].setFocus()
        self.f["name"].selectAll()

    def delete(self) -> None:
        if self.cur < 0:
            return
        name = self.products[self.cur]["name"]
        if QMessageBox.question(self, "Delete product",
                                f"Delete '{name}' from the Product Master?\n(Tip: you can "
                                "untick 'Active' instead to just stop suggesting it.)"
                                ) != QMessageBox.StandardButton.Yes:
            return
        self.products.pop(self.cur)
        self.dirty = True
        self._fill_table()
        self._select(min(self.cur, len(self.products) - 1))

    def save(self) -> bool:
        problems = []
        names = set()
        for p in self.products:
            if not p["name"].strip():
                problems.append("A product has no name.")
            elif p["name"] in names:
                problems.append(f"'{p['name']}' appears twice.")
            names.add(p["name"])
            if p.get("return_max", 0) < p.get("return_min", 0):
                problems.append(f"{p['name']}: highest return is below the lowest.")
            if not p.get("horizons"):
                problems.append(f"{p['name']}: tick at least one suitable period.")
            if not p.get("residential"):
                problems.append(f"{p['name']}: tick at least one type of investor.")
        if problems:
            QMessageBox.warning(self, "Please correct", "\n".join("• " + x for x in problems))
            return False
        pr.ProductStore(self.ctx.storage).save(self.products)
        self.dirty = False
        self.ctx.settings_changed.emit()
        log.info("Product Master saved (%d products)", len(self.products))
        QMessageBox.information(self, "Saved", f"{len(self.products)} product categories "
                                "saved.")
        return True

    def reset(self) -> None:
        if QMessageBox.question(self, "Restore default list",
                                "Replace ALL product categories with the built-in list? "
                                "Your edits will be lost.") != QMessageBox.StandardButton.Yes:
            return
        self.products = pr.ProductStore(self.ctx.storage).reset()
        self._fill_table()
        self._select(0)
        self.dirty = False
        self.ctx.settings_changed.emit()

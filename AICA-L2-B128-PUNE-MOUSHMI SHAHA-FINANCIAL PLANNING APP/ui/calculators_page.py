"""Calculators screen: 11 calculators, each with inputs, summary, year-wise table,
chart and an optional side-by-side comparison of 3 rates."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                             QDoubleSpinBox, QFormLayout, QFrame, QGridLayout,
                             QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                             QListWidget, QMessageBox, QSplitter, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

import config
from core.app_context import AppContext
from core.calculations import CALCULATORS, CalcError, CalcResult, Column
from core.formatting import fmt_date, format_value, parse_date
from ui.base_page import BasePage, secondary_button
from ui.dropdown import DropDown
from ui.widgets import AmountInput, ChartCanvas, ResultTable, int_input, percent_input


# ======================================================================
# Calculator definitions (inputs shown on screen)
# ======================================================================

@dataclass
class Field:
    key: str
    label: str
    kind: str            # amount, pct, years, age, float, choice
    default: Any
    tip: str
    choices: list[str] = field(default_factory=list)


@dataclass
class CalcSpec:
    key: str
    name: str
    description: str
    fields: list[Field]
    rate_key: str | None = "rate"      # field varied by "Compare 3 rates"
    compare_label: str = "rates of return"
    compare_defaults: tuple[float, float, float] = (8.0, 10.0, 12.0)


RATE_TIP = "Expected annual rate of return (assumption – not guaranteed)"

SPECS: list[CalcSpec] = [
    CalcSpec("lumpsum", "Lumpsum", "Future value of a one-time investment", [
        Field("amount", "Investment amount", "amount", 100000, "One-time amount invested today"),
        Field("rate", "Expected return", "pct", 12.0, RATE_TIP),
        Field("years", "Period", "years", 10, "Number of years invested"),
    ]),
    CalcSpec("sip", "SIP", "Future value of a monthly SIP", [
        Field("amount", "Monthly SIP", "amount", 10000, "Amount invested every month"),
        Field("rate", "Expected return", "pct", 12.0, RATE_TIP),
        Field("years", "Period", "years", 10, "Number of years of SIP"),
    ]),
    CalcSpec("stepup", "Step-up SIP", "SIP that increases every year", [
        Field("amount", "Starting monthly SIP", "amount", 10000, "SIP amount in the first year"),
        Field("stepup", "Yearly step-up", "pct", 10.0,
              "SIP increases by this % every year (e.g. with salary increments)"),
        Field("rate", "Expected return", "pct", 12.0, RATE_TIP),
        Field("years", "Period", "years", 15, "Number of years of SIP"),
    ]),
    CalcSpec("goal", "Goal SIP", "Monthly SIP or lumpsum needed for a goal", [
        Field("cost", "Goal cost today", "amount", 2500000,
              "What the goal would cost if bought today"),
        Field("years", "Years to goal", "years", 12, "Years until the money is needed"),
        Field("inflation", "Inflation", "pct", 8.0, "Expected yearly rise in the goal's cost"),
        Field("existing", "Already earmarked", "amount", 0,
              "Savings already set aside for this goal (grows at the expected return)"),
        Field("rate", "Expected return", "pct", 12.0, RATE_TIP),
        Field("stepup", "Optional yearly step-up", "pct", 0.0,
              "Enter a % to also see the starting SIP if it increases every year"),
    ]),
    CalcSpec("swp", "SWP", "Monthly withdrawals – how long will the corpus last?", [
        Field("corpus", "Corpus", "amount", 5000000, "Amount invested at the start"),
        Field("withdrawal", "Monthly withdrawal", "amount", 40000, "Amount withdrawn each month"),
        Field("increase", "Yearly increase in withdrawal", "pct", 0.0,
              "Increase withdrawals each year to keep up with inflation"),
        Field("rate", "Expected return", "pct", 8.0, RATE_TIP),
        Field("years", "Show up to", "years", 30, "Maximum number of years to project"),
    ], compare_defaults=(6.0, 8.0, 10.0)),
    CalcSpec("stp", "STP", "Systematic transfer from a debt fund to an equity fund", [
        Field("amount", "Amount in source (debt) fund", "amount", 1200000,
              "Lumpsum parked in the source fund"),
        Field("transfer", "Monthly transfer", "amount", 100000,
              "Amount moved to the equity fund every month"),
        Field("source_rate", "Source fund return", "pct", 7.0,
              "Expected return of the source (debt/liquid) fund"),
        Field("rate", "Target fund return", "pct", 12.0,
              "Expected return of the target (equity) fund"),
        Field("years", "Period", "years", 10, "Total period to project"),
    ], compare_label="target fund returns"),
    CalcSpec("inflation", "Inflation", "Future cost and value of money after inflation", [
        Field("amount", "Amount today", "amount", 100000, "Cost or amount in today's money"),
        Field("rate", "Inflation", "pct", 6.0, "Expected yearly inflation"),
        Field("years", "Period", "years", 20, "Number of years"),
    ], compare_label="inflation rates", compare_defaults=(5.0, 6.0, 8.0)),
    CalcSpec("cagr", "CAGR", "Compound annual growth rate between two values", [
        Field("initial", "Initial value", "amount", 100000, "Value at the start"),
        Field("final", "Final value", "amount", 250000, "Value at the end"),
        Field("years", "Period (years)", "float", 7.0, "Years between the two values; "
              "decimals allowed (e.g. 2.5)"),
    ], rate_key=None),
    CalcSpec("xirr", "XIRR", "Annualised return on investments made on different dates",
             [], rate_key=None),
    CalcSpec("emi", "EMI & Loan", "Loan EMI and repayment schedule", [
        Field("principal", "Loan amount", "amount", 1000000, "Amount borrowed"),
        Field("rate", "Interest rate", "pct", 9.0, "Annual interest rate of the loan"),
        Field("years", "Tenure", "years", 20, "Loan period in years"),
        Field("schedule", "Schedule", "choice", "Year-wise", "Show the table year-wise or "
              "month-wise", ["Year-wise", "Month-wise"]),
    ], compare_label="interest rates", compare_defaults=(8.5, 9.0, 9.5)),
    CalcSpec("retirement", "Retirement", "Retirement corpus and SIP needed", [
        Field("cur_age", "Current age", "age", 35, "Client's age today"),
        Field("ret_age", "Retirement age", "age", 60, "Age at which client retires"),
        Field("life_exp", "Life expectancy", "age", 85, "Plan for income until this age"),
        Field("expense", "Current monthly expense", "amount", 50000,
              "Household expenses per month in today's money"),
        Field("pre_inflation", "Inflation before retirement", "pct", 6.0,
              "Yearly rise in expenses until retirement"),
        Field("post_inflation", "Inflation after retirement", "pct", 6.0,
              "Yearly rise in expenses during retirement"),
        Field("rate", "Return before retirement", "pct", 12.0, RATE_TIP),
        Field("post_return", "Return after retirement", "pct", 8.0,
              "Expected return on the corpus during retirement (usually more conservative)"),
        Field("existing", "Existing retirement savings", "amount", 500000,
              "EPF, PPF, NPS, MFs etc. already earmarked for retirement"),
        Field("stepup", "Optional yearly SIP step-up", "pct", 0.0,
              "Enter a % to also see the starting SIP if it increases every year"),
    ], compare_label="pre-retirement returns"),
]


# ======================================================================
# XIRR cash-flow editor
# ======================================================================

FLOW_TYPES = ["Investment", "Withdrawal / Redemption", "Current value"]


class CashflowEditor(QWidget):
    """Table of dated cash flows for XIRR."""

    def __init__(self, on_change) -> None:
        super().__init__()
        self.on_change = on_change
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Date (DD-MM-YYYY)", "Type", "Amount (₹)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(150)
        self.table.setToolTip("Enter every investment and redemption with its date. "
                              "Add the current value with today's date as the last row.")
        self.table.itemChanged.connect(lambda _: self.on_change())
        lay.addWidget(self.table)
        row = QHBoxLayout()
        for text, tip, slot in (
                ("Add Row", "Add a cash flow", lambda: self.add_row()),
                ("Remove Row", "Remove the selected row", self.remove_row),
                ("Add SIP Series…", "Add monthly SIP instalments in one go", self.add_series)):
            b = secondary_button(text, tip)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.reset()

    def reset(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        today = date.today()
        self.add_row(date(today.year - 3, 1, 1), "Investment", 100000)
        self.add_row(date(today.year - 2, 6, 15), "Investment", 50000)
        self.add_row(today, "Current value", 210000)
        self.table.blockSignals(False)

    def add_row(self, d: date | None = None, kind: str = "Investment",
                amount: float = 0.0) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(fmt_date(d or date.today())))
        combo = DropDown()
        combo.addItems(FLOW_TYPES)
        combo.setCurrentText(kind)
        combo.currentTextChanged.connect(lambda _: self.on_change())
        self.table.setCellWidget(r, 1, combo)
        item = QTableWidgetItem(f"{amount:.0f}")
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.table.setItem(r, 2, item)
        self.on_change()

    def remove_row(self) -> None:
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)
            self.on_change()

    def add_series(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Add SIP Series")
        form = QFormLayout(dlg)
        start = QLineEdit(fmt_date(date(date.today().year - 1, 1, 5)))
        start.setToolTip("Date of the first instalment, DD-MM-YYYY")
        amt = AmountInput(5000, tooltip="Monthly instalment")
        months = int_input(12, 1, 600, " months", "Number of instalments")
        form.addRow("First instalment date:", start)
        form.addRow("Monthly amount:", amt)
        form.addRow("Number of instalments:", months)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        form.addRow(bb)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            d0 = parse_date(start.text())
        except ValueError:
            QMessageBox.warning(self, "Date", "Please enter the date as DD-MM-YYYY.")
            return
        self.table.blockSignals(True)
        insert_at = max(0, self.table.rowCount() - 1)  # keep current value last
        for k in range(months.value()):
            y, m = divmod(d0.month - 1 + k, 12)
            day = min(d0.day, 28)
            self.add_row(date(d0.year + y, m + 1, day), "Investment", amt.value())
            # move the new row above the 'current value' row
            last = self.table.rowCount() - 1
            if insert_at < last:
                self._move_row(last, insert_at)
                insert_at += 1
        self.table.blockSignals(False)
        self.on_change()

    def _move_row(self, src: int, dest: int) -> None:
        d = self.table.item(src, 0).text()
        kind = self.table.cellWidget(src, 1).currentText()
        amt = self.table.item(src, 2).text()
        self.table.removeRow(src)
        self.table.insertRow(dest)
        self.table.setItem(dest, 0, QTableWidgetItem(d))
        combo = DropDown()
        combo.addItems(FLOW_TYPES)
        combo.setCurrentText(kind)
        combo.currentTextChanged.connect(lambda _: self.on_change())
        self.table.setCellWidget(dest, 1, combo)
        item = QTableWidgetItem(amt)
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.table.setItem(dest, 2, item)

    def values(self) -> dict[str, Any]:
        flows: list[tuple[date, float]] = []
        for r in range(self.table.rowCount()):
            d_item, a_item = self.table.item(r, 0), self.table.item(r, 2)
            d_txt = d_item.text().strip() if d_item else ""
            a_txt = (a_item.text() if a_item else "").replace(",", "").replace("₹", "").strip()
            if not d_txt and not a_txt:
                continue
            try:
                d = parse_date(d_txt)
            except ValueError:
                raise CalcError(f"Row {r + 1}: enter the date as DD-MM-YYYY.") from None
            try:
                amount = float(a_txt)
            except ValueError:
                raise CalcError(f"Row {r + 1}: amount must be a number.") from None
            if amount <= 0:
                raise CalcError(f"Row {r + 1}: amount must be more than zero.")
            kind = self.table.cellWidget(r, 1).currentText()
            flows.append((d, -amount if kind == "Investment" else amount))
        return {"cashflows": flows}


# ======================================================================
# The page
# ======================================================================

class CalculatorsPage(BasePage):
    title = "Calculators"
    subtitle = "Projections are illustrative and based on the assumptions entered"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.inputs: dict[str, dict[str, Any]] = {}   # calc key -> field key -> widget
        self.current: CalcSpec = SPECS[0]
        self.last_result: CalcResult | None = None
        self.last_compare: list[tuple[float, CalcResult]] = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.calculate)

        row = QHBoxLayout()
        row.setSpacing(14)
        self.body_layout.addLayout(row, 1)

        # ---- list of calculators
        self.list = QListWidget()
        self.list.setFixedWidth(190)
        self.list.setStyleSheet(
            f"QListWidget{{background:white;border:1px solid {config.GREY_BORDER};"
            f"border-radius:6px;font-size:10.5pt;}}"
            f"QListWidget::item{{padding:8px 10px;}}"
            f"QListWidget::item:selected{{background:{config.ORANGE};color:white;"
            f"font-weight:bold;}}")
        for s in SPECS:
            self.list.addItem(s.name)
            self.list.item(self.list.count() - 1).setToolTip(s.description)
        row.addWidget(self.list)

        # ---- right side
        right = QVBoxLayout()
        right.setSpacing(8)
        row.addLayout(right, 1)
        self.calc_title = QLabel()
        self.calc_title.setObjectName("SectionTitle")
        title_row = QHBoxLayout()
        title_row.addWidget(self.calc_title, 1)
        for act, label, tip in (("preview", "Print Preview", "See the printout of this result before printing"),
                                ("export_pdf", "Save PDF", "Save this result as a PDF"),
                                ("print", "Print", "Print this result")):
            b = secondary_button(label, tip)
            b.clicked.connect(lambda _=False, a=act: self.output(a))
            title_row.addWidget(b)
        right.addLayout(title_row)

        self.input_box = QGroupBox("Inputs")
        self.input_stack_layout = QVBoxLayout(self.input_box)
        self.input_stack_layout.setContentsMargins(10, 8, 10, 8)
        self.forms: dict[str, QWidget] = {}
        for s in SPECS:
            w = self._build_form(s)
            w.setVisible(False)
            self.forms[s.key] = w
            self.input_stack_layout.addWidget(w)

        # Compare 3 rates
        self.compare_row = QWidget()
        cr = QHBoxLayout(self.compare_row)
        cr.setContentsMargins(0, 4, 0, 0)
        self.compare_chk = QCheckBox("Compare 3 rates side by side:")
        self.compare_chk.setToolTip("Show results for three different rates together")
        self.compare_chk.toggled.connect(self._schedule)
        cr.addWidget(self.compare_chk)
        self.compare_spins = [percent_input(v, "Rate to compare") for v in (8, 10, 12)]
        for sp in self.compare_spins:
            sp.valueChanged.connect(self._schedule)
            sp.setFixedWidth(100)
            cr.addWidget(sp)
        cr.addStretch(1)
        self.input_stack_layout.addWidget(self.compare_row)
        right.addWidget(self.input_box)

        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.setVisible(False)
        right.addWidget(self.warning)

        # Summary figures (cards) and comparison table
        self.summary_frame = QFrame()
        self.summary_frame.setObjectName("Card")
        self.summary_grid = QGridLayout(self.summary_frame)
        self.summary_grid.setContentsMargins(14, 10, 14, 10)
        self.summary_grid.setHorizontalSpacing(24)
        right.addWidget(self.summary_frame)
        self.compare_table = ResultTable()
        self.compare_table.setVisible(False)
        right.addWidget(self.compare_table)

        # Year-wise table + chart
        split = QSplitter(Qt.Orientation.Horizontal)
        self.table = ResultTable()
        self.chart = ChartCanvas()
        split.addWidget(self.table)
        split.addWidget(self.chart)
        split.setSizes([560, 520])
        right.addWidget(split, 1)
        self.notes = QLabel()
        self.notes.setWordWrap(True)
        self.notes.setStyleSheet("color:#5B6B7F; font-size:9pt;")
        right.addWidget(self.notes)

        self.list.currentRowChanged.connect(self._select)
        self.list.setCurrentRow(0)

    # ------------------------------------------------------------------ forms
    def _build_form(self, spec: CalcSpec) -> QWidget:
        if spec.key == "xirr":
            editor = CashflowEditor(self._schedule)
            self.inputs[spec.key] = {"__editor__": editor}
            return editor
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        widgets: dict[str, Any] = {}
        per_row = 3
        for idx, f in enumerate(spec.fields):
            r, c = divmod(idx, per_row)
            lbl = QLabel(f.label + ":")
            lbl.setToolTip(f.tip)
            lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            widget = self._make_input(f)
            grid.addWidget(lbl, r, c * 2)
            grid.addWidget(widget, r, c * 2 + 1)
            widgets[f.key] = widget
        for c in range(per_row):
            grid.setColumnStretch(c * 2 + 1, 1)
        self.inputs[spec.key] = widgets
        return w

    def _make_input(self, f: Field) -> QWidget:
        if f.kind == "amount":
            w: Any = AmountInput(f.default, tooltip=f.tip)
        elif f.kind == "pct":
            w = percent_input(f.default, f.tip)
        elif f.kind == "years":
            w = int_input(f.default, 1, 60, " yrs", f.tip)
        elif f.kind == "age":
            w = int_input(f.default, 0, 110, " yrs", f.tip)
        elif f.kind == "float":
            w = QDoubleSpinBox()
            w.setRange(0.1, 100)
            w.setDecimals(2)
            w.setValue(f.default)
            w.setToolTip(f.tip)
        elif f.kind == "choice":
            w = DropDown()
            w.addItems(f.choices)
            w.setCurrentText(f.default)
            w.setToolTip(f.tip)
            w.currentTextChanged.connect(self._schedule)
            return w
        else:
            raise ValueError(f.kind)
        w.valueChanged.connect(self._schedule)
        return w

    def _values(self, spec: CalcSpec) -> dict[str, Any]:
        widgets = self.inputs[spec.key]
        if "__editor__" in widgets:
            return widgets["__editor__"].values()
        out: dict[str, Any] = {}
        for f in spec.fields:
            w = widgets[f.key]
            out[f.key] = w.currentText() if isinstance(w, QComboBox) else w.value()
        return out

    def reset_inputs(self) -> None:
        spec = self.current
        widgets = self.inputs[spec.key]
        if "__editor__" in widgets:
            widgets["__editor__"].reset()
        else:
            for f in spec.fields:
                w = widgets[f.key]
                if isinstance(w, QComboBox):
                    w.setCurrentText(f.default)
                else:
                    w.setValue(f.default)
        self.compare_chk.setChecked(False)
        for sp, v in zip(self.compare_spins, spec.compare_defaults):
            sp.setValue(v)
        self.calculate()

    # ------------------------------------------------------------------ behaviour
    def _select(self, row: int) -> None:
        if row < 0:
            return
        self.forms[self.current.key].setVisible(False)
        self.current = SPECS[row]
        self.forms[self.current.key].setVisible(True)
        self.calc_title.setText(f"{self.current.name} Calculator  –  "
                                f"{self.current.description}")
        has_compare = self.current.rate_key is not None
        self.compare_row.setVisible(has_compare)
        self.compare_chk.blockSignals(True)
        self.compare_chk.setChecked(False)
        self.compare_chk.blockSignals(False)
        if has_compare:
            self.compare_chk.setText(f"Compare 3 {self.current.compare_label}:")
            for sp, v in zip(self.compare_spins, self.current.compare_defaults):
                sp.blockSignals(True)
                sp.setValue(v)
                sp.blockSignals(False)
        self.calculate()

    def _schedule(self, *_: Any) -> None:
        self._timer.start()

    def _show_lakh(self) -> bool:
        try:
            return bool(self.ctx.storage.load_settings().get("show_lakh_crore", True))
        except Exception:
            return True

    def calculate(self) -> None:
        spec = self.current
        fn = CALCULATORS[spec.key]
        self.last_compare = []
        try:
            values = self._values(spec)
            result = fn(values)
            if self.compare_chk.isChecked() and spec.rate_key:
                for sp in self.compare_spins:
                    v = copy.copy(values)
                    v[spec.rate_key] = sp.value()
                    self.last_compare.append((sp.value(), fn(v)))
        except (CalcError, ValueError, ZeroDivisionError, OverflowError) as exc:
            self.last_result = None
            self._show_error(str(exc))
            return
        self.last_result = result
        self._set_warning(result.warning)
        if self.last_compare:
            self._show_compare(spec)
        else:
            self._show_single(result)
        self.notes.setText("  •  ".join(result.notes))

    def _set_warning(self, text: str, error: bool = False) -> None:
        if not text:
            self.warning.setVisible(False)
            return
        colour = config.RED if error else "#9A6B00"
        bg = "#FDECEA" if error else "#FFF6DB"
        self.warning.setStyleSheet(f"background:{bg};color:{colour};border-radius:4px;"
                                   f"padding:6px;font-weight:bold;")
        self.warning.setText(("⚠  " if not error else "✖  ") + text)
        self.warning.setVisible(True)

    def _show_error(self, message: str) -> None:
        self._set_warning(message, error=True)
        self._fill_summary([])
        self.table.show_rows([], [])
        self.chart.clear_chart("Correct the inputs to see the result")
        self.compare_table.setVisible(False)
        self.summary_frame.setVisible(True)

    def _fill_summary(self, items: list[tuple[str, Any, str]]) -> None:
        while self.summary_grid.count():
            w = self.summary_grid.takeAt(0).widget()
            if w:
                w.hide()              # hide now; deleteLater runs only after the event loop
                w.setParent(None)
                w.deleteLater()
        show_lakh = self._show_lakh()
        per_row = 4 if len(items) > 4 else max(1, len(items))
        for idx, (label, value, fmt) in enumerate(items):
            r, c = divmod(idx, per_row)
            box = QVBoxLayout()
            cap = QLabel(label)
            cap.setObjectName("CardLabel")
            cap.setWordWrap(True)
            val = QLabel(format_value(value, fmt, show_lakh_crore=show_lakh))
            emphasise = any(k in label.lower() for k in ("required", "future value",
                                                         "corpus required", "emi", "cagr",
                                                         "xirr", "total value", "lasts"))
            val.setStyleSheet(f"font-size:{'14' if emphasise else '12'}pt;font-weight:bold;"
                              f"color:{config.ORANGE_DARK if emphasise else config.NAVY};")
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            holder = QWidget()
            holder.setLayout(box)
            box.setContentsMargins(0, 2, 0, 2)
            box.addWidget(cap)
            box.addWidget(val)
            self.summary_grid.addWidget(holder, r, c)
            holder.show()

    def _show_single(self, result: CalcResult) -> None:
        self.compare_table.setVisible(False)
        self.summary_frame.setVisible(True)
        self._fill_summary(result.summary)
        self.table.show_rows(result.columns, result.rows)
        self.chart.plot(result.chart_x, result.chart_series, result.chart_title,
                        result.chart_xlabel)

    def _show_compare(self, spec: CalcSpec) -> None:
        """Summary as a rates-by-figures table; table and chart show the key series."""
        self.summary_frame.setVisible(False)
        rate_names = [f"@ {r:g}%" for r, _ in self.last_compare]
        base = self.last_compare[0][1]
        columns = [Column("Figure", "text")] + [Column(n, "text") for n in rate_names]
        rows = []
        show_lakh = self._show_lakh()
        for idx, (label, _val, fmt) in enumerate(base.summary):
            row: list[Any] = [label]
            for _r, res in self.last_compare:
                v = res.summary[idx][1] if idx < len(res.summary) else None
                row.append(format_value(v, fmt, show_lakh_crore=show_lakh))
            rows.append(row)
        self.compare_table.show_rows(columns, rows)
        self.compare_table.setVisible(True)
        self.compare_table.setFixedHeight(min(40 + 30 * len(rows), 260))

        # Year-wise comparison of the key series
        key = base.key_series
        xs_all: list[float] = sorted({x for _r, res in self.last_compare for x in res.chart_x})
        lookup = [dict(zip(res.chart_x, res.chart_series.get(key, [])))
                  for _r, res in self.last_compare]
        x_title = base.chart_xlabel
        t_cols = [Column(x_title, "int" if all(float(x).is_integer() for x in xs_all)
                         else "num")]
        t_cols += [Column(f"{key} {n}") for n in rate_names]
        t_rows = [[x] + [lk.get(x) for lk in lookup] for x in xs_all]
        self.table.show_rows(t_cols, t_rows)
        series = {f"{key} {n}": (res.chart_x, res.chart_series.get(key, []))
                  for n, (_r, res) in zip(rate_names, self.last_compare)}
        self.chart.plot(xs_all, series, f"{base.chart_title} – comparison", x_title)

    # ------------------------------------------------------------------ toolbar
    def handle_action(self, action: str) -> bool:
        if action in ("new", "clear"):
            self.reset_inputs()
            return True
        if action in ("print", "export_pdf", "preview"):
            self.output(action)
            return True
        return False

    # ------------------------------------------------------------------ printing
    def _input_text(self, f: Field, value: Any) -> str:
        if f.kind == "amount":
            return format_value(value, "inr", show_lakh_crore=self._show_lakh())
        if f.kind == "pct":
            return f"{value:g}%"
        if f.kind in ("years", "age"):
            return f"{int(value)} years"
        return str(value)

    def printable(self) -> dict[str, Any]:
        """Everything on screen for this calculator, as text for the PDF printout."""
        spec = self.current
        values = self._values(spec)
        if spec.key == "xirr":
            flows = values.get("cashflows", [])
            inputs = [(d.strftime("%d-%m-%Y"), format_value(a, "inr2")) for d, a in flows[:30]]
            if len(flows) > 30:
                inputs.append(("…", f"{len(flows) - 30} more cash flows"))
        else:
            inputs = [(f.label, self._input_text(f, values[f.key])) for f in spec.fields]
        show_lakh = self._show_lakh()
        data: dict[str, Any] = {"name": spec.name, "description": spec.description,
                                "inputs": inputs, "summary": [], "compare": None,
                                "table": None, "chart": None, "warning": "", "notes": []}
        if self.last_compare:
            base = self.last_compare[0][1]
            rate_names = [f"@ {r:g}%" for r, _ in self.last_compare]
            rows = []
            for idx, (label, _v, fmt) in enumerate(base.summary):
                rows.append([label] + [format_value(res.summary[idx][1], fmt, show_lakh)
                                       if idx < len(res.summary) else ""
                                       for _r, res in self.last_compare])
            data["compare"] = (["Figure"] + rate_names, rows)
            key = base.key_series
            xs = sorted({x for _r, res in self.last_compare for x in res.chart_x})
            lookup = [dict(zip(res.chart_x, res.chart_series.get(key, [])))
                      for _r, res in self.last_compare]
            heads = [base.chart_xlabel] + [f"{key} {n}" for n in rate_names]
            t_rows = [[format_value(x, "int" if float(x).is_integer() else "num")] +
                      [format_value(lk.get(x), "inr") for lk in lookup] for x in xs]
            data["table"] = (heads, t_rows, tuple(range(len(heads))))
            data["chart"] = (xs, {f"{key} {n}": (res.chart_x, res.chart_series.get(key, []))
                                  for n, (_r, res) in zip(rate_names, self.last_compare)},
                             f"{base.chart_title} – comparison", base.chart_xlabel)
            data["warning"], data["notes"] = base.warning, base.notes
        elif self.last_result is not None:
            r = self.last_result
            data["summary"] = [(label, format_value(v, fmt, show_lakh))
                               for label, v, fmt in r.summary]
            data["table"] = ([c.title for c in r.columns],
                             [[format_value(v, c.fmt) for v, c in zip(row, r.columns)]
                              for row in r.rows],
                             tuple(i for i, c in enumerate(r.columns) if c.fmt != "text"))
            data["chart"] = (r.chart_x, r.chart_series, r.chart_title, r.chart_xlabel)
            data["warning"], data["notes"] = r.warning, r.notes
        cid = self.ctx.current_client_id
        rec = self.ctx.clients.get(cid) if cid else None
        if rec:
            data["prepared_for"] = f"{rec['personal'].get('full_name', '')} ({cid})"
        return data

    def output(self, action: str) -> None:
        """Print / save / preview the current calculator's result."""
        from reports.pdf_report import build_calculator_report, calculator_report_path
        from ui.report_preview import produce
        self._timer.stop()
        self.calculate()
        if self.last_result is None:
            QMessageBox.warning(self, "Nothing to print",
                                "Please correct the inputs first – there is no result to print.")
            return
        data = self.printable()
        storage = self.ctx.storage
        produce(self, action, lambda p: build_calculator_report(storage, p, data),
                calculator_report_path(storage, self.current.name),
                f"{self.current.name} Calculator", storage=storage)

    def select_calculator(self, key: str) -> None:
        for i, s in enumerate(SPECS):
            if s.key == key:
                self.list.setCurrentRow(i)
                return

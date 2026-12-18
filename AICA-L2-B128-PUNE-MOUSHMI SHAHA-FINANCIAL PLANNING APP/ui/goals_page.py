"""Goals screen: goal-based planning, retirement, emergency fund, life & health cover
and the summary of total SIP needed vs monthly surplus."""
from __future__ import annotations

import copy
import logging
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFormLayout,
                             QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
                             QLabel, QLineEdit, QMessageBox, QScrollArea, QSpinBox,
                             QSplitter,
                             QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout,
                             QWidget)

import config
from core import goals as gl
from core.app_context import AppContext
from core.calculations import CalcError
from core.formatting import inr, inr_with_words
from ui.base_page import BasePage, action_button, secondary_button, section_title
from ui.client_picker import ClientPicker
from ui.dropdown import DropDown
from ui.widgets import AmountInput, ChartCanvas, int_input, percent_input

log = logging.getLogger(__name__)
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def _set_number(widget: Any, value: Any) -> None:
    """setValue that accepts numbers saved as text/float (whole-number boxes need int)."""
    try:
        v = float(value or 0)
    except (TypeError, ValueError):
        v = 0.0
    widget.setValue(int(round(v)) if isinstance(widget, QSpinBox) else v)


def _scroll(w: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.Shape.NoFrame)
    sa.setWidget(w)
    return sa


class FigureGrid(QFrame):
    """Card showing label / value pairs in two columns."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Card")
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(14, 10, 14, 10)
        self.grid.setHorizontalSpacing(18)
        self.grid.setVerticalSpacing(4)

    def show_items(self, items: list[tuple[str, str, str]], cols: int = 2) -> None:
        """items: (label, value text, style) with style '', 'key', 'good', 'bad'."""
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        colours = {"key": config.ORANGE_DARK, "good": config.GREEN, "bad": config.RED,
                   "": config.NAVY}
        for i, (label, value, style) in enumerate(items):
            r, c = divmod(i, cols)
            lab = QLabel(label)
            lab.setObjectName("CardLabel")
            lab.setWordWrap(True)
            val = QLabel(value)
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            size = "13pt" if style == "key" else "11pt"
            val.setStyleSheet(f"font-weight:bold;font-size:{size};color:{colours[style]};")
            self.grid.addWidget(lab, r * 2, c)
            self.grid.addWidget(val, r * 2 + 1, c)
            lab.show()
            val.show()


class GoalsPage(BasePage):
    title = "Goals"
    subtitle = "Goal-based planning, retirement, emergency fund and insurance needs"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.client: dict[str, Any] | None = None
        self.goals: list[dict[str, Any]] = []
        self.protection: dict[str, Any] = {}
        self.cur: int = -1
        self.dirty = False
        self._loading = False

        self.picker = ClientPicker(ctx)
        self.picker.client_requested.connect(self._client_requested)
        self.body_layout.addWidget(self.picker)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._goals_tab(), "Goals")
        self.tabs.addTab(_scroll(self._insurance_tab()), "Life && Health Cover")
        self.tabs.addTab(_scroll(self._summary_tab()), "Summary: SIP vs Surplus")
        self.tabs.currentChanged.connect(self._tab_changed)
        self.body_layout.addWidget(self.tabs, 1)

        bottom = QHBoxLayout()
        self.btn_save = action_button("Save Goals && Cover", "Save goals and insurance "
                                      "inputs to the client record (Ctrl+S)")
        self.btn_save.clicked.connect(self.save)
        bottom.addWidget(self.btn_save)
        self.status_lbl = QLabel()
        self.status_lbl.setStyleSheet("color:#5B6B7F;")
        bottom.addWidget(self.status_lbl, 1)
        self.body_layout.addLayout(bottom)

        ctx.current_client_changed.connect(self._load_client)
        ctx.data_dir_changed.connect(lambda: self._load_client(""))
        self._load_client(ctx.current_client_id)

    def _tab_changed(self, index: int) -> None:
        """Insurance and summary depend on the goals – refresh them when shown."""
        if index == 1:
            self._refresh_protection()
        elif index == 2:
            self._refresh_summary()

    def _set_dirty(self) -> None:
        self.dirty = True
        self.status_lbl.setText("Unsaved changes – click 'Save Goals & Cover'.")
        self.status_lbl.setText("Unsaved changes – click 'Save Goals & Cover'.")

    # ================================================================ Goals tab
    def _goals_tab(self) -> QWidget:
        split = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(8, 8, 8, 8)
        ll.addWidget(section_title("Client's goals"))
        self.goal_table = QTableWidget(0, 5)
        self.goal_table.setHorizontalHeaderLabels(["Goal", "Years", "Future cost",
                                                   "Monthly SIP", "Lumpsum today"])
        hh = self.goal_table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.goal_table.verticalHeader().setVisible(False)
        self.goal_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.goal_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.goal_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.goal_table.setToolTip("Click a goal to edit it on the right")
        self.goal_table.currentCellChanged.connect(lambda r, *_: self._select_goal(r))
        ll.addWidget(self.goal_table, 1)
        add_row = QHBoxLayout()
        self.type_combo = DropDown()
        self.type_combo.addItems(gl.GOAL_TYPES)
        self.type_combo.setToolTip("Kind of goal to add")
        add_row.addWidget(self.type_combo, 1)
        self.btn_add = action_button("Add Goal", "Add a goal of the chosen type")
        self.btn_add.clicked.connect(self.add_goal)
        add_row.addWidget(self.btn_add)
        self.btn_remove = secondary_button("Remove Goal", "Remove the selected goal")
        self.btn_remove.clicked.connect(self.remove_goal)
        add_row.addWidget(self.btn_remove)
        ll.addLayout(add_row)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 8, 8, 8)
        self.editor_title = section_title("Goal details")
        rl.addWidget(self.editor_title)
        self.editor = QWidget()
        self.form = QFormLayout(self.editor)
        self.form.setLabelAlignment(RIGHT)
        self.form.setVerticalSpacing(6)
        self.w: dict[str, Any] = {}

        def add(key: str, label: str, widget: Any) -> None:
            self.w[key] = widget
            self.form.addRow(label + ":", widget)
            sig = getattr(widget, "valueChanged", None) or getattr(widget, "textEdited")
            sig.connect(lambda *_a, k=key: self._field_changed(k))

        add("name", "Goal name", self._line("Name shown in the plan, e.g. 'Riya – "
                                            "engineering'"))
        add("months", "Months of expenses", int_input(6, 1, 36, " months",
            "How many months of expenses (incl. EMIs) to keep aside"))
        add("cost", "Cost today", AmountInput(0, tooltip="What the goal would cost if "
                                              "paid today"))
        add("years", "Years to goal", int_input(5, 1, 60, " yrs", "Years until the money "
                                                "is needed"))
        add("cur_age", "Current age", int_input(35, 18, 90, " yrs", "Client's age today"))
        add("ret_age", "Retirement age", int_input(60, 30, 90, " yrs", "Planned retirement "
                                                    "age"))
        add("life_exp", "Life expectancy", int_input(85, 50, 110, " yrs",
            "Plan income until this age"))
        add("expense", "Current monthly expense", AmountInput(
            0, tooltip="Household expenses per month in today's money (EMIs excluded, as "
                       "loans should be closed by retirement)"))
        add("inflation", "Inflation", percent_input(6, "Expected yearly rise in the "
                                                    "goal's cost"))
        add("pre_inflation", "Inflation before retirement", percent_input(
            6, "Yearly rise in expenses until retirement"))
        add("post_inflation", "Inflation after retirement", percent_input(
            6, "Yearly rise in expenses during retirement"))
        add("rate", "Expected return", percent_input(12, "Expected annual return on money "
                                                     "invested for this goal"))
        add("post_return", "Return after retirement", percent_input(
            8, "Expected return on the corpus during retirement"))
        add("existing", "Already earmarked", AmountInput(
            0, tooltip="Existing savings set aside for this goal (grow at the expected "
                       "return)"))
        add("stepup", "Yearly SIP step-up", percent_input(
            0, "Optional: SIP increase each year, to see a lower starting SIP", 0, 50))
        add("notes", "Notes", self._line("Optional remarks for this goal"))
        rl.addWidget(self.editor)
        self.goal_figures = FigureGrid()
        rl.addWidget(self.goal_figures)
        self.goal_error = QLabel()
        self.goal_error.setStyleSheet(f"color:{config.RED};font-weight:bold;")
        self.goal_error.setWordWrap(True)
        rl.addWidget(self.goal_error)
        rl.addStretch(1)
        split.addWidget(_scroll(right))
        split.setSizes([560, 640])
        return split

    def _line(self, tip: str) -> QLineEdit:
        e = QLineEdit()
        e.setToolTip(tip)
        return e

    # ================================================================ Insurance tab
    def _insurance_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 10, 12, 10)
        self.li: dict[str, Any] = {}

        def reg(store: dict, key: str, widget: Any) -> Any:
            store[key] = widget
            if isinstance(widget, QCheckBox):
                widget.toggled.connect(self._protection_changed)
            elif isinstance(widget, QComboBox):
                widget.currentTextChanged.connect(self._protection_changed)
            else:
                widget.valueChanged.connect(self._protection_changed)
            return widget

        life = QGroupBox("Life cover")
        ll = QVBoxLayout(life)
        top = QHBoxLayout()
        top.addWidget(QLabel("Method used for the recommendation:"))
        m = DropDown()
        m.addItems(["Expense replacement", "Human Life Value"])
        m.setToolTip("Expense replacement: money the family needs. Human Life Value: "
                     "income the client would have earned for the family.")
        top.addWidget(reg(self.li, "method", m))
        top.addStretch(1)
        ll.addLayout(top)
        cols = QHBoxLayout()
        g1 = QGroupBox("1. Expense replacement (needs based)")
        f1 = QFormLayout(g1)
        f1.addRow("Family's share of expenses:", reg(self.li, "family_share", percent_input(
            70, "Share of current living expenses the family will need without the client",
            0, 100)))
        f1.addRow("Years of support:", reg(self.li, "support_years", int_input(
            20, 1, 60, " yrs", "For how many years the family needs this income")))
        f1.addRow("Inflation:", reg(self.li, "inflation", percent_input(6, "Yearly rise in "
                                                                       "family expenses")))
        f1.addRow("Return on claim money:", reg(self.li, "return", percent_input(
            8, "Return the family can earn on the insurance money (safe investments)")))
        f1.addRow(reg(self.li, "include_loans", QCheckBox("Add outstanding loans")))
        f1.addRow(reg(self.li, "include_goals", QCheckBox(
            "Add children's education / marriage goals")))
        f1.addRow(reg(self.li, "less_investments", QCheckBox(
            "Subtract existing investments and bank balance")))
        cols.addWidget(g1, 1)
        g2 = QGroupBox("2. Human Life Value (income method)")
        f2 = QFormLayout(g2)
        f2.addRow("Client's own consumption:", reg(self.li, "consumption", percent_input(
            30, "Share of income the client spends on himself/herself", 0, 100)))
        f2.addRow("Income growth:", reg(self.li, "income_growth", percent_input(
            5, "Expected yearly increase in income")))
        f2.addRow("Discount rate:", reg(self.li, "discount", percent_input(
            8, "Rate used to bring future income to today's value")))
        f2.addRow("Earning until age:", reg(self.li, "ret_age", int_input(
            60, 30, 80, " yrs", "Age until which the client would earn")))
        cols.addWidget(g2, 1)
        ll.addLayout(cols)
        self.life_figures = FigureGrid()
        ll.addWidget(self.life_figures)
        self.life_result = FigureGrid()
        self.life_result.setStyleSheet(f"#Card{{background:#FFFBEA;border:1px solid "
                                       f"{config.GOLD};border-radius:8px;}}")
        ll.addWidget(self.life_result)
        lay.addWidget(life)

        self.hi: dict[str, Any] = {}
        health = QGroupBox("Health cover")
        hl = QHBoxLayout(health)
        fh = QFormLayout()
        fh.addRow("Family members covered:", reg(self.hi, "members", int_input(
            1, 1, 12, "", "People to be covered under a family floater")))
        fh.addRow(reg(self.hi, "metro", QCheckBox("Lives in a metro / large city")))
        fh.addRow("Age of oldest member:", reg(self.hi, "oldest_age", int_input(
            35, 0, 110, " yrs", "Older members need higher cover")))
        fh.addRow(reg(self.hi, "parents", QCheckBox("Dependent parents to be covered")))
        fh.addRow("Advisor's amount (optional):", reg(self.hi, "override", AmountInput(
            0, tooltip="Enter an amount to use instead of the rule-based suggestion")))
        hl.addLayout(fh, 1)
        hv = QVBoxLayout()
        self.health_figures = FigureGrid()
        hv.addWidget(self.health_figures)
        self.health_notes = QLabel()
        self.health_notes.setWordWrap(True)
        self.health_notes.setStyleSheet("color:#5B6B7F;")
        hv.addWidget(self.health_notes)
        hl.addLayout(hv, 1)
        lay.addWidget(health)
        lay.addStretch(1)
        return w

    # ================================================================ Summary tab
    def _summary_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 10, 12, 10)
        self.sum_banner = QLabel()
        self.sum_banner.setWordWrap(True)
        lay.addWidget(self.sum_banner)
        self.sum_figures = FigureGrid()
        lay.addWidget(self.sum_figures)
        row = QHBoxLayout()
        self.sum_table = QTableWidget(0, 7)
        self.sum_table.setHorizontalHeaderLabels(
            ["Goal", "Years", "Future cost", "Shortfall", "Monthly SIP", "Step-up SIP (start)",
             "OR Lumpsum today"])
        hh = self.sum_table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.sum_table.verticalHeader().setVisible(False)
        self.sum_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.sum_table.setMinimumHeight(220)
        row.addWidget(self.sum_table, 3)
        self.sum_chart = ChartCanvas()
        self.sum_chart.setMinimumHeight(300)
        row.addWidget(self.sum_chart, 2)
        lay.addLayout(row, 1)
        return w

    # ================================================================ loading
    def _assumptions(self) -> dict[str, Any]:
        try:
            return self.ctx.storage.load_settings()["assumptions"]
        except Exception:
            return copy.deepcopy(config.DEFAULT_SETTINGS["assumptions"])

    def _load_client(self, client_id: str) -> None:
        self._loading = True
        self.client = self.ctx.clients.get(client_id) if client_id else None
        has = self.client is not None
        for wdg in (self.tabs, self.btn_save):
            wdg.setEnabled(has)
        if has:
            self.goals = copy.deepcopy(self.client.get("goals", []))
            a = self._assumptions()
            prot = self.client.get("protection", {}) or {}
            self.protection = {
                "life": {**gl.default_life_inputs(self.client, a), **prot.get("life", {})},
                "health": {**gl.default_health_inputs(self.client), **prot.get("health", {})},
            }
            self.status_lbl.setText(f"{len(self.goals)} goal(s) saved for this client."
                                    if self.goals else "No goals yet – choose a goal type "
                                    "and click Add Goal.")
        else:
            self.goals, self.protection = [], {}
            self.status_lbl.setText("Select a client above to start.")
        self._fill_protection_widgets()
        self._fill_goal_table()
        self._select_goal(0 if self.goals else -1)
        self._loading = False
        self.dirty = False
        self._refresh_protection()
        self._refresh_summary()

    # ================================================================ goals
    def _fill_goal_table(self) -> None:
        self.goal_table.blockSignals(True)
        self.goal_table.setRowCount(len(self.goals))
        for r, g in enumerate(self.goals):
            self._fill_goal_row(r, g)
        self.goal_table.blockSignals(False)
        self.btn_remove.setEnabled(bool(self.goals))

    def _fill_goal_row(self, r: int, g: dict[str, Any]) -> None:
        try:
            res = gl.compute_goal(g)
            vals = [str(res["years"]), inr(res["future_cost"]), inr(res["sip"]),
                    inr(res["lumpsum"])]
        except (CalcError, KeyError, ValueError):
            vals = ["-", "check inputs", "-", "-"]
        item = QTableWidgetItem(f"{g.get('name') or g['type']}")
        item.setToolTip(g["type"])
        self.goal_table.setItem(r, 0, item)
        for c, v in enumerate(vals, 1):
            it = QTableWidgetItem(v)
            it.setTextAlignment(RIGHT)
            self.goal_table.setItem(r, c, it)

    def _select_goal(self, row: int) -> None:
        self.cur = row if 0 <= row < len(self.goals) else -1
        self.editor.setVisible(self.cur >= 0)
        if self.cur < 0:
            self.editor_title.setText("Goal details")
            self.goal_figures.show_items([])
            self.goal_figures.setVisible(False)
            self.goal_error.clear()
            return
        if self.goal_table.currentRow() != self.cur:
            self.goal_table.blockSignals(True)
            self.goal_table.selectRow(self.cur)
            self.goal_table.blockSignals(False)
        g = self.goals[self.cur]
        was = self._loading
        self._loading = True
        is_ret = g["type"] == "Retirement"
        is_em = g["type"] == "Emergency Fund"
        visible = {
            "months": is_em, "cost": not is_ret, "years": not is_ret,
            "cur_age": is_ret, "ret_age": is_ret, "life_exp": is_ret, "expense": is_ret,
            "inflation": not is_ret, "pre_inflation": is_ret, "post_inflation": is_ret,
            "post_return": is_ret,
        }
        for key, widget in self.w.items():
            self.form.setRowVisible(widget, visible.get(key, True))
            if key in g:
                val = g[key]
                if isinstance(widget, QLineEdit):
                    widget.setText(str(val))
                else:
                    _set_number(widget, val)
        rate_lbl = self.form.labelForField(self.w["rate"])
        if isinstance(rate_lbl, QLabel):
            rate_lbl.setText("Return before retirement:" if is_ret else "Expected return:")
        self.editor_title.setText(f"{g['type']} goal")
        self._loading = was
        self._show_goal_figures()

    def _field_changed(self, key: str) -> None:
        if self._loading or self.cur < 0:
            return
        g = self.goals[self.cur]
        widget = self.w[key]
        g[key] = widget.text() if isinstance(widget, QLineEdit) else widget.value()
        if g["type"] == "Retirement" and key in ("cur_age", "ret_age"):
            g["years"] = int(g["ret_age"]) - int(g["cur_age"])
        if key == "months" and self.client is not None:
            emis = sum(float(l.get("emi") or 0)
                       for l in self.client.get("assets", {}).get("loans", []))
            g["cost"] = round((gl.monthly_living_expense(self.client) + emis) * g["months"])
            self._loading = True
            self.w["cost"].setValue(g["cost"])
            self._loading = False
        self._set_dirty()
        self._fill_goal_row(self.cur, g)
        self._show_goal_figures()

    def _show_goal_figures(self) -> None:
        g = self.goals[self.cur]
        self.goal_figures.setVisible(True)
        try:
            r = gl.compute_goal(g)
        except (CalcError, KeyError, ValueError) as exc:
            self.goal_error.setText("✖  " + str(exc))
            self.goal_figures.show_items([])
            return
        self.goal_error.clear()
        if g["type"] == "Retirement":
            items = [("Monthly expense at retirement", inr_with_words(r["expense_at_retirement"]), ""),
                     (f"Corpus needed at {g['ret_age']} (for {r['years_in_retirement']} yrs)",
                      inr_with_words(r["future_cost"]), "key")]
        else:
            items = [(f"Future cost after {r['years']} yrs", inr_with_words(r["future_cost"]),
                      "key")]
        items += [("Earmarked amount will grow to", inr_with_words(r["existing_fv"]), ""),
                  ("Shortfall", inr_with_words(r["shortfall"]),
                   "bad" if r["shortfall"] > 0 else "good"),
                  ("Monthly SIP required", inr(r["sip"]), "key")]
        if float(g.get("stepup") or 0) > 0:
            items.append((f"OR starting SIP with {g['stepup']:g}% yearly step-up",
                          inr(r["stepup_sip"]), "key"))
        items.append(("OR lumpsum required today", inr_with_words(r["lumpsum"]), ""))
        if r["shortfall"] <= 0:
            items.append(("Status", "Already covered by earmarked savings ✔", "good"))
        self.goal_figures.show_items(items)

    def add_goal(self) -> None:
        if self.client is None:
            return
        gtype = self.type_combo.currentText()
        if gtype in ("Retirement", "Emergency Fund") and any(
                g["type"] == gtype for g in self.goals):
            QMessageBox.information(self, "Already added",
                                    f"This client already has a {gtype} goal.")
            return
        g = gl.new_goal(gtype, self.client, self._assumptions())
        same = sum(1 for x in self.goals if x["type"] == gtype)
        if same and gtype not in ("Retirement", "Emergency Fund"):
            g["name"] = f"{gtype} {same + 1}"
        self.goals.append(g)
        self._set_dirty()
        self._fill_goal_table()
        self._select_goal(len(self.goals) - 1)
        self.w["name"].setFocus()
        self.w["name"].selectAll()

    def remove_goal(self) -> None:
        if self.cur < 0:
            return
        g = self.goals[self.cur]
        if QMessageBox.question(self, "Remove goal", f"Remove the goal '{g['name']}'?"
                                ) != QMessageBox.StandardButton.Yes:
            return
        self.goals.pop(self.cur)
        self._set_dirty()
        self._fill_goal_table()
        self._select_goal(min(self.cur, len(self.goals) - 1))

    # ================================================================ protection
    def _fill_protection_widgets(self) -> None:
        for store, key in ((self.li, "life"), (self.hi, "health")):
            vals = self.protection.get(key, {})
            for k, wdg in store.items():
                if k not in vals:
                    continue
                if isinstance(wdg, QCheckBox):
                    wdg.setChecked(bool(vals[k]))
                elif isinstance(wdg, QComboBox):
                    wdg.setCurrentText(str(vals[k]))
                else:
                    _set_number(wdg, vals[k])

    def _read_protection(self) -> None:
        for store, key in ((self.li, "life"), (self.hi, "health")):
            out = self.protection.setdefault(key, {})
            for k, wdg in store.items():
                if isinstance(wdg, QCheckBox):
                    out[k] = wdg.isChecked()
                elif isinstance(wdg, QComboBox):
                    out[k] = wdg.currentText()
                else:
                    out[k] = wdg.value()

    def _protection_changed(self, *_: Any) -> None:
        if self._loading or self.client is None:
            return
        self._set_dirty()
        self._read_protection()
        self._refresh_protection()

    def _refresh_protection(self) -> None:
        if self.client is None:
            self.life_figures.show_items([])
            self.life_result.show_items([])
            self.health_figures.show_items([])
            self.health_notes.clear()
            return
        life = gl.life_cover(self.client, self.goals, self.protection["life"])
        chosen = life["method"]
        # Left column = expense method, right column = HLV method
        self.life_figures.show_items([
            ("Family expenses needed per year", inr(life["annual_family_expense"]), ""),
            ("Net income for the family per year", inr(life["net_income"]), ""),
            ("Value today of those expenses", inr_with_words(life["expenses_pv"]), ""),
            (f"Value today of that income for {life['hlv_years']} yrs",
             inr_with_words(life["hlv"]), ""),
            ("+ Loans   + children's goals   − investments & bank",
             f"{inr(life['loans'])}  +  {inr(life['goal_needs'])}  −  {inr(life['assets'])}", ""),
            ("", "", ""),
            ("Need – Expense replacement", inr_with_words(life["expense_need"]),
             "key" if chosen == "Expense replacement" else ""),
            ("Need – Human Life Value", inr_with_words(life["hlv"]),
             "key" if chosen == "Human Life Value" else ""),
        ])
        self.life_result.show_items([
            (f"Need ({chosen})", inr_with_words(life["need"]), ""),
            ("Less: existing life cover", inr_with_words(life["existing"]), ""),
            ("Suggested additional term cover (rounded up)",
             inr_with_words(life["suggested_term"]) if life["gap"] > 0
             else "Adequately covered ✔", "key" if life["gap"] > 0 else "good"),
        ], cols=3)
        h = gl.health_cover(self.client, self.protection["health"])
        self.health_figures.show_items([
            ("Recommended health cover", inr_with_words(h["recommended"]), "key"),
            ("Existing health cover", inr_with_words(h["existing"]), ""),
            ("Additional cover needed", inr_with_words(h["gap"]),
             "bad" if h["gap"] > 0 else "good"),
        ], cols=1)
        self.health_notes.setText("How this was worked out: " + "; ".join(h["notes"]) +
                                  ". A super top-up policy is a low-cost way to add cover.")

    # ================================================================ summary
    def _refresh_summary(self) -> None:
        if self.client is None:
            self.sum_banner.clear()
            self.sum_figures.show_items([])
            self.sum_table.setRowCount(0)
            self.sum_chart.clear_chart("Select a client")
            return
        s = gl.goals_summary(self.client, self.goals)
        styles = {"ok": ("#DFF3E3", config.GREEN, "✔"), "tight": ("#FFF6DB", "#9A6B00", "⚠"),
                  "bad": ("#FDECEA", config.RED, "⚠"), "none": ("#EEF1F5", config.NAVY, "ℹ")}
        bg, fg, icon = styles[s["status"]]
        self.sum_banner.setText(f"{icon}  {s['message']}")
        self.sum_banner.setStyleSheet(f"background:{bg};color:{fg};font-weight:bold;"
                                      "padding:10px;border-radius:5px;font-size:11pt;")
        gap = s["gap"]
        self.sum_figures.show_items([
            ("Monthly surplus (income − expenses)", inr(s["surplus"]), ""),
            ("Total monthly SIP needed for all goals", inr(s["total_sip"]), "key"),
            ("Left over after SIPs" if gap >= 0 else "SHORT by", inr(abs(gap)),
             "good" if gap >= 0 else "bad"),
            ("OR total starting SIP with step-ups", inr(s["total_stepup_sip"]), ""),
            ("OR total lumpsum today", inr_with_words(s["total_lumpsum"]), ""),
            ("Existing SIPs (already running)", inr(s["existing_sips"]), ""),
        ], cols=3)
        rows = s["rows"]
        self.sum_table.setRowCount(len(rows))
        labels, sips = [], []
        for r, row in enumerate(rows):
            g = row["goal"]
            name = g.get("name") or g["type"]
            if "error" in row:
                vals = [name, "-", row["error"], "", "", "", ""]
            else:
                x = row["result"]
                vals = [name, str(x["years"]), inr(x["future_cost"]), inr(x["shortfall"]),
                        inr(x["sip"]), inr(x["stepup_sip"]), inr(x["lumpsum"])]
                labels.append(name)
                sips.append(x["sip"])
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c:
                    it.setTextAlignment(RIGHT)
                self.sum_table.setItem(r, c, it)
        if labels:
            self.sum_chart.plot_bars(labels, sips, "Monthly SIP needed per goal",
                                     line_value=max(s["surplus"], 0),
                                     line_label="Monthly surplus")
        else:
            self.sum_chart.clear_chart("Add goals to see the chart")

    # ================================================================ save
    def save(self) -> bool:
        if self.client is None:
            QMessageBox.information(self, "Goals", "Please select a client first.")
            return False
        problems = []
        for g in self.goals:
            if not str(g.get("name", "")).strip():
                problems.append(f"A {g['type']} goal has no name.")
            try:
                gl.compute_goal(g)
            except (CalcError, KeyError, ValueError) as exc:
                problems.append(f"{g.get('name') or g['type']}: {exc}")
        if problems:
            QMessageBox.warning(self, "Please check the goals",
                                "\n".join("• " + p for p in problems))
            return False
        self._read_protection()
        rec = self.ctx.clients.get(self.client["id"])
        if rec is None:
            return False
        rec["goals"] = copy.deepcopy(self.goals)
        rec["protection"] = copy.deepcopy(self.protection)
        try:
            self.ctx.clients.save(rec)
        except OSError as exc:
            QMessageBox.critical(self, "Could not save", str(exc))
            return False
        log.info("Goals saved for %s (%d goals)", rec["id"], len(self.goals))
        keep_tab, keep_goal = self.tabs.currentIndex(), self.cur
        self.ctx.clients_changed.emit()
        self._load_client(rec["id"])
        self.tabs.setCurrentIndex(keep_tab)
        self._select_goal(keep_goal)
        self.status_lbl.setText(f"Saved ✔  {len(self.goals)} goal(s) and insurance inputs.")
        return True

    def _client_requested(self, client_id: str) -> None:
        if self.dirty and QMessageBox.question(
                self, "Unsaved goals", "Goal changes have not been saved. Switch client "
                "anyway?") != QMessageBox.StandardButton.Yes:
            return
        self.ctx.set_current_client(client_id)

    # ================================================================ BasePage hooks
    def handle_action(self, action: str) -> bool:
        if action == "save":
            self.save()
        elif action == "new":
            self.tabs.setCurrentIndex(0)
            self.add_goal()
        elif action == "delete":
            self.tabs.setCurrentIndex(0)
            self.remove_goal()
        elif action == "search":
            self.picker.combo.setFocus()
            self.picker.combo.showPopup()
        else:
            return False
        return True

    def has_unsaved_changes(self) -> bool:
        return self.dirty and self.client is not None

    def on_shown(self) -> None:
        cid = self.ctx.current_client_id
        if not self.dirty and (self.client or {}).get("id", "") != cid:
            self._load_client(cid)
        elif self.client is not None and not self.dirty:
            # profile may have changed (expenses, cover) – refresh derived figures
            fresh = self.ctx.clients.get(self.client["id"])
            if fresh:
                self.client = fresh
                self._refresh_protection()
                self._refresh_summary()

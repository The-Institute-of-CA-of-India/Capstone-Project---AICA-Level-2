"""Clients screen: searchable client list (left) and tabbed client profile (right)."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QFormLayout,
                             QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                             QLineEdit, QMessageBox, QPlainTextEdit, QScrollArea,
                             QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                             QVBoxLayout, QWidget)

import config
from core.app_context import AppContext
from core.formatting import inr, lakh_crore
from data import clients as cl
from data.storage import CorruptDataError
from ui.base_page import BasePage, action_button, secondary_button, section_title
from ui.dropdown import DropDown
from ui.widgets import DateInput, EditableTable, TableCol

log = logging.getLogger(__name__)


class SortItem(QTableWidgetItem):
    """Table item that sorts by a hidden key (e.g. numbers or IDs)."""

    def __init__(self, text: str, key: Any = None) -> None:
        super().__init__(text)
        self._key = key if key is not None else text.lower()

    def __lt__(self, other: QTableWidgetItem) -> bool:  # type: ignore[override]
        if isinstance(other, SortItem):
            try:
                return self._key < other._key
            except TypeError:
                return str(self._key) < str(other._key)
        return super().__lt__(other)


def _scroll(inner: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.Shape.NoFrame)
    sa.setWidget(inner)
    return sa


class Metric(QFrame):
    """Small figure in the summary strip above the form."""

    def __init__(self, label: str) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.setSpacing(0)
        cap = QLabel(label)
        cap.setObjectName("CardLabel")
        self.val = QLabel("-")
        self.val.setStyleSheet(f"font-size:12.5pt;font-weight:bold;color:{config.NAVY};")
        lay.addWidget(cap)
        lay.addWidget(self.val)

    def set(self, text: str, colour: str = config.NAVY) -> None:
        self.val.setText(text)
        self.val.setStyleSheet(f"font-size:12.5pt;font-weight:bold;color:{colour};")


class ClientsPage(BasePage):
    title = "Clients"
    subtitle = "Client profile: personal details, cash flow, assets, insurance and tax"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.record: dict[str, Any] = cl.empty_client()
        self.dirty = False
        self._loading = False
        self.fields: dict[str, QWidget] = {}

        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self._build_list_panel())
        split.addWidget(self._build_form_panel())
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([430, 1000])
        self.body_layout.addWidget(split, 1)

        ctx.clients_changed.connect(self.refresh_list)
        ctx.data_dir_changed.connect(self._on_data_dir_changed)
        self.refresh_list()
        self._load(cl.empty_client())

    # ================================================================ list panel
    def _build_list_panel(self) -> QWidget:
        w = QWidget()
        w.setMinimumWidth(340)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(6)
        lay.addWidget(section_title("Client list"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search name, mobile, PAN or client ID…")
        self.search.setToolTip("Type part of a name, mobile number, PAN or client ID")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh_list)
        lay.addWidget(self.search)
        row = QHBoxLayout()
        self.view = DropDown()
        self.view.addItems(["Active clients", "Deleted clients"])
        self.view.setToolTip("Deleted clients can be restored at any time")
        self.view.currentIndexChanged.connect(self._view_changed)
        row.addWidget(self.view, 1)
        self.count_lbl = QLabel()
        self.count_lbl.setStyleSheet("color:#5B6B7F;")
        row.addWidget(self.count_lbl)
        lay.addLayout(row)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Client ID", "Name", "Mobile", "PAN", "City"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.setToolTip("Click a client to open the profile. Click a column heading "
                              "to sort.")
        self.table.cellClicked.connect(self._row_clicked)
        lay.addWidget(self.table, 1)

        b1 = QHBoxLayout()
        self.btn_new = action_button("+ New Client", "Start a new client profile (Ctrl+N)")
        self.btn_new.clicked.connect(lambda: self.handle_action("new"))
        self.btn_restore = action_button("Restore Client",
                                         "Move the selected client back to the active list")
        self.btn_restore.clicked.connect(self.restore_selected)
        self.btn_restore.setVisible(False)
        b1.addWidget(self.btn_new)
        b1.addWidget(self.btn_restore)
        lay.addLayout(b1)
        b2 = QHBoxLayout()
        xl = secondary_button("Export to Excel", "Save the client list as an Excel file")
        xl.clicked.connect(lambda: self.export("xlsx"))
        cs = secondary_button("Export to CSV", "Save the client list as a CSV file")
        cs.clicked.connect(lambda: self.export("csv"))
        b2.addWidget(xl)
        b2.addWidget(cs)
        lay.addLayout(b2)
        return w

    # ================================================================ form panel
    def _build_form_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 0, 0, 0)
        lay.setSpacing(6)
        head = QHBoxLayout()
        self.form_title = QLabel()
        self.form_title.setObjectName("SectionTitle")
        head.addWidget(self.form_title, 1)
        self.status_lbl = QLabel()
        self.status_lbl.setStyleSheet("color:#5B6B7F;")
        head.addWidget(self.status_lbl)
        lay.addLayout(head)

        self.deleted_banner = QLabel("This client is in the Deleted list. Click "
                                     "'Restore Client' to edit it again.")
        self.deleted_banner.setStyleSheet("background:#FDECEA;color:#C0392B;padding:6px;"
                                          "border-radius:4px;font-weight:bold;")
        self.deleted_banner.setVisible(False)
        lay.addWidget(self.deleted_banner)

        strip = QFrame()
        strip.setObjectName("Card")
        sl = QHBoxLayout(strip)
        sl.setContentsMargins(6, 4, 6, 4)
        self.m_age = Metric("Age")
        self.m_surplus = Metric("Monthly surplus")
        self.m_ratio = Metric("Savings ratio")
        self.m_networth = Metric("Net worth")
        for m in (self.m_age, self.m_surplus, self.m_ratio, self.m_networth):
            sl.addWidget(m, 1)
        lay.addWidget(strip)

        self.tabs = QTabWidget()
        self.tabs.addTab(_scroll(self._personal_tab()), "Personal")
        self.tabs.addTab(_scroll(self._cashflow_tab()), "Cash Flow")
        self.tabs.addTab(_scroll(self._assets_tab()), "Assets && Liabilities")
        self.tabs.addTab(_scroll(self._insurance_tab()), "Insurance")
        self.tabs.addTab(_scroll(self._tax_tab()), "Tax && Notes")
        lay.addWidget(self.tabs, 1)

        bottom = QHBoxLayout()
        self.btn_save = action_button("Save Client", "Save this client (Ctrl+S)")
        self.btn_save.clicked.connect(self.save)
        self.btn_delete = secondary_button("Delete Client",
                                           "Move this client to the Deleted list "
                                           "(can be restored later)")
        self.btn_delete.clicked.connect(lambda: self.handle_action("delete"))
        bottom.addWidget(self.btn_save)
        bottom.addWidget(self.btn_delete)
        bottom.addStretch(1)
        self.validation_lbl = QLabel()
        self.validation_lbl.setStyleSheet(f"color:{config.RED};font-weight:bold;")
        self.validation_lbl.setWordWrap(True)
        bottom.addWidget(self.validation_lbl, 2)
        lay.addLayout(bottom)
        return w

    # ---- field helpers
    def _line(self, key: str, tip: str, placeholder: str = "", max_len: int = 0,
              edit: QLineEdit | None = None) -> QLineEdit:
        e = edit or QLineEdit()
        e.setToolTip(tip)
        if placeholder:
            e.setPlaceholderText(placeholder)
        if max_len:
            e.setMaxLength(max_len)
        e.textEdited.connect(self._mark_dirty)
        self.fields[key] = e
        return e

    def _combo(self, key: str, items: list[str], tip: str) -> QComboBox:
        c = DropDown()
        c.addItems(items)
        c.setToolTip(tip)
        c.currentTextChanged.connect(self._mark_dirty)
        self.fields[key] = c
        return c

    def _table(self, cols: list[TableCol], totals: tuple[str, ...] = (),
               add_label: str = "Add Row") -> EditableTable:
        t = EditableTable(cols, totals, add_label)
        t.changed.connect(self._mark_dirty)
        return t

    # ---- tabs
    def _personal_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 12, 14, 12)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)

        name = self._line("full_name", "Client's full name as per PAN (required)",
                          "Full name (required)")
        dob = self._line("dob", "Type the 8 digits, e.g. 15061985 – the hyphens are added "
                         "for you and age is worked out automatically", edit=DateInput())
        dob.editingFinished.connect(self._update_age)
        self.age_lbl = QLabel()
        self.age_lbl.setStyleSheet(f"color:{config.GREEN};font-weight:bold;")
        dob_row = QHBoxLayout()
        dob_row.addWidget(dob, 1)
        dob_row.addWidget(self.age_lbl)
        dob_box = QWidget()
        dob_box.setLayout(dob_row)
        dob_row.setContentsMargins(0, 0, 0, 0)
        pan = self._line("pan", "Permanent Account Number, e.g. ABCDE1234F", "ABCDE1234F", 10)
        pan.textEdited.connect(lambda t: self._upper(pan))
        mobile = self._line("mobile", "10-digit mobile number", "10 digits", 10)
        email = self._line("email", "Email address for sending reports", "name@example.com")
        city = self._line("city", "City of residence")
        nominee = self._line("nominee", "Nominee name and relation, e.g. 'Asha Shah (Wife)'")
        address = QPlainTextEdit()
        address.setToolTip("Full residential address")
        address.setFixedHeight(64)
        address.textChanged.connect(self._mark_dirty)
        self.fields["address"] = address

        items = [
            ("Full name *", name), ("Date of birth", dob_box),
            ("Gender", self._combo("gender", cl.GENDERS, "Gender")),
            ("Marital status", self._combo("marital_status", cl.MARITAL, "Marital status")),
            ("Residential status", self._combo("residential_status", cl.RESIDENTIAL,
                                               "Resident, NRI or OCI – affects which "
                                               "products can be suggested")),
            ("Occupation", self._combo("occupation", cl.OCCUPATIONS,
                                       "Main occupation – helps judge income stability")),
            ("PAN", pan), ("Mobile", mobile), ("Email", email), ("City", city),
            ("Nominee", nominee),
        ]
        for i, (label, widget) in enumerate(items):
            r, c = divmod(i, 2)
            lbl = QLabel(label + ":")
            lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(lbl, r, c * 2)
            grid.addWidget(widget, r, c * 2 + 1)
        r = (len(items) + 1) // 2
        lbl = QLabel("Address:")
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        grid.addWidget(lbl, r, 0)
        grid.addWidget(address, r, 1, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        lay.addLayout(grid)

        lay.addWidget(section_title("Dependents"))
        self.t_dependents = self._table([
            TableCol("name", "Name", tip="Dependent's name"),
            TableCol("relation", "Relation", "choice", cl.RELATIONS, "Relation to the client"),
            TableCol("age", "Age", "int", tip="Age in years"),
        ], add_label="Add Dependent")
        lay.addWidget(self.t_dependents)
        lay.addStretch(1)
        return w

    def _cashflow_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.addWidget(section_title("Monthly income"))
        self.t_income = self._table([
            TableCol("type", "Type", "choice", cl.INCOME_TYPES, "Source of income"),
            TableCol("description", "Description", tip="e.g. employer name, property"),
            TableCol("amount", "Monthly amount (₹)", "amount", tip="Net monthly amount "
                     "(after tax) in rupees"),
        ], ("amount",), "Add Income")
        lay.addWidget(self.t_income)
        lay.addWidget(section_title("Monthly expenses"))
        self.t_expenses = self._table([
            TableCol("type", "Type", "choice", cl.EXPENSE_TYPES, "Kind of expense"),
            TableCol("description", "Description", tip="e.g. groceries, school fees"),
            TableCol("amount", "Monthly amount (₹)", "amount", tip="Average monthly amount; "
                     "convert yearly items to monthly (yearly ÷ 12)"),
        ], ("amount",), "Add Expense")
        lay.addWidget(self.t_expenses)
        self.emi_hint = QLabel()
        self.emi_hint.setStyleSheet("color:#5B6B7F;")
        self.emi_hint.setWordWrap(True)
        lay.addWidget(self.emi_hint)
        lay.addStretch(1)
        return w

    def _assets_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.addWidget(section_title("Existing investments"))
        self.t_investments = self._table([
            TableCol("type", "Type", "choice", cl.INVESTMENT_TYPES, "Kind of investment"),
            TableCol("name", "Scheme / name", tip="Scheme or account name"),
            TableCol("invested", "Invested (₹)", "amount", tip="Total amount invested so far"),
            TableCol("current", "Current value (₹)", "amount", tip="Value as on today"),
            TableCol("start_date", "Start date", "date", tip="DD-MM-YYYY"),
            TableCol("sip", "Monthly SIP (₹)", "amount", tip="Ongoing monthly SIP, if any"),
        ], ("invested", "current", "sip"), "Add Investment")
        lay.addWidget(self.t_investments)
        lay.addWidget(section_title("Property, gold, bank balance and other assets"))
        self.t_other = self._table([
            TableCol("type", "Type", "choice", cl.OTHER_ASSET_TYPES, "Kind of asset"),
            TableCol("description", "Description", tip="e.g. flat at Kothrud, SBI savings"),
            TableCol("value", "Current value (₹)", "amount", tip="Approximate market value"),
        ], ("value",), "Add Asset")
        lay.addWidget(self.t_other)
        lay.addWidget(section_title("Loans"))
        self.t_loans = self._table([
            TableCol("type", "Type", "choice", cl.LOAN_TYPES, "Kind of loan"),
            TableCol("lender", "Lender", tip="Bank / lender name"),
            TableCol("outstanding", "Outstanding (₹)", "amount", tip="Balance still to repay"),
            TableCol("emi", "EMI (₹)", "amount", tip="Monthly instalment"),
            TableCol("rate", "Rate (%)", "pct", tip="Annual interest rate"),
            TableCol("tenure", "Months left", "int", tip="Remaining tenure in months"),
        ], ("outstanding", "emi"), "Add Loan")
        lay.addWidget(self.t_loans)
        lay.addStretch(1)
        return w

    def _insurance_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.addWidget(section_title("Life insurance"))
        self.t_life = self._table([
            TableCol("type", "Type", "choice", cl.LIFE_TYPES, "Kind of life policy"),
            TableCol("insurer", "Insurer / policy", tip="Insurance company and policy name"),
            TableCol("cover", "Sum assured (₹)", "amount", tip="Life cover amount"),
            TableCol("premium", "Yearly premium (₹)", "amount", tip="Premium paid per year"),
        ], ("cover", "premium"), "Add Life Policy")
        lay.addWidget(self.t_life)
        lay.addWidget(section_title("Health insurance"))
        self.t_health = self._table([
            TableCol("type", "Type", "choice", cl.HEALTH_TYPES, "Kind of health policy"),
            TableCol("insurer", "Insurer / policy", tip="Insurance company and policy name"),
            TableCol("cover", "Cover (₹)", "amount", tip="Sum insured"),
            TableCol("premium", "Yearly premium (₹)", "amount", tip="Premium paid per year"),
        ], ("cover", "premium"), "Add Health Policy")
        lay.addWidget(self.t_health)
        lay.addStretch(1)
        return w

    def _tax_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.addWidget(section_title("Tax"))
        form = QFormLayout()
        form.addRow("Tax regime:", self._combo("tax_regime", cl.TAX_REGIMES,
                                                "Income-tax regime chosen by the client"))
        form.addRow("Tax slab:", self._combo("tax_slab", [""] + cl.TAX_SLABS,
                                              "Highest income-tax slab that applies"))
        lay.addLayout(form)
        lay.addWidget(section_title("Advisor notes"))
        notes = QPlainTextEdit()
        notes.setToolTip("Your private remarks about this client (not printed unless you "
                         "choose to)")
        notes.setPlaceholderText("Meeting notes, preferences, follow-ups…")
        notes.textChanged.connect(self._mark_dirty)
        self.fields["notes"] = notes
        lay.addWidget(notes, 1)
        return w

    # ================================================================ load / collect
    def _tables(self) -> dict[str, EditableTable]:
        return {"dependents": self.t_dependents, "income": self.t_income,
                "expenses": self.t_expenses, "investments": self.t_investments,
                "other_assets": self.t_other, "loans": self.t_loans,
                "life": self.t_life, "health": self.t_health}

    def _load(self, rec: dict[str, Any]) -> None:
        self._loading = True
        self.record = rec
        p = rec["personal"]
        for key in ("full_name", "dob", "pan", "mobile", "email", "city", "nominee"):
            self.fields[key].setText(p.get(key, ""))
        for key in ("gender", "marital_status", "residential_status", "occupation"):
            self.fields[key].setCurrentText(p.get(key, ""))
        self.fields["address"].setPlainText(p.get("address", ""))
        self.fields["tax_regime"].setCurrentText(rec["tax"].get("regime", "New"))
        self.fields["tax_slab"].setCurrentText(rec["tax"].get("slab", ""))
        self.fields["notes"].setPlainText(rec.get("notes", ""))
        self.t_dependents.set_rows(p.get("dependents", []))
        self.t_income.set_rows(rec["cashflow"].get("income", []))
        self.t_expenses.set_rows(rec["cashflow"].get("expenses", []))
        self.t_investments.set_rows(rec["assets"].get("investments", []))
        self.t_other.set_rows(rec["assets"].get("other_assets", []))
        self.t_loans.set_rows(rec["assets"].get("loans", []))
        self.t_life.set_rows(rec["insurance"].get("life", []))
        self.t_health.set_rows(rec["insurance"].get("health", []))
        self._clear_invalid()
        self.validation_lbl.clear()

        deleted = bool(rec.get("deleted"))
        self.deleted_banner.setVisible(deleted)
        self.tabs.setEnabled(not deleted)
        self.btn_save.setEnabled(not deleted)
        self.btn_delete.setEnabled(bool(rec.get("id")) and not deleted)
        if rec.get("id"):
            self.form_title.setText(f"{rec['id']}  –  {p.get('full_name', '')}")
            self.status_lbl.setText("Last saved: " + _nice_time(rec.get("modified", "")))
        else:
            self.form_title.setText("New client")
            self.status_lbl.setText("Not saved yet")
        self._loading = False
        self.dirty = False
        self._update_metrics()

    def _collect(self) -> dict[str, Any]:
        """Read the form into a record. Raises ValueError for bad table numbers."""
        rec = dict(self.record)
        f = self.fields
        rec["personal"] = {
            "full_name": f["full_name"].text().strip(),
            "dob": f["dob"].text().strip(),
            "gender": f["gender"].currentText(),
            "marital_status": f["marital_status"].currentText(),
            "residential_status": f["residential_status"].currentText(),
            "pan": f["pan"].text().strip().upper(),
            "mobile": f["mobile"].text().strip().replace(" ", ""),
            "email": f["email"].text().strip(),
            "address": f["address"].toPlainText().strip(),
            "city": f["city"].text().strip(),
            "occupation": f["occupation"].currentText(),
            "nominee": f["nominee"].text().strip(),
            "dependents": self.t_dependents.rows(),
        }
        rec["cashflow"] = {"income": self.t_income.rows(), "expenses": self.t_expenses.rows()}
        rec["assets"] = {"investments": self.t_investments.rows(),
                         "other_assets": self.t_other.rows(), "loans": self.t_loans.rows()}
        rec["insurance"] = {"life": self.t_life.rows(), "health": self.t_health.rows()}
        rec["tax"] = {"regime": f["tax_regime"].currentText(),
                      "slab": f["tax_slab"].currentText()}
        rec["notes"] = f["notes"].toPlainText()
        return rec

    # ================================================================ live figures
    def _mark_dirty(self, *_: Any) -> None:
        if self._loading:
            return
        self.dirty = True
        if self.record.get("id"):
            self.status_lbl.setText("Unsaved changes")
        self._update_metrics()

    def _update_age(self) -> None:
        """Show the age, or mark the date of birth red once it is complete but wrong."""
        dob = self.fields["dob"]
        text = dob.text().strip()
        error = cl.dob_error(text)
        age = None if error else cl.age_from_dob(text)
        self.m_age.set(f"{age} yrs" if age is not None else "-")
        show = bool(error) and (len(text) == 10 or not dob.hasFocus())
        self.age_lbl.setText("Invalid date" if show else
                             f"Age {age}" if age is not None else "")
        self.age_lbl.setToolTip(error if show else "")
        self.age_lbl.setStyleSheet(f"color:{config.RED if show else config.GREEN};"
                                   "font-weight:bold;")
        self._set_invalid(dob, show)

    def _update_metrics(self, *_: Any) -> None:
        self._update_age()
        try:
            rec = self._collect()
        except ValueError:
            return
        t = cl.totals(rec)
        good, bad = config.GREEN, config.RED
        self.m_surplus.set(inr(t["surplus"]), good if t["surplus"] >= 0 else bad)
        self.m_ratio.set(f"{t['savings_ratio']:.1f}%" if t["income"] else "-",
                         good if t["savings_ratio"] >= 20 else
                         (config.ORANGE_DARK if t["savings_ratio"] > 0 else bad))
        nw = t["net_worth"]
        self.m_networth.set(inr(nw) + (f"  ({lakh_crore(nw)})" if abs(nw) >= 1e5 else ""),
                            good if nw >= 0 else bad)
        listed_emi = sum(float(r.get("amount") or 0) for r in rec["cashflow"]["expenses"]
                         if r.get("type") == "EMIs")
        if t["loan_emis"] and abs(listed_emi - t["loan_emis"]) > 1:
            self.emi_hint.setText(
                f"ℹ  EMIs in the Loans table total {inr(t['loan_emis'])} per month, but "
                f"EMIs listed in expenses total {inr(listed_emi)}. Add them here so the "
                "surplus is correct.")
        else:
            self.emi_hint.setText("")

    # ================================================================ validation
    def _clear_invalid(self) -> None:
        for w in self.fields.values():
            if isinstance(w, QLineEdit):
                self._set_invalid(w, False)

    @staticmethod
    def _set_invalid(w: QLineEdit, on: bool) -> None:
        """Switch the red 'please check' look of a box on or off."""
        if bool(w.property("invalid")) != on:
            w.setProperty("invalid", on)
            w.style().unpolish(w)
            w.style().polish(w)

    def _show_invalid(self, keys: list[str]) -> None:
        self._clear_invalid()
        for k in keys:
            w = self.fields.get(k)
            if isinstance(w, QLineEdit):
                self._set_invalid(w, True)

    # ================================================================ actions
    def save(self) -> bool:
        if self.record.get("deleted"):
            return False
        try:
            rec = self._collect()
        except ValueError as exc:
            self.validation_lbl.setText(str(exc))
            QMessageBox.warning(self, "Please check", str(exc))
            return False
        errors = cl.validate(rec)
        if errors:
            self._show_invalid([k for k, _ in errors])
            self.tabs.setCurrentIndex(0)
            self.validation_lbl.setText(errors[0][1])
            QMessageBox.warning(self, "Please check the details",
                                "\n".join("• " + m for _, m in errors))
            return False
        self._clear_invalid()
        self.validation_lbl.clear()
        store = self.ctx.clients
        dup = store.find_duplicate(rec)
        if dup is not None:
            ans = QMessageBox.question(
                self, "Possible duplicate",
                f"{dup['id']} – {dup['personal'].get('full_name')} has the same PAN or "
                "mobile number.\n\nSave anyway?")
            if ans != QMessageBox.StandardButton.Yes:
                return False
        if rec.get("id"):
            # Start from the latest saved copy so data written by other screens
            # (risk profiles, goals, recommendations) is never overwritten.
            fresh = store.get(rec["id"])
            if fresh is not None:
                for key in ("personal", "cashflow", "assets", "insurance", "tax", "notes"):
                    fresh[key] = rec[key]
                rec = fresh
        try:
            saved = store.save(rec)
        except (OSError, CorruptDataError) as exc:
            log.exception("Saving client failed")
            QMessageBox.critical(self, "Could not save", f"The client was not saved:\n{exc}")
            return False
        log.info("Client saved: %s", saved["id"])
        self._load(cl._with_defaults(saved))
        self.ctx.set_current_client(saved["id"])
        self.ctx.clients_changed.emit()
        self._select_in_list(saved["id"])
        self.status_lbl.setText("Saved ✔  " + _nice_time(saved["modified"]))
        return True

    def confirm_discard(self) -> bool:
        """If there are unsaved changes ask Save / Discard / Cancel. True = go ahead."""
        if not self.dirty:
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Unsaved changes")
        name = self.fields["full_name"].text().strip() or "this client"
        box.setText(f"Save changes to {name}?")
        save = box.addButton("Save", QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton("Don't Save", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is save:
            return self.save()
        return box.clickedButton() is discard

    def new_client(self) -> None:
        if not self.confirm_discard():
            return
        self._load(cl.empty_client())
        self.table.clearSelection()
        self.ctx.set_current_client("")
        self.tabs.setCurrentIndex(0)
        self.fields["full_name"].setFocus()

    def open_client(self, client_id: str) -> bool:
        if client_id == self.record.get("id"):
            return True
        if not self.confirm_discard():
            self._select_in_list(self.record.get("id", ""))
            return False
        rec = self.ctx.clients.get(client_id)
        if rec is None:
            QMessageBox.warning(self, "Not found", f"Client {client_id} was not found.")
            return False
        if rec.get("deleted") and self.view.currentIndex() == 0:
            self.view.setCurrentIndex(1)
        self._load(rec)
        if not rec.get("deleted"):
            self.ctx.set_current_client(client_id)
        self._select_in_list(client_id)
        return True

    def delete_current(self) -> None:
        cid = self.record.get("id")
        if not cid or self.record.get("deleted"):
            QMessageBox.information(self, "Delete", "Open a saved client first.")
            return
        name = self.record["personal"].get("full_name", "")
        ans = QMessageBox.question(
            self, "Delete client",
            f"Move {cid} – {name} to the Deleted list?\n\n"
            "Nothing is lost: you can restore the client any time from "
            "'Deleted clients'.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.ctx.clients.soft_delete(cid)
        log.info("Client moved to Deleted list: %s", cid)
        self.dirty = False
        self._load(cl.empty_client())
        self.ctx.set_current_client("")
        self.ctx.clients_changed.emit()

    def restore_selected(self) -> None:
        cid = self.record.get("id")
        if not cid or not self.record.get("deleted"):
            QMessageBox.information(self, "Restore", "Select a deleted client first.")
            return
        self.ctx.clients.restore(cid)
        log.info("Client restored: %s", cid)
        self.view.setCurrentIndex(0)
        self.ctx.clients_changed.emit()
        rec = self.ctx.clients.get(cid)
        if rec:
            self._load(rec)
            self.ctx.set_current_client(cid)
            self._select_in_list(cid)
        QMessageBox.information(self, "Restored", f"{cid} is back in the active list.")

    def export(self, kind: str) -> None:
        store = self.ctx.clients
        if not store.all():
            QMessageBox.information(self, "Export", "There are no clients to export yet.")
            return
        folder = self.ctx.data_dir / "exports"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d")
        ext = "xlsx" if kind == "xlsx" else "csv"
        default = folder / f"Client_List_{stamp}.{ext}"
        flt = "Excel files (*.xlsx)" if ext == "xlsx" else "CSV files (*.csv)"
        path, _ = QFileDialog.getSaveFileName(self, "Export client list", str(default), flt)
        if not path:
            return
        try:
            if ext == "xlsx":
                biz = self.ctx.storage.load_settings()["business"].get("name", "")
                n = store.export_excel(Path(path), biz)
            else:
                n = store.export_csv(Path(path))
        except PermissionError:
            QMessageBox.warning(self, "File in use",
                                "Could not write the file. If it is open in Excel, close it "
                                "and try again.")
            return
        log.info("Exported %d clients to %s", n, path)
        ans = QMessageBox.question(self, "Exported",
                                   f"{n} clients exported to:\n{path}\n\nOpen the file now?")
        if ans == QMessageBox.StandardButton.Yes:
            import os
            os.startfile(path)  # type: ignore[attr-defined]

    # ================================================================ list
    def _view_changed(self) -> None:
        deleted = self.view.currentIndex() == 1
        self.btn_restore.setVisible(deleted)
        self.btn_new.setVisible(not deleted)
        self.refresh_list()

    def refresh_list(self) -> None:
        try:
            items = self.ctx.clients.search(self.search.text(),
                                            only_deleted=self.view.currentIndex() == 1)
        except CorruptDataError:
            items = []
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(items))
        for r, c in enumerate(sorted(items, key=lambda c: c.get("id", ""), reverse=True)):
            p = c.get("personal", {})
            vals = [c.get("id", ""), p.get("full_name", ""), p.get("mobile", ""),
                    p.get("pan", ""), p.get("city", "")]
            for col, v in enumerate(vals):
                self.table.setItem(r, col, SortItem(v))
        self.table.setSortingEnabled(True)
        total = len(self.ctx.clients.all(only_deleted=self.view.currentIndex() == 1))
        self.count_lbl.setText(f"{len(items)} of {total}" if self.search.text() else f"{total}")
        self._select_in_list(self.record.get("id", ""))

    def _select_in_list(self, client_id: str) -> None:
        self.table.blockSignals(True)
        self.table.clearSelection()
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item and item.text() == client_id and client_id:
                self.table.selectRow(r)
                break
        self.table.blockSignals(False)

    def _row_clicked(self, row: int, _col: int) -> None:
        item = self.table.item(row, 0)
        if item:
            self.open_client(item.text())

    def set_search(self, text: str) -> None:
        self.view.setCurrentIndex(0)
        self.search.setText(text)
        if self.table.rowCount() == 1:
            self.open_client(self.table.item(0, 0).text())

    def _on_data_dir_changed(self) -> None:
        self.dirty = False
        self._load(cl.empty_client())
        self.refresh_list()

    # ================================================================ BasePage hooks
    def _upper(self, e: QLineEdit) -> None:
        pos = e.cursorPosition()
        e.setText(e.text().upper())
        e.setCursorPosition(pos)

    def handle_action(self, action: str) -> bool:
        if action in ("new", "clear"):
            self.new_client()
        elif action == "save":
            self.save()
        elif action == "search":
            self.search.setFocus()
            self.search.selectAll()
        elif action == "delete":
            self.delete_current()
        else:
            return False
        return True

    def has_unsaved_changes(self) -> bool:
        return self.dirty

    def on_shown(self) -> None:
        """Follow a client chosen on another screen (unless this form has edits)."""
        cid = self.ctx.current_client_id
        if cid and cid != self.record.get("id") and not self.dirty:
            self.open_client(cid)


def _nice_time(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d-%m-%Y %I:%M %p")
    except (TypeError, ValueError):
        return ""

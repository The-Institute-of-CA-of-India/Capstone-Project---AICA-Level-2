# Split Mate (Sm) - Smart Group Expense Manager
# Single-file PySide6 application. Beginner-friendly comments are included throughout.
# All financial amounts are stored as decimal strings in SQLite and calculated with Decimal.

import os
import sys
import sqlite3
import shutil
import subprocess
import logging
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from datetime import date, datetime
from pathlib import Path

APP_NAME = "Split Mate (Sm)"
APP_DIR = Path(os.getenv("APPDATA", str(Path.home()))) / "SplitMate"
DB_PATH = APP_DIR / "splitmate.db"
LOG_PATH = APP_DIR / "splitmate.log"

def resource_path(relative_path):
    """Resolve bundled assets in development and PyInstaller builds."""
    base_path = getattr(sys, "_MEIPASS", str(Path(__file__).resolve().parent))
    return str(Path(base_path) / relative_path)

GENERAL_SCOPE_ID = 1
ZERO = Decimal("0")

from PySide6.QtCore import Qt, QDate, Signal, QRectF, QTimer
from PySide6.QtGui import QFont, QColor, QPainter, QIcon
from PySide6.QtCharts import QChart, QChartView, QPieSeries
import pyqtgraph as pg
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QTableWidget, QTableWidgetItem, QMessageBox,
    QInputDialog, QLineEdit, QComboBox, QDialog, QFormLayout, QDateEdit,
    QDoubleSpinBox, QTextEdit, QCheckBox, QStackedWidget, QListWidget,
    QListWidgetItem, QFileDialog, QGroupBox, QHeaderView, QAbstractItemView,
    QTabWidget, QSpinBox, QSizePolicy
)

APP_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(filename=str(LOG_PATH), level=logging.ERROR,
                    format="%(asctime)s %(levelname)s %(message)s")


# ------------------------- Money and database helpers -------------------------
def money(value, currency="OMR"):
    """Convert a value to a currency amount using Decimal and currency precision."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Please enter a valid monetary amount.")
    if not amount.is_finite() or amount < ZERO:
        raise ValueError("Amounts must be valid, non-negative numbers.")
    decimals = 3 if currency.upper() == "OMR" else 2
    quantum = Decimal("1").scaleb(-decimals)
    return amount.quantize(quantum, rounding=ROUND_HALF_UP)


def fmt(value, currency="OMR"):
    decimals = 3 if currency.upper() == "OMR" else 2
    return f"{Decimal(str(value)).quantize(Decimal('1').scaleb(-decimals), rounding=ROUND_HALF_UP):,.{decimals}f} {currency}"


class Database:
    """Owns the SQLite connection and creates the application's tables."""
    def __init__(self):
        self.conn = sqlite3.connect(str(DB_PATH))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.create_tables()

    def create_tables(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS participants(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            email TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS scopes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('GENERAL','GROUP')),
            currency TEXT NOT NULL DEFAULT 'OMR',
            budget TEXT DEFAULT '',
            settlement_method TEXT NOT NULL DEFAULT 'DIRECT',
            status TEXT NOT NULL DEFAULT 'ACTIVE',
            start_date TEXT DEFAULT '',
            end_date TEXT DEFAULT '',
            description TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS scope_participants(
            scope_id INTEGER NOT NULL REFERENCES scopes(id),
            participant_id INTEGER NOT NULL REFERENCES participants(id),
            PRIMARY KEY(scope_id, participant_id)
        );
        CREATE TABLE IF NOT EXISTS expenses(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope_id INTEGER NOT NULL REFERENCES scopes(id),
            expense_date TEXT NOT NULL,
            description TEXT NOT NULL,
            amount TEXT NOT NULL,
            category TEXT NOT NULL,
            split_method TEXT NOT NULL,
            notes TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS expense_payers(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_id INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
            participant_id INTEGER NOT NULL REFERENCES participants(id),
            amount TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS expense_allocations(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_id INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
            participant_id INTEGER NOT NULL REFERENCES participants(id),
            amount TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS settlements(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope_id INTEGER NOT NULL REFERENCES scopes(id),
            payer_id INTEGER NOT NULL REFERENCES participants(id),
            recipient_id INTEGER NOT NULL REFERENCES participants(id),
            settlement_date TEXT NOT NULL,
            amount TEXT NOT NULL,
            payment_method TEXT NOT NULL DEFAULT 'Cash',
            active INTEGER NOT NULL DEFAULT 1,
            note TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS categories(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS audit_log(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_time TEXT NOT NULL,
            action TEXT NOT NULL,
            record_type TEXT NOT NULL,
            record_id INTEGER,
            detail TEXT DEFAULT ''
        );
        """)
        self.conn.execute(
            "INSERT OR IGNORE INTO scopes(id,name,kind,currency,settlement_method,status) VALUES(1,'General Expenses','GENERAL','OMR','DIRECT','ACTIVE')")
        for cat in ["Groceries", "Accommodation", "Transportation", "Dining",
                    "Utilities", "Entertainment", "Household", "Badminton", "Games", "Gift", "Miscellaneous"]:
            self.conn.execute("INSERT OR IGNORE INTO categories(name) VALUES(?)", (cat,))
        self.conn.commit()

    def audit(self, action, record_type, record_id=None, detail=""):
        self.conn.execute("INSERT INTO audit_log(event_time,action,record_type,record_id,detail) VALUES(?,?,?,?,?)",
                          (datetime.now().isoformat(timespec="seconds"), action, record_type, record_id, detail))
        self.conn.commit()

    def rows(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    def close(self):
        self.conn.close()


DB = Database()


def participants(active_only=True):
    sql = "SELECT * FROM participants"
    if active_only:
        sql += " WHERE active=1"
    return DB.rows(sql + " ORDER BY name")


def scopes(kind=None, active_only=False):
    sql, params = "SELECT * FROM scopes WHERE 1=1", []
    if kind:
        sql += " AND kind=?"; params.append(kind)
    if active_only:
        sql += " AND status='ACTIVE'"
    return DB.rows(sql + " ORDER BY id", params)


def scope_name(scope_id):
    row = DB.one("SELECT name FROM scopes WHERE id=?", (scope_id,))
    return row["name"] if row else "Unknown"


def currency_for(scope_id):
    row = DB.one("SELECT currency FROM scopes WHERE id=?", (scope_id,))
    return row["currency"] if row else "OMR"


def add_audit_safe(action, typ, rid, detail=""):
    try:
        DB.audit(action, typ, rid, detail)
    except Exception:
        pass


# ------------------------- Financial calculation engine -------------------------
def calculate_balances(scope_id):
    """Net balance = paid - allocated + settlements paid - settlements received."""
    result = {p["id"]: ZERO for p in participants(active_only=False)}
    for r in DB.rows("""SELECT ep.participant_id, ep.amount
                        FROM expense_payers ep JOIN expenses e ON e.id=ep.expense_id
                        WHERE e.scope_id=?""", (scope_id,)):
        result[r["participant_id"]] = result.get(r["participant_id"], ZERO) + Decimal(r["amount"])
    for r in DB.rows("""SELECT ea.participant_id, ea.amount
                        FROM expense_allocations ea JOIN expenses e ON e.id=ea.expense_id
                        WHERE e.scope_id=?""", (scope_id,)):
        result[r["participant_id"]] = result.get(r["participant_id"], ZERO) - Decimal(r["amount"])
    for r in DB.rows("SELECT * FROM settlements WHERE scope_id=? AND active=1", (scope_id,)):
        amount = Decimal(r["amount"])
        result[r["payer_id"]] = result.get(r["payer_id"], ZERO) + amount
        result[r["recipient_id"]] = result.get(r["recipient_id"], ZERO) - amount
    return result


def settlement_suggestions(scope_id, method=None):
    """Return suggested payments for this ledger only."""
    method = method or DB.one("SELECT settlement_method FROM scopes WHERE id=?", (scope_id,))["settlement_method"]
    balances = calculate_balances(scope_id)
    debtors = [[pid, -bal] for pid, bal in balances.items() if bal < 0]
    creditors = [[pid, bal] for pid, bal in balances.items() if bal > 0]
    debtors.sort(key=lambda x: x[1], reverse=True)
    creditors.sort(key=lambda x: x[1], reverse=True)
    suggestions = []
    if method == "OPTIMISED":
        # Greedy matching generally produces a practical low-transaction settlement plan.
        i = j = 0
        while i < len(debtors) and j < len(creditors):
            amount = min(debtors[i][1], creditors[j][1])
            if amount > ZERO:
                suggestions.append((debtors[i][0], creditors[j][0], amount))
            debtors[i][1] -= amount
            creditors[j][1] -= amount
            if debtors[i][1] == ZERO: i += 1
            if creditors[j][1] == ZERO: j += 1
    else:
        # Direct method spreads each debtor's amount across creditors proportionately.
        # This is intentionally straightforward and can produce more payment lines.
        total_credit = sum((x[1] for x in creditors), ZERO)
        if total_credit:
            for debtor_id, debt in debtors:
                remaining = debt
                for idx, (creditor_id, credit) in enumerate(creditors):
                    if remaining <= ZERO or credit <= ZERO:
                        continue
                    share = min(remaining, credit, (debt * credit / total_credit).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))
                    if share > ZERO:
                        suggestions.append((debtor_id, creditor_id, share))
                        creditors[idx][1] -= share
                        remaining -= share
                # Allocate any rounding remainder to the first creditor with a balance.
                for idx, (creditor_id, credit) in enumerate(creditors):
                    if remaining <= ZERO: break
                    if credit > ZERO:
                        share = min(remaining, credit)
                        suggestions.append((debtor_id, creditor_id, share))
                        creditors[idx][1] -= share
                        remaining -= share
    return suggestions


def validate_scope_totals(scope_id):
    """Checks that each expense's payers and allocations both equal its total."""
    for e in DB.rows("SELECT * FROM expenses WHERE scope_id=?", (scope_id,)):
        paid = sum((Decimal(r["amount"]) for r in DB.rows("SELECT amount FROM expense_payers WHERE expense_id=?", (e["id"],))), ZERO)
        allocated = sum((Decimal(r["amount"]) for r in DB.rows("SELECT amount FROM expense_allocations WHERE expense_id=?", (e["id"],))), ZERO)
        if paid != Decimal(e["amount"]) or allocated != Decimal(e["amount"]):
            raise ValueError(f"Expense {e['id']} does not balance.")


# ------------------------- Dialogs -------------------------
class ParticipantDialog(QDialog):
    def __init__(self, parent=None, record=None):
        super().__init__(parent)
        self.setWindowTitle("Participant")
        self.name = QLineEdit(record["name"] if record else "")
        self.email = QLineEdit(record["email"] if record else "")
        self.phone = QLineEdit(record["phone"] if record else "")
        form = QFormLayout(self)
        form.addRow("Name *", self.name); form.addRow("Email", self.email); form.addRow("Phone", self.phone)
        buttons = QHBoxLayout()
        save = QPushButton("Save"); cancel = QPushButton("Cancel")
        save.clicked.connect(self.accept); cancel.clicked.connect(self.reject)
        buttons.addWidget(save); buttons.addWidget(cancel); form.addRow(buttons)

    def values(self):
        if not self.name.text().strip():
            raise ValueError("Participant name is required.")
        return self.name.text().strip(), self.email.text().strip(), self.phone.text().strip()


class GroupDialog(QDialog):
    def __init__(self, parent=None, record=None):
        super().__init__(parent)
        self.setWindowTitle("Expense Group")
        self.name = QLineEdit(record["name"] if record else "")
        self.currency = QComboBox(); self.currency.addItems(["OMR", "USD", "EUR", "GBP", "INR", "AED", "SAR"])
        self.budget = QLineEdit(record["budget"] if record else "")
        self.method = QComboBox(); self.method.addItem("Simplified / Direct", "DIRECT"); self.method.addItem("Optimised", "OPTIMISED")
        self.start = QDateEdit(QDate.currentDate()); self.start.setCalendarPopup(True)
        self.end = QDateEdit(QDate.currentDate()); self.end.setCalendarPopup(True)
        self.description = QTextEdit(); self.description.setMaximumHeight(65)
        if record:
            self.currency.setCurrentText(record["currency"])
            self.method.setCurrentIndex(self.method.findData(record["settlement_method"]))
            if record["start_date"]: self.start.setDate(QDate.fromString(record["start_date"], "yyyy-MM-dd"))
            if record["end_date"]: self.end.setDate(QDate.fromString(record["end_date"], "yyyy-MM-dd"))
            self.description.setPlainText(record["description"])
        form = QFormLayout(self)
        form.addRow("Group name *", self.name); form.addRow("Currency", self.currency)
        form.addRow("Optional budget", self.budget); form.addRow("Settlement method", self.method)
        form.addRow("Start date", self.start); form.addRow("End date", self.end)
        form.addRow("Description", self.description)
        buttons = QHBoxLayout(); save = QPushButton("Save"); cancel = QPushButton("Cancel")
        save.clicked.connect(self.accept); cancel.clicked.connect(self.reject)
        buttons.addWidget(save); buttons.addWidget(cancel); form.addRow(buttons)

    def values(self):
        if not self.name.text().strip(): raise ValueError("Group name is required.")
        budget = self.budget.text().strip()
        if budget: budget = str(money(budget, self.currency.currentText()))
        return (self.name.text().strip(), self.currency.currentText(), budget,
                self.method.currentData(), self.start.date().toString("yyyy-MM-dd"),
                self.end.date().toString("yyyy-MM-dd"), self.description.toPlainText())


class ExpenseDialog(QDialog):
    """Two-column expense editor; participant selection remains on the right."""
    def __init__(self, parent=None, record_id=None, force_general=False):
        super().__init__(parent)
        self.record_id = record_id
        self.editing = record_id is not None
        self.setWindowTitle("Edit Expense" if self.editing else "Record Expense")
        self.resize(1120, 680)
        self.setMinimumSize(980, 600)

        self.scope = QComboBox()
        for s in scopes():
            self.scope.addItem(s["name"], s["id"])
        self.exp_date = QDateEdit(QDate.currentDate()); self.exp_date.setCalendarPopup(True)
        self.description = QLineEdit()
        self.amount = QLineEdit()
        self.category = QComboBox(); self.category.setEditable(True)
        for c in DB.rows("SELECT name FROM categories ORDER BY name"):
            self.category.addItem(c["name"])
        self.method = QComboBox(); self.method.addItems(["Equal", "Custom Amount", "Percentage", "Shares"])
        self.notes = QLineEdit()
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Participant", "Include", "Paid", "Split value"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)

        left = QWidget()
        left_form = QFormLayout(left)
        left_form.addRow("Ledger / group", self.scope)
        left_form.addRow("Date", self.exp_date)
        left_form.addRow("Description *", self.description)
        left_form.addRow("Total amount *", self.amount)
        left_form.addRow("Category", self.category)
        left_form.addRow("Split method", self.method)
        left_form.addRow("Notes", self.notes)
        left_form.addRow(QLabel("Enter expense details and payer contributions."))

        right = QWidget()
        right_layout = QVBoxLayout(right)
        heading = QLabel("Participants and allocations")
        heading.setStyleSheet("font-size:13pt;font-weight:bold;color:#123d65;")
        right_layout.addWidget(heading)
        right_layout.addWidget(QLabel("Frequent participants appear first. Tick Include for beneficiaries."))
        right_layout.addWidget(self.table)

        columns = QHBoxLayout()
        columns.addWidget(left, 2)
        columns.addWidget(right, 3)
        actions = QHBoxLayout()
        actions.addStretch()
        save = QPushButton("Save Changes" if self.editing else "Save Expense")
        cancel = QPushButton("Cancel")
        save.clicked.connect(self.accept); cancel.clicked.connect(self.reject)
        actions.addWidget(save); actions.addWidget(cancel)
        layout = QVBoxLayout(self)
        layout.addLayout(columns, 1); layout.addLayout(actions)

        self.original_payers = {}
        self.original_allocations = {}
        if self.editing:
            self.load_existing_record()
        self.scope.currentIndexChanged.connect(self.load_people)
        self.method.currentIndexChanged.connect(self.update_headers)
        if force_general:
            self.scope.setCurrentIndex(self.scope.findData(GENERAL_SCOPE_ID))
            self.scope.setEnabled(False)
        self.load_people()

    def load_existing_record(self):
        rec = DB.one("SELECT * FROM expenses WHERE id=?", (self.record_id,))
        if not rec:
            raise ValueError("The selected expense could not be found.")
        self.original_scope_id = rec["scope_id"]
        self.original_currency = currency_for(rec["scope_id"])
        self.scope.setCurrentIndex(self.scope.findData(rec["scope_id"]))
        self.exp_date.setDate(QDate.fromString(rec["expense_date"], "yyyy-MM-dd"))
        self.description.setText(rec["description"])
        self.amount.setText(rec["amount"])
        self.category.setCurrentText(rec["category"])
        self.notes.setText(rec["notes"] or "")
        method_map = {"EQUAL": "Equal", "CUSTOM AMOUNT": "Custom Amount",
                      "PERCENTAGE": "Percentage", "SHARES": "Shares"}
        self.method.setCurrentText(method_map.get(rec["split_method"].upper(), "Custom Amount"))
        self.original_payers = {r["participant_id"]: Decimal(r["amount"])
            for r in DB.rows("SELECT * FROM expense_payers WHERE expense_id=?", (self.record_id,))}
        self.original_allocations = {r["participant_id"]: Decimal(r["amount"])
            for r in DB.rows("SELECT * FROM expense_allocations WHERE expense_id=?", (self.record_id,))}

    def participation_frequency(self, pid):
        row = DB.one("""
            SELECT COUNT(DISTINCT expense_id) AS n FROM (
                SELECT e.id AS expense_id FROM expenses e
                JOIN expense_payers p ON p.expense_id=e.id WHERE p.participant_id=?
                UNION
                SELECT e.id AS expense_id FROM expenses e
                JOIN expense_allocations a ON a.expense_id=e.id WHERE a.participant_id=?
            )
        """, (pid, pid))
        return row["n"] if row else 0

    def load_people(self):
        if self.scope.currentData() is None:
            return
        sid = self.scope.currentData()
        group_ids = {r["participant_id"] for r in DB.rows(
            "SELECT participant_id FROM scope_participants WHERE scope_id=?", (sid,))}
        old_ids = set(self.original_payers) | set(self.original_allocations) if self.editing else set()
        people = []
        for person in participants(active_only=False):
            if not person["active"] and person["id"] not in old_ids:
                continue
            if sid != GENERAL_SCOPE_ID and group_ids and person["id"] not in group_ids and person["id"] not in old_ids:
                continue
            people.append((self.participation_frequency(person["id"]), person))
        people.sort(key=lambda x: (-x[0], x[1]["name"].casefold()))

        self.table.setRowCount(0)
        total = Decimal(self.amount.text()) if self.amount.text().strip() else ZERO
        for frequency, person in people:
            row = self.table.rowCount(); self.table.insertRow(row)
            name = QTableWidgetItem(person["name"]); name.setData(Qt.ItemDataRole.UserRole, person["id"])
            name.setToolTip(f"Included in {frequency} previous expense(s)")
            self.table.setItem(row, 0, name)
            include = QCheckBox()
            include.setChecked(self.original_allocations.get(person["id"], ZERO) > ZERO
                               if self.editing else bool(person["active"]))
            self.table.setCellWidget(row, 1, include)
            paid = self.original_payers.get(person["id"], ZERO) if self.editing else ZERO
            self.table.setItem(row, 2, QTableWidgetItem(str(paid)))
            allocated = self.original_allocations.get(person["id"], ZERO)
            if self.editing and self.method.currentText() == "Percentage" and total > ZERO and allocated:
                split_value = str((allocated * Decimal("100") / total).quantize(Decimal("0.01")))
            elif self.editing and allocated:
                split_value = str(allocated)
            else:
                split_value = "1"
            self.table.setItem(row, 3, QTableWidgetItem(split_value))

    def update_headers(self):
        self.table.setHorizontalHeaderLabels(["Participant", "Include", "Paid", self.method.currentText() + " value"])

    def values(self):
        sid = self.scope.currentData()
        currency = currency_for(sid)
        if self.editing and sid != self.original_scope_id:
            raise ValueError("An existing expense cannot be moved to another ledger.")
        if self.editing and currency != self.original_currency:
            raise ValueError("The ledger currency differs from the original expense currency.")
        total = money(self.amount.text(), currency)
        if total <= ZERO:
            raise ValueError("Expense amount must be greater than zero.")
        if not self.description.text().strip():
            raise ValueError("Description is required.")
        payers, beneficiaries = [], []
        for row in range(self.table.rowCount()):
            pid = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            paid = money(self.table.item(row, 2).text().strip() or "0", currency)
            if paid > ZERO:
                payers.append((pid, paid))
            if self.table.cellWidget(row, 1).isChecked():
                beneficiaries.append((pid, self.table.item(row, 3).text().strip() or "0"))
        if not payers:
            raise ValueError("Enter at least one payer contribution.")
        if sum((x[1] for x in payers), ZERO) != total:
            raise ValueError("Total payer contributions must equal the expense amount.")
        if not beneficiaries:
            raise ValueError("Select at least one beneficiary.")

        method = self.method.currentText()
        quantum = Decimal("1").scaleb(-(3 if currency == "OMR" else 2))
        allocations = []
        if method == "Equal":
            base = (total / Decimal(len(beneficiaries))).quantize(quantum, rounding=ROUND_HALF_UP)
            allocations = [[pid, base] for pid, _ in beneficiaries]
            allocations[-1][1] += total - sum((x[1] for x in allocations), ZERO)
        elif method == "Custom Amount":
            allocations = [[pid, money(value, currency)] for pid, value in beneficiaries]
            if sum((x[1] for x in allocations), ZERO) != total:
                raise ValueError("Custom allocations must add up to the total expense.")
        elif method == "Percentage":
            values = [Decimal(v) for _, v in beneficiaries]
            if any(v < ZERO for v in values) or sum(values, ZERO) != Decimal("100"):
                raise ValueError("Percentage allocations must total exactly 100.")
            allocations = [[pid, (total * pct / Decimal("100")).quantize(quantum, rounding=ROUND_HALF_UP)]
                           for (pid, _), pct in zip(beneficiaries, values)]
            allocations[-1][1] += total - sum((x[1] for x in allocations), ZERO)
        else:
            values = [Decimal(v) for _, v in beneficiaries]
            if any(v <= ZERO for v in values):
                raise ValueError("Share values must be greater than zero.")
            total_shares = sum(values, ZERO)
            allocations = [[pid, (total * share / total_shares).quantize(quantum, rounding=ROUND_HALF_UP)]
                           for (pid, _), share in zip(beneficiaries, values)]
            allocations[-1][1] += total - sum((x[1] for x in allocations), ZERO)

        return (sid, self.exp_date.date().toString("yyyy-MM-dd"), self.description.text().strip(),
                total, self.category.currentText().strip() or "Miscellaneous", method.upper(),
                self.notes.text().strip(), payers, allocations)


# ------------------------- Main application window -------------------------


class MemberTreemap(QWidget):
    """A directly painted proportional treemap; independent of QtCharts rendering."""
    memberDoubleClicked = Signal(str)

    COLORS = ["#168BE1", "#12A58B", "#F08A18", "#8757E8", "#E45B75",
              "#16A6B8", "#D5A021", "#54758E", "#159B69", "#C05A9B",
              "#6B78D1", "#B36A35"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        self.tiles = []
        self.setMinimumHeight(360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)

    def set_items(self, items):
        cleaned = []
        for name, value in items:
            try:
                amount = float(value)
            except (TypeError, ValueError):
                continue
            if amount > 0:
                cleaned.append((str(name), amount))
        self.items = sorted(cleaned, key=lambda x: x[1], reverse=True)
        self.update()

    def _layout(self, items, rect, output):
        if not items:
            return
        if len(items) == 1:
            output.append((items[0][0], items[0][1], QRectF(rect)))
            return

        total = sum(v for _, v in items)
        cumulative = 0.0
        split_at = 1
        best = float("inf")
        for i in range(1, len(items)):
            cumulative += items[i - 1][1]
            score = abs((cumulative / total) - 0.5)
            if score < best:
                best = score
                split_at = i

        left_items, right_items = items[:split_at], items[split_at:]
        ratio = sum(v for _, v in left_items) / total
        if rect.width() >= rect.height():
            first = QRectF(rect.x(), rect.y(), rect.width() * ratio, rect.height())
            second = QRectF(rect.x() + first.width(), rect.y(),
                            rect.width() - first.width(), rect.height())
        else:
            first = QRectF(rect.x(), rect.y(), rect.width(), rect.height() * ratio)
            second = QRectF(rect.x(), rect.y() + first.height(),
                            rect.width(), rect.height() - first.height())
        self._layout(left_items, first, output)
        self._layout(right_items, second, output)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#FFFFFF"))
        self.tiles = []

        if not self.items:
            painter.setPen(QColor("#718096"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                             "No expense allocations found for this group.")
            return

        bounds = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        self._layout(self.items, bounds, self.tiles)
        color_map = {
            name: QColor(self.COLORS[i % len(self.COLORS)])
            for i, (name, _) in enumerate(self.items)
        }
        total = sum(value for _, value in self.items)

        for name, value, rect in self.tiles:
            tile = rect.adjusted(2, 2, -2, -2)
            if tile.width() < 2 or tile.height() < 2:
                continue
            painter.fillRect(tile, color_map[name])
            painter.setPen(QColor("#FFFFFF"))
            if tile.width() >= 68 and tile.height() >= 30:
                font = QFont("Segoe UI", 9)
                font.setBold(True)
                painter.setFont(font)
                painter.drawText(tile.adjusted(7, 5, -5, -5),
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                                 name)
            if tile.width() >= 100 and tile.height() >= 52:
                painter.setFont(QFont("Segoe UI", 8))
                percent = value / total * 100 if total else 0
                painter.drawText(tile.adjusted(7, 24, -5, -5),
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                                 f"{value:,.3f}  ({percent:.1f}%)")

    def mouseMoveEvent(self, event):
        pos = event.position()
        for name, value, rect in self.tiles:
            if rect.contains(pos):
                total = sum(v for _, v in self.items)
                pct = (value / total * 100) if total else 0
                self.setToolTip(f"{name}\\nAllocated share: {value:,.3f}\\nShare: {pct:.1f}%")
                return
        self.setToolTip("Each tile represents a participant's allocated expense share.")

    def mouseDoubleClickEvent(self, event):
        pos = event.position()
        for name, value, rect in self.tiles:
            if rect.contains(pos):
                self.memberDoubleClicked.emit(name)
                return
        super().mouseDoubleClickEvent(event)



class SplitMate(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowIcon(QIcon(resource_path('assets/splitmate.ico')))
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 800)
        self.setMinimumSize(1000, 650)
        root = QWidget(); self.setCentralWidget(root)
        outer = QVBoxLayout(root); outer.setContentsMargins(16, 12, 16, 14); outer.setSpacing(12)
        # Compact horizontal navigation inspired by the supplied dashboard reference.
        header = QWidget(); header.setObjectName("topHeader")
        header_layout = QHBoxLayout(header); header_layout.setContentsMargins(14, 7, 14, 7); header_layout.setSpacing(14)
        brand = QLabel("●  Split Mate")
        brand.setObjectName("brandLabel")
        header_layout.addWidget(brand)
        self.nav = QListWidget(); self.nav.setFlow(QListWidget.Flow.LeftToRight)
        self.nav.setWrapping(False); self.nav.setSpacing(3); self.nav.setFixedHeight(42); self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.nav.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.nav.addItems(["Dashboard", "Analysis", "Participants", "Expense Groups", "General Expenses",
                           "All Transactions", "Settlements", "Reports", "Settings", "Member Breakdown"])
        header_layout.addWidget(self.nav, 1)
        outer.addWidget(header)
        self.stack = QStackedWidget(); outer.addWidget(self.stack, 1)
        self.pages = []
        for builder in [self.dashboard_page, self.analysis_page, self.participants_page, self.groups_page,
                        self.general_page, self.transactions_page, self.settlements_page,
                        self.reports_page, self.settings_page, self.member_breakdown_page]:
            page = QWidget(); builder(page); self.stack.addWidget(page); self.pages.append(page)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        self.apply_style()
        self.refresh_all()
        QTimer.singleShot(150, self.refresh_dashboard_charts)

    def apply_style(self):
        self.setStyleSheet("""
        QMainWindow, QWidget { background:#EAF5F8; color:#243447; font-family:"Segoe UI"; font-size:10pt; }
        QWidget#topHeader { background:#FFFFFF; border:1px solid #DCE8EE; border-radius:15px; }
        QLabel#brandLabel { color:#243447; font-size:15pt; font-weight:800; padding:4px 8px; }
        QListWidget { background:transparent; color:#536273; border:0; padding:2px; font-weight:650; }
        QListWidget::item { padding:10px 13px; margin:2px 3px; border-radius:12px; }
        QListWidget::item:selected { background:#168BE1; color:white; border:0; }
        QListWidget::item:focus { outline:0; border:0; }
        QPushButton { background:#168BE1; color:white; border:0; border-radius:10px; padding:10px 16px; font-weight:700; }
        QPushButton:hover { background:#0877C8; }
        QPushButton:pressed { background:#075F9F; }
        QLineEdit, QComboBox, QDateEdit, QTextEdit, QDoubleSpinBox, QSpinBox { background:white; border:1px solid #D5E1E8; border-radius:8px; padding:8px; selection-background-color:#168BE1; }
        QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus { border:1px solid #168BE1; }
        QTableWidget { background:white; alternate-background-color:#F5FAFC; gridline-color:#E8EEF2; border:1px solid #DCE7ED; border-radius:12px; selection-background-color:#E1F1FC; selection-color:#173B5E; }
        QHeaderView::section { background:#F0F6F9; color:#405366; padding:10px 7px; border:0; border-bottom:1px solid #DCE7ED; font-weight:700; }
        QGroupBox { background:white; border:1px solid #DCE7ED; border-radius:14px; margin-top:12px; padding:13px; font-weight:750; }
        QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 5px; color:#334155; }
        QLabel { background:transparent; }
        QScrollBar:vertical { background:#EDF3F6; width:11px; margin:2px; }
        QScrollBar::handle:vertical { background:#B8CAD5; min-height:24px; border-radius:5px; }
        """)
        self.nav.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))

    def page_layout(self, page, title, subtitle=""):
        layout = QVBoxLayout(page); layout.setContentsMargins(22, 18, 22, 18); layout.setSpacing(12)
        heading = QLabel(title); heading.setStyleSheet("font-size:23pt;font-weight:800;color:#172B43;")
        layout.addWidget(heading)
        if subtitle:
            sub = QLabel(subtitle); sub.setStyleSheet("color:#718096;font-size:10pt;"); layout.addWidget(sub)
        return layout

    def make_table(self, headers):
        table = QTableWidget(0, len(headers)); table.setHorizontalHeaderLabels(headers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setAlternatingRowColors(True)
        return table

    def dashboard_page(self, page):
        l = self.page_layout(page, "Welcome back to Split Mate",
                             "Your personal expense dashboard with member-level spending insights.")
        self.cards = QGridLayout()
        self.cards.setHorizontalSpacing(12)
        self.cards.setVerticalSpacing(10)
        l.addLayout(self.cards)

        actions_box = QGroupBox("Quick Actions")
        actions = QHBoxLayout(actions_box)
        for text, callback, colour in [
            ("Add Expense", lambda: self.add_expense(), "#168BE1"),
            ("Create Group", self.add_group, "#12A58B"),
            ("Add Participant", self.add_participant, "#8757E8"),
            ("Settle Payment", lambda: self.nav.setCurrentRow(6), "#F08A18")
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet(
                f"QPushButton{{background:{colour};color:white;border:0;border-radius:11px;"
                "padding:12px 16px;font-weight:700;}"
                f"QPushButton:hover{{background:{colour};}}"
            )
            btn.clicked.connect(callback)
            actions.addWidget(btn)
        l.addWidget(actions_box)

        pie_box = QGroupBox("Personal Expense Insights — Member split")
        pie_layout = QVBoxLayout(pie_box)
        self.dashboard_group = QComboBox()
        self.dashboard_group.currentIndexChanged.connect(lambda *_: self.refresh_dashboard_charts())
        pie_layout.addWidget(QLabel("Expense group:"))
        pie_layout.addWidget(self.dashboard_group)

        self.member_treemap = MemberTreemap()
        self.member_treemap.memberDoubleClicked.connect(
            lambda member_name: self.open_member_breakdown(
                self.dashboard_group.currentData(), member_name
            )
        )
        # Keep the treemap in its own bounded area. The footer has a separate
        # layout allocation so status text can never be painted over the tiles.
        self.member_treemap.setMinimumHeight(260)
        self.member_treemap.setMaximumHeight(330)
        self.member_treemap.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        pie_layout.addWidget(self.member_treemap, 0)

        chart_footer = QWidget()
        chart_footer.setObjectName("memberChartFooter")
        chart_footer.setStyleSheet(
            "QWidget#memberChartFooter { background:#FFFFFF; "
            "border-top:1px solid #E3EBF0; }"
        )
        footer_layout = QVBoxLayout(chart_footer)
        footer_layout.setContentsMargins(8, 6, 8, 4)
        footer_layout.setSpacing(2)

        self.member_chart_status = QLabel("Loading group allocations...")
        self.member_chart_status.setWordWrap(True)
        self.member_chart_status.setStyleSheet(
            "background:transparent;color:#536273;font-size:9pt;padding:2px;"
        )
        footer_layout.addWidget(self.member_chart_status)

        hint = QLabel(
            "Each tile represents a member's share. Double-click a tile to view expense-by-expense details."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(
            "background:transparent;color:#718096;font-size:9pt;padding:2px;"
        )
        footer_layout.addWidget(hint)
        pie_layout.addWidget(chart_footer, 0)
        l.addWidget(pie_box, 1)


    def analysis_page(self, page):
        l = self.page_layout(page, "Expense Analysis",
                             "Review monthly spending, category composition and group-wise expenditure.")
        tabs = QTabWidget()

        monthly_page = QWidget()
        monthly_layout = QVBoxLayout(monthly_page)
        controls = QHBoxLayout()
        self.analysis_scope = QComboBox()
        self.analysis_scope.currentIndexChanged.connect(self.refresh_analysis)
        controls.addWidget(QLabel("Ledger / group:"))
        controls.addWidget(self.analysis_scope)
        controls.addStretch()
        monthly_layout.addLayout(controls)

        self.monthly_plot = pg.PlotWidget()
        self.monthly_plot.setBackground('w')
        self.monthly_plot.showGrid(x=True, y=True, alpha=0.2)
        self.monthly_plot.setLabel('left', 'Expense amount')
        self.monthly_plot.setTitle('Monthly expenses by category')
        monthly_layout.addWidget(self.monthly_plot, 1)
        self.analysis_note = QLabel("Each bar represents a month; colours distinguish expense categories.")
        self.analysis_note.setStyleSheet("color:#64798a;")
        monthly_layout.addWidget(self.analysis_note)
        tabs.addTab(monthly_page, "Monthly & Category Analysis")

        group_page = QWidget()
        group_layout = QVBoxLayout(group_page)
        group_controls = QHBoxLayout()
        self.group_currency = QComboBox()
        self.group_currency.currentIndexChanged.connect(self.refresh_group_analysis)
        group_controls.addWidget(QLabel("Currency (currencies are not converted):"))
        group_controls.addWidget(self.group_currency)
        group_controls.addStretch()
        group_layout.addLayout(group_controls)
        self.group_expense_plot = pg.PlotWidget()
        self.group_expense_plot.setBackground('w')
        self.group_expense_plot.showGrid(x=True, y=True, alpha=0.2)
        self.group_expense_plot.setLabel('left', 'Expenses')
        group_layout.addWidget(self.group_expense_plot, 1)
        tabs.addTab(group_page, "Group Spending Overview")

        l.addWidget(tabs, 1)

    def member_breakdown_page(self, page):
        l = self.page_layout(page, "Member Expense Breakdown",
                             "View the selected participant's allocated share for every expense in a group.")
        controls = QHBoxLayout()
        self.breakdown_group = QComboBox()
        self.breakdown_group.currentIndexChanged.connect(self.refresh_member_breakdown)
        self.breakdown_person = QComboBox()
        self.breakdown_person.currentIndexChanged.connect(self.refresh_member_breakdown)
        controls.addWidget(QLabel("Expense group:"))
        controls.addWidget(self.breakdown_group, 2)
        controls.addWidget(QLabel("Participant:"))
        controls.addWidget(self.breakdown_person, 2)
        l.addLayout(controls)
        self.breakdown_summary = QLabel("Select a group and participant.")
        self.breakdown_summary.setStyleSheet(
            "background:white;border:1px solid #DCE7ED;border-radius:10px;"
            "padding:12px;font-size:11pt;font-weight:700;color:#243447;"
        )
        l.addWidget(self.breakdown_summary)
        self.breakdown_table = self.make_table(
            ["Date", "Expense Description", "Category", "Total Expense", "Member's Share"]
        )
        l.addWidget(self.breakdown_table, 1)
        back = QPushButton("Back to Dashboard")
        back.clicked.connect(lambda: self.nav.setCurrentRow(0))
        l.addWidget(back)

    def participants_page(self, page):
        l = self.page_layout(page, "Participants", "Manage reusable participants and retain historical transactions.")
        row = QHBoxLayout()
        add = QPushButton("Add Participant"); edit = QPushButton("Edit"); toggle = QPushButton("Deactivate / Activate")
        add.clicked.connect(self.add_participant); edit.clicked.connect(self.edit_participant); toggle.clicked.connect(self.toggle_participant)
        for b in (add, edit, toggle): row.addWidget(b)
        row.addStretch(); l.addLayout(row)
        self.people_table = self.make_table(["ID", "Name", "Email", "Phone", "Status", "Paid", "Payable / Receivable"])
        l.addWidget(self.people_table)

    def groups_page(self, page):
        l = self.page_layout(page, "Expense Groups", "Each group has its own currency, participants and settlement preference.")
        row = QHBoxLayout()
        for text, slot in [("Create Group", self.add_group), ("Edit Group", self.edit_group),
                           ("Delete Group", self.delete_group), ("Manage Participants", self.manage_group_people),
                           ("Complete / Archive", self.archive_group)]:
            b = QPushButton(text); b.clicked.connect(slot); row.addWidget(b)
        row.addStretch(); l.addLayout(row)
        self.group_table = self.make_table(["ID", "Group", "Currency", "Budget", "Settlement Method", "Status", "Expenses"])
        l.addWidget(self.group_table)

    def general_page(self, page):
        l = self.page_layout(page, "General Expenses", "A standalone ledger with its own settlement method.")
        row = QHBoxLayout()
        add = QPushButton("Record General Expense"); add.clicked.connect(lambda: self.add_expense(force_general=True))
        method = QPushButton("Change General Settlement Method"); method.clicked.connect(lambda: self.change_method(GENERAL_SCOPE_ID))
        row.addWidget(add); row.addWidget(method); row.addStretch(); l.addLayout(row)
        self.general_table = self.make_table(["Date", "Description", "Category", "Amount", "Split Method"])
        l.addWidget(self.general_table)
        self.general_balance = self.make_table(["Participant", "Paid", "Allocated", "Net Balance"])
        l.addWidget(QLabel("General ledger balances")); l.addWidget(self.general_balance)

    def transactions_page(self, page):
        l = self.page_layout(page, "All Transactions", "Expenses across all ledgers. Group balances are never combined for settlement.")
        row = QHBoxLayout()
        add = QPushButton("Record Expense"); add.clicked.connect(self.add_expense)
        edit = QPushButton("Edit Selected Expense"); edit.clicked.connect(self.edit_expense)
        delete = QPushButton("Delete Selected Expense"); delete.clicked.connect(self.delete_expense)
        refresh = QPushButton("Refresh"); refresh.clicked.connect(self.refresh_all)
        row.addWidget(add); row.addWidget(edit); row.addWidget(delete); row.addWidget(refresh); row.addStretch(); l.addLayout(row)
        self.transaction_table = self.make_table(["ID", "Date", "Description", "Ledger", "Category", "Amount", "Split"])
        l.addWidget(self.transaction_table)

    def settlements_page(self, page):
        l = self.page_layout(page, "Settlements", "View suggestions and record actual payments separately for each ledger.")
        row = QHBoxLayout()
        self.settle_scope = QComboBox()
        self.settle_scope.currentIndexChanged.connect(self.refresh_settlements)
        self.settle_method_label = QLabel()
        suggest = QPushButton("Refresh Suggestions"); suggest.clicked.connect(self.refresh_settlements)
        record = QPushButton("Record Settlement"); record.clicked.connect(self.record_settlement)
        reverse = QPushButton("Reverse Selected Settlement"); reverse.clicked.connect(self.reverse_settlement)
        for w in (QLabel("Ledger:"), self.settle_scope, self.settle_method_label, suggest, record, reverse): row.addWidget(w)
        l.addLayout(row)
        self.suggestion_table = self.make_table(["From (Payable)", "To (Receivable)", "Suggested Amount"])
        l.addWidget(QLabel("Outstanding settlement suggestions")); l.addWidget(self.suggestion_table)
        self.settlement_table = self.make_table(["ID", "Date", "From", "To", "Amount", "Method", "Status"])
        l.addWidget(QLabel("Settlement history")); l.addWidget(self.settlement_table)

    def reports_page(self, page):
        l = self.page_layout(page, "Financial Reports",
            "Export a ledger-wise report with individual participant receivables, payables and settlement balances.")
        row = QHBoxLayout()
        self.report_scope = QComboBox()
        self.report_scope.addItem("All ledgers (separate sections)", None)
        for s in scopes():
            self.report_scope.addItem(s["name"], s["id"])
        self.report_scope.currentIndexChanged.connect(self.refresh_report)
        export_xlsx = QPushButton("Export Excel")
        export_xlsx.clicked.connect(lambda: self.export_report("xlsx"))
        export_pdf = QPushButton("Export PDF")
        export_pdf.clicked.connect(lambda: self.export_report("pdf"))
        row.addWidget(QLabel("Ledger:"))
        row.addWidget(self.report_scope)
        row.addWidget(export_xlsx)
        row.addWidget(export_pdf)
        row.addStretch()
        l.addLayout(row)
        self.report_summary = QLabel("Select a ledger to view its financial position.")
        self.report_summary.setWordWrap(True)
        self.report_summary.setStyleSheet(
            "background:#eaf2f8;border:1px solid #d4e2ed;border-radius:8px;"
            "padding:12px;font-size:10pt;font-weight:600;color:#173b5e;")
        l.addWidget(self.report_summary)
        self.report_table = self.make_table(
            ["Participant", "Total Paid", "Expense Share", "Settlements Paid",
             "Settlements Received", "Net Balance", "Position"])
        l.addWidget(QLabel("Individual participant position — positive balance is receivable; negative balance is payable."))
        l.addWidget(self.report_table)

    def settings_page(self, page):
        l = self.page_layout(page, "Settings & Data", "Local storage, backup and application information.")
        info = QLabel(f"Database location:\n{DB_PATH}\n\nThe application runs locally and does not send data over the internet.")
        info.setWordWrap(True); l.addWidget(info)
        row = QHBoxLayout()
        backup = QPushButton("Backup Database"); backup.clicked.connect(self.backup_database)
        restore = QPushButton("Restore Database"); restore.clicked.connect(self.restore_database)
        category = QPushButton("Add Expense Category"); category.clicked.connect(self.add_category)
        row.addWidget(backup); row.addWidget(restore); row.addWidget(category); row.addStretch()
        l.addLayout(row)
        l.addWidget(QLabel("Default currency: OMR (three decimal places). Other configured currencies use two decimal places."))

    # ------------------------- Refresh functions -------------------------
    def refresh_all(self):
        self.refresh_people(); self.refresh_groups()
        self.refresh_general(); self.refresh_transactions(); self.refresh_scope_combos()
        self.refresh_settlements(); self.refresh_report(); self.refresh_dashboard()
        self.refresh_analysis(); self.refresh_group_analysis()
        self.refresh_dashboard_charts()
        if hasattr(self, "breakdown_group"):
            self.refresh_breakdown_people(); self.refresh_member_breakdown()

    def refresh_dashboard(self):
        # Dashboard cards use actual stored transaction totals.
        for i in reversed(range(self.cards.count())):
            item = self.cards.takeAt(i); w = item.widget()
            if w: w.deleteLater()
        total = ZERO; paid_by_user = ZERO; payable = ZERO; receivable = ZERO
        for s in scopes():
            total += sum((Decimal(r["amount"]) for r in DB.rows("SELECT amount FROM expenses WHERE scope_id=?", (s["id"],))), ZERO)
            balances = calculate_balances(s["id"])
            payable += sum((-v for v in balances.values() if v < ZERO), ZERO)
            receivable += sum((v for v in balances.values() if v > ZERO), ZERO)
        active_groups = len([s for s in scopes("GROUP") if s["status"] == "ACTIVE"])
        active_people = len(participants(active_only=True))
        cards = [("TOTAL EXPENSES", fmt(total), "#168BE1"),
                 ("ACTIVE GROUPS", str(active_groups), "#12A58B"),
                 ("TOTAL PARTICIPANTS", str(active_people), "#8757E8"),
                 ("TOTAL PAYABLE", fmt(payable), "#D84C5B"),
                 ("TOTAL RECEIVABLE", fmt(receivable), "#159B69")]
        for i, item in enumerate(cards):
            label, value = item[0], item[1]; color = item[2] if len(item) > 2 else "#1769aa"
            box = QGroupBox(label); box.setStyleSheet("QGroupBox{background:white;border:1px solid #DCE7ED;border-radius:14px;padding:12px;font-size:9pt;color:#64748B;}")
            v = QVBoxLayout(box); val = QLabel(value); val.setStyleSheet(f"font-size:19pt;font-weight:800;color:{color};")
            v.addWidget(val); self.cards.addWidget(box, 0, i)
        # Recent Expenses was intentionally removed from the dashboard.\n        self.refresh_dashboard_charts()

    def refresh_chart_selectors(self):
        if not hasattr(self, "dashboard_group"):
            return
        current_group = self.dashboard_group.currentData()
        self.dashboard_group.blockSignals(True); self.dashboard_group.clear()
        groups = scopes("GROUP")
        for g in groups:
            self.dashboard_group.addItem(g["name"], g["id"])
        if current_group is not None:
            self.dashboard_group.setCurrentIndex(max(0, self.dashboard_group.findData(current_group)))
        self.dashboard_group.blockSignals(False)

        current_currency = self.group_currency.currentData()
        currencies = sorted({g["currency"] for g in groups})
        self.group_currency.blockSignals(True); self.group_currency.clear()
        for cur in currencies:
            self.group_currency.addItem(cur, cur)
        if current_currency in currencies:
            self.group_currency.setCurrentIndex(self.group_currency.findData(current_currency))
        self.group_currency.blockSignals(False)

        if hasattr(self, "analysis_scope"):
            current_scope = self.analysis_scope.currentData()
            self.analysis_scope.blockSignals(True); self.analysis_scope.clear()
            for sc in scopes():
                self.analysis_scope.addItem(sc["name"], sc["id"])
            self.analysis_scope.setCurrentIndex(max(0, self.analysis_scope.findData(current_scope)))
            self.analysis_scope.blockSignals(False)
        if hasattr(self, "group_currency"):
            current_currency = self.group_currency.currentData()
            self.group_currency.blockSignals(True); self.group_currency.clear()
            for cur in currencies:
                self.group_currency.addItem(cur, cur)
            if current_currency in currencies:
                self.group_currency.setCurrentIndex(self.group_currency.findData(current_currency))
            self.group_currency.blockSignals(False)

        if hasattr(self, "breakdown_group"):
            current_breakdown_group = self.breakdown_group.currentData()
            self.breakdown_group.blockSignals(True); self.breakdown_group.clear()
            for group in groups:
                self.breakdown_group.addItem(group["name"], group["id"])
            if current_breakdown_group is not None:
                self.breakdown_group.setCurrentIndex(
                    max(0, self.breakdown_group.findData(current_breakdown_group))
                )
            self.breakdown_group.blockSignals(False)

    def refresh_dashboard_charts(self):
        if not hasattr(self, "member_treemap"):
            return
        try:
            group_name = self.dashboard_group.currentText().strip()
            if not group_name:
                self.member_treemap.set_items([])
                self.member_chart_status.setText(
                    f"No group selected. Available groups: {self.dashboard_group.count()}"
                )
                return

            scope = DB.one(
                "SELECT id, name FROM scopes WHERE kind='GROUP' AND TRIM(name)=TRIM(?) "
                "ORDER BY id LIMIT 1", (group_name,)
            )
            if scope is None:
                self.member_treemap.set_items([])
                self.member_chart_status.setText(
                    f"Could not find group '{group_name}' in the active database."
                )
                return

            scope_id = int(scope["id"])
            rows = DB.rows("""SELECT p.name AS member_name,
                        SUM(CAST(a.amount AS NUMERIC)) AS allocated_total
                FROM expense_allocations a
                JOIN expenses e ON e.id=a.expense_id
                JOIN participants p ON p.id=a.participant_id
                WHERE e.scope_id=?
                GROUP BY p.id, p.name
                HAVING SUM(CAST(a.amount AS NUMERIC)) > 0
                ORDER BY allocated_total DESC""", (scope_id,))

            chart_items = [(str(r["member_name"]), float(r["allocated_total"]))
                           for r in rows if r["allocated_total"] is not None]
            self.member_treemap.set_items(chart_items)

            expense_count = DB.one(
                "SELECT COUNT(*) AS n FROM expenses WHERE scope_id=?", (scope_id,)
            )["n"]
            allocation_count = DB.one("""SELECT COUNT(*) AS n
                FROM expense_allocations a
                JOIN expenses e ON e.id=a.expense_id
                WHERE e.scope_id=?""", (scope_id,))["n"]

            if chart_items:
                total_allocated = sum(value for _, value in chart_items)
                self.member_chart_status.setText(
                    f"{len(chart_items)} participants | {allocation_count} allocations | "
                    f"{expense_count} expenses | Total allocated: {total_allocated:,.3f}"
                )
            elif expense_count:
                self.member_chart_status.setText(
                    f"{expense_count} expenses exist, but no allocation rows were found "
                    f"for group ID {scope_id}."
                )
            else:
                self.member_chart_status.setText(
                    f"No expenses recorded for '{group_name}' (group ID {scope_id})."
                )

        except Exception as exc:
            logging.exception("Member treemap refresh failed")
            self.member_treemap.set_items([])
            self.member_chart_status.setText(
                f"Chart refresh error: {type(exc).__name__}: {exc}. "
                "See splitmate.log in the SplitMate data folder."
            )

    def refresh_analysis(self):
        if not hasattr(self, "monthly_plot"):
            return
        self.refresh_chart_selectors()
        sid = self.analysis_scope.currentData()
        self.monthly_plot.clear()
        if sid is None:
            self.monthly_plot.setTitle("Select a ledger to analyse")
            return
        rows = DB.rows("""SELECT substr(expense_date,1,7) AS month, category,
                SUM(CAST(amount AS REAL)) AS total FROM expenses
                WHERE scope_id=? GROUP BY month,category ORDER BY month,category""", (sid,))
        if not rows:
            self.monthly_plot.setTitle("No expenses recorded for this ledger")
            return
        months = sorted({r["month"] for r in rows})
        categories = sorted({r["category"] for r in rows})
        palette = ["#168BE1", "#12A58B", "#F08A18", "#8757E8", "#E45B75", "#16A6B8", "#D5A021", "#54758E", "#159B69", "#C05A9B"]
        lookup = {(r["month"], r["category"]): float(r["total"] or 0) for r in rows}
        bottom = [0.0] * len(months)
        legend = pg.LegendItem(offset=(10, 10)); legend.setParentItem(self.monthly_plot.getPlotItem())
        for ci, category in enumerate(categories):
            heights = [lookup.get((m, category), 0.0) for m in months]
            if not any(heights):
                continue
            color = palette[ci % len(palette)]
            item = pg.BarGraphItem(x=list(range(len(months))), y0=bottom, height=heights,
                                   width=0.65, brush=color, pen=color)
            self.monthly_plot.addItem(item)
            legend.addItem(item, category)
            bottom = [bottom[i] + heights[i] for i in range(len(months))]
        self.monthly_plot.getAxis('bottom').setTicks([[(i, m) for i, m in enumerate(months)]])
        self.monthly_plot.setTitle(f"Monthly expenses by category — {self.analysis_scope.currentText()}")
        self.monthly_plot.setLabel('left', f"Amount ({currency_for(sid)})")

    def open_member_breakdown(self, scope_id, participant_name):
        """Open the expense-by-expense allocation view for a selected pie-chart member."""
        self.refresh_chart_selectors()
        self.breakdown_group.blockSignals(True)
        self.breakdown_group.setCurrentIndex(max(0, self.breakdown_group.findData(scope_id)))
        self.breakdown_group.blockSignals(False)
        self.refresh_breakdown_people()
        self.breakdown_person.setCurrentIndex(max(0, self.breakdown_person.findText(participant_name)))
        self.refresh_member_breakdown()
        self.nav.setCurrentRow(9)

    def refresh_breakdown_people(self):
        if not hasattr(self, "breakdown_person"):
            return
        scope_id = self.breakdown_group.currentData()
        current_name = self.breakdown_person.currentText()
        self.breakdown_person.blockSignals(True)
        self.breakdown_person.clear()
        if scope_id is not None:
            rows = DB.rows("""SELECT DISTINCT p.id, p.name
                FROM participants p
                JOIN expense_allocations a ON a.participant_id=p.id
                JOIN expenses e ON e.id=a.expense_id
                WHERE e.scope_id=?
                ORDER BY p.name COLLATE NOCASE""", (scope_id,))
            for row in rows:
                self.breakdown_person.addItem(row["name"], row["id"])
        if current_name:
            idx = self.breakdown_person.findText(current_name)
            if idx >= 0:
                self.breakdown_person.setCurrentIndex(idx)
        self.breakdown_person.blockSignals(False)

    def refresh_member_breakdown(self):
        if not hasattr(self, "breakdown_table"):
            return
        self.refresh_breakdown_people()
        scope_id = self.breakdown_group.currentData()
        participant_id = self.breakdown_person.currentData()
        if scope_id is None or participant_id is None:
            self.fill_table(self.breakdown_table, [])
            self.breakdown_summary.setText("No allocated expenses are available for this selection.")
            return
        rows = DB.rows("""SELECT e.expense_date, e.description, e.category, e.amount,
                    a.amount AS member_share
                FROM expense_allocations a
                JOIN expenses e ON e.id=a.expense_id
                WHERE e.scope_id=? AND a.participant_id=?
                ORDER BY e.expense_date, e.id""", (scope_id, participant_id))
        cur = currency_for(scope_id)
        total_share = sum((Decimal(r["member_share"]) for r in rows), ZERO)
        table_rows = [[r["expense_date"], r["description"], r["category"],
                       fmt(r["amount"], cur), fmt(r["member_share"], cur)] for r in rows]
        self.fill_table(self.breakdown_table, table_rows)
        participant_name = self.breakdown_person.currentText()
        self.breakdown_summary.setText(
            f"{participant_name}  |  {len(rows)} expenses  |  Total allocated share: {fmt(total_share, cur)} {cur}"
        )

    def refresh_group_analysis(self):
        if not hasattr(self, "group_expense_plot"):
            return
        self.refresh_chart_selectors()
        currency = self.group_currency.currentData()
        self.group_expense_plot.clear()
        if not currency:
            self.group_expense_plot.setTitle("No group currencies available")
            return
        groups = DB.rows("""SELECT s.name, SUM(CAST(e.amount AS REAL)) AS total
            FROM scopes s LEFT JOIN expenses e ON e.scope_id=s.id
            WHERE s.kind='GROUP' AND s.currency=?
            GROUP BY s.id,s.name ORDER BY s.name""", (currency,))
        if not groups:
            self.group_expense_plot.setTitle("No groups available for this currency")
            return
        palette = ["#168BE1", "#12A58B", "#F08A18", "#8757E8", "#E45B75",
                   "#16A6B8", "#D5A021", "#54758E", "#159B69", "#C05A9B"]
        for idx, row in enumerate(groups):
            value = float(row["total"] or 0)
            self.group_expense_plot.addItem(pg.BarGraphItem(
                x=[idx], height=[value], width=0.62,
                brush=palette[idx % len(palette)], pen=palette[idx % len(palette)]
            ))
        self.group_expense_plot.getAxis('bottom').setTicks(
            [[(i, row["name"]) for i, row in enumerate(groups)]]
        )
        self.group_expense_plot.setTitle(f"Group expenditure ({currency})")

    def fill_table(self, table, rows):
        table.setRowCount(0)
        for rowdata in rows:
            r = table.rowCount(); table.insertRow(r)
            for c, value in enumerate(rowdata):
                item = QTableWidgetItem(str(value))
                if "Payable" in str(value): item.setForeground(Qt.GlobalColor.red)
                table.setItem(r, c, item)

    def refresh_people(self):
        rows = []
        for p in participants(active_only=False):
            paid = ZERO; net = ZERO
            for s in scopes():
                bal = calculate_balances(s["id"])
                net += bal.get(p["id"], ZERO)
                for r in DB.rows("""SELECT ep.amount FROM expense_payers ep JOIN expenses e ON e.id=ep.expense_id
                                    WHERE e.scope_id=? AND ep.participant_id=?""", (s["id"], p["id"])):
                    paid += Decimal(r["amount"])
            status = "Active" if p["active"] else "Inactive"
            baltext = ("Receivable " if net > ZERO else "Payable " if net < ZERO else "") + fmt(abs(net))
            rows.append([p["id"], p["name"], p["email"], p["phone"], status, fmt(paid), baltext])
        self.fill_table(self.people_table, rows)

    def selected_id(self, table, column=0):
        row = table.currentRow()
        if row < 0: raise ValueError("Select a record first.")
        return int(table.item(row, column).text())

    def refresh_groups(self):
        data = []
        for s in scopes("GROUP"):
            count = DB.one("SELECT COUNT(*) AS n FROM expenses WHERE scope_id=?", (s["id"],))["n"]
            data.append([s["id"], s["name"], s["currency"], s["budget"] or "-", s["settlement_method"], s["status"], count])
        self.fill_table(self.group_table, data)

    def refresh_general(self):
        rows = DB.rows("SELECT * FROM expenses WHERE scope_id=? ORDER BY id DESC", (GENERAL_SCOPE_ID,))
        self.fill_table(self.general_table, [[r["expense_date"], r["description"], r["category"],
                          fmt(r["amount"], "OMR"), r["split_method"]] for r in rows])
        balances = calculate_balances(GENERAL_SCOPE_ID); data = []
        for p in participants(active_only=False):
            paid = sum((Decimal(x["amount"]) for x in DB.rows("""SELECT ep.amount FROM expense_payers ep
                JOIN expenses e ON e.id=ep.expense_id WHERE e.scope_id=? AND ep.participant_id=?""", (GENERAL_SCOPE_ID, p["id"]))), ZERO)
            allocated = sum((Decimal(x["amount"]) for x in DB.rows("""SELECT ea.amount FROM expense_allocations ea
                JOIN expenses e ON e.id=ea.expense_id WHERE e.scope_id=? AND ea.participant_id=?""", (GENERAL_SCOPE_ID, p["id"]))), ZERO)
            bal = balances.get(p["id"], ZERO)
            data.append([p["name"], fmt(paid), fmt(allocated), ("+" if bal > ZERO else "") + fmt(bal)])
        self.fill_table(self.general_balance, data)

    def refresh_transactions(self):
        rows = DB.rows("SELECT e.*,s.name AS ledger FROM expenses e JOIN scopes s ON s.id=e.scope_id ORDER BY e.id DESC")
        self.fill_table(self.transaction_table, [[r["id"], r["expense_date"], r["description"], r["ledger"],
                          r["category"], fmt(r["amount"], currency_for(r["scope_id"])), r["split_method"]] for r in rows])

    def refresh_scope_combos(self):
        current = self.settle_scope.currentData() if self.settle_scope.count() else GENERAL_SCOPE_ID
        self.settle_scope.blockSignals(True); self.settle_scope.clear()
        for s in scopes(): self.settle_scope.addItem(s["name"], s["id"])
        idx = self.settle_scope.findData(current)
        self.settle_scope.setCurrentIndex(max(0, idx)); self.settle_scope.blockSignals(False)
        self.report_scope.blockSignals(True)
        old = self.report_scope.currentData()
        self.report_scope.clear(); self.report_scope.addItem("All ledgers", None)
        for s in scopes(): self.report_scope.addItem(s["name"], s["id"])
        self.report_scope.setCurrentIndex(max(0, self.report_scope.findData(old)))
        self.report_scope.blockSignals(False)
        self.refresh_chart_selectors()

    def refresh_settlements(self):
        if not hasattr(self, "settle_scope") or self.settle_scope.count() == 0: return
        sid = self.settle_scope.currentData()
        s = DB.one("SELECT settlement_method FROM scopes WHERE id=?", (sid,))
        self.settle_method_label.setText("Method: " + s["settlement_method"])
        suggestions = settlement_suggestions(sid)
        rows = []
        for a, b, amount in suggestions:
            pa = DB.one("SELECT name FROM participants WHERE id=?", (a,))
            pb = DB.one("SELECT name FROM participants WHERE id=?", (b,))
            rows.append([pa["name"], pb["name"], fmt(amount, currency_for(sid))])
        self.fill_table(self.suggestion_table, rows)
        hist = DB.rows("SELECT * FROM settlements WHERE scope_id=? ORDER BY id DESC", (sid,))
        data = []
        for r in hist:
            a = DB.one("SELECT name FROM participants WHERE id=?", (r["payer_id"],))["name"]
            b = DB.one("SELECT name FROM participants WHERE id=?", (r["recipient_id"],))["name"]
            data.append([r["id"], r["settlement_date"], a, b, fmt(r["amount"], currency_for(sid)),
                         r["payment_method"], "Active" if r["active"] else "Reversed"])
        self.fill_table(self.settlement_table, data)

    def refresh_report(self):
        if not hasattr(self, "report_scope"):
            return
        sid = self.report_scope.currentData()
        report_sets = self.build_report_sets(sid)
        self.report_table.setRowCount(0)
        if sid is None:
            self.report_summary.setText(
                "All ledgers selected. The exported report will keep each group and General Expenses "
                "separate; balances are never combined across ledgers.")
            return
        if not report_sets:
            self.report_summary.setText("No ledger data is available.")
            return
        data = report_sets[0]
        self.report_summary.setText(
            f"{data['name']}  |  Currency: {data['currency']}  |  "
            f"Expenses: {fmt(data['expense_total'], data['currency'])}  |  "
            f"Receivables: {fmt(data['receivable_total'], data['currency'])}  |  "
            f"Payables: {fmt(data['payable_total'], data['currency'])}")
        rows = []
        for item in data["participants"]:
            rows.append([
                item["name"], fmt(item["paid"], data["currency"]),
                fmt(item["allocated"], data["currency"]),
                fmt(item["settlements_paid"], data["currency"]),
                fmt(item["settlements_received"], data["currency"]),
                fmt(abs(item["net"]), data["currency"]),
                "Receivable" if item["net"] > ZERO else "Payable" if item["net"] < ZERO else "Settled"
            ])
        self.fill_table(self.report_table, rows)


    # ------------------------- Participant and group actions -------------------------
    def add_participant(self):
        d = ParticipantDialog(self)
        if d.exec():
            try:
                values = d.values()
                DB.conn.execute("INSERT INTO participants(name,email,phone) VALUES(?,?,?)", values)
                DB.conn.commit(); add_audit_safe("CREATE", "PARTICIPANT", DB.conn.execute("SELECT last_insert_rowid()").fetchone()[0])
                self.refresh_all()
            except Exception as e: QMessageBox.warning(self, "Cannot save", str(e))

    def edit_participant(self):
        try:
            pid = self.selected_id(self.people_table)
            rec = DB.one("SELECT * FROM participants WHERE id=?", (pid,))
            d = ParticipantDialog(self, rec)
            if d.exec():
                DB.conn.execute("UPDATE participants SET name=?,email=?,phone=? WHERE id=?", (*d.values(), pid))
                DB.conn.commit(); self.refresh_all()
        except Exception as e: QMessageBox.warning(self, "Edit participant", str(e))

    def toggle_participant(self):
        try:
            pid = self.selected_id(self.people_table)
            row = DB.one("SELECT active FROM participants WHERE id=?", (pid,))
            DB.conn.execute("UPDATE participants SET active=? WHERE id=?", (0 if row["active"] else 1, pid))
            DB.conn.commit(); self.refresh_all()
        except Exception as e: QMessageBox.warning(self, "Participant status", str(e))

    def add_group(self):
        d = GroupDialog(self)
        if d.exec():
            try:
                vals = d.values()
                cur = DB.conn.execute("""INSERT INTO scopes(name,kind,currency,budget,settlement_method,status,start_date,end_date,description)
                    VALUES(?,'GROUP',?,?,?,'ACTIVE',?,?,?)""", vals)
                DB.conn.commit(); self.refresh_all()
                QMessageBox.information(self, "Group created", "Add participants using Manage Participants.")
            except Exception as e: QMessageBox.warning(self, "Cannot create group", str(e))

    def edit_group(self):
        try:
            sid = self.selected_id(self.group_table)
            rec = DB.one("SELECT * FROM scopes WHERE id=?", (sid,))
            d = GroupDialog(self, rec)
            if d.exec():
                vals = d.values()
                count = DB.one("SELECT COUNT(*) AS n FROM expenses WHERE scope_id=?", (sid,))["n"]
                if count and vals[1] != rec["currency"]:
                    raise ValueError("Currency cannot be changed after expenses have been recorded in this group.")
                DB.conn.execute("""UPDATE scopes SET name=?,currency=?,budget=?,settlement_method=?,start_date=?,end_date=?,description=? WHERE id=?""",
                                (*vals, sid))
                DB.conn.commit(); self.refresh_all()
        except Exception as e: QMessageBox.warning(self, "Edit group", str(e))

    def delete_group(self):
        try:
            sid = self.selected_id(self.group_table)
            group = DB.one("SELECT * FROM scopes WHERE id=? AND kind='GROUP'", (sid,))
            if not group:
                raise ValueError("Select a valid expense group.")
            expenses = DB.one("SELECT COUNT(*) AS n FROM expenses WHERE scope_id=?", (sid,))["n"]
            settlements = DB.one("SELECT COUNT(*) AS n FROM settlements WHERE scope_id=?", (sid,))["n"]
            if expenses or settlements:
                QMessageBox.warning(self, "Group cannot be deleted",
                    "This group has financial history. Use Complete / Archive to preserve its records.")
                return
            answer = QMessageBox.question(self, "Delete group",
                f"Delete '{group['name']}'? This group has no expenses or settlements.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer == QMessageBox.StandardButton.Yes:
                with DB.conn:
                    DB.conn.execute("DELETE FROM scope_participants WHERE scope_id=?", (sid,))
                    DB.conn.execute("DELETE FROM scopes WHERE id=? AND kind='GROUP'", (sid,))
                self.refresh_all()
        except Exception as e:
            QMessageBox.warning(self, "Delete group", str(e))

    def manage_group_people(self):
        try:
            sid = self.selected_id(self.group_table)
            dlg = QDialog(self); dlg.setWindowTitle("Group Participants")
            lay = QVBoxLayout(dlg); checks = []
            for p in participants(active_only=False):
                cb = QCheckBox(p["name"]); cb.setChecked(bool(DB.one("SELECT 1 FROM scope_participants WHERE scope_id=? AND participant_id=?", (sid, p["id"]))))
                cb.setEnabled(bool(p["active"])); checks.append((p["id"], cb)); lay.addWidget(cb)
            save = QPushButton("Save Participants"); save.clicked.connect(dlg.accept); lay.addWidget(save)
            if dlg.exec():
                with DB.conn:
                    DB.conn.execute("DELETE FROM scope_participants WHERE scope_id=?", (sid,))
                    for pid, cb in checks:
                        if cb.isChecked(): DB.conn.execute("INSERT INTO scope_participants(scope_id,participant_id) VALUES(?,?)", (sid, pid))
                self.refresh_all()
        except Exception as e: QMessageBox.warning(self, "Group participants", str(e))

    def archive_group(self):
        try:
            sid = self.selected_id(self.group_table)
            choice, ok = QInputDialog.getItem(self, "Group status", "Choose status", ["COMPLETED", "ARCHIVED", "ACTIVE"], 0, False)
            if ok:
                DB.conn.execute("UPDATE scopes SET status=? WHERE id=?", (choice, sid)); DB.conn.commit(); self.refresh_all()
        except Exception as e: QMessageBox.warning(self, "Group status", str(e))

    # ------------------------- Expense and settlement actions -------------------------
    def add_expense(self, force_general=False):
        try:
            dialog = ExpenseDialog(self, force_general=force_general)
            if dialog.exec():
                self.save_expense_dialog(dialog, is_new=True)
        except Exception as e:
            QMessageBox.warning(self, "Expense entry", str(e))

    def edit_expense(self):
        try:
            expense_id = self.selected_id(self.transaction_table)
            dialog = ExpenseDialog(self, record_id=expense_id)
            if dialog.exec():
                self.save_expense_dialog(dialog, is_new=False)
        except Exception as e:
            QMessageBox.warning(self, "Edit expense", str(e))

    def save_expense_dialog(self, dialog, is_new):
        sid, dt, desc, amount, category, method, notes, payers, allocations = dialog.values()
        with DB.conn:
            DB.conn.execute("INSERT OR IGNORE INTO categories(name) VALUES(?)", (category,))
            if is_new:
                cur = DB.conn.execute("""INSERT INTO expenses(scope_id,expense_date,description,amount,category,split_method,notes)
                    VALUES(?,?,?,?,?,?,?)""", (sid, dt, desc, str(amount), category, method, notes))
                expense_id = cur.lastrowid
            else:
                expense_id = dialog.record_id
                DB.conn.execute("""UPDATE expenses SET expense_date=?,description=?,amount=?,category=?,split_method=?,notes=?
                    WHERE id=? AND scope_id=?""",
                    (dt, desc, str(amount), category, method, notes, expense_id, sid))
                DB.conn.execute("DELETE FROM expense_payers WHERE expense_id=?", (expense_id,))
                DB.conn.execute("DELETE FROM expense_allocations WHERE expense_id=?", (expense_id,))
            DB.conn.executemany("INSERT INTO expense_payers(expense_id,participant_id,amount) VALUES(?,?,?)",
                [(expense_id, pid, str(value)) for pid, value in payers])
            DB.conn.executemany("INSERT INTO expense_allocations(expense_id,participant_id,amount) VALUES(?,?,?)",
                [(expense_id, pid, str(value)) for pid, value in allocations])
        validate_scope_totals(sid)
        add_audit_safe("CREATE" if is_new else "UPDATE", "EXPENSE", expense_id,
                       "Expense saved" if is_new else "Expense and allocations edited")
        self.refresh_all()

    def delete_expense(self):
        try:
            expense_id = self.selected_id(self.transaction_table)
            expense = DB.one("SELECT * FROM expenses WHERE id=?", (expense_id,))
            if not expense:
                raise ValueError("The selected expense no longer exists.")
            answer = QMessageBox.question(self, "Delete expense",
                f"Delete '{expense['description']}'? Balances in '{scope_name(expense['scope_id'])}' "
                "will be recalculated. Existing settlements will remain unchanged.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer == QMessageBox.StandardButton.Yes:
                with DB.conn:
                    DB.conn.execute("DELETE FROM expenses WHERE id=?", (expense_id,))
                add_audit_safe("DELETE", "EXPENSE", expense_id, "Expense deleted")
                self.refresh_all()
        except Exception as e:
            QMessageBox.warning(self, "Delete expense", str(e))

    def change_method(self, sid):
        current = DB.one("SELECT settlement_method FROM scopes WHERE id=?", (sid,))["settlement_method"]
        choice, ok = QInputDialog.getItem(self, "Settlement preference", "Select method",
                                         ["DIRECT", "OPTIMISED"], ["DIRECT", "OPTIMISED"].index(current), False)
        if ok:
            DB.conn.execute("UPDATE scopes SET settlement_method=? WHERE id=?", (choice, sid))
            DB.conn.commit(); self.refresh_all()

    def record_settlement(self):
        sid = self.settle_scope.currentData()
        suggestions = settlement_suggestions(sid)
        if not suggestions:
            QMessageBox.information(self, "No outstanding balances", "This ledger has no outstanding settlements.")
            return
        names = []
        for a, b, amt in suggestions:
            an = DB.one("SELECT name FROM participants WHERE id=?", (a,))["name"]
            bn = DB.one("SELECT name FROM participants WHERE id=?", (b,))["name"]
            names.append(f"{an} pays {bn} - {fmt(amt, currency_for(sid))}")
        choice, ok = QInputDialog.getItem(self, "Settlement", "Select suggested payment", names, 0, False)
        if not ok: return
        idx = names.index(choice); payer, recipient, suggested = suggestions[idx]
        amount_text, ok = QInputDialog.getText(self, "Settlement amount", f"Enter amount (maximum {fmt(suggested, currency_for(sid))}):")
        if not ok: return
        try:
            amount = money(amount_text, currency_for(sid))
            if amount <= ZERO or amount > suggested: raise ValueError("Settlement must be greater than zero and cannot exceed the suggested outstanding amount.")
            method, ok2 = QInputDialog.getItem(self, "Payment method", "Payment method", ["Cash", "Bank Transfer", "Card", "Other"], 1, False)
            if not ok2: return
            with DB.conn:
                DB.conn.execute("""INSERT INTO settlements(scope_id,payer_id,recipient_id,settlement_date,amount,payment_method)
                    VALUES(?,?,?,?,?,?)""", (sid, payer, recipient, date.today().isoformat(), str(amount), method))
            self.refresh_all()
        except Exception as e: QMessageBox.warning(self, "Settlement not recorded", str(e))

    def reverse_settlement(self):
        try:
            sid = self.settle_scope.currentData()
            settlement_id = self.selected_id(self.settlement_table)
            row = DB.one("SELECT * FROM settlements WHERE id=? AND scope_id=?", (settlement_id, sid))
            if not row or not row["active"]: raise ValueError("Select an active settlement.")
            if QMessageBox.question(self, "Reverse settlement", "Reverse this settlement?") == QMessageBox.StandardButton.Yes:
                DB.conn.execute("UPDATE settlements SET active=0 WHERE id=?", (settlement_id,))
                DB.conn.commit(); self.refresh_all()
        except Exception as e: QMessageBox.warning(self, "Reverse settlement", str(e))

    # ------------------------- Reports, backup and settings -------------------------
    def build_report_sets(self, selected_scope_id=None):
        """Build separate report datasets for each ledger; never net across groups."""
        selected_scopes = ([DB.one("SELECT * FROM scopes WHERE id=?", (selected_scope_id,))]
                           if selected_scope_id is not None else scopes())
        result = []
        for scope in selected_scopes:
            if not scope:
                continue
            sid = scope["id"]
            currency = scope["currency"]
            balances = calculate_balances(sid)
            participant_ids = set()
            participant_ids.update(r["participant_id"] for r in DB.rows(
                "SELECT participant_id FROM scope_participants WHERE scope_id=?", (sid,)))
            participant_ids.update(r["participant_id"] for r in DB.rows(
                """SELECT ep.participant_id FROM expense_payers ep JOIN expenses e ON e.id=ep.expense_id
                   WHERE e.scope_id=?""", (sid,)))
            participant_ids.update(r["participant_id"] for r in DB.rows(
                """SELECT ea.participant_id FROM expense_allocations ea JOIN expenses e ON e.id=ea.expense_id
                   WHERE e.scope_id=?""", (sid,)))
            participant_ids.update(r["payer_id"] for r in DB.rows(
                "SELECT payer_id FROM settlements WHERE scope_id=?", (sid,)))
            participant_ids.update(r["recipient_id"] for r in DB.rows(
                "SELECT recipient_id FROM settlements WHERE scope_id=?", (sid,)))

            participants_data = []
            for pid in sorted(participant_ids):
                person = DB.one("SELECT name FROM participants WHERE id=?", (pid,))
                if not person:
                    continue
                paid = sum((Decimal(r["amount"]) for r in DB.rows(
                    """SELECT ep.amount FROM expense_payers ep JOIN expenses e ON e.id=ep.expense_id
                       WHERE e.scope_id=? AND ep.participant_id=?""", (sid, pid))), ZERO)
                allocated = sum((Decimal(r["amount"]) for r in DB.rows(
                    """SELECT ea.amount FROM expense_allocations ea JOIN expenses e ON e.id=ea.expense_id
                       WHERE e.scope_id=? AND ea.participant_id=?""", (sid, pid))), ZERO)
                settlements_paid = sum((Decimal(r["amount"]) for r in DB.rows(
                    "SELECT amount FROM settlements WHERE scope_id=? AND payer_id=? AND active=1",
                    (sid, pid))), ZERO)
                settlements_received = sum((Decimal(r["amount"]) for r in DB.rows(
                    "SELECT amount FROM settlements WHERE scope_id=? AND recipient_id=? AND active=1",
                    (sid, pid))), ZERO)
                net = balances.get(pid, ZERO)
                participants_data.append({
                    "id": pid, "name": person["name"], "paid": paid, "allocated": allocated,
                    "settlements_paid": settlements_paid, "settlements_received": settlements_received,
                    "net": net,
                    "position": "Receivable" if net > ZERO else "Payable" if net < ZERO else "Settled"
                })

            expenses = [dict(r) for r in DB.rows(
                """SELECT id,expense_date,description,category,amount,split_method,notes
                   FROM expenses WHERE scope_id=? ORDER BY expense_date,id""", (sid,))]
            settlements = []
            for r in DB.rows("SELECT * FROM settlements WHERE scope_id=? ORDER BY settlement_date,id", (sid,)):
                payer = DB.one("SELECT name FROM participants WHERE id=?", (r["payer_id"],))
                recipient = DB.one("SELECT name FROM participants WHERE id=?", (r["recipient_id"],))
                settlements.append({
                    "date": r["settlement_date"], "from": payer["name"] if payer else "Unknown",
                    "to": recipient["name"] if recipient else "Unknown",
                    "amount": Decimal(r["amount"]), "method": r["payment_method"],
                    "status": "Active" if r["active"] else "Reversed"
                })
            expense_total = sum((Decimal(r["amount"]) for r in expenses), ZERO)
            receivable_total = sum((x["net"] for x in participants_data if x["net"] > ZERO), ZERO)
            payable_total = sum((-x["net"] for x in participants_data if x["net"] < ZERO), ZERO)
            result.append({
                "id": sid, "name": scope["name"], "currency": currency,
                "kind": scope["kind"], "status": scope["status"],
                "settlement_method": scope["settlement_method"],
                "expense_total": expense_total, "receivable_total": receivable_total,
                "payable_total": payable_total, "participants": participants_data,
                "expenses": expenses, "settlements": settlements
            })
        return result

    def export_report(self, kind):
        if kind not in ("pdf", "xlsx"):
            return
        report_sets = self.build_report_sets(self.report_scope.currentData())
        if not report_sets:
            QMessageBox.information(self, "No data", "There are no ledgers available for reporting.")
            return
        ext = "xlsx" if kind == "xlsx" else "pdf"
        file_filter = "Excel Workbook (*.xlsx)" if ext == "xlsx" else "PDF Document (*.pdf)"
        path, _ = QFileDialog.getSaveFileName(self, "Save financial report",
            f"SplitMate_Financial_Report.{ext}", file_filter)
        if not path:
            return
        if not path.lower().endswith("." + ext):
            path += "." + ext
        try:
            if kind == "xlsx":
                self.export_report_excel(path, report_sets)
            else:
                self.export_report_pdf(path, report_sets)
            QMessageBox.information(self, "Export complete", f"Financial report saved:\n{path}")
        except Exception as e:
            QMessageBox.warning(self, "Export failed", str(e))

    def export_report_excel(self, path, report_sets):
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        summary = wb.active
        summary.title = "Ledger Summary"
        summary.append(["SPLIT MATE (SM) — FINANCIAL REPORT"])
        summary.append(["Generated", datetime.now().strftime("%d %B %Y %H:%M")])
        summary.append([])
        summary.append(["Ledger", "Type", "Currency", "Status", "Expense Total",
                        "Total Receivable", "Total Payable", "Net Difference"])
        for data in report_sets:
            summary.append([data["name"], data["kind"], data["currency"], data["status"],
                float(data["expense_total"]), float(data["receivable_total"]),
                float(data["payable_total"]), float(data["receivable_total"] - data["payable_total"])])

        balances = wb.create_sheet("Participant Balances")
        balances.append(["LEDGER-WISE INDIVIDUAL PARTICIPANT BALANCES"])
        balances.append(["Each ledger is reported independently. Positive net = receivable; negative net = payable."])
        balances.append([])
        balance_headers = ["Ledger", "Participant", "Total Paid", "Expense Share",
            "Settlements Paid", "Settlements Received", "Net Balance", "Position", "Currency"]
        balances.append(balance_headers)
        for data in report_sets:
            for item in data["participants"]:
                balances.append([data["name"], item["name"], float(item["paid"]),
                    float(item["allocated"]), float(item["settlements_paid"]),
                    float(item["settlements_received"]), float(item["net"]),
                    item["position"], data["currency"]])

        expenses = wb.create_sheet("Expenses")
        expenses.append(["LEDGER-WISE EXPENSE TRANSACTIONS"])
        expenses.append([])
        expenses.append(["Ledger", "Date", "Description", "Category", "Amount", "Split Method", "Notes", "Currency"])
        for data in report_sets:
            for row in data["expenses"]:
                expenses.append([data["name"], row["expense_date"], row["description"],
                    row["category"], float(Decimal(row["amount"])), row["split_method"],
                    row["notes"], data["currency"]])

        settlements = wb.create_sheet("Settlements")
        settlements.append(["LEDGER-WISE SETTLEMENT HISTORY"])
        settlements.append([])
        settlements.append(["Ledger", "Date", "From (Payable)", "To (Receivable)",
                            "Amount", "Payment Method", "Status", "Currency"])
        for data in report_sets:
            for row in data["settlements"]:
                settlements.append([data["name"], row["date"], row["from"], row["to"],
                    float(row["amount"]), row["method"], row["status"], data["currency"]])

        header_fill = PatternFill("solid", fgColor="173B5E")
        sub_fill = PatternFill("solid", fgColor="DCEAF4")
        thin = Side(style="thin", color="D5DFE8")
        for ws in wb.worksheets:
            ws.freeze_panes = "A5" if ws.title == "Ledger Summary" else "A4"
            ws.sheet_view.showGridLines = False
            for row in ws.iter_rows():
                for cell in row:
                    cell.alignment = Alignment(vertical="center")
                    if cell.row in (1, 4) and cell.value is not None:
                        cell.font = Font(bold=True, color="FFFFFF" if cell.row == 4 else "173B5E",
                                         size=13 if cell.row == 1 else 10)
                        if cell.row == 4:
                            cell.fill = header_fill
                    elif cell.row == 2:
                        cell.font = Font(italic=True, color="60758A")
                    if cell.row >= 4:
                        cell.border = Border(bottom=thin)
            for col in range(1, ws.max_column + 1):
                values = [len(str(ws.cell(row, col).value or "")) for row in range(1, ws.max_row + 1)]
                ws.column_dimensions[get_column_letter(col)].width = min(max(max(values, default=12) + 3, 13), 42)
            if ws.title in ("Ledger Summary", "Participant Balances", "Expenses", "Settlements"):
                for row in ws.iter_rows(min_row=5):
                    for cell in row:
                        if isinstance(cell.value, float):
                            cell.number_format = '#,##0.000;[Red](#,##0.000);-'
        wb.save(path)

    def export_report_pdf(self, path, report_sets):
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
            Paragraph, Spacer, PageBreak, KeepTogether)

        doc = SimpleDocTemplate(path, pagesize=landscape(A4),
            rightMargin=12*mm, leftMargin=12*mm, topMargin=13*mm, bottomMargin=13*mm)
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("ReportTitle", parent=styles["Title"],
            textColor=colors.HexColor("#173B5E"), alignment=TA_LEFT, fontSize=18, leading=22)
        section_style = ParagraphStyle("Section", parent=styles["Heading2"],
            textColor=colors.HexColor("#1769AA"), spaceBefore=8, spaceAfter=6)
        small_style = ParagraphStyle("Small", parent=styles["BodyText"], fontSize=7, leading=9)
        story = [
            Paragraph("Split Mate (Sm) — Financial Report", title_style),
            Paragraph(f"Generated: {datetime.now():%d %B %Y %H:%M}", styles["Normal"]),
            Spacer(1, 8)
        ]

        def add_table(rows, widths=None):
            table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#173B5E")),
                ("TEXTCOLOR", (0,0), (-1,0), colors.white),
                ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE", (0,0), (-1,-1), 7),
                ("GRID", (0,0), (-1,-1), 0.35, colors.HexColor("#D5DFE8")),
                ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#F3F7FA")]),
                ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
                ("LEFTPADDING", (0,0), (-1,-1), 4),
                ("RIGHTPADDING", (0,0), (-1,-1), 4),
                ("TOPPADDING", (0,0), (-1,-1), 4),
                ("BOTTOMPADDING", (0,0), (-1,-1), 4),
            ]))
            story.append(table)
            story.append(Spacer(1, 8))

        story.append(Paragraph("Ledger Summary", section_style))
        summary_rows = [["Ledger", "Currency", "Expenses", "Receivables", "Payables", "Net Difference"]]
        for data in report_sets:
            c = data["currency"]
            summary_rows.append([data["name"], c, fmt(data["expense_total"], c),
                fmt(data["receivable_total"], c), fmt(data["payable_total"], c),
                fmt(data["receivable_total"] - data["payable_total"], c)])
        add_table(summary_rows)

        for idx, data in enumerate(report_sets):
            if idx:
                story.append(PageBreak())
            c = data["currency"]
            story.append(Paragraph(f"Ledger: {data['name']}", section_style))
            story.append(Paragraph(
                f"Type: {data['kind']} &nbsp;&nbsp; Status: {data['status']} &nbsp;&nbsp; "
                f"Settlement method: {data['settlement_method']} &nbsp;&nbsp; Currency: {c}",
                styles["Normal"]))
            story.append(Paragraph("Individual Participant Receivables and Payables", section_style))
            participant_rows = [["Participant", "Paid", "Expense Share", "Settlement Paid",
                "Settlement Received", "Net Balance", "Position"]]
            for item in data["participants"]:
                participant_rows.append([
                    Paragraph(item["name"], small_style), fmt(item["paid"], c),
                    fmt(item["allocated"], c), fmt(item["settlements_paid"], c),
                    fmt(item["settlements_received"], c), fmt(abs(item["net"]), c),
                    item["position"]])
            if len(participant_rows) == 1:
                participant_rows.append(["No participants with activity", "", "", "", "", "", ""])
            add_table(participant_rows, [42*mm, 27*mm, 27*mm, 30*mm, 32*mm, 29*mm, 28*mm])

            story.append(Paragraph("Expense Transactions", section_style))
            expense_rows = [["Date", "Description", "Category", "Amount", "Split Method"]]
            for row in data["expenses"]:
                expense_rows.append([row["expense_date"], Paragraph(row["description"], small_style),
                    row["category"], fmt(Decimal(row["amount"]), c), row["split_method"]])
            if len(expense_rows) == 1:
                expense_rows.append(["", "No expenses recorded", "", "", ""])
            add_table(expense_rows, [25*mm, 85*mm, 40*mm, 35*mm, 35*mm])

            story.append(Paragraph("Settlement History", section_style))
            settlement_rows = [["Date", "From (Payable)", "To (Receivable)", "Amount", "Method", "Status"]]
            for row in data["settlements"]:
                settlement_rows.append([row["date"], row["from"], row["to"],
                    fmt(row["amount"], c), row["method"], row["status"]])
            if len(settlement_rows) == 1:
                settlement_rows.append(["", "No settlements recorded", "", "", "", ""])
            add_table(settlement_rows, [27*mm, 42*mm, 42*mm, 30*mm, 35*mm, 28*mm])

        doc.build(story)


    def backup_database(self):
        path, _ = QFileDialog.getSaveFileName(self, "Backup database", "SplitMate_Backup.db", "SQLite database (*.db)")
        if path:
            try:
                DB.conn.commit()
                shutil.copy2(DB_PATH, path)
                QMessageBox.information(self, "Backup complete", "Database backup created.")
            except Exception as e: QMessageBox.warning(self, "Backup failed", str(e))

    def restore_database(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore database", "", "SQLite database (*.db)")
        if not path: return
        if QMessageBox.question(self, "Restore database", "Replace current data with this backup? The application will close.") != QMessageBox.StandardButton.Yes:
            return
        try:
            DB.conn.close()
            shutil.copy2(path, DB_PATH)
            QMessageBox.information(self, "Restore complete", "Backup restored. Restart the application.")
            QApplication.quit()
        except Exception as e:
            QMessageBox.warning(self, "Restore failed", str(e))
            # Reopen the connection if restoration did not complete.
            DB.conn = sqlite3.connect(str(DB_PATH)); DB.conn.row_factory = sqlite3.Row

    def add_category(self):
        name, ok = QInputDialog.getText(self, "New category", "Category name:")
        if ok and name.strip():
            try:
                DB.conn.execute("INSERT INTO categories(name) VALUES(?)", (name.strip(),))
                DB.conn.commit()
                QMessageBox.information(self, "Category added", "Category is available for future expenses.")
            except sqlite3.IntegrityError:
                QMessageBox.information(self, "Already exists", "That category already exists.")

    def closeEvent(self, event):
        try: DB.close()
        except Exception: pass
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resource_path('assets/splitmate.ico')))
    app.setApplicationName(APP_NAME)
    window = SplitMate()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        logging.exception("Application startup error")
        try:
            QMessageBox.critical(None, "Split Mate error", str(exc))
        except Exception:
            print("Split Mate error:", exc)

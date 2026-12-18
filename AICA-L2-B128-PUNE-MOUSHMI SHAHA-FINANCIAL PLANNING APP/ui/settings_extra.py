"""Settings tabs: Assumptions & Display, and Password. Also the start-up login dialog."""
from __future__ import annotations

import copy
import logging
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QFrame, QGridLayout,
                             QHBoxLayout, QLabel, QLineEdit, QMessageBox, QScrollArea,
                             QVBoxLayout, QWidget)

import config
from core.app_context import AppContext
from core.goals import GOAL_TYPES
from core.security import hash_password, password_problem, verify_password
from data.storage import Storage
from ui.base_page import action_button, secondary_button, section_title
from ui.dropdown import DropDown
from ui.widgets import int_input, percent_input

log = logging.getLogger(__name__)

RETURN_FIELDS = [
    ("equity_return", "Equity return", "Expected long-term yearly return on equity funds "
                                       "(used for goals more than 5 years away)"),
    ("hybrid_return", "Hybrid return", "Expected yearly return on hybrid funds (goals 3 to 5 "
                                       "years away)"),
    ("debt_return", "Debt return", "Expected yearly return on debt funds / deposits (goals "
                                   "less than 3 years away)"),
    ("gold_return", "Gold return", "Expected yearly return on gold"),
    ("post_retirement_return", "Return after retirement",
     "Yearly return on the retirement corpus while it is being used"),
    ("general_inflation", "General inflation", "Yearly rise in household expenses"),
]


# ======================================================================
class AssumptionsTab(QWidget):
    """Default rates used for NEW goals and calculations, plus display options."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.dirty = False
        self._loading = False
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        scroll.setWidget(inner)
        wrap = QVBoxLayout(self)
        wrap.setContentsMargins(0, 0, 0, 0)
        wrap.addWidget(scroll)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(16, 12, 16, 12)

        note = QLabel("⚠  These are planning assumptions, not guarantees – please verify and "
                      "update them from time to time. Changes apply to NEW goals; goals "
                      "already saved keep their own rates (you can edit them on the Goals "
                      "screen).")
        note.setWordWrap(True)
        note.setStyleSheet("background:#FFF6DB;color:#9A6B00;padding:6px;border-radius:4px;"
                           "font-weight:bold;")
        lay.addWidget(note)

        cols = QHBoxLayout()
        cols.setSpacing(30)
        lay.addLayout(cols)

        left = QVBoxLayout()
        left.addWidget(section_title("Expected returns and inflation (% per year)"))
        f1 = QFormLayout()
        f1.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.w: dict[str, Any] = {}
        for key, label, tip in RETURN_FIELDS:
            sp = percent_input(0, tip, 0, 30)
            sp.valueChanged.connect(self._changed)
            self.w[key] = sp
            f1.addRow(label + ":", sp)
        left.addLayout(f1)
        left.addWidget(section_title("Retirement and emergency fund"))
        f2 = QFormLayout()
        f2.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        for key, label, lo, hi, suffix, tip in (
                ("retirement_age", "Retirement age", 40, 80, " yrs",
                 "Default retirement age for new retirement goals"),
                ("life_expectancy", "Life expectancy", 60, 110, " yrs",
                 "Age up to which retirement income is planned"),
                ("emergency_months", "Emergency fund", 1, 24, " months",
                 "Months of expenses (plus EMIs) kept aside for emergencies")):
            sp = int_input(0, lo, hi, suffix, tip)
            sp.valueChanged.connect(self._changed)
            self.w[key] = sp
            f2.addRow(label + ":", sp)
        left.addLayout(f2)
        left.addStretch(1)
        cols.addLayout(left, 1)

        right = QVBoxLayout()
        right.addWidget(section_title("Inflation by goal type (% per year)"))
        g = QGridLayout()
        self.goal_w: dict[str, Any] = {}
        for i, gt in enumerate(GOAL_TYPES):
            sp = percent_input(0, f"Yearly rise in the cost of a '{gt}' goal", 0, 30)
            sp.valueChanged.connect(self._changed)
            self.goal_w[gt] = sp
            lbl = QLabel(gt + ":")
            lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            g.addWidget(lbl, i, 0)
            g.addWidget(sp, i, 1)
        right.addLayout(g)
        right.addWidget(section_title("Display"))
        self.lakh = QCheckBox("Also show large amounts in Lakh / Crore, e.g. "
                              "₹ 12,34,567 (12.35 Lakh)")
        self.lakh.setToolTip("Applies to result figures on screen and in reports")
        self.lakh.toggled.connect(self._changed)
        right.addWidget(self.lakh)
        right.addStretch(1)
        cols.addLayout(right, 1)

        row = QHBoxLayout()
        save = action_button("Save Assumptions", "Save these defaults (Ctrl+S)")
        save.clicked.connect(self.save)
        reset = secondary_button("Restore Defaults", "Put back the built-in starting values")
        reset.clicked.connect(self.reset)
        row.addWidget(save)
        row.addWidget(reset)
        row.addStretch(1)
        lay.addSpacing(8)
        lay.addLayout(row)
        lay.addStretch(1)
        ctx.data_dir_changed.connect(self.load)
        self.load()

    def _changed(self, *_: Any) -> None:
        if not self._loading:
            self.dirty = True

    def _fill(self, a: dict[str, Any], show_lakh: bool) -> None:
        self._loading = True
        for key, sp in self.w.items():
            v = a.get(key, config.DEFAULT_SETTINGS["assumptions"].get(key, 0))
            sp.setValue(int(v) if isinstance(sp.value(), int) else float(v))
        gi = a.get("goal_inflation", {})
        for gt, sp in self.goal_w.items():
            sp.setValue(float(gi.get(gt, a.get("general_inflation", 6))))
        self.lakh.setChecked(show_lakh)
        self._loading = False

    def load(self) -> None:
        s = self.ctx.storage.load_settings()
        self._fill(s.get("assumptions", {}), bool(s.get("show_lakh_crore", True)))
        self.dirty = False

    def save(self) -> bool:
        vals = {k: sp.value() for k, sp in self.w.items()}
        if vals["life_expectancy"] <= vals["retirement_age"]:
            QMessageBox.warning(self, "Please check",
                                "Life expectancy must be more than the retirement age.")
            return False
        s = self.ctx.storage.load_settings()
        a = s.setdefault("assumptions", {})
        a.update(vals)
        a["goal_inflation"] = {gt: sp.value() for gt, sp in self.goal_w.items()}
        s["show_lakh_crore"] = self.lakh.isChecked()
        self.ctx.storage.save_settings(s)
        self.dirty = False
        self.ctx.settings_changed.emit()
        log.info("Assumptions saved")
        QMessageBox.information(self, "Saved", "Assumptions saved. They will be used for new "
                                               "goals and calculations.")
        return True

    def reset(self) -> None:
        if QMessageBox.question(self, "Restore defaults",
                                "Put back the built-in starting values on screen? (Click Save "
                                "to keep them.)") != QMessageBox.StandardButton.Yes:
            return
        d = copy.deepcopy(config.DEFAULT_SETTINGS)
        self._fill(d["assumptions"], d["show_lakh_crore"])
        self.dirty = True


# ======================================================================
class PasswordTab(QWidget):
    """Optional login password (stored only as a salted hash)."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.addWidget(section_title("Login password (optional)"))
        self.status = QLabel()
        self.status.setStyleSheet("font-weight:bold;font-size:11pt;")
        lay.addWidget(self.status)
        info = QLabel("When a password is set, the app asks for it every time it starts. "
                      "Only a scrambled (hashed) form is stored, never the password itself.\n"
                      "Note: the password stops other people opening the app on this computer; "
                      "it does not encrypt the data files, so keep Windows itself protected "
                      "with a password too.")
        info.setWordWrap(True)
        info.setStyleSheet("color:#5B6B7F;")
        lay.addWidget(info)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.cur = self._pw("Your present password")
        self.new = self._pw(f"At least 4 characters")
        self.confirm = self._pw("Type the new password again")
        self.cur_row_lbl = QLabel("Current password:")
        form.addRow(self.cur_row_lbl, self.cur)
        form.addRow("New password:", self.new)
        form.addRow("Confirm new password:", self.confirm)
        box = QWidget()
        box.setMaximumWidth(520)
        box.setLayout(form)
        lay.addWidget(box)
        row = QHBoxLayout()
        self.btn_set = action_button("Set Password", "Save the new password")
        self.btn_set.clicked.connect(self.set_password)
        self.btn_remove = secondary_button("Remove Password",
                                           "Stop asking for a password at start-up")
        self.btn_remove.clicked.connect(self.remove_password)
        row.addWidget(self.btn_set)
        row.addWidget(self.btn_remove)
        row.addStretch(1)
        lay.addLayout(row)
        tip = QLabel("Forgot the password? See 'Forgotten password' in the README file.")
        tip.setStyleSheet("color:#5B6B7F;font-size:9pt;")
        lay.addWidget(tip)
        lay.addStretch(1)
        ctx.data_dir_changed.connect(self.refresh)
        self.refresh()

    @staticmethod
    def _pw(tip: str) -> QLineEdit:
        e = QLineEdit()
        e.setEchoMode(QLineEdit.EchoMode.Password)
        e.setToolTip(tip)
        return e

    def _stored(self) -> str:
        return self.ctx.storage.load_settings().get("password_hash", "")

    def refresh(self) -> None:
        has = bool(self._stored())
        self.status.setText("🔒  A login password is set." if has
                            else "🔓  No password – the app opens directly.")
        self.status.setStyleSheet(f"font-weight:bold;font-size:11pt;color:"
                                  f"{config.GREEN if has else config.NAVY};")
        self.cur.setVisible(has)
        self.cur_row_lbl.setVisible(has)
        self.btn_set.setText("Change Password" if has else "Set Password")
        self.btn_remove.setEnabled(has)
        for e in (self.cur, self.new, self.confirm):
            e.clear()

    def _check_current(self) -> bool:
        stored = self._stored()
        if stored and not verify_password(self.cur.text(), stored):
            QMessageBox.warning(self, "Wrong password", "The current password is not correct.")
            self.cur.selectAll()
            self.cur.setFocus()
            return False
        return True

    def set_password(self) -> None:
        if not self._check_current():
            return
        problem = password_problem(self.new.text(), self.confirm.text())
        if problem:
            QMessageBox.warning(self, "Password", problem)
            return
        s = self.ctx.storage.load_settings()
        s["password_hash"] = hash_password(self.new.text())
        self.ctx.storage.save_settings(s)
        log.info("Login password set / changed")
        self.refresh()
        QMessageBox.information(self, "Password saved",
                                "The password is saved. It will be asked for the next time the "
                                "app starts. Please remember it!")

    def remove_password(self) -> None:
        if not self._check_current():
            return
        s = self.ctx.storage.load_settings()
        s["password_hash"] = ""
        self.ctx.storage.save_settings(s)
        log.info("Login password removed")
        self.refresh()
        QMessageBox.information(self, "Password removed", "The app will now open without a "
                                                          "password.")


# ======================================================================
class PrinterTab(QWidget):
    """Preferred printer, copies, colour and whether to show the Windows Print dialog."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.dirty = False
        self._loading = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.addWidget(section_title("Printer"))
        info = QLabel("Reports and calculator results are printed on A4 paper exactly as they "
                      "appear in Print Preview and in the PDF. Choose the printer you normally "
                      "use; you can still pick another one in Print Preview each time.")
        info.setWordWrap(True)
        info.setStyleSheet("color:#5B6B7F;")
        lay.addWidget(info)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        prow = QHBoxLayout()
        self.printer = DropDown()
        self.printer.setMinimumWidth(340)
        self.printer.setToolTip("Printer used for Print (Ctrl+P) and offered first in Print "
                                "Preview")
        self.printer.currentIndexChanged.connect(self._changed)
        refresh = secondary_button("Refresh List", "Look again for printers (e.g. after "
                                                   "connecting a new printer)")
        refresh.clicked.connect(self.load)
        prow.addWidget(self.printer, 1)
        prow.addWidget(refresh)
        form.addRow("Printer:", prow)
        self.copies = int_input(1, 1, 50, "", "How many copies to print each time")
        self.copies.setFixedWidth(90)
        self.copies.valueChanged.connect(self._changed)
        form.addRow("Copies:", self.copies)
        self.bw = QCheckBox("Print in black && white (saves colour ink)")
        self.bw.setToolTip("Charts and headings are printed in shades of grey")
        self.bw.toggled.connect(self._changed)
        form.addRow("", self.bw)
        self.ask = QCheckBox("Show the Windows Print dialog when I click Print "
                             "(to choose pages, paper tray, printer properties)")
        self.ask.setToolTip("Untick to print straight away on the printer chosen above")
        self.ask.toggled.connect(self._changed)
        form.addRow("", self.ask)
        box = QWidget()
        box.setMaximumWidth(760)
        box.setLayout(form)
        lay.addWidget(box)

        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        row = QHBoxLayout()
        save = action_button("Save Printer Settings", "Save these settings (Ctrl+S)")
        save.clicked.connect(self.save)
        test = secondary_button("Print Test Page", "Print one page to check the printer")
        test.clicked.connect(self.print_test)
        win = secondary_button("Windows Printer Settings",
                               "Add a printer or set the Windows default printer")
        win.clicked.connect(lambda: __import__("os").startfile("ms-settings:printers"))
        for b in (save, test, win):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        ctx.data_dir_changed.connect(self.load)
        self.load()

    def _changed(self, *_: Any) -> None:
        if not self._loading:
            self.dirty = True

    def load(self) -> None:
        from ui.printing import load_prefs, printer_names, windows_default_printer
        self._loading = True
        prefs = load_prefs(self.ctx.storage)
        default = windows_default_printer()
        self.printer.clear()
        self.printer.addItem(f"Windows default printer ({default or 'none set'})", "")
        for name in printer_names():
            self.printer.addItem(name, name)
        idx = self.printer.findData(prefs.get("printer", ""))
        self.printer.setCurrentIndex(max(0, idx))
        self.copies.setValue(int(prefs.get("copies", 1)))
        self.bw.setChecked(not prefs.get("color", True))
        self.ask.setChecked(bool(prefs.get("ask", True)))
        n = len(printer_names())
        if n == 0:
            self.status.setText("⚠  No printer is installed on this computer. Click 'Windows "
                                "Printer Settings' to add one. You can still save PDFs.")
            self.status.setStyleSheet("color:#9A6B00;font-weight:bold;")
        else:
            self.status.setText(f"{n} printer{'s' if n != 1 else ''} found on this computer.")
            self.status.setStyleSheet(f"color:{config.GREEN};font-weight:bold;")
        if prefs.get("printer") and idx < 0:
            self.status.setText(f"⚠  The saved printer '{prefs['printer']}' is not available "
                                "now – the Windows default printer will be used.")
            self.status.setStyleSheet("color:#9A6B00;font-weight:bold;")
        self._loading = False
        self.dirty = False

    def prefs(self) -> dict[str, Any]:
        return {"printer": self.printer.currentData() or "", "copies": self.copies.value(),
                "color": not self.bw.isChecked(), "ask": self.ask.isChecked()}

    def save(self) -> bool:
        s = self.ctx.storage.load_settings()
        s["printing"] = self.prefs()
        self.ctx.storage.save_settings(s)
        self.dirty = False
        log.info("Printer settings saved: %s", s["printing"])
        QMessageBox.information(self, "Saved", "Printer settings saved.")
        return True

    def print_test(self) -> None:
        import os
        import tempfile
        from pathlib import Path
        from reports.pdf_report import build_test_page
        from ui.printing import chosen_printer, make_printer, send_to_printer
        prefs = self.prefs()
        name = chosen_printer(prefs)
        fd, tmp = tempfile.mkstemp(suffix=".pdf", prefix="sa_test_page_")
        os.close(fd)
        try:
            build_test_page(self.ctx.storage, Path(tmp), name)
            send_to_printer(self, Path(tmp), make_printer(prefs, copies=1))
        except Exception as exc:
            log.exception("Test page failed")
            QMessageBox.critical(self, "Test page", f"The test page could not be printed:\n{exc}")
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass

# ======================================================================
class LoginDialog(QDialog):
    """Asked at start-up when a password is set. Five tries, then the app closes."""

    MAX_TRIES = 5

    def __init__(self, storage: Storage) -> None:
        super().__init__()
        self.stored = storage.load_settings().get("password_hash", "")
        self.tries = 0
        self.setWindowTitle(f"{config.APP_NAME} – Login")
        self.setWindowIcon(QIcon(str(config.resource_path("assets/app.ico"))))
        self.setFixedWidth(380)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        logo = QLabel()
        pix = QPixmap(str(storage.logo_path()))
        if not pix.isNull():
            logo.setPixmap(pix.scaled(200, 80, Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(logo)
        lay.addWidget(QLabel("Please enter your password:"))
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.pw.setToolTip("The password set in Settings > Password")
        self.pw.returnPressed.connect(self.try_login)
        lay.addWidget(self.pw)
        self.msg = QLabel()
        self.msg.setStyleSheet(f"color:{config.RED};font-weight:bold;")
        lay.addWidget(self.msg)
        row = QHBoxLayout()
        ok = action_button("Open", "Open the app")
        ok.clicked.connect(self.try_login)
        ok.setDefault(True)
        cancel = secondary_button("Exit", "Close without opening")
        cancel.clicked.connect(self.reject)
        row.addStretch(1)
        row.addWidget(ok)
        row.addWidget(cancel)
        lay.addLayout(row)

    def try_login(self) -> None:
        if verify_password(self.pw.text(), self.stored):
            log.info("Login successful")
            self.accept()
            return
        self.tries += 1
        log.warning("Wrong password entered (%d)", self.tries)
        if self.tries >= self.MAX_TRIES:
            QMessageBox.critical(self, "Login", "Too many wrong attempts. The app will close.")
            self.reject()
            return
        self.msg.setText(f"Wrong password. {self.MAX_TRIES - self.tries} tries left.")
        self.pw.selectAll()
        self.pw.setFocus()


def ask_login(storage: Storage) -> bool:
    """True if no password is set or the right password was entered."""
    if not storage.load_settings().get("password_hash"):
        return True
    return LoginDialog(storage).exec() == QDialog.DialogCode.Accepted

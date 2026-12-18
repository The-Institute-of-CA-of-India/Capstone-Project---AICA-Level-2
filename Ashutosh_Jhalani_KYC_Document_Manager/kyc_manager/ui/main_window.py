"""Main window: navigation, dashboard and the inactivity lock."""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QMainWindow, QStackedWidget, QVBoxLayout,
                               QWidget)

from .. import APP_NAME, APP_VERSION
from ..core.detect import display_date
from ..core import naming
from ..services.clients import ClientService
from ..services.context import AppContext
from ..services.users import UserService
from .admin_ui import AuditPage, SettingsPage, UsersPage
from .auth import LockDialog
from .clients_ui import ClientDialog, ClientsPage, NewClientDialog
from .common import hbox, make_table, primary, set_rows, stat_card
from .export_ui import ExportPage


class ActivityFilter(QObject):
    def __init__(self):
        super().__init__()
        self.last = time.monotonic()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Wheel, QEvent.MouseMove):
            self.last = time.monotonic()
        return False


class DashboardPage(QWidget):
    def __init__(self, ctx: AppContext, main, users: UserService, parent=None):
        super().__init__(parent)
        self.ctx, self.main, self.users = ctx, main, users
        self.svc = ClientService(ctx)
        lay = QVBoxLayout(self)
        self.title = QLabel("Dashboard")
        self.title.setObjectName("h1")
        lay.addWidget(self.title)
        c1, self.v_total = stat_card("Total clients", "0")
        c2, self.v_incomplete = stat_card("Clients with pending items", "0")
        c3, self.v_expired = stat_card("Documents expired", "0")
        c4, self.v_soon = stat_card("Expiring soon", "0")
        new = primary("New client")
        new.clicked.connect(main.new_client)
        cards = QHBoxLayout()
        for c in (c1, c2, c3, c4):
            cards.addWidget(c)
        lay.addLayout(cards)
        lay.addLayout(hbox(new))
        self.locked_note = QLabel("")
        self.locked_note.setStyleSheet("color:#a4262c; font-weight:600")
        lay.addWidget(self.locked_note)
        lay.addWidget(QLabel("<b>Expiry alerts</b> (double-click to open the client)"))
        self.alerts = make_table(["Code", "Client", "Document", "Expiry", "Days left", "Alert"])
        self.alerts.doubleClicked.connect(lambda *_: self._open(self.alerts))
        lay.addWidget(self.alerts, 2)
        lay.addWidget(QLabel("<b>Recent uploads</b>"))
        self.recent = make_table(["Code", "Document", "File name", "Uploaded by", "Uploaded on"])
        self.recent.doubleClicked.connect(lambda *_: self._open(self.recent))
        lay.addWidget(self.recent, 2)

    def _open(self, table):
        r = table.currentRow()
        if r >= 0:
            self.main.open_client(table.item(r, 0).text())

    def refresh(self):
        d = self.svc.dashboard()
        self.v_total.setText(str(d["total"]))
        self.v_incomplete.setText(str(d["incomplete"]))
        expired = [a for a in d["alerts"] if a["days"] < 0]
        self.v_expired.setText(str(len(expired)))
        self.v_soon.setText(str(len(d["alerts"]) - len(expired)))
        set_rows(self.alerts, [[a["code"], a["name"].title(), a["document"], display_date(a["expiry"]),
                                a["days"], a["bucket"]] for a in d["alerts"]])
        set_rows(self.recent, [[r["client_code"], naming.DOC_DISPLAY_NAMES.get(r["doc_type"], r["doc_type"]) +
                                (f" – {r['description']}" if r["description"] else ""), r["file_name"],
                                r["uploaded_by"], (r["uploaded_on"] or "").replace("T", " ")[:16]]
                               for r in d["recent"]])
        if self.ctx.user and self.ctx.user.is_admin:
            locked = self.users.locked_users()
            self.locked_note.setText("Locked accounts (too many wrong passwords): " +
                                     ", ".join(r["email"] for r in locked) if locked else "")


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext, users: UserService, activity: ActivityFilter):
        super().__init__()
        self.ctx, self.users, self.activity = ctx, users, activity
        self.signed_out = False
        u = ctx.user
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION} – {u.full_name or u.email} ({u.role})")
        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(210)
        self.stack = QStackedWidget()
        lay.addWidget(self.nav)
        page_box = QWidget()
        pl = QVBoxLayout(page_box)
        pl.setContentsMargins(16, 12, 16, 12)
        pl.addWidget(self.stack)
        lay.addWidget(page_box, 1)
        self.setCentralWidget(central)

        self.pages = []
        self.dashboard = DashboardPage(ctx, self, users)
        self.clients = ClientsPage(ctx, self)
        self._add("Dashboard", self.dashboard)
        self._add("Clients", self.clients)
        self._add("New client", None)
        self._add("Export / Import", ExportPage(ctx))
        if u.is_admin:
            self.audit_page = AuditPage(ctx)
            self.users_page = UsersPage(ctx, users)
            self._add("Staff activity log", self.audit_page)
            self._add("Users", self.users_page)
        self.settings = SettingsPage(ctx)
        self._add("Settings", self.settings)
        self._add("Sign out", None)
        self.nav.currentRowChanged.connect(self._nav)
        self.nav.setCurrentRow(0)
        self.resize(1320, 820)

        self.lock_timer = QTimer(self)
        self.lock_timer.timeout.connect(self._check_idle)
        self.lock_timer.start(20_000)

    def _add(self, title: str, page):
        self.nav.addItem(title)
        self.pages.append(page)
        if page is not None:
            self.stack.addWidget(page)

    def _nav(self, row: int):
        title = self.nav.item(row).text()
        page = self.pages[row]
        if title == "New client":
            self.nav.blockSignals(True)
            self.nav.setCurrentRow(1)
            self.nav.blockSignals(False)
            self.stack.setCurrentWidget(self.clients)
            self.new_client()
            return
        if title == "Sign out":
            self.sign_out()
            return
        self.stack.setCurrentWidget(page)
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception as exc:
                self.ctx.log.exception("refresh failed")
                from .common import error
                error(self, exc)

    def refresh_all(self):
        for p in (self.dashboard, self.clients):
            p.refresh()

    def new_client(self):
        dlg = NewClientDialog(self.ctx, self)
        dlg.open_existing.connect(self.open_client)
        if dlg.exec() and dlg.created_code:
            self.refresh_all()
            self.open_client(dlg.created_code)

    def open_client(self, code: str):
        dlg = ClientDialog(self.ctx, code, self)
        dlg.changed.connect(self.refresh_all)
        self.ctx.audit("client viewed", code)
        dlg.exec()
        self.refresh_all()

    def sign_out(self):
        self.users.logout()
        self.signed_out = True
        self.close()

    def _check_idle(self):
        minutes = int(self.ctx.db.get_setting("inactivity_lock_minutes", "15") or 15)
        if time.monotonic() - self.activity.last < minutes * 60:
            return
        self.lock_timer.stop()
        dlg = LockDialog(self.users, self)
        ok = dlg.exec()
        self.activity.last = time.monotonic()
        if ok:
            self.lock_timer.start(20_000)
        else:
            self.sign_out()

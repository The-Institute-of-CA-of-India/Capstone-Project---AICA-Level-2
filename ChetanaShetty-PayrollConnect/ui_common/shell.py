"""Application shell: context object, main window with sidebar navigation, and the launcher."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QStackedWidget, QVBoxLayout, QWidget, QDialog)

from core.security import KeyPair
from core.tax_config import TaxConfigRegistry
from database.connection import Database, app_data_dir
from services.auth import AuthService, Session, ensure_keypair
from ui_common import theme
from ui_common.auth_ui import FirstRunDialog, IdleLock, LoginDialog


@dataclass
class AppContext:
    app_name: str                  # client | ca
    app_title: str
    data_dir: Path
    db: Database
    auth: AuthService
    session: Session
    kp: KeyPair
    registry: TaxConfigRegistry
    company_id: int | None = None
    window: object = None
    listeners: list = field(default_factory=list)

    @property
    def repo(self):
        return self.session.repo

    @property
    def is_ca(self) -> bool:
        return self.app_name == "ca"

    @property
    def simple(self) -> bool:
        """Simple mode (default): fewer screens and buttons, no reason prompts, no locking of finished months.
        Full mode: every control (approvals, versions, reasons, audit trail). Changed in Settings > General."""
        return (self.repo.get_setting("ui_mode") or "simple") != "full"

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    def set_company(self, company_id: int | None) -> None:
        self.company_id = company_id
        if company_id is not None:
            self.repo.set_setting("last_company_id", company_id)
        errors = []
        for fn in list(self.listeners):
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - one page must not stop the others refreshing
                errors.append(str(exc))
        if errors:
            raise RuntimeError("Some pages could not refresh: " + "; ".join(errors))

    def status(self, text: str) -> None:
        if self.window:
            self.window.statusBar().showMessage(text, 8000)


def app_icon(letter: str) -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(theme.NAVY))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(0, 0, 64, 64, 12, 12)
    p.setBrush(QColor(theme.TEAL))
    p.drawRect(0, 48, 64, 16)
    p.setPen(QColor("white"))
    f = QFont("Segoe UI", 26, QFont.Bold)
    p.setFont(f)
    p.drawText(pm.rect().adjusted(0, -8, 0, -8), Qt.AlignCenter, letter)
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext, pages: list):
        super().__init__()
        self.ctx = ctx
        ctx.window = self
        from ui_common import widgets
        widgets.SIMPLE = ctx.simple
        if ctx.simple:
            pages = [p for p in pages if not getattr(p, "full_only", False)]
        self.setWindowTitle(f"{theme.PRODUCT} - {ctx.app_title}" + ("  (Simple mode)" if ctx.simple else ""))
        self.resize(1360, 820)
        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(232)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        b = QLabel(theme.PRODUCT)
        b.setObjectName("Brand")
        s = QLabel(f"{ctx.app_title}\n{theme.TAGLINE}")
        s.setObjectName("BrandSub")
        s.setWordWrap(True)
        sl.addWidget(b)
        sl.addWidget(s)
        self.nav = QListWidget()
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setTextElideMode(Qt.ElideRight)
        sl.addWidget(self.nav, 1)
        foot = QLabel(f"{theme.DEVELOPER}\n{theme.FIRM}\nv{theme.VERSION}")
        foot.setObjectName("BrandSub")
        foot.setWordWrap(True)
        sl.addWidget(foot)
        self.stack = QStackedWidget()
        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.pages = []
        for page_cls in pages:
            page = page_cls(ctx)
            self.pages.append(page)
            self.stack.addWidget(page)
            QListWidgetItem(page.title, self.nav)
        self.nav.currentRowChanged.connect(self._show)
        self.nav.setCurrentRow(0)
        user = ctx.session.user
        self.statusBar().showMessage(f"Signed in as {user['username']} ({user['role']})  |  data folder: "
                                     f"{ctx.data_dir}")
        self.idle = IdleLock(self, ctx.auth, ctx.session,
                             int(ctx.repo.get_setting("lock_minutes", 10) or 10))

    def _show(self, row: int):
        if row < 0:
            return
        self.stack.setCurrentIndex(row)
        try:
            self.pages[row].refresh()
        except Exception as exc:  # noqa: BLE001
            from ui_common.widgets import error
            error(self, str(exc))

    def goto(self, title: str) -> None:
        for i, p in enumerate(self.pages):
            if p.title == title:
                self.nav.setCurrentRow(i)
                return


def build_context(app_name: str, app_title: str, session: Session, db: Database, auth: AuthService,
                  data_dir: Path) -> AppContext:
    kp = ensure_keypair(session)
    repo = session.repo
    repo.set_setting("app_role", app_name)
    registry = TaxConfigRegistry(approval_lookup=lambda code, h: session.repo.config_approval(code, h))
    last = repo.get_setting("last_company_id")
    company_id = None
    if last is not None:
        try:
            repo.get_company(int(last))
            company_id = int(last)
        except Exception:  # noqa: BLE001
            company_id = None
    if company_id is None:
        companies = repo.list_companies(active_only=True)
        company_id = companies[0]["id"] if companies else None
    return AppContext(app_name, app_title, data_dir, db, auth, session, kp, registry, company_id)


def launch(app_name: str, app_title: str, pages: list, letter: str) -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        from ui_common import selftest
        return selftest.run(sys.argv[2], app_name)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(f"{theme.PRODUCT} {app_title}")
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLE)
    app.setWindowIcon(app_icon(letter))
    data_dir = app_data_dir(app_name)
    db = Database(data_dir / f"payroll_{app_name}.db")
    auth = AuthService(db)
    dlg = FirstRunDialog(auth, app_title) if auth.needs_setup() else LoginDialog(auth, app_title)
    if dlg.exec() != QDialog.Accepted or dlg.session is None:
        return 0
    ctx = build_context(app_name, app_title, dlg.session, db, auth, data_dir)
    win = MainWindow(ctx, pages)
    win.show()
    rc = app.exec()
    db.close()
    return rc

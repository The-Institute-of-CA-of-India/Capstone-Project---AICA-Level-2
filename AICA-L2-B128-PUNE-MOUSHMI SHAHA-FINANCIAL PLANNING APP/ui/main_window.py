"""Main window: left sidebar navigation, toolbar, menus and the screen area."""
from __future__ import annotations

import logging

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QAction, QCloseEvent, QIcon, QKeySequence, QPixmap
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QMainWindow,
                             QMessageBox, QStackedWidget, QToolBar, QVBoxLayout, QWidget)

import config
from core.app_context import AppContext
from ui.base_page import BasePage
from ui.dashboard import DashboardPage
from ui.calculators_page import CalculatorsPage
from ui.clients_page import ClientsPage
from ui.goals_page import GoalsPage
from ui.recommendations_page import RecommendationsPage
from ui.reports_page import ReportsPage
from ui.risk_page import RiskProfilePage
from ui.dialogs import show_about, show_self_tests
from ui.settings_page import SettingsPage

log = logging.getLogger(__name__)

PRINT_ACTIONS = ("print", "export_pdf", "preview")

# (toolbar action key, label, shortcut, tooltip)
TOOLBAR = [
    ("new", "New", QKeySequence.StandardKey.New, "Start a new record (Ctrl+N)"),
    ("save", "Save", QKeySequence.StandardKey.Save, "Save the current record (Ctrl+S)"),
    ("search", "Search", QKeySequence.StandardKey.Find, "Search clients (Ctrl+F)"),
    ("delete", "Delete", None, "Delete the selected record (it can be restored later)"),
    ("clear", "Clear", None, "Clear the form"),
    ("print", "Print", QKeySequence.StandardKey.Print,
     "Print the report / result (Ctrl+P) – printer set in Settings > Printer"),
    ("export_pdf", "Export PDF", None, "Save as a PDF file"),
    ("preview", "Print Preview", "Ctrl+Shift+P",
     "See the report before printing (Ctrl+Shift+P)"),
]


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{config.APP_NAME}  –  Financial Planning")
        self.setWindowIcon(QIcon(str(config.resource_path("assets/app.ico"))))
        self.resize(1280, 800)
        self.setMinimumSize(1024, 650)

        self._build_toolbar()
        self._build_menus()

        # ---- central area: sidebar + stacked pages
        central = QWidget()
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self._build_sidebar())
        self.stack = QStackedWidget()
        h.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.pages: list[BasePage] = []
        self.dashboard = DashboardPage(ctx)
        self._add_page("Dashboard", self.dashboard)
        self.clients_page = ClientsPage(ctx)
        self._add_page("Clients", self.clients_page)
        self.risk_page = RiskProfilePage(ctx)
        self._add_page("Risk Profile", self.risk_page)
        self.goals_page = GoalsPage(ctx)
        self._add_page("Goals", self.goals_page)
        self.calculators = CalculatorsPage(ctx)
        self._add_page("Calculators", self.calculators)
        self.reco_page = RecommendationsPage(ctx)
        self._add_page("Recommendations", self.reco_page)
        self.reports_page = ReportsPage(ctx)
        self._add_page("Reports", self.reports_page)
        self.reports_page.export_requested.connect(self.clients_page.export)
        self.settings_page = SettingsPage(ctx)
        self._add_page("Settings", self.settings_page)

        self.nav.currentRowChanged.connect(self._on_nav)
        self.nav.setCurrentRow(0)
        self.dashboard.search_requested.connect(self._on_dashboard_search)
        self.dashboard.client_open_requested.connect(self._on_dashboard_open)
        ctx.current_client_changed.connect(self._show_current_client)

        self.statusBar().showMessage(f"Data folder: {ctx.data_dir}")
        ctx.data_dir_changed.connect(
            lambda: self.statusBar().showMessage(f"Data folder: {self.ctx.data_dir}"))
        ctx.settings_changed.connect(self._refresh_logo)

    # ------------------------------------------------------------------ building
    def _build_sidebar(self) -> QWidget:
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(220)
        v = QVBoxLayout(side)
        v.setContentsMargins(12, 14, 12, 12)
        v.setSpacing(10)
        self.logo_lbl = QLabel()
        self.logo_lbl.setObjectName("SidebarLogo")
        self.logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_lbl.setFixedHeight(96)
        v.addWidget(self.logo_lbl)
        self._refresh_logo()
        self.nav = QListWidget()
        self.nav.setObjectName("SidebarList")
        self.nav.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        v.addWidget(self.nav, 1)
        ver = QLabel(f"Version {config.APP_VERSION}")
        ver.setStyleSheet("color:#8FA3C0; font-size:8.5pt;")
        v.addWidget(ver)
        return side

    def _refresh_logo(self) -> None:
        pix = QPixmap(str(self.ctx.storage.logo_path()))
        if not pix.isNull():
            self.logo_lbl.setPixmap(pix.scaled(
                180, 80, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main toolbar")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.addToolBar(tb)
        self.actions_by_key: dict[str, QAction] = {}
        for key, label, shortcut, tip in TOOLBAR:
            act = QAction(label, self)
            act.setToolTip(tip)
            if shortcut is not None:
                act.setShortcut(QKeySequence(shortcut))
            act.triggered.connect(lambda _=False, k=key: self._dispatch(k))
            tb.addAction(act)
            self.actions_by_key[key] = act
            if key in ("search", "clear"):
                tb.addSeparator()

    def _build_menus(self) -> None:
        bar = self.menuBar()
        m_file = bar.addMenu("&File")
        for key in ("new", "save", "print", "export_pdf", "preview"):
            m_file.addAction(self.actions_by_key[key])
        m_file.addSeparator()
        quit_act = QAction("E&xit", self)
        quit_act.triggered.connect(self.close)
        m_file.addAction(quit_act)

        self.help_menu = bar.addMenu("&Help")
        tests = QAction("Run &Calculation Tests", self)
        tests.setToolTip("Check that all calculators give the correct reference results")
        tests.triggered.connect(lambda: show_self_tests(self))
        self.help_menu.addAction(tests)
        self.help_menu.addSeparator()
        about = QAction("&About", self)
        about.triggered.connect(lambda: show_about(self.ctx.storage, self))
        self.help_menu.addAction(about)

    def _add_page(self, nav_label: str, page: BasePage) -> None:
        self.nav.addItem(nav_label)
        self.stack.addWidget(page)
        self.pages.append(page)

    # ------------------------------------------------------------------ behaviour
    def current_page(self) -> BasePage:
        return self.pages[self.stack.currentIndex()]

    def go_to(self, nav_label: str) -> None:
        for i in range(self.nav.count()):
            if self.nav.item(i).text() == nav_label:
                self.nav.setCurrentRow(i)
                return

    def _on_nav(self, row: int) -> None:
        if row < 0:
            return
        self.stack.setCurrentIndex(row)
        self.pages[row].on_shown()

    def _dispatch(self, action: str) -> None:
        page = self.current_page()
        try:
            handled = page.handle_action(action)
        except Exception:
            log.exception("Toolbar action %s failed on %s", action, page.title)
            raise
        if not handled and action in PRINT_ACTIONS and page in (
                self.dashboard, self.clients_page, self.risk_page, self.goals_page,
                self.reco_page):
            handled = self._client_report(action, page)
        if not handled:
            label = self.actions_by_key[action].text()
            self.statusBar().showMessage(f"'{label}' is not used on the {page.title} screen.",
                                         4000)

    def _client_report(self, action: str, page: BasePage) -> bool:
        """Print / PDF / Preview on a client screen makes the full client report."""
        if not self.ctx.current_client_id:
            QMessageBox.information(self, "Client report", "Please select or open a client "
                                    "first, then print the report.")
            return True
        if page.has_unsaved_changes() and QMessageBox.question(
                self, "Unsaved changes",
                f"The {page.title} screen has unsaved changes, which will NOT be in the "
                "report. Continue anyway?\n\n(Choose No and save first to include them.)"
        ) != QMessageBox.StandardButton.Yes:
            return True
        self.go_to("Reports")
        self.reports_page.output(action)
        return True

    def _on_dashboard_search(self, text: str) -> None:
        self.go_to("Clients")
        self.clients_page.set_search(text)

    def _on_dashboard_open(self, client_id: str) -> None:
        self.go_to("Clients")
        self.clients_page.open_client(client_id)

    def _show_current_client(self, client_id: str) -> None:
        """Show the client being worked on in the window title."""
        base = f"{config.APP_NAME}  –  Financial Planning"
        rec = self.ctx.clients.get(client_id) if client_id else None
        if rec:
            self.setWindowTitle(f"{base}   [{client_id} – "
                                f"{rec['personal'].get('full_name', '')}]")
        else:
            self.setWindowTitle(base)

    def closeEvent(self, event: QCloseEvent) -> None:
        unsaved = [p.title for p in self.pages if p.has_unsaved_changes()]
        if unsaved:
            ans = QMessageBox.question(
                self, "Unsaved changes",
                "You have unsaved changes in: " + ", ".join(unsaved) +
                "\n\nClose without saving?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        try:
            if not self.ctx.storage.find_corrupt_files():
                self.ctx.storage.create_backup("auto")
        except Exception:
            log.exception("Automatic backup on close failed")
        log.info("App closed")
        event.accept()

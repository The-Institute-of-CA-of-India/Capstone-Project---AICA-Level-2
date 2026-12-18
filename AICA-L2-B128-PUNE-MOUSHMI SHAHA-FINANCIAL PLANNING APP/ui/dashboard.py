"""Dashboard: totals, recent clients and quick search."""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView,
                             QLabel, QLineEdit, QTableWidget, QTableWidgetItem)

from core.app_context import AppContext
from data.storage import CorruptDataError
from ui.base_page import BasePage, StatCard, action_button, section_title


class DashboardPage(BasePage):
    title = "Dashboard"
    subtitle = "Overview of your practice"

    search_requested = pyqtSignal(str)   # main window opens Clients with this text
    client_open_requested = pyqtSignal(str)  # client id

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        # Stat cards
        grid = QGridLayout()
        grid.setSpacing(12)
        self.card_total = StatCard("Total clients")
        self.card_month = StatCard("Added this month")
        self.card_deleted = StatCard("In 'Deleted' list")
        for col, card in enumerate((self.card_total, self.card_month, self.card_deleted)):
            grid.addWidget(card, 0, col)
        self.body_layout.addLayout(grid)

        # Quick search
        self.body_layout.addWidget(section_title("Quick search"))
        row = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Type name, mobile, PAN or client ID and press Enter")
        self.search_box.setToolTip("Search clients by name, mobile number, PAN or client ID")
        self.search_box.returnPressed.connect(self._search)
        btn = action_button("Search", "Find matching clients")
        btn.clicked.connect(self._search)
        row.addWidget(self.search_box, 1)
        row.addWidget(btn)
        self.body_layout.addLayout(row)

        # Recent clients
        self.body_layout.addWidget(section_title("Recent clients"))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Client ID", "Name", "Mobile", "City",
                                              "Last modified"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setToolTip("Double-click a client to open it")
        self.table.cellDoubleClicked.connect(self._open_row)
        self.body_layout.addWidget(self.table, 1)

        self.path_lbl = QLabel()
        self.path_lbl.setStyleSheet("color:#5B6B7F;")
        self.path_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.body_layout.addWidget(self.path_lbl)

        ctx.clients_changed.connect(self.refresh)
        ctx.data_dir_changed.connect(self.refresh)
        self.refresh()

    def on_shown(self) -> None:
        self.refresh()

    def handle_action(self, action: str) -> bool:
        if action == "search":
            self.search_box.setFocus()
            return True
        return False

    def refresh(self) -> None:
        from datetime import datetime
        try:
            clients = self.ctx.storage.load("clients").get("clients", [])
        except CorruptDataError:
            clients = []
        active = [c for c in clients if not c.get("deleted")]
        deleted = len(clients) - len(active)
        month = datetime.now().strftime("%Y-%m")
        added = sum(1 for c in active if str(c.get("created", "")).startswith(month))
        self.card_total.set_value(str(len(active)))
        self.card_month.set_value(str(added))
        self.card_deleted.set_value(str(deleted))

        recent = sorted(active, key=lambda c: c.get("modified", ""), reverse=True)[:10]
        self.table.setRowCount(len(recent))
        for r, c in enumerate(recent):
            p = c.get("personal", {})
            values = [c.get("id", ""), p.get("full_name", ""), p.get("mobile", ""),
                      p.get("city", ""), str(c.get("modified", ""))[:16].replace("T", " ")]
            for col, v in enumerate(values):
                self.table.setItem(r, col, QTableWidgetItem(v))
        self.path_lbl.setText(f"Data folder: {self.ctx.data_dir}")

    def _search(self) -> None:
        self.search_requested.emit(self.search_box.text().strip())

    def _open_row(self, row: int, _col: int) -> None:
        item = self.table.item(row, 0)
        if item:
            self.client_open_requested.emit(item.text())

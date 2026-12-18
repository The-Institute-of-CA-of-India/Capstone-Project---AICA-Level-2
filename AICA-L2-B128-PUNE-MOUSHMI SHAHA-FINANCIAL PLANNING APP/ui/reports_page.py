"""Reports screen: choose a client and sections, then Preview / Save PDF / Print.
Also lists the reports already saved for the client."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QGridLayout, QGroupBox,
                             QHBoxLayout, QHeaderView, QLabel, QMessageBox, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

import config
from core import risk_profile as rp
from data.clients import totals
from reports import pdf_report as pr
from ui.base_page import BasePage, action_button, secondary_button, section_title
from ui.client_picker import ClientPicker
from ui.dialogs import open_folder
from ui.report_preview import ReportPreviewDialog, open_pdf_externally, produce

log = logging.getLogger(__name__)


class ReportsPage(BasePage):
    title = "Reports"
    subtitle = "Client financial plan – preview, save as PDF and print (identical layout)"
    export_requested = pyqtSignal(str)       # "xlsx" or "csv" – handled by the Clients screen

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.client: dict[str, Any] | None = None

        self.picker = ClientPicker(ctx)
        self.picker.client_requested.connect(ctx.set_current_client)
        self.body_layout.addWidget(self.picker)

        cols = QHBoxLayout()
        cols.setSpacing(14)
        self.body_layout.addLayout(cols, 1)

        # ---------------------------------------------------------- left
        left = QVBoxLayout()
        cols.addLayout(left, 5)
        box = QGroupBox("Sections to include")
        grid = QGridLayout(box)
        self.checks: dict[str, QCheckBox] = {}
        for i, (key, label) in enumerate(pr.SECTIONS):
            cb = QCheckBox(label.replace("&", "&&"))
            cb.setChecked(True)
            cb.setToolTip(f"Include '{label}' in the report")
            self.checks[key] = cb
            grid.addWidget(cb, i // 2, i % 2)
        sel = QHBoxLayout()
        b_all = secondary_button("Select All", "Tick every section")
        b_all.clicked.connect(lambda: [c.setChecked(True) for c in self.checks.values()])
        b_none = secondary_button("Clear All", "Untick every section")
        b_none.clicked.connect(lambda: [c.setChecked(False) for c in self.checks.values()])
        sel.addWidget(b_all)
        sel.addWidget(b_none)
        sel.addStretch(1)
        grid.addLayout(sel, len(pr.SECTIONS) // 2 + 1, 0, 1, 2)
        note = QLabel("The cover page, header (logo, business details, ARN / EUIN) and footer "
                      "(page X of Y, date, Confidential) are always included.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#5B6B7F;font-size:9pt;")
        grid.addWidget(note, len(pr.SECTIONS) // 2 + 2, 0, 1, 2)
        left.addWidget(box)

        left.addWidget(section_title("Readiness check"))
        self.ready_lbl = QLabel()
        self.ready_lbl.setWordWrap(True)
        self.ready_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.ready_lbl.setStyleSheet("background:white;border:1px solid #D5DBE5;"
                                     "border-radius:6px;padding:8px;")
        left.addWidget(self.ready_lbl)

        btns = QHBoxLayout()
        self.btn_preview = action_button("Print Preview", "See the report before printing; "
                                         "print from there")
        self.btn_preview.clicked.connect(lambda: self.output("preview"))
        self.btn_pdf = secondary_button("Save PDF", "Save the report in the client's folder")
        self.btn_pdf.clicked.connect(lambda: self.output("export_pdf"))
        self.btn_print = secondary_button("Print…", "Save and print the report "
                                            "(printer set in Settings > Printer)")
        self.btn_print.clicked.connect(lambda: self.output("print"))
        for b in (self.btn_preview, self.btn_pdf, self.btn_print):
            btns.addWidget(b)
        btns.addStretch(1)
        left.addLayout(btns)
        left.addStretch(1)

        # ---------------------------------------------------------- right
        right = QVBoxLayout()
        cols.addLayout(right, 6)
        right.addWidget(section_title("Reports saved for this client"))
        self.files = QTableWidget(0, 3)
        self.files.setHorizontalHeaderLabels(["File", "Created", "Size"])
        hh = self.files.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.files.verticalHeader().setVisible(False)
        self.files.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.files.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.files.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.files.setToolTip("Double-click to preview a saved report")
        self.files.doubleClicked.connect(lambda *_: self.open_saved())
        right.addWidget(self.files, 1)
        fb = QHBoxLayout()
        b_open = secondary_button("Print Preview Selected",
                                  "Preview / print the selected saved report")
        b_open.clicked.connect(self.open_saved)
        b_ext = secondary_button("Open in PDF Viewer", "Open with your usual PDF program")
        b_ext.clicked.connect(self.open_external)
        b_dir = secondary_button("Open Folder", "Show this client's reports folder")
        b_dir.clicked.connect(self.open_client_folder)
        for b in (b_open, b_ext, b_dir):
            fb.addWidget(b)
        fb.addStretch(1)
        right.addLayout(fb)

        cl = QGroupBox("Client list")
        cll = QHBoxLayout(cl)
        cll.addWidget(QLabel("Export all active clients:"))
        bx = secondary_button("Excel", "Export the client list to Excel")
        bx.clicked.connect(lambda: self.export_requested.emit("xlsx"))
        bc = secondary_button("CSV", "Export the client list to CSV")
        bc.clicked.connect(lambda: self.export_requested.emit("csv"))
        b_all_dir = secondary_button("All Reports Folder", "Open the main reports folder")
        b_all_dir.clicked.connect(lambda: open_folder(self.ctx.storage.reports_dir))
        for b in (bx, bc):
            cll.addWidget(b)
        cll.addStretch(1)
        cll.addWidget(b_all_dir)
        right.addWidget(cl)

        ctx.current_client_changed.connect(self._load)
        ctx.clients_changed.connect(lambda: self._load(self.ctx.current_client_id))
        ctx.data_dir_changed.connect(lambda: self._load(""))
        self._load(ctx.current_client_id)

    # ------------------------------------------------------------------ state
    def _load(self, client_id: str) -> None:
        self.client = self.ctx.clients.get(client_id) if client_id else None
        has = self.client is not None
        for b in (self.btn_preview, self.btn_pdf, self.btn_print):
            b.setEnabled(has)
        self._readiness()
        self._list_files()

    def _readiness(self) -> None:
        c = self.client
        if c is None:
            self.ready_lbl.setText("Select a client above.")
            return
        ok, warn = f"color:{config.GREEN}", "color:#B7791F"
        items = []
        t = totals(c)
        items.append((bool(t["income"]), "Income and expenses entered",
                      "No income entered – the cash-flow section will be empty"))
        last = rp.latest(c)
        items.append((last is not None,
                      f"Risk profile: {last['final_category']}" if last else "",
                      "Risk profile not done – 'Moderate' will be assumed"))
        n = len(c.get("goals", []))
        items.append((n > 0, f"{n} goal{'s' if n != 1 else ''} recorded",
                      "No goals recorded"))
        reco = c.get("recommendation") or {}
        status = reco.get("status") if reco.get("rows") else ""
        items.append((status == "Accepted", "Recommendation accepted",
                      "Recommendation saved as DRAFT – the report will say so" if status
                      else "No recommendation saved – allocation and product sections will "
                           "be empty"))
        items.append((bool(c.get("protection")), "Life & health cover reviewed",
                      "Insurance needs not reviewed on the Goals screen – default figures "
                      "will be used"))
        html = []
        for good, yes, no in items:
            html.append(f"<div style='{ok if good else warn}'>"
                        f"{'✔' if good else '⚠'}&nbsp; {yes if good else no}</div>")
        self.ready_lbl.setText("".join(html))

    def _folder(self) -> Path | None:
        return pr.client_folder(self.ctx.storage, self.client) if self.client else None

    def _list_files(self) -> None:
        folder = self._folder()
        files = sorted(folder.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True) \
            if folder and folder.exists() else []
        self.files.setRowCount(len(files))
        for r, f in enumerate(files):
            st = f.stat()
            vals = [f.name, datetime.fromtimestamp(st.st_mtime).strftime("%d-%m-%Y %I:%M %p"),
                    f"{max(1, st.st_size // 1024)} KB"]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setData(Qt.ItemDataRole.UserRole, str(f))
                self.files.setItem(r, c, it)

    def _selected_file(self) -> Path | None:
        row = self.files.currentRow()
        if row < 0 and self.files.rowCount():
            row = 0
        if row < 0:
            QMessageBox.information(self, "Reports", "No saved report to open yet.")
            return None
        return Path(self.files.item(row, 0).data(Qt.ItemDataRole.UserRole))

    # ------------------------------------------------------------------ actions
    def sections(self) -> list[str]:
        return [k for k, cb in self.checks.items() if cb.isChecked()]

    def output(self, action: str) -> None:
        if self.client is None:
            QMessageBox.information(self, "Reports", "Please select a client first.")
            return
        client = self.ctx.clients.get(self.client["id"])   # freshest saved data
        if client is None:
            return
        sections = self.sections()
        storage = self.ctx.storage
        produce(self, action, lambda p: pr.build_client_report(storage, client, p, sections),
                pr.client_report_path(storage, client),
                f"{client['id']} – {client['personal'].get('full_name', '')}",
                storage=storage)
        self._list_files()

    def open_saved(self) -> None:
        f = self._selected_file()
        if f and f.exists():
            ReportPreviewDialog(f, parent=self, title=f.stem, storage=self.ctx.storage).exec()

    def open_external(self) -> None:
        f = self._selected_file()
        if f and f.exists():
            open_pdf_externally(f)

    def open_client_folder(self) -> None:
        folder = self._folder()
        open_folder(folder if folder else self.ctx.storage.reports_dir)

    # ------------------------------------------------------------------ BasePage
    def handle_action(self, action: str) -> bool:
        if action in ("print", "export_pdf", "preview"):
            self.output(action)
            return True
        if action == "search":
            self.picker.combo.setFocus()
            self.picker.combo.showPopup()
            return True
        return False

    def on_shown(self) -> None:
        self._load(self.ctx.current_client_id)


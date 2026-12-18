"""Settings screen.

Tabs: Business Details (incl. logo and disclaimer), Assumptions & Display, Allocation Rules,
Product Master, Printer, Password, Data & Backups, About.
"""
from __future__ import annotations

import logging
import shutil
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                             QLineEdit, QMessageBox, QPlainTextEdit, QScrollArea,
                             QTabWidget, QVBoxLayout, QWidget)

import config
from core.app_context import AppContext
from core.logging_setup import setup_logging
from data.storage import (Storage, is_writable, looks_like_data_dir,
                          normalise_data_dir)
from ui.base_page import BasePage, action_button, secondary_button, section_title
from ui.dialogs import open_folder, restore_with_dialog, show_about
from ui.settings_extra import AssumptionsTab, PasswordTab, PrinterTab
from ui.settings_products import AllocationRulesTab, ProductMasterTab

log = logging.getLogger(__name__)


class SettingsPage(BasePage):
    title = "Settings"
    subtitle = ("Business details, assumptions, allocation rules, product master, password, "
                "data location and backups")

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.tabs = QTabWidget()
        self.business_tab = BusinessTab(ctx)
        self.data_tab = DataTab(ctx)
        self.alloc_tab = AllocationRulesTab(ctx)
        self.product_tab = ProductMasterTab(ctx)
        self.assume_tab = AssumptionsTab(ctx)
        self.password_tab = PasswordTab(ctx)
        self.printer_tab = PrinterTab(ctx)
        self.tabs.addTab(self.business_tab, "Business Details")
        self.tabs.addTab(self.assume_tab, "Assumptions")
        self.tabs.addTab(self.alloc_tab, "Allocation Rules")
        self.tabs.addTab(self.product_tab, "Product Master")
        self.tabs.addTab(self.printer_tab, "Printer")
        self.tabs.addTab(self.password_tab, "Password")
        self.tabs.addTab(self.data_tab, "Data && Backups")
        self.tabs.addTab(AboutTab(ctx), "About")
        self.body_layout.addWidget(self.tabs)

    def handle_action(self, action: str) -> bool:
        if action == "save":
            tab = self.tabs.currentWidget()
            if tab is self.alloc_tab:
                self.alloc_tab.save()
            elif tab is self.product_tab:
                self.product_tab.save()
            elif tab is self.assume_tab:
                self.assume_tab.save()
            elif tab is self.printer_tab:
                self.printer_tab.save()
            else:
                self.business_tab.save()
            return True
        return False

    def has_unsaved_changes(self) -> bool:
        return (self.business_tab.dirty or self.alloc_tab.dirty or self.product_tab.dirty
                or self.assume_tab.dirty or self.printer_tab.dirty)

    def on_shown(self) -> None:
        self.data_tab.refresh()


# ======================================================================
class BusinessTab(QWidget):
    """Business name, address, contact, ARN/EUIN/RIA, logo and disclaimer."""

    FIELDS = [
        ("name", "Business name", "Shown on the report cover and every page header"),
        ("advisor_name", "Advisor name", "Printed on the signature line of reports"),
        ("phone", "Mobile / Phone", "Contact number shown in report headers"),
        ("email", "Email", "Contact email shown in report headers"),
        ("arn", "ARN No.", "AMFI Registration Number, e.g. ARN-12345"),
        ("euin", "EUIN", "Employee Unique Identification Number"),
        ("ria", "RIA Registration No.", "SEBI RIA number, if registered (optional)"),
    ]

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.dirty = False
        self._loading = True
        self.edits: dict[str, QLineEdit] = {}
        # Scroll area so the form never gets squashed on small screens
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        scroll.setWidget(inner)
        wrap = QVBoxLayout(self)
        wrap.setContentsMargins(0, 0, 0, 0)
        wrap.addWidget(scroll)
        outer = QHBoxLayout(inner)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(24)

        left = QVBoxLayout()
        left.addWidget(section_title("Business details"))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        for key, label, tip in self.FIELDS:
            e = QLineEdit()
            e.setToolTip(tip)
            e.textEdited.connect(self._mark_dirty)
            self.edits[key] = e
            form.addRow(label + ":", e)
            if key == "name":
                self.address = QPlainTextEdit()
                self.address.setToolTip("Full address shown in report headers")
                self.address.setFixedHeight(70)
                self.address.textChanged.connect(self._mark_dirty)
                form.addRow("Address:", self.address)
        left.addLayout(form)
        left.addWidget(section_title("Report disclaimer"))
        self.disclaimer = QPlainTextEdit()
        self.disclaimer.setToolTip("Printed at the end of every report")
        self.disclaimer.textChanged.connect(self._mark_dirty)
        self.disclaimer.setMinimumHeight(110)
        left.addWidget(self.disclaimer)
        save = action_button("Save Business Details", "Save these details (Ctrl+S)")
        save.clicked.connect(self.save)
        left.addWidget(save, 0, Qt.AlignmentFlag.AlignLeft)
        left.addStretch(1)
        outer.addLayout(left, 3)

        right = QVBoxLayout()
        right.addWidget(section_title("Logo"))
        self.logo_lbl = QLabel()
        self.logo_lbl.setObjectName("Card")
        self.logo_lbl.setFixedSize(280, 150)
        self.logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right.addWidget(self.logo_lbl)
        up = action_button("Upload Logo…", "Choose a PNG or JPG logo for reports and screens")
        up.clicked.connect(self._upload_logo)
        reset = secondary_button("Use Default Logo", "Go back to the built-in logo")
        reset.clicked.connect(self._reset_logo)
        right.addWidget(up)
        right.addWidget(reset)
        right.addStretch(1)
        outer.addLayout(right, 1)

        ctx.data_dir_changed.connect(self.load)
        self.load()

    def _mark_dirty(self, *_: object) -> None:
        if not self._loading:
            self.dirty = True

    def load(self) -> None:
        self._loading = True
        s = self.ctx.storage.load_settings()
        biz = s["business"]
        for key, e in self.edits.items():
            e.setText(str(biz.get(key, "")))
        self.address.setPlainText(biz.get("address", ""))
        self.disclaimer.setPlainText(s.get("disclaimer", ""))
        self._show_logo()
        self._loading = False
        self.dirty = False

    def save(self) -> None:
        name = self.edits["name"].text().strip()
        if not name:
            QMessageBox.warning(self, "Missing name", "Please enter the business name.")
            return
        email = self.edits["email"].text().strip()
        if email and ("@" not in email or "." not in email.split("@")[-1]):
            QMessageBox.warning(self, "Check email", "The email address does not look right.")
            return
        s = self.ctx.storage.load_settings()
        for key, e in self.edits.items():
            s["business"][key] = e.text().strip()
        s["business"]["address"] = self.address.toPlainText().strip()
        s["disclaimer"] = self.disclaimer.toPlainText().strip()
        self.ctx.storage.save_settings(s)
        self.dirty = False
        self.ctx.settings_changed.emit()
        QMessageBox.information(self, "Saved", "Business details saved.")

    def _show_logo(self) -> None:
        pix = QPixmap(str(self.ctx.storage.logo_path()))
        if pix.isNull():
            self.logo_lbl.setText("(no logo)")
        else:
            self.logo_lbl.setPixmap(pix.scaled(
                260, 130, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))

    def _upload_logo(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "Choose logo", "",
                                              "Images (*.png *.jpg *.jpeg)")
        if not file:
            return
        src = Path(file)
        if QPixmap(str(src)).isNull():
            QMessageBox.warning(self, "Logo", "That file is not a readable image.")
            return
        storage = self.ctx.storage
        storage.logo_dir.mkdir(parents=True, exist_ok=True)
        dest_name = "logo" + src.suffix.lower()
        shutil.copy2(src, storage.logo_dir / dest_name)
        s = storage.load_settings()
        s["logo_file"] = dest_name
        storage.save_settings(s)
        self._show_logo()
        self.ctx.settings_changed.emit()

    def _reset_logo(self) -> None:
        s = self.ctx.storage.load_settings()
        s["logo_file"] = ""
        self.ctx.storage.save_settings(s)
        self._show_logo()
        self.ctx.settings_changed.emit()


# ======================================================================
class DataTab(QWidget):
    """Database location, backup and restore."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        lay.addWidget(section_title("Database location"))
        lay.addWidget(QLabel("All client data, reports, backups and the logo are kept here:"))
        self.path_lbl = QLabel()
        self.path_lbl.setObjectName("PathBox")
        self.path_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path_lbl.setWordWrap(True)
        lay.addWidget(self.path_lbl)
        row = QHBoxLayout()
        b_open = secondary_button("Open Folder", "Open the data folder in Windows Explorer")
        b_open.clicked.connect(lambda: open_folder(self.ctx.data_dir))
        b_change = action_button("Change Database Location…",
                                 "Move your data to another folder (e.g. D: drive or a "
                                 "OneDrive/Google Drive folder), or open an existing database")
        b_change.clicked.connect(self.change_location)
        row.addWidget(b_open)
        row.addWidget(b_change)
        row.addStretch(1)
        lay.addLayout(row)

        lay.addSpacing(10)
        lay.addWidget(section_title("Backups"))
        self.backup_lbl = QLabel()
        self.backup_lbl.setWordWrap(True)
        lay.addWidget(self.backup_lbl)
        row2 = QHBoxLayout()
        b_now = action_button("Backup Now", "Make a backup copy of your data right now")
        b_now.clicked.connect(self.backup_now)
        b_restore = secondary_button("Restore from Backup…",
                                     "Replace current data with an earlier backup")
        b_restore.clicked.connect(self.restore)
        b_bfolder = secondary_button("Open Backups Folder",
                                     "See backup files (you can copy them to a pen drive)")
        b_bfolder.clicked.connect(lambda: open_folder(self.ctx.storage.backups_dir))
        b_log = secondary_button("Open Error Log", "Technical log of any problems")
        b_log.clicked.connect(self._open_log)
        for b in (b_now, b_restore, b_bfolder, b_log):
            row2.addWidget(b)
        row2.addStretch(1)
        lay.addLayout(row2)
        tip = QLabel("A backup is made automatically every time you close the app; the last "
                     "10 backups are kept. For extra safety, copy the backups folder to a pen "
                     "drive or cloud folder now and then.")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#5B6B7F;")
        lay.addWidget(tip)
        lay.addStretch(1)
        ctx.data_dir_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        st = self.ctx.storage
        self.path_lbl.setText(str(st.data_dir))
        backups = st.list_backups()
        if backups:
            last = datetime.fromtimestamp(backups[0].stat().st_mtime)
            self.backup_lbl.setText(
                f"{len(backups)} backup(s) saved. Latest: "
                f"<b>{last.strftime('%d-%m-%Y %I:%M %p')}</b>")
        else:
            self.backup_lbl.setText("No backups yet.")

    def backup_now(self) -> None:
        try:
            path = self.ctx.storage.create_backup("manual")
        except OSError as exc:
            QMessageBox.critical(self, "Backup failed", f"Could not create backup:\n{exc}")
            return
        self.refresh()
        QMessageBox.information(self, "Backup created", f"Backup saved:\n{path}")

    def restore(self) -> None:
        if restore_with_dialog(self.ctx.storage, self):
            self.ctx.switch_storage(self.ctx.storage)   # reload every screen
            self.refresh()

    def _open_log(self) -> None:
        f = self.ctx.storage.log_file
        if not f.exists():
            f.write_text("", encoding="utf-8")
        import os
        os.startfile(str(f))  # type: ignore[attr-defined]

    # ------------------------------------------------------------------
    def change_location(self) -> None:
        current = self.ctx.data_dir
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose folder for your database", str(current.parent))
        if not chosen:
            return
        target = normalise_data_dir(Path(chosen))

        if looks_like_data_dir(target):
            if target.resolve() == current.resolve():
                QMessageBox.information(self, "Same folder", "That is already your database.")
                return
            ans = QMessageBox.question(
                self, "Existing database found",
                f"This folder already contains a Shaha & Associates database:\n{target}\n\n"
                "Switch to that database?\n(Your current data stays where it is.)")
            if ans != QMessageBox.StandardButton.Yes:
                return
            if not is_writable(target):
                QMessageBox.critical(self, "Folder not writable",
                                     "The app cannot save files in that folder.")
                return
            self._switch_to(target)
            return

        # New location: put data in its own sub-folder unless already named for it
        if target.name.lower() != config.DATA_FOLDER_NAME.lower():
            target = target / config.DATA_FOLDER_NAME
        if target.resolve() == current.resolve():
            QMessageBox.information(self, "Same folder", "That is already your database.")
            return
        if not is_writable(target):
            QMessageBox.critical(self, "Folder not writable",
                                 f"The app cannot save files in:\n{target}\n\n"
                                 "Please choose another folder.")
            return

        box = QMessageBox(self)
        box.setWindowTitle("Change Database Location")
        box.setText(f"New location:\n{target}")
        box.setInformativeText(
            "• Copy My Data – copies all clients, reports, backups and logo to the new "
            "folder and uses it from now on. The old folder is left untouched as a "
            "safety copy.\n"
            "• Start Empty – uses a new, empty database there.")
        copy_btn = box.addButton("Copy My Data", QMessageBox.ButtonRole.AcceptRole)
        empty_btn = box.addButton("Start Empty", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        try:
            if clicked is copy_btn:
                self.ctx.storage.create_backup("before-move")
                self.ctx.storage.copy_all_to(target)
            elif clicked is not empty_btn:
                return
        except OSError as exc:
            QMessageBox.critical(self, "Copy failed", f"Could not copy data:\n{exc}")
            return
        self._switch_to(target)

    def _switch_to(self, target: Path) -> None:
        new_storage = Storage(target)
        try:
            new_storage.ensure_structure()
        except OSError as exc:
            QMessageBox.critical(self, "Error", f"Could not set up the folder:\n{exc}")
            return
        old = self.ctx.data_dir
        config.set_data_dir(target)
        setup_logging(new_storage.log_file)
        log.info("Database location changed from %s to %s", old, target)
        self.ctx.switch_storage(new_storage)
        self.refresh()
        QMessageBox.information(self, "Location changed",
                                f"Your database is now in:\n{target}")


# ======================================================================
class AboutTab(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.addWidget(section_title(f"{config.APP_NAME} – Version {config.APP_VERSION}"))
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        self.lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.lbl)
        btn = secondary_button("Show About Window")
        btn.clicked.connect(lambda: show_about(self.ctx.storage, self))
        lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addStretch(1)
        ctx.data_dir_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        st = self.ctx.storage
        self.lbl.setText(
            f"<b>Database folder:</b> {st.data_dir}<br>"
            f"<b>Database files:</b> {st.db_dir}<br>"
            f"<b>PDF reports:</b> {st.reports_dir}<br>"
            f"<b>Backups:</b> {st.backups_dir}<br>"
            f"<b>Error log:</b> {st.log_file}<br>"
            f"<b>Location setting stored in:</b> {config.app_config_file()}")

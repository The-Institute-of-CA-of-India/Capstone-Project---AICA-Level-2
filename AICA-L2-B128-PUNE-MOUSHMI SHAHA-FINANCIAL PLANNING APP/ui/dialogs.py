"""Small dialogs shared across the app: backups, damaged files, first run, About."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
                             QListWidget, QListWidgetItem, QMessageBox, QVBoxLayout,
                             QWidget)

import config
from data.storage import Storage
from ui.base_page import action_button, secondary_button


def open_folder(path: Path) -> None:
    """Open a folder in Windows Explorer."""
    path.mkdir(parents=True, exist_ok=True)
    os.startfile(str(path))  # type: ignore[attr-defined]  (Windows only)


def _backup_label(p: Path) -> str:
    when = datetime.fromtimestamp(p.stat().st_mtime).strftime("%d-%m-%Y  %I:%M:%S %p")
    kind = "Manual" if "_manual" in p.stem else ("Before restore" if "before-restore" in p.stem
                                                  else "Automatic")
    size_kb = max(1, p.stat().st_size // 1024)
    return f"{when}     ({kind}, {size_kb} KB)"


class BackupChooserDialog(QDialog):
    """Lets the user pick one of the saved backups."""

    def __init__(self, storage: Storage, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Restore from Backup")
        self.setMinimumWidth(520)
        self.selected: Path | None = None
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Choose the backup to restore (newest first):"))
        self.list = QListWidget()
        for p in storage.list_backups():
            item = QListWidgetItem(_backup_label(p))
            item.setData(Qt.ItemDataRole.UserRole, str(p))
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _: self.accept())
        lay.addWidget(self.list)
        note = QLabel("Your current data will be backed up first, so this can be undone.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#5B6B7F;")
        lay.addWidget(note)
        buttons = QDialogButtonBox()
        ok = action_button("Restore")
        cancel = secondary_button("Cancel")
        buttons.addButton(ok, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(cancel, QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def accept(self) -> None:
        item = self.list.currentItem()
        if item is None:
            QMessageBox.information(self, "Restore", "There are no backups to restore yet.")
            return
        self.selected = Path(item.data(Qt.ItemDataRole.UserRole))
        super().accept()


def restore_with_dialog(storage: Storage, parent: QWidget | None) -> bool:
    """Ask which backup to restore and restore it. Returns True on success."""
    if not storage.list_backups():
        QMessageBox.information(parent, "Restore from Backup",
                                "No backups found in:\n" + str(storage.backups_dir))
        return False
    dlg = BackupChooserDialog(storage, parent)
    if dlg.exec() != QDialog.DialogCode.Accepted or dlg.selected is None:
        return False
    confirm = QMessageBox.question(
        parent, "Confirm Restore",
        f"Replace your current data with this backup?\n\n{_backup_label(dlg.selected)}")
    if confirm != QMessageBox.StandardButton.Yes:
        return False
    try:
        storage.restore_backup(dlg.selected)
    except Exception as exc:  # damaged zip etc.
        QMessageBox.critical(parent, "Restore failed",
                             f"This backup could not be restored:\n{exc}")
        return False
    QMessageBox.information(parent, "Restore complete", "Data restored successfully.")
    return True


def handle_corrupt_files(storage: Storage, parent: QWidget | None = None) -> bool:
    """Check database files at start-up. Returns False if the user chose to exit."""
    while True:
        bad = storage.find_corrupt_files()
        if not bad:
            return True
        name = bad[0]
        path = storage.file_path(name)
        box = QMessageBox(parent)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Data file damaged")
        box.setText(f"The file <b>{path.name}</b> could not be read. It may be damaged.")
        box.setInformativeText(
            f"Location: {path}\n\n"
            "• Restore from Backup – recommended.\n"
            "• Start Fresh – the damaged file is kept aside (renamed) and a new empty one "
            "is created.\n"
            "• Exit – close the app without changing anything.")
        restore = box.addButton("Restore from Backup", QMessageBox.ButtonRole.AcceptRole)
        fresh = box.addButton("Start Fresh", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Exit", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is restore:
            restore_with_dialog(storage, parent)   # loop re-checks afterwards
        elif clicked is fresh:
            kept = storage.reset_file(name)
            QMessageBox.information(parent, "Started fresh",
                                    f"The damaged file was kept as:\n{kept}")
        else:
            return False


class InfoDialog(QDialog):
    """Logo + text + data-folder path with an Open Folder button."""

    def __init__(self, storage: Storage, title: str, heading: str, text: str,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        logo = QLabel()
        pix = QPixmap(str(storage.logo_path()))
        if not pix.isNull():
            logo.setPixmap(pix.scaledToHeight(80, Qt.TransformationMode.SmoothTransformation))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(logo)
        h = QLabel(heading)
        h.setStyleSheet(f"font-size:14pt;font-weight:bold;color:{config.NAVY};")
        h.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(h)
        body = QLabel(text)
        body.setWordWrap(True)
        body.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(body)
        lay.addWidget(QLabel("<b>Your data (database) is saved in:</b>"))
        path = QLabel(str(storage.data_dir))
        path.setObjectName("PathBox")
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        path.setWordWrap(True)
        lay.addWidget(path)
        row = QHBoxLayout()
        open_btn = secondary_button("Open Folder", "Open this folder in Windows Explorer")
        open_btn.clicked.connect(lambda: open_folder(storage.data_dir))
        ok = action_button("OK")
        ok.clicked.connect(self.accept)
        row.addWidget(open_btn)
        row.addStretch(1)
        row.addWidget(ok)
        lay.addLayout(row)


def show_self_tests(parent: QWidget | None = None) -> bool:
    """Run the calculation self-tests and show a pass/fail table. Returns all-passed."""
    from PyQt6.QtGui import QColor
    from PyQt6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

    from core.self_test import run_all
    results = run_all()
    passed = sum(r.passed for r in results)
    dlg = QDialog(parent)
    dlg.setWindowTitle("Calculation Self-Tests")
    dlg.resize(860, 560)
    lay = QVBoxLayout(dlg)
    ok_all = passed == len(results)
    head = QLabel(f"{'✔ All tests passed' if ok_all else '✖ Some tests FAILED'}  "
                  f"({passed} of {len(results)})")
    bg, fg = ("#DFF3E3", config.GREEN) if ok_all else ("#FDECEA", config.RED)
    head.setStyleSheet(f"background:{bg};color:{fg};padding:8px;font-weight:bold;"
                       "font-size:12pt;border-radius:5px;")
    lay.addWidget(head)
    table = QTableWidget(len(results), 4)
    table.setHorizontalHeaderLabels(["Test", "Expected", "Calculated", "Result"])
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    for c in (1, 2, 3):
        table.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
    for r, t in enumerate(results):
        for c, text in enumerate([t.name, t.expected, t.actual,
                                  "PASS" if t.passed else "FAIL"]):
            item = QTableWidgetItem(text)
            if c == 3:
                item.setForeground(QColor(config.GREEN if t.passed else config.RED))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            table.setItem(r, c, item)
    lay.addWidget(table)
    ok = action_button("Close")
    ok.clicked.connect(dlg.accept)
    lay.addWidget(ok, 0, Qt.AlignmentFlag.AlignRight)
    dlg.exec()
    return ok_all


def show_first_run(storage: Storage, parent: QWidget | None = None) -> None:
    InfoDialog(
        storage, "Welcome", f"Welcome to {config.APP_NAME}",
        "Your database has been created. All client data, reports and backups are "
        "stored in the folder below – <b>not</b> inside the program – so they are safe "
        "when the program is updated.<br><br>"
        "You can change this location any time in <b>Settings &gt; Data &amp; Backups</b>.",
        parent).exec()


def show_about(storage: Storage, parent: QWidget | None = None) -> None:
    try:
        biz = storage.load_settings()["business"]
    except Exception:
        biz = config.DEFAULT_SETTINGS["business"]
    lines = [biz.get("address", "")]
    lines.append(" &nbsp;|&nbsp; ".join(
        f"{label}: {biz[key]}" for key, label in (("phone", "Mobile"), ("email", "Email"))
        if biz.get(key)))
    lines.append(" &nbsp;|&nbsp; ".join(x for x in (
        biz.get("arn", ""), f"EUIN: {biz['euin']}" if biz.get("euin") else "") if x))
    details = "".join(f"{x}<br>" for x in lines if x)
    InfoDialog(
        storage, "About", f"{config.APP_NAME}  –  Version {config.APP_VERSION}",
        f"Financial planning &amp; investment advisory software for "
        f"<b>{biz.get('name', '').replace('&', '&amp;')}</b><br>{details}<br>"
        f"Error log: {storage.log_file}",
        parent).exec()

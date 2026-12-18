"""
Shaha & Associates Financial Consultants – Financial Planning & Investment Advisory desktop app.

Start-up sequence:
  1. Find the data folder (from %APPDATA% config, else Documents\\Shaha & Associates Financial Consultants)
  2. Create folders / JSON files if missing, start the error log
  3. Check database files are readable (offer restore if damaged)
  4. Ask for the login password, if one is set in Settings
  5. Show the main window (and a welcome message on first run)
"""
from __future__ import annotations

import ctypes
import logging
import sys
import traceback
from pathlib import Path
from types import TracebackType

from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

import config
from core.app_context import AppContext
from core.logging_setup import setup_logging
from data.storage import Storage, is_writable, normalise_data_dir
from ui.dialogs import handle_corrupt_files, show_first_run
from ui.main_window import MainWindow
from ui.settings_extra import ask_login
from ui.theme import FONT_FAMILY, FONT_SIZE, STYLE_SHEET

log = logging.getLogger("app")


def install_exception_hook() -> None:
    """Log any unexpected error and show a friendly message instead of crashing."""

    def hook(exc_type: type[BaseException], exc: BaseException,
             tb: TracebackType | None) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        details = "".join(traceback.format_exception(exc_type, exc, tb))
        logging.getLogger("app.crash").error("Unhandled error:\n%s", details)
        try:
            QMessageBox.critical(
                None, "Something went wrong",
                "An unexpected problem occurred. Your saved data is safe.\n\n"
                f"Problem: {exc}\n\n"
                "Details have been written to error_log.txt in your data folder.")
        except Exception:
            pass

    sys.excepthook = hook


def choose_data_dir() -> Path | None:
    """Return a usable data folder, asking the user if the saved one is unavailable."""
    data_dir = config.get_data_dir()
    while True:
        if is_writable(data_dir):
            return data_dir
        box = QMessageBox()
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Database folder not available")
        box.setText(f"The database folder cannot be opened or written to:\n{data_dir}")
        box.setInformativeText("If it is on a pen drive or network drive, connect it and "
                               "click Retry. Otherwise choose another folder.")
        retry = box.addButton("Retry", QMessageBox.ButtonRole.AcceptRole)
        pick = box.addButton("Choose Folder…", QMessageBox.ButtonRole.ActionRole)
        default = box.addButton("Use Default (Documents)", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Exit", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is retry:
            continue
        if clicked is pick:
            folder = QFileDialog.getExistingDirectory(None, "Choose database folder")
            if folder:
                data_dir = normalise_data_dir(Path(folder))
                if is_writable(data_dir):
                    config.set_data_dir(data_dir)
            continue
        if clicked is default:
            data_dir = config.default_data_dir()
            if is_writable(data_dir):
                config.set_data_dir(data_dir)
            continue
        return None


def main() -> int:
    # Show our own icon in the Windows taskbar (not the Python icon)
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "ShahaAssociatesFinancialConsultants.App")
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setWindowIcon(QIcon(str(config.resource_path("assets/app.ico"))))
    app.setFont(QFont(FONT_FAMILY, FONT_SIZE))
    app.setStyleSheet(STYLE_SHEET)
    install_exception_hook()

    data_dir = choose_data_dir()
    if data_dir is None:
        return 0
    storage = Storage(data_dir)
    storage.ensure_structure()
    setup_logging(storage.log_file)
    log.info("App started (version %s). Data folder: %s", config.APP_VERSION, data_dir)
    if not config.app_config_file().exists():
        config.set_data_dir(data_dir)   # first run: remember the location in %APPDATA%
    elif not config.read_app_config().get("data_dir"):
        # The settings file exists but cannot be read: do not overwrite it silently
        log.warning("Could not read %s - using %s", config.app_config_file(), data_dir)

    if not handle_corrupt_files(storage):
        return 0
    if not ask_login(storage):
        log.info("Login cancelled")
        return 0

    ctx = AppContext(storage)
    window = MainWindow(ctx)
    window.showMaximized()

    settings = storage.load_settings()
    if not settings.get("first_run_done"):
        show_first_run(storage, window)
        settings["first_run_done"] = True
        storage.save_settings(settings)

    return app.exec()


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--self-check":
        # Technical end-to-end check in a separate test folder (see core/self_check.py)
        from core.self_check import run as run_self_check
        sys.exit(run_self_check(Path(sys.argv[2])))
    sys.exit(main())

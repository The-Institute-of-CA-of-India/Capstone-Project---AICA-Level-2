"""Application entry point.

Usage:  KYC_Manager.exe                     normal start
        KYC_Manager.exe kycmanager://activate?token=…   (opened by the email link)
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from . import APP_NAME, URL_SCHEME
from .core import ocr
from .core.config import LocalConfig
from .services import backup
from .services.clients import ClientService
from .services.context import AppContext
from .services.users import UserService
from .ui.auth import LoginDialog, SmtpDialog, StorageDialog
from .ui.common import STYLE, error, warn
from .ui.main_window import ActivityFilter, MainWindow

SERVER_NAME = "KYCDocumentManager-single-instance"


def register_url_scheme() -> None:
    """Register kycmanager:// for the current Windows user (no admin rights needed)."""
    if not sys.platform.startswith("win"):
        return
    try:
        import winreg

        exe = sys.executable if getattr(sys, "frozen", False) else f'"{sys.executable}" -m kyc_manager'
        command = f'"{sys.executable}" "%1"' if getattr(sys, "frozen", False) else f'{exe} "%1"'
        base = rf"Software\Classes\{URL_SCHEME}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f"URL:{APP_NAME}")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, command)
    except Exception:
        pass


def url_from_args(argv: list[str]) -> str | None:
    for a in argv[1:]:
        if a.lower().startswith(f"{URL_SCHEME}://"):
            return a
    return None


def forward_to_running_instance(url: str | None) -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if not sock.waitForConnected(400):
        return False
    sock.write((url or "show").encode("utf-8"))
    sock.waitForBytesWritten(1000)
    sock.disconnectFromServer()
    return True


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(STYLE)
    icon = Path(__file__).parent / "assets" / "icon.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    url = url_from_args(sys.argv)
    if forward_to_running_instance(url):
        return 0  # the open app handles the link

    pending = {"url": url}
    current_login: dict = {}
    server = QLocalServer()
    QLocalServer.removeServer(SERVER_NAME)
    server.listen(SERVER_NAME)

    def on_connection():
        s = server.nextPendingConnection()
        if s and s.waitForReadyRead(1000):
            msg = bytes(s.readAll()).decode("utf-8", "ignore")
            if msg.startswith(URL_SCHEME):
                dlg = current_login.get("dlg")
                if dlg is not None and dlg.isVisible():
                    dlg.handle_url(msg)
                    dlg.raise_()
                    dlg.activateWindow()
                else:
                    pending["url"] = msg
                    warn(None, "Sign out first, then click the email link again to use it.")

    server.newConnection.connect(on_connection)
    register_url_scheme()

    config = LocalConfig.load()
    ocr.configure(config.tesseract_path)
    while not config.storage_root or not Path(config.storage_root).is_dir():
        if not StorageDialog(config).exec():
            return 0
    try:
        ctx = AppContext(config.storage_root, config)
    except Exception as exc:
        error(None, exc, "Cannot open the storage folder")
        return 1

    users = UserService(ctx)
    if users.count() == 0:
        if not SmtpDialog(ctx).exec():
            return 0
    activity = ActivityFilter()
    app.installEventFilter(activity)

    while True:
        dlg = LoginDialog(ctx, users, pending.pop("url", None))
        current_login["dlg"] = dlg
        if not dlg.exec():
            return 0
        current_login.pop("dlg", None)
        try:
            backup.run_backup(ctx)
            ClientService(ctx).purge_recycle_bin()
        except Exception:
            ctx.log.exception("daily maintenance failed")
        win = MainWindow(ctx, users, activity)
        win.show()
        app.exec()
        if not win.signed_out:
            users.logout()
            return 0


if __name__ == "__main__":
    sys.exit(main())

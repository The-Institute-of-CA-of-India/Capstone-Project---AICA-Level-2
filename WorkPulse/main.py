"""WorkPulse entry point.

    python main.py                 launch the desktop app
    python main.py --minimized     launch to the tray (used by Windows autostart)
    python main.py --init-db       create folders + database, then exit (used by setup script)
    python main.py --version
    python main.py --diagnose      check the installation and write logs/diagnose.txt
"""
from __future__ import annotations

import argparse
import sys


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="WorkPulse – System Activity & Productivity Intelligence")
    ap.add_argument("--minimized", action="store_true", help="start hidden in the system tray")
    ap.add_argument("--init-db", action="store_true", help="initialise folders and database, then exit")
    ap.add_argument("--version", action="store_true")
    ap.add_argument("--relogin", action="store_true", help="internal: restarted to switch user")
    ap.add_argument("--job", choices=["excel", "maintenance"], help="internal: run one heavy background job and exit")
    ap.add_argument("--user", default="", help="internal: user name for --job")
    ap.add_argument("--diagnose", action="store_true", help="check installation and tracking, write logs/diagnose.txt")
    return ap.parse_args(argv)


def init_only() -> int:
    from workpulse.auth import AuthStore
    from workpulse.config import Paths
    from workpulse.logger import setup_logging

    paths = Paths().ensure()
    setup_logging(paths.logs_dir)
    paths.users_db_dir.mkdir(parents=True, exist_ok=True)
    paths.photos_dir.mkdir(parents=True, exist_ok=True)
    paths.excel_log_dir.mkdir(parents=True, exist_ok=True)
    auth = AuthStore(paths.auth_db_path)
    n = len(auth.list_users())
    auth.close()
    print(f"[OK] Data folder : {paths.root}")
    print(f"[OK] Accounts    : {paths.auth_db_path} ({n} user(s){'' if n else ' - you will create the admin at first start'})")
    return 0


def _ensure_dependencies() -> None:
    """If main.py was started with a Python that lacks the libraries (e.g. double-clicked,
    so Windows used the system py.exe), relaunch it with the project's .venv automatically."""
    if getattr(sys, "frozen", False):
        return
    try:
        import PySide6  # noqa: F401
        return
    except ImportError:
        pass
    import os
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parent
    scripts = root / ".venv" / ("Scripts" if sys.platform == "win32" else "bin")
    candidates = [scripts / "pythonw.exe", scripts / "python.exe", scripts / "python"]
    venv_py = next((c for c in candidates if c.exists()), None)
    if venv_py and Path(sys.executable).resolve() != venv_py.resolve() and not os.environ.get("WORKPULSE_RELAUNCHED"):
        env = dict(os.environ, WORKPULSE_RELAUNCHED="1")
        subprocess.Popen([str(venv_py), str(root / "main.py"), *sys.argv[1:]], cwd=str(root), env=env)
        sys.exit(0)
    raise ModuleNotFoundError(
        "The required libraries are not installed for this Python.\n\n"
        "Fix: double-click Install_Libraries.bat (choose option 1), or WorkPulse_Setup.bat, "
        "then start WorkPulse with Start_WorkPulse.bat.")


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.job:  # heavy job in its own process: no window, no single-instance check
        from workpulse.jobs import child_main
        return child_main(args.job, args.user)
    if not (args.version or args.init_db):
        _ensure_dependencies()
    from workpulse.config import APP_ID, APP_NAME, APP_VERSION, IS_WINDOWS

    if args.version:
        print(f"{APP_NAME} {APP_VERSION}")
        return 0
    if args.init_db:
        return init_only()
    if args.diagnose:
        from workpulse.diagnose import run
        return run()

    if IS_WINDOWS:
        try:  # own taskbar icon/grouping + crisp rendering on high-DPI screens
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass

    from PySide6.QtCore import Qt
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication, QDialog

    from workpulse.app_context import AppContext
    from workpulse.config import Paths
    from workpulse.logger import get_logger, setup_logging

    paths = Paths().ensure()
    setup_logging(paths.logs_dir)
    log = get_logger("main")

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv if argv is None else [sys.argv[0], *argv])
    app.setStyle("Fusion")  # consistent look; QSS applies fully
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setQuitOnLastWindowClosed(False)

    # single instance: if already running, ask it to show itself and exit
    key = f"{APP_NAME}-single-instance"
    if args.relogin:  # wait for the previous instance (switching user) to finish closing
        import time as _t
        for _ in range(40):
            probe = QLocalSocket()
            probe.connectToServer(key)
            if not probe.waitForConnected(150):
                break
            probe.abort()
            _t.sleep(0.25)
    sock = QLocalSocket()
    sock.connectToServer(key)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        log.info("Another instance is running; asked it to show.")
        return 0
    QLocalServer.removeServer(key)
    server = QLocalServer()
    server.listen(key)

    from workpulse.auth import AuthStore
    from workpulse.ui import theme
    from workpulse.ui.auth_dialogs import FirstRunDialog, LoginDialog, photo_needed_at_login, run_checkin
    from workpulse.ui.main_window import ConsentDialog, MainWindow

    # theme first so the sign-in screens are styled (last theme used on this PC)
    auth = AuthStore(paths.auth_db_path)
    t = theme.set_theme(auth.get_meta("theme", "neon"))
    app.setStyleSheet(theme.build_qss(t))

    # authentication
    user = None
    if not auth.has_users():
        from workpulse.system_info import person_details
        det = person_details()
        dlg = FirstRunDialog(auth, det.get("username", ""), det.get("full_name", ""))
        if dlg.exec() != QDialog.Accepted or not dlg.user:
            return 0
        user = dlg.user
        auth.set_meta("last_user", user["username"])
    else:
        auto = auth.get_meta("auto_login_user")
        cand = auth.get_user(auto) if auto and not args.relogin else None
        if cand and cand["active"]:
            user = cand
            auth.log_event(user["username"], "login", "automatic sign-in")
        else:
            dlg = LoginDialog(auth)
            if dlg.exec() != QDialog.Accepted or not dlg.user:
                return 0
            user = dlg.user
    if photo_needed_at_login(auth, user):
        run_checkin(auth, user, paths.photos_dir, "sign-in")
    log.info("Signed in as %s (%s)", user["username"], user["role"])

    try:
        ctx = AppContext(paths, user=user, auth=auth)
    except Exception as exc:
        log.exception("startup failed")
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.critical(None, APP_NAME, f"WorkPulse could not start:\n\n{exc}\n\nSee logs in {paths.logs_dir}")
        return 1

    t = theme.set_theme(ctx.settings.get("theme"))
    app.setStyleSheet(theme.build_qss(t))
    auth.set_meta("theme", t.get("key", "neon"))

    consent = ctx.settings.get("consent")
    if not consent.get("accepted"):
        dlg = ConsentDialog()
        if dlg.exec() != QDialog.Accepted:
            log.info("Consent declined; exiting without monitoring.")
            ctx.db.audit("consent_declined", "")
            ctx.db.close()
            return 0
        import time
        ctx.settings.set("consent", {"accepted": True, "ts": time.time(), "version": 1})
        ctx.settings.set("monitoring_enabled", True)
        ctx.db.audit("consent_given", "")

    ctx.start_services()
    win = MainWindow(ctx)

    def _on_new_connection():
        conn = server.nextPendingConnection()
        if conn:
            conn.waitForReadyRead(200)
            win.show_main()

    server.newConnection.connect(_on_new_connection)
    app.aboutToQuit.connect(ctx.shutdown)
    app.aboutToQuit.connect(server.close)
    app.aboutToQuit.connect(auth.close)

    if args.minimized or ctx.settings.get("start_minimized"):
        win.hide()
        win.tray.showMessage("WorkPulse is running", "Monitoring is active. Click the tray icon to open.",
                             win.windowIcon(), 4000)
    else:
        win.show()
    log.info("%s %s ready", APP_NAME, APP_VERSION)
    return app.exec()


def _fatal(exc: BaseException) -> None:
    """Last-resort error report: log file + message box (pythonw / the EXE have no console)."""
    import traceback
    text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    log_path = "workpulse_crash.log"
    try:
        from workpulse.config import Paths
        p = Paths().ensure()
        log_path = str(p.logs_dir / "crash.log")
    except Exception:
        pass
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("\n" + "=" * 70 + "\n" + text)
    except Exception:
        pass
    try:
        print(text, file=sys.stderr)
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            import ctypes
            msg = (f"WorkPulse could not start.\n\n{type(exc).__name__}: {exc}\n\n"
                   f"Details were saved to:\n{log_path}\n\n"
                   "Tip: start WorkPulse with Start_WorkPulse.bat, or run WorkPulse_Setup.bat "
                   "and choose 'Diagnose' for a full check.")
            ctypes.windll.user32.MessageBoxW(None, msg, "WorkPulse - startup error", 0x10)
        except Exception:
            pass


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as _exc:  # noqa: BLE001
        _fatal(_exc)
        sys.exit(1)

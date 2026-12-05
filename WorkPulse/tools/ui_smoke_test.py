"""Offscreen UI smoke test: builds the window on a sample database, visits every page,
fires a reminder and saves screenshots. Usage: python tools/ui_smoke_test.py <out_dir> [theme]"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "screens")
    theme_key = sys.argv[2] if len(sys.argv) > 2 else "neon"
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    os.environ["WORKPULSE_HOME"] = str(tmp)
    from tools.generate_sample_reports import build
    from workpulse.auth import AuthStore
    from workpulse.config import Paths
    paths = Paths().ensure()
    auth = AuthStore(paths.auth_db_path)
    auth.create_user("sample.admin", "secret12", "Sample Admin", "admin")
    auth.create_user("priya", "secret12", "Priya Sharma", "user", require_photo=True)
    user = auth.verify("sample.admin", "secret12")
    auth.verify("priya", "secret12")
    paths.bind_user("sample.admin")
    db, st = build(paths.db_path, days=12)
    st.set("consent", {"accepted": True, "ts": time.time(), "version": 1})
    st.set("theme", theme_key)
    db.close()

    from PySide6.QtWidgets import QApplication
    from tests.fakes import FakeProvider
    from workpulse.app_context import AppContext
    from workpulse.logger import setup_logging
    from workpulse.ui import theme
    from workpulse.ui.main_window import MainWindow

    setup_logging(paths.logs_dir)
    app = QApplication([])
    app.setStyle("Fusion")
    prov = FakeProvider()
    prov.focus("excel.exe", "Q4 Budget.xlsx - Excel", pid=4242)
    ctx = AppContext(paths, provider=prov, user=user, auth=auth)
    ctx.projects.add_rule("Q4 Budget", "budget", "Finance team", "title", "#22D3EE")
    ctx.projects.add_rule("Board report", "board", "Leadership", "title", "#F472B6")
    app.setStyleSheet(theme.build_qss(theme.set_theme(theme_key)))
    ctx.start_services()
    win = MainWindow(ctx)
    win.resize(1440, 960)
    win.show()

    def pump(sec):
        end = time.time() + sec
        while time.time() < end:
            app.processEvents()
            time.sleep(0.02)

    pump(2.5)
    assert sum(p is not None for p in win.pages) == 1, "only the first page should be built at start"
    for i in range(len(win.pages)):
        win.go(i)
        page = win.pages[i]
        pump(1.6)
        page.body.adjustSize()
        full = page.body.grab()
        full.save(str(out / f"{i:02d}_{page.title.replace(' ', '_').replace('&', 'and')}.png"))
        print("ok", page.title, full.width(), full.height())
    win.show_reminder({"type": "app_reminder", "app": "Microsoft Excel", "exe": "excel.exe", "elapsed": 300, "ts": 0},
                      test=True)
    pump(1.2)
    for p in win._popups:
        p.grab().save(str(out / f"popup_{type(p).__name__}.png"))
    from workpulse.ui.auth_dialogs import CameraCheckin, LoginDialog
    from workpulse.ui.popups import IdleReasonPopup
    pop = IdleReasonPopup(1, 1260)
    pop.show()
    pump(0.6)
    pop.grab().save(str(out / "popup_IdleReason.png"))
    dlg = LoginDialog(auth)
    dlg.show()
    pump(0.6)
    dlg.grab().save(str(out / "dialog_Login.png"))
    dlg.close()
    cam = CameraCheckin(auth, "priya", paths.photos_dir, "sign-in", True)
    cam.show()
    pump(0.8)
    cam.grab().save(str(out / "dialog_CameraCheckin.png"))
    cam.close()
    xl = ctx.write_excel_log()
    print("excel log:", xl.name)
    win.quit_app()
    ctx.shutdown()
    print("logs:", (paths.logs_dir / "workpulse.log").read_text()[-1500:].count("ERROR"), "errors")
    print((paths.logs_dir / "workpulse.log").read_text()[-3000:])


if __name__ == "__main__":
    main()

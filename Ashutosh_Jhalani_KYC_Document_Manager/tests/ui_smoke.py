"""Opens every screen off-screen, drives the main flows and saves screenshots.

Run:  QT_QPA_PLATFORM=offscreen python tests/ui_smoke.py <out_dir>
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QThreadPool, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kyc_manager.services.clients import ClientService, DocInput  # noqa: E402
from kyc_manager.services.context import AppContext  # noqa: E402
from kyc_manager.services.users import UserService  # noqa: E402
from kyc_manager.ui import clients_ui, common  # noqa: E402
from kyc_manager.ui.auth import LoginDialog  # noqa: E402
from kyc_manager.ui.common import STYLE  # noqa: E402
from kyc_manager.ui.main_window import ActivityFilter, MainWindow  # noqa: E402
from tests.make_samples import make  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else "shots")
out.mkdir(parents=True, exist_ok=True)
tmp = Path(tempfile.mkdtemp())
os.environ["KYC_CONFIG_FILE"] = str(tmp / "config.json")
root = tmp / "KYC"
root.mkdir()
samples = make(tmp / "samples")

# never block on message boxes
messages = []
for name in ("info", "warn", "error"):
    setattr(common, name, lambda parent, text, *a, _n=name: messages.append((_n, str(text))))
    setattr(clients_ui, name, getattr(common, name))
common.confirm = lambda *a, **k: True
clients_ui.confirm = common.confirm
QMessageBox.exec = lambda self: 0
for _m in ("information", "warning", "critical"):
    setattr(QMessageBox, _m, staticmethod(lambda parent, title, text, *a, _n=_m: messages.append((_n, text)) or 0))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

app = QApplication([])
app.setStyleSheet(STYLE)
ctx = AppContext(root)
users = UserService(ctx, send=lambda *a: None)


def wait():
    QThreadPool.globalInstance().waitForDone(60000)
    for _ in range(20):
        app.processEvents()


def shot(widget, name):
    widget.show()
    wait()
    widget.grab().save(str(out / f"{name}.png"))
    print("saved", name)


login = LoginDialog(ctx, users)
shot(login, "01_signup_first_admin")
login.su_name.setText("Admin")
login.su_email.setText("admin@firm.in")
login.su_pass.edit.setText("Strong@123")
login.su_pass2.setText("Strong@123")
login.do_signup()
login.v_code.setText(users.last_sent["code"])
login.do_verify()
login.si_pass.setText("Strong@123")
login.do_signin()
assert ctx.user and ctx.user.is_admin, messages

win = MainWindow(ctx, users, ActivityFilter())
win.resize(1320, 820)

# new client from PAN scan
dlg = clients_ui.NewClientDialog(ctx, win)
dlg.show()
dlg.load_pan(str(samples["pan"]))
wait()
shot(dlg, "02_new_client_pan_scanned")
dlg.mobile.setText("9876543210")
dlg.save()
code = dlg.created_code
assert code == "000001", messages

# add Aadhaar front (detected), then back as additional page via service
add = clients_ui.AddDocumentDialog(ctx, code, parent=win)
add.show()
add.load(str(samples["aadhaar_front"]))
wait()
shot(add, "03_add_document_aadhaar")
add.save()
svc = ClientService(ctx)
svc.add_document(code, DocInput("AADHAAR", str(samples["aadhaar_back"])), mode="page")
svc.add_document(code, DocInput("DL", str(samples["dl"]), doc_number="RJ1420150012345",
                                expiry_date="2027-01-10"))
svc.add_document(code, DocInput("GST", str(samples["gst"]), doc_number="08ABCPS1234K1Z5"))

# wrong-type warning
add2 = clients_ui.AddDocumentDialog(ctx, code, preset_type="AADHAAR", parent=win)
add2.show()
add2.load(str(samples["voter"]))
wait()
shot(add2, "04_wrong_type_warning")

cv = clients_ui.ClientDialog(ctx, code, win)
shot(cv, "05_client_view")
cv.tabs.setCurrentIndex(1)
shot(cv, "06_client_business_tab")

# second client with the same name (manual entry)
nd = clients_ui.NewClientDialog(ctx, win)
nd.manual()
nd.pan.setText("BXZPS5678L")
nd.name.setText("Rahul Kumar Sharma")
nd.save()  # should warn: father's name needed
nd.father.setText("Mahesh Sharma")
nd.save()
assert nd.created_code == "000002", messages

win.refresh_all()
for row in range(win.nav.count()):
    title = win.nav.item(row).text()
    if title in ("New client", "Sign out"):
        continue
    win.nav.setCurrentRow(row)
    win._nav(row)
    shot(win, f"10_page_{row}_{title.replace(' ', '_').replace('/', '')}")

print("messages:")
for m in messages:
    print("  ", m)
print("UI smoke test passed")

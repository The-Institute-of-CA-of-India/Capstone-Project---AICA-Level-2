"""Offscreen smoke test of both desktop applications (synthetic demo data only).

Builds the main windows without the login dialog, opens every page, drives the main workflow through the UI
classes, and saves screenshots to docs/screenshots when PAYROLLCONNECT_SCREENSHOTS=1.
"""
import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QMessageBox, QDialog  # noqa: E402

from database.connection import Database  # noqa: E402
from import_export import payroll_exchange as px  # noqa: E402
from sample_data import demo_data  # noqa: E402
from services import payroll_service as ps  # noqa: E402
from services.auth import AuthService  # noqa: E402

PW = "Demo@12345"
SHOTS = os.environ.get("PAYROLLCONNECT_SCREENSHOTS") == "1"
SHOT_DIR = Path(__file__).resolve().parent.parent / "docs" / "screenshots"


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    from ui_common import theme
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLE)
    return app


@pytest.fixture(autouse=True)
def no_modal(monkeypatch):
    """Replace modal message boxes / dialogs so nothing blocks offscreen; record what was shown."""
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: shown.append(("info", a[2])))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: shown.append(("warn", a[2])))
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **k: shown.append(("error", a[2])))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    monkeypatch.setattr(QDialog, "exec", lambda self: 0)
    return shown


def make_window(tmp_path, app_name, pages, qapp, mode="full"):
    from ui_common.shell import MainWindow, build_context
    db = Database(tmp_path / f"{app_name}.db")
    auth = AuthService(db)
    session = auth.create_admin("admin", "Admin", PW)
    session.repo.set_setting("ui_mode", mode)
    ctx = build_context(app_name, "Client Application" if app_name == "client" else "CA Application",
                        session, db, auth, tmp_path)
    (tmp_path / "exports").mkdir(exist_ok=True)
    (tmp_path / "backups").mkdir(exist_ok=True)
    win = MainWindow(ctx, pages)
    win.resize(1500, 900)
    win.show()
    qapp.processEvents()
    return win, ctx


def visit_all(win, qapp, prefix):
    for i, page in enumerate(win.pages):
        win.nav.setCurrentRow(i)
        qapp.processEvents()
        if SHOTS:
            SHOT_DIR.mkdir(parents=True, exist_ok=True)
            win.grab().save(str(SHOT_DIR / f"{prefix}_{i:02d}_{page.title.replace(' ', '_').replace('&', 'and')}.png"))


def page(win, title):
    return next(p for p in win.pages if p.title == title)


def test_client_and_ca_apps(tmp_path, qapp, no_modal):
    from client_app.main import PAGES as CLIENT_PAGES
    from ca_app.main import PAGES as CA_PAGES
    cwin, cctx = make_window(tmp_path / "c", "client", CLIENT_PAGES, qapp) if (tmp_path / "c").mkdir() is None else None
    awin, actx = make_window(tmp_path / "a", "ca", CA_PAGES, qapp) if (tmp_path / "a").mkdir() is None else None

    # key exchange (as done from Settings)
    card = px.read_key_card(px.export_key_card(actx.kp, "Chetana & Associates", "ca"))
    for k in ("sign_pub", "enc_pub"):
        cctx.repo.set_setting(f"ca_{k}", card[k])
    cctx.repo.set_setting("ca_fingerprint", card["fingerprint"])
    cctx.repo.set_setting("ca_name", card["name"])

    # client: demo data via the Settings page, then prepare + validate November through the payroll page
    page(cwin, "Settings").load_demo()
    assert cctx.company_id is not None
    pay = page(cwin, "Monthly Salary")
    cwin.goto("Monthly Salary")
    pay.period.set(2026, 8)
    pay.prepare()
    assert pay.run_id and len(pay.table_model.rows) == 16
    # edit a cell through the model (incentive) -> row is recomputed
    row_i = 2
    col = next(i for i, c in enumerate(pay.table_model.columns) if c.key == "incentives")
    before = pay.table_model.rows[row_i]["earned_gross"]
    pay.table_model.setData(pay.table_model.index(row_i, col), "12000")
    old_inc = 0
    assert pay.table_model.rows[row_i]["incentives"] == 12000
    assert pay.table_model.rows[row_i]["earned_gross"] == before + 12000 - old_inc
    saved = next(r for r in cctx.repo.run_rows(pay.run_id) if r["employee_id"] == pay.table_model.rows[row_i]["employee_id"])
    assert saved["incentives"] == 12000 and saved["net_pay"] == saved["earned_gross"] - saved["total_deductions"]
    pay.validate()
    assert pay.issue_model.rows  # demo data contains a missing PAN warning
    visit_all(cwin, qapp, "client")

    # client: submit via the exchange service (the page asks for a folder interactively)
    from services import exchange_service as xs
    run_id = pay.run_id
    path = xs.client_submit(cctx.repo, cctx.kp, run_id, tmp_path)

    # CA: approve tax configuration through the page, import package, compute, approve, export
    cfgp = page(awin, "Tax Configuration")
    awin.goto("Tax Configuration")
    for i in range(len(cfgp.model.rows)):
        cfgp.table.selectRow(i)
        cfg = cfgp._selected()
        actx.repo.set_config_approval(cfg.year_code, cfg.config_version, cfg.file_hash, "approved", "smoke test", "{}")
    cfgp.refresh()
    assert all(r["approval"].startswith("approved") for r in cfgp.model.rows)
    pv = xs.ca_preview(actx.repo, actx.kp, path.read_bytes())
    ca_run = xs.ca_import(actx.repo, pv, path.name)
    actx.set_company(actx.repo.get_run(ca_run)["company_id"])
    review = page(awin, "Payroll Review & TDS")
    awin.goto("Payroll Review & TDS")
    review.open_run(ca_run)
    assert review.run_id == ca_run
    review.compute_tds()
    assert any(r.get("annual_tax") is not None for r in review.table_model.rows)
    review.anomalies()
    review.review()
    # override TDS for one employee through the dialog values, then clear it
    from ui_common import pages_payroll
    emp_row = review.table_model.rows[11]
    review.table.selectRow(11)
    orig = pages_payroll.get_reason
    pages_payroll.get_reason = lambda *a, **k: {"normal": "1500", "incentive": "0", "reason": "smoke test override"}
    try:
        review.override()
        t = actx.repo.monthly_tds(ca_run)[emp_row["employee_id"]]
        assert t["final_normal"] == "1500" and t["override_reason"] == "smoke test override"
        review.table.selectRow(11)
        review.clear_override()
        assert actx.repo.monthly_tds(ca_run)[emp_row["employee_id"]]["override_reason"] is None
    finally:
        pages_payroll.get_reason = orig
    review.validate()
    review.approve()
    assert actx.repo.get_run(ca_run)["status"] == "approved", no_modal
    tc = page(awin, "Annual Tax Computation")
    awin.goto("Annual Tax Computation")
    tc.period.set(2026, 8)
    tc.table.selectRow(5)
    tc.show()
    assert tc.result is not None and "Monthly TDS" in tc.view.toHtml()
    tc.compare()
    assert "Regime comparison" in tc.view.toHtml()
    visit_all(awin, qapp, "ca")
    if SHOTS:   # detail views that need a selection
        awin.goto("Annual Tax Computation")
        tc.table.selectRow(4)
        tc.show()
        qapp.processEvents()
        awin.grab().save(str(SHOT_DIR / "ca_07b_Tax_Computation_detail.png"))
        awin.goto("Payroll Review & TDS")
        review.tabs.setCurrentIndex(1)
        qapp.processEvents()
        awin.grab().save(str(SHOT_DIR / "ca_06b_Anomalies.png"))
    out = xs.ca_export_approved(actx.repo, actx.kp, ca_run, tmp_path, "Chetana & Associates")
    client_run = xs.client_import_approved(cctx.repo, cctx.kp, out.read_bytes(), out.name)
    assert cctx.repo.get_run(client_run)["status"] == "approved_received"
    errors = [m for kind, m in no_modal if kind == "error"]
    assert not errors, errors

    # click every button on every page of both apps (dialogs are cancelled, confirmations answered Yes,
    # file pickers return nothing). Business messages are fine; programming errors are not.
    import io
    import contextlib
    from PySide6.QtWidgets import QPushButton, QFileDialog
    from ui_common.widgets import FormDialog
    orig_open, orig_save, orig_dir = QFileDialog.getOpenFileName, QFileDialog.getSaveFileName, \
        QFileDialog.getExistingDirectory
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")
    skip = {"Restore from backup...", "Purge old data...", "Activate / deactivate", "Delete permanently..."}
    buf = io.StringIO()
    clicked = 0
    try:
        with contextlib.redirect_stderr(buf):
            for win in (cwin, awin):
                for i, pg in enumerate(win.pages):
                    win.nav.setCurrentRow(i)
                    qapp.processEvents()
                    for tbl in pg.findChildren(type(pay.table)):
                        if tbl.model() is not None and tbl.model().rowCount() > 0:
                            tbl.selectRow(0)
                    for b in pg.findChildren(QPushButton):
                        if b.text() in skip or not b.isEnabled():
                            continue
                        b.click()
                        clicked += 1
                        qapp.processEvents()
    finally:
        QFileDialog.getOpenFileName, QFileDialog.getSaveFileName, QFileDialog.getExistingDirectory = \
            orig_open, orig_save, orig_dir
    import re
    bugs = re.findall(r"^(?:AttributeError|TypeError|KeyError|NameError|IndexError|UnboundLocalError|"
                      r"ZeroDivisionError|InvalidOperation|sqlite3\.\w+Error)[^\n]*", buf.getvalue(), re.M)
    assert clicked > 60
    assert not bugs, bugs
    cwin.close()
    awin.close()


def test_simple_mode_apps(tmp_path, qapp, no_modal, monkeypatch):
    """Simple mode: no key cards (file password), Excel template, free editing after finalising, deletes."""
    import openpyxl
    from PySide6.QtWidgets import QFileDialog
    from client_app.main import PAGES as CLIENT_PAGES
    from ca_app.main import PAGES as CA_PAGES
    from client_app.screens import exchange as cx
    from services import exchange_service as xs
    from ui_common import widgets
    (tmp_path / "c").mkdir()
    (tmp_path / "a").mkdir()
    cwin, cctx = make_window(tmp_path / "c", "client", CLIENT_PAGES, qapp, mode="simple")
    assert widgets.SIMPLE and cctx.simple
    assert "Audit Trail" not in [p.title for p in cwin.pages]
    monkeypatch.setattr(cx, "ask_file_password", lambda *a, **k: ("Agreed#2026", True))

    page(cwin, "Settings").load_demo()
    cid = cctx.company_id
    pay = page(cwin, "Monthly Salary")
    cwin.goto("Monthly Salary")
    pay.period.set(2026, 8)
    pay.prepare()
    assert len(pay.table_model.rows) == 16 and not pay.versions.isVisible()
    # Excel template: download, change one incentive and one paid-days figure, import with no mapping screen
    tpl = tmp_path / "template.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tpl), "")))
    pay.download_template()
    wb = openpyxl.load_workbook(tpl)
    ws = wb.worksheets[0]
    heads = [c.value for c in ws[4]]
    first = ws.cell(5, heads.index("Employee Code") + 1).value
    ws.cell(5, heads.index("Incentives") + 1, 7000)
    ws.cell(5, heads.index("Paid Days") + 1, 25)
    assert all(ws.cell(r, heads.index("PAN") + 1).value is None for r in range(5, ws.max_row + 1))
    wb.save(tpl)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(tpl), "")))
    pay.import_template()
    row = next(r for r in cctx.repo.run_rows(pay.run_id) if r["emp_code"] == first)
    assert row["incentives"] == 7000 and row["paid_days"] == 25
    # delete a row, then send with a file password (no key cards anywhere)
    n = len(pay.table_model.rows)
    pay.table.selectRow(15)
    pay.remove_employee()
    assert len(cctx.repo.run_rows(pay.run_id)) == n - 1
    assert not xs.uses_keys_client(cctx.repo)
    password = cx.password_for_sending(None, cctx.repo, cid)
    path = xs.client_submit(cctx.repo, cctx.kp, pay.run_id, tmp_path, password=password)
    assert px.is_password_protected(path.read_bytes())
    # editing a sent month: it simply becomes a draft again (no reason, no new version)
    col = next(i for i, c in enumerate(pay.table_model.columns) if c.key == "incentives")
    pay.load_versions()
    pay.table_model.setData(pay.table_model.index(1, col), "500")
    assert cctx.repo.get_run(pay.run_id)["status"] == "draft"
    path = xs.client_submit(cctx.repo, cctx.kp, pay.run_id, tmp_path, password=password)

    awin, actx = make_window(tmp_path / "a", "ca", CA_PAGES, qapp, mode="simple")
    for y in (2025, 2026):
        cfg = actx.registry.get(y)
        actx.repo.set_config_approval(cfg.year_code, cfg.config_version, cfg.file_hash, "approved", "test", "{}")
    with pytest.raises(px.PackageError, match="password"):
        xs.ca_preview(actx.repo, actx.kp, path.read_bytes(), "wrong-password")
    pv = xs.ca_preview(actx.repo, actx.kp, path.read_bytes(), password)
    assert pv.key_status == "password"
    ca_run = xs.ca_import(actx.repo, pv, path.name)
    actx.set_company(actx.repo.get_run(ca_run)["company_id"])
    review = page(awin, "Payroll Review & TDS")
    awin.goto("Payroll Review & TDS")
    review.open_run(ca_run)
    review.compute_tds()
    review.finalise()
    assert actx.repo.get_run(ca_run)["status"] == "approved"
    # edit after finalising: allowed, TDS recalculated automatically, month goes back to review
    col = next(i for i, c in enumerate(review.table_model.columns) if c.key == "incentives")
    emp_id = review.table_model.rows[3]["employee_id"]
    tax_before = D_(actx.repo.monthly_tds(ca_run)[emp_id]["annual_tax"])
    review.table_model.setData(review.table_model.index(3, col), "900000")
    run = actx.repo.get_run(ca_run)
    assert run["status"] == "under_review" and run["locked"] == 0
    assert D_(actx.repo.monthly_tds(ca_run)[emp_id]["annual_tax"]) > tax_before
    review.finalise()
    assert actx.repo.get_run(ca_run)["status"] == "approved"
    xs.remember_password(actx.repo, run["company_id"], password)
    out = xs.ca_export_approved(actx.repo, actx.kp, ca_run, tmp_path, "Chetana & Associates",
                                password=xs.remembered_password(actx.repo, run["company_id"]))
    client_run = xs.client_import_approved(cctx.repo, cctx.kp, out.read_bytes(), out.name, password)
    assert cctx.repo.get_run(client_run)["status"] == "approved_received"
    # declarations: saved = used (no approval buttons)
    decl = page(awin, "Tax Declarations")
    from PySide6.QtWidgets import QPushButton
    assert "Approve" not in [b.text() for b in decl.findChildren(QPushButton)]
    # delete month and delete employee
    review.delete_month()
    assert actx.repo.latest_run(run["company_id"], 2026, 8) is None
    emps = page(awin, "Employee Master")
    awin.goto("Employee Master")
    emps.table.selectRow(0)
    code = emps.model.selected_row(emps.table)["emp_code"]
    emps.delete()
    assert actx.repo.employee_by_code(run["company_id"], code) is None
    errors = [m for kind, m in no_modal if kind == "error"]
    assert not errors, errors
    visit_all(cwin, qapp, "simple_client")
    visit_all(awin, qapp, "simple_ca")
    # every button of every simple-mode page: business messages are fine, programming errors are not
    import io
    import contextlib
    import re
    from PySide6.QtWidgets import QPushButton
    buf, clicked = io.StringIO(), 0
    with contextlib.redirect_stderr(buf):
        for win in (cwin, awin):
            for i, pg in enumerate(win.pages):
                win.nav.setCurrentRow(i)
                qapp.processEvents()
                for b in pg.findChildren(QPushButton):
                    if b.text() in {"Restore from backup...", "Purge old data...", "Delete permanently..."} \
                            or not b.isEnabled():
                        continue
                    b.click()
                    clicked += 1
                    qapp.processEvents()
    bugs = re.findall(r"^(?:AttributeError|TypeError|KeyError|NameError|IndexError|UnboundLocalError|"
                      r"ZeroDivisionError|InvalidOperation|sqlite3\.\w+Error)[^\n]*", buf.getvalue(), re.M)
    assert clicked > 50 and not bugs, bugs
    cwin.close()
    awin.close()
    widgets.SIMPLE = False


def D_(v):
    from core.money import D
    return D(v)

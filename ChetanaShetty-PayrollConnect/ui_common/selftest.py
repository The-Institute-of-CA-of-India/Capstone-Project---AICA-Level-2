"""Headless self-test of an installed / frozen build:  Payroll_CA.exe --selftest <result.json>

Runs the full client -> CA -> client cycle on synthetic demo data in a temporary folder (nothing is written to the
user's data folder) and records each step's outcome. Used to verify a PyInstaller build on a target PC.
"""
from __future__ import annotations

import json
import os
import platform
import sys
import tempfile
import time
import traceback
from pathlib import Path


def run(result_path: str, app_name: str) -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    steps: list[dict] = []
    ok = True

    def step(name, fn):
        nonlocal ok
        t0 = time.time()
        try:
            detail = fn()
            steps.append({"step": name, "ok": True, "detail": detail, "seconds": round(time.time() - t0, 2)})
            return detail
        except Exception as exc:  # noqa: BLE001
            ok = False
            steps.append({"step": name, "ok": False, "error": f"{exc.__class__.__name__}: {exc}",
                          "trace": traceback.format_exc()[-1500:]})
            return None

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        st: dict = {}

        def configs():
            from core.tax_config import TaxConfigRegistry
            reg = TaxConfigRegistry(approval_lookup=lambda c, h: {"status": "approved"})
            st["reg"] = reg
            assert not reg.errors, reg.errors
            return {"years": reg.available_years(), "versions": [reg.get(y).calc_version for y in reg.available_years()]}

        def databases():
            from database.connection import Database
            from services.auth import AuthService, ensure_keypair
            from import_export import payroll_exchange as px
            cdb, adb = Database(tmp / "c.db"), Database(tmp / "a.db")
            st["c"] = AuthService(cdb).create_admin("hr", "HR", "Selftest#2026")
            st["a"] = AuthService(adb).create_admin("ca", "CA", "Selftest#2026")
            st["a"].repo.set_setting("app_role", "ca")
            st["ckp"], st["akp"] = ensure_keypair(st["c"]), ensure_keypair(st["a"])
            card = px.read_key_card(px.export_key_card(st["akp"], "CA", "ca"))
            st["c"].repo.set_setting("ca_sign_pub", card["sign_pub"])
            st["c"].repo.set_setting("ca_enc_pub", card["enc_pub"])
            return {"schema_version": cdb.schema_version}

        def client_cycle():
            from sample_data import demo_data
            from services import payroll_service as ps, exchange_service as xs
            repo = st["c"].repo
            cid = demo_data.load(repo, 2026, history_until=7)
            rid = ps.prepare_run(repo, cid, 2026, 8)
            st["pkg"] = xs.client_submit(repo, st["ckp"], rid, tmp)
            return {"employees": len(repo.run_rows(rid)), "package": st["pkg"].name}

        def ca_cycle():
            from services import payroll_service as ps, exchange_service as xs, review_service
            repo = st["a"].repo
            pv = xs.ca_preview(repo, st["akp"], st["pkg"].read_bytes())
            run_id = xs.ca_import(repo, pv, st["pkg"].name)
            out = ps.compute_run_tds(repo, st["reg"], run_id)
            an = review_service.run_anomalies(repo, run_id)
            ps.approve_run(repo, st["reg"], run_id)
            st["ca_run"] = run_id
            st["approved"] = xs.ca_export_approved(repo, st["akp"], run_id, tmp, "CA")
            t = repo.run_totals(run_id)
            return {"tds_computed": len(out.results), "errors": len(out.errors), "anomaly_model_used": an["model_used"],
                    "anomaly_items": len(an["items"]), "total_tds": str(t["tds"])}

        def client_import():
            from services import exchange_service as xs
            rid = xs.client_import_approved(st["c"].repo, st["ckp"], st["approved"].read_bytes(), st["approved"].name)
            st["client_run"] = rid
            assert st["c"].repo.run_totals(rid) == st["a"].repo.run_totals(st["ca_run"])
            return {"status": st["c"].repo.get_run(rid)["status"]}

        def reports():
            from reports import salary_sheet, payslip, tds_summary, tax_computation
            from services import payroll_service as ps
            repo, run_id = st["a"].repo, st["ca_run"]
            salary_sheet.export(repo, run_id, tmp / "sheet.xlsx")
            tds_summary.export(repo, run_id, tmp / "tds.xlsx")
            payslip.export(st["c"].repo, st["client_run"], tmp / "slips.pdf")
            row = repo.run_rows(run_id)[10]
            res = ps.employee_tds(repo, st["reg"], run_id, row["employee_id"])
            emp = repo.get_employee(row["employee_id"])
            comp = repo.get_company(repo.get_run(run_id)["company_id"])
            tax_computation.export_pdf(tmp / "tc.pdf", comp, emp, 2026, 8, res)
            tax_computation.export_excel(tmp / "tc.xlsx", comp, emp, 2026, 8, res)
            return {p.name: p.stat().st_size for p in tmp.iterdir() if p.suffix in (".xlsx", ".pdf")}

        def gui():
            from PySide6.QtWidgets import QApplication
            from ui_common.shell import MainWindow, build_context
            from ui_common import theme
            app = QApplication.instance() or QApplication([])
            app.setStyleSheet(theme.STYLE)
            if app_name == "ca":
                from ca_app.main import PAGES
                sess = st["a"]
            else:
                from client_app.main import PAGES
                sess = st["c"]
            from services.auth import AuthService
            ctx = build_context(app_name, "Self-test", sess, sess.db, AuthService(sess.db), tmp)
            win = MainWindow(ctx, PAGES)
            for i in range(len(win.pages)):
                win.nav.setCurrentRow(i)
                app.processEvents()
            n = len(win.pages)
            win.close()
            return {"pages_opened": n, "qt_platform": app.platformName()}

        for name, fn in (("load tax configurations", configs), ("create encrypted databases", databases),
                         ("client: demo data, prepare, submit", client_cycle),
                         ("CA: verify, import, TDS, anomalies, approve, export", ca_cycle),
                         ("client: import approved payroll", client_import), ("reports (xlsx/pdf)", reports),
                         ("GUI: open every page", gui)):
            step(name, fn)
            if not ok:
                break
        for s in ("c", "a"):
            if s in st:
                st[s].db.close()

    result = {"app": app_name, "frozen": bool(getattr(sys, "frozen", False)), "python": platform.python_version(),
              "platform": platform.platform(), "ok": ok, "steps": steps}
    Path(result_path).write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return 0 if ok else 1

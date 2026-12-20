"""End-to-end tests: client app -> .payroll -> CA app -> TDS -> approval -> .approvedpayroll -> client."""
import json
from decimal import Decimal as Dec
from core.money import D
from pathlib import Path

import pytest

from core.tax_config import TaxConfigRegistry
from database import audit
from database.connection import Database
from database.models import MONTHLY_KEYS
from database.repository import RepositoryError
from import_export import payroll_exchange as px
from reports import salary_sheet, tds_summary, payslip, tax_computation, other_reports
from sample_data import demo_data
from services import exchange_service as xs, payroll_service as ps, review_service, backup_service
from services.auth import AuthService, AuthError, ensure_keypair

PW = "Demo@12345"


@pytest.fixture()
def env(tmp_path):
    client_db = Database(tmp_path / "client.db")
    ca_db = Database(tmp_path / "ca.db")
    client = AuthService(client_db).create_admin("hr", "HR Admin", PW)
    ca = AuthService(ca_db).create_admin("ca", "CA Partner", PW)
    ca.repo.set_setting("app_role", "ca")
    client_kp, ca_kp = ensure_keypair(client), ensure_keypair(ca)
    card = px.read_key_card(px.export_key_card(ca_kp, "Chetana & Associates", "ca"))
    client.repo.set_setting("ca_sign_pub", card["sign_pub"])
    client.repo.set_setting("ca_enc_pub", card["enc_pub"])
    registry = TaxConfigRegistry(approval_lookup=lambda c, h: ca.repo.config_approval(c, h))
    for year in (2025, 2026):
        cfg = registry.get(year)
        ca.repo.set_config_approval(cfg.year_code, cfg.config_version, cfg.file_hash, "approved", "test", "{}")
    return {"client": client, "ca": ca, "client_kp": client_kp, "ca_kp": ca_kp, "registry": registry,
            "dir": tmp_path}


def client_prepare(env, month=8, history=7):
    repo = env["client"].repo
    cid = demo_data.load(repo, 2026, history_until=history)
    run_id = ps.prepare_run(repo, cid, 2026, month)
    return repo, cid, run_id


def submit_and_import(env, run_id):
    path = xs.client_submit(env["client"].repo, env["client_kp"], run_id, env["dir"])
    data = path.read_bytes()
    pv = xs.ca_preview(env["ca"].repo, env["ca_kp"], data)
    return path, data, pv


def test_full_round_trip(env):
    repo, cid, run_id = client_prepare(env)
    rows = repo.run_rows(run_id)
    assert len(rows) == 16
    assert repo.run_rows(run_id)[0]["month_days"] == 30          # November
    path, data, pv = submit_and_import(env, run_id)
    assert path.suffix == ".payroll" and "BSPL_2026-27_November_Payroll_V01" in path.name
    assert pv.key_status == "new" and not pv.duplicate and not pv.company_exists
    ca_repo = env["ca"].repo
    assert pv.history_months == [1, 2, 3, 4, 5, 6, 7]          # client's April-October travel with the package
    ca_run = xs.ca_import(ca_repo, pv, path.name)
    assert ca_repo.get_run(ca_run)["status"] == "imported"
    out = ps.compute_run_tds(ca_repo, env["registry"], ca_run)
    assert not out.errors and len(out.results) == 16
    # projection uses the client's actual April-October figures, not "missing" months
    first = ca_repo.run_rows(ca_run)[0]
    res = out.results[first["employee_id"]]
    assert [r.kind for r in res.rows[:7]] == ["actual"] * 7
    client_first = repo.employee_by_code(cid, first["emp_code"])
    client_hist = repo.employee_year_history(client_first["id"], 2026)
    assert res.actual_salary == sum(D(h["earned_gross"]) + D(h["perquisites"]) + D(h["employer_nps"])
                                    for h in client_hist.values())
    assert res.actual_salary > 0
    # net pay reconciles for every employee
    for r in ca_repo.run_rows(ca_run):
        assert r["net_pay"] == r["earned_gross"] - r["total_deductions"]
        assert r["total_deductions"] >= r["tds_normal"] + r["tds_incentive"]
    review_service.run_anomalies(ca_repo, ca_run)
    review = review_service.build_review(ca_repo, env["registry"], ca_run)
    assert "Payroll review summary" in review["summary"]
    ps.approve_run(ca_repo, env["registry"], ca_run)
    assert ca_repo.get_run(ca_run)["locked"] == 1
    with pytest.raises(RepositoryError):
        ca_repo.upsert_monthly(ca_run, ca_repo.run_rows(ca_run)[0]["employee_id"], {"incentives": 1})
    out_path = xs.ca_export_approved(ca_repo, env["ca_kp"], ca_run, env["dir"], "Chetana & Associates")
    assert out_path.suffix == ".approvedpayroll"
    client_run = xs.client_import_approved(repo, env["client_kp"], out_path.read_bytes(), out_path.name)
    cr = repo.get_run(client_run)
    assert cr["status"] == "approved_received" and cr["locked"] == 1
    ca_tot, cl_tot = ca_repo.run_totals(ca_run), repo.run_totals(client_run)
    assert ca_tot == cl_tot
    # reports (scenario 27: final salary reconciliation)
    salary_sheet.export(ca_repo, ca_run, env["dir"] / "sheet.xlsx")
    tds_summary.export(ca_repo, ca_run, env["dir"] / "tds.xlsx")
    payslip.export(repo, client_run, env["dir"] / "slips.pdf")
    other_reports.bank_payout(repo, client_run, env["dir"] / "bank.xlsx", "Generic (Excel)")
    other_reports.bank_payout(repo, client_run, env["dir"] / "bank.csv", "NEFT bulk upload (CSV)")
    other_reports.reconciliation(ca_repo, ca_run, env["dir"] / "recon.xlsx")
    other_reports.salary_register(ca_repo, ca_repo.get_run(ca_run)["company_id"], 2026, env["dir"] / "reg.xlsx")
    import openpyxl
    wb = openpyxl.load_workbook(env["dir"] / "sheet.xlsx")
    ws = wb.active
    assert ws.cell(4, 2).value == "Emp. Code" and "Salary Sheet of Nov- 2026" in ws.cell(1, 1).value
    assert (env["dir"] / "slips.pdf").stat().st_size > 2000


def test_tax_computation_reports(env):
    repo, cid, run_id = client_prepare(env)
    _, _, pv = submit_and_import(env, run_id)
    ca_repo = env["ca"].repo
    ca_run = xs.ca_import(ca_repo, pv, "x.payroll")
    ps.compute_run_tds(ca_repo, env["registry"], ca_run)
    emp_id = ca_repo.run_rows(ca_run)[10]["employee_id"]
    res = ps.employee_tds(ca_repo, env["registry"], ca_run, emp_id)
    emp = ca_repo.get_employee(emp_id)
    company = ca_repo.get_company(ca_repo.get_run(ca_run)["company_id"])
    tax_computation.export_excel(env["dir"] / "tc.xlsx", company, emp, 2026, 8, res)
    tax_computation.export_pdf(env["dir"] / "tc.pdf", company, emp, 2026, 8, res)
    comp = ps.employee_regime_comparison(ca_repo, env["registry"], ca_run, emp_id)
    assert set(comp) == {"new", "old"}


def test_tampered_package_rejected(env):
    # scenario 23
    _, _, run_id = client_prepare(env)
    path = xs.client_submit(env["client"].repo, env["client_kp"], run_id, env["dir"])
    env_json = json.loads(path.read_bytes())
    ct = bytearray(px.b64d(env_json["ciphertext"]))
    ct[40] ^= 0x01
    env_json["ciphertext"] = px.b64e(bytes(ct))
    with pytest.raises(px.PackageError, match="signature"):
        xs.ca_preview(env["ca"].repo, env["ca_kp"], json.dumps(env_json).encode())
    with pytest.raises(px.PackageError):
        xs.ca_preview(env["ca"].repo, env["ca_kp"], b"MZ\x90\x00 not a package")


def test_impostor_key_rejected(env, tmp_path):
    _, _, run_id = client_prepare(env)
    path, data, pv = submit_and_import(env, run_id)
    xs.ca_import(env["ca"].repo, pv, path.name)
    # an impostor with a different key sends a package for the same company code
    imp_db = Database(tmp_path / "impostor.db")
    imp = AuthService(imp_db).create_admin("x", "x", PW)
    imp_kp = ensure_keypair(imp)
    for k in ("ca_sign_pub", "ca_enc_pub"):
        imp.repo.set_setting(k, env["client"].repo.get_setting(k))
    cid = demo_data.load(imp.repo, 2026, history_until=0)
    rid = ps.prepare_run(imp.repo, cid, 2026, 8)
    fake = xs.client_submit(imp.repo, imp_kp, rid, tmp_path)
    with pytest.raises(px.PackageError, match="SECURITY"):
        xs.ca_preview(env["ca"].repo, env["ca_kp"], fake.read_bytes())


def test_duplicate_and_revised_submission(env):
    # scenarios 21 and 22
    repo, cid, run_id = client_prepare(env)
    path, data, pv = submit_and_import(env, run_id)
    ca_run1 = xs.ca_import(env["ca"].repo, pv, path.name)
    pv2 = xs.ca_preview(env["ca"].repo, env["ca_kp"], data)
    assert pv2.duplicate
    with pytest.raises(RepositoryError, match="Duplicate"):
        xs.ca_import(env["ca"].repo, pv2, path.name)
    # client revises: new version
    run2 = ps.prepare_run(repo, cid, 2026, 8)
    assert run2 != run_id and repo.get_run(run2)["version"] == 2
    emp = repo.run_rows(run2)[1]
    repo.upsert_monthly(run2, emp["employee_id"], {"incentives": 15000}, adjustment_reason="late incentive")
    ps.recompute_run(repo, run2)
    path2, data2, pv3 = submit_and_import(env, run2)
    assert pv3.revision_of is not None and not pv3.duplicate and pv3.key_status == "match"
    assert pv3.history_months == []          # history already stored once - not duplicated
    ca_run2 = xs.ca_import(env["ca"].repo, pv3, path2.name)
    assert env["ca"].repo.get_run(ca_run2)["version"] == 2
    assert env["ca"].repo.get_run(ca_run1)["status"] == "imported"   # earlier version kept


def test_approved_never_overwritten_and_reopen(env):
    repo, cid, run_id = client_prepare(env)
    path, data, pv = submit_and_import(env, run_id)
    ca = env["ca"].repo
    r1 = xs.ca_import(ca, pv, path.name)
    ps.compute_run_tds(ca, env["registry"], r1)
    ps.approve_run(ca, env["registry"], r1)
    with pytest.raises(RepositoryError, match="reason"):
        ca.reopen_run(r1, "")
    r2 = ca.reopen_run(r1, "Client reported missed incentive")
    assert ca.get_run(r1)["status"] == "approved" and ca.get_run(r1)["locked"] == 1
    assert ca.get_run(r2)["status"] == "reopened"
    assert len(ca.run_rows(r2)) == len(ca.run_rows(r1))
    ps.compute_run_tds(ca, env["registry"], r2)
    ps.approve_run(ca, env["registry"], r2)
    assert ca.get_run(r1)["status"] == "superseded"


def test_tds_override_preserves_system_value(env):
    repo, cid, run_id = client_prepare(env)
    path, data, pv = submit_and_import(env, run_id)
    ca = env["ca"].repo
    r = xs.ca_import(ca, pv, path.name)
    ps.compute_run_tds(ca, env["registry"], r)
    emp_id = ca.run_rows(r)[11]["employee_id"]
    sys_row = ca.monthly_tds(r)[emp_id]
    with pytest.raises(RepositoryError):
        ca.override_tds(r, emp_id, 1000, 0, "  ")
    ca.override_tds(r, emp_id, 1234, 0, "Employee requested higher deduction")
    ps.compute_run_tds(ca, env["registry"], r)        # recompute keeps the override
    t = ca.monthly_tds(r)[emp_id]
    assert t["final_normal"] == "1234" and t["system_normal"] == sys_row["system_normal"]
    row = next(x for x in ca.run_rows(r) if x["employee_id"] == emp_id)
    assert row["tds_normal"] == Dec("1234")
    log = audit.list_entries(ca.db, search="override")
    assert log and log[0]["reason"] == "Employee requested higher deduction"


def test_multiple_clients_overlapping_codes(env):
    # scenario 24
    ca = env["ca"].repo
    a = ca.save_company({"code": "AAA", "name": "Alpha (demo)"})
    b = ca.save_company({"code": "BBB", "name": "Beta (demo)"})
    ea = ca.save_employee(a, {"emp_code": "E001", "name": "One", "pan": "ABCPE1234F"})
    eb = ca.save_employee(b, {"emp_code": "E001", "name": "Uno", "pan": "ABCPE9999K"})
    assert ea != eb
    assert [e["name"] for e in ca.list_employees(a)] == ["One"]
    with pytest.raises(RepositoryError, match="Duplicate"):
        ca.save_employee(a, {"emp_code": "e001", "name": "Dup"})
    with pytest.raises(RepositoryError, match="does not belong"):
        ca.save_employee(b, {"id": ea, "emp_code": "E001", "name": "Hijack"})


def test_new_client_first_month_salary_assumed_for_year(env):
    # A client taken on in December: only December is received. Fixed salary 1,35,000 (basic 1,25,000 + HRA
    # 10,000); 10 LWP days so December's earned salary is lower, but the assumed months use the full-month
    # fixed salary. Expected (hand computed, see test_tds_engine): annual 12 x 1,35,000 basis.
    # Dec earned = 1,35,000 x 21/31 = 91,451.61: basic 84,677 + HRA 6,774 = 91,451
    # salary: Apr-Nov 8 x 1,35,000 = 10,80,000; Dec 91,451; Jan-Mar 3 x 1,35,000 = 4,05,000 -> 15,76,451
    # TI 15,01,451 -> 15,01,450; tax 60,000 + 15% x 3,01,450 = 45,217.50 -> 1,05,217.50 + cess 4,208.70
    #   = 1,09,426.20 -> 1,09,430; share 1,09,430 / 12 = 9,119.17 -> 9,119; 8 x 9,119 = 72,952
    # December TDS (1,09,430 - 72,952) / 4 = 9,119.5 -> 9,120 (nearest)
    ca = env["ca"].repo
    cid = ca.save_company({"code": "NEWC", "name": "New client (demo)"})
    eid = ca.save_employee(cid, {"emp_code": "N1", "name": "Synthetic", "doj": "2022-06-01", "status": "Active",
                                 "pan": "ABCPE1234F"})
    run_id = ca.create_run(cid, 2026, 9, status="imported")
    vals = ps.recompute_row({"month_days": 31, "paid_days": 21, "lwp_days": 10, "fixed_basic": 125000,
                             "fixed_hra": 10000}, ps.ProrationPolicy())
    ca.upsert_monthly(run_id, eid, {k: vals[k] for k in MONTHLY_KEYS if k in vals}, log=False)
    out = ps.compute_run_tds(ca, env["registry"], run_id)
    res = out.results[eid]
    assert not out.errors
    assert res.current_salary == Dec("91451") and res.assumed_salary == Dec("1080000")
    assert res.annual_tax == Dec("109430")
    assert res.tds_total == Dec("9120")
    # strict option: April-November nil -> 91,451 + 4,05,000 = 4,96,451 -> nil tax
    ca.set_company_setting(cid, "missing_history", "nil")
    assert ps.compute_run_tds(ca, env["registry"], run_id).results[eid].annual_tax == 0


def test_sensitive_fields_encrypted_at_rest(env):
    ca = env["ca"].repo
    cid = ca.save_company({"code": "ENC", "name": "Enc (demo)"})
    ca.save_employee(cid, {"emp_code": "X1", "name": "X", "pan": "ABCPE1234F", "bank_account": "123456789012"})
    raw = ca.db.one("SELECT * FROM employees WHERE emp_code='X1'")
    assert "ABCPE1234F" not in json.dumps(raw) and "123456789012" not in json.dumps(raw)
    assert raw["pan_masked"] == "ABXXXXX34F" and raw["bank_account_masked"].endswith("9012")
    assert ca.employee_by_code(cid, "X1", reveal=True)["pan"] == "ABCPE1234F"


def test_invalid_attendance_validation(env):
    # scenario 26
    repo, cid, run_id = client_prepare(env, history=0)
    row = repo.run_rows(run_id)[0]
    repo.upsert_monthly(run_id, row["employee_id"], {"paid_days": 35})
    issues = ps.validate_run(repo, run_id)
    assert any(i.level == "error" and "exceed days in month" in i.message for i in issues)
    with pytest.raises(RepositoryError, match="validation errors"):
        xs.client_submit(repo, env["client_kp"], run_id, env["dir"])
    assert any(i.field == "pan" and i.level == "warning" for i in issues)       # missing PAN demo employee


def test_backup_and_restore(env, tmp_path):
    # scenario 28
    client = env["client"]
    repo, cid, run_id = client_prepare(env, history=1)
    n = len(repo.list_employees(cid))
    bk = backup_service.create_backup(client.db, tmp_path / "b.pcbak", "Backup#2026", "hr", "client")
    repo.save_employee(cid, {"emp_code": "NEW1", "name": "Added after backup"})
    with pytest.raises(backup_service.BackupError):
        backup_service.restore_backup(client.db, bk, "wrong-pass1", "hr", "client")
    backup_service.restore_backup(client.db, bk, "Backup#2026", "hr", "client")
    assert len(client.repo.list_employees(cid)) == n
    with pytest.raises(backup_service.BackupError, match="belongs"):
        backup_service.restore_backup(client.db, bk, "Backup#2026", "hr", "ca")


def test_audit_chain_detects_tampering(env):
    ca = env["ca"].repo
    ca.save_company({"code": "AUD", "name": "Audit (demo)"})
    ok, broken = audit.verify_chain(ca.db)
    assert ok
    ca.db.execute("UPDATE audit_log SET new_value='forged' WHERE id=(SELECT MAX(id) FROM audit_log)")
    ok, broken = audit.verify_chain(ca.db)
    assert not ok and broken


def test_login_lockout_and_roles(env, tmp_path):
    db = Database(tmp_path / "u.db")
    auth = AuthService(db)
    admin = auth.create_admin("admin", "Admin", PW)
    auth.create_user(admin, "viewer1", "Viewer", "viewer", "Viewer#123")
    v = auth.login("viewer1", "Viewer#123")
    assert v.can("view") and not v.can("approve")
    assert v.cipher.dek == admin.cipher.dek       # same data key unwrapped per user
    for _ in range(5):
        with pytest.raises(AuthError):
            auth.login("viewer1", "bad")
    with pytest.raises(AuthError, match="locked"):
        auth.login("viewer1", "Viewer#123")


def test_unapproved_config_blocks_tds(env, tmp_path):
    repo, cid, run_id = client_prepare(env)
    path, data, pv = submit_and_import(env, run_id)
    r = xs.ca_import(env["ca"].repo, pv, path.name)
    reg = TaxConfigRegistry(approval_lookup=lambda c, h: None)
    from core.tax_config import ConfigError
    with pytest.raises(ConfigError):
        ps.compute_run_tds(env["ca"].repo, reg, r)


def _company_rows(db, company_id, emp_ids, run_ids):
    n = db.scalar("SELECT COUNT(*) FROM companies WHERE id=?", (company_id,))
    for t in ("employees", "payroll_runs", "payroll_submissions", "import_history", "export_history",
              "column_mappings", "company_settings", "audit_log"):
        n += db.scalar(f"SELECT COUNT(*) FROM {t} WHERE company_id=?", (company_id,))
    for t in ("salary_structures", "monthly_salary", "monthly_tds", "annual_tax_computations", "tax_declarations",
              "tax_regime_selections", "previous_employer_details", "payroll_anomalies", "audit_log"):
        for e in emp_ids:
            n += db.scalar(f"SELECT COUNT(*) FROM {t} WHERE employee_id=?", (e,))
    for r in run_ids:
        n += db.scalar("SELECT COUNT(*) FROM payroll_approvals WHERE run_id=?", (r,))
    return n


def test_delete_company_permanently_ca_and_client(env):
    repo, cid, run_id = client_prepare(env)
    path, data, pv = submit_and_import(env, run_id)
    ca_repo = env["ca"].repo
    ca_run = xs.ca_import(ca_repo, pv, path.name)
    ps.compute_run_tds(ca_repo, env["registry"], ca_run)
    review_service.run_anomalies(ca_repo, ca_run)
    ps.approve_run(ca_repo, env["registry"], ca_run)
    out_path = xs.ca_export_approved(ca_repo, env["ca_kp"], ca_run, env["dir"], "Chetana & Associates")
    xs.client_import_approved(repo, env["client_kp"], out_path.read_bytes(), out_path.name)
    # a second (synthetic) client that must survive the deletion
    other = ca_repo.save_company({"code": "KEEP", "name": "Keep Me Pvt Ltd"})
    ca_repo.save_employee(other, {"emp_code": "K001", "name": "Test Person", "doj": "2026-04-01"})

    for r, company_id in ((ca_repo, ca_repo.get_run(ca_run)["company_id"]), (repo, cid)):
        emp_ids = [e["id"] for e in r.db.query("SELECT id FROM employees WHERE company_id=?", (company_id,))]
        run_ids = [x["id"] for x in r.db.query("SELECT id FROM payroll_runs WHERE company_id=?", (company_id,))]
        assert emp_ids and run_ids and _company_rows(r.db, company_id, emp_ids, run_ids) > 0
        with pytest.raises(RepositoryError):
            r.delete_company(company_id, "WRONG", "closing the engagement")
        with pytest.raises(RepositoryError):
            r.delete_company(company_id, "BSPL", "  ")
        counts = r.delete_company(company_id, "bspl", "Engagement closed")
        assert counts["employees"] == len(emp_ids) and counts["payroll_versions"] == len(run_ids)
        assert counts["audit_entries"] > 0
        assert _company_rows(r.db, company_id, emp_ids, run_ids) == 0
        assert r.company_by_code("BSPL") is None
        assert audit.verify_chain(r.db) == (True, [])
        last = r.db.one("SELECT * FROM audit_log ORDER BY id DESC LIMIT 1")
        assert last["action"] == "delete_permanently" and last["company_id"] is None
        assert json.loads(last["new_value"])["company_code"] == "BSPL"
    keep = ca_repo.company_by_code("KEEP")
    assert keep and ca_repo.employee_by_code(keep["id"], "K001")


def test_delete_company_refused_if_audit_chain_broken(env):
    repo, cid, _ = client_prepare(env)
    repo.db.execute("UPDATE audit_log SET reason='tampered' WHERE id=(SELECT MIN(id) FROM audit_log)")
    with pytest.raises(RepositoryError, match="integrity"):
        repo.delete_company(cid, "BSPL", "test")
    assert repo.company_by_code("BSPL")


def test_password_package_round_trip_and_tamper(env):
    repo, cid, run_id = client_prepare(env)
    path = xs.client_submit(repo, env["client_kp"], run_id, env["dir"], password="Agreed#2026")
    data = path.read_bytes()
    assert px.is_password_protected(data) and b"ciphertext" in data
    for bad in ("", "agreed#2026"):
        with pytest.raises(px.PackageError, match="password"):
            xs.ca_preview(env["ca"].repo, env["ca_kp"], data, bad)
    env_json = json.loads(data)
    env_json["header"]["month_index"] = 9                     # header is authenticated with the payload
    with pytest.raises(px.PackageError):
        xs.ca_preview(env["ca"].repo, env["ca_kp"], json.dumps(env_json).encode(), "Agreed#2026")
    pv = xs.ca_preview(env["ca"].repo, env["ca_kp"], data, "Agreed#2026")
    assert pv.key_status == "password" and any("Password-protected" in w for w in pv.warnings)
    ca_repo = env["ca"].repo
    ca_run = xs.ca_import(ca_repo, pv, path.name)
    comp = ca_repo.get_company(ca_repo.get_run(ca_run)["company_id"])
    assert not comp.get("client_sign_pub")                    # no key registered from a password file
    ps.compute_run_tds(ca_repo, env["registry"], ca_run)
    ps.approve_run(ca_repo, env["registry"], ca_run)
    with pytest.raises(RepositoryError, match="password"):
        xs.ca_export_approved(ca_repo, env["ca_kp"], ca_run, env["dir"], "CA")
    xs.remember_password(ca_repo, comp["id"], "Agreed#2026")
    assert xs.remembered_password(ca_repo, comp["id"]) == "Agreed#2026"
    stored = ca_repo.db.scalar("SELECT value FROM company_settings WHERE company_id=? AND key=?",
                               (comp["id"], xs.PASSWORD_SETTING))
    assert "Agreed#2026" not in stored                        # kept encrypted, never in plain text
    out = xs.ca_export_approved(ca_repo, env["ca_kp"], ca_run, env["dir"], "CA", password="Agreed#2026")
    client_run = xs.client_import_approved(repo, env["client_kp"], out.read_bytes(), out.name, "Agreed#2026")
    assert ca_repo.run_totals(ca_run) == repo.run_totals(client_run)


def test_simple_mode_unlock_delete_and_template(env):
    from import_export import salary_template as st
    from services import import_service
    repo, cid, run_id = client_prepare(env)
    xs.client_submit(repo, env["client_kp"], run_id, env["dir"])
    assert repo.get_run(run_id)["status"] == "submitted"
    assert repo.unlock_run(run_id) and repo.get_run(run_id)["status"] == "draft"
    assert not repo.unlock_run(run_id)                        # nothing to unlock any more
    # template round trip: written for BSPL November, re-imported unchanged -> same figures
    before = repo.run_totals(run_id)
    tpl = st.write_template(repo, cid, 2026, 8, env["dir"] / "t.xlsx")
    res = import_service.import_template(repo, cid, tpl, unlock=True)
    assert (res.start_year, res.month_index, res.run_id) == (2026, 8, run_id) and res.rows == 16
    after = repo.run_totals(run_id)
    assert after["earned_gross"] == before["earned_gross"] and after["net_pay"] == before["net_pay"]
    other = repo.save_company({"code": "OTHER", "name": "Other Co"})
    with pytest.raises(RepositoryError, match="BSPL"):
        import_service.import_template(repo, other, tpl)
    # delete one employee everywhere, then the whole month
    emp = repo.run_rows(run_id)[0]
    repo.delete_employee(emp["employee_id"])
    assert repo.employee_by_code(cid, emp["emp_code"]) is None
    for t in ("monthly_salary", "salary_structures", "monthly_tds"):
        assert repo.db.scalar(f"SELECT COUNT(*) FROM {t} WHERE employee_id=?", (emp["employee_id"],)) == 0
    repo.delete_run(run_id)
    assert repo.latest_run(cid, 2026, 8) is None
    assert audit.verify_chain(repo.db) == (True, [])


def test_delete_import_removes_only_what_it_created(env):
    from import_export import salary_template as st
    from services import import_service
    repo, cid, run_id = client_prepare(env)
    # 1. template for December (no month yet) -> the import creates the month; deleting the import removes it
    tpl = st.write_template(repo, cid, 2026, 9, env["dir"] / "dec.xlsx")
    res = import_service.import_template(repo, cid, tpl)
    assert res.run_id != run_id and repo.get_run(res.run_id)["month_index"] == 9
    hist = repo.import_history(cid)[0]
    s = repo.import_undo_summary(hist["id"])
    assert [r["id"] for r in s["runs"]] == [res.run_id] and not s["employees"]
    n = repo.delete_import(hist["id"], "wrong month")
    assert n == {"months": 1, "rows": 0, "employees": 0}
    assert repo.latest_run(cid, 2026, 9) is None and repo.get_run(run_id)      # November untouched
    assert all(h["id"] != hist["id"] for h in repo.import_history(cid))
    # 2. merged into an existing month -> only the rows it wrote are removed, the month stays
    tpl = st.write_template(repo, cid, 2026, 8, env["dir"] / "nov.xlsx")
    rows_before = len(repo.run_rows(run_id))
    import_service.import_template(repo, cid, tpl)
    hist = repo.import_history(cid)[0]
    n = repo.delete_import(hist["id"])
    assert n["months"] == 0 and n["rows"] == rows_before and repo.run_rows(run_id) == []
    # 3. employee master import: the new employee goes, existing employees stay
    src = env["dir"] / "emps.csv"
    src.write_text("code,name\n", encoding="utf-8")
    existing = repo.list_employees(cid)[0]
    res = import_service.import_employees(repo, cid, [{"emp_code": "ZNEW1", "name": "Test Joiner", "_row": 2},
                                                      {"emp_code": existing["emp_code"], "name": existing["name"],
                                                       "_row": 3}],
                                          "2026-11", "test", source_file=src)
    assert res.created_employee_ids and repo.employee_by_code(cid, "ZNEW1")
    hist = repo.import_history(cid)[0]
    assert hist["file_type"] == "employee_master"
    assert repo.delete_import(hist["id"])["employees"] == 1
    assert repo.employee_by_code(cid, "ZNEW1") is None and repo.employee_by_code(cid, existing["emp_code"])
    # 4. an import recorded before undo information was kept: worked out from its time and file name
    from database.connection import now_iso
    hist_run = repo.create_run(cid, 2026, 3, status="historical", source="historical_import",
                               notes="Imported from old.xlsx")
    other_run = repo.create_run(cid, 2026, 4, status="historical", source="historical_import",
                                notes="Imported from another.xlsx")
    new_emp = repo.save_employee(cid, {"emp_code": "ZOLD1", "name": "Old Import"})
    repo.upsert_monthly(hist_run, new_emp, {"month_days": 30, "paid_days": 30}, log=False)
    repo.db.execute("INSERT INTO import_history(company_id, file_name, file_type, rows_imported, result, imported_at)"
                    " VALUES (?,?,?,?,?,?)", (cid, "old.xlsx", "excel_history", 1, "imported", now_iso()))
    old = repo.import_history(cid)[0]
    s = repo.import_undo_summary(old["id"])
    assert s["legacy"] and [r["id"] for r in s["runs"]] == [hist_run] and s["employees"] == [new_emp]
    assert repo.delete_import(old["id"]) == {"months": 1, "rows": 0, "employees": 1}
    assert repo.get_run_or_none(other_run) and repo.get_run_or_none(hist_run) is None
    assert audit.verify_chain(repo.db) == (True, [])
    # an old import whose months were already deleted: only the history line goes
    repo.db.execute("INSERT INTO import_history(company_id, file_name, file_type, rows_imported, result, imported_at)"
                    " VALUES (?,?,?,?,?,?)", (cid, "gone.xlsx", "excel_history", 3, "imported",
                                              "2026-01-01 00:00:00"))
    gone = repo.import_history(cid)[0]
    assert repo.delete_import(gone["id"]) == {"months": 0, "rows": 0, "employees": 0}


def test_delete_package_import_allows_reimport(env):
    repo, cid, run_id = client_prepare(env)
    path = xs.client_submit(repo, env["client_kp"], run_id, env["dir"])
    ca = env["ca"].repo
    ca_run = xs.ca_import(ca, xs.ca_preview(ca, env["ca_kp"], path.read_bytes()), path.name)
    company = ca.get_run(ca_run)["company_id"]
    hist = ca.import_history(company)[0]
    assert hist["file_type"] == "payroll_package"
    assert any("duplicate" in w for w in xs.ca_preview(ca, env["ca_kp"], path.read_bytes()).warnings)
    assert ca.delete_import(hist["id"])["months"] >= 1
    assert ca.get_run_or_none(ca_run) is None
    pv = xs.ca_preview(ca, env["ca_kp"], path.read_bytes())
    assert not any("duplicate" in w for w in pv.warnings)
    assert xs.ca_import(ca, pv, path.name)

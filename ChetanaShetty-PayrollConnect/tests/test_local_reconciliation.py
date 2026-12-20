"""Local reconciliation with the client's and the CA's real salary workbooks.

These files are confidential and are NOT part of the repository. The tests are skipped when the files are absent.
Only counts and amounts are compared; no names, PANs or account numbers are printed.
Set PAYROLLCONNECT_WORKBOOKS to the folder holding the two workbooks (default: the capstone folder).
"""
import os
from decimal import Decimal
from pathlib import Path

import pytest

from core import column_mapping as cm
from core.money import D
from database.connection import Database
from import_export import excel_import as xi
from services import import_service
from services.auth import AuthService

FOLDER = Path(os.environ.get("PAYROLLCONNECT_WORKBOOKS",
                             Path(__file__).resolve().parents[3]))
CLIENT_XLSX = FOLDER / "Salary Payout 2026 sent by client.xlsx"
CA_XLS = FOLDER / "Salary Sheet working done by CA.xls"


@pytest.fixture()
def repo(tmp_path):
    db = Database(tmp_path / "recon.db")
    s = AuthService(db).create_admin("ca", "CA", "Recon@2026")
    s.repo.set_setting("app_role", "ca")
    cid = s.repo.save_company({"code": "RECON", "name": "Reconciliation (local)"})
    return s.repo, cid


@pytest.mark.skipif(not CLIENT_XLSX.exists(), reason="client workbook not available (confidential, not in repo)")
def test_client_sheet_recomputes_to_sheet_figures(repo):
    r, cid = repo
    sheet = next(s for s in xi.load_sheets(CLIENT_XLSX) if xi.detect_month(s.name))
    table = xi.find_table(sheet)
    sugg = cm.suggest_all(table.headers, None, table.groups)
    assert all(s.target for s in sugg if s.source), "every client heading must map automatically"
    mapping = {i: s.target for i, s in enumerate(sugg) if s.target}
    sy, mi = xi.detect_month(sheet.name)
    res = import_service.import_monthly(r, cid, table, mapping, sy, mi, CLIENT_XLSX, keep_tds=True)
    # the importer recomputes earned components from fixed salary x paid days / month days and warns on any
    # difference above Rs 1 against the sheet's own earned gross
    mismatches = [w for w in res.warnings if "vs recomputed" in w]
    assert res.rows == len(table.rows) and res.rows > 0
    assert not mismatches, f"{len(mismatches)} row(s) differ from the client's earned gross"
    records, _ = xi.apply_mapping(table, mapping)
    by_code = {x["emp_code"]: x for x in records}
    for row in r.run_rows(res.run_id):
        src = by_code[row["emp_code"]]
        if src.get("net_pay") is not None:
            assert abs(row["net_pay"] - D(src["net_pay"])) <= 1, "net pay differs from the client sheet"


@pytest.mark.skipif(not CA_XLS.exists(), reason="CA workbook not available (confidential, not in repo)")
def test_ca_workings_history_imports_completely(repo):
    r, cid = repo
    sheets = xi.load_sheets(CA_XLS)
    work = next(s for s in sheets if s.name.lower().startswith("work"))
    fy, records, _warnings = xi.read_workings_history(work)
    assert fy == 2026 and records
    res = import_service.import_workings_history(r, cid, work, 12, CA_XLS)
    assert res.rows == len(records)
    # every month's salary and TDS totals in the database equal the totals read from the sheet
    for m in sorted({x.month_index for x in records}):
        run = r.latest_run(cid, fy, m, ("historical",))
        rows = r.run_rows(run["id"])
        sheet_salary = sum((D(x.salary) for x in records if x.month_index == m), Decimal(0))
        sheet_tds = sum((D(x.tds) for x in records if x.month_index == m), Decimal(0))
        assert sum((x["fixed_other_allowance"] for x in rows), Decimal(0)) == sheet_salary
        assert sum((x["tds_normal"] for x in rows), Decimal(0)) == sheet_tds

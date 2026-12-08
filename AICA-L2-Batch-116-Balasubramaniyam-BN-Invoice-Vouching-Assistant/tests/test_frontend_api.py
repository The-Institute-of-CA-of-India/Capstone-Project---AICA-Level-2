"""Tests for status rules, GET /, GET /invoices, GET /export and POST /reset (no API usage)."""
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import db
import main
from checks import CHECKS, check_results, invoice_status

CLEAN = {
    "vendor_name": "Shree Vinayak Traders", "vendor_gstin": "29ABKFS4821L1ZM",
    "buyer_gstin": "29AAFCT6720J1Z0", "invoice_no": "SVT/26-27/0142",
    "invoice_date": "2026-04-18", "taxable_value": 44300.0, "cgst": 3033.0,
    "sgst": 3033.0, "igst": 0, "total": 50366.0, "description": "Stationery",
}
SUNDAY = dict(CLEAN, invoice_no="SVT/26-27/0150", invoice_date="2026-07-19")
IGST_WRONG = dict(CLEAN, invoice_no="SVT/26-27/0207", cgst=0, sgst=0, igst=6066.0)


# Status rules -------------------------------------------------------------- #
@pytest.mark.parametrize("codes, expected", [
    ([], "Passed"),
    (["SUNDAY_DATE"], "Review"),
    (["ROUND_TOTAL"], "Review"),
    (["SUNDAY_DATE", "ROUND_TOTAL"], "Review"),
    (["GSTIN_FORMAT"], "Flagged"),
    (["TOTAL_MISMATCH"], "Flagged"),
    (["TAX_TYPE"], "Flagged"),
    (["CGST_SGST_UNEQUAL"], "Flagged"),
    (["DUPLICATE"], "Flagged"),
    (["SUNDAY_DATE", "DUPLICATE"], "Flagged"),
])
def test_invoice_status(codes, expected):
    assert invoice_status([{"code": c, "message": ""} for c in codes]) == expected


def test_check_results_cover_every_check():
    results = check_results([{"code": "SUNDAY_DATE", "message": "Sunday"},
                             {"code": "TAX_TYPE", "message": "IGST"}])
    assert [r["code"] for r in results] == [c for c, _, _ in CHECKS]
    by_code = {r["code"]: r for r in results}
    assert by_code["SUNDAY_DATE"]["result"] == "Warning"
    assert by_code["TAX_TYPE"]["result"] == "Fail"
    assert by_code["TAX_TYPE"]["messages"] == ["IGST"]
    assert by_code["GSTIN_FORMAT"]["result"] == "Pass"


# Endpoints ----------------------------------------------------------------- #
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    by_name = {"clean": CLEAN, "sunday": SUNDAY, "igst": IGST_WRONG,
               "broken": ValueError("unreadable")}

    def fake_extract(file_bytes, media_type):
        result = by_name[file_bytes.decode()]
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(main, "extract_invoice", fake_extract)
    monkeypatch.setattr(main, "generate_remark", lambda fields, flags: "Remark.")
    with TestClient(main.app) as c:
        yield c


def upload(client, *names):
    files = [("files", (f"{n}.pdf", n.encode(), "application/pdf")) for n in names]
    assert client.post("/upload", files=files).status_code == 200


def test_index_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Demo uses synthetic data only. AI output is reviewed by the auditor." in r.text


def test_invoices_summary_and_statuses(client):
    upload(client, "clean", "sunday", "igst", "broken")
    data = client.get("/invoices").json()
    statuses = {i["filename"]: i["status"] for i in data["invoices"]}
    assert statuses == {"clean.pdf": "Passed", "sunday.pdf": "Review",
                        "igst.pdf": "Flagged", "broken.pdf": "Flagged"}
    assert data["summary"] == {"total": 4, "Passed": 1, "Review": 1, "Flagged": 2,
                               # failed extraction has no total and is excluded
                               "total_value": 3 * 50366.0}
    broken = next(i for i in data["invoices"] if i["filename"] == "broken.pdf")
    assert broken["status_detail"] == "extraction_error"
    assert {c["result"] for c in broken["checks"]} == {"Not run"}
    igst = next(i for i in data["invoices"] if i["filename"] == "igst.pdf")
    assert igst["audit_remark"] == "Remark."
    assert len(igst["checks"]) == len(CHECKS)


def test_export_workbook(client):
    upload(client, "clean", "igst", "broken")
    r = client.get("/export")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert "attachment" in r.headers["content-disposition"]

    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Summary", "Vouching Sheet"]
    ws = wb["Vouching Sheet"]
    headers = [c.value for c in ws[4]]
    for _, label, _ in CHECKS:
        assert label in headers
    rows = [dict(zip(headers, [c.value for c in row])) for row in ws.iter_rows(min_row=5)]
    assert [r["Status"] for r in rows] == ["Passed", "Flagged", "Flagged"]
    assert rows[1]["Tax type matches place of supply"] == "Fail"
    assert "TAX_TYPE" in rows[1]["Flags"] and rows[1]["Audit Remark"] == "Remark."
    assert rows[2]["Flags"].startswith("Extraction failed")


def test_export_empty_database(client):
    r = client.get("/export")
    assert r.status_code == 200
    assert load_workbook(BytesIO(r.content))["Vouching Sheet"].max_row == 4


def test_reset_clears_everything(client):
    upload(client, "clean", "igst")
    assert client.post("/reset").json() == {"status": "ok"}
    data = client.get("/invoices").json()
    assert data["invoices"] == [] and data["summary"]["total"] == 0
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM flags").fetchone()[0] == 0
    upload(client, "clean")  # ids restart and the old invoice is no longer a duplicate
    (inv,) = client.get("/invoices").json()["invoices"]
    assert inv["id"] == 1 and inv["status"] == "Passed"

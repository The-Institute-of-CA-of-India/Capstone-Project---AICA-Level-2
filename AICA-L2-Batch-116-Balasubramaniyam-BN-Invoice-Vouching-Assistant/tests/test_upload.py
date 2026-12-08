"""Tests for POST /upload with the Claude calls replaced by fakes (no API usage)."""
import pytest
from fastapi.testclient import TestClient

import db
import main

CLEAN = {
    "vendor_name": "Shree Vinayak Traders", "vendor_gstin": "29ABKFS4821L1ZM",
    "buyer_gstin": "29AAFCT6720J1Z0", "invoice_no": "SVT/26-27/0142",
    "invoice_date": "2026-04-18", "taxable_value": 44300.0, "cgst": 3033.0,
    "sgst": 3033.0, "igst": 0, "total": 50366.0, "description": "Stationery",
}
IGST_WRONG = dict(CLEAN, invoice_no="SVT/26-27/0207", cgst=0, sgst=0, igst=6066.0)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    with TestClient(main.app) as c:
        yield c


def fake_extractor(by_name: dict):
    def extract(file_bytes, media_type):
        result = by_name[file_bytes.decode()]
        if isinstance(result, Exception):
            raise result
        return result
    return extract


def post(client, *names):
    files = [("files", (f"{n}.pdf", n.encode(), "application/pdf")) for n in names]
    return client.post("/upload", files=files).json()


def test_flags_and_remark_stored(client, monkeypatch):
    remark_calls = []
    monkeypatch.setattr(main, "extract_invoice",
                        fake_extractor({"clean": CLEAN, "igst": IGST_WRONG}))
    monkeypatch.setattr(main, "generate_remark",
                        lambda fields, flags: remark_calls.append(flags) or "IGST on intra-state.")

    body = post(client, "clean", "igst")
    clean, igst = body["results"]

    assert clean["flags"] == [] and clean["audit_remark"] is None
    assert [f["code"] for f in igst["flags"]] == ["TAX_TYPE"]
    assert igst["audit_remark"] == "IGST on intra-state."
    assert len(remark_calls) == 1  # only the flagged invoice gets a Claude call

    with db.connect() as conn:
        rows = {r["filename"]: dict(r) for r in conn.execute("SELECT * FROM invoices")}
        stored = conn.execute("SELECT invoice_id, code FROM flags").fetchall()
    assert rows["clean.pdf"]["flag_count"] == 0
    assert rows["igst.pdf"]["flag_count"] == 1
    assert rows["igst.pdf"]["audit_remark"] == "IGST on intra-state."
    assert [tuple(r) for r in stored] == [(igst["id"], "TAX_TYPE")]


def test_duplicate_caught_within_same_upload(client, monkeypatch):
    monkeypatch.setattr(main, "extract_invoice", fake_extractor({"a": CLEAN, "b": CLEAN}))
    monkeypatch.setattr(main, "generate_remark", lambda fields, flags: "Duplicate.")
    first, second = post(client, "a", "b")["results"]
    assert first["flags"] == []
    assert [f["code"] for f in second["flags"]] == ["DUPLICATE"]


def test_duplicate_caught_across_uploads(client, monkeypatch):
    monkeypatch.setattr(main, "extract_invoice", fake_extractor({"a": CLEAN}))
    monkeypatch.setattr(main, "generate_remark", lambda fields, flags: "Duplicate.")
    post(client, "a")
    (again,) = post(client, "a")["results"]
    assert [f["code"] for f in again["flags"]] == ["DUPLICATE"]


def test_failed_extraction_is_not_checked_and_batch_continues(client, monkeypatch):
    monkeypatch.setattr(main, "extract_invoice", fake_extractor(
        {"bad": ValueError("unreadable"), "igst": IGST_WRONG}))
    monkeypatch.setattr(main, "generate_remark", lambda fields, flags: "ok")
    body = post(client, "bad", "igst")
    assert (body["extracted"], body["failed"]) == (1, 1)
    assert "flags" not in body["results"][0]
    assert body["results"][1]["flags"]


def test_remark_failure_keeps_flags(client, monkeypatch):
    def broken_remark(fields, flags):
        raise RuntimeError("API down")
    monkeypatch.setattr(main, "extract_invoice", fake_extractor({"igst": IGST_WRONG}))
    monkeypatch.setattr(main, "generate_remark", broken_remark)
    (result,) = post(client, "igst")["results"]
    assert result["flags"] and result["audit_remark"] is None
    assert "API down" in result["remark_error"]
    with db.connect() as conn:
        row = conn.execute("SELECT flag_count, remark_error FROM invoices").fetchone()
    assert row["flag_count"] == 1 and "API down" in row["remark_error"]

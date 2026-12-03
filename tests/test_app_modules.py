"""Data import, manual work and report – the layers around the reconciliation engine."""
import zipfile

import openpyxl
import pytest

from gstrecon import classic as C
from gstrecon import dataset as D
from gstrecon import manual as M
from gstrecon import recon as R
from gstrecon import report as REP
from gstrecon.gstin import validate_gstin


def test_gstin_and_amount_parsers():
    assert validate_gstin("27AAPFU0939F1ZV") == (True, "")
    assert C.validate_gstin("27AAPFU0939F1ZV") == "VALID" and C.validate_gstin("27AAPFU0939F1ZX") == "INVALID_CHECKSUM"
    assert C.parse_amount("1,23,456.78")["v"] == 12345678
    assert C.parse_amount("(500.00)")["v"] == -50000
    assert C.parse_amount("Rs. 100/-")["v"] == 10000
    assert C.parse_amount("1,000.00 Dr")["v"] == 100000
    assert C.parse_amount("-")["blank"] and C.parse_amount("N/A")["invalid"]
    assert C.number_to_paise(0.125) == 13 and C.number_to_paise(1.005) == 101    # Excel-style half-up
    assert C.fmt_money(12345678) == "1,23,456.78"
    assert C.fmt_date(C.parse_date("5-Apr-25")["v"]) == "05-04-2025"
    assert C.fmt_date(C.parse_date(45752)["v"]) == "05-04-2025"


def test_invoice_number_normalisation():
    S = C.full_settings({})
    assert C.norm_key("INV-000123", S) == C.norm_key("INV123", S)
    assert C.norm_key("2025/1", S) != C.norm_key("202/51", S)
    assert "1" in C.numeric_keys("ABC/001/2025-26", S)
    assert C.alpha_key("INV/001", S) != C.alpha_key("ABC/001", S)


def test_sheet_choice_and_ledger_mode(sides):
    T, G = sides
    assert G["portal"] and G["sheet"] == "B2B" and len(G["records"]) == 90
    assert T["sheet"] == "Purchase Register" and len(T["records"]) == 87
    assert len(T["excluded"]) == 1          # Grand Total line excluded and reported
    tax_cols = C.cols_of(T["map"]["taxable"])
    assert T["map"]["ledgerMode"] or len(tax_cols) >= 1
    counts = D.issue_summary(T["records"], T["excluded"])
    assert counts["EXCLUDED"] == 1 and counts["DUPLICATE"] >= 2


def test_tally_ledgerwise_taxable_is_sum_of_expense_ledgers():
    aoa = [["ABC Ltd"], ["Purchase Register"], [],
           ["Date", "Particulars", "Supplier Invoice No.", "GSTIN/UIN", "PURCHASE", "Labour Charges", "Consumable Materials",
            "INPUT CGST (9%)", "INPUT SGST (9%)", "Round Off", "TDS on Contract", "Gross Total"],
           [45760, "X Pvt Ltd", "A-1", "27AAPFU0939F1ZV", 1000, 500, 250, 157.5, 157.5, 0.0, 35, 2030],
           ["", "Grand Total", "", "", 1000, 500, 250, 157.5, 157.5, 0, 35, 2030]]
    labels = C.build_headers(aoa, 3)
    m = C.auto_map(labels, aoa, 3)
    assert m["ledgerMode"] and sorted(labels[c] for c in m["taxable"]) == ["Consumable Materials", "Labour Charges",
                                                                          "PURCHASE"]
    p = C.parse_records(aoa, 3, m, "T", {"labels": labels})
    r = p["records"][0]
    assert r["taxable"] == 175000 and r["cgst"] == 15750 and r["tds"] == 3500
    assert not any(i["code"] == "GROSS_MISMATCH" for i in r["issues"]) and len(p["excluded"]) == 1


def test_manual_link_unmatch_confirm_review(sides):
    T, G = sides
    w = M.new_work()
    res = R.run(T["records"], G["records"], {}, w)
    ex = next(r for r in res["rows"] if r["status"] == R.ST["EXACT"])
    M.unmatch(w, ex, "wrong")
    res = R.run(T["records"], G["records"], {}, w)
    assert res["recRow"][ex["t"][0]["id"]]["status"] == R.ST["ONLY_T"]
    assert res["recRow"][ex["g"][0]["id"]]["status"] == R.ST["ONLY_G"]
    # linking them again explicitly lifts the block
    M.link(w, ex["t"][0], [ex["g"][0]], "right after all", res["recRow"])
    res = R.run(T["records"], G["records"], {}, w)
    row = res["recRow"][ex["t"][0]["id"]]
    assert row["manual"] and row["method"] == "Manual link" and not w["forbidden"]
    # ambiguous lines can be resolved by linking a candidate
    amb = next(r for r in res["rows"] if r["status"] == R.ST["AMB"])
    base = (amb["t"] or amb["g"])[0]
    cand = res["byId"][amb["cands"][0]["id"]]
    M.link(w, base, [cand], "", res["recRow"])
    res = R.run(T["records"], G["records"], {}, w)
    assert res["recRow"][base["id"]]["manual"]
    # confirm a partially matched suggestion and review it
    part = next(r for r in res["rows"] if r["status"] == R.ST["PARTIAL"] and not r.get("manual"))
    M.confirm(w, part, "ok")
    res = R.run(T["records"], G["records"], {}, w)
    conf = res["recRow"][part["t"][0]["id"]]
    assert conf["manual"] and "confirmed" in conf["method"] and conf["reviewed"]
    acts = [a["action"] for a in w["audit"]]
    assert acts == ["UNMATCH", "MANUAL LINK", "MANUAL LINK", "CONFIRM MATCH"] or "AUTO MATCH OVERRIDDEN" in acts
    # every record still appears in exactly one line
    seen = [r["id"] for row in res["rows"] for r in row["t"] + row["g"]]
    assert len(seen) == len(set(seen)) == len(T["records"]) + len(G["records"])


def test_smart_find(sides):
    T, G = sides
    res = R.run(T["records"], G["records"], {}, M.new_work())
    S = res["settings"]
    g = next(r for r in res["G"] if r["inv"] == "INV123")
    assert M.smart_find(g, "INV-000123", S) in ("normalised", "numeric")
    assert M.smart_find(g, C.fmt_money(g["taxable"]), S) == "amount"
    assert M.smart_find(g, g["gstin"][:8], S) == "party"
    assert M.smart_find(g, "ZZZ-NOPE-999", S) == ""


def test_persistence(db):
    w = M.new_work()
    w["links"].append({"id": "L1", "t": ["T5"], "g": ["G7"], "remark": "r", "ts": "x"})
    M.save(db, 3, "2025-26", w)
    assert M.load(db, 3, "2025-26")["links"][0]["remark"] == "r"
    assert M.load(db, 3, "2024-25")["links"] == []


def test_report_workbook(sides, tmp_path):
    T, G = sides
    w = M.new_work()
    res = R.run(T["records"], G["records"], {}, w)
    M.set_review(w, res["rows"][0], True, "checked")
    res = R.run(T["records"], G["records"], {}, w)
    p = REP.save_report(res, {"client_name": "Demo", "gstin": "27AAPFU0939F1ZV", "fy": "2025-26"}, w,
                        tmp_path / "r.xlsx")
    wb = openpyxl.load_workbook(p)
    assert wb.sheetnames == ["Summary", "All Reconciliation", "Exact Matches", "Invoice Format Matches",
                             "Tax Differences", "Partially Matched", "Only in Tally", "Only in GSTR-8A", "Duplicates",
                             "Ambiguous Matches", "RCM Invoices", "Manual Adjustments", "Accepted Differences",
                             "Manual Lines", "Data Validation"]
    ws = wb["All Reconciliation"]
    assert [c.value for c in ws[4]][:5] == ["Sr. No.", "GSTIN", "Supplier Name", "Tally Invoice Number",
                                           "GSTR-8A Invoice Number"]
    assert ws.max_row == 4 + len(res["rows"]) + 1 and ws.cell(ws.max_row, 1).value == "TOTAL"
    assert ws.title and wb["Exact Matches"]["A1"].value == "Exact Matches (57)"
    assert wb["Manual Adjustments"].max_row >= 5
    with pytest.raises(FileExistsError):
        REP.save_report(res, {}, w, p)


def test_revised_difference_after_confirming_tax_differences(sides, tmp_path):
    T, G = sides
    w = M.new_work()
    res = R.run(T["records"], G["records"], {}, w)
    before = R.revised_differences(res["rows"])
    fin = res["summary"]["fin"]
    assert all(before["total"][h] == fin[h]["t"] - fin[h]["g"] for h in R.HEADS)
    assert before["accepted"]["n"] == 0 and before["revised"]["taxable"] == before["total"]["taxable"]
    taxdiff = [r for r in res["rows"] if r["status"] == R.ST["TAXDIFF"]]
    assert taxdiff
    expect_tax = sum(r["diffs"][h] for r in taxdiff for h in ("igst", "cgst", "sgst"))
    expect_taxable = sum(r["diffs"]["taxable"] for r in taxdiff)
    for r in taxdiff:
        M.confirm(w, r, "accepted – supplier charged differently")
    res = R.run(T["records"], G["records"], {}, w)
    after = R.revised_differences(res["rows"])
    assert after["total"] == {**before["total"]}           # the total difference itself does not change
    assert after["accepted"]["n"] == len(taxdiff)
    assert after["accepted"]["tax"] == expect_tax and after["accepted"]["taxable"] == expect_taxable
    assert after["revised"]["tax"] == before["revised"]["tax"] - expect_tax
    assert after["revised"]["taxable"] == before["revised"]["taxable"] - expect_taxable
    parts = ("open_matched", "open_only_t", "open_only_g", "open_other")
    for h in R.HEADS + ("tax",):
        assert sum(after[k][h] for k in parts) == after["revised"][h]
    # the Excel report carries the revised block and the list of accepted lines
    p = REP.save_report(res, {"client_name": "Demo"}, w, tmp_path / "rev.xlsx")
    wb = openpyxl.load_workbook(p)
    ws = wb["Summary"]
    labels = {ws.cell(i, 1).value: i for i in range(1, ws.max_row + 1)}
    rb = labels[R.REVISED_LINES[1][1]]
    rc = labels[R.REVISED_LINES[2][1]]
    assert ws.cell(rb, 2).value == len(taxdiff) and abs(ws.cell(rb, 3).value - expect_taxable / 100) < 1e-6
    assert str(ws.cell(rc, 3).value).startswith("=C")      # C = A − B as a formula
    assert wb["Accepted Differences"].max_row == 4 + len(taxdiff) + 1


def test_csv_and_zip_safety(tmp_path):
    csv = ("Purchase Register\nGSTIN/UIN,Particulars,Supplier Invoice No.,Supplier Invoice Date,Taxable Value,IGST\n"
           "27AAPFU0939F1ZV,Foo,A/1,01-05-2025,\"1,000.00\",180\n").encode()
    f = D.apply_mapping(D.new_file(csv, "r.csv", "T"))
    r = f["records"][0]
    assert r["inv"] == "A/1" and r["taxable"] == 100000 and r["igst"] == 18000 and C.fmt_date(r["date"]) == "01-05-2025"
    z = tmp_path / "bad.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../../evil.txt", "x")
    with pytest.raises(ValueError):
        D.safe_extract_zip(z, tmp_path / "out")

"""Tally Journal Register: party columns kept out of taxable value, non-purchase journals left out."""
import io
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from gstrecon import classic as C
from gstrecon import dataset as D
from gstrecon import manual as M
from gstrecon import recon as R

SAMPLES = Path(__file__).parents[1] / "sample_data"


def load_journal(data: bytes, name="j.xlsx"):
    f = D.new_file(data, name, "T")
    D.apply_mapping(f, id_prefix="J1:")
    check = D.journal_fix_map(f)
    D.apply_mapping(f, keep_map=True, id_prefix="J1:")
    D.journal_filter(f)
    return f, check


def variant(style: str) -> bytes:
    """Sample journal with credits shown as negative numbers, as 'Cr' text, or as plain positive numbers."""
    wb = load_workbook(SAMPLES / "Sample_Tally_Journal_Register.xlsx")
    ws = wb.active
    for row in ws.iter_rows(min_row=6):
        for c in row[7:]:
            if isinstance(c.value, (int, float)) and c.value < 0:
                c.value = {"neg": c.value, "cr": f"{abs(c.value):,.2f} Cr", "pos": abs(c.value)}[style]
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.mark.parametrize("style", ["neg", "cr"])
def test_party_columns_excluded_when_credits_are_marked(style):
    f, check = load_journal(variant(style))
    kinds = {x["label"]: x["kind"] for x in check}
    assert kinds["Horizon Textiles"] == kinds["Speedway Transport (GTA)"] == "party"
    assert kinds["Freight Inward"] == kinds["Rent"] == "taxable"
    by_inv = {r["inv"]: r for r in f["records"]}
    assert by_inv["GTA/102"]["taxable"] == 1800000 and by_inv["HT/5590"]["taxable"] == 9600000
    assert by_inv["SA/2025/44"]["taxable"] == 2000000 and by_inv["SA/2025/44"]["cgst"] == 180000
    assert C.fmt_date(by_inv["EOS-610"]["date"]) == "28-07-2025"          # reference (bill) date, not voucher date
    assert f["journalDropped"] == 2 and all(r["journal"] for r in f["records"])   # depreciation & salary left out


def test_plain_positive_credits_use_balancing_and_flag_the_rest():
    f, check = load_journal(variant("pos"))
    kinds = {x["label"]: x["kind"] for x in check}
    # entries with GST: the party column balances the entry (= expense + GST - TDS) -> recognised
    assert kinds["Horizon Textiles"] == kinds["Sharma & Associates"] == kinds["Kumar Properties"] == "party"
    by_inv = {r["inv"]: r for r in f["records"]}
    assert by_inv["HT/5590"]["taxable"] == 9600000 and by_inv["SA/2025/44"]["taxable"] == 2000000
    # an entry without GST (RCM freight) cannot be decided from amounts alone -> flagged, not guessed
    assert kinds["Speedway Transport (GTA)"] == "unclear" or kinds["Freight Inward"] == "unclear"


def test_journal_entries_reconcile_with_purchase_register():
    T = D.apply_mapping(D.new_file((SAMPLES / "Sample_Tally_Purchase_Register.xlsx").read_bytes(), "t.xlsx", "T"))
    G = D.apply_mapping(D.new_file((SAMPLES / "Sample_GSTR-8A.xlsx").read_bytes(), "g.xlsx", "G"))
    J, _ = load_journal((SAMPLES / "Sample_Tally_Journal_Register.xlsx").read_bytes())
    before = R.run(T["records"], G["records"], {}, M.new_work())["summary"]["counts"]
    res = R.run(T["records"] + J["records"], G["records"], {}, M.new_work())
    after = res["summary"]["counts"]
    assert before["ONLY IN GSTR-8A"] - after["ONLY IN GSTR-8A"] == 3
    assert after["EXACT MATCH"] == before["EXACT MATCH"] + 3
    ids = {r["id"] for r in T["records"] + J["records"]}
    assert len(ids) == len(T["records"]) + len(J["records"])                   # journal ids never clash
    journal_lines = [r for r in res["rows"] if any(x.get("journal") for x in r["t"])]
    assert len(journal_lines) == 5
    assert "Journal voucher" in R.row_record(journal_lines[0], 0)["Matching Explanation / Audit Note"]

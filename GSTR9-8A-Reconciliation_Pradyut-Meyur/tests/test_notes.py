"""Debit / Credit Note registers checked against the GSTR-8A CDNR sheet and GSTIN presence."""
from pathlib import Path

import openpyxl

from gstrecon import dataset as D
from gstrecon import manual as M
from gstrecon import notes as N
from gstrecon import recon as R
from gstrecon import report as REP

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"


def _load(name, src):
    p = SAMPLES / name
    f = D.apply_mapping(D.new_file(p.read_bytes(), p.name, "T"), abs_amounts=True, id_prefix=src)
    N.fix_map(f)
    return D.apply_mapping(f, keep_map=True, abs_amounts=True, id_prefix=src)


def _run():
    dn = _load("Sample_Tally_Debit_Note_Register.xlsx", "D1:")
    cn = _load("Sample_Tally_Credit_Note_Register.xlsx", "C1:")
    g = D.apply_mapping(D.new_file((SAMPLES / "Sample_GSTR-8A.xlsx").read_bytes(), "Sample_GSTR-8A.xlsx", "G"))
    return dn, cn, g, N.check([dn], [cn], g, g["records"])


def test_mapping_of_tally_note_registers():
    dn, cn, _, _ = _run()
    lab = lambda f, k: [f["labels"][c] for c in D.C.cols_of(f["map"].get(k, -1))]
    assert lab(dn, "taxable") == ["PURCHASE", "SALES"] and lab(dn, "tds") == ["TDS ON PURCHASE (194Q)"]
    assert lab(cn, "taxable") == ["RENT", "SALES", "Discount Allowed"]
    # a sales ledger called CENTRAL SALE must never be taken as CGST
    f = {"labels": ["Date", "GSTIN/UIN", "CENTRAL SALE", "IGST (18%) OUT PUT"], "hdrIdx": 0, "sheet": "s",
         "sheets": [{"name": "s", "aoa": [["Date", "GSTIN/UIN", "CENTRAL SALE", "IGST (18%) OUT PUT"],
                                         ["01-05-2025", "09AABCT6370L1ZW", 1000, 180]]}],
         "map": {"date": 0, "gstin": 1, "cgst": 2, "igst": 3, "taxable": -1}}
    m = N.fix_map(f)
    assert m["cgst"] == -1 and m["taxable"] == 2 and m["igst"] == 3


def test_8a_cdnr_notes_are_read_with_type():
    _, _, g, _ = _run()
    notes = N.parse_8a_notes(g)
    assert len(notes) == 5
    assert {n["inv"]: n["type"] for n in notes}["GRL-DN-1"] == "D"
    assert {n["inv"]: n["taxable"] for n in notes}["HT/CN/90"] == 800000


def test_note_statuses():
    _, _, _, res = _run()
    by = {(ln["src"], (ln["t"] or ln["g"])["inv"]): ln for ln in res["rows"]}
    assert by[("D", "DN/01/2025-26")]["status"] == N.ST["AMT"]          # supplier credit note, same amounts
    assert by[("D", "BEL-CN-07")]["status"] == N.ST["NO"]               # same note number, other format
    assert by[("D", "DN/03/2025-26")]["status"] == N.ST["DIFF"]         # tax differs by Rs 60
    assert by[("D", "DN/04/2025-26")]["status"] == N.ST["NOT_G"] and by[("D", "DN/04/2025-26")]["in8a"]
    assert by[("D", "DN/05/2025-26")]["status"] == N.ST["NOT_X"] and not by[("D", "DN/05/2025-26")]["in8a"]
    assert by[("D", "DN/06/2025-26")]["status"] == N.ST["NOGST"]        # TDS only
    assert by[("D", "DN/07/2025-26")]["status"] == N.ST["SALES"] and by[("D", "DN/07/2025-26")]["in8a"]
    assert by[("C", "CN/01/2025-26")]["status"] == N.ST["AMT"]          # supplier's debit note
    assert by[("C", "CN/01/2025-26")]["g"]["type"] == "D"
    assert by[("C", "CN/02/2025-26")]["status"] == N.ST["SALES"]
    assert by[("G", "HT/CN/90")]["status"] == N.ST["ONLY_G"]
    assert res["counts"][N.ST["ONLY_G"]] == 1 and res["n_d"] == 7 and res["n_c"] == 3


def test_note_types_are_not_crossed():
    """Our debit note must not be matched to a supplier's DEBIT note."""
    dn, _, g, _ = _run()
    res = N.check([], [dn], g, g["records"])     # pretend the debit notes were credit notes
    by = {ln["t"]["inv"]: ln for ln in res["rows"] if ln["t"]}
    assert by["DN/01/2025-26"]["status"] == N.ST["NOT_G"]


def test_report_has_notes_sheet(tmp_path):
    dn, cn, g, nres = _run()
    T = D.apply_mapping(D.new_file((SAMPLES / "Sample_Tally_Purchase_Register.xlsx").read_bytes(), "t.xlsx", "T"))
    res = R.run(T["records"], g["records"], {}, M.new_work())
    res["notes"] = nres
    p = REP.save_report(res, {"client_name": "Demo"}, M.new_work(), tmp_path / "n.xlsx")
    wb = openpyxl.load_workbook(p)
    ws = wb["Debit-Credit Notes"]
    assert [c.value for c in ws[4]][:5] == N.COLUMNS[:5]
    assert ws.max_row == 4 + len(nres["rows"]) + 1
    summ = [c.value for c in wb["Summary"]["A"]]
    assert "Debit / Credit Note registers vs GSTR-8A" in summ and N.ST["ONLY_G"] in summ

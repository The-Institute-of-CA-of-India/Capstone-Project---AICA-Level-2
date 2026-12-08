"""Unit tests for every check in checks.py. No API calls."""
import json
from pathlib import Path

import pytest

from checks import (
    check_cgst_equals_sgst,
    check_duplicate,
    check_gstin_format,
    check_round_total,
    check_sunday,
    check_tax_type,
    check_total,
    run_checks,
)

KA_VENDOR = "29ABKFS4821L1ZM"
KA_BUYER = "29AAFCT6720J1Z0"
TS_VENDOR = "36AAJFD5527M1Z2"


def intra(**overrides) -> dict:
    """A clean intra-state (Karnataka -> Karnataka) invoice."""
    inv = {
        "vendor_name": "Shree Vinayak Traders", "vendor_gstin": KA_VENDOR,
        "buyer_gstin": KA_BUYER, "invoice_no": "SVT/26-27/0142",
        "invoice_date": "2026-04-18",  # Saturday
        "taxable_value": 44300.00, "cgst": 3033.00, "sgst": 3033.00, "igst": 0,
        "total": 50366.00, "description": "Stationery",
    }
    inv.update(overrides)
    return inv


def inter(**overrides) -> dict:
    """A clean inter-state (Telangana -> Karnataka) invoice."""
    inv = intra(vendor_gstin=TS_VENDOR, vendor_name="Deccan Packaging Industries",
                invoice_no="DPI/26-27/1027", taxable_value=100000.00,
                cgst=0, sgst=0, igst=18000.00, total=118000.50)
    inv.update(overrides)
    return inv


def codes(flags) -> list[str]:
    return [f.code for f in flags]


# 1. GSTIN format ------------------------------------------------------------ #
class TestGstinFormat:
    def test_valid_gstins_pass(self):
        assert check_gstin_format(intra()) == []

    def test_lowercase_and_spaces_are_normalised(self):
        assert check_gstin_format(intra(vendor_gstin=f"  {KA_VENDOR.lower()} ")) == []

    @pytest.mark.parametrize("bad", [
        "29ABKFS4821L1Z",     # 14 characters
        "29ABKFS4821L1ZMX",   # 16 characters
        "2AABKFS4821L1ZM",    # state code not two digits
        "29ABKF54821L1ZM",    # digit inside the PAN letters
        "29ABKFS4821L0ZM",    # entity number 0 not allowed
        "29ABKFS4821L1XM",    # 14th character must be Z
        "29ABKFS4821L1Z-",    # bad check character
    ])
    def test_malformed_vendor_gstin_flagged(self, bad):
        flags = check_gstin_format(intra(vendor_gstin=bad))
        assert codes(flags) == ["GSTIN_FORMAT"]
        assert "Vendor" in flags[0].message

    def test_malformed_buyer_gstin_flagged(self):
        flags = check_gstin_format(intra(buyer_gstin="29AAFCT6720J1Z"))
        assert codes(flags) == ["GSTIN_FORMAT"]
        assert "Buyer" in flags[0].message

    @pytest.mark.parametrize("missing", ["", None])
    def test_missing_gstin_flagged(self, missing):
        assert codes(check_gstin_format(intra(vendor_gstin=missing))) == ["GSTIN_FORMAT"]

    def test_wrong_check_digit_flagged(self):
        # Right format, wrong 15th character: the correct checksum is M
        wrong = KA_VENDOR[:-1] + "N"
        flags = check_gstin_format(intra(vendor_gstin=wrong))
        assert codes(flags) == ["GSTIN_FORMAT"]
        assert "checksum" in flags[0].message

    def test_wrong_buyer_check_digit_flagged(self):
        flags = check_gstin_format(intra(buyer_gstin=KA_BUYER[:-1] + "1"))
        assert codes(flags) == ["GSTIN_FORMAT"]
        assert "Buyer" in flags[0].message and "checksum" in flags[0].message

    def test_both_bad_gives_two_flags(self):
        assert len(check_gstin_format(intra(vendor_gstin="X", buyer_gstin="Y"))) == 2


# 2. Total reconciliation ---------------------------------------------------- #
class TestTotal:
    def test_exact_total_passes(self):
        assert check_total(intra()) is None

    def test_within_one_rupee_passes(self):
        assert check_total(intra(total=50366.99)) is None
        assert check_total(intra(total=50365.00)) is None

    def test_more_than_one_rupee_off_flagged(self):
        flag = check_total(intra(total=50367.50))
        assert flag.code == "TOTAL_MISMATCH"
        assert "+1.50" in flag.message

    def test_igst_counted_in_total(self):
        assert check_total(inter()) is None
        assert check_total(inter(total=118900.50)).code == "TOTAL_MISMATCH"

    def test_missing_total_flagged(self):
        assert check_total(intra(total=None)).code == "TOTAL_MISMATCH"


# 3. Tax type vs place of supply -------------------------------------------- #
class TestTaxType:
    def test_intra_state_with_cgst_sgst_passes(self):
        assert check_tax_type(intra()) is None

    def test_inter_state_with_igst_passes(self):
        assert check_tax_type(inter()) is None

    def test_intra_state_with_igst_flagged(self):
        flag = check_tax_type(intra(cgst=0, sgst=0, igst=6066.00))
        assert flag.code == "TAX_TYPE"
        assert "Intra-state" in flag.message

    def test_intra_state_with_both_taxes_flagged(self):
        assert check_tax_type(intra(igst=100.00)).code == "TAX_TYPE"

    def test_intra_state_with_no_tax_flagged(self):
        assert check_tax_type(intra(cgst=0, sgst=0, igst=0)).code == "TAX_TYPE"

    def test_inter_state_with_cgst_sgst_flagged(self):
        flag = check_tax_type(inter(cgst=9000.00, sgst=9000.00, igst=0))
        assert flag.code == "TAX_TYPE"
        assert "Inter-state" in flag.message

    def test_inter_state_with_no_tax_flagged(self):
        assert check_tax_type(inter(igst=0)).code == "TAX_TYPE"

    def test_unreadable_state_code_skipped(self):
        assert check_tax_type(intra(vendor_gstin="")) is None


# 4. CGST = SGST ------------------------------------------------------------- #
class TestCgstEqualsSgst:
    def test_equal_passes(self):
        assert check_cgst_equals_sgst(intra()) is None

    def test_both_zero_passes(self):
        assert check_cgst_equals_sgst(inter()) is None

    def test_unequal_flagged(self):
        assert check_cgst_equals_sgst(intra(sgst=3034.00)).code == "CGST_SGST_UNEQUAL"

    def test_one_paisa_difference_flagged(self):
        assert check_cgst_equals_sgst(intra(sgst=3033.01)).code == "CGST_SGST_UNEQUAL"


# 5. Duplicate vendor GSTIN + invoice no. ----------------------------------- #
class TestDuplicate:
    EXISTING = [{"id": 5, "vendor_gstin": KA_VENDOR, "invoice_no": "SVT/26-27/0142"}]

    def test_no_earlier_invoices_passes(self):
        assert check_duplicate(intra(), []) is None

    def test_same_vendor_same_number_flagged(self):
        flag = check_duplicate(intra(), self.EXISTING)
        assert flag.code == "DUPLICATE"
        assert "#5" in flag.message

    def test_match_ignores_case_and_spaces(self):
        assert check_duplicate(intra(invoice_no=" svt/26-27/0142 "), self.EXISTING)

    def test_same_number_different_vendor_passes(self):
        assert check_duplicate(intra(vendor_gstin=TS_VENDOR), self.EXISTING) is None

    def test_same_vendor_different_number_passes(self):
        assert check_duplicate(intra(invoice_no="SVT/26-27/0143"), self.EXISTING) is None

    def test_missing_invoice_no_skipped(self):
        assert check_duplicate(intra(invoice_no=""), self.EXISTING) is None


# 6. Sunday date ------------------------------------------------------------- #
class TestSunday:
    @pytest.mark.parametrize("weekday_date", [
        "2026-07-13", "2026-07-14", "2026-07-15", "2026-07-16",
        "2026-07-17", "2026-07-18",  # Mon-Sat
    ])
    def test_weekdays_pass(self, weekday_date):
        assert check_sunday(intra(invoice_date=weekday_date)) is None

    def test_sunday_flagged(self):
        flag = check_sunday(intra(invoice_date="2026-07-19"))
        assert flag.code == "SUNDAY_DATE"
        assert "19-07-2026" in flag.message

    @pytest.mark.parametrize("bad", ["19/07/2026", "", None])
    def test_unreadable_date_flagged(self, bad):
        assert check_sunday(intra(invoice_date=bad)).code == "SUNDAY_DATE"


# 7. Round-figure total ------------------------------------------------------ #
class TestRoundTotal:
    @pytest.mark.parametrize("total", [50366.00, 50000.50, 999.00, 1500.00])
    def test_non_round_totals_pass(self, total):
        assert check_round_total(intra(total=total)) is None

    @pytest.mark.parametrize("total", [1000.00, 50000.00, 200000])
    def test_round_totals_flagged(self, total):
        assert check_round_total(intra(total=total)).code == "ROUND_TOTAL"

    @pytest.mark.parametrize("total", [None, 0])
    def test_missing_or_zero_total_skipped(self, total):
        assert check_round_total(intra(total=total)) is None


# run_checks ----------------------------------------------------------------- #
def test_clean_invoice_has_no_flags():
    assert run_checks(intra()) == []


def test_run_checks_collects_several_flags():
    inv = intra(cgst=0, sgst=0, igst=6066.00, total=60000.00,
                invoice_date="2026-07-19", vendor_gstin="29ABKFS4821L1Z")
    # The malformed GSTIN still has a readable state code, so TAX_TYPE is caught too
    assert set(codes(run_checks(inv))) == {
        "GSTIN_FORMAT", "TOTAL_MISMATCH", "TAX_TYPE", "SUNDAY_DATE", "ROUND_TOTAL"}


# The 12 sample invoices ----------------------------------------------------- #
ANSWER_KEY = Path(__file__).parent.parent / "sample_answer_key.json"


@pytest.mark.skipif(not ANSWER_KEY.exists(), reason="run make_samples.py first")
def test_sample_invoices():
    """Run all checks over the sample answer key in upload order."""
    seen, found = [], {}
    for i, row in enumerate(json.loads(ANSWER_KEY.read_text(encoding="utf-8")), 1):
        inv = dict(row, total=row["printed_total"], buyer_gstin=KA_BUYER)
        found[row["file"]] = set(codes(run_checks(inv, seen)))
        seen.append({"id": i, **inv})

    assert found["INV_09.pdf"] == {"TOTAL_MISMATCH"}
    assert found["INV_10.pdf"] == {"TAX_TYPE"}
    assert found["INV_11.pdf"] == {"DUPLICATE"}
    assert found["INV_06.pdf"] == {"SUNDAY_DATE"}  # genuinely dated on a Sunday
    # INV_12's GSTIN has a valid format but a wrong check character
    assert found["INV_12.pdf"] == {"GSTIN_FORMAT"}
    for f in ["INV_01.pdf", "INV_02.pdf", "INV_03.pdf", "INV_04.pdf",
              "INV_05.pdf", "INV_07.pdf", "INV_08.pdf"]:
        assert found[f] == set(), f

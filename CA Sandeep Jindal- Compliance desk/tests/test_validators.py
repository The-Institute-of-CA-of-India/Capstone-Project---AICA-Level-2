"""Checks for PAN / GSTIN / email / mobile validation. All numbers here are made up."""
from app import validators as v


def make_gstin(first14):
    """Build a GSTIN with the correct check character (for test data only)."""
    return first14 + v.gstin_check_char(first14)


def test_pan_format():
    assert v.is_valid_pan("ABCDE1234F")
    assert v.is_valid_pan(" abcde1234f ")          # spaces and lower case are tolerated
    assert not v.is_valid_pan("ABCD1234F")         # too short
    assert not v.is_valid_pan("ABCDE12345")        # last character must be a letter
    assert not v.is_valid_pan("")


def test_gstin_with_correct_check_digit():
    gstin = make_gstin("27ABCDE1234F1Z")
    assert v.is_valid_gstin(gstin)
    assert v.gstin_matches_pan(gstin, "ABCDE1234F")


def test_gstin_with_wrong_check_digit():
    good = make_gstin("27ABCDE1234F1Z")
    wrong_last = "0" if good[-1] != "0" else "1"
    assert not v.is_valid_gstin(good[:-1] + wrong_last)


def test_gstin_bad_shapes():
    assert not v.is_valid_gstin(make_gstin("27ABCDE1234F1X"))  # 14th character must be Z
    assert not v.is_valid_gstin(make_gstin("40ABCDE1234F1Z"))  # no state code 40
    assert not v.is_valid_gstin("27ABCDE1234F1Z")              # only 14 characters


def test_email_mobile_frn_time():
    assert v.is_valid_email("neha@example.com")
    assert not v.is_valid_email("neha@example")
    assert v.normalise_mobile("98765 43210") == "9876543210"
    assert v.normalise_mobile("+91-98765-43210") == "919876543210"
    assert v.normalise_mobile("12345") is None
    assert v.is_valid_frn("012345C") and not v.is_valid_frn("12345C")
    assert v.is_valid_time("20:00") and not v.is_valid_time("25:00")

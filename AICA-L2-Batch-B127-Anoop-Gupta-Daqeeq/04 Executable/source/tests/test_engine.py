"""Unit tests for the core rules.  Run:  python -m pytest -q"""

import socket
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fawtara_readiness import normalise as nz  # noqa: E402
from fawtara_readiness.checks import prepare, record_checks  # noqa: E402
from fawtara_readiness.duplicates import find_duplicates  # noqa: E402
from fawtara_readiness.loader import CANONICAL_FIELDS, suggest_mapping  # noqa: E402
from fawtara_readiness.security import NetworkBlockedError, Pseudonymiser, mask_identifier, offline_guard  # noqa: E402


def frame(rows):
    base = {f: "" for f in CANONICAL_FIELDS}
    df = pd.DataFrame([{**base, **r} for r in rows])
    df.insert(0, "record_id", [f"R{i + 1:06d}" for i in range(len(df))])
    return prepare(df, "2026-11-25")


def codes(rows):
    return {(f["record_id"], f["code"]) for f in record_checks(frame(rows))}


GOOD = dict(entity="E1", customer_code="C1", name_en="Al Noor Steel LLC", name_ar="شركة النور للصلب",
            vatin="OM1100012379", cr_number="1234567", party_type="B2B", country="OM",
            governorate="Muscat", city="Seeb", address="Way 1", address_line2="Al Hail, Block 245",
            address_line3="PO Box 410", zone="MO", postal_code="111",
            phone="+968 92345678", email="ap@alnoor.om", last_txn_date="2026-10-01", status="Active")


def test_clean_record_has_no_findings():
    assert codes([GOOD]) == set()


@pytest.mark.parametrize("vatin,code", [
    ("", "VAT-01"), ("OM110001237", "VAT-02"), ("OM0000000000", "VAT-03"),
    ("om 1100 012379", "VAT-06"), ("OM110001237X", "VAT-02"), ("OM11000123799", "VAT-02"),
])
def test_vatin_rules(vatin, code):
    """IBR-003-OM: OM followed by exactly 10 digits."""
    found = {c for _, c in codes([{**GOOD, "vatin": vatin}])}
    assert code in found


def test_unregistered_business_does_not_need_vatin():
    assert ("R000001", "VAT-01") not in codes([{**GOOD, "vatin": "", "party_type": "Unregistered Business"}])


def test_government_body_flagged_when_classified_b2b():
    assert ("R000001", "CLS-03") in codes([{**GOOD, "name_en": "Ministry of Health", "vatin": "", "party_type": "Corporate"}])


def test_governorate_aliases():
    assert nz.governorate("Salalah") == "Dhofar"
    assert nz.governorate("شمال الباطنة") == "Al Batinah North"
    assert nz.governorate("Gulf") == ""


def test_dormant_flag():
    assert ("R000001", "LIF-01") in codes([{**GOOD, "last_txn_date": "2019-01-01"}])


def test_exact_and_numbered_branch_duplicates():
    p = frame([
        {**GOOD, "customer_code": "C1"},
        {**GOOD, "customer_code": "C2", "name_en": "AL NOOR STEEL L.L.C."},
        {**GOOD, "customer_code": "C3", "name_en": "Ministry of Health - Office 301", "vatin": "", "party_type": "B2G"},
        {**GOOD, "customer_code": "C4", "name_en": "Ministry of Health - Office 307", "vatin": "", "party_type": "B2G"},
    ])
    findings, _ = find_duplicates(p)
    got = {(f["record_id"], f["code"]) for f in findings}
    assert ("R000001", "DUP-01") in got and ("R000002", "DUP-01") in got
    assert not any(r in ("R000003", "R000004") for r, c in got if c.startswith("DUP"))


def test_vatin_shared_by_different_names():
    p = frame([GOOD, {**GOOD, "customer_code": "C9", "name_en": "Desert Pharma SPC", "entity": "E2"}])
    findings, _ = find_duplicates(p)
    assert {f["code"] for f in findings} >= {"VAT-05"}


def test_tally_and_zoho_headers_map():
    m = suggest_mapping(["Ledger Name", "VAT TIN", "Registration Type", "State", "Mobile No"])
    assert m["name_en"] == "Ledger Name" and m["vatin"] == "VAT TIN" and m["governorate"] == "State"
    z = suggest_mapping(["Display Name", "Tax Registration Number", "VAT Treatment", "Billing City"])
    assert z["name_en"] == "Display Name" and z["vatin"] == "Tax Registration Number" and z["city"] == "Billing City"


def test_offline_guard_blocks_network():
    with offline_guard():
        with pytest.raises(NetworkBlockedError):
            socket.create_connection(("example.com", 443), timeout=1)


def test_masking_is_stable_and_irreversible():
    ps = Pseudonymiser(b"k" * 32)
    assert ps.token("Al Noor Steel LLC", "NAME") == ps.token("al noor steel llc ", "NAME")
    assert "Noor" not in ps.token("Al Noor Steel LLC", "NAME")
    assert mask_identifier("OM1100012379") == "OM******2379"


# ---- v0.5: auto-fix, history, Arabic translation
from fawtara_readiness.arabic import translate_name  # noqa: E402
from fawtara_readiness.autofix import corrected_master, erp_update_rows, propose_fixes  # noqa: E402
from fawtara_readiness import history  # noqa: E402
from fawtara_readiness.scoring import enrich_findings, score_records  # noqa: E402


def _pipeline(rows):
    p = frame(rows)
    f = enrich_findings(record_checks(p) + find_duplicates(p)[0])
    return p, f, score_records(p, f)


def test_autofix_proposes_and_applies_vatin_and_spacing():
    p, f, r = _pipeline([{**GOOD, "vatin": "om 1100 012379", "name_en": "Al Noor  Steel LLC "}])
    fx = propose_fixes(p, f, r)
    assert set(fx["rule"]) >= {"VATIN formatting (VAT-06)", "Name spacing (NAM-03)"}
    assert (fx.loc[fx["rule"].isin(["VATIN formatting (VAT-06)", "Name spacing (NAM-03)"]), "kind"] == "Auto").all()
    fx["approved"] = "Yes"
    cm = corrected_master(p, fx)
    assert cm.loc[0, "VAT Number"] == "OM1100012379" and cm.loc[0, "Legal Name"] == "Al Noor Steel LLC"
    assert len(erp_update_rows(fx)) == 1


def test_autofix_government_and_dormant_need_review():
    p, f, r = _pipeline([{**GOOD, "name_en": "Ministry of Health", "vatin": "", "party_type": "Corporate"},
                         {**GOOD, "customer_code": "C7", "name_en": "Old Desert Trading", "vatin": "OM1100099998",
                          "last_txn_date": "2015-01-01"}])
    fx = propose_fixes(p, f, r)
    assert {"Government body to B2G (CLS-03)", "Block dormant record (LIF-01)"} <= set(fx["rule"])
    assert (fx.loc[fx["rule"].str.contains("B2G|dormant"), "kind"] == "Review").all()


def test_history_compare_counts_resolved(tmp_path):
    p, f, r = _pipeline([{**GOOD, "vatin": ""}])
    a = history.save_snapshot(tmp_path, "before.xlsx", f, r)
    p2, f2, r2 = _pipeline([GOOD])
    import time; time.sleep(1.1)
    b = history.save_snapshot(tmp_path, "after.xlsx", f2, r2)
    det, summ = history.compare(a, b)
    assert (det["status"] == "Resolved").sum() == len(f) and (det["status"] == "New").sum() == 0
    assert history.readiness(r2, f2) == 100.0 and len(history.list_snapshots(tmp_path)) == 2


@pytest.mark.parametrize("ar,en", [("بنك مسقط ش.م.ع.ع", "Bank Muscat SAOG"), ("وزارة الصحة", "Ministry of Health"),
                                   ("شركة النور للمقاولات العامة ش م م", "Al Noor General Contracting LLC")])
def test_arabic_translation(ar, en):
    assert translate_name(ar)[0] == en


def test_owner_overrides_flow_into_findings():
    from fawtara_readiness.catalogue import catalogue_rows, owner_of, set_owner_overrides
    set_owner_overrides({"VAT-01": "Credit Control", "BAD-99": "ignored"})
    try:
        p, f, r = _pipeline([{**GOOD, "vatin": ""}])
        assert set(f.loc[f["code"] == "VAT-01", "owner"]) == {"Credit Control"}
        assert owner_of("VAT-02") == "AR task force"
        assert {row["Code"]: row["Owner"] for row in catalogue_rows()}["VAT-01"] == "Credit Control"
    finally:
        set_owner_overrides({})
    assert owner_of("VAT-01") == "AR task force"


# ---------------------------------------------------------------- v2.0: PINT OM 1.0.1 alignment
def test_buyer_address_lines_and_post_code_required():
    """IBR-019-OM: lines 1-3, city and post code on a full tax invoice buyer."""
    found = {c for _, c in codes([{**GOOD, "address_line3": "", "postal_code": ""}])}
    assert {"ADR-05", "ADR-06"} <= found


def test_consumer_address_not_required():
    found = {c for _, c in codes([{**GOOD, "vatin": "", "cr_number": "", "party_type": "B2C",
                                    "address_line2": "", "address_line3": "", "postal_code": ""}])}
    assert not found & {"ADR-01", "ADR-05", "ADR-06", "REG-03"}


def test_zone_codes():
    assert nz.zone("Mainland Oman") == ("MO", True)
    assert ("R000001", "ADR-02") in codes([{**GOOD, "zone": "Free Zone"}])
    assert ("R000001", "ADR-07") in codes([{**GOOD, "zone": "SEZAD"}])                     # no SZLN
    assert ("R000001", "ADR-07") not in codes([{**GOOD, "zone": "SEZAD", "id_scheme": "SZLN", "id_value": "SE-1"}])
    assert ("R000001", "ADR-08") in codes([{**GOOD, "zone": ""}])


def test_vatin_or_identifier_rule():
    """IBR-016-OM: buyer needs a VATIN or an identifier."""
    row = {**GOOD, "vatin": "", "cr_number": "", "party_type": "Unregistered Business"}
    assert ("R000001", "REG-03") in codes([row])
    assert ("R000001", "REG-03") not in codes([{**row, "id_scheme": "CR", "id_value": "1234567"}])
    assert ("R000001", "REG-04") in codes([{**row, "id_scheme": "Licence", "id_value": "77"}])


def test_iban_check():
    assert nz.iban_check("OM81 0180 0000 0129 9123 456")[0]
    assert not nz.iban_check("OM81 0180 0000 0129 9123 457")[0]
    assert not nz.iban_check("OM81018000000129912345")[0]


def _vendor(rows):
    p = frame(rows)
    from fawtara_readiness.checks import shared_iban_findings
    return {(f["record_id"], f["code"]) for f in record_checks(p, "Vendor") + shared_iban_findings(p)}


VGOOD = {**GOOD, "iban": "OM810180000001299123456", "bank_country": "OM", "reverse_charge": "N"}


def test_vendor_rules():
    assert _vendor([VGOOD]) == set()
    assert ("R000001", "CON-04") in _vendor([{**VGOOD, "phone": ""}])                        # IBR-011-OM
    assert ("R000001", "VND-01") in _vendor([{**VGOOD, "reverse_charge": "Y"}])
    assert ("R000001", "VND-04") in _vendor([{**VGOOD, "iban": "OM810180000001299123457"}])
    foreign = {**VGOOD, "country": "AE", "zone": "", "vatin": "", "cr_number": "", "id_scheme": "TIN",
               "id_value": "123", "iban": "", "reverse_charge": "", "wht_treatment": ""}
    got = {c for _, c in _vendor([foreign])}
    assert {"VND-02", "VND-03", "VND-07"} <= got
    pair = [VGOOD, {**VGOOD, "customer_code": "C2", "name_en": "Different Trading LLC", "vatin": "OM1100099990"}]
    assert {c for _, c in _vendor(pair)} >= {"VND-05"}


def test_customer_rules_do_not_raise_vendor_codes():
    assert not {c for _, c in codes([{**GOOD, "phone": ""}]) if c.startswith(("VND", "CON-04"))}


def test_own_entity_rules():
    p = frame([{**GOOD, "phone": ""}])
    got = {f["code"] for f in record_checks(p, "Own entity")}
    assert "CON-04" in got and "LIF-02" not in got


def test_wrong_file_guard(tmp_path):
    from fawtara_readiness.loader import WrongFileError, guard_file
    bad = tmp_path / "Fawtara_Readiness_Customer_x_CONFIDENTIAL.xlsx"
    pd.DataFrame({"a": [1]}).to_excel(bad, index=False)
    with pytest.raises(WrongFileError):
        guard_file(bad)


def test_crosscheck_matches_on_vatin():
    from fawtara_readiness.crosscheck import match
    c = frame([GOOD])
    v = frame([{**GOOD, "customer_code": "V1", "name_en": "Al Noor Steel Trading LLC"}])
    res = match(c, v)
    assert len(res) == 1 and res.loc[0, "Match basis"] == "VATIN"


def test_einvoice_official_example_accepted_and_broken_rejected(tmp_path):
    from fawtara_readiness import einvoice
    if not einvoice.available():
        pytest.skip("saxonche not installed")
    ex = Path(__file__).resolve().parents[1] / "fawtara_readiness/resources/pint_om/examples/invoice/trn-invoice/FullInvoice.xml"
    assert einvoice.validate_file(ex)["verdict"] == "Accepted"
    broken = tmp_path / "b.xml"
    broken.write_text(ex.read_text(encoding="utf-8").replace("<cbc:CompanyID>OM1234567890", "<cbc:CompanyID>OM12345", 1),
                      encoding="utf-8")
    r = einvoice.validate_file(broken)
    assert r["verdict"] == "Rejected" and "IBR-003-OM" in {i["rule"] for i in r["issues"]}


# ---------------------------------------------------------------- v3.0
def test_one_party_many_codes_including_notes():
    names = ["Al Noor Steel LLC", "AL NOOR STEEL L.L.C.", "Al-Noor Steel Co.", "Al Noor  Steel Company LLC",
             "Alnoor Steel", "Al Noor Steel (OLD)", "AL NOOR STEEL - DO NOT USE"]
    rows = [{**GOOD, "customer_code": f"C{i}", "name_en": n, "vatin": "" if i > 1 else GOOD["vatin"]}
            for i, n in enumerate(names)]
    from fawtara_readiness.duplicates import find_duplicates
    out = find_duplicates(frame(rows))
    clusters = next(o for o in (out if isinstance(out, tuple) else [out])
                    if isinstance(o, pd.DataFrame) and "cluster_id" in o.columns)
    assert clusters["cluster_id"].nunique() == 1 and len(clusters) == len(names)


def test_note_stripping_keeps_real_words():
    assert nz.name_key("Closed Circuit Systems LLC") == "CLOSED CIRCUIT SYSTEMS"
    assert nz.name_key("Old Town Cafe LLC") == "OLD TOWN CAFE"
    assert nz.name_key("Al Noor Steel [blocked]") == "AL NOOR STEEL"


def test_intermediary_bank_and_bic():
    foreign = {**VGOOD, "country": "GB", "zone": "", "vatin": "", "cr_number": "", "id_scheme": "TIN",
               "id_value": "123", "iban": "GB29NWBK60161331926819", "bank_country": "GB", "reverse_charge": "Y",
               "wht_treatment": "Services 10%"}
    got = {c for _, c in _vendor([foreign])}
    assert "VND-08" in got
    ok = {**foreign, "beneficiary_swift": "NWBKGB2L", "intermediary_bank": "Citibank NA",
          "intermediary_swift": "CITIUS33XXX"}
    assert not {"VND-08", "VND-09"} & {c for _, c in _vendor([ok])}
    assert "VND-09" in {c for _, c in _vendor([{**ok, "intermediary_swift": "CITI33"}])}
    from fawtara_readiness import config as cfg
    cfg.INTERMEDIARY_EXEMPT_COUNTRIES = {"GB"}
    try:
        assert "VND-08" not in {c for _, c in _vendor([foreign])}
    finally:
        cfg.INTERMEDIARY_EXEMPT_COUNTRIES = set()


def test_payment_controls_do_not_lower_readiness():
    from fawtara_readiness.history import readiness
    rec = pd.DataFrame({"record_id": ["R1"], "active": [True], "dormant": [False], "customer_code": ["C1"],
                        "entity": ["E"], "action": ["Fix before go-live"]})
    f = pd.DataFrame({"record_id": ["R1"], "code": ["VND-08"], "severity": ["High"]})
    assert readiness(rec, f) == 100.0


def test_balances_pick_survivor(tmp_path):
    from fawtara_readiness.balances import apply_balances, load_balances
    cl = pd.DataFrame({"cluster_id": ["X1"] * 3, "record_id": ["R1", "R2", "R3"], "entity": ["E"] * 3,
                       "customer_code": ["A", "B", "C"], "suggested_survivor": ["Yes", "", ""]})
    f = tmp_path / "b.xlsx"
    pd.DataFrame({"Company Code": ["E"] * 3, "Customer": ["A", "B", "C"],
                  "Closing Balance": ["0", "1,250.500-", "(90.000)"]}).to_excel(f, index=False)
    out = apply_balances(cl, load_balances(f)).set_index("customer_code")
    assert out.loc["B", "suggested_survivor"] == "Yes" and out.loc["B", "balance"] == -1250.5
    assert out.loc["C", "survivor_reason"] == "Transfer balance before merge"


def test_reference_index_roundtrip_and_party_check(tmp_path, monkeypatch):
    from fawtara_readiness import partycheck, refindex
    monkeypatch.setattr(refindex, "FOLDER", tmp_path / "ref")
    p = frame([VGOOD, {**VGOOD, "customer_code": "C2", "name_en": "Gulf Cables LLC", "vatin": "OM1100045672",
                       "iban": "OM810180000001299123456"}])
    refindex.save_index(p, "Vendor", "vendors.xlsx")
    raw = (tmp_path / "ref" / "vendor.idx").read_bytes()
    assert b"Gulf Cables" not in raw                       # stored protected, not readable text
    ix = refindex.load_index("Vendor")
    assert ix["records"] == 2
    res = partycheck.check_party({"name_en": "Brand New Trading LLC", "iban": "OM810180000001299123456",
                                  "country": "OM"}, "Vendor", ix)
    assert res["verdict"].startswith("Stop: IBAN")
    res2 = partycheck.check_party({"name_en": "Al Noor Steel L.L.C. (OLD)"}, "Vendor", ix)
    assert any(m["Strength"] == "Strong" for m in res2["matches"])


def test_action_tracker_auto_close(tmp_path):
    from fawtara_readiness import tracker
    rec = pd.DataFrame({"record_id": ["R1", "R2"], "customer_code": ["A", "B"], "action": ["Fix before go-live"] * 2})
    f1 = pd.DataFrame({"record_id": ["R1", "R2"], "entity": ["E", "E"], "code": ["VAT-02", "ADR-05"]})
    assert tracker.sync_run(tmp_path, "Customer", f1, rec)["added"] == 2
    r = tracker.sync_run(tmp_path, "Customer", f1.iloc[:1], rec)
    assert r["auto_closed"] == 1
    df = tracker.actions_frame(tmp_path, "Customer")
    assert set(df["status"]) == {"Open", "Fixed (auto)"}


def test_mapping_not_in_my_file(tmp_path):
    import json
    from fawtara_readiness.loader import load_master
    f = tmp_path / "m.xlsx"
    pd.DataFrame({"Col A": ["X LLC"], "Col B": ["OM1100012379"], "Col C": ["C1"], "Col D": ["junk"]}).to_excel(f, index=False)
    mp = tmp_path / "map.json"
    mp.write_text(json.dumps({"name_en": "Col A", "vatin": "Col B", "customer_code": "Col C", "city": ""}))
    df, mapping, unmapped = load_master(f, mp)
    assert df.loc[0, "name_en"] == "X LLC" and "city" not in mapping and "Col D" in unmapped


# ---- v3.2 group policy (CR-33): one customer record for all entities
def _dups(rows):
    findings, clusters = find_duplicates(frame(rows))
    return {(f["record_id"], f["code"]) for f in findings}, clusters


def test_same_code_in_several_entities_is_not_a_duplicate():
    got, clusters = _dups([{**GOOD, "entity": "E1"}, {**GOOD, "entity": "E2"}, {**GOOD, "entity": "E3"}])
    assert not any(c.startswith("DUP") for _, c in got) and clusters.empty


def test_different_codes_same_name_across_entities_is_a_duplicate():
    got, clusters = _dups([{**GOOD, "entity": "E1", "customer_code": "C1"},
                           {**GOOD, "entity": "E2", "customer_code": "K77"}])
    assert {("R000001", "DUP-01"), ("R000002", "DUP-01")} <= got
    assert clusters["cluster_id"].nunique() == 1


def test_same_vat_or_cr_with_different_spelling_is_a_duplicate():
    got, _ = _dups([{**GOOD, "entity": "E1", "customer_code": "C1"},
                    {**GOOD, "entity": "E2", "customer_code": "C2", "name_en": "Al-Noor Steel Trading LLC",
                     "phone": ""}])
    assert ("R000002", "DUP-01") in got
    got, _ = _dups([{**GOOD, "customer_code": "C1", "vatin": ""},
                    {**GOOD, "customer_code": "C2", "vatin": "", "name_en": "Al-Noor Steel Trading LLC", "phone": ""}])
    assert ("R000002", "DUP-01") in got                     # matched on the CR number


def test_same_name_different_cr_is_possible_duplicate_check_cr():
    got, clusters = _dups([{**GOOD, "customer_code": "C1", "vatin": ""},
                           {**GOOD, "customer_code": "C2", "vatin": "", "cr_number": "7654321", "entity": "E2"}])
    assert ("R000001", "DUP-04") in got and not any(c == "DUP-01" for _, c in got)
    assert set(clusters["type"]) == {"Check CR"}


def test_code_shared_by_entities_shows_all_entities_in_the_cluster():
    _, clusters = _dups([{**GOOD, "entity": "E1", "customer_code": "C1"},
                         {**GOOD, "entity": "E2", "customer_code": "C1"},
                         {**GOOD, "entity": "E3", "customer_code": "C9"}])
    row = clusters[clusters["customer_code"] == "C1"].iloc[0]
    assert row["entity"] == "E1, E2" and len(clusters) == 2


def test_survivor_with_several_balances_is_most_recently_active():
    from fawtara_readiness.balances import apply_balances
    _, clusters = _dups([{**GOOD, "entity": "E1", "customer_code": "C1", "last_txn_date": "2024-01-01"},
                         {**GOOD, "entity": "E2", "customer_code": "C2", "last_txn_date": "2026-11-01"}])
    bal = pd.DataFrame({"entity": ["E1", "E2"], "code": ["C1", "C2"], "balance": [9000.0, 100.0]})
    out = apply_balances(clusters, bal)
    assert out.loc[out["suggested_survivor"] == "Yes", "customer_code"].tolist() == ["C2"]


def test_check_cr_shown_against_existing_cluster_survivor():
    got, clusters = _dups([{**GOOD, "entity": "E1", "customer_code": "C1"},
                           {**GOOD, "entity": "E3", "customer_code": "K77", "name_en": "AL NOOR STEEL L.L.C."},
                           {**GOOD, "entity": "E2", "customer_code": "C9", "vatin": "", "cr_number": "7654321"}])
    assert ("R000003", "DUP-04") in got
    chk = clusters[clusters["type"] == "Check CR"]
    assert set(chk["customer_code"]) == {"C9", "C1"}
    assert chk.loc[chk["suggested_survivor"] == "Yes", "customer_code"].tolist() == ["C1"]

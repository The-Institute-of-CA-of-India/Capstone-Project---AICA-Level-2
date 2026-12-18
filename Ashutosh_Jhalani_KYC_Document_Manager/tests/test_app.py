"""Automated tests for the specification's test cases (no GUI needed).

Run:  python -m pytest -q tests
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from kyc_manager.core import detect, ocr
from kyc_manager.services import backup
from kyc_manager.services.clients import (ClientError, ClientService, DocInput, DuplicatePAN, NameClash,
                                          NewClient)
from kyc_manager.services.context import AppContext
from kyc_manager.services.export import ExportService
from kyc_manager.services.importer import import_clients, write_template
from kyc_manager.services.users import AccountError, UserService
from tests.make_samples import make, verhoeff_complete

PASSWORD = "Strong@123"


@pytest.fixture(scope="session")
def samples(tmp_path_factory):
    return make(tmp_path_factory.mktemp("samples"))


@pytest.fixture()
def ctx(tmp_path, monkeypatch):
    monkeypatch.setenv("KYC_CONFIG_FILE", str(tmp_path / "config.json"))
    root = tmp_path / "KYC"
    root.mkdir()
    return AppContext(root)


@pytest.fixture()
def users(ctx):
    sent = []
    svc = UserService(ctx, send=lambda c, to, s, b: sent.append((to, s, b)))
    svc.sent = sent
    return svc


@pytest.fixture()
def admin(ctx, users):
    users.signup("admin@firm.in", PASSWORD, "Admin")
    users.verify(token=users.last_sent["token"])
    users.login("admin@firm.in", PASSWORD)
    return ctx


def ocr_fields(path):
    r = ocr.run(path)
    return detect.detect(r.text)


# ------------------------------------------------------------------ accounts
def test_signup_verify_by_link_and_code(ctx, users):
    assert users.signup("admin@firm.in", PASSWORD) == "Admin"
    with pytest.raises(AccountError, match="UNVERIFIED"):
        users.login("admin@firm.in", PASSWORD)
    assert "kycmanager://activate?token=" in users.sent[-1][2]
    users.verify(token=users.last_sent["token"])
    assert users.login("admin@firm.in", PASSWORD).role == "Admin"
    # second user must be invited; verifies by 6-digit code
    users.invite("staff@firm.in", "Staff")
    users.logout()
    assert users.signup("staff@firm.in", PASSWORD) == "Staff"
    users.verify(email="staff@firm.in", code=users.last_sent["code"])
    with pytest.raises(AccountError):  # link works once
        users.verify(email="staff@firm.in", code=users.last_sent["code"])
    assert users.login("staff@firm.in", PASSWORD).role == "Staff"


def test_uninvited_and_duplicate_email(ctx, users):
    users.signup("admin@firm.in", PASSWORD)
    with pytest.raises(AccountError, match="not been added"):
        users.signup("stranger@firm.in", PASSWORD)
    with pytest.raises(AccountError, match="already exists"):
        users.signup("ADMIN@firm.in", PASSWORD)  # unique, case-insensitive


@pytest.mark.parametrize("weak", ["short1!", "alllower1!", "ALLUPPER1!", "NoNumber!", "NoSpecial12"])
def test_weak_password_rejected(ctx, users, weak):
    with pytest.raises(AccountError, match="Password needs"):
        users.signup("admin@firm.in", weak)


def test_lockout_after_five_wrong_passwords(admin, users):
    users.logout()
    for _ in range(4):
        with pytest.raises(AccountError, match="wrong"):
            users.login("admin@firm.in", "Wrong@123")
    with pytest.raises(AccountError, match="locked"):
        users.login("admin@firm.in", "Wrong@123")
    with pytest.raises(AccountError, match="locked"):
        users.login("admin@firm.in", PASSWORD)


def test_password_reset(admin, users):
    users.logout()
    users.request_reset("admin@firm.in")
    users.reset_password("New@Pass99", email="admin@firm.in", code=users.last_sent["code"])
    assert users.login("admin@firm.in", "New@Pass99")


# ------------------------------------------------------------------ clients
def test_new_client_from_pan_scan(admin, samples):
    det = ocr_fields(samples["pan"])
    assert det.doc_type == "PAN"
    f = det.fields
    svc = ClientService(admin)
    code = svc.create_client(NewClient(pan=f["pan"], full_name=f["full_name"], father_name=f["father_name"],
                                       dob=f["dob"], pan_file=str(samples["pan"])))
    assert code == "000001"
    folder = admin.storage_root / "RAHUL_KUMAR_SHARMA_000001"
    assert (folder / "PAN_Rahul_000001.jpg").read_bytes() == Path(samples["pan"]).read_bytes()
    c = svc.get(code)
    assert set(c["flag_names"]) == {"Aadhaar copy pending", "Mobile pending", "Email pending"}


def test_duplicate_pan_blocked(admin, samples):
    svc = ClientService(admin)
    svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma", pan_file=str(samples["pan"])))
    with pytest.raises(DuplicatePAN) as e:
        svc.create_client(NewClient(pan="abcps1234k", full_name="Someone Else"))
    assert e.value.code == "000001"
    assert len(list(admin.storage_root.glob("*_000002"))) == 0


def test_same_name_different_pan_gets_father_suffix(admin, samples):
    svc = ClientService(admin)
    svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma", father_name="Suresh Sharma"))
    with pytest.raises(NameClash):
        svc.create_client(NewClient(pan="BXZPS5678L", full_name="Rahul Kumar Sharma"))
    code = svc.create_client(NewClient(pan="BXZPS5678L", full_name="Rahul Kumar Sharma",
                                       father_name="Mahesh Sharma", relation="SO",
                                       pan_file=str(samples["pan2"])))
    assert (admin.storage_root / "RAHUL_KUMAR_SHARMA_SO_MAHESH_SHARMA_000002" /
            "PAN_Rahul_000002.png").exists()
    assert code == "000002"


def test_manual_entry_flags_clear_on_upload(admin, samples):
    svc = ClientService(admin)
    aad = samples["aadhaar_no"]
    code = svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma", aadhaar=aad))
    c = svc.get(code)
    assert set(c["flags"]) == {"PAN_COPY", "AADHAAR_COPY", "MOBILE", "EMAIL"}
    assert c["status"] == "Incomplete"
    svc.add_document(code, DocInput("PAN", str(samples["pan"])))
    svc.update_client(code, {"mobile": "+91 98765 43210", "email": "rahul@example.com"})
    svc.add_document(code, DocInput("AADHAAR", str(samples["aadhaar_front"]), doc_number=aad))
    c = svc.get(code)
    assert c["flags"] == [] and c["status"] == "Complete"
    assert c["mobile"] == "9876543210"
    assert c["aadhaar_display"] == f"XXXX XXXX {aad[-4:]}"


def test_manual_entry_validation(admin):
    svc = ClientService(admin)
    with pytest.raises(ClientError) as e:
        svc.create_client(NewClient(pan="BAD", full_name="X", aadhaar="123456789012", mobile="12345",
                                    email="nope", dob="2999-01-01"))
    msg = str(e.value)
    for part in ("PAN number", "Aadhaar", "Mobile", "Email", "future"):
        assert part in msg


def test_pages_replace_and_archive(admin, samples):
    svc = ClientService(admin)
    code = svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma"))
    folder = admin.storage_root / "RAHUL_KUMAR_SHARMA_000001"
    assert svc.add_document(code, DocInput("AADHAAR", str(samples["aadhaar_front"]))) == "Aadhaar_Rahul_000001.jpg"
    with pytest.raises(ClientError, match="Replace or Add"):
        svc.add_document(code, DocInput("AADHAAR", str(samples["aadhaar_back"])))
    name2 = svc.add_document(code, DocInput("AADHAAR", str(samples["aadhaar_back"])), mode="page")
    assert name2 == "Aadhaar_Rahul_2_000001.png"
    assert (folder / "Aadhaar_Rahul_1_000001.jpg").exists()          # first file renamed to page 1
    assert not (folder / "Aadhaar_Rahul_000001.jpg").exists()
    assert svc.precheck(code, DocInput("AADHAAR", str(samples["aadhaar_back"]))).duplicate_file
    svc.add_document(code, DocInput("AADHAAR", str(samples["aadhaar_wife"])), mode="replace")
    assert (folder / "Aadhaar_Rahul_000001.png").exists()
    assert len(list((folder / "_ARCHIVE").iterdir())) == 2


def test_wrong_document_type_warning(samples):
    text = ocr.run(samples["voter"]).text
    assert detect.type_mismatch("AADHAAR", text) == "VOTER_ID"


def test_file_name_case_and_other_business(admin, samples):
    svc = ClientService(admin)
    code = svc.create_client(NewClient(pan="ABCPS1234K", full_name="RAHUL KUMAR SHARMA"))
    assert svc.add_document(code, DocInput("DL", str(samples["dl"]))) == "DL_Rahul_000001.jpg"
    assert svc.add_document(code, DocInput("VOTER_ID", str(samples["voter"]))) == "Voter_ID_Rahul_000001.png"
    assert svc.add_document(code, DocInput("OTHER_BUSINESS", str(samples["gst_png"]),
                                           description="trade license")) == \
        "Other_Trade_License_Rahul_000001.png"
    with pytest.raises(ClientError, match="description"):
        svc.add_document(code, DocInput("OTHER_BUSINESS", str(samples["gst_png"])))


def test_code_setting_off_and_rename_tool(admin, samples):
    svc = ClientService(admin)
    code = svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma",
                                       pan_file=str(samples["pan"])))
    admin.db.set_setting("include_code_in_file_names", "0")
    assert svc.add_document(code, DocInput("DL", str(samples["dl"]))) == "DL_Rahul.jpg"
    folder = admin.storage_root / "RAHUL_KUMAR_SHARMA_000001"
    assert (folder / "PAN_Rahul_000001.jpg").exists()  # existing names unchanged
    plan = svc.rename_preview(include_code=False)
    assert [p["new"] for p in plan] == ["PAN_Rahul.jpg"]
    batch, skipped = svc.rename_apply(plan)
    assert not skipped and (folder / "PAN_Rahul.jpg").exists()
    assert svc.rename_undo(batch) == 1 and (folder / "PAN_Rahul_000001.jpg").exists()


def test_cross_client_checks(admin, samples):
    svc = ClientService(admin)
    aad = samples["aadhaar_no"]
    c1 = svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma", aadhaar=aad))
    c2 = svc.create_client(NewClient(pan="BXZPS5678L", full_name="Amit Verma"))
    pc = svc.precheck(c2, DocInput("AADHAAR", str(samples["aadhaar_front"]), doc_number=aad,
                                   name_on_document="Rahul Kumar Sharma"))
    assert any(c1 in w for w in pc.cross_client)
    assert "differs from PAN name" in pc.name_warning
    svc.add_document(c1, DocInput("GST", str(samples["gst"]), doc_number="08ABCPS1234K1Z5"))
    pc = svc.precheck(c2, DocInput("GST", str(samples["gst"]), doc_number="08abcps1234k1z5"))
    assert any(c1 in w for w in pc.cross_client)


def test_spouse_from_aadhaar(samples):
    f = ocr_fields(samples["aadhaar_wife"]).fields
    assert f["relation"] == "WO" and f["relation_name"] == "Rahul Kumar Sharma"
    f = ocr_fields(samples["aadhaar_back"]).fields
    assert f["relation"] == "SO" and f["relation_name"] == "Suresh Sharma"


def test_search_by_code_name_pan_mobile(admin):
    svc = ClientService(admin)
    svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma", mobile="9876543210"))
    svc.create_client(NewClient(pan="BXZPS5678L", full_name="Amit Verma"))
    assert [r["code"] for r in svc.search("000002")] == ["000002"]
    assert [r["code"] for r in svc.search("2")] == ["000002"]
    assert svc.search("rahul")[0]["code"] == "000001"
    assert svc.search("Rahul Kumr Sharma")[0]["code"] == "000001"  # fuzzy
    assert [r["code"] for r in svc.search("BXZPS5678L")] == ["000002"]
    assert [r["code"] for r in svc.search("98765 43210")] == ["000001"]


def test_export_formats_and_masking(admin, users, tmp_path):
    svc = ClientService(admin)
    aad = verhoeff_complete("45678901234")
    svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma", father_name="Suresh Sharma",
                                spouse_name="Priya Sharma", dob="1985-08-15", aadhaar=aad,
                                mobile="9876543210", email="r@example.com"))
    ex = ExportService(admin)
    for fmt in ("xlsx", "csv", "pdf", "json"):
        p = ex.export(str(tmp_path / f"out.{fmt}"), fmt)
        assert p.exists() and p.stat().st_size > 100
    text = (tmp_path / "out.csv").read_text(encoding="utf-8-sig")
    header = text.splitlines()[0]
    assert header == ("Code No.,Name of Client,Father's Name,Spouse's Name,DOB,PAN No.,Aadhaar No.,"
                      "Mobile No.,Email ID")
    assert f"XXXX XXXX {aad[-4:]}" in text and aad not in text.replace(" ", "")
    with pytest.raises(Exception, match="reason"):
        ex.export(str(tmp_path / "full.csv"), "csv", full_aadhaar=True)
    ex.export(str(tmp_path / "full.csv"), "csv", full_aadhaar=True, reason="Bank KYC")
    assert aad[:4] in (tmp_path / "full.csv").read_text(encoding="utf-8-sig")
    # staff cannot export full Aadhaar
    users.invite("staff@firm.in", "Staff")
    users.logout()
    users.signup("staff@firm.in", PASSWORD)
    users.verify(token=users.last_sent["token"])
    users.login("staff@firm.in", PASSWORD)
    with pytest.raises(PermissionError):
        ex.export(str(tmp_path / "x.csv"), "csv", full_aadhaar=True, reason="x")
    assert ex.client_summary_pdf("000001", str(tmp_path / "summary.pdf")).exists()


def test_expiry_alerts(admin, samples):
    from datetime import date, timedelta

    svc = ClientService(admin)
    code = svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma"))
    svc.add_document(code, DocInput("PASSPORT", str(samples["dl"]),
                                    expiry_date=(date.today() + timedelta(days=20)).isoformat()))
    svc.add_document(code, DocInput("FSSAI", str(samples["gst_png"]),
                                    expiry_date=(date.today() - timedelta(days=2)).isoformat()))
    buckets = {a["document"]: a["bucket"] for a in svc.expiry_alerts()}
    assert buckets == {"Passport": "Within 30 days", "FSSAI Registration": "Expired"}


def test_bulk_import(admin, tmp_path):
    from openpyxl import load_workbook

    t = write_template(str(tmp_path / "template"))
    wb = load_workbook(t)
    ws = wb["Clients"]
    ws.append(["ABCPS1234K", "Duplicate Pan", "", "", "", "", "", "", "", "", ""])
    ws.append(["BXZPS5678L", "Amit Verma", "", "", "", "", "", "", "12", "", ""])
    ws.append(["CXZPS5678M", "Neha Gupta", "Ravi Gupta", "DO", "", "01/02/1995", "Female", "", "", "", ""])
    wb.save(t)
    rep = import_clients(admin, str(t))
    assert [c[2] for c in rep.created] == ["Rahul Kumar Sharma", "Neha Gupta"]
    assert len(rep.rejected) == 2


def test_staff_cannot_delete_or_edit_master(admin, users, samples):
    svc = ClientService(admin)
    code = svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma"))
    users.invite("staff@firm.in", "Staff")
    users.logout()
    users.signup("staff@firm.in", PASSWORD)
    users.verify(token=users.last_sent["token"])
    users.login("staff@firm.in", PASSWORD)
    svc.update_client(code, {"spouse_name": "Priya Sharma"})  # allowed for staff
    with pytest.raises(PermissionError):
        svc.update_client(code, {"full_name": "R K Sharma"})
    with pytest.raises(PermissionError):
        svc.delete_client(code)
    assert svc.history(code)[0]["field"] == "spouse_name"


def test_recycle_bin_and_restore(admin, samples):
    svc = ClientService(admin)
    code = svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma",
                                       pan_file=str(samples["pan"])))
    doc = svc.documents(code)[0]
    svc.delete_document(doc["id"])
    assert "PAN_COPY" in svc.get(code)["flags"]
    svc.restore(svc.recycle_bin()[0]["id"])
    assert "PAN_COPY" not in svc.get(code)["flags"]


def test_folder_check_and_backup(admin, samples):
    svc = ClientService(admin)
    svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma", pan_file=str(samples["pan"])))
    folder = admin.storage_root / "RAHUL_KUMAR_SHARMA_000001"
    (folder / "stray.txt").write_text("x")
    (admin.storage_root / "RANDOM_FOLDER").mkdir()
    rep = svc.folder_check()
    assert rep["unknown_files"] == ["RAHUL_KUMAR_SHARMA_000001/stray.txt"]
    assert rep["unknown_folders"] == ["RANDOM_FOLDER"]
    b = backup.run_backup(admin, force=True)
    assert (b / "kyc.db").exists() and (b / "kyc.key").exists()


def test_concurrent_code_allocation(admin, samples):
    """Two 'PCs' creating clients at the same time never get the same code."""
    import threading

    pans = [f"ABCP{chr(65 + i)}{1000 + i}K" for i in range(12)]
    errors = []

    def worker(p):
        try:
            other = AppContext(admin.storage_root)
            other.user = admin.user
            ClientService(other).create_client(NewClient(pan=p, full_name=f"Client {p}"))
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(p,)) for p in pans]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    codes = [r["code"] for r in ClientService(admin).search()]
    assert len(codes) == len(set(codes)) == 12


def test_deleted_client_pan_can_be_reused_or_restored(admin, samples):
    from kyc_manager.services.clients import DeletedPAN

    svc = ClientService(admin)
    code = svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma",
                                       pan_file=str(samples["pan"])))
    svc.delete_client(code)
    with pytest.raises(DeletedPAN) as e:
        svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma"))
    assert e.value.code == code
    new = svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma",
                                      pan_file=str(samples["pan"])), reuse_deleted=True)
    assert new == "000001"  # the deleted client's code is given again
    assert (admin.storage_root / "RAHUL_KUMAR_SHARMA_000001" / "PAN_Rahul_000001.jpg").exists()
    with pytest.raises(DuplicatePAN):  # active client still blocks duplicates
        svc.create_client(NewClient(pan="ABCPS1234K", full_name="X"), reuse_deleted=True)
    assert svc.recycle_bin() == []


def test_lowest_free_code_is_reused(admin):
    svc = ClientService(admin)
    codes = [svc.create_client(NewClient(pan=f"ABCP{x}1234K", full_name=f"Client {x}")) for x in "ABCD"]
    assert codes == ["000001", "000002", "000003", "000004"]
    svc.delete_client("000004")
    assert svc.create_client(NewClient(pan="ABCPE1234K", full_name="Client E")) == "000004"
    svc.delete_client("000002")
    assert svc.create_client(NewClient(pan="ABCPF1234K", full_name="Client F")) == "000002"
    assert svc.create_client(NewClient(pan="ABCPG1234K", full_name="Client G")) == "000005"
    assert svc.get("000002")["full_name"] == "CLIENT F"


def test_restore_deleted_client_when_pan_unused(admin, samples):
    svc = ClientService(admin)
    code = svc.create_client(NewClient(pan="ABCPS1234K", full_name="Rahul Kumar Sharma",
                                       pan_file=str(samples["pan"])))
    svc.delete_client(code)
    svc.restore_client(code)
    c = svc.get(code)
    assert c["pan"] == "ABCPS1234K"
    assert (admin.storage_root / "RAHUL_KUMAR_SHARMA_000001" / "PAN_Rahul_000001.jpg").exists()


def test_program_update_install_and_undo(admin, tmp_path):
    import subprocess
    import sys as _sys

    from kyc_manager.services import updater

    root = Path(__file__).resolve().parents[1]
    out = subprocess.run([_sys.executable, str(root / "tools" / "make_update.py"), "Test notes", str(tmp_path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    meta = updater.read_update(out)
    assert meta["notes"] == "Test notes" and not meta["older"]
    updater.install(admin, out)
    assert (updater.app_dir(admin) / "kyc_manager" / "app.py").exists()
    assert updater.installed_version(admin) == meta["version"]
    updater.install(admin, out)  # second install keeps the first as "previous"
    assert updater.undo(admin) == "the previous update"
    bad = tmp_path / "bad.kycupdate"
    bad.write_bytes(b"not a zip")
    with pytest.raises(updater.UpdateError):
        updater.read_update(bad)

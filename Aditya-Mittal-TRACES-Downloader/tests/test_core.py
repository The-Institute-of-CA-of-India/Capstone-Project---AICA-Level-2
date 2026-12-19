"""Core pipeline tests (no GUI, no network). Run:  python -m pytest -q tests"""
import os, sys, tempfile, time, zipfile
from pathlib import Path
HOME = tempfile.mkdtemp(prefix="tdl_test_")
os.environ["TRACES_DL_HOME"] = HOME
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import paths, years, excel_master, selection, reports, engine as eng
from app.database import Database, COMPLETED, NO_DATA, FAILED, MANUAL
from app.log_setup import setup_logging, redact
from app.security import Vault
from app.settings import Settings
from app.portal.simulation import SimulatedPortal

paths.ensure_dirs(); setup_logging()

class UI:
    def __init__(self, manual="Done"): self.manual = manual; self.prompts = []
    def ask_captcha(self, png, ctx): return "abc"
    def ask_manual(self, title, msg, buttons=("Done","Skip")): self.prompts.append(title); return self.manual
    def notify(self, m): pass

def setup():
    s = Settings(Path(HOME)/"s.json"); s.set("download_root", str(Path(HOME)/"out")); s.set("portal_mode","simulation")
    s.set("delay_between_clients_s", 0); s.set("retry_backoff_s", 0); s.set("ready_wait_s", 0)
    db = Database(Path(HOME)/f"t{time.time_ns()}.db"); v = Vault(Path(HOME)/"k.key")
    return s, db, v

def make_excel(path):
    excel_master.create_template(path, with_samples=False)
    from openpyxl import load_workbook
    wb = load_workbook(path); ws = wb["Clients"]
    rows = [["C1","Alpha Ltd","DELA12345A","DELA12345A","Secret#1","YES","YES","YES","","", "26Q,27Q"],
            ["C2","Beta & Co","MUMB12345B","MUMB12345B","Pw2xyz","YES","NO","YES","2024-25","",""],
            ["C3","Gamma","CHEG12345C","CHEG12345C","Pw3abc","NO","YES","YES","","",""],
            ["C4","Bad TAN","XX12","U","p","YES","YES","YES","","",""],
            ["C5","Dup TAN","DELA12345A","U5","p","YES","YES","YES","","",""],
            ["C6","Wrong Pw","PUNW12345D","BADUSER","Pw6abc","YES","NO","YES","","",""]]
    for r,row in enumerate(rows,3):
        for c,v in enumerate(row,1): ws.cell(row=r,column=c,value=v)
    k = wb["KYC_Details"]
    for c,v in enumerate(["DELA12345A","2025-26","Q1","26Q","TKN123","0510002","07-07-2025","12345","1000","ABCPE1234F","500"],1):
        k.cell(row=2,column=c,value=v)
    wb.save(path)

def test_years():
    assert years.normalize("2024-2025") == "2024-25"
    assert years.portal_form("131","2025-26","26Q").portal_name == "Form 16A"
    pf = years.portal_form("131","2026-27","26Q"); assert pf.portal_name=="Form 131" and pf.statement=="140" and pf.year_term=="Tax Year"
    assert years.portal_form("130","2026-27","24Q").statement == "138"
    pf = years.portal_form("133","2025-26","27EQ"); assert pf.portal_name == "Form 27D" and pf.statement == "27EQ"
    pf = years.portal_form("133","2026-27","27EQ"); assert pf.portal_name == "Form 133" and pf.statement == "143"
    assert pf.folder_label == "Form 133" and years.default_statements("133") == ["27EQ"]
    assert not years.quarter_applicable("130","Q2")
    assert years.year_range("2025-26","2022-23") == ["2022-23","2023-24","2024-25","2025-26"]
    import datetime
    assert years.available_years("2022-23",1,["2019-20"], today=datetime.date(2026,12,8))[-1] == "2027-28"

def test_import_and_redaction():
    s, db, v = setup(); x = Path(HOME)/"c.xlsx"; make_excel(x)
    res = excel_master.import_master(x, db, v)
    assert res.created == 4, res.summary()
    assert len(res.errors) == 2 and any("TAN" in e for e in res.errors)
    assert res.kyc_rows == 1
    c = db.client_by_code("C1"); assert c["enc_password"] and "Secret#1" not in c["enc_password"]
    assert v.decrypt(c["enc_password"]) == "Secret#1"
    assert "Secret#1" not in redact("logging Secret#1 here")
    # re-import keeps history and password when blank
    db.add_history("X","y"); from openpyxl import load_workbook
    excel_master.blank_password_column(x); res2 = excel_master.import_master(x, db, v)
    assert res2.updated == 4 and v.decrypt(db.client_by_code("C1")["enc_password"]) == "Secret#1"
    assert db.history_view()

def test_selection_resolution():
    s, db, v = setup(); x = Path(HOME)/"c2.xlsx"; make_excel(x); excel_master.import_master(x, db, v)
    c1, c2, c3 = (db.client_by_code(k)["id"] for k in ("C1","C2","C3"))
    common = selection.Selection(matrix={"2025-26":["Q1","Q4"]}, forms=["130","131"])
    db.save_selection("common", common.to_dict())
    db.save_selection(f"client:{c2}", selection.Selection(matrix={"2024-25":["Q3"]}, forms=["131"], override=True).to_dict())
    jobs, notes = selection.resolve(db, [c1,c2,c3], ["26Q"])
    j1 = [j for j in jobs if j.client_id==c1]
    # C1: 131 x 2 quarters x (26Q,27Q) = 4  + 130 Q4 only = 1
    assert len(j1) == 5, j1
    jn, _ = selection.resolve(db, [c1], ['26Q'])
    db.save_selection('common', selection.Selection(matrix={'2026-27':['Q1']}, forms=['131']).to_dict())
    jn, _ = selection.resolve(db, [c1], ['26Q'])
    assert len(jn) == 1  # new portal: one All-PANs request
    db.save_selection('common', common.to_dict())
    j2 = [j for j in jobs if j.client_id==c2]
    assert [(j.fy,j.quarter,j.form) for j in j2] == [("2024-25","Q3","131")]
    assert not [j for j in jobs if j.client_id==c3]  # inactive
    assert any("inactive" in n for n in notes)

def run_engine(e, mode, jobs, ids):
    e.start(mode, jobs, ids)
    while e.running: time.sleep(0.05)

def test_engine_end_to_end():
    s, db, v = setup(); x = Path(HOME)/"c3.xlsx"; make_excel(x); excel_master.import_master(x, db, v)
    ids = [c["id"] for c in db.clients(include_inactive=False)]
    db.save_selection("common", selection.Selection(matrix={"2022-23":["Q1"],"2025-26":["Q1","Q4"],"2026-27":["Q1"]}, forms=["130","131"]).to_dict())
    jobs, _ = selection.resolve(db, ids, ["26Q"])
    ui = UI("Done")
    e = eng.Engine(db, v, s, ui, portal_factory=lambda: SimulatedPortal(s, auto_captcha=True, ready_after_s=0))
    run_engine(e, eng.MODE_FULL, jobs, ids)
    rows = db.tasks_view()
    st = {r["status"] for r in rows}
    assert COMPLETED in st and NO_DATA in st and FAILED in st, st
    # wrong-password client failed with login error
    assert all(r["status"]==FAILED for r in rows if r["client_code"]=="C6")
    done = [r for r in rows if r["status"]==COMPLETED]
    for r in done:
        assert r["pdf_count"] > 0 and Path(r["output_dir"]).exists()
    # new-act folder naming
    assert any("TY 2026-27" in r["output_dir"] and r["output_dir"].endswith("Form 131") for r in done)
    assert any("FY 2025-26" in r["output_dir"] and "Form 16A" in r["output_dir"] for r in done)
    # KYC stored for C1 2025-26 Q1 26Q -> no prompt for that one; others prompted
    assert ui.prompts
    # missing-only does nothing new for completed
    n_before = len(db.history_view())
    run_engine(e, eng.MODE_MISSING, jobs, ids)
    assert db.stats()["completed_tasks"] == len(done)
    # retry failed (C6 still fails)
    run_engine(e, eng.MODE_RETRY, [], ids)
    assert all(r["status"]==FAILED for r in db.tasks_view() if r["client_code"]=="C6")
    rpt = reports.export(db, Path(HOME)/"report.xlsx")
    from openpyxl import load_workbook
    wb = load_workbook(rpt); assert {"Summary","Client-wise","All Periods","Failed","History"} <= set(wb.sheetnames)

def test_pending_then_refresh_and_skip_and_stop():
    s, db, v = setup(); x = Path(HOME)/"c4.xlsx"; make_excel(x); excel_master.import_master(x, db, v)
    c1 = db.client_by_code("C1")["id"]
    db.save_selection("common", selection.Selection(matrix={"2024-25":["Q2"]}, forms=["131"]).to_dict())
    jobs, _ = selection.resolve(db, [c1], ["26Q"])
    sp = SimulatedPortal(s, auto_captcha=True, ready_after_s=3600)
    e = eng.Engine(db, v, s, UI("Done"), portal_factory=lambda: sp)
    run_engine(e, eng.MODE_FULL, jobs, [c1])
    assert {r["status"] for r in db.tasks_view()} == {"REQUESTED"}
    sp.ready_after_s = 0
    run_engine(e, eng.MODE_REFRESH, [], [c1])
    assert {r["status"] for r in db.tasks_view()} == {COMPLETED}
    # user skips KYC -> MANUAL
    db.save_selection("common", selection.Selection(matrix={"2023-24":["Q3"]}, forms=["131"]).to_dict())
    jobs, _ = selection.resolve(db, [c1], ["26Q"])
    e2 = eng.Engine(db, v, s, UI("Skip"), portal_factory=lambda: SimulatedPortal(s, auto_captcha=True))
    run_engine(e2, eng.MODE_FULL, jobs, [c1])
    assert any(r["status"]==MANUAL for r in db.tasks_view())

def test_flaky_retry():
    s, db, v = setup(); s.set("max_retries", 5); x = Path(HOME)/"c5.xlsx"; make_excel(x); excel_master.import_master(x, db, v)
    c1 = db.client_by_code("C1")["id"]
    db.save_selection("common", selection.Selection(matrix={"2024-25":["Q1","Q2","Q3"]}, forms=["131"]).to_dict())
    jobs, _ = selection.resolve(db, [c1], ["26Q"])
    import random; random.seed(3)
    e = eng.Engine(db, v, s, UI("Done"), portal_factory=lambda: SimulatedPortal(s, auto_captcha=True, flaky=0.4))
    run_engine(e, eng.MODE_FULL, jobs, [c1])
    assert all(r["status"]==COMPLETED for r in db.tasks_view()), [ (r["status"], r["last_error"]) for r in db.tasks_view()]

def test_pdf_utility_helpers(tmp_path=None):
    import zipfile as zf
    from app import pdf_utility, converter
    base = Path(tempfile.mkdtemp())
    # TRACES ships the utility ZIP with backslash paths
    tools = base / "tools"; tools.mkdir()
    with zf.ZipFile(tools / "TRACESPDFUtility-ReleaseV25.zip", "w") as z:
        z.writestr("pdf_generation_utility.exe", b"MZ")
        z.writestr("data\\flutter_assets\\x.bin", b"1")
    pdf_utility._extract_utility(tools / "TRACESPDFUtility-ReleaseV25.zip", tools / "pdf_utility")
    assert (tools / "pdf_utility" / "data" / "flutter_assets" / "x.bin").exists()
    s, db, v = setup(); s.set("pdf_utility_exe", str(tools / "pdf_utility" / "pdf_generation_utility.exe"))
    s.set("converter_mode", "utility")
    assert pdf_utility.find_utility(s) and converter.converter_ready(s)[0]
    # utility output sub-folder is flattened into the period folder; _TRACES_zip untouched
    out = base / "Form 131"; sub = out / "131_AATCS0940D_Q1_2026-27"; sub.mkdir(parents=True)
    (out / "_TRACES_zip").mkdir(); (out / "_TRACES_zip" / "a.zip").write_bytes(b"z")
    for p in ("AAECS8958E", "AAFCR5507F"):
        (sub / f"131_{p}_Q1_2026-27.pdf").write_bytes(b"%PDF")
    assert pdf_utility.flatten_pdfs(out) == 2 and not sub.exists() and (out / "_TRACES_zip" / "a.zip").exists()
    assert pdf_utility.zip_form(Path("JBPxxxxx7A_FORM131_2026_Q1_252810837_1.zip_11186256.zip")) == "131"
    assert pdf_utility.zip_form(Path("X_FORM133_2026_Q2_1_1.zip")) == "133"
    # the DSC radio buttons' own text must never count as 'PDFs generated'
    import re as _re
    L = pdf_utility.UTILITY_LABELS
    assert not _re.search(L["success"], "PDF generated with this selection will be digitally signed.", _re.I)
    assert _re.search(L["success"], "File Downloaded Successfully", _re.I)
    # the drop-down is the button, not its caption 'Select Form Type *'
    assert not _re.search(L["form_combo"], "Select Form Type *", _re.I)
    assert _re.search(L["form_combo"], "Select the form type", _re.I)
    # off Windows the driver asks for the user instead of crashing
    s.set("converter_timeout_min", 0.01)
    r = converter.convert(s, out / "_TRACES_zip" / "a.zip", "dela12345a", out)
    assert r.needs_user and "password=TAN" in r.message


def test_request_and_download_in_one_go_and_dsc_rule():
    s, db, v = setup(); x = Path(HOME)/"c6.xlsx"; make_excel(x); excel_master.import_master(x, db, v)
    s.set("ready_wait_s", 20); s.set("ready_poll_s", 3); s.set("pdf_dsc", True)
    c1 = db.client_by_code("C1")["id"]; c2 = db.client_by_code("C2")["id"]
    db.save_selection("common", selection.Selection(matrix={"2026-27":["Q1"]}, forms=["131"]).to_dict())
    jobs, _ = selection.resolve(db, [c1], ["26Q"])
    e = eng.Engine(db, v, s, UI("Done"), portal_factory=lambda: SimulatedPortal(s, auto_captcha=True, ready_after_s=4))
    t0 = time.time(); run_engine(e, eng.MODE_FULL, jobs, [c1])
    assert {r["status"] for r in db.tasks_view()} == {COMPLETED}, [dict(r) for r in db.tasks_view()]
    assert time.time() - t0 < 20 and e.use_dsc is True          # single client -> DSC allowed
    jobs2, _ = selection.resolve(db, [c1, c2], ["26Q"])
    run_engine(e, eng.MODE_FULL, jobs2, [c1, c2])
    assert e.use_dsc is False                                    # bulk -> never DSC


def test_form133_end_to_end():
    s, db, v = setup(); x = Path(HOME)/"c7.xlsx"; make_excel(x)
    from openpyxl import load_workbook
    wb = load_workbook(x); ws = wb["Clients"]; ws.cell(row=3, column=12, value="YES"); wb.save(x)   # C1 Download Form 133
    excel_master.import_master(x, db, v)
    c1 = db.client_by_code("C1"); c2 = db.client_by_code("C2")
    assert c1["form133"] == 1 and c2["form133"] == 0          # column optional; blank -> NO
    db.save_selection("common", selection.Selection(matrix={"2025-26":["Q2"],"2026-27":["Q1"]}, forms=["133"]).to_dict())
    jobs, _ = selection.resolve(db, [c1["id"], c2["id"]], ["26Q"])
    assert [(j.client_id, j.fy, j.quarter, j.statement) for j in jobs] == [(c1["id"],"2025-26","Q2","27EQ"),(c1["id"],"2026-27","Q1","27EQ")]
    e = eng.Engine(db, v, s, UI("Done"), portal_factory=lambda: SimulatedPortal(s, auto_captcha=True))
    run_engine(e, eng.MODE_FULL, jobs, [c1["id"]])
    rows = db.tasks_view()
    assert {r["status"] for r in rows} == {COMPLETED}
    dirs = sorted(r["output_dir"] for r in rows)
    assert dirs[0].endswith("Form 133 (Form 27D - 27EQ)") and dirs[1].endswith("Form 133"), dirs
    # old databases get the new column automatically
    import sqlite3
    p = Path(HOME)/"old.db"; con = sqlite3.connect(p)
    con.executescript(open(Path(__file__).resolve().parents[1]/"app"/"database.py").read().split('SCHEMA = """')[1].split('"""')[0].replace("    form133 INTEGER NOT NULL DEFAULT 0,\n", ""))
    con.close(); assert "form133" in {r[1] for r in Database(p).q("PRAGMA table_info(clients)")}


class CountingPortal(SimulatedPortal):
    def __init__(self, *a, expire_once=False, **k):
        super().__init__(*a, **k); self.logins = 0; self._expire = expire_once; self.checks = 0
    def login(self, *a, **k):
        self.logins += 1; return super().login(*a, **k)
    def session_expired(self):
        self.checks += 1
        if self._expire and self.checks == 2:      # TRACES drops the session mid-run once
            self._expire = False; return True
        return False


def test_all_forms_single_client_one_login():
    s, db, v = setup(); x = Path(HOME)/"c8.xlsx"; make_excel(x)
    from openpyxl import load_workbook
    wb = load_workbook(x); wb["Clients"].cell(row=3, column=12, value="YES"); wb.save(x)
    excel_master.import_master(x, db, v)
    c1 = db.client_by_code("C1")["id"]
    # common selection ticks only Form 131 - "all forms" must still take 130, 131 (26Q+27Q) and 133
    db.save_selection("common", selection.Selection(matrix={"2025-26":["Q4"],"2026-27":["Q1"]}, forms=["131"]).to_dict())
    jobs, _ = selection.resolve(db, [c1], ["26Q"], all_forms=True)
    assert {j.form for j in jobs} == {"130", "131", "133"}
    # an older request for this client is still pending on TRACES
    old = db.ensure_task(c1, "2024-25", "Q3", "131", "26Q")
    p = CountingPortal(s, auto_captcha=True, ready_after_s=0, expire_once=True)
    p.tan = "DELA12345A"; old_req = p.request_certificate(years.portal_form("131","2024-25","26Q"), "Q3",
                                                         {"token_no": "T"}, UI(), "x")
    db.update_task(old["id"], status="REQUESTED", request_no=old_req.request_no)
    e = eng.Engine(db, v, s, UI("Done"), portal_factory=lambda: p)
    run_engine(e, eng.MODE_FULL, jobs, [c1])
    rows = db.tasks_view(client_id=c1)
    assert {r["status"] for r in rows} == {COMPLETED}, [(r["form"], r["fy"], r["quarter"], r["status"]) for r in rows]
    assert len(rows) == len(jobs) + 1               # earlier pending file collected in the same session
    assert p.logins == 2                            # 1 login + 1 automatic resume after the forced expiry
    assert any(h["event"] == "SESSION_RESUMED" for h in db.history_view())
    # without an expiry it is exactly one login for everything
    p2 = CountingPortal(s, auto_captcha=True, ready_after_s=0)
    e2 = eng.Engine(db, v, s, UI("Done"), portal_factory=lambda: p2)
    run_engine(e2, eng.MODE_FULL, jobs, [c1])
    assert p2.logins == 1 and {r["status"] for r in db.tasks_view(client_id=c1)} == {COMPLETED}


class OrderPortal(SimulatedPortal):
    def __init__(self, *a, **k):
        super().__init__(*a, **k); self.events = []
    def login(self, user_id, *a, **k):
        self.events.append(("login", user_id)); return super().login(user_id, *a, **k)
    def request_certificate(self, pf, q, *a, **k):
        self.events.append(("request", self.tan)); return super().request_certificate(pf, q, *a, **k)


def test_multi_client_captcha_round_first():
    s, db, v = setup(); x = Path(HOME)/"c9.xlsx"; make_excel(x)
    from openpyxl import load_workbook
    wb = load_workbook(x); ws = wb["Clients"]
    for r, row in enumerate([["C7","Delta","PUNE12345D","PUNE12345D","Pw7abc","YES","YES","YES","","",""]], 9):
        for c_, val in enumerate(row, 1): ws.cell(row=r, column=c_, value=val)
    wb.save(x); excel_master.import_master(x, db, v)
    s.set("login_batch_size", 2); s.set("login_first", True)   # optional mode, off by default
    ids = [db.client_by_code(k)["id"] for k in ("C1", "C2", "C7", "C6")]   # C6 has a wrong password
    db.save_selection("common", selection.Selection(matrix={"2026-27":["Q1"]}, forms=["130","131","133"]).to_dict())
    s.set("all_forms_start", True)
    jobs, _ = selection.resolve(db, ids, ["26Q"], all_forms=True)
    p = OrderPortal(s, auto_captcha=True)
    e = eng.Engine(db, v, s, UI("Done"), portal_factory=lambda: p)
    run_engine(e, eng.MODE_FULL, jobs, ids)
    ev = p.events
    # round 1 = first two clients: both logins come before any request of round 1
    first_req = next(i for i, x in enumerate(ev) if x[0] == "request")
    assert [x[0] for x in ev[:first_req]] == ["login", "login"], ev[:first_req + 1]
    # round 2 logins also happen together, after round 1 finished
    logins = [i for i, x in enumerate(ev) if x[0] == "login"]
    assert len(logins) == 4 and logins[2] + 1 == logins[3]
    # requests carry the right client's TAN (sessions did not mix)
    tans = {db.client(i)["tan"] for i in ids}
    assert all(x[1] in tans for x in ev if x[0] == "request")
    rows = db.tasks_view()
    good = [r for r in rows if r["client_code"] in ("C1", "C2", "C7")]
    assert good and {r["status"] for r in good} == {COMPLETED}
    assert {r["status"] for r in rows if r["client_code"] == "C6"} == {FAILED}
    assert e.p.clients_done == 4



def test_multi_client_strictly_one_by_one_by_default():
    s, db, v = setup(); x = Path(HOME)/"c10.xlsx"; make_excel(x); excel_master.import_master(x, db, v)
    from app.settings import DEFAULTS
    assert DEFAULTS["login_first"] is False and DEFAULTS["reuse_existing_requests"] is False
    s.set("login_first", False)
    ids = [db.client_by_code(k)["id"] for k in ("C1", "C2")]
    db.save_selection("common", selection.Selection(matrix={"2026-27":["Q1","Q2"]}, forms=["131"]).to_dict())
    jobs, _ = selection.resolve(db, ids, ["26Q"])
    p = OrderPortal(s, auto_captcha=True)
    e = eng.Engine(db, v, s, UI("Done"), portal_factory=lambda: p)
    run_engine(e, eng.MODE_FULL, jobs, ids)
    kinds = [k for k, _ in p.events]
    # login A, A's requests ..., login B, B's requests ...  (never two logins in a row)
    assert kinds[0] == "login" and kinds.count("login") == 2
    second = kinds.index("login", 1)
    assert all(k == "request" for k in kinds[1:second]) and all(k == "request" for k in kinds[second + 1:])
    assert {r["status"] for r in db.tasks_view()} == {COMPLETED}


def test_new_download_replaces_old_files_and_clear_history():
    s, db, v = setup(); x = Path(HOME)/"c11.xlsx"; make_excel(x); excel_master.import_master(x, db, v)
    c1 = db.client_by_code("C1")["id"]
    db.save_selection("common", selection.Selection(matrix={"2026-27":["Q1"]}, forms=["131"]).to_dict())
    jobs, _ = selection.resolve(db, [c1], ["26Q"])
    e = eng.Engine(db, v, s, UI("Done"), portal_factory=lambda: SimulatedPortal(s, auto_captcha=True))
    run_engine(e, eng.MODE_FULL, jobs, [c1])
    t = db.tasks_view(client_id=c1)[0]; folder = Path(t["output_dir"])
    old_zip = Path(t["zip_path"]); first_pdfs = sorted(p.name for p in folder.glob("*.pdf"))
    (folder / "OLD_EXTRA_131_ZZZZZ9999Z_Q1_2026-27.pdf").write_bytes(b"%PDF old")   # left-over from before
    assert old_zip.exists() and first_pdfs
    run_engine(e, eng.MODE_FULL, jobs, [c1])                    # new initiate + download for same period
    t2 = db.tasks_view(client_id=c1)[0]
    zips = list((folder / "_TRACES_zip").glob("*.zip"))
    assert t2["status"] == COMPLETED and len(zips) == 1 and zips[0] != old_zip and not old_zip.exists()
    assert not (folder / "OLD_EXTRA_131_ZZZZZ9999Z_Q1_2026-27.pdf").exists()
    assert t2["pdf_count"] == len(list(folder.glob("*.pdf"))) > 0
    assert any("replaced" in (h["detail"] or "") for h in db.history_view())
    # clear pending keeps completed; clear history removes everything but clients
    db.ensure_task(c1, "2025-26", "Q1", "131", "26Q")           # a queued (pending) item
    assert db.clear_pending() == 1 and len(db.tasks_view()) == 1
    assert db.clear_history() == 1 and not db.tasks_view() and not db.history_view() and db.clients()
    assert folder.exists() and list(folder.glob("*.pdf"))          # files on disk untouched


def test_link_expiry_and_status():
    import datetime as dt
    from app.portal.base import classify_status, link_expired
    today = dt.date(2026, 12, 9)
    assert link_expired("Downloaded on 03-Nov-2026", today)
    assert link_expired("Downloaded on 21-Nov-2026", today)
    assert not link_expired("Downloaded on 08-Dec-2026", today)
    assert link_expired("Ready for Download | Link Valid till 01-Dec-2026", today)
    assert not link_expired("Ready for Download | Link Valid till 16-Dec-2026", today)
    assert classify_status("Request Initaited") == "REQUESTED"
    assert classify_status("No statement is available for the selected period") == "NO_DATA"
    assert classify_status("Downloaded") == "AVAILABLE"


def test_background_browser_never_waits_for_manual_step(tmp_path):
    from app.portal.base import ManualAttention
    from app.portal.traces import TracesPortal

    class S(dict):
        def get(self, k, d=None):
            return super().get(k, d)
    p = TracesPortal.__new__(TracesPortal)
    p._headless, p._hidden_window, p.page = True, False, None
    p.screenshot = lambda name: None
    p.dump_page_map = lambda name: None

    class UI:
        def ask_manual(self, *a, **k):
            raise AssertionError("must not ask the user to work in an invisible browser")
    try:
        p._assist(UI(), "Select period", "x")
    except ManualAttention as exc:
        assert "manual step" in str(exc)
    else:
        raise AssertionError("ManualAttention expected")


def test_settings_default_background(tmp_path):
    from app.settings import Settings
    s = Settings(tmp_path / "s.json")
    assert s.get("headless") is True and s.get("captcha_mode") == "dialog"


def test_mailto_passwords_are_repaired(tmp_path):
    from openpyxl import load_workbook
    from app import excel_master
    from app.database import Database
    from app.security import Vault
    p = tmp_path / "c.xlsx"
    excel_master.create_template(p, with_samples=False)
    wb = load_workbook(p); ws = wb["Clients"]
    hdr = [c.value for c in ws[1]]
    row = {"Client ID": "M1", "Client Name": "Mail Co", "TAN": "DEMS10017A", "User ID": "DEMS10017A",
           "Password": "mailto:Secret123@", "Active": "YES"}
    for k, v in row.items():
        ws.cell(row=3, column=hdr.index(k) + 1, value=v)
    wb.save(p)
    db = Database(tmp_path / "d.db"); v = Vault()
    excel_master.import_master(p, db, v)
    c = db.client_by_code("M1")
    assert v.decrypt(c["enc_password"]) == "Secret123@"
    # passwords stored by an older version are repaired at start-up
    db.x("UPDATE clients SET enc_password=? WHERE id=?", (v.encrypt("mailto:Old@pw"), c["id"]))
    assert excel_master.fix_stored_link_passwords(db, v) == 1
    assert v.decrypt(db.client(c["id"])["enc_password"]) == "Old@pw"

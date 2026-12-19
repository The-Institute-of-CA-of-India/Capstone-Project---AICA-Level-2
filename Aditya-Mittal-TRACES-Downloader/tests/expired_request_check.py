"""The DEMO STORE case: TRACES lists only old requests for the period ('Downloaded on 03-Nov-2026',
link expired, no Download button) and the period is still REQUESTED in the app from an earlier run.
START must initiate a new request and download it in the same login; REFRESH must do the same."""
import sys, os, tempfile, time; os.environ["TRACES_DL_HOME"] = tempfile.mkdtemp()
ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from pathlib import Path
from app import paths; paths.ensure_dirs()
from app.log_setup import setup_logging; setup_logging()
from app.settings import Settings; from app.database import Database; from app.security import Vault
from app import selection, engine as eng
from app.portal import selectors
from app.portal.traces import TracesPortal
import mock_traces_server; mock_traces_server.STATE["old_expired"] = True; mock_traces_server.start(8773)
B = "http://127.0.0.1:8773"
s = Settings(); s.set("login_url", B + "/auth/login/loginScreen"); s.set("headless", True); s.set("browser_channel", "chrome")
s.set("slow_mo_ms", 0); s.set("page_timeout_s", 15); s.set("converter_mode", "off"); s.set("download_root", tempfile.mkdtemp())
s.set("ready_wait_s", 60); s.set("ready_poll_s", 4); s.set("portal_mode", "live")
sel = selectors.load(); sel["new_site"]["cert_url"] = B + "/auth/generateDownloadForm16Traces/generateDownloadForm16"
db = Database(); v = Vault()
cid, _ = db.upsert_client({"client_code": "G2", "name": "DEMO STORE", "tan": "DEMB03379F", "user_id": "U", "enc_password": v.encrypt("goodpw"),
                           "active": 1, "form130": 0, "form131": 1, "form133": 0, "form131_statements": "", "default_fy": "", "notes": ""})
db.save_selection("common", selection.Selection(matrix={"2026-27": ["Q1", "Q2"]}, forms=["131"]).to_dict())
jobs, _ = selection.resolve(db, [cid], ["26Q"])
class UI:
    def ask_captcha(self, png, ctx): return "OK12"
    def ask_manual(self, t, m, b=("Done",)): print("MANUAL PROMPT:", t); return "Skip"
    def notify(self, m): pass
e = eng.Engine(db, v, s, UI(), portal_factory=lambda: TracesPortal(s, sel))

def mark_pending_from_earlier_run():
    for j in jobs:
        t = db.ensure_task(j.client_id, j.fy, j.quarter, j.form, j.statement)
        db.update_task(t["id"], "REQUESTED", "earlier run", status="REQUESTED", request_no=f"T131-2026-27-{j.quarter}",
                       zip_path=None)

for mode in (eng.MODE_FULL, eng.MODE_REFRESH):
    mark_pending_from_earlier_run()
    t0 = time.time(); e.start(mode, jobs if mode == eng.MODE_FULL else [], [cid])
    while e.running: time.sleep(0.5)
    rows = db.tasks_view()
    for t in rows:
        print(mode, t["quarter"], t["status"], Path(t["zip_path"]).name if t["zip_path"] else "-", (t["last_error"] or "")[:80])
    assert all(t["zip_path"] and Path(t["zip_path"]).exists() for t in rows), f"{mode}: not downloaded"
    print(f"{mode.upper()} OK in {int(time.time()-t0)} s - expired requests replaced by new ones and downloaded")

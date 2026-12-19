"""Whole engine + real browser driver against the TRACES imitation: one client, Form 131 Q1 + Q2
(the GSL case) must be initiated AND downloaded in the same login."""
import sys, os, tempfile, time; os.environ["TRACES_DL_HOME"] = tempfile.mkdtemp()
ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from pathlib import Path
from app import paths; paths.ensure_dirs()
from app.log_setup import setup_logging; setup_logging()
from app.settings import Settings; from app.database import Database; from app.security import Vault
from app import selection, engine as eng
from app.portal import selectors
from app.portal.traces import TracesPortal
import mock_traces_server; mock_traces_server.start(8771)
B = "http://127.0.0.1:8771"
s = Settings(); s.set("login_url", B + "/auth/login/loginScreen"); s.set("headless", True); s.set("browser_channel", "chrome")
s.set("slow_mo_ms", 0); s.set("page_timeout_s", 15); s.set("converter_mode", "off"); s.set("download_root", tempfile.mkdtemp())
s.set("ready_wait_s", 60); s.set("ready_poll_s", 4); s.set("portal_mode", "live")
sel = selectors.load(); sel["new_site"]["cert_url"] = B + "/auth/generateDownloadForm16Traces/generateDownloadForm16"
db = Database(); v = Vault()
cid, _ = db.upsert_client({"client_code": "G1", "name": "DEMO CO", "tan": "DEMT00001A", "user_id": "U", "enc_password": v.encrypt("goodpw"),
                           "active": 1, "form130": 0, "form131": 1, "form133": 0, "form131_statements": "", "default_fy": "", "notes": ""})
db.save_selection("common", selection.Selection(matrix={"2026-27": ["Q1", "Q2"]}, forms=["131"]).to_dict())
jobs, _ = selection.resolve(db, [cid], ["26Q"])
class UI:
    prompts = []
    def ask_captcha(self, png, ctx): return "OK12"
    def ask_manual(self, t, m, b=("Done",)): self.prompts.append(t); return "Skip"
    def notify(self, m): pass
ui = UI(); e = eng.Engine(db, v, s, ui, portal_factory=lambda: TracesPortal(s, sel))
t0 = time.time(); e.start(eng.MODE_FULL, jobs, [cid])
while e.running: time.sleep(0.5)
for t in db.tasks_view():
    print(t["quarter"], t["status"], Path(t["zip_path"]).name if t["zip_path"] else "-")
print(f"took {int(time.time()-t0)} s, prompts: {ui.prompts}")
assert all(t["status"] in ("DOWNLOADED", "MANUAL", "COMPLETED") and t["zip_path"] for t in db.tasks_view()), "not downloaded"
print("ENGINE LIVE CHECK OK - initiated and downloaded in one login")
# second run (the GSI case): TRACES now shows 'Downloaded on ...' and refuses a duplicate request
e.start(eng.MODE_FULL, jobs, [cid])
while e.running: time.sleep(0.5)
for t in db.tasks_view():
    print("2nd run:", t["quarter"], t["status"], Path(t["zip_path"]).name if t["zip_path"] else "-")
assert all(t["zip_path"] and Path(t["zip_path"]).exists() for t in db.tasks_view()), "2nd run not downloaded"
print("SECOND RUN OK - 'Downloaded' requests fetched again")

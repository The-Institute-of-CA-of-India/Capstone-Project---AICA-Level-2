"""Chrome in the background: if the TRACES login page does not render headless, the app must switch by
itself to a hidden (off-screen) Chrome window and carry on - no manual step, nothing shown.
Needs a display (run under xvfb-run on Linux)."""
import sys, os, tempfile, time; os.environ["TRACES_DL_HOME"] = tempfile.mkdtemp()
ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from pathlib import Path
from app import paths; paths.ensure_dirs()
from app.log_setup import setup_logging; setup_logging()
from app.settings import Settings; from app.database import Database; from app.security import Vault
from app import selection, engine as eng
from app.portal import selectors
from app.portal.traces import TracesPortal
import mock_traces_server; mock_traces_server.STATE["blank_logins"] = 1; mock_traces_server.start(8775)
B = "http://127.0.0.1:8775"
s = Settings(); s.set("login_url", B + "/auth/login/loginScreen"); s.set("headless", True); s.set("browser_channel", "chrome")
s.set("slow_mo_ms", 0); s.set("page_timeout_s", 15); s.set("converter_mode", "off"); s.set("download_root", tempfile.mkdtemp())
s.set("ready_wait_s", 60); s.set("ready_poll_s", 4); s.set("portal_mode", "live")
sel = selectors.load(); sel["new_site"]["cert_url"] = B + "/auth/generateDownloadForm16Traces/generateDownloadForm16"
db = Database(); v = Vault()
cid, _ = db.upsert_client({"client_code": "F1", "name": "FALLBACK", "tan": "DEMT00001A", "user_id": "U", "enc_password": v.encrypt("goodpw"),
                           "active": 1, "form130": 0, "form131": 1, "form133": 0, "form131_statements": "", "default_fy": "", "notes": ""})
db.save_selection("common", selection.Selection(matrix={"2026-27": ["Q1"]}, forms=["131"]).to_dict())
jobs, _ = selection.resolve(db, [cid], ["26Q"])
class UI:
    def ask_captcha(self, png, ctx): return "OK12"
    def ask_manual(self, t, m, b=("Done",)): raise AssertionError("manual prompt in background mode: " + t)
    def notify(self, m): pass
holder = {}
def factory():
    holder["p"] = TracesPortal(s, sel); return holder["p"]
e = eng.Engine(db, v, s, UI(), portal_factory=factory)
e.start(eng.MODE_FULL, jobs, [cid])
while e.running: time.sleep(0.5)
t = db.tasks_view()[0]
print(t["quarter"], t["status"], Path(t["zip_path"]).name if t["zip_path"] else "-")
assert t["zip_path"] and Path(t["zip_path"]).exists(), "not downloaded"
print("BACKGROUND FALLBACK OK - switched to hidden Chrome window and downloaded")

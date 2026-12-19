"""FULL CHAIN, as on a real run: login -> initiate request -> wait until ready -> download the ZIP ->
the real TRACES PDF Generation Utility makes the PDFs -> filed in the client folder -> COMPLETED.
The TRACES imitation serves a real TRACES certificate ZIP, so this needs (Windows only):
  tools/pdf_utility/pdf_generation_utility.exe  and  a real ZIP + its TAN, by default
  tools/*_FORM131_2026_Q1_*.zip with TAN in env FULL_CHAIN_TAN (or the sample client DEMS10017A).
    python tests/full_chain_check.py"""
import sys, os, tempfile, time; os.environ["TRACES_DL_HOME"] = tempfile.mkdtemp()
ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from pathlib import Path
zips = sorted((ROOT / "tools").glob("*_FORM131_*_Q1_*.zip"))
if not sys.platform.startswith("win") or not zips or not (ROOT / "tools" / "pdf_utility" / "pdf_generation_utility.exe").exists():
    print("SKIPPED - needs Windows, tools/pdf_utility and a real TRACES Form 131 Q1 ZIP in tools/"); sys.exit(0)
TAN = os.environ.get("FULL_CHAIN_TAN", "DEMS10017A")
from app import paths; paths.ensure_dirs()
from app.log_setup import setup_logging; setup_logging()
from app.settings import Settings; from app.database import Database; from app.security import Vault
from app import selection, engine as eng, pdf_utility
from app.portal import selectors
from app.portal.traces import TracesPortal
import mock_traces_server; mock_traces_server.REAL_ZIP["path"] = str(zips[-1]); mock_traces_server.start(8779)
B = "http://127.0.0.1:8779"
out_root = Path(tempfile.mkdtemp())
s = Settings(); s.set("login_url", B + "/auth/login/loginScreen"); s.set("headless", True); s.set("browser_channel", "chrome")
s.set("slow_mo_ms", 0); s.set("page_timeout_s", 15); s.set("converter_mode", "utility"); s.set("pdf_utility_exe", "")
s.set("converter_timeout_min", 5); s.set("download_root", str(out_root)); s.set("pdf_dsc", False)
s.set("ready_wait_s", 60); s.set("ready_poll_s", 4); s.set("portal_mode", "live")
sel = selectors.load(); sel["new_site"]["cert_url"] = B + "/auth/generateDownloadForm16Traces/generateDownloadForm16"
db = Database(); v = Vault()
cid, _ = db.upsert_client({"client_code": "FC1", "name": "FULL CHAIN", "tan": TAN, "user_id": "U", "enc_password": v.encrypt("goodpw"),
                           "active": 1, "form130": 0, "form131": 1, "form133": 0, "form131_statements": "", "default_fy": "", "notes": ""})
db.save_selection("common", selection.Selection(matrix={"2026-27": ["Q1"]}, forms=["131"]).to_dict())
jobs, _ = selection.resolve(db, [cid], ["26Q"])
class UI:
    prompts = []
    def ask_captcha(self, png, ctx): return "OK12"
    def ask_manual(self, t, m, b=("Done",)): self.prompts.append(t); return "Skip"
    def notify(self, m): pass
ui = UI(); e = eng.Engine(db, v, s, ui, portal_factory=lambda: TracesPortal(s, sel))
t0 = time.time(); e.start(eng.MODE_FULL, jobs, [cid])
while e.running: time.sleep(0.5)
pdf_utility.shutdown()
rows = db.tasks_view()
for t in rows:
    print(t["form"], t["fy"], t["quarter"], t["status"], "pdfs:", t["pdf_count"], "|", (t["last_error"] or "")[:150])
pdfs = sorted(out_root.rglob("*.pdf"))
print(f"took {int(time.time() - t0)} s; {len(pdfs)} PDF(s) in", pdfs[0].parent if pdfs else out_root, "| prompts:", ui.prompts)
assert rows and all(t["status"] == "COMPLETED" and t["pdf_count"] > 0 for t in rows), "not completed"
assert pdfs and all(p.read_bytes()[:5] == b"%PDF-" for p in pdfs), "no valid PDFs"
assert all("_TRACES_zip" in str(z) for z in out_root.rglob("*.zip")), "ZIP not filed in _TRACES_zip"
print("FULL CHAIN OK - request, download, real PDF utility, filed")

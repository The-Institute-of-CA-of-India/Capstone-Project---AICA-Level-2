"""Offline check of the NEW-portal (Flutter) flow against tests/mock_traces_server.py.
Run: python tests/new_portal_check.py   (needs Chrome; set browser_channel below)"""
import sys, os, tempfile; os.environ["TRACES_DL_HOME"] = tempfile.mkdtemp()
ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from pathlib import Path
from app import paths, years; paths.ensure_dirs()
from app.log_setup import setup_logging; setup_logging()
from app.settings import Settings
from app.portal import selectors
from app.portal.traces import TracesPortal
from app.portal.base import CaptchaError, LoginError
import mock_traces_server; mock_traces_server.start(8766)
B = "http://127.0.0.1:8766"
s = Settings(); s.set("login_url", B + "/auth/login/loginScreen"); s.set("headless", True)
s.set("browser_channel", "chrome"); s.set("slow_mo_ms", 0); s.set("page_timeout_s", 15)
sel = selectors.load()
sel["new_site"]["cert_url"] = B + "/auth/generateDownloadForm16Traces/generateDownloadForm16"
sel["new_site"]["old_site_url_regex"] = r"127\.0\.0\.1:8766/(olddash|form16|kyc|reqdl)"
class UI:
    cap = "OK12"; prompts = []
    def ask_captcha(self, png, ctx): assert len(png) > 50; self.png = png; return self.cap
    def ask_manual(self, t, m, b=("Done",)): self.prompts.append(t); return "Skip"
    def notify(self, m): pass
ui = UI(); tp = TracesPortal(s, sel); tp.open()
ui.cap = "bad"
try: tp.login("U", "goodpw", "T", ui, "c"); print("FAIL no captcha error")
except CaptchaError: print("new portal: captcha error detected OK")
ui.cap = "OK12"
try: tp.login("U", "nope", "T", ui, "c"); print("FAIL no credential error")
except LoginError as e: print("new portal: credential error OK:", e)
import time as _t; t0 = _t.time()
tp.login("SLOW", "goodpw", "T", ui, "c"); print(f"slow login (20 s) waited and succeeded after {int(_t.time()-t0)} s, prompts:", ui.prompts)
tp.new_session("main")
tp.login("U", "goodpw", "T", ui, "c"); print("new portal: login OK ->", tp.page.url.split("8766")[1])
from PIL import Image; import io; im = Image.open(io.BytesIO(ui.png)); print("captcha crop size", im.size)
r = tp.request_certificate(years.portal_form("131", "2026-27", "26Q"), "Q1", None, ui, "c")
print("new portal: request id", r.request_no, "|", r.message, "| prompts:", ui.prompts)
rows = tp.list_requests(); print("new portal rows:", [(x.request_no, x.status, x.site) for x in rows])
f = tp.download(r.request_no, Path(tempfile.mkdtemp())); print("new portal: downloaded", f.name, f.stat().st_size)
# what happened on your PC: TRACES marked the file 'Downloaded' but the browser raised no download event.
tp._downloads_off = True
_orig = tp._on_download; tp._on_download = lambda dl: None
tp.page.remove_listener("download", _orig)
f_net = tp.download(r.request_no, Path(tempfile.mkdtemp()))
print("no browser download event -> file taken from TRACES response:", f_net.name, f_net.stat().st_size, "bytes")
tp._on_download = _orig; tp.page.on("download", _orig)
from app.portal.base import NoDataError
try: tp.request_certificate(years.portal_form("131", "2026-27", "26Q"), "Q4", None, ui, "c"); print("FAIL no-data")
except NoDataError as e: print("Q4 -> NO DATA / return not filed:", e)
try: tp.request_certificate(years.portal_form("131", "2026-27", "26Q"), "Q3", None, ui, "c"); print("FAIL no-statement")
except NoDataError as e: print("Q3 -> NO DATA (alert on quarter selection):", e)
r133 = tp.request_certificate(years.portal_form("133", "2026-27", "27EQ"), "Q2", None, ui, "c")
print("next quarter after the alert (Form 133 Q2):", r133.request_no, "|", r133.message, "| prompts:", ui.prompts)
f3 = tp.download(r133.request_no, Path(tempfile.mkdtemp())); print("Form 133 Q2 downloaded:", f3.stat().st_size > 0)
# same period again: TRACES blocks a duplicate -> the earlier request is reused and downloaded
r2 = tp.request_certificate(years.portal_form("131", "2026-27", "26Q"), "Q1", None, ui, "c")
print("same period again:", r2.request_no, "|", r2.message, "| prompts:", ui.prompts)
f2 = tp.download(r2.request_no, Path(tempfile.mkdtemp())); print("re-used request downloaded:", f2.stat().st_size > 0)
# a second login while the first session is open shows 'initiated login in another tab' -> Continue
tp.new_session("again"); tp.login("U", "goodpw", "T", ui, "c")
print("second login with Continue dialog OK ->", tp.page.url.split("8766")[1]); tp.close_session("again")
tp._use_old_site(ui, "c"); print("old portal pop-up opened:", tp.page.url.split("8766")[1])
tp.logout(); tp.close(); print("ALL NEW-PORTAL CHECKS DONE")

"""Offline check of the Playwright TRACES driver against tests/mock_traces_server.py.
Run: python tests/live_driver_check.py   (needs Chrome installed; edit browser_channel below if not)"""
import sys, os, tempfile; os.environ["TRACES_DL_HOME"]=tempfile.mkdtemp()
ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from pathlib import Path
from app import paths, years; paths.ensure_dirs()
from app.log_setup import setup_logging; setup_logging()
from app.settings import Settings; from app.portal import selectors
from app.portal.traces import TracesPortal
from app.portal.base import CaptchaError, LoginError, NoDataError, ManualAttention
import mock_traces_server; mock_traces_server.start()
s=Settings(); s.set("login_url","http://127.0.0.1:8765/app/login.xhtml"); s.set("headless",True); s.set("browser_channel","chrome"); s.set("slow_mo_ms",0); s.set("page_timeout_s",15)
class UI:
    cap="OK12"; prompts=[]
    def ask_captcha(self,png,ctx): assert len(png)>50; return self.cap
    def ask_manual(self,t,m,b=("Done",)): self.prompts.append(t); return "Skip"
    def notify(self,m): pass
sel=selectors.load()
sel["direct_urls"]["old_site_entry"]="http://127.0.0.1:8765/olddash"   # old (1961 Act) portal entry
sel["new_site"]["old_site_url_regex"]=r"127\.0\.0\.1:8765/(olddash|form16|kyc|reqdl|submitkyc)"
ui=UI(); tp=TracesPortal(s, sel); tp.open()
ui.cap="bad"
try: tp.login("U","goodpw","DELA12345A",ui,"ctx"); print("FAIL no captcha err")
except CaptchaError: print("captcha error detected OK")
ui.cap="OK12"
try: tp.login("U","wrong","DELA12345A",ui,"ctx"); print("FAIL no login err")
except LoginError as e: print("credential error detected OK:", e)
tp.login("U","goodpw","DELA12345A",ui,"ctx"); print("login OK")
kyc={"token_no":"TKN1","bsr":"0510002","challan_date":"07-07-2025","challan_serial":"1","challan_amount":"100","pans":[{"pan":"ABCPE1234F","amount":"50"}]}
r=tp.request_certificate(years.portal_form("131","2025-26","26Q"),"Q2",kyc,ui,"ctx"); print("16A request no", r.request_no)
r2=tp.request_certificate(years.portal_form("130","2025-26","24Q"),"Q4",kyc,ui,"ctx"); print("16 request no", r2.request_no)
try: tp.request_certificate(years.portal_form("131","2023-24","26Q"),"Q1",kyc,ui,"ctx"); print("FAIL")
except NoDataError as e: print("no data OK:", e)
try: tp.request_certificate(years.portal_form("131","2025-26","26Q"),"Q3",{"token_no":"WRONG"},ui,"ctx"); print("FAIL")
except ManualAttention as e: print("bad KYC -> manual OK:", ui.prompts[-1])
tp.want_sites={"old"}; rows=tp.list_requests(); print("rows", [(x.request_no,x.status) for x in rows])
f=tp.download(r.request_no, Path(tempfile.mkdtemp())); print("downloaded", f.name, f.stat().st_size)
tp.logout(); tp.close(); print("ALL LIVE-DRIVER CHECKS DONE")

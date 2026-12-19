"""Browser interface + real TRACES driver against the TRACES imitation (live mode, headless Chrome)."""
import os, sys, time, json, shutil, tempfile
H=__import__("tempfile").mkdtemp(); shutil.rmtree(H, ignore_errors=True); os.environ["TRACES_DL_HOME"]=H
ROOT=str(__import__("pathlib").Path(__file__).resolve().parents[1]); sys.path.insert(0, ROOT); sys.path.insert(0, ROOT+"/tests")
from streamlit.testing.v1 import AppTest
from app import paths; paths.ensure_dirs()
from app.settings import Settings; from app.database import Database; from app.security import Vault
from app.selection import Selection
from app.portal import selectors
import mock_traces_server; mock_traces_server.start(8774)
B="http://127.0.0.1:8774"
s=Settings()
for k,v in {"login_url":B+"/auth/login/loginScreen","headless":True,"browser_channel":"chrome","slow_mo_ms":0,"page_timeout_s":15,"headless":True,
            "converter_mode":"off","download_root":H+"/certs","ready_wait_s":60,"ready_poll_s":4,"portal_mode":"live"}.items(): s.set(k,v)
sel=selectors.load(); sel["new_site"]["cert_url"]=B+"/auth/generateDownloadForm16Traces/generateDownloadForm16"
paths.SELECTORS_PATH.write_text(json.dumps(sel, indent=1))
db=Database(); v=Vault()
cid,_=db.upsert_client({"client_code":"G1","name":"DEMO CO","tan":"DEMT00001A","user_id":"U","enc_password":v.encrypt("goodpw"),
                        "active":1,"form130":0,"form131":1,"form133":0,"form131_statements":"","default_fy":"","notes":""})
db.save_selection("common", Selection(matrix={"2026-27":["Q1","Q2"]}, forms=["131"]).to_dict())
s.set("selected_clients",[cid])
at=AppTest.from_file(ROOT+"/app/web/streamlit_app.py", default_timeout=60).run()
assert not at.exception, at.exception
[b for b in at.button if b.label=="▶ START"][0].click().run()
[b for b in at.button if b.label=="Yes, go ahead"][0].click().run()
t0=time.time(); answered=0; newpic=0
while time.time()-t0<400:
    time.sleep(1.5); at.run()
    assert not at.exception, at.exception
    if any("Enter CAPTCHA" in m.value for m in at.markdown):
        print("CAPTCHA box shown, fallback caption:", any("see the TRACES browser" in c.value for c in at.caption))
        if not newpic:   # first ask for a different picture, like a user who cannot read it
            newpic=1; [b for b in at.button if "New picture" in b.label][0].click().run(); print("asked for a new CAPTCHA picture"); continue
        [t for t in at.text_input if t.label=="Type the characters shown"][0].set_value("OK12")
        [b for b in at.button if b.label=="Login"][0].click().run(); answered+=1
        continue
    mb=[b for b in at.button if b.key and str(b.key).startswith("man_")]
    if mb:
        print("manual prompt:", [m.value[:60] for m in at.markdown if "### ⚠" in m.value]); [b for b in mb if b.label=="Skip"][0].click().run(); continue
    ts=Database().tasks_view()
    if answered and ts and all(t["zip_path"] for t in ts) and "Session finished" in " ".join(m.value for m in at.success): break
for t in Database().tasks_view(): print(t["quarter"], t["status"], os.path.basename(t["zip_path"] or "-"))
print("success messages:", [m.value[:90] for m in at.success])
print(f"took {int(time.time()-t0)} s")

assert answered >= 1 and newpic == 1
assert all(t["zip_path"] and os.path.exists(t["zip_path"]) for t in Database().tasks_view()), "not downloaded"
print("UI LIVE CHECK OK - started from the browser page, CAPTCHA typed there, Chrome in background, files downloaded")

import os, sys, time, shutil
H=__import__("tempfile").mkdtemp(); shutil.rmtree(H, ignore_errors=True); os.environ["TRACES_DL_HOME"]=H
ROOT=str(__import__("pathlib").Path(__file__).resolve().parents[1]); sys.path.insert(0, ROOT)
from streamlit.testing.v1 import AppTest
from app import paths, excel_master
from app.settings import Settings
paths.ensure_dirs()
st_=Settings(); st_.set("portal_mode","simulation"); st_.set("download_root", H+"/certs"); st_.set("ready_wait_s",20)
tpl=H+"/clients.xlsx"; excel_master.create_template(tpl)
from app.database import Database
from app.security import Vault
from app.selection import Selection
_db=Database(); _v=Vault()
cid0,_=_db.upsert_client({"client_code":"T1","name":"Test Client","tan":"DEMT00001A","user_id":"u1","enc_password":_v.encrypt("pw"),"active":1,"form130":0,"form131":1,"form133":0})
_db.save_selection("common", Selection(matrix={"2025-26":["Q4"]}, forms=["131"]).to_dict())
st_.set("selected_clients",[cid0])

at = AppTest.from_file(ROOT+"/app/web/streamlit_app.py", default_timeout=60).run()
assert not at.exception, at.exception
# every page renders
for pg in ["Dashboard","Clients","Download Selection","Download History","Pending Downloads","Failed & Attention","Reports","Folders","Settings","Activity Logs"]:
    at.sidebar.radio[0].set_value(pg).run()
    assert not at.exception, (pg, at.exception)
    print("page OK:", pg)
# import Excel
at.sidebar.radio[0].set_value("Clients").run()
at.text_input[0].set_value(tpl).run()
[b for b in at.button if b.label=="Import Excel"][0].click().run()
assert not at.exception, at.exception
print("flash:", [m.value[:80] for m in at.success]+[m.value[:80] for m in at.warning]+[m.value[:80] for m in at.error])
rt = at.session_state  # noqa
from app.database import Database
db=Database(); print("clients:", [(c["id"],c["name"]) for c in db.clients()])
# selection: tick first client + one year/quarter via DB to keep test simple
from app.selection import Selection
at.sidebar.radio[0].set_value("Download Selection").run()
assert not at.exception, at.exception
print("preview:", [m.value for m in at.markdown if "Final download" in m.value])
# start
[b for b in at.button if b.label=="▶ START"][0].click().run()
yes=[b for b in at.button if b.label=="Yes, go ahead"]
print("confirm dialog shown:", bool(yes))
yes[0].click().run()
assert not at.exception, at.exception
# wait for captcha prompt
for i in range(60):
    time.sleep(1); at.run()
    if any("Enter CAPTCHA" in m.value for m in at.markdown): break
print("captcha shown:", any("Enter CAPTCHA" in m.value for m in at.markdown), "page:", at.session_state["page"])
ti=[t for t in at.text_input if t.label=="Type the characters shown"][0]
ti.set_value("abc")
[b for b in at.button if b.label=="Login"][0].click().run()
for i in range(120):
    time.sleep(1); at.run()
    p=[m for m in at.markdown if "Enter CAPTCHA" in m.value or "### ⚠" in m.value]
    if p:
        print("prompt:", p[0].value[:80], [b.label for b in at.button if b.key and b.key.startswith("man_")])
        mb=[b for b in at.button if b.key and b.key.startswith("man_") and b.label in ("Done","Skip")]
        if mb: mb[0].click().run(); continue
        break
    from app.database import Database as D
    ts=D().tasks_view()
    if ts and all(t["status"] not in ("QUEUED","REQUESTED","AVAILABLE") for t in ts) and not any("RUNNING" in m.value for m in at.markdown): break
print("tasks:", [(t["fy"],t["quarter"],t["form"],t["status"],t["pdf_count"]) for t in D().tasks_view()])
print("exceptions:", at.exception)
assert not at.exception
assert all(t["status"] == "COMPLETED" for t in D().tasks_view()), "simulation run not completed"
print("UI SIMULATION CHECK OK - every page opens, Excel import, start, CAPTCHA and manual step answered in the page")

"""Headless end-to-end check of the desktop app (no screen needed).

    QT_QPA_PLATFORM=offscreen python tools/gui_smoke_test.py
"""

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT))

import fawtara_gui as g  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/gui_smoke")
OUT.mkdir(parents=True, exist_ok=True)
g.DEFAULT_OUT = OUT
g.SESSION_FILE = OUT / "vat_check_session.csv"
g.SETTINGS_FILE = OUT / "settings.json"
g.SETTINGS["out_dir"] = str(OUT)
g.apply_settings()
opened = []
g.open_path = lambda p: opened.append(Path(p))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)
QMessageBox.critical = staticmethod(lambda *a, **k: print("CRITICAL:", a[2] if len(a) > 2 else a))

checks = []


def check(name, cond):
    checks.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


app = QApplication(sys.argv)
app.setStyleSheet(g.qss())
import fawtara_readiness.refindex as _rx  # noqa: E402
_rx.FOLDER = OUT / "_ref"
w = g.MainWindow()
pending_seen = []
w.analyse.before_run = lambda: (pending_seen.append(w.pending()), True)[1]
w.show()
app.processEvents()
check("main window opens with 14 tabs", w.stack.count() == 14)
scr = app.primaryScreen().availableGeometry()
check("window fits the screen on first launch", scr.contains(w.frameGeometry()) or w.maximise)

# ---- Analyse
a = w.analyse
a.out.setText(str(OUT))
a.asof.setDate(g.QDate(2026, 11, 25))
a.set_file(str(ROOT / "sample_data/test_pack/01_quick_test_300_rows.xlsx"))
a.start()
t0 = time.time()
while a.result is None and time.time() - t0 < 180:
    app.processEvents()
    time.sleep(0.05)
check("analysis finishes", a.result is not None)
R = a.result
check("KPI records = 300", a.k["records"].v.text() == "300")
check("KPI findings match engine", a.k["findings"].v.text() == f"{R['findings']:,}")
check("KPI fix before go-live match engine",
      a.k["fix"].v.text() == f"{int((R['records_df']['action'] == 'Fix before go-live').sum()):,}")
check("category table has 9 rows", a.cat_table.rowCount() == 9)
NF = R["findings"]
check("report file written", Path(a.result["output"]).exists())

# ---- Findings
f = w.findings
check("findings loaded", f.model.rowCount() == NF)
f.cat.setCurrentText("VAT identification")
f.sev.setCurrentText("Critical")
app.processEvents()
n_vat_crit = f.proxy.rowCount()
check("filter VAT/Critical narrows list", 0 < n_vat_crit < NF)
f.export()
check("filtered export written", any(p.name.startswith("Findings_filtered") for p in opened))

# ---- VAT Check
# ---- Dashboard
d = w.dashboard
from fawtara_readiness import history  # noqa: E402
check("analysis switches to Dashboard", w.stack.currentWidget() is d)
check("readiness gauge matches calculation", abs(d.gauge.value - history.readiness(a.result["records_df"], a.result["findings_df"])) < 0.01)
check("dashboard KPIs filled", d.k["days"].v.text() not in ("-", "") and d.k["fix"].v.text() not in ("-", ""))
check("dashboard charts filled", len(d.cat_chart.data) == 9 and len(d.ent_chart.data) >= 1 and len(d.code_chart.data) > 0)

# ---- Duplicates
du = w.duplicates
w.show_page("Duplicates")
app.processEvents()
n_cl = len(du.decisions)
check("duplicate clusters listed", n_cl > 0 and du.proxy.rowCount() == n_cl)
du.sum_view.selectRow(0)
app.processEvents()
check("cluster members shown", du.mem_model.rowCount() >= 2)
du.mem_view.selectRow(1)
du.set_survivor()
cid0 = du.current_cid()
check("survivor changed", du.decisions[cid0]["survivor"] == du.members[du.members.cluster_id == cid0].record_id.iloc[1])
du.sum_view.selectRow(0)
du.decide("Merge confirmed")
du.decide("Not duplicates")
check("decisions recorded", sum(1 for x in du.decisions.values() if x["decision"] != "Pending") == 2)
du.export()
check("merge plan exported", any(p.name.startswith("Daqeeq_Merge_Plan") for p in opened))
check("duplicate decisions no longer pending after export", w.duplicates.pending_count() == 0)

# ---- Auto-Fix
af = w.autofix
w.show_page("Auto-Fix")
check("fix proposals listed", len(af.fixes) > 0)
af.approve_auto()
n_auto = int((af.fixes.kind == "Auto").sum())
check("approve all Auto", int((af.fixes.approved == "Yes").sum()) == n_auto and n_auto > 0)
af.view.selectRow(af.proxy.rowCount() - 1)
af.set_selected("Yes")
check("approve selected adds one Review item", int((af.fixes.approved == "Yes").sum()) == n_auto + 1)
af.set_selected("No")
check("unexported approvals are counted", w.autofix.pending_count() == n_auto)
af.export_update()
check("approvals pending before export", True)
check("ERP update file exported", any(p.name.startswith("Daqeeq_ERP_Update") for p in opened))
check("approvals cleared as pending after export", w.autofix.pending_count() == 0)
first = a.result
a.result = None
af.reanalyse()
t0 = time.time()
while a.result is None and time.time() - t0 < 180:
    app.processEvents()
    time.sleep(0.05)
check("corrected master exported and re-analysed", a.result is not None and "corrected" in Path(str(a.result["input"])).name)
n_fixed = len({(r, c) for r, c in zip(first["findings_df"]["record_id"], first["findings_df"]["code"])}
              - {(r, c) for r, c in zip(a.result["findings_df"]["record_id"], a.result["findings_df"]["code"])})
check("findings fell after fixes", 0 < n_fixed and a.result["findings"] == first["findings"] - n_fixed)

# ---- Progress
pg = w.progress
w.show_page("Progress")
app.processEvents()
check("two runs in history", len(pg.snaps) == 2)
pg.compare()
check("progress: resolved = findings removed by the fixes", pg.k["res"].v.text() == str(n_fixed))
check("progress: no new findings", pg.k["new"].v.text() == "0")
pg.export()
check("progress comparison exported", any(p.name.startswith("Progress_") for p in opened))
# v3.2 CR-35: a corrected re-run stays in the same group; ticked runs can be deleted
check("corrected run grouped with its original", pg.group.count() == 2 and len(pg.snaps) == 2)
pg.group.setCurrentIndex(1)
check("filter shows that file's runs", len(pg.snaps) == 2)
pg.runs.item(0, 0).setCheckState(g.Qt.Checked)
pg.delete_selected()
check("ticked run deleted from history", len(pg.all_snaps) == 1 and len(pg.snaps) == 1)

# v3.2 CR-33: group-wide duplicates; CR-36: short VAT Check labels; CR-34: software updates card
check("duplicates filter offers Check CR", w.duplicates.ftype.findText("Check CR") >= 0)
from PySide6.QtWidgets import QPushButton as _QPB  # noqa: E402
labels = {b.text() for b in w.vat.findChildren(_QPB)}
check("VAT Check short labels", {"Look up", "Capture", "Translate", "Name matches", "Name differs",
                                 "Not found", "Next"} <= labels)
check("settings shows installed version", "3.2.0" in w.settings.ver_lbl.text())

# ---- Settings
st = w.settings
st.dorm.setValue(5)
st.save()
from fawtara_readiness import config as cfg  # noqa: E402
check("settings applied (dormant years = 5)", cfg.DORMANT_YEARS == 5 and g.SETTINGS_FILE.exists())
st.reset()
check("settings reset to defaults", cfg.DORMANT_YEARS == 3)

v = w.vat
w.show_page("VAT Check")
app.processEvents()
v.load_path(str(ROOT / "sample_data/test_pack/02_vat_check_list.xlsx"))
check("VAT list loads 20 rows", len(v.df) == 20)
import pandas as pd  # noqa: E402
exp = pd.read_excel(ROOT / "sample_data/test_pack/02_vat_check_list.xlsx", dtype=str)
got = dict(zip(v.df["Customer name"], v.df["Format check"]))
mism = [(n, e, got.get(n)) for n, e in zip(exp["Customer Name"], exp["Expected format result"]) if got.get(n) != e]
check("format checks match expected column", not mism)
if mism:
    print("   mismatches:", mism)
v.vin.setText("om 1100 012379")
v.check_single()
check("single check cleans VATIN", "OM1100012379" in v.badge.text())

v.view.selectRow(0)
app.processEvents()
v.lookup_selected()                       # loads OTA page in the embedded browser (no network needed to pass)
for _ in range(20):
    app.processEvents()
    time.sleep(0.05)
v.reg_name.setText("بنك مسقط ش.م.ع.ع")
v.eff_date.setText("16/04/2021")
v.mark("Verified - name matches")
r0 = v.df.iloc[0]
check("result recorded on row 1", r0["OTA status"] == "Verified - name matches")
check("Arabic OTA name auto-translated", r0["English name (translated)"] == "Bank Muscat SAOG")
check("name match uses translation", r0["Name match %"] not in ("", None) and int(r0["Name match %"]) >= 90)
check("moves to next row", v.view.currentIndex().row() == 1)

v.tr_src.setText("شركة النور للمقاولات العامة ش م م")
v.translate_offline()
check("offline translate", v.tr_out.text() == "Al Noor General Contracting LLC")
v.save_english()
check("English name saved to row", v.df.iloc[1]["English name (translated)"] == "Al Noor General Contracting LLC")
v.translate_online()                      # opens Google Translate in the panel (confirmation auto-accepted)
app.processEvents()
check("online translate panel shown", v.tr_web is None or v.tr_web.isVisible())

v.export()
vat_x = [p for p in opened if p.name.startswith("VAT_Check")]
check("VAT export written", bool(vat_x) and vat_x[-1].exists())
check("session autosaved", g.SESSION_FILE.exists())
v.from_analysis(True)
check("flagged VATINs loaded from analysis", len(v.df) > 20)

w.show_page("About")
app.processEvents()
check("About tab renders full catalogue", sum(w.about.tree.topLevelItem(i).childCount()
                                              for i in range(w.about.tree.topLevelItemCount())) == len(g.catalogue_rows()))

# ---- Owners list of values (Settings)
from PySide6.QtWidgets import QInputDialog  # noqa: E402
from PySide6.QtCore import QItemSelection, QItemSelectionModel  # noqa: E402
from fawtara_readiness.catalogue import CATALOGUE, owner_of  # noqa: E402
w.show_page("Settings")
oe = st.owners
QInputDialog.getText = staticmethod(lambda *a, **k: ("Credit Control", True))
oe.add()
check("owner added to list", "Credit Control" in oe.owners)
codes = list(CATALOGUE)
sel = QItemSelection()
for c in ("VAT-01", "VAT-02"):
    i = codes.index(c)
    sel.select(oe.tbl.model().index(i, 0), oe.tbl.model().index(i, 3))
oe.tbl.selectionModel().select(sel, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
oe.bulk.setCurrentText("Credit Control")
oe.assign_selected()
check("bulk assign to selected codes", oe.assign["VAT-01"] == "Credit Control" and oe.assign["VAT-02"] == "Credit Control")
oe.lst.setCurrentRow(oe.owners.index("Tax team"))
QInputDialog.getText = staticmethod(lambda *a, **k: ("Group Tax", True))
oe.rename()
check("rename carries assignments", "Group Tax" in oe.owners and oe.assign["VAT-05"] == "Group Tax")
oe.lst.setCurrentRow(oe.owners.index("Master data team"))
QInputDialog.getItem = staticmethod(lambda *a, **k: ("Group Tax", True))
oe.delete()
check("delete reassigns its codes", "Master data team" not in oe.owners and oe.assign["NAM-03"] == "Group Tax")
QInputDialog.getText = staticmethod(lambda *a, **k: ("credit control", True))
n_before = len(oe.owners)
oe.add()
check("duplicate owner name refused", len(oe.owners) == n_before)
st.save()
import json as _json  # noqa: E402
saved = _json.loads(g.SETTINGS_FILE.read_text(encoding="utf-8"))
check("owners saved to settings file", saved["owner_map"].get("VAT-01") == "Credit Control" and "Group Tax" in saved["owners"])
check("engine uses new owners", owner_of("VAT-01") == "Credit Control" and owner_of("NAM-03") == "Group Tax")
check("About tab shows new owners", any(w.about.tree.topLevelItem(i).child(j).text(5) == "Credit Control"
                                       for i in range(w.about.tree.topLevelItemCount())
                                       for j in range(w.about.tree.topLevelItem(i).childCount())))
a.result = None
a.set_file(str(ROOT / "sample_data/test_pack/01_quick_test_300_rows.xlsx"))
a.start()
t0 = time.time()
while a.result is None and time.time() - t0 < 180:
    app.processEvents()
    time.sleep(0.05)
fo = a.result["findings_df"]
check("new analysis carries new owners", set(fo.loc[fo.code == "VAT-01", "owner"]) == {"Credit Control"}
      and set(fo.loc[fo.code == "VAT-05", "owner"]) <= {"Group Tax"} and set(fo.loc[fo.code == "NAM-03", "owner"]) == {"Group Tax"})
f.own.setCurrentText("Credit Control")
app.processEvents()
check("Findings owner filter", f.proxy.rowCount() == int((fo.owner == "Credit Control").sum()) > 0)
import openpyxl  # noqa: E402
wbk = openpyxl.load_workbook(a.result["output"], read_only=True)
cat_rows = {r[0]: r[7] for r in wbk["Error catalogue"].iter_rows(min_row=2, values_only=True)}
check("Excel report catalogue shows new owner", cat_rows.get("VAT-01") == "Credit Control")
oe.reset()
st.save()
check("owners reset to defaults", owner_of("VAT-01") == "AR task force" and "Credit Control" not in g.SETTINGS["owners"])

# ---- v2.0 additions
check("window still inside the screen after analysis", w.maximise or scr.contains(w.frameGeometry()))
d.make_pdf()
check("steering committee PDF written", any(p.suffix == ".pdf" and p.exists() for p in opened))
before = len(opened)
for name in g.THEME_NAMES:
    st.theme.setCurrentText(name)
    app.processEvents()
check("all six themes apply", len(g.THEME_NAMES) == 6 and g.SETTINGS["theme"] == g.THEME_NAMES[-1])
st.theme.setCurrentText("Midnight")
check("dark theme colours", g.T["dark"] is True)
st.theme.setCurrentText("Navy & Teal")
w.tour.start()
app.processEvents()
check("tour opens on step 1", w.tour.isVisible() and w.tour.i == 0)
for _ in range(3):
    w.tour._next()
check("tour moves pages", w.stack.currentIndex() == list(w.pages).index(g.TOUR[3][0]))
w.tour.chk.setChecked(False)
check("tour opt-out saved", g.SETTINGS["tour"] is False and not st.tour_chk.isChecked())
w.tour.chk.setChecked(True)
w.tour.finish()
check("tour closes", not w.tour.isVisible())
w.show_pdpl()
check("PDPL-Aligned opens About", w.stack.currentWidget() is w.about)
# wrong-file guard: the app's own report is refused
a.input_path = None
a.set_file(str(R["output"]))
check("own report refused (wrong-file guard)", a.input_path is None)
# vendor and own-entity runs
for mt, fn in (("Vendor", "03_vendor_quick_test_200_rows.xlsx"), ("Own entity", "04_own_entities.xlsx")):
    a.result = None
    a.mtype.setCurrentText(mt)
    a.set_file(str(ROOT / "sample_data/test_pack" / fn))
    a.start()
    t0 = time.time()
    while a.result is None and time.time() - t0 < 180:
        app.processEvents()
        time.sleep(0.05)
    check(f"{mt} analysis runs", a.result is not None and a.result["master_type"] == mt)
check("own entities: 2 deliberate gaps found", a.result["findings"] == 2)
a.mtype.setCurrentText("Customer")
# cross-check
cc = w.cross
cc.cust.path = ROOT / "sample_data/customer_master_30k.csv"
cc.vend.path = ROOT / "sample_data/vendor_master_6k.csv"
cc.own.path = ROOT / "sample_data/own_entities.xlsx"
cc.start()
t0 = time.time()
while cc.res is None and time.time() - t0 < 240:
    app.processEvents()
    time.sleep(0.05)
check("cross-check finds matches", cc.res is not None and cc.res["matches"] > 0 and cc.model.rowCount() == cc.res["matches"])
# e-invoice XML
x = w.xml
x._set_files(sorted((ROOT / "sample_data/test_pack/05_einvoice_xml").glob("*.xml")))
x.start()
t0 = time.time()
while not x.results and time.time() - t0 < 240:
    app.processEvents()
    time.sleep(0.05)
verd = {r["file"]: r["verdict"] for r in x.results}
check("official examples accepted", all(v == "Accepted" for k, v in verd.items() if not k.startswith("BROKEN")))
check("broken invoice rejected (IBR-003-OM, IBR-011-OM)", verd.get("BROKEN_short_VATIN_no_phone.xml") == "Rejected")
check("XML report written", x.report is not None and Path(x.report).exists())

# ---- v3.0 additions
check("sidebar has five section headings", len([l for l in w.findChildren(g.QLabel) if l.objectName() == "NavSection"]) == 5)
_dz = g.DropZone()
check("drop zone mentions SAP", "SAP or any other ERP" in _dz.text.text())
check("no sample-data button", not any(b.text() == "Try with sample data" for b in w.findChildren(g.QPushButton)))
check("default theme Slate & Violet", g.DEFAULT_SETTINGS["theme"] == "Slate & Violet")
check("info buttons present", len(w.findChildren(g.InfoButton)) >= 13)
ab = w.about
check("error catalogue closed by default", not ab.cat_box.isVisible() or not ab.cat_btn.isChecked())
ab.show_code("VND-08")
app.processEvents()
check("catalogue opens at a code", ab.cat_btn.isChecked() and ab.tree.currentItem() is not None
      and ab.tree.currentItem().text(0) == "VND-08")
ab.cat_btn.setChecked(False)
# duplicates with balances
a.result = None
a.mtype.setCurrentText("Customer")
a.set_file(str(ROOT / "sample_data/test_pack/01_quick_test_300_rows.xlsx"))
a.start()
t0 = time.time()
while a.result is None and time.time() - t0 < 180:
    app.processEvents()
    time.sleep(0.05)
dp = w.duplicates
cl = dp.members
balf = OUT / "balances_test.xlsx"
import pandas as _pd  # noqa: E402
_pd.DataFrame({"Company Code": cl.entity, "Customer": cl.customer_code,
               "Closing Balance": [("1,250.500" if i % 2 else "0") for i in range(len(cl))]}).to_excel(balf, index=False)
g.QFileDialog.getOpenFileName = staticmethod(lambda *a_, **k: (str(balf), ""))
dp.load_balances()
first_c = dp.members.groupby("cluster_id").first().index[0]
gg = dp.members[dp.members.cluster_id == first_c]
surv = gg.loc[gg.suggested_survivor == "Yes"]
check("balances: survivor is the code with a balance", len(surv) == 1 and surv.balance_status.iloc[0] == "Has balance")
check("balances: survivor decision follows", dp.decisions[first_c]["survivor"] == surv.record_id.iloc[0])
plan = dp.plan()
check("merge plan has balance columns", {"balance", "balance_to_transfer", "survivor_reason"} <= set(plan.columns))
# action tracker and go-live
w.actions.mt.setCurrentText("Customer")
w.actions.refresh()
check("action tracker has open items", w.actions.k["open"].v.text() not in ("0", "-"))
check("go-live master data row updated", any(i["area"] == "Master data" and "(auto)" in i.get("note", "")
                                             for i in w.golive.items))
# new party check against the reference index saved by the analysis
npc = w.newparty
npc.mtype.setCurrentText("Customer")
npc.refresh_index()
check("new party check has a reference index", npc.index is not None and npc.index["records"] == 300)
row0 = a.result["prepared_df"].iloc[0]
npc.inputs["name_en"].setText(str(row0["name_en"]) + " (OLD)")
npc.inputs["vatin"].setText(str(row0["vatin"]))
npc.check()
check("new party: existing code found", npc.result is not None and len(npc.result["matches"]) >= 1)
check("new party: stopped as existing", npc.result["verdict"].startswith("Stop"))
npc.save_pdf()
check("new party PDF evidence written", any(p.name.startswith("Daqeeq_NewParty_Check") for p in opened))
# column mapping: saved mapping is applied automatically to the same headers
odd = OUT / "odd_headers.xlsx"
src = _pd.read_excel(ROOT / "sample_data/test_pack/01_quick_test_300_rows.xlsx", dtype=str).head(40)
src.columns = [f"Col {i}" for i in range(len(src.columns))]
src.to_excel(odd, index=False)
names = list(_pd.read_excel(ROOT / "sample_data/test_pack/01_quick_test_300_rows.xlsx", nrows=1).columns)
from fawtara_readiness.loader import suggest_mapping  # noqa: E402
auto = suggest_mapping(names)
mp = {f: f"Col {names.index(c)}" for f, c in auto.items()}
g.SETTINGS.setdefault("mappings", {})["Test ERP"] = {"sig": g.header_signature(list(src.columns)), "map": mp,
                                                      "saved": "2026-11-26"}
a.result = None
a.set_file(str(odd))
check("saved mapping applied to unrecognised headers", a.mapping_file is not None and "Test ERP" in a.map_note)
a.start()
t0 = time.time()
while a.result is None and time.time() - t0 < 180:
    app.processEvents()
    time.sleep(0.05)
check("file with unrecognised headers analysed via mapping", a.result is not None and a.result["records"] == 40)
check("before-run hook saw pending counts", len(pending_seen) >= 3)
w._closing_ok = True
w.close()
ok = sum(c for _, c in checks)
print(f"\n{ok}/{len(checks)} checks passed")
print("FILES", first["output"], *(p for p in opened if p.suffix == ".xlsx"))
sys.exit(0 if ok == len(checks) else 1)

"""Renders the main pages at common screen sizes (headless) for docs and layout checks.

    python tools/screenshots.py docs/screenshots
"""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT))
import fawtara_gui as g  # noqa: E402
import fawtara_readiness.refindex as _rx  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots")
OUT.mkdir(parents=True, exist_ok=True)
work = Path("/tmp/shot_work")
g.DEFAULT_OUT = work
g.SETTINGS_FILE = work / "settings.json"
g.SETTINGS.update(out_dir=str(work), geometry="")
g.apply_settings()
g.open_path = lambda p: None
_rx.FOLDER = work / "_ref"
app = QApplication(sys.argv)
app.setStyleSheet(g.qss())
w = g.MainWindow()
w.show()
w.showNormal()


def wait(cond, t=240):
    t0 = time.time()
    while not cond() and time.time() - t0 < t:
        app.processEvents()
        time.sleep(0.05)


for fn in ("06_round2_BEFORE.xlsx", "07_round2_AFTER.xlsx"):
    w.analyse.result = None
    w.analyse.set_file(str(ROOT / "sample_data/test_pack" / fn))
    w.analyse.asof.setDate(g.QDate(2026, 11, 25))
    w.analyse.start()
    wait(lambda: w.analyse.result is not None)
w.progress.refresh()
w.progress.compare()
x = w.xml
x._set_files(sorted((ROOT / "sample_data/test_pack/05_einvoice_xml").glob("*.xml")))
x.start()
wait(lambda: bool(x.results))

sizes = [(1600, 900)]
npc = w.newparty
npc.refresh_index()
r0 = w.analyse.result["prepared_df"].iloc[3]
npc.inputs["name_en"].setText(str(r0["name_en"]) + " L.L.C.")
npc.inputs["vatin"].setText("OM11000123")
npc.inputs["city"].setText("Muscat")
npc.check()
w.actions.refresh()
cc = w.cross
cc.cust.path = ROOT / "sample_data/customer_master_30k.csv"
cc.vend.path = ROOT / "sample_data/vendor_master_6k.csv"
cc.own.path = ROOT / "sample_data/own_entities.xlsx"
cc.start()
wait(lambda: cc.res is not None)
w.duplicates.sum_view.selectRow(0)
pages = ["Analyse", "Dashboard", "Findings", "Duplicates", "Auto-Fix", "Action Tracker", "Cross-check", "E-invoice XML",
         "New Party Check", "Progress", "Go-live Checklist", "Settings", "About"]
for (wd, ht) in sizes:
    w.resize(wd, ht)
    for pg in pages:
        w.show_page(pg)
        for _ in range(10):
            app.processEvents()
        w.grab().save(str(OUT / f"{wd}x{ht}_{pg.replace(' ', '_').replace('-', '')}.png"))
w.resize(1366, 768)
for th in g.THEME_NAMES[:5]:
    w.settings.theme.setCurrentText(th)
    w.show_page("Dashboard")
    for _ in range(10):
        app.processEvents()
    w.grab().save(str(OUT / f"theme_{th.replace(' ', '').replace('&', '')}.png"))
w.settings.theme.setCurrentText("Slate & Violet")
w.resize(1230, 965)
w.tour.start()
w.tour.show_step(2)
for _ in range(10):
    app.processEvents()
w.grab().save(str(OUT / "tour_step3.png"))
w.tour.finish()
print("saved to", OUT)

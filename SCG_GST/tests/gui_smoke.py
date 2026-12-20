"""Optional graphical smoke test and genuine screenshot capture (requires display).
Run from project root: python -m tests.gui_smoke (or python tests/gui_smoke.py).
Pillow ImageGrab is optional; screenshot capture does not affect reconciliation.
"""
import sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gst_smart_recon import App
def main():
    app=App(); app.update(); app.demo(); app.run()
    start=time.monotonic()
    while app.busy and time.monotonic()-start<15: app.update(); time.sleep(.02)
    assert app.run_info and len(app.results)==19 and not app.busy
    assert len(app.tree.get_children())==19
    app.filter.set('Suggested match'); app.update()
    assert len(app.tree.get_children())==1
    app.filter.set('All'); app.update()
    try:
        from PIL import ImageGrab
        folder=Path(__file__).resolve().parents[1]/'screenshots'; folder.mkdir(exist_ok=True)
        def capture(name):
            app.update_idletasks(); app.update(); time.sleep(.25)
            x,y=app.winfo_rootx(),app.winfo_rooty()
            ImageGrab.grab(bbox=(x,y,x+app.winfo_width(),y+app.winfo_height())).save(folder/name)
        capture('01_invoice_results.png'); app.nb.select(2); capture('02_dashboard.png')
    except Exception as e: print('Optional screenshot capture not available:',e)
    app.destroy(); print('Graphical smoke test passed')
if __name__=='__main__': main()

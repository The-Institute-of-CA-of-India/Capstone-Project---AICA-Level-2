"""GUI smoke test; requires a display (Linux: xvfb-run -a python gui_smoke.py)."""
import time,tempfile
from pathlib import Path
from unittest.mock import patch
from auditlens import AuditLens,SAMPLE
from openpyxl import load_workbook

def wait(app):
    start=time.monotonic()
    while app.busy and time.monotonic()-start<25:
        app.update();time.sleep(.02)
    assert not app.busy, 'GUI worker timed out'
    app.update()
app=AuditLens();app.update()
try:
    with patch('auditlens.messagebox.showerror',side_effect=AssertionError('GUI error')):
        app.sample_btn.invoke();wait(app);assert len(app.data)==10000
        app.run_btn.invoke();wait(app);assert len(app.result)==10000
        assert app.kpis[0].cget('text')=='10,000';assert app.kpis[2].cget('text')=='251'
        try:
            from PIL import ImageGrab
            ImageGrab.grab().save('/mnt/data/AuditLens_Preview.png')
        except Exception:pass
        app.tabs.select(app.exceptions);app.risk.set('High');app.filter_rows();assert len(app.filtered)==27
        app.risk.set('All');app.query.set('TXN-00001');app.filter_rows();assert len(app.filtered)==1
        app.query.set('');app.filter_rows();app.move(1);assert app.page==1;assert len(app.tree.get_children())==200
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'output.xlsx'
            with patch('auditlens.filedialog.asksaveasfilename',return_value=str(path)),patch('auditlens.messagebox.showinfo'):
                app.export_btn.invoke();wait(app)
            wb=load_workbook(path,read_only=True);assert wb['All Transactions'].max_row==10001;wb.close()
    print('PASS: GUI startup, asynchronous demo import, analysis, KPI, risk filter, search, pagination, asynchronous Excel export.')
finally:app.destroy()

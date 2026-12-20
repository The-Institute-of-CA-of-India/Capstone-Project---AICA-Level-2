"""Regression and unit tests. Run: python -m pytest -q"""
import sys, glob
from pathlib import Path
import pytest
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from tradebooks.readers import load_folder
from tradebooks import engine, tally_xml, reports

@pytest.fixture(scope='module')
def demo():
    sd = next(p for p in (ROOT / 'sample_data', ROOT.parent / '03_Sample_Data') if p.exists())
    d = load_folder(glob.glob(str(sd / '*.xlsx')))
    return d, engine.run(d, engine.Settings())

def ctrl(r, name): return next(c for c in r.controls if c[0].startswith(name))

def test_files_detected(demo):
    d, _ = demo
    assert {s['type'] for s in d.sources} >= {'taxpnl', 'tradebook', 'ledger', 'holdings', 'contract_notes'}

def test_no_personal_data_in_sample(demo):
    d, _ = demo
    assert d.client_name == 'DEMO TRADERS HUF' and d.pan == 'AAAHD0000X' and d.client_id == 'DEMO01'

def test_every_voucher_balances(demo):
    _, r = demo
    for v in r.vouchers:
        assert abs(sum(a for _, a in v['lines'])) < 0.011, v['ref']

def test_balance_sheet_agrees_without_plug(demo):
    assert ctrl(demo[1], 'Balance Sheet')[1]

def test_gross_profit_ties_to_broker_fifo(demo):
    assert ctrl(demo[1], 'Gross profit')[1]

def test_intraday_and_fno_tie_to_summary(demo):
    r = demo[1]
    assert ctrl(r, 'Speculative')[1] and ctrl(r, 'F&O')[1]

def test_broker_recon_fully_explained(demo):
    assert abs(demo[1].recon_summary['Residual unexplained difference']) < 1

def test_inventory_roll_forward(demo):
    t = demo[1].trading
    lhs = t.open_qty + t.purch_qty + t.other_add_qty - t.sale_qty
    assert (lhs - t.close_qty).abs().max() < 0.001

def test_turnover_tradewise_absolute():
    import pandas as pd
    class D: pass
    d = D(); d.exits = pd.DataFrame({'segment': ['FNO', 'FNO'], 'profit': [8000.0, -5000.0]}); d.summary = {}
    r = engine.Result(settings=engine.Settings()); r.pnl = {'Sales of shares (stock-in-trade)': 0, 'Net profit/(loss)': 3000, 'Dividend income': 0,
                                                            'Speculative profit/(loss) - intraday': 0, 'expenses': {}, 'Write-down of stock to market': 0}
    engine.build_turnover(d, r)
    assert r.turnover['F&O turnover used'] == 13000          # ICAI example: |+8000| + |-5000|

def test_demo_is_error_free(demo):
    _, r = demo
    assert all(ok for _, ok, _ in r.controls), [c for c in r.controls if not c[1]]
    assert not [e for e in r.exceptions if e[0] in ('Blocking', 'Review')]

def test_opening_stock_from_previous_year_holdings(demo):
    assert demo[1].opening_supplied

def test_tally_stock_never_negative_and_fifo_matches_holdings(demo):
    from collections import defaultdict
    r = demo[1]; t = r.trading.set_index('symbol'); lots = defaultdict(list)
    for s, row in t.iterrows():
        if row.open_qty > 0: lots[s].append([row.open_qty, row.open_value / row.open_qty])
    for v in sorted(r.vouchers, key=lambda v: (v['date'], 0 if v['type'] == 'Purchase' else 1)):
        for sym, q, rate, _ in v['inventory']:
            if v['type'] == 'Purchase': lots[sym].append([q, rate]); continue
            left = q
            while left > 1e-9:
                assert lots[sym], f'negative stock {sym} {v["date"]}'
                take = min(left, lots[sym][0][0]); lots[sym][0][0] -= take; left -= take
                if lots[sym][0][0] < 1e-9: lots[sym].pop(0)
    for s in t.index:
        assert abs(sum(q * rt for q, rt in lots[s]) - t.close_cost[s]) < 0.5

def test_audit_indeterminate_without_cash_ratio(demo):
    assert demo[1].audit['decision'] == 'INDETERMINATE - CA REVIEW'

def test_audit_with_inputs(demo):
    d = demo[0]
    s = engine.Settings(cash_receipts_pct=0, cash_payments_pct=0, presumptive_44ad_history='Never opted')
    assert engine.run(d, s).audit['decision'] == 'NOT REQUIRED'
    s = engine.Settings(cash_receipts_pct=0, cash_payments_pct=0, presumptive_44ad_history='Opted in last 5 yrs and opted out')
    assert engine.run(d, s).audit['decision'] == 'REQUIRED'

def test_tally_xml_well_formed_and_balanced(demo, tmp_path):
    from xml.etree import ElementTree as ET
    m = tally_xml.export(demo[1], tmp_path, 'TEST')
    ET.parse(tmp_path / '01_Masters.xml')
    root = ET.parse(tmp_path / '02_Vouchers.xml').getroot()
    vs = root.findall('.//VOUCHER'); assert len(vs) == m['vouchers']
    for v in vs:
        tot = sum(float(a.text) for tag in ('LEDGERENTRIES.LIST', 'ALLLEDGERENTRIES.LIST', 'ACCOUNTINGALLOCATIONS.LIST')
                  for e in v.iter(tag) for a in e.findall('AMOUNT'))
        assert abs(tot) < 0.011

def test_reports_export(demo, tmp_path):
    out = reports.export_all(demo[1], demo[0], tmp_path)
    for f in ('01_TradeBooks_Workings.xlsx', '02_Financial_Statements_and_Notes.docx', '02_Financial_Statements_and_Notes.pdf', '03_Client_Summary.pdf',
              '05_Tax_Audit_Report_3CB_3CD_Pack.docx', '05_Tax_Audit_Report_3CB_3CD_Pack.pdf', '06_Financial_Statements_and_Audit_Workbook.xlsx'):
        assert (tmp_path / f).stat().st_size > 1000

def test_margin_and_open_position_entries(demo):
    d, r = demo
    assert abs(r.mtm_open) > 0 and abs(r.mtm_close) > 0
    tb = r.tb.set_index('ledger').closing
    assert abs(round(tb[engine.BROKER], 2) - round(d.ledger_closing, 2)) < 0.01      # Tally broker = Zerodha ledger
    assert abs(tb[engine.MTM_LED] + r.mtm_close) < 0.01                                # deferred MTM on open positions

def test_valuation_toggle(demo):
    d, _ = demo
    c = engine.run(d, engine.Settings(stock_valuation='COST')); l = engine.run(d, engine.Settings(stock_valuation='LCM'))
    assert c.pnl['Net profit/(loss)'] - l.pnl['Net profit/(loss)'] == pytest.approx(l.pnl['Write-down of stock to market'], abs=0.01)
    assert all(ok for _, ok, _ in l.controls)

def test_units_and_table_export(demo, tmp_path):
    assert reports.fmt_unit(15521666.75, 'LAKHS') == '155.22' and reports.fmt_unit(15521666.75, 'CRORES') == '1.55'
    for f in ('xlsx', 'docx', 'pdf'):
        p = reports.export_table(demo[1].trading.head(20), 'Trading account', 'demo', tmp_path / f't.{f}', f)
        assert Path(p).stat().st_size > 1000


# ---------------------------------------------------------------- v2.1: statements, audit pack, formulas, live Tally
from tradebooks import nce, pack, fs_excel, tally_live

def demo_inputs():
    sd = next(p for p in (ROOT / 'sample_data', ROOT.parent / '03_Sample_Data') if p.exists())
    return nce.read_template(sd / 'inputs' / 'Demo_Inputs.xlsx'), nce.AuditInfo.load(sd / 'inputs' / 'ca_profile_demo.json')

def test_statements_broker_books_agree_with_engine(demo):
    d, r = demo; fs = nce.build_fs(r, d)
    assert abs(fs.profit - r.pnl['Net profit/(loss)']) < 0.01
    assert abs(fs.total_assets - fs.total_liabilities) < 0.01
    assert fs.notes['8'][0][1] == pytest.approx(r.pnl['Closing stock'])

def test_full_trial_balance_statements(demo):
    d, r = demo; inp, info = demo_inputs(); fs = nce.build_fs(r, d, inp)
    assert fs.mode == 'FULL' and abs(fs.total_assets - fs.total_liabilities) < 0.01
    assert fs.totals['16'] == pytest.approx(120000) and fs.totals['4'] == pytest.approx(500000)
    assert any('F&O' in l for l, _ in fs.notes['18'])                          # F&O net loss presented in Note 18, not as negative revenue

def test_computation_new_regime_slabs():
    assert nce.slab_tax(1190850) == pytest.approx(59085)                       # 20,000 + 39,085 (as in the audited reference computation)
    assert nce.slab_tax(1846180) == pytest.approx(169236)
    assert nce.round10(1190854) == 1190850

def test_form3cd_has_all_clauses(demo):
    d, r = demo; inp, info = demo_inputs(); fs = nce.build_fs(r, d, inp); comp = nce.computation(r, d, fs, info, inp)
    rows = nce.form3cd(r, d, fs, info, inp, comp); clauses = [c for c, *_ in rows]
    for c in ('1', '8', '13(f)', '14(a)', '21(d)', '31(a)', '32(a)', '34(a)', '35(a)', '40', '44'):
        assert c in clauses
    assert dict((c, x) for c, _, x in rows)['31(a)'] == 'As per Annexure "B"'

def test_audit_pack_word_and_pdf(demo, tmp_path):
    d, r = demo; inp, info = demo_inputs(); fs = nce.build_fs(r, d, inp)
    B, _ = pack.audit_blocks(r, d, fs, info, inp, 'LAKHS')
    pack.render_docx(B, tmp_path / 'p.docx', r, d, info); pack.render_pdf(B, tmp_path / 'p.pdf', r, d, info)
    from docx import Document
    txt = '\n'.join(p.text for p in Document(tmp_path / 'p.docx').paragraphs)
    assert 'TAX AUDIT REPORT' in txt and 'FORM NO. 3CB' in txt and 'FORM NO. 3CD' in txt and 'Other expenses' in txt
    assert (tmp_path / 'p.pdf').stat().st_size > 20000

def test_excel_is_formula_linked(demo, tmp_path):
    d, r = demo; inp, info = demo_inputs(); fs = nce.build_fs(r, d, inp)
    p = fs_excel.build(r, d, fs, info, inp, tmp_path / 'f.xlsx')
    from openpyxl import load_workbook
    wb = load_workbook(p)
    for sh in ('Balance Sheet', 'Profit & Loss', 'Notes', 'Capital', 'Turnover & 44AB', 'Computation', 'Annex D', 'Check'):
        n = sum(1 for row in wb[sh].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith('='))
        assert n >= 5, sh

def test_live_tally_round_trip_creates_no_duplicates(demo):
    sys.path.insert(0, str(ROOT / 'tools')); import mock_tally
    d, r = demo; srv, store = mock_tally.start(0)
    try:
        c = tally_live.TallyClient('127.0.0.1', srv.server_address[1]); assert c.ping()[0]
        co = c.companies()[0]; p = tally_live.plan_push(c, co, r, '20250401', '20260331')
        out = tally_live.push(c, r, p, log=lambda m: None)
        assert out['vouchers']['created'] == len(r.vouchers) and out['vouchers']['errors'] == 0
        p2 = tally_live.plan_push(c, co, r, '20250401', '20260331')
        assert not p2['new_ledgers'] and not p2['new_stock_items'] and not p2['vouchers_to_post']
        tb = c.trial_balance(co, '20250401', '20260331')
        fs = nce.build_fs(r, d, nce.Inputs(tb=tb, tb_source='mock Tally'))
        assert abs(fs.profit - r.pnl['Net profit/(loss)']) < 0.01 and abs(fs.total_assets - fs.total_liabilities) < 0.01
    finally:
        srv.shutdown()

def test_voucher_references_unique(demo):
    refs = [v['ref'] for v in demo[1].vouchers]; assert len(refs) == len(set(refs))

def test_tally_entry_flows_to_statements_and_timeout_is_explained(demo):
    sys.path.insert(0, str(ROOT / 'tools')); import mock_tally
    d, r = demo; srv, store = mock_tally.start(0)
    try:
        c = tally_live.TallyClient('127.0.0.1', srv.server_address[1], timeout=30); co = c.companies()[0]
        tally_live.push(c, r, tally_live.plan_push(c, co, r, '20250401', '20260331'), log=lambda m: None)
        tb1 = c.trial_balance(co, '20250401', '20260331')
        store.vouchers['MANUAL'] = {'date': '20260315', 'ref': 'manual', 'entries': [('DP Charges', -5000.0), ('Zerodha Broking Ltd', 5000.0)]}
        tb2 = c.trial_balance(co, '20250401', '20260331')
        assert len(tally_live.tb_changes(tb1, tb2)) == 2
        fs = nce.build_fs(r, d, nce.Inputs(tb=tb2))
        assert fs.profit == pytest.approx(r.pnl['Net profit/(loss)'] - 5000, abs=0.01) and abs(fs.total_assets - fs.total_liabilities) < 0.01
        store.delay = 3
        with pytest.raises(tally_live.TallyError, match='no reply'):
            tally_live.TallyClient('127.0.0.1', srv.server_address[1], timeout=1).groups(co)
        store.delay = 0
    finally:
        srv.shutdown()


def test_tally_profit_and_loss_ac_goes_to_capital(demo):
    d, r = demo
    tb = nce.broker_tb(r)
    tb = tb[tb.group != 'Stock-in-Hand']                                   # Tally TB has no opening-stock ledger
    profit = r.pnl['Net profit/(loss)']
    # Tally keeps last year's profit in Profit & Loss A/c (Primary) and adds this year's profit to its closing balance
    tb.loc[tb.ledger == 'Capital Account', ['opening', 'closing']] = tb.loc[tb.ledger == 'Capital Account', 'opening'].iloc[0] + 150000
    pl = pd.DataFrame([{'ledger': 'Profit & Loss A/c', 'group': 'Primary', 'chain': '', 'opening': -150000.0, 'closing': -150000.0 - profit}])
    tb2 = pd.concat([tb, pl], ignore_index=True)
    fs = nce.build_fs(r, d, nce.Inputs(tb=tb2, tb_source='Tally'))
    assert not [w for w in fs.warnings if 'suspense' in w.lower()]
    assert fs.profit == pytest.approx(profit, abs=0.01)
    assert abs(fs.total_assets - fs.total_liabilities) < 0.01
    assert fs.info_msgs and 'Profit & Loss A/c' in fs.info_msgs[0]
    assert not fs.notes['4A']                                              # broker payouts bank ledger is capital, not a borrowing

def test_auto_note_numbering_and_manual_override(demo, tmp_path):
    d, r = demo; inp, info = demo_inputs(); fs = nce.build_fs(r, d, inp)
    m = nce.note_map(fs, info)
    nums = [int(v) for c, v in m.items() if v.isdigit()]
    assert sorted(nums) == list(range(1, max(nums) + 1))                      # no gaps
    assert '6' not in [c for c in m if c == '6'] or abs(fs.totals['6']) > 0   # PPE has no figures -> not numbered
    assert m['18(a)'] == m['18'] + '(a)'
    info.note_overrides = {'18': '25'}
    m2 = nce.note_map(fs, info); assert m2['18'] == '25' and m2['18(b)'] == '25(b)'
    B = pack.fs_blocks(r, d, fs, info); pack.render_docx(B, tmp_path / 'n.docx', r, d, info)
    from docx import Document
    assert 'Note No. 25  Other expenses' in '\n'.join(p.text for p in Document(tmp_path / 'n.docx').paragraphs)
    p = fs_excel.build(r, d, fs, info, inp, tmp_path / 'n.xlsx')
    from openpyxl import load_workbook
    vals = [c.value for row in load_workbook(p)['Notes'].iter_rows() for c in row]
    assert 'Note 25  Other expenses' in vals

def test_stock_item_names_and_aliases_unique(demo):
    import re as _re, collections
    from tradebooks import tally_xml
    d, r = demo; xml, _ = tally_xml.masters_xml(r, 'X')
    names = [n.upper() for m in _re.finditer(r'<STOCKITEM NAME="[^"]*"[^>]*><NAME.LIST>(.*?)</NAME.LIST>', xml) for n in _re.findall(r'<NAME>([^<]*)</NAME>', m.group(1))]
    assert 'NAN' not in names and '' not in names
    assert not [k for k, v in collections.Counter(names).items() if v > 1]


def test_demo2_audit_above_10_crore():
    sd = next(p for p in (ROOT / 'sample_data', ROOT.parent / '03_Sample_Data') if p.exists()) / 'DEMO02'
    d = load_folder(sorted(str(p) for p in sd.glob('*.xlsx'))); r = engine.run(d, engine.Settings())
    assert all(ok for _, ok, _ in r.controls)
    assert r.turnover['Aggregate business turnover for s.44AB'] > 100000000 and r.audit['decision'] == 'REQUIRED'
    assert r.pnl['Closing stock'] == pytest.approx(13668400.82, abs=0.01)
    assert round(d.ledger_closing, 2) == 3618652.03
    fs = nce.build_fs(r, d); assert abs(fs.total_assets - fs.total_liabilities) < 0.01

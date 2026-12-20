"""Financial statements of a non-corporate entity (ICAI Guidance Note format, note numbering as in the
audited reference report), owners' capital account, accounting policies and notes, draft computation of
income (new regime, s.115BAC), Form 3CB, Form 3CD clauses 1-44 and Annexures A-E.

Everything here is a DRAFT for the Chartered Accountant. Figures come from a trial balance:
  * mode BROKER  - the trial balance built by TradeBooks from the broker files (broker books only), or
  * mode FULL    - a complete trial balance (Excel template or pulled live from TallyPrime) that already
                   contains the broker entries plus bank, loans, salary, audit fee etc.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from pathlib import Path
import json
import pandas as pd

from .engine import LEDGER_GROUPS, EXPENSE_GROUPS, BROKER, MTM_LED, MARGIN_LED

BANK_LED = 'Bank Account (Broker Payouts & Dividends)'

# --------------------------------------------------------------------------- CA / assessee details
@dataclass
class AuditInfo:
    firm_name: str = ''
    firm_frn: str = ''
    partner: str = ''
    membership_no: str = ''
    firm_address: str = ''
    firm_contact: str = ''
    place: str = ''
    report_date: str = ''
    udin: str = ''
    assessee_address: str = ''
    father_name: str = ''
    dob: str = ''
    residential_status: str = 'Resident'
    business_codes: list = field(default_factory=lambda: [['21011', 'OTHER SERVICES', 'Buying and selling shares'],
                                                          ['21010', 'OTHER SERVICES', 'Futures and Options trading']])
    books_address: str = ''
    method: str = 'Mercantile'
    prev_year_audited: bool = False
    regime: str = '115BAC'
    gst_registered: str = 'No'
    observations: list = field(default_factory=lambda: ['clause44', 'opening', 'broker_books'])
    custom_observations: list = field(default_factory=list)
    policies_a: list = field(default_factory=list)      # empty = defaults
    notes_b: list = field(default_factory=list)
    brief: str = ''
    clause_overrides: dict = field(default_factory=dict)
    note_mode: str = 'AUTO'                              # AUTO = sequential, only lines with figures; FIXED = reference scheme 3, 4, 4A, 5 ...
    note_overrides: dict = field(default_factory=dict)   # internal note code -> number typed by the CA

    def save(self, path):
        Path(path).write_text(json.dumps(asdict(self), indent=2), encoding='utf-8')

    @classmethod
    def load(cls, path):
        try:
            data = json.loads(Path(path).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return cls()
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

@dataclass
class Inputs:
    """Optional data the broker files cannot give (from the Excel input template or TallyPrime)."""
    tb: pd.DataFrame | None = None          # ledger, group, chain, opening, closing  (Dr +, Cr -)
    tb_source: str = ''
    other_sources: list = field(default_factory=list)   # [label, amount]
    exempt: list = field(default_factory=list)          # [label, amount]
    tds: list = field(default_factory=list)             # dict deductor, tan, paid, tds
    bf_losses: list = field(default_factory=list)       # dict ay, nature, amount, order, date
    loans_taken: list = field(default_factory=list)     # dict name, address, pan, amount, squared_up, max_outstanding, mode
    repayments: list = field(default_factory=list)      # dict name, address, pan, amount, max_outstanding, mode
    prev_year: dict = field(default_factory=dict)       # turnover, gp, np, stock
    deductions_via: float = 0.0

STD_OBSERVATIONS = {
    'clause44': 'Information required as per clause 44 of Form 3CD has not been maintained in absence of any disclosure requirement '
                'thereof under the Goods and Services Tax Act. Further, the standard accounting software used by the assessee is not '
                'configured to generate reports as required under this clause in absence of any prevailing statutory requirement.',
    'opening': 'The financial statements of the assessee for the year ended {prev_end} were not audited. The opening balances as at '
               '{fy_start_txt} have been taken as per the unaudited accounts certified by the assessee, and we have relied upon the same. '
               'Our opinion is not modified in respect of this matter.',
    'broker_books': 'We draw attention to Note 2B {bb_note} to the financial statements. Trading in shares and F&O has been recorded on the basis '
                    'of the ledger, contract notes, Tax P&L statement and demat holding statement issued by the stock broker, as produced before '
                    'us and certified by the assessee; we have relied upon these for verification of turnover, purchases, profit or loss on '
                    'derivatives, related expenses and closing stock. Our opinion is not modified in respect of this matter.',
}

NOTE_TITLES = {
    '1': 'Brief about the entity', '2': 'Significant accounting policies and notes to the accounts', '3': "Owners' capital account",
    '4': 'Long-term borrowings', '4A': 'Short-term borrowings', '5': 'Other current liabilities', '5A': 'Trade payables',
    '6': 'Property, plant and equipment', '6A': 'Non-current investments', '7': 'Loans and advances', '8': 'Inventories',
    '9': 'Trade receivables', '10': 'Cash and bank balances', '11': 'Other current assets', '12': 'Revenue from operations',
    '13': 'Other income', '14': 'Purchase of stock-in-trade', '15': 'Changes in inventories of stock-in-trade',
    '16': 'Employee benefit expenses', '17': 'Depreciation and amortisation expense', '18': 'Other expenses',
    '18(a)': 'Transaction charges - contract note', '18(b)': 'Other broker charges - ledger', '19': 'Finance costs',
    '20': 'Additional information',
}
NOTE_ORDER = ['3', '4', '4A', '5', '5A', '6', '6A', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '18(a)', '18(b)', '19']

LABELS = {'Sale of Shares (Delivery)': 'Sale of shares - stock-in-trade (delivery)', 'Dividend Income': 'Dividend',
          'SLB Lending Fee Income (net)': 'Securities lending (SLB) fee income', 'Other Credits from Broker': 'Other credits from broker',
          MTM_LED: 'MTM settled on open F&O positions (deferred to square-off)', MARGIN_LED: 'Margin blocked with broker (F&O / MTF)',
          'Rounding Off - Broker Paise': 'Rounding off - broker paise', 'Purchase of Shares (Delivery)': 'Purchase of shares (delivery)',
          'Purchase - IPO / Off-market / Corporate Action': 'Purchase - IPO / off-market / corporate action',
          'Purchase - OFS (settled through broker)': 'Purchase - offer for sale (OFS)'}

FNO_GAIN = 'Net gain on derivative (F&O) trading - non-speculative'
FNO_LOSS = 'Net loss on derivative (F&O) trading - non-speculative'
SPEC_GAIN = 'Net gain on intraday equity trading - speculative'
SPEC_LOSS = 'Net loss on intraday equity trading - speculative'

PL_AC_NAMES = ('profit & loss a/c', 'profit and loss a/c', 'profit & loss account', 'profit and loss account')
TXN_LINE = 'Transaction charges - contract note'
OBC_LINE = 'Other broker charges - ledger'
SUB_OF = {TXN_LINE: '18(a)', OBC_LINE: '18(b)'}

def _has(chain, *names):
    return any(n in chain for n in names)

def classify(ledger, chain, mode, bank_in_books):
    """Return a class code for a trial-balance ledger. chain = list of groups from immediate parent up to primary."""
    n = ledger.lower().strip()
    if n in PL_AC_NAMES and all(c in ('', 'Primary') for c in chain): return 'PL_AC'
    if _has(chain, 'Stock-in-Hand'): return 'STOCK'
    if _has(chain, 'Capital Account', 'Reserves & Surplus'):
        if 'drawing' in n: return 'DRAWINGS'
        if 'capital' in n: return 'CAPITAL'
        return 'CAP_OTHER'
    if ledger == BANK_LED and not bank_in_books: return 'DRAWINGS'      # bank not in these books: money moved = capital introduced / withdrawn
    if _has(chain, 'Sales Accounts'): return 'SALES'
    if _has(chain, 'Purchase Accounts'): return 'PURCHASE'
    pl_inc = _has(chain, 'Direct Incomes', 'Indirect Incomes', 'Income (Direct)', 'Income (Indirect)')
    pl_exp = _has(chain, 'Direct Expenses', 'Indirect Expenses', 'Expenses (Direct)', 'Expenses (Indirect)')
    if pl_inc or pl_exp:
        if any(k in n for k in ('f&o', 'futures', 'options', 'derivative', 'f & o', 'fno')): return 'FNO'
        if 'speculat' in n or 'intraday' in n: return 'SPEC'
        if pl_inc: return 'OTHER_INC'
        if 'securities transaction tax' in n or n.strip() == 'stt': return 'STT'
        if _has(chain, 'Transaction Charges - Contract Note'): return 'TXN'
        if _has(chain, 'Other Broker Charges - Ledger'): return 'OBC'
        if any(k in n for k in ('salary', 'salaries', 'wages', 'bonus', 'staff welfare', 'stipend')): return 'EMP'
        if 'depreciation' in n or 'amortisation' in n or 'amortization' in n: return 'DEP'
        if 'interest' in n or 'mtf' in n or 'finance charge' in n: return 'FIN'
        return 'OTHER_EXP'
    if 'tds' in n or 'tax deducted' in n or 'tcs' in n: return 'OCA'
    if _has(chain, 'Bank OD A/c', 'Bank OCC A/c'): return 'BANK_OD'
    if _has(chain, 'Secured Loans', 'Unsecured Loans', 'Loans (Liability)'): return 'LOAN_LIAB'
    if _has(chain, 'Bank Accounts'): return 'BANK'
    if _has(chain, 'Cash-in-Hand', 'Cash-in-hand'): return 'CASH'
    if _has(chain, 'Sundry Debtors'): return 'DEBTOR'
    if _has(chain, 'Sundry Creditors'): return 'CREDITOR'
    if _has(chain, 'Loans & Advances (Asset)'): return 'LOANADV'
    if _has(chain, 'Duties & Taxes', 'Provisions', 'Current Liabilities'): return 'CL'
    if _has(chain, 'Fixed Assets'): return 'PPE'
    if _has(chain, 'Investments'): return 'INVEST'
    if _has(chain, 'Deposits (Asset)', 'Current Assets', 'Misc. Expenses (ASSET)', 'Branch / Divisions'): return 'OCA'
    return 'SUSPENSE'

def map_line(ledger, cls, closing):
    """(note, line label, sign) for a ledger; sign converts Dr+/Cr- closing to the positive presentation amount."""
    lab = LABELS.get(ledger, ledger); dr = closing >= 0
    m = {
        'LOAN_LIAB': ('4', lab, -1) if not dr else ('7', lab, 1),
        'BANK_OD': ('4A', lab, -1) if not dr else ('10', lab, 1),
        'BANK': ('10', lab, 1) if dr else ('4A', lab + ' (overdrawn)', -1),
        'CASH': ('10', lab, 1),
        'DEBTOR': ('9', lab, 1) if dr else ('5', 'Payable to ' + lab, -1),
        'CREDITOR': ('5A', lab, -1) if not dr else ('7', 'Advance to ' + lab, 1),
        'CL': ('5', lab, -1) if not dr else ('11', lab, 1),
        'LOANADV': ('7', lab, 1) if dr else ('5', lab, -1),
        'PPE': ('6', lab, 1), 'INVEST': ('6A', lab, 1),
        'OCA': ('11', lab, 1) if dr else ('5', lab, -1),
        'SUSPENSE': ('11', 'Suspense - ' + lab, 1) if dr else ('5', 'Suspense - ' + lab, -1),
        'SALES': ('12', lab, -1), 'OTHER_INC': ('13', lab, -1), 'PURCHASE': ('14', lab, 1),
        'EMP': ('16', lab, 1), 'DEP': ('17', lab, 1), 'FIN': ('19', lab, 1),
        'STT': ('18', 'Securities transaction tax (STT)', 1),
        'TXN': ('18', TXN_LINE, 1),
        'OBC': ('18', OBC_LINE, 1),
        'OTHER_EXP': ('18', lab, 1),
    }
    return m.get(cls, ('', lab, 1))

# --------------------------------------------------------------------------- trial balance
def broker_tb(res):
    """TradeBooks trial balance in the common format (Dr +, Cr -)."""
    rows = []
    for _, r in res.tb.iterrows():
        g = r['group']; chain = [g]
        if g in EXPENSE_GROUPS and EXPENSE_GROUPS[g] != g: chain.append(EXPENSE_GROUPS[g])
        if g in ('Sundry Debtors', 'Bank Accounts', 'Stock-in-Hand'): chain.append('Current Assets')
        rows.append({'ledger': r.ledger, 'group': g, 'chain': ' > '.join(chain), 'opening': float(r.opening), 'closing': float(r.closing)})
    return pd.DataFrame(rows)

@dataclass
class FS:
    tb: pd.DataFrame                    # ledger, group, chain, opening, closing, cls, note, line, sign, amount
    notes: dict                         # code -> list of (label, amount)
    totals: dict                        # code -> total
    capital: list                       # (label, amount, side) side 'By' (credit) / 'To' (debit)
    capital_close: float
    bs: list                            # (label, note, amount or None, style)
    pl: list
    profit: float
    opening_stock: float
    closing_stock: float
    total_assets: float
    total_liabilities: float
    mode: str
    source: str
    fno_net: float = 0.0
    spec_net: float = 0.0
    dividend: float = 0.0
    revenue: float = 0.0
    purchases: float = 0.0
    warnings: list = field(default_factory=list)
    info_msgs: list = field(default_factory=list)

def build_fs(res, d, inputs: Inputs | None = None) -> FS:
    s = res.settings; inputs = inputs or Inputs()
    if inputs.tb is not None and len(inputs.tb):
        tb = inputs.tb.copy(); mode = 'FULL'; source = inputs.tb_source or 'Full trial balance'
        if 'chain' not in tb: tb['chain'] = tb['group']
    else:
        tb = broker_tb(res); mode = 'BROKER'; source = 'Broker books built by TradeBooks (non-broker ledgers not included)'
    tb['opening'] = tb['opening'].astype(float).fillna(0.0); tb['closing'] = tb['closing'].astype(float).fillna(0.0)
    tb['cls'] = [classify(l, str(c).split(' > '), mode, s.bank_in_books) for l, c in zip(tb.ledger, tb.chain)]
    warnings = []
    # F&O and intraday are presented net: gain in Note 12, loss in Note 18
    fno_net = -tb.loc[tb.cls == 'FNO', 'closing'].sum(); spec_net = -tb.loc[tb.cls == 'SPEC', 'closing'].sum()
    notes_, lines_, signs_ = [], [], []
    for l, c, cl in zip(tb.ledger, tb.cls, tb.closing):
        if c == 'FNO': m = ('12', FNO_GAIN, -1) if fno_net >= 0 else ('18', FNO_LOSS, 1)
        elif c == 'SPEC': m = ('12', SPEC_GAIN, -1) if spec_net >= 0 else ('18', SPEC_LOSS, 1)
        elif c in ('CAPITAL', 'DRAWINGS', 'CAP_OTHER', 'STOCK', 'PL_AC'): m = ('3' if c != 'STOCK' else '', LABELS.get(l, l), 1)
        else: m = map_line(l, c, cl)
        notes_.append(m[0]); lines_.append(m[1]); signs_.append(m[2])
        if c == 'SUSPENSE' and abs(cl) > 0.004: warnings.append(f'Ledger "{l}" could not be mapped (group {tb.loc[tb.ledger == l, "group"].iloc[0]}) - shown as suspense; map it before finalising.')
    tb['note'] = notes_; tb['line'] = lines_; tb['sign'] = signs_
    tb['amount'] = tb.closing * tb.sign
    opening_stock = float(res.pnl['Opening stock']); closing_stock = float(res.pnl['Closing stock'])
    notes = {}
    for code in NOTE_ORDER:
        if code in ('3', '8', '15', '18(a)', '18(b)'): continue
        sub = tb[(tb.note == code) & (tb.cls != 'STOCK')]
        if len(sub):
            g = sub.groupby('line', sort=False).amount.sum()
            notes[code] = [(k, float(v)) for k, v in g.items() if abs(v) > 0.004]
        else:
            notes[code] = []
    notes['8'] = [('Stock of shares (stock-in-trade)', closing_stock)]
    notes['15'] = [('Inventory at the end of the year - shares', closing_stock), ('Inventory at the beginning of the year - shares', opening_stock),
                   ('(Increase) / decrease in inventories', opening_stock - closing_stock)]
    notes['18(a)'] = [(LABELS.get(l, l), float(a)) for l, a in zip(tb.ledger, tb.amount) if tb.loc[tb.ledger == l, 'cls'].iloc[0] == 'TXN' and abs(a) > 0.004]
    notes['18(b)'] = [(LABELS.get(l, l), float(a)) for l, a in zip(tb.ledger, tb.amount) if tb.loc[tb.ledger == l, 'cls'].iloc[0] == 'OBC' and abs(a) > 0.004]
    totals = {k: sum(a for _, a in v) for k, v in notes.items()}
    totals['15'] = opening_stock - closing_stock; totals['8'] = closing_stock
    revenue = totals['12']; oth = totals['13']; purch = totals['14']
    exp_total = purch + totals['15'] + totals['16'] + totals['19'] + totals['17'] + totals['18']
    profit = revenue + oth - exp_total
    # owners' capital account
    info_msgs = []
    for _, r in tb[tb.cls == 'PL_AC'].iterrows():
        info_msgs.append(f'Tally "{r.ledger}": balance b/f Rs {fmt(-r.opening)} added to the capital account; this year\'s profit is taken from the income and '
                         f'expense ledgers (Rs {fmt(profit)}; Tally shows Rs {fmt(-(r.closing - r.opening))} - any difference is closing-stock valuation).')
    capg = tb[tb.cls.isin(['CAPITAL', 'DRAWINGS', 'CAP_OTHER', 'PL_AC'])]
    bf = -capg.opening.sum()
    cap = [("Balance brought forward", bf, 'By' if bf >= 0 else 'To')]
    mv_cap = -(tb[tb.cls == 'CAPITAL'].closing - tb[tb.cls == 'CAPITAL'].opening).sum()
    if abs(mv_cap) > 0.004: cap.append(('Capital introduced during the year' if mv_cap > 0 else 'Capital withdrawn during the year', abs(mv_cap), 'By' if mv_cap > 0 else 'To'))
    cap.append(('Net profit for the year' if profit >= 0 else 'Net loss for the year', abs(profit), 'By' if profit >= 0 else 'To'))
    for _, r in tb[tb.cls == 'CAP_OTHER'].iterrows():
        mv = -(r.closing - r.opening)
        if abs(mv) > 0.004: cap.append((LABELS.get(r.ledger, r.ledger), abs(mv), 'By' if mv > 0 else 'To'))
    for _, r in tb[tb.cls == 'DRAWINGS'].iterrows():
        mv = r.closing - r.opening
        if abs(mv) < 0.005: continue
        if r.ledger == BANK_LED:
            lab = 'Funds withdrawn from broker to bank (net)' if mv > 0 else 'Funds introduced through bank to broker (net)'
        else:
            lab = LABELS.get(r.ledger, r.ledger)
        cap.append((lab, abs(mv), 'To' if mv > 0 else 'By'))
    cap_close = sum(a if sd == 'By' else -a for _, a, sd in cap)
    # balance sheet
    T = totals
    liab_total = cap_close + T['4'] + T['4A'] + T['5A'] + T['5']
    asset_total = T['6'] + T['6A'] + T['8'] + T['9'] + T['10'] + T['7'] + T['11']
    bs = [('EQUITY AND LIABILITIES', '', None, 'section'), ("Owners' fund", '', None, 'sub'), ("Owners' capital account", '3', cap_close, 'item'),
          ('Non-current liabilities', '', None, 'sub'), ('Long-term borrowings', '4', T['4'], 'item'),
          ('Current liabilities', '', None, 'sub'), ('Short-term borrowings', '4A', T['4A'], 'item'), ('Trade payables', '5A', T['5A'], 'item'),
          ('Other current liabilities', '5', T['5'], 'item'), ('TOTAL', '', liab_total, 'total'),
          ('ASSETS', '', None, 'section'), ('Non-current assets', '', None, 'sub'), ('Property, plant and equipment', '6', T['6'], 'item'),
          ('Non-current investments', '6A', T['6A'], 'item'), ('Current assets', '', None, 'sub'), ('Inventories', '8', T['8'], 'item'),
          ('Trade receivables', '9', T['9'], 'item'), ('Cash and bank balances', '10', T['10'], 'item'),
          ('Short-term loans and advances', '7', T['7'], 'item'), ('Other current assets', '11', T['11'], 'item'), ('TOTAL', '', asset_total, 'total')]
    pl = [('Revenue from operations', '12', revenue, 'item'), ('Other income', '13', oth, 'item'), ('Total income', '', revenue + oth, 'subtotal'),
          ('Expenses', '', None, 'sub'), ('Purchase of stock-in-trade', '14', purch, 'item'), ('Changes in inventories of stock-in-trade', '15', T['15'], 'item'),
          ('Employee benefit expenses', '16', T['16'], 'item'), ('Finance costs', '19', T['19'], 'item'),
          ('Depreciation and amortisation expense', '17', T['17'], 'item'), ('Other expenses', '18', T['18'], 'item'),
          ('Total expenses', '', exp_total, 'subtotal'), ('Profit / (loss) before tax', '', profit, 'subtotal'),
          ('Tax expense (income-tax is the personal liability of the assessee)', '', 0.0, 'item'), ('Profit / (loss) for the year', '', profit, 'total')]
    if abs(asset_total - liab_total) >= 0.5:
        warnings.append(f'Balance Sheet does not agree: assets {asset_total:,.2f} vs liabilities {liab_total:,.2f} (difference {asset_total - liab_total:,.2f}). No plug has been made.')
    if mode == 'BROKER':
        warnings.append('Statements cover the broker books only. Load the full trial balance (input template or Tally live) to include bank, cash, loans, salary, audit fees and TDS.')
        if abs(profit - res.pnl['Net profit/(loss)']) > 0.5:
            warnings.append(f'Net profit in statements {profit:,.2f} differs from engine {res.pnl["Net profit/(loss)"]:,.2f}.')
    dividend = -tb.loc[(tb.cls == 'OTHER_INC') & tb.ledger.str.lower().str.contains('dividend'), 'closing'].sum()
    return FS(tb=tb, notes=notes, totals=totals, capital=cap, capital_close=cap_close, bs=bs, pl=pl, profit=profit,
              opening_stock=opening_stock, closing_stock=closing_stock, total_assets=asset_total, total_liabilities=liab_total,
              mode=mode, source=source, fno_net=fno_net, spec_net=spec_net, dividend=dividend, revenue=revenue, purchases=purch, warnings=warnings,
              info_msgs=info_msgs)

# --------------------------------------------------------------------------- note numbering
AUTO_ORDER = ['3', '4', '4A', '5A', '5', '6', '6A', '8', '9', '10', '7', '11', '12', '13', '14', '15', '16', '19', '17', '18']
SUBS = {'8(a)': '8', '18(a)': '18', '18(b)': '18'}

def note_map(fs, info):
    """Internal note code -> printed note number. Notes 1 and 2 are fixed."""
    m = {'1': '1', '2': '2'}
    if getattr(info, 'note_mode', 'AUTO') == 'FIXED':
        m.update({c: c for c in NOTE_TITLES})
    else:
        n = 3
        for c in AUTO_ORDER:
            if c == '3' or abs(fs.totals.get(c, 0)) > 0.004 or (fs.notes.get(c) and c != '15') or (c == '15' and (abs(fs.opening_stock) + abs(fs.closing_stock)) > 0.004):
                m[c] = str(n); n += 1
        m['20'] = str(n)
    for c, v in (getattr(info, 'note_overrides', {}) or {}).items():
        if str(v).strip() and c not in SUBS: m[c] = str(v).strip()
    for sub, base in SUBS.items():
        if base in m: m[sub] = m[base] + sub[len(base):]
    for c, v in (getattr(info, 'note_overrides', {}) or {}).items():
        if str(v).strip() and c in SUBS: m[c] = str(v).strip()
    return m

def duplicate_numbers(m):
    seen, dup = {}, []
    for c, v in m.items():
        if v in seen and v not in dup: dup.append(v)
        seen[v] = c
    return dup

def line_label(label, m):
    """Add the sub-schedule reference to the two grouped charge lines of the Other expenses note."""
    return f'{label} [Note {m[SUB_OF[label]]}]' if label in SUB_OF and SUB_OF[label] in m else label

# --------------------------------------------------------------------------- policies and notes
def ay_text(d):
    y = int(d.fy_end[:4]); return f'{y}-{str(y + 1)[2:]}'

def nice_date(iso):
    y, m, dd = iso.split('-'); months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
    return f'{int(dd)}{"st" if dd in ("01", "21", "31") else "th"} {months[int(m) - 1]} {y}'

def default_brief(res, d, fs, info):
    s = res.settings
    segs = ['listed equity shares (delivery-based, held as stock-in-trade)']
    if abs(fs.spec_net) > 0.004 or (res.intraday is not None and len(res.intraday)): segs.append('intraday equity (speculative)')
    if abs(fs.fno_net) > 0.004: segs.append('equity derivatives (Futures & Options)')
    role = 'as Karta' if s.entity_type == 'HUF' else ('as proprietor' if s.entity_type == 'Individual' else '')
    return (f'{s.entity_name}, {"a Hindu Undivided Family" if s.entity_type == "HUF" else "an individual " + info.residential_status.lower()}, is engaged {role} '
            f'in the business of trading in {", ".join(segs[:-1]) + " and " + segs[-1] if len(segs) > 1 else segs[0]} on NSE / BSE through '
            f'{BROKER}, a SEBI-registered stock broker.').replace('  ', ' ')

def default_policies(res, d, fs, info):
    s = res.settings
    val = ('Equity shares held as stock-in-trade are valued at cost computed on FIFO basis (broker average cost of the quantity held), '
           'and quantity is as per the demat holding statement as on the balance sheet date.') if s.stock_valuation == 'COST' else (
           'Equity shares held as stock-in-trade are valued at lower of cost (FIFO basis) and market value, being the closing price on the '
           'recognised stock exchange as on the balance sheet date, scrip-wise.')
    return [
        'Basis of preparation: The financial statements are prepared under the historical cost convention on accrual basis and on a going-concern '
        'basis, in accordance with the Accounting Standards issued by ICAI as applicable to the entity. Personal income, expenditure and drawings of '
        'the assessee are accounted for through the capital account. Amounts are stated in Indian Rupees.',
        'Revenue recognition: Sale of shares is recognised on the trade date on the basis of contract notes issued by the stock broker. Profit or loss '
        'on derivative (Futures & Options) contracts and on intraday trades is recognised on squaring-off, settlement or expiry and is shown net. '
        'Dividend is recognised when the right to receive it is established. Interest is recognised on a time-proportion basis.',
        'Inventories: ' + val,
        'Derivative contracts: Margin blocked with the broker for derivative / MTF positions is shown as a current asset. Mark-to-market amounts '
        'settled on futures contracts that remain open at the year end are carried in the balance sheet and recognised in the Statement of Profit '
        'and Loss on square-off or expiry of the contract.',
        'Transaction costs: Brokerage, exchange charges, SEBI fees, stamp duty, GST and securities transaction tax are charged to the Statement of '
        'Profit and Loss in the year in which they are incurred.',
        'Taxes on income: Income-tax is the personal liability of the assessee; hence no provision for tax is made in these financial statements. '
        'Tax deducted at source is shown as a current asset and income-tax paid / refunded is adjusted through the capital account.',
        'Provisions and contingent liabilities: Provisions are recognised when there is a present obligation as a result of a past event and a '
        'reliable estimate can be made. Contingent liabilities are disclosed by way of note and are not provided for.',
    ]

def default_notes(res, d, fs, info):
    t = res.turnover
    notes = [
        'Contingent liabilities and commitments: Nil, as certified by the assessee.',
        'Confirmation of balances: Balances of borrowings, loans and advances, and balance with the stock broker are subject to confirmation and '
        'reconciliation, if any.',
        f'Turnover: Turnover in respect of derivative and intraday transactions has been computed as per the ICAI Guidance Note on Tax Audit '
        f'(aggregate of absolute favourable and unfavourable differences): F&O Rs {fmt(t.get("F&O turnover used", 0))}, intraday '
        f'Rs {fmt(t.get("Intraday turnover used", 0))}; delivery sales Rs {fmt(t.get("Delivery sales (stock-in-trade) - sale value", 0))}; '
        f'aggregate Rs {fmt(t.get("Aggregate business turnover for s.44AB", 0))}.',
        'Micro and small enterprises: No amount is payable to suppliers registered under the MSMED Act, 2006 as at the balance sheet date.',
        'Current assets: In the opinion of the assessee, current assets and loans and advances have a value on realisation in the ordinary course '
        'of business at least equal to the amount at which they are stated.',
    ]
    if abs(res.mtm_close) > 0.004 or abs(res.mtm_open) > 0.004:
        notes.append(f'Open F&O positions: Mark-to-market settled on futures contracts open on {nice_date(d.fy_end)} amounting to Rs {fmt(res.mtm_close)} '
                     f'is carried in the balance sheet; MTM of Rs {fmt(res.mtm_open)} on contracts open at the beginning of the year has been recognised '
                     f'on their square-off during the year.')
    if not info.prev_year_audited:
        notes.append(f'Opening balances: The financial statements for the year ended {nice_date(str(int(d.fy_start[:4])) + "-03-31")} were not audited. '
                     f'Opening balances as at {nice_date(d.fy_start)} have been taken as per the unaudited accounts certified by the assessee.')
    notes.append('Basis of books of account: Purchases, sales, profit / loss on F&O and intraday, brokerage, statutory levies and settlement balances '
                 'have been recorded on the basis of the ledger, contract notes, Tax P&L and holding statements issued by the stock broker. Closing '
                 'stock has been taken as per the demat holding statement as on the balance sheet date.')
    notes.append('Previous year: Figures of the previous year have been regrouped / reclassified wherever necessary.' if info.prev_year_audited
                 else 'Previous year: These are the first audited financial statements of the assessee; previous-year figures were not audited.')
    return notes

def policies(res, d, fs, info):
    a = info.policies_a or default_policies(res, d, fs, info)
    b = info.notes_b or default_notes(res, d, fs, info)
    return a, b

def broker_books_note_no(res, d, fs, info):
    b = info.notes_b or default_notes(res, d, fs, info)
    for i, t in enumerate(b, 1):
        if t.lower().startswith('basis of books'): return i
    return len(b)

def fmt(x):
    from .reports import fmt_inr
    return fmt_inr(x)

# --------------------------------------------------------------------------- computation of income (draft, s.115BAC)
SLABS_115BAC = [(400000, 0.0), (800000, 0.05), (1200000, 0.10), (1600000, 0.15), (2000000, 0.20), (2400000, 0.25), (None, 0.30)]

def slab_tax(ti):
    tax, prev = 0.0, 0.0
    for upto, rate in SLABS_115BAC:
        top = ti if upto is None else min(ti, upto)
        if top > prev: tax += (top - prev) * rate
        if upto is None or ti <= upto: break
        prev = upto
    return tax

def round10(x):
    return float(int((x + 5) // 10 * 10)) if x >= 0 else -float(int((-x + 5) // 10 * 10))

def computation(res, d, fs, info, inputs: Inputs):
    rows = []; add = lambda lab, amt=None, style='item': rows.append((lab, amt, style))
    spec = fs.spec_net; dividend = fs.dividend
    nonspec = fs.profit - dividend - spec
    os_items = ([('Dividend', dividend)] if abs(dividend) > 0.004 else []) + [(l, float(a)) for l, a in inputs.other_sources if abs(float(a)) > 0.004]
    os_total = sum(a for _, a in os_items)
    add('Income from business or profession', None, 'head')
    add('Net profit as per Statement of Profit and Loss', fs.profit)
    if abs(dividend) > 0.004: add('Less: dividend income considered under "Income from other sources"', -dividend)
    add('Non-speculative business income (delivery trading and F&O)', nonspec)
    add('Speculative business income (intraday) - s.43(5)', spec)
    cf_spec = 0.0
    if spec < 0:
        add('Speculative loss carried forward u/s 73 (cannot be set off against other income)', -spec); cf_spec = -spec; spec = 0.0
    cf_bus = 0.0
    if nonspec < 0 and os_total > 0:
        use = min(-nonspec, os_total); add('Business loss set off against income from other sources (s.71)', use); nonspec += use; os_total -= use
    if nonspec < 0:
        cf_bus = -nonspec; add('Business loss to be carried forward (s.72)', cf_bus); nonspec = 0.0
    bf_used = []
    bf_list = sorted(inputs.bf_losses, key=lambda x: str(x.get('ay', '')))
    # speculative losses b/f only against speculative income (s.73); business losses b/f against business income (s.72)
    for b in [x for x in bf_list if 'specul' in str(x.get('nature', '')).lower()]:
        amt = float(b.get('amount', 0) or 0); use = min(max(amt, 0), spec); spec -= use
        bf_used.append({**b, 'set_off': use, 'carried_forward': amt - use})
        if use > 0: add(f'Less: brought forward speculative loss set off - AY {b.get("ay", "")}', -use)
    for b in [x for x in bf_list if 'specul' not in str(x.get('nature', '')).lower()]:
        amt = float(b.get('amount', 0) or 0); avail = nonspec + spec; use = min(max(amt, 0), avail)
        u1 = min(use, nonspec); nonspec -= u1; spec -= (use - u1)
        bf_used.append({**b, 'set_off': use, 'carried_forward': amt - use})
        if use > 0: add(f'Less: brought forward business loss set off - AY {b.get("ay", "")}', -use)
    business = nonspec + spec
    add('Income from business (after set-off)', business, 'subtotal')
    add('Income from other sources', None, 'head')
    for l, a in os_items: add(l, a)
    os_final = max(os_total, 0.0) if os_items else 0.0
    add('Income from other sources (after set-off)', os_final, 'subtotal')
    gti = business + os_final
    add('Gross total income', gti, 'total')
    ded = float(inputs.deductions_via or 0)
    add('Less: deductions under Chapter VI-A', -ded)
    ti = max(gti - ded, 0.0); tir = round10(ti)
    add('Total income', ti, 'total'); add('Total income rounded off u/s 288A', tir, 'subtotal')
    for l, a in inputs.exempt: add(f'Exempt income (not included): {l}', float(a))
    tax = slab_tax(tir)
    add(f'Tax on total income (new regime u/s {info.regime})', tax)
    rebate = 0.0
    if tir <= 1200000: rebate = min(tax, 60000.0)
    elif tax > tir - 1200000: rebate = tax - (tir - 1200000)          # marginal relief on rebate
    if rebate: add('Less: rebate u/s 87A', -rebate)
    tax_after = tax - rebate
    sur = 0.0
    if tir > 20000000: sur = tax_after * 0.25
    elif tir > 10000000: sur = tax_after * 0.15
    elif tir > 5000000: sur = tax_after * 0.10
    if sur: add('Add: surcharge (marginal relief, if any, to be checked in Computax)', sur)
    cess = (tax_after + sur) * 0.04
    add('Add: health and education cess @ 4%', cess)
    total_tax = tax_after + sur + cess
    add('Tax liability', total_tax, 'subtotal')
    tds = sum(float(t.get('tds', 0) or 0) for t in inputs.tds)
    add('Less: TDS / TCS', -tds)
    bal = round10(total_tax - tds)
    add('Tax payable / (refundable) rounded off u/s 288B', bal, 'total')
    return {'rows': rows, 'gti': gti, 'ti': tir, 'tax': total_tax, 'tds': tds, 'balance': bal, 'bf_used': bf_used,
            'cf_business': cf_bus, 'cf_speculative': cf_spec}

# --------------------------------------------------------------------------- Form 3CB
def form3cb(res, d, fs, info):
    s = res.settings; addr = info.assessee_address or '[address of the assessee]'
    end = nice_date(d.fy_end); start = nice_date(d.fy_start)
    paras = [
        f'1. We have examined the Balance Sheet as on {end}, and the Profit and Loss Account for the period beginning from {start} to ending on {end}, '
        f'attached herewith, of {s.entity_name}, {addr}, PAN {s.pan or "[PAN]"}.',
        f'2. We certify that the Balance Sheet and the Profit and Loss Account are in agreement with the books of account maintained at the head office '
        f'at {info.books_address or addr} and Nil branches.',
        '3. (a) We report the following observations / comments / discrepancies / inconsistencies, if any: as stated in paragraph 5 below.',
        '(b) Subject to above - (A) We have obtained all the information and explanations which, to the best of our knowledge and belief, were necessary '
        'for the purpose of the audit. (B) In our opinion, proper books of account have been kept by the head office so far as appears from our '
        'examination of the books. (C) In our opinion and to the best of our information and according to the explanations given to us, the said '
        f'accounts, read with notes thereon, if any, give a true and fair view: (i) in the case of the Balance Sheet, of the state of the affairs of the '
        f'assessee as at {end}; and (ii) in the case of the Profit and Loss Account, of the profit / loss of the assessee for the year ended on that date.',
        '4. The statement of particulars required to be furnished under section 44AB is annexed herewith in Form No. 3CD.',
        '5. In our opinion and to the best of our information and according to explanations given to us, the particulars given in the said Form No. 3CD '
        'are true and correct subject to the following observations / qualifications, if any:',
    ]
    prev_end = nice_date(str(int(d.fy_start[:4])) + '-03-31')
    obs = []
    for k in info.observations:
        if k == 'opening' and info.prev_year_audited: continue
        if k in STD_OBSERVATIONS:
            obs.append(('Others', STD_OBSERVATIONS[k].format(prev_end=prev_end, fy_start_txt=start, bb_note=broker_books_note_no(res, d, fs, info))))
    for t in info.custom_observations:
        if str(t).strip(): obs.append(('Others', str(t).strip()))
    return paras, obs

# --------------------------------------------------------------------------- Form 3CD
def clause8_text(res):
    a = res.audit; dec = a.get('decision', ''); total = res.turnover.get('Aggregate business turnover for s.44AB', 0)
    if dec == 'REQUIRED' and any('44AB(e)' in r for r in a.get('reasons', [])):
        return '44AB(e) - business covered u/s 44AD(4) and income exceeds the maximum amount not chargeable to tax'
    if total > 10000000:
        return '44AB(a) - total sales, turnover or gross receipts in business exceeding the specified limit'
    if dec == 'NOT REQUIRED':
        return 'Audit not mandatory as per the decision engine - audit conducted on request / under clause to be confirmed by the CA'
    return '44AB(a) / 44AB(e) - to be confirmed by the CA (audit decision: ' + dec + ')'

def form3cd(res, d, fs, info, inputs: Inputs, comp):
    s = res.settings; t = res.turnover; ov = info.clause_overrides
    end = nice_date(d.fy_end)
    nature = '; '.join(f'{c[1]} - {c[2]} ({c[0]})' for c in info.business_codes)
    spec_loss = fs.spec_net < 0
    bf = inputs.bf_losses
    bf_txt = '; '.join(f"AY {b.get('ay', '')}: {b.get('nature', 'Business loss')} Rs {fmt(b.get('amount', 0))}" for b in bf) if bf else 'Nil'
    has_ppe = abs(fs.totals.get('6', 0)) > 0.004
    rows = [
        ('Part A', '', ''),
        ('1', 'Name of the assessee', s.entity_name),
        ('2', 'Address', info.assessee_address or '[to be entered]'),
        ('3', 'Permanent Account Number (PAN)', s.pan),
        ('4', 'Whether liable to pay indirect tax (excise, service tax, sales tax, GST, customs etc.); if yes, registration number',
         info.gst_registered if info.gst_registered != 'No' else 'No - no GST registration; trading in securities and F&O is not a supply of goods / services'),
        ('5', 'Status', s.entity_type),
        ('6', 'Previous year', f'from {nice_date(d.fy_start)} to {end}'),
        ('7', 'Assessment year', ay_text(d)),
        ('8', 'Relevant clause of section 44AB under which the audit has been conducted', clause8_text(res)),
        ('8a', 'Whether opted for taxation under section 115BA / 115BAA / 115BAB / 115BAC / 115BAD / 115BAE', f'Yes (section {info.regime})' if info.regime else 'No'),
        ('Part B', '', ''),
        ('9(a)', 'If firm or AOP, names of partners / members and profit sharing ratios', 'NA'),
        ('9(b)', 'Change in partners / members or profit sharing ratio', 'NA'),
        ('10(a)', 'Nature of business or profession', nature),
        ('10(b)', 'Change in the nature of business or profession', 'No'),
        ('11(a)', 'Whether books of account are prescribed u/s 44AA; if yes, list', 'As per Annexure "A"'),
        ('11(b)', 'List of books of account maintained and address', 'As per Annexure "A"'),
        ('11(c)', 'List of books of account and documents examined', 'As per Annexure "A"'),
        ('12', 'Whether the P&L includes profits assessable on presumptive basis (44AD, 44ADA, 44AE etc.)', 'No'),
        ('13(a)', 'Method of accounting employed in the previous year', f'{info.method} system of accounting'),
        ('13(b)', 'Change in the method of accounting vis-a-vis the preceding previous year', 'No'),
        ('13(c)', 'Details and effect of such change', 'NA'),
        ('13(d)', 'Whether any adjustment is required for complying with ICDS u/s 145(2)', 'No'),
        ('13(e)', 'Details of such adjustments', 'NA'),
        ('13(f)', 'Disclosure as per ICDS', 'ICDS I, IV, IX, X: as per accounting policies and notes to the financial statements. ICDS II / VIII: shares held as stock-in-trade are valued at '
         + ('cost (FIFO).' if s.stock_valuation == 'COST' else 'lower of cost (FIFO) and market value, scrip-wise.')),
        ('14(a)', 'Method of valuation of closing stock', 'Equity shares held as stock-in-trade are valued at ' + ('cost computed on FIFO basis.' if s.stock_valuation == 'COST'
         else 'lower of cost (FIFO basis) and market value, being the closing price on the recognised stock exchange on the balance sheet date.')),
        ('14(b)', 'Deviation from the method of valuation prescribed u/s 145A and its effect', 'No'),
        ('15', 'Capital asset converted into stock-in-trade', 'NA'),
        ('16(a)', 'Items falling within the scope of section 28 not credited to P&L', 'Nil'),
        ('16(b)', 'Proforma credits, drawbacks, refunds of duty / tax not credited', 'Nil'),
        ('16(c)', 'Escalation claims accepted', 'Nil'),
        ('16(d)', 'Any other item of income not credited to P&L',
         '; '.join(f'{l} Rs {fmt(a)}' for l, a in inputs.other_sources) + ' - not credited to the Profit and Loss Account; offered to tax under "Income from other sources".'
         if inputs.other_sources else 'Nil'),
        ('16(e)', 'Capital receipt, if any', 'Nil'),
        ('17', 'Land or building transferred for consideration less than value u/s 43CA / 50C', 'No'),
        ('18', 'Particulars of depreciation allowable as per the Income-tax Act', 'As per depreciation chart attached' if has_ppe else 'NA - no depreciable assets'),
        ('19', 'Amounts admissible under sections 32AC, 33AB, 35 etc.', 'Nil'),
        ('20(a)', 'Bonus / commission to employees otherwise payable as profit or dividend [s.36(1)(ii)]', 'Nil'),
        ('20(b)', 'Employee contributions to funds received [s.36(1)(va)]', 'Nil'),
        ('21(a)', 'Expenditure of capital / personal nature, advertisement in political souvenirs, club expenses, penalties, etc.',
         'According to the information and explanations given to us, no such expenditure was debited to the Profit and Loss Account.'),
        ('21(b)', 'Amounts inadmissible u/s 40(a)', 'Nil'),
        ('21(c)', 'Interest, salary etc. inadmissible u/s 40(b) / 40(ba)', 'NA'),
        ('21(d)', 'Disallowance / deemed income u/s 40A(3) and 40A(3A)',
         'On the basis of the examination of books of account and other relevant documents, payments exceeding the limit u/s 40A(3) were made through banking channels.'),
        ('21(e)', 'Provision for gratuity not allowable u/s 40A(7)', 'Nil'),
        ('21(f)', 'Sum paid as employer not allowable u/s 40A(9)', 'Nil'),
        ('21(g)', 'Particulars of liability of a contingent nature', 'Nil'),
        ('21(h)', 'Amount inadmissible u/s 14A', 'Nil'),
        ('21(i)', 'Amount inadmissible under the proviso to s.36(1)(iii)', 'Nil'),
        ('22', 'Interest inadmissible u/s 23 of the MSMED Act, 2006 and amounts payable to micro / small enterprises', 'No amount is payable to any micro or small enterprise as at the year end.'),
        ('23', 'Payments to persons specified u/s 40A(2)(b)', 'Nil'),
        ('24', 'Amounts deemed to be profits u/s 32AC, 32AD, 33AB, 33ABA, 33AC', 'Nil'),
        ('25', 'Profit chargeable to tax u/s 41', 'Nil'),
        ('26', 'Sums referred to in section 43B - paid / not paid', 'Nil'),
        ('26(ii)', 'Whether GST, customs duty or other indirect tax is passed through the P&L', 'No'),
        ('27(a)', 'CENVAT credit availed / utilised', 'NA'),
        ('27(b)', 'Prior period income / expenditure', 'Nil'),
        ('28-29', 'Omitted from AY 2025-26', '-'),
        ('29A / 29B', 'Income chargeable u/s 56(2)(ix) / 56(2)(x)', 'NA'),
        ('30', 'Amount borrowed on hundi / repaid otherwise than by account payee cheque [s.69D]', 'No'),
        ('30A-30C', 'Primary adjustment u/s 92CE; interest exceeding Rs 1 crore u/s 94B; impermissible avoidance arrangement', 'NA'),
        ('31(a)', 'Loans or deposits accepted exceeding the limit u/s 269SS', 'As per Annexure "B"' if inputs.loans_taken else 'Nil'),
        ('31(b)', 'Specified sum accepted u/s 269SS; receipts / payments u/s 269ST', 'Nil'),
        ('31(c)', 'Repayment of loan / deposit exceeding the limit u/s 269T', 'As per Annexure "C"' if inputs.repayments else 'Nil'),
        ('31(d)-(e)', 'Repayment received otherwise than by account payee cheque / draft / ECS', 'Nil'),
        ('32(a)', 'Details of brought forward loss or depreciation allowance', bf_txt),
        ('32(b)', 'Change in shareholding u/s 79', 'NA'),
        ('32(c)', 'Speculation loss referred to in section 73 incurred during the previous year',
         f'Yes - speculation loss Rs {fmt(-fs.spec_net)} (intraday equity)' if spec_loss else 'No'),
        ('32(d)', 'Loss in specified business u/s 73A', 'No'),
        ('32(e)', 'Company deemed to be carrying on speculation business (Explanation to s.73)', 'NA'),
        ('33', 'Section-wise deductions admissible under Chapter VI-A or Chapter III', 'Nil' if not inputs.deductions_via else f'Rs {fmt(inputs.deductions_via)}'),
        ('34(a)', 'Whether required to deduct or collect tax (Chapter XVII-B / XVII-BB)',
         'No - the assessee was not liable to tax audit in the immediately preceding financial year; hence provisions of sections 194A, 194C, 194J etc. '
         'applicable on that basis do not apply.' if not info.prev_year_audited else 'To be filled by the CA from TDS returns'),
        ('34(b)', 'Statement of tax deducted or collected furnished', 'NA'),
        ('34(c)', 'Interest u/s 201(1A) / 206C(7)', 'NA'),
        ('35(a)', 'Quantitative details of principal items of goods traded', 'As per Annexure "E" (shares held as stock-in-trade, in numbers)'),
        ('35(b)', 'Quantitative details of raw materials, finished goods and by-products', 'NA - not a manufacturing concern'),
        ('36A', 'Dividend referred to in s.2(22)(e)', 'NA'),
        ('36B', 'Amount received for buyback of shares u/s 2(22)(f)',
         'Yes - refer buyback details in the workings' if (res.audit and (d.exits.segment == 'BUYBACK').any()) else 'NA'),
        ('37', 'Cost audit', 'No'), ('38', 'Audit under the Central Excise Act', 'No'), ('39', 'Audit u/s 72A of the Finance Act, 1994', 'No'),
        ('40', 'Details regarding turnover, gross profit etc. for the previous year and preceding previous year', 'As per Annexure "D"'),
        ('41', 'Demand raised or refund issued under other tax laws', 'Nil'),
        ('42', 'Statement in Form 61 / 61A / 61B', 'NA'),
        ('43', 'Report u/s 286(2) (country-by-country)', 'NA'),
        ('44', 'Break-up of total expenditure of entities registered or not registered under GST',
         'We have been informed by the assessee that the information required under this clause has not been maintained in absence of any disclosure '
         'requirement under the GST statute; the accounting software is not configured to generate such report. Hence we are unable to verify and report '
         'the information in this clause.'),
    ]
    return [(c, p, ov.get(c, r)) for c, p, r in rows]

def annexures(res, d, fs, info, inputs):
    t = res.trading
    A = {'prescribed': 'Not prescribed', 'address': info.books_address or info.assessee_address or '[address]',
         'books': ['Cash book', 'Bank book', 'Ledger', 'Journal', 'Contract notes', 'Tax profit and loss statement (broker)',
                   'Demat holding statement (computerised)']}
    turnover = fs.revenue; gp = fs.revenue - fs.purchases - fs.totals.get('15', 0)
    py = inputs.prev_year or {}
    def ratio(a, b): return (a / b * 100) if b else 0.0
    D = [('Total turnover of the assessee', turnover, None, py.get('turnover', 0), None),
         ('Gross profit / turnover', gp, ratio(gp, turnover), py.get('gp', 0), ratio(py.get('gp', 0), py.get('turnover', 0))),
         ('Net profit / turnover', fs.profit, ratio(fs.profit, turnover), py.get('np', 0), ratio(py.get('np', 0), py.get('turnover', 0))),
         ('Stock-in-trade / turnover', fs.closing_stock, ratio(fs.closing_stock, turnover), py.get('stock', 0), ratio(py.get('stock', 0), py.get('turnover', 0))),
         ('Material consumed / finished goods produced', 0.0, 0.0, 0.0, 0.0)]
    E = pd.DataFrame({'Scrip': t.symbol, 'ISIN': t['isin'], 'Opening (nos)': t.open_qty, 'Purchases / additions (nos)': t.purch_qty + t.other_add_qty,
                      'Sales (nos)': t.sale_qty, 'Closing (nos)': t.close_qty, 'Shortage / excess (nos)': (-t.shortfall_qty + 0.0)})
    E = E[(E[['Opening (nos)', 'Purchases / additions (nos)', 'Sales (nos)', 'Closing (nos)']].abs().sum(axis=1) > 0)]
    return {'A': A, 'B': inputs.loans_taken, 'C': inputs.repayments, 'D': D, 'E': E.reset_index(drop=True), 'gp': gp}

def scripwise_stock(res):
    t = res.trading
    df = pd.DataFrame({'Scrip': t.symbol, 'ISIN': t['isin'], 'Quantity': t.close_qty, 'Cost': t.close_cost,
                       'Market price': t.close_mkt_price, 'Market value': t.close_mkt_value, 'Carrying value': t.close_value_books})
    return df[df.Quantity.abs() > 0].reset_index(drop=True)

# --------------------------------------------------------------------------- input template
TEMPLATE_SHEETS = {
    'Trial_Balance': ['Ledger', 'Group (Tally parent)', 'Primary group', 'Opening (Dr + / Cr -)', 'Closing (Dr + / Cr -)'],
    'Other_Sources': ['Particulars', 'Amount'],
    'Exempt_Income': ['Particulars', 'Amount'],
    'TDS': ['Deductor', 'TAN', 'Amount paid / credited', 'TDS'],
    'BF_Losses': ['Assessment year', 'Nature (Business / Speculative)', 'Amount', 'Assessed u/s', 'Order date'],
    'Clause31a_Loans_Taken': ['Name', 'Address', 'PAN', 'Amount taken', 'Squared up (Yes/No)', 'Maximum outstanding', 'Mode'],
    'Clause31c_Repayments': ['Name', 'Address', 'PAN', 'Amount repaid', 'Maximum outstanding', 'Mode'],
    'Previous_Year': ['Item', 'Amount'],
    'Deductions': ['Section', 'Amount'],
}

def write_template(path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook(); wb.remove(wb.active)
    ex = {'Trial_Balance': [['HDFC Bank - Savings', 'Bank Accounts', 'Current Assets', 150000, 365000],
                            ['Unsecured Loan - ABC', 'Unsecured Loans', 'Loans (Liability)', -500000, -800000],
                            ['Salary to Staff', 'Indirect Expenses', 'Indirect Expenses', 0, 120000]],
          'Other_Sources': [['Interest on savings bank account', 4028]], 'Exempt_Income': [['Share of profit from firm (s.10(2A))', 0]],
          'TDS': [['ABC Ltd', 'MUMA00000A', 25000, 2500]], 'BF_Losses': [['2025-26', 'Business', 100000, '143(1)', '2025-10-24']],
          'Clause31a_Loans_Taken': [['ABC', 'Jaipur', 'AAAAA0000A', 500000, 'No', 800000, 'Net banking']],
          'Clause31c_Repayments': [['ABC', 'Jaipur', 'AAAAA0000A', 200000, 800000, 'Net banking']],
          'Previous_Year': [['Turnover', 0], ['Gross profit', 0], ['Net profit', 0], ['Stock-in-trade', 0]],
          'Deductions': [['80C', 0]]}
    for name, cols in TEMPLATE_SHEETS.items():
        ws = wb.create_sheet(name); ws.append(cols)
        for c in ws[1]: c.font = Font(name='Arial', bold=True, color='FFFFFF'); c.fill = PatternFill('solid', fgColor='0C447C')
        for r in ex.get(name, []):
            ws.append(r)
            for c in ws[ws.max_row]: c.font = Font(name='Arial', color='0000FF', italic=True)
        for i in range(1, len(cols) + 1): ws.column_dimensions[chr(64 + i)].width = 26
    info = wb.create_sheet('Read_me', 0)
    for line in ['TradeBooks input template - fill only what applies; delete the blue example rows.',
                 'Trial_Balance: the COMPLETE trial balance of the assessee (all ledgers, including the broker ledgers posted by TradeBooks).',
                 '  If left blank, statements are prepared from the broker books only. Debit balances positive, credit balances negative.',
                 '  Primary group: Tally primary group (Capital Account, Loans (Liability), Current Liabilities, Fixed Assets, Investments, Current Assets,',
                 '  Sales Accounts, Purchase Accounts, Direct / Indirect Incomes, Direct / Indirect Expenses).',
                 'Other_Sources: income credited directly to capital (SB interest, FD interest, interest on IT refund).',
                 'BF_Losses: brought forward losses for clause 32(a) and the computation.', 'Clause31a / 31c: loans taken and repaid (Annexures B and C).',
                 'Previous_Year: figures for clause 40 (Annexure D).']:
        info.append([line])
    wb.save(path)

def read_template(path) -> Inputs:
    x = pd.read_excel(path, sheet_name=None)
    inp = Inputs()
    def rows(name):
        df = x.get(name)
        if df is None: return []
        df = df.dropna(how='all')
        return df.values.tolist()
    tb = rows('Trial_Balance')
    if tb:
        recs = []
        for r in tb:
            led, grp, prim = str(r[0]).strip(), str(r[1]).strip(), str(r[2]).strip() if len(r) > 2 and str(r[2]) != 'nan' else ''
            chain = [grp] + ([prim] if prim and prim != grp else [])
            recs.append({'ledger': led, 'group': grp, 'chain': ' > '.join(chain), 'opening': float(r[3] or 0) if str(r[3]) != 'nan' else 0.0,
                         'closing': float(r[4] or 0) if str(r[4]) != 'nan' else 0.0})
        inp.tb = pd.DataFrame(recs); inp.tb_source = f'Trial balance from {Path(path).name}'
    inp.other_sources = [[str(r[0]), float(r[1])] for r in rows('Other_Sources') if str(r[1]) != 'nan' and float(r[1])]
    inp.exempt = [[str(r[0]), float(r[1])] for r in rows('Exempt_Income') if str(r[1]) != 'nan' and float(r[1])]
    inp.tds = [{'deductor': r[0], 'tan': r[1], 'paid': float(r[2] or 0), 'tds': float(r[3] or 0)} for r in rows('TDS')]
    inp.bf_losses = [{'ay': str(r[0]), 'nature': str(r[1]), 'amount': float(r[2] or 0), 'order': str(r[3]), 'date': str(r[4])} for r in rows('BF_Losses')]
    inp.loans_taken = [dict(zip(['name', 'address', 'pan', 'amount', 'squared_up', 'max_outstanding', 'mode'], r)) for r in rows('Clause31a_Loans_Taken')]
    inp.repayments = [dict(zip(['name', 'address', 'pan', 'amount', 'max_outstanding', 'mode'], r)) for r in rows('Clause31c_Repayments')]
    py = {str(r[0]).lower(): float(r[1] or 0) for r in rows('Previous_Year') if str(r[1]) != 'nan'}
    inp.prev_year = {'turnover': py.get('turnover', 0), 'gp': py.get('gross profit', 0), 'np': py.get('net profit', 0), 'stock': py.get('stock-in-trade', 0)}
    inp.deductions_via = sum(float(r[1] or 0) for r in rows('Deductions') if str(r[1]) != 'nan')
    return inp

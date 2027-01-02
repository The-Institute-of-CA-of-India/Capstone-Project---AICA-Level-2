"""Statement heads: one row drives mapping, ICAI statements and the Genius import file.
code: (label, side, ICAI line, Genius target)
Genius target = (sheet, cell) | ('TOD','other_rev'|'direct') | ('PLOD','income'|'expense') | ('BAD',)"""
BS, TR, PL, MF = 'Balance Sheet', 'Trading Account', 'Profit and Loss Account', 'Manufacturing Account'
H = {}
def h(code, label, side, line, tgt):
    H[code] = dict(code=code, label=label, side=side, line=line, tgt=tgt)
def bs(c): return (BS, c)
def pl(c): return (PL, c)
def tr(c): return (TR, c)
def mf(c): return (MF, c)
# ---- Owners' funds and liabilities
h('CAPITAL', "Capital / Corpus", 'L', "Owners' capital account", bs('K3'))
h('DRAWINGS', "Drawings", 'L', "Owners' capital account", bs('K3'))
h('PL_APPR', "Profit & Loss A/c (balance / transfer)", 'L', "Owners' capital account", bs('K3'))
h('RES_REVAL', "Revaluation reserve", 'L', "Reserves and surplus", bs('I5'))
h('RES_CAP', "Capital reserve", 'L', "Reserves and surplus", bs('I6'))
h('RES_STAT', "Statutory reserve", 'L', "Reserves and surplus", bs('I7'))
h('RES_OTH', "Other reserves / funds", 'L', "Reserves and surplus", bs('I8'))
h('SL_FC', "Secured foreign currency loan", 'L', "Long-term borrowings", bs('I13'))
h('SL_BANK', "Secured loan - bank", 'L', "Long-term borrowings", bs('I15'))
h('SL_OD', "Bank OD / Cash credit", 'L', "Short-term borrowings", bs('I15'))
h('SL_OTH', "Secured loan - others", 'L', "Long-term borrowings", bs('I16'))
h('UL_BANK', "Unsecured loan - bank", 'L', "Long-term borrowings", bs('I20'))
h('UL_OTH', "Unsecured loan - others", 'L', "Long-term borrowings", bs('I21'))
h('DTL', "Deferred tax liability", 'L', "Deferred tax liability (net)", bs('K24'))
h('ADV_40A', "Advances from 40A(2)(b) persons", 'L', "Other current liabilities", bs('I26'))
h('ADV_OTH', "Advances from customers / others", 'L', "Other current liabilities", bs('I27'))
h('CREDITORS', "Sundry creditors", 'L', "Trade payables", bs('I71'))
h('LEASE', "Liability for leased assets", 'L', "Other long-term liabilities", bs('I72'))
h('INT_ACC', "Interest accrued", 'L', "Other current liabilities", bs('I73'))
h('INT_ND', "Interest accrued but not due", 'L', "Other current liabilities", bs('I74'))
h('PROV_TAX', "Provision for income tax", 'L', "Short-term provisions", bs('I77'))
h('PROV_EMP', "Provision - leave / gratuity", 'L', "Long-term provisions", bs('I78'))
h('PROV_OTH', "Expenses payable / other provisions", 'L', "Short-term provisions", bs('I79'))
h('DUTIES', "Duties and taxes payable", 'L', "Other current liabilities", bs('I79'))
# ---- Assets
h('FA', "Fixed assets (tangible)", 'A', "Property, plant and equipment", ('FA',))
h('CWIP', "Capital work-in-progress", 'A', "Capital work-in-progress", bs('I35'))
h('INV_LTQ', "Long-term investment - quoted", 'A', "Non-current investments", bs('I39'))
h('INV_LTU', "Long-term investment - unquoted", 'A', "Non-current investments", bs('I40'))
h('INV_EQ', "Short-term investment - equity", 'A', "Current investments", bs('I43'))
h('INV_PREF', "Short-term investment - preference", 'A', "Current investments", bs('I44'))
h('INV_DEB', "Short-term investment - debentures", 'A', "Current investments", bs('I45'))
h('STK_STORES', "Stock - stores / consumables", 'A', "Inventories", bs('I51'))
h('STK_RM', "Stock - raw material", 'A', "Inventories", bs('I52'))
h('STK_WIP', "Stock - work-in-progress", 'A', "Inventories", bs('I53'))
h('STK_FG', "Stock - finished / traded goods", 'A', "Inventories", bs('I54'))
h('DEBTORS', "Sundry debtors", 'A', "Trade receivables", bs('K56'))
h('CASH', "Cash-in-hand", 'A', "Cash and bank balances", bs('I58'))
h('BANK', "Bank balances", 'A', "Cash and bank balances", bs('I59'))
h('OCA', "Other current assets", 'A', "Other current assets", bs('K61'))
h('LA_ADV', "Advances recoverable", 'A', "Short-term loans and advances", bs('I64'))
h('LA_DEP', "Deposits and loans given", 'A', "Long-term loans and advances", bs('I65'))
h('LA_REV', "Balance with revenue authorities", 'A', "Short-term loans and advances", bs('I66'))
h('MISC_EXP', "Misc. expenditure not written off", 'A', "Other non-current assets", bs('I83'))
h('DTA', "Deferred tax asset", 'A', "Deferred tax asset (net)", bs('I84'))
# ---- Income
h('SALES', "Sale of goods", 'I', "Revenue from operations", tr('I4'))
h('SERVICE', "Sale of services", 'I', "Revenue from operations", tr('I5'))
h('PROF', "Gross receipts from profession", 'I', "Revenue from operations", tr('K8'))
h('OP_REV', "Other operating revenue", 'I', "Revenue from operations", ('TOD', 'other_rev'))
for c, l, cell in [('OI_RENT','Rent income','I4'),('OI_COMM','Commission income','I5'),('OI_DIV','Dividend income','I6'),
    ('OI_INT','Interest income','I7'),('OI_PFA','Profit on sale of fixed asset','I8'),('OI_PINV','Profit on sale of investment','I10'),
    ('OI_FX','Foreign exchange gain','I11')]:
    h(c, l, 'I', "Other income", pl(cell))
h('OI_OTH', "Other income / donations received", 'I', "Other income", ('PLOD', 'income'))
# ---- Direct costs
h('PURCHASE', "Purchases", 'E', "Cost of materials / purchases", ('PUR',))
h('CARRIAGE', "Carriage inward", 'E', "Direct expenses", ('DIR', 'I26', 'I8'))
h('DIR_POWER', "Power and fuel (direct)", 'E', "Direct expenses", ('DIR', 'I27', 'I9'))
h('DIR_OTH', "Other direct expenses", 'E', "Direct expenses", ('DIR', None, 'I10'))
h('WAGES', "Direct wages", 'E', "Employee benefits expense", ('DIR', None, 'K6'))
for c, l, cell in [('FAC_WAGES','Factory indirect wages','I12'),('FAC_RENT','Factory rent and rates','I13'),('FAC_INS','Factory insurance','I14'),
    ('FAC_FUEL','Factory fuel and power','I15'),('FAC_GEN','Factory general expenses','I16')]:
    h(c, l, 'E', "Direct expenses", mf(cell))
# ---- Indirect expenses
def ex(c, l, cell, line="Other expenses"): h(c, l, 'E', line, pl(cell))
ex('FREIGHT','Freight outward','K18'); ex('STORES','Stores and spares consumed','K19'); ex('POWER','Power and fuel','K20')
ex('RENT','Rent','K21'); ex('REP_BLD','Repairs - building','K22'); ex('REP_MC','Repairs - machinery','K23')
EMP = "Employee benefits expense"
ex('SALARY','Salaries and wages','I25',EMP); ex('BONUS','Bonus','I26',EMP); ex('PF','Provident fund contribution','I31',EMP)
ex('EMP_OTH','Other employee benefits','I34',EMP); ex('WELFARE','Staff welfare','K43',EMP)
ex('INSURANCE','Insurance','I41'); ex('ENTERTAIN','Entertainment','K44'); ex('HOSPITAL','Hospitality','K45'); ex('CONF','Conference','K46')
ex('PROMO','Sales promotion','K47'); ex('ADVT','Advertisement','K48'); ex('COMM','Commission paid','I51'); ex('ROYALTY','Royalty','I55')
ex('PROF_FEE','Professional / consultancy fees','I59'); ex('HOTEL','Hotel and lodging','K61'); ex('TRAVEL','Travelling','K62')
ex('FOREIGN','Foreign travel','K63'); ex('CONVEY','Conveyance','K64'); ex('PHONE','Telephone and internet','K65')
ex('CLUB','Club expenses','K67'); ex('FESTIVAL','Festival expenses','K68'); ex('GIFT','Gift','K70'); ex('DONATION','Donation','K71')
ex('RATES','Rates and taxes','I81'); ex('AUDIT','Audit fee','K83')
h('OTH_EXP', "Other expenses (named)", 'E', "Other expenses", ('PLOD', 'expense'))
h('PARTNER_REM', "Partners' remuneration", 'E', "Partners' remuneration", ('PLOD', 'expense'))
h('PARTNER_INT', "Interest on partners' capital", 'E', "Interest on partners' capital", pl('I95'))
h('BADDEBT', "Bad debts", 'E', "Other expenses", ('BAD',))
h('PROV_EXP', "Provisions debited to P&L", 'E', "Other expenses", pl('K91'))
h('INTEREST', "Interest on loans", 'E', "Finance costs", pl('I95'))
h('BANK_CHG', "Bank charges", 'E', "Finance costs", ('PLOD', 'expense'))
h('DEP', "Depreciation", 'E', "Depreciation and amortisation", pl('K97'))
h('TAX', "Current tax", 'E', "Current tax", pl('K100'))
h('DTAX', "Deferred tax", 'E', "Deferred tax", pl('K101'))

L_ORDER = ["Owners' capital account","Reserves and surplus","Long-term borrowings","Deferred tax liability (net)",
    "Other long-term liabilities","Long-term provisions","Short-term borrowings","Trade payables","Other current liabilities","Short-term provisions"]
A_ORDER = ["Property, plant and equipment","Capital work-in-progress","Non-current investments","Deferred tax asset (net)",
    "Long-term loans and advances","Other non-current assets","Current investments","Inventories","Trade receivables",
    "Cash and bank balances","Short-term loans and advances","Other current assets"]
BS_LAYOUT = [("OWNERS' FUNDS AND LIABILITIES", [("Owners' funds", L_ORDER[:2]), ("Non-current liabilities", L_ORDER[2:6]),
              ("Current liabilities", L_ORDER[6:])]),
             ("ASSETS", [("Non-current assets", A_ORDER[:6]), ("Current assets", A_ORDER[6:])])]
INCOME_LINES = ["Revenue from operations", "Other income"]
EXPENSE_LINES = ["Cost of materials / purchases","Changes in inventories","Direct expenses","Employee benefits expense",
    "Finance costs","Depreciation and amortisation","Other expenses"]
APPROP_LINES = ["Interest on partners' capital", "Partners' remuneration"]
TAX_LINES = ["Current tax", "Deferred tax"]

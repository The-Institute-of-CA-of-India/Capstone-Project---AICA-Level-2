# keyword -> classification, first match wins (from the firm's Rules sheet)
RULES = [
[
"partner remuneration",
"Partners Remuneration"
],
[
"remuneration to partner",
"Partners Remuneration"
],
[
"remuneration",
"Partners Remuneration"
],
[
"opening stock",
"Opening Stock"
],
[
"closing stock",
"Inventories"
],
[
"stock-in-hand",
"Inventories"
],
[
"stock in hand",
"Inventories"
],
[
"closing inventory",
"Inventories"
],
[
"inventory",
"Inventories"
],
[
"purchase account",
"Purchases"
],
[
"purchase",
"Purchases"
],
[
"raw material",
"Purchases"
],
[
"interest on tds",
"Other Expenses"
],
[
"interest on vat",
"Other Expenses"
],
[
"interest on gst",
"Other Expenses"
],
[
"interest on it refund",
"Other Income"
],
[
"interest on income tax",
"Other Income"
],
[
"fdr interest",
"Other Income"
],
[
"interest received",
"Other Income"
],
[
"interest income",
"Other Income"
],
[
"dividend",
"Other Income"
],
[
"incentive",
"Other Income"
],
[
"dbk",
"Other Income"
],
[
"duty drawback",
"Other Income"
],
[
"drawback",
"Other Income"
],
[
"capital gain",
"Other Income"
],
[
"misc income",
"Other Income"
],
[
"miscellaneous income",
"Other Income"
],
[
"discount received",
"Other Income"
],
[
"rent received",
"Other Income"
],
[
"commission received",
"Other Income"
],
[
"indirect income",
"Other Income"
],
[
"other income",
"Other Income"
],
[
"job work income",
"Revenue from Operations"
],
[
"job work receipt",
"Revenue from Operations"
],
[
"sale of service",
"Revenue from Operations"
],
[
"sales account",
"Revenue from Operations"
],
[
"sales",
"Revenue from Operations"
],
[
"sale ",
"Revenue from Operations"
],
[
"revenue",
"Revenue from Operations"
],
[
"direct income",
"Revenue from Operations"
],
[
"computer repair",
"Other Expenses"
],
[
"computer reapring",
"Other Expenses"
],
[
"reapring",
"Other Expenses"
],
[
"repairing",
"Other Expenses"
],
[
"repair",
"Other Expenses"
],
[
"equipments exp",
"Other Expenses"
],
[
"equipment exp",
"Other Expenses"
],
[
"maintenance",
"Other Expenses"
],
[
"amc",
"Other Expenses"
],
[
"interest on partners capital",
"Interest to Partners"
],
[
"interest on partner",
"Interest to Partners"
],
[
"interest on capital",
"Interest to Partners"
],
[
"interest to partner",
"Interest to Partners"
],
[
"interest on bank loan",
"Finance Costs"
],
[
"interest on term loan",
"Finance Costs"
],
[
"bank loan interest",
"Finance Costs"
],
[
"loan processing",
"Finance Costs"
],
[
"interest exp",
"Finance Costs"
],
[
"interest expense",
"Finance Costs"
],
[
"finance cost",
"Finance Costs"
],
[
"interest paid",
"Finance Costs"
],
[
"depreciation",
"Depreciation"
],
[
"amortization",
"Depreciation"
],
[
"amortisation",
"Depreciation"
],
[
"salary payable",
"Other Current Liabilities"
],
[
"wages payable",
"Other Current Liabilities"
],
[
"staff welfare",
"Other Expenses"
],
[
"salary",
"Employee Benefits"
],
[
"wages",
"Employee Benefits"
],
[
"labour",
"Employee Benefits"
],
[
"bonus",
"Employee Benefits"
],
[
"gratuity",
"Employee Benefits"
],
[
"provident fund",
"Employee Benefits"
],
[
"pf contribution",
"Employee Benefits"
],
[
"esic",
"Employee Benefits"
],
[
"epf",
"Employee Benefits"
],
[
"staff",
"Employee Benefits"
],
[
"partners capital",
"Owners Capital"
],
[
"partner capital",
"Owners Capital"
],
[
"capital account",
"Owners Capital"
],
[
"drawings",
"Owners Capital"
],
[
"profit & loss a/c",
"Owners Capital"
],
[
"profit and loss a/c",
"Owners Capital"
],
[
"reserves",
"Owners Capital"
],
[
"reserve",
"Owners Capital"
],
[
"term loan",
"Long-term Borrowings"
],
[
"secured loan",
"Long-term Borrowings"
],
[
"loan from bank",
"Long-term Borrowings"
],
[
"bank loan",
"Long-term Borrowings"
],
[
"unsecured loan",
"Long-term Borrowings"
],
[
"loans (liability)",
"Long-term Borrowings"
],
[
"cash credit",
"Short-term Borrowings"
],
[
"bank od",
"Short-term Borrowings"
],
[
"overdraft",
"Short-term Borrowings"
],
[
"cc account",
"Short-term Borrowings"
],
[
"current maturities",
"Short-term Borrowings"
],
[
"sundry creditor",
"Trade Payables"
],
[
"creditors for goods",
"Trade Payables"
],
[
"trade payable",
"Trade Payables"
],
[
"creditors",
"Trade Payables"
],
[
"tds payable",
"Other Current Liabilities"
],
[
"tcs payable",
"Other Current Liabilities"
],
[
"gst payable",
"Other Current Liabilities"
],
[
"rcm payable",
"Other Current Liabilities"
],
[
"duties & taxes",
"Other Current Liabilities"
],
[
"duties and taxes",
"Other Current Liabilities"
],
[
"professional tax payable",
"Other Current Liabilities"
],
[
"pt payable",
"Other Current Liabilities"
],
[
"lwf payable",
"Other Current Liabilities"
],
[
"advance from customer",
"Other Current Liabilities"
],
[
"advances from customer",
"Other Current Liabilities"
],
[
"expenses payable",
"Other Current Liabilities"
],
[
"outstanding expense",
"Other Current Liabilities"
],
[
"audit fee payable",
"Other Current Liabilities"
],
[
"provision for",
"Short-term Provisions"
],
[
"building",
"Property Plant & Equipment"
],
[
"plant & machinery",
"Property Plant & Equipment"
],
[
"plant and machinery",
"Property Plant & Equipment"
],
[
"machinery",
"Property Plant & Equipment"
],
[
"furniture",
"Property Plant & Equipment"
],
[
"fixture",
"Property Plant & Equipment"
],
[
"computer",
"Property Plant & Equipment"
],
[
"vehicle",
"Property Plant & Equipment"
],
[
"motor car",
"Property Plant & Equipment"
],
[
"electrification",
"Property Plant & Equipment"
],
[
"office equipment",
"Property Plant & Equipment"
],
[
"land",
"Property Plant & Equipment"
],
[
"fixed asset",
"Property Plant & Equipment"
],
[
"dead stock",
"Property Plant & Equipment"
],
[
"mutual fund",
"Investment"
],
[
"ppf",
"Investment"
],
[
"nsc",
"Investment"
],
[
"kvp",
"Investment"
],
[
"shares",
"Investment"
],
[
"equity invest",
"Investment"
],
[
"investment",
"Investment"
],
[
"fixed deposit",
"Loans & Advances"
],
[
"fdr",
"Loans & Advances"
],
[
"security deposit",
"Loans & Advances"
],
[
"deposit",
"Loans & Advances"
],
[
"loans and advances",
"Loans & Advances"
],
[
"loans & advances",
"Loans & Advances"
],
[
"advance to",
"Other Current Assets"
],
[
"advances to",
"Other Current Assets"
],
[
"sundry debtor",
"Trade Receivables"
],
[
"trade receivable",
"Trade Receivables"
],
[
"debtors",
"Trade Receivables"
],
[
"receivable from customer",
"Trade Receivables"
],
[
"cash on hand",
"Cash & Bank"
],
[
"cash in hand",
"Cash & Bank"
],
[
"cash-in-hand",
"Cash & Bank"
],
[
"petty cash",
"Cash & Bank"
],
[
"bank charges",
"Other Expenses"
],
[
"bank ",
"Cash & Bank"
],
[
"cash",
"Cash & Bank"
],
[
"gst receivable",
"Other Current Assets"
],
[
"rcm receivable",
"Other Current Assets"
],
[
"tds receivable",
"Other Current Assets"
],
[
"tcs receivable",
"Other Current Assets"
],
[
"input gst",
"Other Current Assets"
],
[
"prepaid",
"Other Current Assets"
],
[
"advance salary",
"Other Current Assets"
],
[
"gift received",
"Other Current Assets"
],
[
"carriage inward",
"Direct Expenses"
],
[
"freight inward",
"Direct Expenses"
],
[
"inward freight",
"Direct Expenses"
],
[
"carriage on purchase",
"Direct Expenses"
],
[
"power & fuel",
"Direct Expenses"
],
[
"power and fuel",
"Direct Expenses"
],
[
"fuel",
"Direct Expenses"
],
[
"coal",
"Direct Expenses"
],
[
"consumable",
"Direct Expenses"
],
[
"stores consumed",
"Direct Expenses"
],
[
"manufacturing exp",
"Direct Expenses"
],
[
"manufacturing expense",
"Direct Expenses"
],
[
"octroi",
"Direct Expenses"
],
[
"clearing & forwarding",
"Direct Expenses"
],
[
"factory wages",
"Direct Expenses"
],
[
"direct wages",
"Direct Expenses"
],
[
"rent",
"Other Expenses"
],
[
"electricity",
"Other Expenses"
],
[
"power",
"Other Expenses"
],
[
"freight",
"Other Expenses"
],
[
"carting",
"Other Expenses"
],
[
"transport",
"Other Expenses"
],
[
"insurance",
"Other Expenses"
],
[
"telephone",
"Other Expenses"
],
[
"internet",
"Other Expenses"
],
[
"printing",
"Other Expenses"
],
[
"stationary",
"Other Expenses"
],
[
"stationery",
"Other Expenses"
],
[
"travelling",
"Other Expenses"
],
[
"conveyance",
"Other Expenses"
],
[
"petrol",
"Other Expenses"
],
[
"diesel",
"Other Expenses"
],
[
"postage",
"Other Expenses"
],
[
"courier",
"Other Expenses"
],
[
"professional",
"Other Expenses"
],
[
"legal",
"Other Expenses"
],
[
"audit",
"Other Expenses"
],
[
"commission",
"Other Expenses"
],
[
"brokerage",
"Other Expenses"
],
[
"advertis",
"Other Expenses"
],
[
"round off",
"Other Expenses"
],
[
"rounf off",
"Other Expenses"
],
[
"rounding",
"Other Expenses"
],
[
"kasar",
"Other Expenses"
],
[
"discount",
"Other Expenses"
],
[
"donation",
"Other Expenses"
],
[
"membership",
"Other Expenses"
],
[
"subscription",
"Other Expenses"
],
[
"hotel",
"Other Expenses"
],
[
"food",
"Other Expenses"
],
[
"tea",
"Other Expenses"
],
[
"website",
"Other Expenses"
],
[
"security guard",
"Other Expenses"
],
[
"corporation tax",
"Other Expenses"
],
[
"account writing",
"Other Expenses"
],
[
"job work",
"Other Expenses"
],
[
"factory exp",
"Other Expenses"
],
[
"misc exp",
"Other Expenses"
],
[
"general exp",
"Other Expenses"
],
[
"office exp",
"Other Expenses"
],
[
"fees",
"Other Expenses"
],
[
"charges",
"Other Expenses"
],
[
"indirect expense",
"Other Expenses"
],
[
"direct expense",
"Direct Expenses"
],
[
"air freight",
"Direct Expenses"
]
]

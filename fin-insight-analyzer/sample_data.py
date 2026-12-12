from ai_mapper import CODE_META
from database import save_filing_and_facts, upsert_company


def _build_facts(values_by_code: dict) -> list:
    facts = []
    for code, val in values_by_code.items():
        if code in CODE_META:
            facts.append(
                {
                    "statement": CODE_META[code]["statement"],
                    "canonical_code": code,
                    "raw_label": CODE_META[code]["label"],
                    "amount_cr": float(val),
                    "confidence": 1.0,
                }
            )
    return facts


DEMO_COMPANIES = [
    {
        "name": "Apex Precision Engineering Ltd",
        "sector": "Industrial & Precision Manufacturing",
        "cin": "L28999MH2008PLC182401",
        "Consolidated": {
            "FY21": {
                "BS_EQUITY_SHARE_CAP": 40.0, "BS_OTHER_EQUITY": 310.0, "BS_NCI": 8.0, "BS_TOTAL_EQUITY": 358.0,
                "BS_LT_BORROWINGS": 145.0, "BS_LEASE_LIAB": 18.0, "BS_ST_BORROWINGS": 62.0,
                "BS_TRADE_PAYABLES": 95.0, "BS_TOTAL_CURRENT_LIAB": 205.0, "BS_TOTAL_LIAB": 392.0,
                "BS_PPE_CWIP": 340.0, "BS_INTANGIBLES": 28.0, "BS_NON_CURRENT_INV": 22.0,
                "BS_INVENTORIES": 128.0, "BS_TRADE_RECEIVABLES": 142.0, "BS_CASH_BANK": 48.0,
                "BS_TOTAL_CURRENT_ASSETS": 360.0, "BS_TOTAL_ASSETS": 750.0,
                "PL_REVENUE": 680.0, "PL_OTHER_INCOME": 9.5, "PL_COGS": 395.0, "PL_EMPLOYEE_COST": 86.0,
                "PL_OTHER_EXPENSES": 92.0, "PL_DEPRECIATION": 28.0, "PL_FINANCE_COST": 19.5,
                "PL_PBT": 69.0, "PL_TAX": 17.5, "PL_PAT": 51.5,
                "CF_CFO": 74.0, "CF_CAPEX": 42.0, "CF_CFI": -46.0, "CF_CFF": -20.0, "CF_NET_CHANGE": 8.0,
            },
            "FY22": {
                "BS_EQUITY_SHARE_CAP": 40.0, "BS_OTHER_EQUITY": 368.0, "BS_NCI": 9.5, "BS_TOTAL_EQUITY": 417.5,
                "BS_LT_BORROWINGS": 135.0, "BS_LEASE_LIAB": 20.0, "BS_ST_BORROWINGS": 68.0,
                "BS_TRADE_PAYABLES": 112.0, "BS_TOTAL_CURRENT_LIAB": 230.0, "BS_TOTAL_LIAB": 412.5,
                "BS_PPE_CWIP": 378.0, "BS_INTANGIBLES": 26.0, "BS_NON_CURRENT_INV": 25.0,
                "BS_INVENTORIES": 146.0, "BS_TRADE_RECEIVABLES": 165.0, "BS_CASH_BANK": 54.0,
                "BS_TOTAL_CURRENT_ASSETS": 401.0, "BS_TOTAL_ASSETS": 830.0,
                "PL_REVENUE": 795.0, "PL_OTHER_INCOME": 10.2, "PL_COGS": 456.0, "PL_EMPLOYEE_COST": 98.0,
                "PL_OTHER_EXPENSES": 104.0, "PL_DEPRECIATION": 31.0, "PL_FINANCE_COST": 18.2,
                "PL_PBT": 98.0, "PL_TAX": 24.8, "PL_PAT": 73.2,
                "CF_CFO": 92.0, "CF_CAPEX": 58.0, "CF_CFI": -62.0, "CF_CFF": -24.0, "CF_NET_CHANGE": 6.0,
            },
            "FY23": {
                "BS_EQUITY_SHARE_CAP": 40.0, "BS_OTHER_EQUITY": 445.0, "BS_NCI": 11.0, "BS_TOTAL_EQUITY": 496.0,
                "BS_LT_BORROWINGS": 122.0, "BS_LEASE_LIAB": 22.0, "BS_ST_BORROWINGS": 74.0,
                "BS_TRADE_PAYABLES": 126.0, "BS_TOTAL_CURRENT_LIAB": 254.0, "BS_TOTAL_LIAB": 434.0,
                "BS_PPE_CWIP": 415.0, "BS_INTANGIBLES": 25.0, "BS_NON_CURRENT_INV": 30.0,
                "BS_INVENTORIES": 168.0, "BS_TRADE_RECEIVABLES": 192.0, "BS_CASH_BANK": 62.0,
                "BS_TOTAL_CURRENT_ASSETS": 460.0, "BS_TOTAL_ASSETS": 930.0,
                "PL_REVENUE": 920.0, "PL_OTHER_INCOME": 11.8, "PL_COGS": 524.0, "PL_EMPLOYEE_COST": 110.0,
                "PL_OTHER_EXPENSES": 118.0, "PL_DEPRECIATION": 35.0, "PL_FINANCE_COST": 17.8,
                "PL_PBT": 127.0, "PL_TAX": 32.0, "PL_PAT": 95.0,
                "CF_CFO": 116.0, "CF_CAPEX": 72.0, "CF_CFI": -76.0, "CF_CFF": -32.0, "CF_NET_CHANGE": 8.0,
            },
            "FY24": {
                "BS_EQUITY_SHARE_CAP": 40.0, "BS_OTHER_EQUITY": 542.0, "BS_NCI": 13.0, "BS_TOTAL_EQUITY": 595.0,
                "BS_LT_BORROWINGS": 108.0, "BS_LEASE_LIAB": 24.0, "BS_ST_BORROWINGS": 79.0,
                "BS_TRADE_PAYABLES": 140.0, "BS_TOTAL_CURRENT_LIAB": 280.0, "BS_TOTAL_LIAB": 455.0,
                "BS_PPE_CWIP": 455.0, "BS_INTANGIBLES": 24.0, "BS_NON_CURRENT_INV": 36.0,
                "BS_INVENTORIES": 190.0, "BS_TRADE_RECEIVABLES": 235.0, "BS_CASH_BANK": 70.0,
                "BS_TOTAL_CURRENT_ASSETS": 535.0, "BS_TOTAL_ASSETS": 1050.0,
                "PL_REVENUE": 1065.0, "PL_OTHER_INCOME": 13.0, "PL_COGS": 598.0, "PL_EMPLOYEE_COST": 126.0,
                "PL_OTHER_EXPENSES": 136.0, "PL_DEPRECIATION": 39.0, "PL_FINANCE_COST": 17.0,
                "PL_PBT": 162.0, "PL_TAX": 40.8, "PL_PAT": 121.2,
                "CF_CFO": 132.0, "CF_CAPEX": 80.0, "CF_CFI": -84.0, "CF_CFF": -40.0, "CF_NET_CHANGE": 8.0,
            },
            "FY25": {
                "BS_EQUITY_SHARE_CAP": 40.0, "BS_OTHER_EQUITY": 662.0, "BS_NCI": 15.0, "BS_TOTAL_EQUITY": 717.0,
                "BS_LT_BORROWINGS": 94.0, "BS_LEASE_LIAB": 26.0, "BS_ST_BORROWINGS": 88.0,
                "BS_TRADE_PAYABLES": 154.0, "BS_TOTAL_CURRENT_LIAB": 310.0, "BS_TOTAL_LIAB": 473.0,
                "BS_PPE_CWIP": 502.0, "BS_INTANGIBLES": 22.0, "BS_NON_CURRENT_INV": 42.0,
                "BS_INVENTORIES": 212.0, "BS_TRADE_RECEIVABLES": 295.0, "BS_CASH_BANK": 78.0,
                "BS_TOTAL_CURRENT_ASSETS": 624.0, "BS_TOTAL_ASSETS": 1190.0,
                "PL_REVENUE": 1210.0, "PL_OTHER_INCOME": 14.5, "PL_COGS": 684.0, "PL_EMPLOYEE_COST": 142.0,
                "PL_OTHER_EXPENSES": 152.0, "PL_DEPRECIATION": 43.0, "PL_FINANCE_COST": 16.5,
                "PL_PBT": 187.0, "PL_TAX": 47.0, "PL_PAT": 140.0,
                "CF_CFO": 128.0, "CF_CAPEX": 86.0, "CF_CFI": -90.0, "CF_CFF": -30.0, "CF_NET_CHANGE": 8.0,
            },
        },
        "Standalone": {
            "FY24": {
                "BS_EQUITY_SHARE_CAP": 40.0, "BS_OTHER_EQUITY": 495.0, "BS_NCI": 0.0, "BS_TOTAL_EQUITY": 535.0,
                "BS_LT_BORROWINGS": 92.0, "BS_LEASE_LIAB": 18.0, "BS_ST_BORROWINGS": 66.0,
                "BS_TRADE_PAYABLES": 122.0, "BS_TOTAL_CURRENT_LIAB": 244.0, "BS_TOTAL_LIAB": 395.0,
                "BS_PPE_CWIP": 395.0, "BS_INTANGIBLES": 16.0, "BS_NON_CURRENT_INV": 68.0,
                "BS_INVENTORIES": 162.0, "BS_TRADE_RECEIVABLES": 198.0, "BS_CASH_BANK": 58.0,
                "BS_TOTAL_CURRENT_ASSETS": 451.0, "BS_TOTAL_ASSETS": 930.0,
                "PL_REVENUE": 940.0, "PL_OTHER_INCOME": 15.0, "PL_COGS": 528.0, "PL_EMPLOYEE_COST": 108.0,
                "PL_OTHER_EXPENSES": 118.0, "PL_DEPRECIATION": 34.0, "PL_FINANCE_COST": 14.5,
                "PL_PBT": 152.5, "PL_TAX": 38.4, "PL_PAT": 114.1,
                "CF_CFO": 124.0, "CF_CAPEX": 68.0, "CF_CFI": -72.0, "CF_CFF": -44.0, "CF_NET_CHANGE": 8.0,
            },
            "FY25": {
                "BS_EQUITY_SHARE_CAP": 40.0, "BS_OTHER_EQUITY": 605.0, "BS_NCI": 0.0, "BS_TOTAL_EQUITY": 645.0,
                "BS_LT_BORROWINGS": 80.0, "BS_LEASE_LIAB": 20.0, "BS_ST_BORROWINGS": 72.0,
                "BS_TRADE_PAYABLES": 135.0, "BS_TOTAL_CURRENT_LIAB": 268.0, "BS_TOTAL_LIAB": 405.0,
                "BS_PPE_CWIP": 438.0, "BS_INTANGIBLES": 15.0, "BS_NON_CURRENT_INV": 72.0,
                "BS_INVENTORIES": 182.0, "BS_TRADE_RECEIVABLES": 242.0, "BS_CASH_BANK": 64.0,
                "BS_TOTAL_CURRENT_ASSETS": 525.0, "BS_TOTAL_ASSETS": 1050.0,
                "PL_REVENUE": 1075.0, "PL_OTHER_INCOME": 16.5, "PL_COGS": 606.0, "PL_EMPLOYEE_COST": 122.0,
                "PL_OTHER_EXPENSES": 132.0, "PL_DEPRECIATION": 37.5, "PL_FINANCE_COST": 14.0,
                "PL_PBT": 180.0, "PL_TAX": 45.2, "PL_PAT": 134.8,
                "CF_CFO": 136.0, "CF_CAPEX": 75.0, "CF_CFI": -80.0, "CF_CFF": -50.0, "CF_NET_CHANGE": 6.0,
            },
        },
    },
    {
        "name": "Bharat Motion Systems Ltd",
        "sector": "Industrial & Precision Manufacturing",
        "cin": "L29100DL2004PLC129812",
        "Consolidated": {
            "FY21": {
                "BS_EQUITY_SHARE_CAP": 55.0, "BS_OTHER_EQUITY": 480.0, "BS_NCI": 5.0, "BS_TOTAL_EQUITY": 540.0,
                "BS_LT_BORROWINGS": 95.0, "BS_LEASE_LIAB": 12.0, "BS_ST_BORROWINGS": 40.0,
                "BS_TRADE_PAYABLES": 128.0, "BS_TOTAL_CURRENT_LIAB": 218.0, "BS_TOTAL_LIAB": 350.0,
                "BS_PPE_CWIP": 390.0, "BS_INTANGIBLES": 35.0, "BS_NON_CURRENT_INV": 45.0,
                "BS_INVENTORIES": 132.0, "BS_TRADE_RECEIVABLES": 148.0, "BS_CASH_BANK": 105.0,
                "BS_TOTAL_CURRENT_ASSETS": 420.0, "BS_TOTAL_ASSETS": 890.0,
                "PL_REVENUE": 960.0, "PL_OTHER_INCOME": 16.0, "PL_COGS": 528.0, "PL_EMPLOYEE_COST": 115.0,
                "PL_OTHER_EXPENSES": 112.0, "PL_DEPRECIATION": 34.0, "PL_FINANCE_COST": 12.0,
                "PL_PBT": 175.0, "PL_TAX": 44.0, "PL_PAT": 131.0,
                "CF_CFO": 162.0, "CF_CAPEX": 56.0, "CF_CFI": -64.0, "CF_CFF": -55.0, "CF_NET_CHANGE": 43.0,
            },
            "FY22": {
                "BS_EQUITY_SHARE_CAP": 55.0, "BS_OTHER_EQUITY": 595.0, "BS_NCI": 6.0, "BS_TOTAL_EQUITY": 656.0,
                "BS_LT_BORROWINGS": 82.0, "BS_LEASE_LIAB": 14.0, "BS_ST_BORROWINGS": 36.0,
                "BS_TRADE_PAYABLES": 142.0, "BS_TOTAL_CURRENT_LIAB": 236.0, "BS_TOTAL_LIAB": 354.0,
                "BS_PPE_CWIP": 422.0, "BS_INTANGIBLES": 34.0, "BS_NON_CURRENT_INV": 55.0,
                "BS_INVENTORIES": 146.0, "BS_TRADE_RECEIVABLES": 162.0, "BS_CASH_BANK": 145.0,
                "BS_TOTAL_CURRENT_ASSETS": 499.0, "BS_TOTAL_ASSETS": 1010.0,
                "PL_REVENUE": 1110.0, "PL_OTHER_INCOME": 19.0, "PL_COGS": 605.0, "PL_EMPLOYEE_COST": 128.0,
                "PL_OTHER_EXPENSES": 126.0, "PL_DEPRECIATION": 38.0, "PL_FINANCE_COST": 10.5,
                "PL_PBT": 221.5, "PL_TAX": 55.8, "PL_PAT": 165.7,
                "CF_CFO": 195.0, "CF_CAPEX": 68.0, "CF_CFI": -82.0, "CF_CFF": -73.0, "CF_NET_CHANGE": 40.0,
            },
            "FY23": {
                "BS_EQUITY_SHARE_CAP": 55.0, "BS_OTHER_EQUITY": 738.0, "BS_NCI": 7.0, "BS_TOTAL_EQUITY": 800.0,
                "BS_LT_BORROWINGS": 68.0, "BS_LEASE_LIAB": 15.0, "BS_ST_BORROWINGS": 32.0,
                "BS_TRADE_PAYABLES": 158.0, "BS_TOTAL_CURRENT_LIAB": 258.0, "BS_TOTAL_LIAB": 360.0,
                "BS_PPE_CWIP": 465.0, "BS_INTANGIBLES": 33.0, "BS_NON_CURRENT_INV": 72.0,
                "BS_INVENTORIES": 162.0, "BS_TRADE_RECEIVABLES": 184.0, "BS_CASH_BANK": 190.0,
                "BS_TOTAL_CURRENT_ASSETS": 590.0, "BS_TOTAL_ASSETS": 1160.0,
                "PL_REVENUE": 1285.0, "PL_OTHER_INCOME": 24.0, "PL_COGS": 698.0, "PL_EMPLOYEE_COST": 145.0,
                "PL_OTHER_EXPENSES": 144.0, "PL_DEPRECIATION": 42.0, "PL_FINANCE_COST": 9.5,
                "PL_PBT": 270.5, "PL_TAX": 68.0, "PL_PAT": 202.5,
                "CF_CFO": 236.0, "CF_CAPEX": 84.0, "CF_CFI": -105.0, "CF_CFF": -86.0, "CF_NET_CHANGE": 45.0,
            },
            "FY24": {
                "BS_EQUITY_SHARE_CAP": 55.0, "BS_OTHER_EQUITY": 902.0, "BS_NCI": 8.0, "BS_TOTAL_EQUITY": 965.0,
                "BS_LT_BORROWINGS": 55.0, "BS_LEASE_LIAB": 16.0, "BS_ST_BORROWINGS": 28.0,
                "BS_TRADE_PAYABLES": 176.0, "BS_TOTAL_CURRENT_LIAB": 282.0, "BS_TOTAL_LIAB": 375.0,
                "BS_PPE_CWIP": 518.0, "BS_INTANGIBLES": 32.0, "BS_NON_CURRENT_INV": 90.0,
                "BS_INVENTORIES": 180.0, "BS_TRADE_RECEIVABLES": 202.0, "BS_CASH_BANK": 250.0,
                "BS_TOTAL_CURRENT_ASSETS": 700.0, "BS_TOTAL_ASSETS": 1340.0,
                "PL_REVENUE": 1460.0, "PL_OTHER_INCOME": 30.0, "PL_COGS": 788.0, "PL_EMPLOYEE_COST": 162.0,
                "PL_OTHER_EXPENSES": 160.0, "PL_DEPRECIATION": 47.0, "PL_FINANCE_COST": 8.5,
                "PL_PBT": 324.5, "PL_TAX": 81.5, "PL_PAT": 243.0,
                "CF_CFO": 278.0, "CF_CAPEX": 96.0, "CF_CFI": -120.0, "CF_CFF": -98.0, "CF_NET_CHANGE": 60.0,
            },
            "FY25": {
                "BS_EQUITY_SHARE_CAP": 55.0, "BS_OTHER_EQUITY": 1095.0, "BS_NCI": 10.0, "BS_TOTAL_EQUITY": 1160.0,
                "BS_LT_BORROWINGS": 45.0, "BS_LEASE_LIAB": 17.0, "BS_ST_BORROWINGS": 25.0,
                "BS_TRADE_PAYABLES": 194.0, "BS_TOTAL_CURRENT_LIAB": 308.0, "BS_TOTAL_LIAB": 390.0,
                "BS_PPE_CWIP": 575.0, "BS_INTANGIBLES": 30.0, "BS_NON_CURRENT_INV": 110.0,
                "BS_INVENTORIES": 196.0, "BS_TRADE_RECEIVABLES": 220.0, "BS_CASH_BANK": 345.0,
                "BS_TOTAL_CURRENT_ASSETS": 835.0, "BS_TOTAL_ASSETS": 1550.0,
                "PL_REVENUE": 1645.0, "PL_OTHER_INCOME": 36.0, "PL_COGS": 884.0, "PL_EMPLOYEE_COST": 180.0,
                "PL_OTHER_EXPENSES": 178.0, "PL_DEPRECIATION": 52.0, "PL_FINANCE_COST": 7.5,
                "PL_PBT": 379.5, "PL_TAX": 95.5, "PL_PAT": 284.0,
                "CF_CFO": 322.0, "CF_CAPEX": 108.0, "CF_CFI": -128.0, "CF_CFF": -99.0, "CF_NET_CHANGE": 95.0,
            },
        },
    },
    {
        "name": "Zenith Industrial Components Ltd",
        "sector": "Industrial & Precision Manufacturing",
        "cin": "L28112GJ2010PLC061190",
        "Consolidated": {
            "FY21": {
                "BS_EQUITY_SHARE_CAP": 30.0, "BS_OTHER_EQUITY": 165.0, "BS_NCI": 0.0, "BS_TOTAL_EQUITY": 195.0,
                "BS_LT_BORROWINGS": 165.0, "BS_LEASE_LIAB": 10.0, "BS_ST_BORROWINGS": 88.0,
                "BS_TRADE_PAYABLES": 76.0, "BS_TOTAL_CURRENT_LIAB": 195.0, "BS_TOTAL_LIAB": 385.0,
                "BS_PPE_CWIP": 285.0, "BS_INTANGIBLES": 12.0, "BS_NON_CURRENT_INV": 8.0,
                "BS_INVENTORIES": 115.0, "BS_TRADE_RECEIVABLES": 122.0, "BS_CASH_BANK": 18.0,
                "BS_TOTAL_CURRENT_ASSETS": 275.0, "BS_TOTAL_ASSETS": 580.0,
                "PL_REVENUE": 510.0, "PL_OTHER_INCOME": 4.0, "PL_COGS": 318.0, "PL_EMPLOYEE_COST": 64.0,
                "PL_OTHER_EXPENSES": 66.0, "PL_DEPRECIATION": 22.0, "PL_FINANCE_COST": 24.0,
                "PL_PBT": 20.0, "PL_TAX": 5.2, "PL_PAT": 14.8,
                "CF_CFO": 36.0, "CF_CAPEX": 34.0, "CF_CFI": -36.0, "CF_CFF": 2.0, "CF_NET_CHANGE": 2.0,
            },
            "FY22": {
                "BS_EQUITY_SHARE_CAP": 30.0, "BS_OTHER_EQUITY": 186.0, "BS_NCI": 0.0, "BS_TOTAL_EQUITY": 216.0,
                "BS_LT_BORROWINGS": 172.0, "BS_LEASE_LIAB": 11.0, "BS_ST_BORROWINGS": 96.0,
                "BS_TRADE_PAYABLES": 84.0, "BS_TOTAL_CURRENT_LIAB": 215.0, "BS_TOTAL_LIAB": 414.0,
                "BS_PPE_CWIP": 305.0, "BS_INTANGIBLES": 11.0, "BS_NON_CURRENT_INV": 8.0,
                "BS_INVENTORIES": 128.0, "BS_TRADE_RECEIVABLES": 138.0, "BS_CASH_BANK": 20.0,
                "BS_TOTAL_CURRENT_ASSETS": 306.0, "BS_TOTAL_ASSETS": 630.0,
                "PL_REVENUE": 575.0, "PL_OTHER_INCOME": 4.2, "PL_COGS": 356.0, "PL_EMPLOYEE_COST": 70.0,
                "PL_OTHER_EXPENSES": 74.0, "PL_DEPRECIATION": 24.0, "PL_FINANCE_COST": 25.2,
                "PL_PBT": 30.0, "PL_TAX": 7.6, "PL_PAT": 22.4,
                "CF_CFO": 42.0, "CF_CAPEX": 44.0, "CF_CFI": -46.0, "CF_CFF": 6.0, "CF_NET_CHANGE": 2.0,
            },
            "FY23": {
                "BS_EQUITY_SHARE_CAP": 30.0, "BS_OTHER_EQUITY": 212.0, "BS_NCI": 0.0, "BS_TOTAL_EQUITY": 242.0,
                "BS_LT_BORROWINGS": 182.0, "BS_LEASE_LIAB": 12.0, "BS_ST_BORROWINGS": 110.0,
                "BS_TRADE_PAYABLES": 92.0, "BS_TOTAL_CURRENT_LIAB": 242.0, "BS_TOTAL_LIAB": 448.0,
                "BS_PPE_CWIP": 330.0, "BS_INTANGIBLES": 11.0, "BS_NON_CURRENT_INV": 9.0,
                "BS_INVENTORIES": 144.0, "BS_TRADE_RECEIVABLES": 156.0, "BS_CASH_BANK": 18.0,
                "BS_TOTAL_CURRENT_ASSETS": 340.0, "BS_TOTAL_ASSETS": 690.0,
                "PL_REVENUE": 640.0, "PL_OTHER_INCOME": 4.5, "PL_COGS": 398.0, "PL_EMPLOYEE_COST": 78.0,
                "PL_OTHER_EXPENSES": 82.0, "PL_DEPRECIATION": 26.5, "PL_FINANCE_COST": 27.0,
                "PL_PBT": 33.0, "PL_TAX": 8.4, "PL_PAT": 24.6,
                "CF_CFO": 44.0, "CF_CAPEX": 52.0, "CF_CFI": -54.0, "CF_CFF": 8.0, "CF_NET_CHANGE": -2.0,
            },
            "FY24": {
                "BS_EQUITY_SHARE_CAP": 30.0, "BS_OTHER_EQUITY": 236.0, "BS_NCI": 0.0, "BS_TOTAL_EQUITY": 266.0,
                "BS_LT_BORROWINGS": 195.0, "BS_LEASE_LIAB": 13.0, "BS_ST_BORROWINGS": 126.0,
                "BS_TRADE_PAYABLES": 98.0, "BS_TOTAL_CURRENT_LIAB": 270.0, "BS_TOTAL_LIAB": 494.0,
                "BS_PPE_CWIP": 358.0, "BS_INTANGIBLES": 10.0, "BS_NON_CURRENT_INV": 9.0,
                "BS_INVENTORIES": 162.0, "BS_TRADE_RECEIVABLES": 178.0, "BS_CASH_BANK": 16.0,
                "BS_TOTAL_CURRENT_ASSETS": 383.0, "BS_TOTAL_ASSETS": 760.0,
                "PL_REVENUE": 695.0, "PL_OTHER_INCOME": 4.5, "PL_COGS": 438.0, "PL_EMPLOYEE_COST": 85.0,
                "PL_OTHER_EXPENSES": 90.0, "PL_DEPRECIATION": 28.5, "PL_FINANCE_COST": 30.0,
                "PL_PBT": 28.0, "PL_TAX": 7.1, "PL_PAT": 20.9,
                "CF_CFO": 34.0, "CF_CAPEX": 54.0, "CF_CFI": -56.0, "CF_CFF": 20.0, "CF_NET_CHANGE": -2.0,
            },
            "FY25": {
                "BS_EQUITY_SHARE_CAP": 30.0, "BS_OTHER_EQUITY": 255.0, "BS_NCI": 0.0, "BS_TOTAL_EQUITY": 285.0,
                "BS_LT_BORROWINGS": 205.0, "BS_LEASE_LIAB": 14.0, "BS_ST_BORROWINGS": 145.0,
                "BS_TRADE_PAYABLES": 106.0, "BS_TOTAL_CURRENT_LIAB": 305.0, "BS_TOTAL_LIAB": 535.0,
                "BS_PPE_CWIP": 382.0, "BS_INTANGIBLES": 10.0, "BS_NON_CURRENT_INV": 10.0,
                "BS_INVENTORIES": 178.0, "BS_TRADE_RECEIVABLES": 196.0, "BS_CASH_BANK": 15.0,
                "BS_TOTAL_CURRENT_ASSETS": 418.0, "BS_TOTAL_ASSETS": 820.0,
                "PL_REVENUE": 745.0, "PL_OTHER_INCOME": 4.8, "PL_COGS": 476.0, "PL_EMPLOYEE_COST": 92.0,
                "PL_OTHER_EXPENSES": 96.0, "PL_DEPRECIATION": 31.0, "PL_FINANCE_COST": 33.8,
                "PL_PBT": 21.0, "PL_TAX": 5.3, "PL_PAT": 15.7,
                "CF_CFO": 26.0, "CF_CAPEX": 52.0, "CF_CFI": -54.0, "CF_CFF": 27.0, "CF_NET_CHANGE": -1.0,
            },
        },
    },
]


def load_demo_companies() -> int:
    count = 0
    for comp in DEMO_COMPANIES:
        cid = upsert_company(comp["name"], comp["sector"], comp["cin"])
        for basis in ["Consolidated", "Standalone"]:
            if basis not in comp:
                continue
            for fy, values in comp[basis].items():
                save_filing_and_facts(
                    company_id=cid,
                    fiscal_year=fy,
                    basis=basis,
                    facts=_build_facts(values),
                    source_file=f"Demo_Annual_Report_{fy}.pdf",
                    original_unit="INR Crores",
                )
        count += 1
    return count

"""Generate completely fictional ERP-like Excel input fixtures for FinSight AI.
This program uses OpenPyXL because it is part of the application/test stack.
It never reads or copies actual company files. Running does not import data into FinSight.
"""

from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
import argparse, datetime as dt


def generate(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    groups = [
        "Sales",
        "Direct Costs",
        "Other Income",
        "Impairments",
        "Employee Costs",
        "Other Operating Expenses",
        "Depreciation",
        "Finance Cost",
        "Income Tax",
        "Departmental Costs Allocated",
        "Corporate Costs Allocated",
    ]
    codes = ["MGP%03d" % i for i in range(1, 12)]
    subs = ["SG%03d" % i for i in range(1, 12)]
    ac = ["GL%03d" % i for i in range(1, 12)] + ["GL099"]
    divs = ["DIV901", "DIV902", "DIV903"]
    emps = ["EMP901", "EMP902", "EMP903"]
    date = "2026-12-20"
    prior = "2026-11-30"

    def make(name, sheets):
        w = Workbook()
        w.remove(w.active)
        for sheet, rows in sheets:
            ws = w.create_sheet(sheet)
            for row in rows:
                ws.append(row)
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for cell in ws[1]:
                cell.font = Font(name="Arial", bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="17324D")
                cell.alignment = Alignment(wrap_text=True, vertical="center")
            ws.row_dimensions[1].height = 30
            for k, col in enumerate(ws.columns, 1):
                width = min(30, max(13, max(len(str(c.value or "")) for c in col) + 2))
                ws.column_dimensions[get_column_letter(k)].width = width
            for row in ws.iter_rows(min_row=2):
                for cell in row:
                    cell.font = Font(name="Arial", size=10)
                    if isinstance(cell.value, (int, float)):
                        cell.number_format = "#,##0.00;(#,##0.00);0.00"
        file = out / name
        w.save(file)
        return file

    sheets = [
        (
            "GL Main Group",
            [["Main Group Code", "Main Group Name", "Display Order"]]
            + [[c, g, i] for i, (c, g) in enumerate(zip(codes, groups), 1)],
        ),
        (
            "GL Sub Group",
            [["Sub Group Code", "Sub Group Name", "Main Group Code", "Main Group Name", "Display Order"]]
            + [[s, g, c, g, i] for i, (s, g, c) in enumerate(zip(subs, groups, codes), 1)],
        ),
        (
            "P&L Accounts",
            [["Account Code", "Account Name", "Sub Group Code", "Main Group Code", "Account Type", "Account Status"]]
            + [
                [a, g, s, c, "Income" if i in (0, 2) else "Expense", "Active"]
                for i, (a, g, s, c) in enumerate(zip(ac, groups, subs, codes))
            ]
            + [["GL099", "Dormant expense", subs[5], codes[5], "Expense", "Active"]],
        ),
        (
            "Business Unit",
            [
                ["BU Code", "BU Name", "BU Type", "BU Status"],
                ["BU901", "Industrial", "Trading", "Active"],
                ["BU902", "Services", "Trading", "Active"],
            ],
        ),
        (
            "Division",
            [
                ["Division Code", "Division Name", "BU Code", "BU Name", "Division Status"],
                ["DIV901", "Piping", "BU901", "Industrial", "Active"],
                ["DIV902", "Instrumentation", "BU901", "Industrial", "Active"],
                ["DIV903", "Technical Services", "BU902", "Services", "Active"],
            ],
        ),
        (
            "Employee",
            [
                [
                    "Employee Code",
                    "Employee Name",
                    "Employee Short Name",
                    "Division Code",
                    "Employee Status",
                    "Assigned Employee Code",
                ],
                ["EMP901", "Demo Employee A", "Exec A", "DIV901", "Active", "EMP901"],
                ["EMP902", "Demo Employee B", "Exec B", "DIV902", "Active", "EMP902"],
                ["EMP903", "Demo Employee C", "Exec C", "DIV903", "Active", "EMP903"],
            ],
        ),
        (
            "Customer",
            [
                ["Customer Code", "Customer Name", "Customer Grade", "Credit Limit", "Credit Days", "Status"],
                ["CUS901", "Fictional Energy A", "A", 200000, 60, "Active"],
                ["CUS902", "Fictional Projects B", "B", 100000, 30, "Active"],
                ["CUS903", "Fictional Client C", "D", 0, 0, "Active"],
                ["CUS904", "Fictional Client D", "U", 0, 0, "Active"],
            ],
        ),
        (
            "Supplier",
            [
                ["Supplier Code", "Supplier Name", "Payment Sensitivity", "Credit Days", "Status"],
                ["SUP901", "Fictional Supply A", "Strict", 30, "Active"],
                ["SUP902", "Fictional Supply B", "Normal", 60, "Active"],
            ],
        ),
        (
            "Company",
            [
                ["Company Code", "Company Name", "Base Currency", "FY Start Month", "Company Status"],
                ["DEMO", "Fictional Industrial Trading LLC", "QAR", 1, "Active"],
            ],
        ),
        ("Role", [["Role Code", "Role Name", "Description"], ["ROLE901", "Division Manager", "Fictional example"]]),
        (
            "Exchange Rate",
            [
                ["Currency Code", "Currency ISO Code", "Currency Name", "Currency", "Exchange Rate", "Effective Date"],
                ["CUR901", "QAR", "Qatari Riyal", "QAR", 1, "2026-01-01"],
            ],
        ),
    ]
    make("01_Master.xlsx", sheets)
    base = [100000, -70000, 200, -100, -8500, -4000, -300, -500, 0, -1000, -1000, 0]
    budget = [
        ["Division Code", "Account Code", "Yearly Budget"]
        + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        + ["Company Code", "Financial Year", "Version"]
    ]
    # 3 division amounts: 100%, 70%, 40% of base monthly.
    for dv, f in zip(divs, [100, 70, 40]):
        for a, v in zip(ac, base):
            monthly = v * f // 100
            budget.append([dv, a, monthly * 12] + [monthly] * 12 + ["DEMO", "2026", "APPROVED"])
    make("02_Budget_2026.xlsx", [("Budget", budget)])
    for n, snap, mults in [(3, prior, [10, 10, 10]), (4, date, [11, 11, 11])]:
        rows = [["Account Code", "Account Name", "As on Date", "Company Code"] + divs]
        for i, (a, v) in enumerate(zip(ac, base)):
            # cumulative actual through each date. Sales under plan; direct costs lower; extra costs.
            vals = []
            for f, k in zip([100, 70, 40], mults):
                val = v * f // 100 * k
                if i == 4:
                    val -= 500 * f // 100
                vals.append(val)
            rows.append([a, groups[i] if i < 11 else "Dormant expense", snap, "DEMO"] + vals)
        make(f"0{n}_Actuals_{snap}.xlsx", [("Actuals", rows)])
    # Transaction-specific division differs from employee's home division on first line.
    ar = [
        [
            "Document No.",
            "Date",
            "Customer Code",
            "Curr",
            "Invoice Amt (QAR)",
            "Outstanding (QAR)",
            "Due Date",
            "Employee Code",
            "Division Code",
            "MDR Type",
            "LC No.",
            "Company Code",
            "Reporting Date",
        ],
        [
            "INV-DEMO-01",
            "2026-07-15",
            "CUS901",
            "QAR",
            50000,
            42000,
            "2026-09-13",
            "EMP902",
            "DIV901",
            "",
            "LC-DEMO",
            "DEMO",
            date,
        ],
        [
            "INV-DEMO-02",
            "2026-11-22",
            "CUS902",
            "QAR",
            30000,
            24000,
            "2026-12-22",
            "EMP902",
            "DIV902",
            "",
            "",
            "DEMO",
            date,
        ],
        [
            "INV-DEMO-03",
            "2026-10-01",
            "CUS903",
            "QAR",
            12000,
            12000,
            "2026-10-31",
            "EMP903",
            "DIV903",
            "Material discrepancy",
            "",
            "DEMO",
            date,
        ],
        [
            "CN-DEMO-04",
            "2026-12-01",
            "CUS902",
            "QAR",
            -3000,
            -3000,
            "2026-12-01",
            "EMP902",
            "DIV902",
            "",
            "",
            "DEMO",
            date,
        ],
        ["INV-DEMO-05", "2026-12-02", "CUS904", "QAR", 5000, 5000, "", "EMP901", "DIV901", "", "", "DEMO", date],
    ]
    make("05_Receivables_2026-12-20.xlsx", [("AR", ar)])
    ap = [
        [
            "Document No.",
            "Date",
            "Supplier Code",
            "Curr",
            "Invoice Amt (QAR)",
            "Outstanding (QAR)",
            "Due Date",
            "Delay",
            "Ex. Rate",
            "Delay",
            "Agreed Payment Terms",
            "Employee Code",
            "Division Code",
            "Cmpany Code",
            "Reporting Date",
        ],
        [
            "INV-AP-01",
            "2026-08-01",
            "SUP901",
            "QAR",
            -30000,
            -27000,
            "2026-09-01",
            110,
            1,
            140,
            "30 days",
            "EMP901",
            "DIV901",
            "DEMO",
            date,
        ],
        [
            "GIT-DEMO-02",
            "2026-11-12",
            "SUP902",
            "QAR",
            -10000,
            -10000,
            "2027-01-10",
            -21,
            1,
            38,
            "60 days",
            "EMP902",
            "DIV902",
            "DEMO",
            date,
        ],
        [
            "PMT-DEMO-03",
            "2026-12-15",
            "SUP901",
            "QAR",
            2500,
            2500,
            "2026-12-15",
            5,
            1,
            5,
            "30 days",
            "EMP903",
            "DIV903",
            "DEMO",
            date,
        ],
    ]
    make("06_Payables_2026-12-20.xlsx", [("AP", ap)])
    inv = [
        [
            "Item Code",
            "Item Name",
            "Division Code",
            "Unit",
            "Quantity",
            "Stock Value",
            "Prod. Type",
            "Brand",
            "0-30 qty",
            "0-30 value",
            "31-90 qty",
            "31-90 value",
            ">90 qty",
            ">90 value",
            "Company Code",
            "Reporting Date",
        ],
        [
            "ITEM901",
            "Fictional pipe",
            "DIV901",
            "EA",
            10,
            40000,
            "Goods",
            "DemoBrand",
            2,
            8000,
            3,
            12000,
            5,
            20000,
            "DEMO",
            date,
        ],
        [
            "ITEM902",
            "Fictional valve",
            "DIV902",
            "EA",
            5,
            20000,
            "Goods",
            "DemoBrand",
            2,
            8000,
            1,
            4000,
            2,
            8000,
            "DEMO",
            date,
        ],
        ["ITEM903", "Devalued item", "DIV903", "EA", 4, 0, "Goods", "DemoBrand", 0, 0, 0, 0, 4, 0, "DEMO", date],
        ["ITEM904", "Non-goods cost", "DIV903", "LOT", 1, 3000, "Non-Goods", "", 1, 3000, 0, 0, 0, 0, "DEMO", date],
    ]
    make("07_Inventory_2026-12-20.xlsx", [("Stock", inv)])
    # Same-date prior-year actuals at 90% of the 2026 cumulative base, so growth indicators can be demonstrated.
    rows = [["Account Code", "Account Name", "As on Date", "Company Code"] + divs]
    for i, (a, v) in enumerate(zip(ac, base)):
        rows.append(
            [a, groups[i] if i < 11 else "Dormant expense", "2025-12-20", "DEMO"]
            + [v * f // 100 * 11 * 9 // 10 for f in [100, 70, 40]]
        )
    make("08_Prior_Year_Actuals_2025-12-20.xlsx", [("Actuals", rows)])
    # Deliberately faulty file to demonstrate that validation refuses it. It must never publish.
    bad = [
        ["Account Code", "Account Name", "As on Date", "Company Code"] + divs + ["Total"],
        ["GL001", "Sales", "2026-12-20", "DEMO", 1100000, 770000, 440000, 2310000],
        ["GL002", "Direct Costs", "2026-12-20", "DEMO", "=-770000*1", -539000, -308000, -1617000],
        ["GL777", "Account not in master", "2026-12-20", "DEMO", -100, -70, -40, -210],
        ["GL005", "Employee Costs", "2026-12-20", "DEMO", "12,5O0", -65800, -37600, -197400],
    ]
    make("09_Faulty_Actuals_DO_NOT_PUBLISH.xlsx", [("Actuals", bad)])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", nargs="?", default="Synthetic_Examples")
    args = p.parse_args()
    generate(args.folder)

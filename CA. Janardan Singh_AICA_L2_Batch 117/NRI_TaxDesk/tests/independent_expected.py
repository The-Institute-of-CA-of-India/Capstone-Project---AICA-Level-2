"""Hand-worked expected results for the demonstration cases.

This module deliberately does NOT import NRI_TaxDesk.  Every figure below was worked
manually from the demonstration inputs and the rates stated in the workings.  Run it to
create Expected_Tax_Computations.xlsx (workings for review) in the reports folder.
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

COLUMNS = ["Client", "FY", "Regime", "Status", "Salaries", "House property",
           "Business", "Capital gains", "Other sources", "Gross Total Income", "Deductions",
           "Total Income", "Tax before credits", "TDS", "Foreign tax credit",
           "Interest 234B+C", "Net payable (+) / refund (-)"]

EXPECTED = [
    ["DEMO-001", "2024-25", "NEW", "NR", 1425000, 0, 0, 0, 200000, 1625000, 0, 1625000,
     184600, 187400, 0, 0, -2800],
    ["DEMO-001", "2025-26", "NEW", "NR", 1725000, 0, 0, 0, 250000, 1975000, 0, 1975000,
     202800, 238000, 0, 0, -35200],
    ["DEMO-002", "2025-26", "OLD", "NR", 0, 512000, 0, 0, 18000, 530000, 160000, 370000,
     6240, 374400, 0, 0, -368160],
    ["DEMO-002", "2026-27", "NEW", "NR", 0, 854000, 0, 0, 0, 854000, 0, 854000,
     26416, 393120, 0, 0, -366700],
    ["DEMO-003", "2025-26", "NEW", "NR", 0, 0, 0, 4047000, 100000, 4147000, 0, 4147000,
     521482, 1410200, 0, 0, -888720],
    ["DEMO-004", "2025-26", "NEW", "ROR", 1425000, 0, 0, 0, 320000, 1745000, 0, 1745000,
     154960, 110000, "26640.69", 1653, 19970],
    ["DEMO-005", "2025-26", "NEW", "NR", 0, 406000, 1300000, 0, 900000, 2606000, 0, 2606000,
     310848, 416000, 0, 0, -105150],
]

# (case, step, arithmetic expression, expected result)
WORKINGS = [
    ("DEMO-001 2024-25", "Salary less standard deduction", "1500000-75000", "1425000"),
    ("DEMO-001 2024-25", "Slab tax: 3-7L 5%, 7-10L 10%, 10-12L 15%, 12-15L 20%, above 30%",
     "400000*0.05+300000*0.10+200000*0.15+300000*0.20+(1625000-1500000)*0.30", "177500"),
    ("DEMO-001 2024-25", "Add cess 4%", "177500*1.04", "184600"),
    ("DEMO-001 2024-25", "Refund", "184600-(125000+62400)", "-2800"),
    ("DEMO-001 2025-26", "Salary less standard deduction", "1800000-75000", "1725000"),
    ("DEMO-001 2025-26", "Total income (NRE interest exempt)", "1725000+250000", "1975000"),
    ("DEMO-001 2025-26", "Slab tax on 19,75,000 (no rebate for non-resident)",
     "400000*0.05+400000*0.10+400000*0.15+(1975000-1600000)*0.20", "195000"),
    ("DEMO-001 2025-26", "Add cess 4%; UAE treaty not applied (no TRC)", "195000*1.04", "202800"),
    ("DEMO-001 2025-26", "Refund", "202800-(160000+78000)", "-35200"),
    ("DEMO-002 2025-26", "Net annual value", "1200000-40000", "1160000"),
    ("DEMO-002 2025-26", "Less 30% and loan interest", "1160000-1160000*0.30-300000", "512000"),
    ("DEMO-002 2025-26", "Deductions: 80C 1,50,000 + 80TTA capped 10,000", "150000+10000",
     "160000"),
    ("DEMO-002 2025-26", "Old regime tax with cess", "(370000-250000)*0.05*1.04", "6240"),
    ("DEMO-002 2025-26", "Refund", "6240-374400", "-368160"),
    ("DEMO-002 2026-27", "Property income", "(1260000-40000)*0.70", "854000"),
    ("DEMO-002 2026-27", "New regime tax with cess",
     "(400000*0.05+(854000-800000)*0.10)*1.04", "26416"),
    ("DEMO-002 2026-27", "Refund before rounding to Rs 10 (-> -3,66,700)", "26416-393120",
     "-366704"),
    ("DEMO-003 2025-26", "STCG on listed shares", "650000-500000-1000", "149000"),
    ("DEMO-003 2025-26", "LTCG on listed shares", "900000-400000-2000", "498000"),
    ("DEMO-003 2025-26", "Property gain (stamp value within 110%)",
     "10000000-4000000-500000-100000", "5400000"),
    ("DEMO-003 2025-26", "Less 54EC bonds", "5400000-2000000", "3400000"),
    ("DEMO-003 2025-26", "111A tax at 20%", "149000*0.20", "29800"),
    ("DEMO-003 2025-26", "112A tax at 12.5% above 1,25,000", "(498000-125000)*0.125", "46625"),
    ("DEMO-003 2025-26", "112 tax at 12.5%", "3400000*0.125", "425000"),
    ("DEMO-003 2025-26", "Add cess (interest 1,00,000 below exemption; no surcharge)",
     "(29800+46625+425000)*1.04", "521482"),
    ("DEMO-003 2025-26", "Refund before rounding (-> -8,88,720)",
     "521482-(1300000+31200+31000+48000)", "-888718"),
    ("DEMO-004 2025-26", "Total income", "(1500000-75000)+200000+100000+20000", "1745000"),
    ("DEMO-004 2025-26", "Tax with cess",
     "(20000+40000+60000+(1745000-1600000)*0.20)*1.04", "154960"),
    ("DEMO-004 2025-26", "FTC dividend: average-rate tax (lower than 50,000)",
     "154960*200000/1745000", "17760.46"),
    ("DEMO-004 2025-26", "FTC interest: average-rate tax (lower than 15,000)",
     "154960*100000/1745000", "8880.23"),
    ("DEMO-004 2025-26", "Assessed tax", "154960-17760.46-8880.23-110000", "18319.31"),
    ("DEMO-004 2025-26", "234B: 18,300 x 1% x 4 months (Apr-Jul)", "18300*0.01*4", "732"),
    ("DEMO-004 2025-26", "234C: 2,700x3% + 8,200x3% + 13,700x3% + 18,300x1%",
     "2700*0.03+8200*0.03+13700*0.03+18300*0.01", "921"),
    ("DEMO-004 2025-26", "Payable before rounding (-> 19,970)", "18319.31+732+921", "19972.31"),
    ("DEMO-005 2025-26", "Property income", "(600000-20000)*0.70", "406000"),
    ("DEMO-005 2025-26", "Business profit", "2000000-600000-100000", "1300000"),
    ("DEMO-005 2025-26", "Slab income excluding treaty interest", "406000+1300000", "1706000"),
    ("DEMO-005 2025-26", "Slab tax", "20000+40000+60000+(1706000-1600000)*0.20", "141200"),
    ("DEMO-005 2025-26", "With 115A dividend 20% and cess", "(141200+500000*0.20)*1.04",
     "250848"),
    ("DEMO-005 2025-26", "Add US treaty interest 15% (no cess)", "250848+400000*0.15", "310848"),
    ("DEMO-005 2025-26", "Refund before rounding (-> -1,05,150)",
     "310848-(187200+104000+124800)", "-105152"),
]


def evaluate(expression: str) -> Decimal:
    """Evaluate a plain arithmetic expression exactly with Decimal."""
    if not re.fullmatch(r"[0-9.+\-*/() ]+", expression):
        raise ValueError(expression)
    code = re.sub(r"\d+(?:\.\d+)?", lambda m: f"Decimal('{m[0]}')", expression)
    value = eval(code, {"Decimal": Decimal, "__builtins__": {}})  # noqa: S307
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def write(path: Path) -> Path:
    book = Workbook()
    summary = book.active
    summary.title = "Expected Results"
    summary.append(COLUMNS)
    for row in EXPECTED:
        summary.append([float(v) if isinstance(v, str) and v.replace(".", "").isdigit() else v
                        for v in row])
    steps = book.create_sheet("Workings")
    steps.append(["Case", "Step", "Arithmetic", "Excel check", "Expected"])
    for number, (case, step, expression, value) in enumerate(WORKINGS, 2):
        steps.append([case, step, "'" + expression, f"=ROUND({expression},2)", float(value)])
    note = book.create_sheet("Basis")
    for line in (
            "DEMONSTRATION DATA - fictional taxpayers.",
            "Worked by hand from the demonstration inputs, without using the application code.",
            "Rates as stated in the workings. Rules marked SECONDARY / UNVERIFIED in the "
            "application need professional verification before real-world use.",
            "Prepared by the developer; an independent professional review is recommended."):
        note.append([line])
    for sheet, widths in ((summary, [11] + [14] * 16), (steps, [20, 70, 60, 16, 14]),
                          (note, [120])):
        for index, width in enumerate(widths):
            sheet.column_dimensions[sheet.cell(1, index + 1).column_letter].width = width
    for sheet in (summary, steps):
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="14284B")
            cell.alignment = Alignment(wrap_text=True)
        sheet.freeze_panes = "B2"
    for row in summary.iter_rows(min_row=2, min_col=5):
        for cell in row:
            cell.number_format = "#,##0.00"
    book.save(path)
    return path


if __name__ == "__main__":
    target = Path(__file__).resolve().parent.parent / "reports"
    target.mkdir(exist_ok=True)
    print(write(target / "Expected_Tax_Computations.xlsx"))

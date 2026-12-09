"""Create the Sample_Data folder used to test NRI TaxDesk by hand.

Usage:  python tools/make_sample_data.py [OUTPUT_FOLDER]
Default output is the Sample_Data folder beside the project folder.  All people are fictional.
Expected figures below were worked by hand; the arithmetic is printed in HOW_TO_TEST.docx.

Layout produced (every tab of the application is covered):
  1_Upload_and_Check\\Sample_All_Cases.xlsx   11 cases, every tab, treaty articles, expected figures
  2_Tab_by_Tab\\01..18                        one file per tab for one new client, in upload order
  3_Error_Tests\\E1..E3                       files with deliberate errors
  HOW_TO_TEST.docx                           steps and expected results
"""
from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.shared import Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import NRI_TaxDesk as app  # noqa: E402

INDIAN = {"country": "India", "accrues_in_india": "Yes", "received_in_india": "Yes",
          "deemed_accrual": "Yes"}
FY = "2025-26"

# Four scenarios added to the seven built-in demonstration cases.
EXTRA_EXPECTED = (
    ("SAMPLE-006", FY, 2400000, "155688.62", -4310),
    ("SAMPLE-007", FY, 6000000, 1578720, -293280),
    ("SAMPLE-008", FY, 525000, 18200, -262600),
    ("SAMPLE-009", FY, 1260000, 114920, -35080),
)
EXTRA_WORKINGS = (
    ("SAMPLE-006 resident house sale (20% cap)",
     "Indexed cost 10,00,000 x 376/167 = 22,51,497.01; 20% of 7,48,502.99 = 1,49,700.60 "
     "(lower than 12.5% of 20,00,000). Add 4% cess = 1,55,688.62. TDS 1,60,000: refund 4,310."),
    ("SAMPLE-007 high income surcharge",
     "Slab tax 13,80,000 + 10% surcharge 1,38,000 + 4% cess = 15,78,720. TDS 18,72,000: "
     "refund 2,93,280."),
    ("SAMPLE-008 old regime, self-occupied house",
     "Interest capped 2,00,000 set off against 9,00,000 interest; less 80C 1,50,000 and 80D "
     "25,000 = 5,25,000. Tax 12,500 + 5,000 = 17,500 + cess = 18,200. TDS 2,80,800: refund "
     "2,62,600."),
    ("SAMPLE-009 losses, 54F, gift",
     "Land gain 10,00,000 less 54F 4,00,000, less long-term loss 1,00,000 = 5,00,000. Interest "
     "5,00,000 + gift 60,000; STCG 2,00,000. Tax 8,000 + 40,000 + 62,500 = 1,10,500 + cess = "
     "1,14,920. TDS 1,50,000: refund 35,080."),
)


def extra_rows() -> dict[str, list[dict]]:
    data: dict[str, list[dict]] = {key: [] for key in app.ENTITIES}

    def add(key, code, **values):
        data[key].append({"client_code": code, "financial_year": FY, **values})

    people = (("SAMPLE-006", "Anita Desai", "ZZZPS0006Z", "India", "NEW"),
              ("SAMPLE-007", "Karan Malhotra", "ZZZPS0007Z", "Qatar", "NEW"),
              ("SAMPLE-008", "Farah Khan", "ZZZPS0008Z", "Australia", "OLD"),
              ("SAMPLE-009", "George Mathew", "ZZZPS0009Z", "Germany", "NEW"))
    for code, name, pan, country, regime in people:
        data["client"].append({
            "client_code": code, "name": f"{name} (SAMPLE)", "pan": pan, "dob": "1984-03-15",
            "citizenship": "Indian Citizen", "nationality": "Indian",
            "passport_no": f"S00000{code[-1]}", "phone": f"+00 0000 00000{code[-1]}",
            "foreign_address": f"Fictional Street {code[-1]}, {country}",
            "indian_address": f"Fictional Lane {code[-1]}, Sample City",
            "country_of_residence": country, "classification": "Individual - NRI",
            "occupation": "Sample occupation",
            "email": f"{code.lower()}@example.com", "remarks": "Fictional sample"})
        returned = code == "SAMPLE-006"
        add("profile", code, days_current="300" if returned else
            ("20"),
            visit_to_india="No" if returned else "Yes", left_for_employment="No",
            ship_crew="No", indian_income="2400000", liable_elsewhere="Yes", regime=regime)
        for back in range(1, 11):
            resident = returned and back > 2
            add("history", code, fy=app.fy_shift(FY, -back),
                days="365" if resident else "40",
                residential_status="Resident" if resident else "Non-Resident")

    add("other", "SAMPLE-006", description="Indian deposit interest",
        income_type="Other interest", amount="400000", **INDIAN)
    add("capital_gain", "SAMPLE-006", description="Old family flat",
        asset_class="Residential house property", acquisition_date="2010-06-01",
        transfer_date="2025-10-01", sale_consideration="3000000", cost="1000000", **INDIAN)
    add("tds", "SAMPLE-006", record_type="TDS", deductor="Sample Buyer", tax_amount="160000",
        tax_date="2025-10-01", income_ref="Property sale")

    add("other", "SAMPLE-007", description="Large NRO deposit interest",
        income_type="NRO deposit interest", amount="6000000", **INDIAN)
    add("tds", "SAMPLE-007", record_type="TDS", deductor="Sample Bank", tax_amount="1872000",
        tax_date="2026-03-31", income_ref="NRO interest")

    add("house", "SAMPLE-008", address="Sample Villa, own use", property_type="Residential",
        occupancy="Self-occupied", ownership_pct="100", interest="300000", **INDIAN)
    add("other", "SAMPLE-008", description="NRO deposit interest",
        income_type="NRO deposit interest", amount="900000", **INDIAN)
    add("deduction", "SAMPLE-008", section="80C", description="PPF", amount="150000")
    add("deduction", "SAMPLE-008", section="80D", description="Health insurance",
        amount="30000")
    add("tds", "SAMPLE-008", record_type="TDS", deductor="Sample Bank", tax_amount="280800",
        tax_date="2026-03-31", income_ref="NRO interest")

    add("other", "SAMPLE-009", description="NRO deposit interest",
        income_type="NRO deposit interest", amount="500000", **INDIAN)
    add("other", "SAMPLE-009", description="Gift from a friend",
        income_type="Gift / receipt without consideration", amount="60000",
        from_relative="No", **INDIAN)
    add("capital_gain", "SAMPLE-009", description="Listed shares held 3 months",
        asset_class="Listed equity share (STT paid)", acquisition_date="2025-06-01",
        transfer_date="2025-09-01", sale_consideration="500000", cost="300000", **INDIAN)
    add("capital_gain", "SAMPLE-009", description="Plot of land",
        asset_class="Land / non-residential building", acquisition_date="2018-05-01",
        transfer_date="2025-11-01", sale_consideration="1500000", cost="500000",
        exemption_section="54F", exemption_investment="600000", exemption_date="2026-02-01",
        **INDIAN)
    add("capital_gain", "SAMPLE-009", description="Unlisted shares sold at a loss",
        asset_class="Unlisted share", acquisition_date="2019-01-01",
        transfer_date="2025-12-01", sale_consideration="200000", cost="300000", **INDIAN)
    add("tds", "SAMPLE-009", record_type="TDS", deductor="Sample Deductor",
        tax_amount="150000", tax_date="2026-03-31", income_ref="Various")

    # Supporting documents, treaty analysis and withholding for every sample client.
    for code, items in (
            ("SAMPLE-006", (("Passport copy", "Received", "SMP-PP-06"),
                            ("Sale deed", "Received", "SMP-SD-06"),
                            ("Property valuation report", "Received", "SMP-VR-06"))),
            ("SAMPLE-007", (("Passport copy", "Received", "SMP-PP-07"),
                            ("Tax Residency Certificate", "Received", "QA-TRC-07"),
                            ("Form 10F", "Received", "SMP-10F-07"),
                            ("Bank interest certificate", "Received", "SMP-BI-07"))),
            ("SAMPLE-008", (("Passport copy", "Received", "SMP-PP-08"),
                            ("Tax Residency Certificate", "Pending", "AU-TRC-08"),
                            ("Home loan interest certificate", "Received", "SMP-HL-08"))),
            ("SAMPLE-009", (("Passport copy", "Received", "SMP-PP-09"),
                            ("Tax Residency Certificate", "Received", "DE-TRC-09"),
                            ("Sale agreement for the plot", "Received", "SMP-SA-09"),
                            ("54F investment proof", "Received", "SMP-54F-09")))):
        for doc_type, status, reference in items:
            add("document", code, doc_type=doc_type, status=status, reference=reference)
    for code, country, category, article, rate, note in (
            ("SAMPLE-007", "Qatar", "Interest", "Verify in treaty", "",
             "Qatar rate not configured: add it from the treaty before claiming"),
            ("SAMPLE-008", "Australia", "Interest", "Art. 11", "15",
             "TRC still pending, so no claim"),
            ("SAMPLE-009", "Germany", "Capital gains", "Verify in treaty", "",
             "Land gain taxed in India; check the capital gains article")):
        add("dtaa", code, country=country, category=category, article=article,
            treaty_rate=rate, trc="No", form10f="No", no_pe="Yes", conditions_met="Unsure",
            apply_benefit="No", review_remarks=note)
    add("withholding", "SAMPLE-007", payer="Sample Bank", payment_nature="NRO interest",
        recipient_status="Non-Resident", gross_payment="6000000", chargeable="Yes",
        deposited="Yes", remarks="Over Rs 50 lakh: surcharge applies to the rate")
    add("withholding", "SAMPLE-008", payer="Sample Bank", payment_nature="NRO interest",
        recipient_status="Non-Resident", gross_payment="900000", chargeable="Yes",
        deposited="Yes")
    add("withholding", "SAMPLE-009", payer="Sample Buyer",
        payment_nature="LTCG - other assets / property", recipient_status="Non-Resident",
        gross_payment="1500000", chargeable_amount="600000", chargeable="Yes",
        deposited="Yes")
    return data


# ---------------------------------------------------------------------------
# Tab-by-tab set for one new client, TEST-100
# ---------------------------------------------------------------------------
TAB_EXPECTED = {"total_income": 2240000, "gross_tax": 212470, "net_payable": -69290}
LINK = {"client_code": "TEST-100", "financial_year": FY}


def canada_articles() -> list[dict]:
    """Treaty articles for Canada; no country given, so the NRI's country is used."""
    return [{k: v for k, v in row.items() if k != "country"}
            for row in app.treaty_article_rows(("Canada",))]


def tab_files() -> list[tuple]:
    """(file name, record type, records, where to upload) in upload order."""
    def rows(*records):
        return [{**LINK, **r} for r in records]

    history = [{"fy": app.fy_shift(FY, -i), "days": "45",
                "residential_status": "Non-Resident"} for i in range(1, 11)]
    return [
        ("01_Client.xlsx", "client", [{
            "client_code": "TEST-100", "name": "Meera Kapoor (SAMPLE)", "pan": "ZZZPT0100Z",
            "dob": "1980-01-01", "citizenship": "Indian Citizen", "nationality": "Indian",
            "country_of_residence": "Canada", "classification": "Individual - NRI",
            "email": "test100@example.com"}], "Client Master > Clients"),
        ("03_Residency_Facts.pdf", "profile", rows({
            "visit_to_india": "Yes", "left_for_employment": "No", "ship_crew": "No",
            "indian_income": "2240000", "liable_elsewhere": "Yes", "regime": "NEW",
            "days_current": "40"}),
         "Residential Status > 1. Facts, then press Save facts"),
        ("04_Preceding_Years.xlsx", "history", rows(*history),
         "Residential Status > 2. Preceding 10 years"),
        ("06_Salary.docx", "salary", rows({
            "employer": "Sample Engineering Pvt Ltd", "salary_due": "1200000",
            "salary_received": "1200000", **INDIAN}), "Income Details > Salary"),
        ("07_House_Property.pdf", "house", rows({
            "address": "Sample Apartment 7", "property_type": "Residential",
            "occupancy": "Let-out", "ownership_pct": "100", "annual_rent": "480000",
            "municipal_taxes": "30000", **INDIAN}), "Income Details > House Property"),
        ("08_Business.xlsx", "business", rows({
            "business_name": "Sample design practice", "nature": "Profession",
            "gross_receipts": "500000", "expenses": "200000", "depreciation": "50000",
            "indian_pe": "Yes", "controlled_from_india": "No", **INDIAN}),
         "Income Details > Business / Profession"),
        ("09_Other_Sources.pdf", "other", rows(
            {"description": "NRO fixed deposit", "income_type": "NRO deposit interest",
             "amount": "100000", **INDIAN},
            {"description": "NRE fixed deposit", "income_type": "NRE interest",
             "amount": "50000", **INDIAN},
            {"description": "Dividend from Indian company",
             "income_type": "Dividend - Indian company", "amount": "100000", **INDIAN}),
         "Income Details > Other Sources"),
        ("10_Capital_Gains.xlsx", "capital_gain", rows(
            {"description": "Shares held long term",
             "asset_class": "Listed equity share (STT paid)",
             "acquisition_date": "2022-01-10", "transfer_date": "2025-10-15",
             "sale_consideration": "500000", "cost": "200000", **INDIAN},
            {"description": "Shares held short term",
             "asset_class": "Listed equity share (STT paid)",
             "acquisition_date": "2025-06-01", "transfer_date": "2025-09-01",
             "sale_consideration": "150000", "cost": "100000", **INDIAN}),
         "Income Details > Capital Gains"),
        ("11_Deductions.docx", "deduction", rows(
            {"section": "80C", "description": "Life insurance", "amount": "150000"}),
         "Income Details > Deductions"),
        ("12_Supporting_Documents.xlsx", "document", rows(
            {"doc_type": "Tax Residency Certificate", "status": "Received",
             "reference": "SAMPLE-TRC-1"},
            {"doc_type": "Form 10F", "status": "Received", "reference": "SAMPLE-10F-1"},
            {"doc_type": "Passport copy", "status": "Received", "reference": "SAMPLE-PP-1"}),
         "Income Details > Supporting Documents"),
        ("13_DTAA_Treaty_Articles_Canada.docx", "treaty", canada_articles(),
         "DTAA Analysis > Treaty articles (country is filled in as Canada)"),
        ("14_DTAA_Case_Analysis.docx", "dtaa", rows(
            {"country": "Canada", "category": "Dividend", "article": "Art. 10",
             "treaty_rate": "25", "trc": "Yes", "form10f": "Yes", "no_pe": "Yes",
             "conditions_met": "Yes", "apply_benefit": "Yes"},
            {"country": "Canada", "category": "Interest", "article": "Art. 11",
             "treaty_rate": "15", "trc": "Yes", "form10f": "Yes", "no_pe": "Yes",
             "conditions_met": "Yes", "apply_benefit": "Yes"}),
         "DTAA Analysis > Case analysis"),
        ("15_Foreign_Tax_Credit.pdf", "ftc", rows({
            "country": "Canada", "income_nature": "Tax paid abroad on dividend",
            "income_inr": "100000", "foreign_tax_inr": "15000", "dtaa_available": "Yes",
            "statement_filed": "No"}), "Foreign Tax Credit"),
        ("16_TDS_and_Tax_Paid.pdf", "tds", rows(
            *[{"record_type": "TDS", "deductor": who, "income_ref": what,
               "tax_amount": amount, "tax_date": "2026-03-31"} for who, what, amount in (
                  ("Sample Engineering", "Salary", "80000"),
                  ("Sample Tenant", "Rent", "149760"), ("Sample Bank", "NRO interest", "31200"),
                  ("Sample Industries", "Dividend", "20800"))]),
         "Tax Computation > TDS and Withholding > TDS and tax payments"),
        ("17_Withholding.docx", "withholding", rows(
            {"payer": "Sample Tenant", "payment_nature": "Rent",
             "recipient_status": "Non-Resident", "gross_payment": "480000",
             "chargeable": "Yes", "deposited": "Yes"},
            {"payer": "Sample Industries", "payment_nature": "Dividend",
             "recipient_status": "Non-Resident", "gross_payment": "100000",
             "chargeable": "Yes", "deposited": "Yes"}),
         "Tax Computation > TDS and Withholding > Withholding analysis"),
        ("18_Tax_Rule.xlsx", "rule", [{
            "rule_key": "sample_note", "fy": "2027-28", "regime": "ALL", "value": "1",
            "description": "Sample rule to test upload; not used by any computation",
            "effective_from": "2027-04-01", "status": "UNVERIFIED"}], "Tax Rules"),
    ]


def shown(key: str, name: str, value: str) -> str:
    entity = app.ENTITIES[key]
    if value and name in entity.names and entity.field(name).kind == "date":
        return app.show_date(value)
    return value


def record_pairs(key: str, record: dict) -> list[list[str]]:
    pairs = [["Record type", app.ENTITIES[key].title]]
    pairs += [[app.column_label(key, n), shown(key, n, record[n])]
              for n in app.template_columns(key) if record.get(n)]
    return pairs


def word_records(path: Path, key: str, records: list[dict]) -> None:
    document = Document()
    document.styles["Normal"].font.size = Pt(9)
    document.add_heading(f"Sample {app.ENTITIES[key].title} (fictional)", level=1)
    for record in records:
        pairs = record_pairs(key, record)
        table = document.add_table(rows=len(pairs), cols=2)
        table.style = "Light Grid Accent 1"
        for r, (label, value) in enumerate(pairs):
            table.cell(r, 0).text, table.cell(r, 1).text = label, value
        document.add_paragraph("")
    document.save(str(path))


def pdf_records(path: Path, key: str, records: list[dict]) -> None:
    styles = getSampleStyleSheet()
    story = [Paragraph(f"Sample {app.ENTITIES[key].title} (fictional)", styles["Title"])]
    for record in records:
        table = Table(record_pairs(key, record), colWidths=[200, 300])
        table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.6, colors.black),
                                   ("FONTSIZE", (0, 0), (-1, -1), 9)]))
        story += [table, Spacer(1, 14)]
    SimpleDocTemplate(str(path), pagesize=A4).build(story)


def write_tab_file(path: Path, key: str, records: list[dict]) -> None:
    if path.suffix == ".xlsx":
        app.write_template(path, (key,), {key: records})
    elif path.suffix == ".docx":
        word_records(path, key, records)
    elif key == "profile":                      # shows the fillable PDF form
        app.write_entry_template(path, key, records[0])
    else:
        pdf_records(path, key, records)


def error_files(folder: Path) -> None:
    good = {"client_code": "ERR-001", "name": "Valid Row (SAMPLE)", "citizenship":
            "Indian Citizen", "nationality": "Indian", "country_of_residence": "Qatar",
            "classification": "Individual - NRI"}
    path = folder / "E1_Client_rows_with_errors.xlsx"
    app.write_template(path, ("client",), {"client": [
        good, {**good, "client_code": "ERR-002", "name": ""},
        {**good, "client_code": "ERR-003", "pan": "WRONG"}, good]})
    from openpyxl import load_workbook
    book = load_workbook(path)
    sheet = book["Clients"]
    headings = [c.value for c in sheet[1]]
    sheet.append([{**good, "client_code": "ERR-004"}.get(n, "99-99-9999" if n == "dob" else "")
                  for n in app.template_columns("client")][:len(headings)])
    book.save(path)

    document = Document()
    table = document.add_table(rows=2, cols=4)
    table.style = "Light Grid Accent 1"
    for column, (head, value) in enumerate((
            ("Description", "Bad row"), ("Income type", "Other interest"),
            ("Gross amount", "-500"), ("Broker remarks", "ignored"))):
        table.cell(0, column).text, table.cell(1, column).text = head, value
    document.save(str(folder / "E2_Other_Sources_negative_and_unknown_column.docx"))

    scan = canvas.Canvas(str(folder / "E3_Scanned_image.pdf"), pagesize=A4)
    scan.setFillColor(colors.lightgrey)
    scan.rect(60, 300, 470, 420, fill=1)
    scan.save()


def guide(path: Path) -> None:
    document = Document()
    document.styles["Normal"].font.size = Pt(10)
    document.add_heading("How to test NRI TaxDesk with these files", level=1)
    document.add_paragraph("All people and amounts are fictional. Start with an empty database "
                           "if possible (answer No to the demo-data question on first launch).")

    def table(rows):
        grid = document.add_table(rows=len(rows), cols=len(rows[0]))
        grid.style = "Light Grid Accent 1"
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                grid.cell(r, c).text = str(value)

    document.add_heading("Screens at a glance", level=2)
    table([["Left menu", "What is inside"],
           ["Upload & Check", "One-file upload; computes every case and checks it"],
           ["Client Master", "Clients; 'Add financial year' starts a year for a client"],
           ["Residential Status", "Facts (with tax regime, return dates and B/f losses), preceding "
                                  "years, determination"],
           ["Income Details", "Salary, House Property, Business, Other Sources, Capital Gains, "
                              "Deductions, Supporting Documents, Scope of income"],
           ["DTAA Analysis", "Case analysis, and Treaty articles of the NRI's country"],
           ["Foreign Tax Credit", "Credit lines (residents only)"],
           ["Tax Computation", "Summary, Checklist, workings, regimes, TDS and Withholding"],
           ["Reports", "Preview, PDF, Excel, print"],
           ["Tax Rules, Backup and Restore, Settings", "Rules, backup, firm name, demo data"]])
    document.add_paragraph("The 'Client / financial year' box at the top (with 'Add year') appears only "
                           "on screens that work on one client and one year.")

    document.add_heading("Test 1: one file, eleven client-years (about 2 minutes)", level=2)
    document.add_paragraph("Open 'Upload & Check', press 'Upload file and check' and select "
                           "1_Upload_and_Check\\Sample_All_Cases.xlsx. All 11 rows should say "
                           "MATCHES expected. The file fills every tab of every case: facts, "
                           "ten-year history, income, capital gains, deductions, "
                           "documents, DTAA analysis, withholding analysis, TDS and foreign tax "
                           "credit, plus treaty articles for seven countries.")
    expected = [*app.DEMO_EXPECTED, *EXTRA_EXPECTED]
    table([["Client", "FY", "Total income", "Tax", "Net: payable (+) / refund (-)"]]
          + [[c, fy, app.inr(ti), app.inr(tax), app.inr(net)]
             for c, fy, ti, tax, net in expected])
    document.add_paragraph("Then pick any client-year in the Client / financial year box and look at each tab: "
                           "all of them hold related records. Open Tax Computation > Checklist "
                           "for the cross-tab review, and Reports for the full report.")
    document.add_paragraph("Hand working for the four SAMPLE cases:")
    table([["Case", "Working"], *[list(w) for w in EXTRA_WORKINGS]])

    document.add_heading("Test 2: build one client tab by tab in Excel, Word and PDF", level=2)
    document.add_paragraph(
        "Use the files in 2_Tab_by_Tab in number order. On each tab press 'Upload Excel / Word "
        "/ PDF', check the preview and press 'Import valid rows'. There is no file 02: a "
        "financial year is started automatically when a file names the client and the year, "
        "or with the 'Add year' button (TEST-100, 2025-26).")
    table([["File", "Where to upload", "Records"]]
          + [[name, where, len(records)] for name, _, records, where in tab_files()])
    document.add_paragraph(
        "On DTAA Analysis you can also press 'Add all Canada articles to this year' to create "
        "one analysis line for every treaty article of the NRI's country.")
    document.add_paragraph(
        "Then open Tax Computation and press 'Compute and save'. Expected: residential status "
        "NR (40 days in India); total income 22,40,000.00; tax 2,12,470.00; refund "
        "69,290.00.")
    document.add_paragraph(
        "Working: salary 11,25,000 + house 3,15,000 + profession 2,50,000 = 16,90,000 at "
        "slab rates (tax 1,38,000). Dividend 1,00,000 at 20% = 20,000. Short-term gain 50,000 "
        "at 20% = 10,000. Long-term gain 3,00,000 less 1,25,000 at 12.5% = 21,875. Subtotal "
        "1,89,875 + 4% cess = 1,97,470. NRO interest 1,00,000 is taxed at the Canada treaty "
        "rate of 15% = 15,000 (no cess) because TRC, Form 10F, no-PE and the other conditions "
        "are all Yes and it is lower than domestic tax. Total 2,12,470. TDS 2,81,760. NRE "
        "interest is exempt; 80C is not allowed in the new regime; the 25% dividend treaty "
        "rate is not used because domestic tax (20%) is lower; no foreign tax credit for a "
        "non-resident.")
    document.add_paragraph(
        "Tax Computation > Checklist should then show OK for most areas and a few CHECK lines, "
        "for example the foreign tax row of a non-resident. The withholding analysis (rent at "
        "31.2%, treaty country and rate filled from the DTAA tab) can be turned into a TDS "
        "credit with 'Add as TDS credit'.")

    document.add_heading("Test 3: errors the software should catch", level=2)
    table([["File (in 3_Error_Tests)", "Upload on", "What you should see"],
           ["E1_Client_rows_with_errors.xlsx", "Client Master > Clients",
            "One row OK; missing name, wrong PAN, bad date and a duplicate are reported"],
           ["E2_Other_Sources_negative_and_unknown_column.docx", "Income Details > Other "
            "Sources", "Negative amount rejected; 'Broker remarks' listed as not imported"],
           ["E3_Scanned_image.pdf", "any tab", "Message that a scanned image cannot be read"]])

    document.add_heading("Test 4: select, reports, backup", level=2)
    for step in ("Client Master: Select All, Export selected, Unselect All.",
                 "Reports: Select All, Export selected schedules; then Export PDF.",
                 "Backup and Restore: Backup Data, delete a test client, Restore Data."):
        document.add_paragraph(step, style="List Bullet")

    document.add_heading("Cleaning up", level=2)
    document.add_paragraph(
        "'Settings > Remove Demo Data' removes every client whose name ends (DEMO) or "
        "(SAMPLE), including those uploaded from these files. Treaty articles stay in the "
        "treaty list; delete them on DTAA Analysis > Treaty articles (Select All, Delete) if "
        "needed. The rows from file 18 are deleted on Tax Rules.")
    document.save(str(path))


def build(folder: Path) -> Path:
    one, two, three = (folder / n for n in
                       ("1_Upload_and_Check", "2_Tab_by_Tab", "3_Error_Tests"))
    for part in (one, two, three):
        part.mkdir(parents=True, exist_ok=True)
    data = app.demo_rows()
    for key, rows in extra_rows().items():
        data[key] = data[key] + rows
    app.write_template(one / "Sample_All_Cases.xlsx", app.UPLOAD_KEYS, data,
                       [*app.DEMO_EXPECTED,
                        *[(c, fy, ti, float(tax), net) for c, fy, ti, tax, net
                          in EXTRA_EXPECTED]])
    for name, key, records, _ in tab_files():
        write_tab_file(two / name, key, records)
    error_files(three)
    guide(folder / "HOW_TO_TEST.docx")
    return folder


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        Path(__file__).resolve().parents[2] / "Sample_Data"
    print(build(target))

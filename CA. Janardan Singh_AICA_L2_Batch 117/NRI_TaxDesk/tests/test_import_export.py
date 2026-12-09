"""Excel import, exports, PDF reports and the demonstration package."""
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import FULL_DEMO
from independent_expected import EXPECTED
from openpyxl import Workbook, load_workbook
from pypdf import PdfReader

import NRI_TaxDesk as app

DEMO = FULL_DEMO
FILES = ["demo_clients", "demo_residency", "demo_income_details", "demo_capital_gains",
         "demo_tds_details", "demo_foreign_tax_credit"]


def import_file(service, path):
    importer = app.ImportService(service)
    rows = importer.read(path)
    preview = importer.process(rows, commit=False)
    result = importer.process(rows, commit=True)
    return rows, preview, result


def test_shipped_demo_files_import_cleanly_and_reproduce_expected_results(service):
    for name in FILES:
        rows, preview, result = import_file(service, DEMO / f"{name}.xlsx")
        problems = [(r.sheet, r.number, r.errors) for r in rows if r.errors]
        assert problems == [], name
        assert result["imported"] == preview["valid"] == len(rows)
    nets = {(c["client_code"], c["financial_year"]): service.compute(c["id"])["net_payable"]
            for c in service.case_list()}
    assert nets == {(r[0], r[1]): Decimal(r[-1]) for r in EXPECTED}


def test_preview_changes_nothing_and_reimport_is_all_duplicates(service):
    importer = app.ImportService(service)
    rows = importer.read(DEMO / "demo_clients.xlsx")
    assert importer.process(rows, commit=False)["valid"] == 5
    assert service.list("client") == []
    importer.process(rows, commit=True)
    again = importer.process(rows, commit=True)
    assert (again["imported"], again["duplicates"]) == (0, 5)
    assert len(service.list("client")) == 5


def clients_workbook(path, rows, header=None):
    header = header or app.template_columns("client")
    book = Workbook()
    sheet = book.active
    sheet.title = "Clients"
    sheet.append(header)
    for row in rows:
        sheet.append([row.get(h, "") for h in header])
    book.save(path)
    return path


GOOD = {"client_code": "G1", "name": "Good", "country_of_residence": "Qatar"}


def test_invalid_rows_reported_valid_rows_imported_and_correctable(service, tmp_path):
    path = clients_workbook(tmp_path / "mixed.xlsx", [
        GOOD, {"client_code": "B1", "name": "", "country_of_residence": "Qatar"},
        {"client_code": "B2", "name": "Bad date", "country_of_residence": "Qatar",
         "dob": "99-99-9999"}])
    rows, preview, result = import_file(service, path)
    assert (preview["valid"], preview["invalid"], result["imported"]) == (1, 2, 1)
    assert "required" in rows[1].errors[0] and "date" in rows[2].errors[0]
    rows[2].values["dob"] = "01-01-1990"
    assert app.ImportService(service).process(rows[2:], commit=True)["imported"] == 1


@pytest.mark.parametrize("header, message", [
    (["client_code", "name"], "missing column"),
    (["client_code", "name", "citizenship", "nationality", "country_of_residence",
      "classification", "salary"], "unrecognised"),
])
def test_bad_headings_rejected(tmp_path, header, message):
    with pytest.raises(app.ValidationError, match=message):
        app.ImportService.read(clients_workbook(tmp_path / "x.xlsx", [GOOD], header))


def test_non_excel_empty_and_unknown_sheet_rejected(tmp_path):
    fake = tmp_path / "fake.xlsx"
    fake.write_text("not a workbook")
    with pytest.raises(app.ValidationError, match="not a readable"):
        app.ImportService.read(fake)
    with pytest.raises(app.ValidationError, match="xlsx"):
        app.ImportService.read(tmp_path / "data.csv")
    with pytest.raises(app.ValidationError, match="no data"):
        app.ImportService.read(clients_workbook(tmp_path / "empty.xlsx", []))
    book = Workbook()
    book.active.title = "Mystery"
    book.save(tmp_path / "m.xlsx")
    with pytest.raises(app.ValidationError, match="Unknown sheet"):
        app.ImportService.read(tmp_path / "m.xlsx")


def test_rows_for_unknown_client_are_not_silently_dropped(service):
    rows, preview, result = import_file(service, DEMO / "demo_capital_gains.xlsx")
    assert result["imported"] == 0 and preview["invalid"] == len(rows)
    assert all("does not exist" in r.errors[0] for r in rows)


def case_of(service, code, fy="2025-26"):
    return next(c["id"] for c in service.case_list()
                if c["client_code"] == code and c["financial_year"] == fy)


def pdf_text(path):
    return "\n".join(p.extract_text() for p in PdfReader(str(path)).pages)


def test_pdf_and_excel_are_consistent(demo, tmp_path):
    reports = app.ReportService(demo)
    model = reports.build(case_of(demo, "DEMO-003"))
    pdf = reports.to_pdf(model, tmp_path / "r.pdf")
    xlsx = reports.to_excel(model, tmp_path / "r.xlsx")
    reader = PdfReader(str(pdf))
    pages = len(reader.pages)
    first = reader.pages[0]
    assert first.mediabox.width > first.mediabox.height          # landscape
    text = pdf_text(pdf)
    for needle in ("Rohan Iyer", "DEMO-003", "FY 2025-26", "DEMONSTRATION DATA",
                   f"Page 1 of {pages}", f"Page {pages} of {pages}", "41,47,000.00",
                   "5,21,482.00", "8,88,720.00", "16. Assumptions"):
        assert needle in text, needle
    for number in range(1, 17):
        assert f"{number}. " in text
    book = load_workbook(xlsx)
    summary = {row[0]: row[1] for row in book["Summary"].iter_rows(values_only=True) if row[0]}
    assert summary["Total Income"] == 4147000
    assert summary["Tax before credits"] == 521482
    assert summary["Net refund due"] == 888720
    assert {"Client", "Income", "Capital Gains", "TDS", "Foreign Tax Credit", "Computation",
            "Analysis", "Notes"} <= set(book.sheetnames)


def test_tds_schedule_total_formula_covers_the_rows(demo, tmp_path):
    reports = app.ReportService(demo)
    model = reports.build(case_of(demo, "DEMO-003"))
    book = load_workbook(reports.to_excel(model, tmp_path / "t.xlsx", only=("TDS",)))
    assert book.sheetnames == ["TDS"]
    sheet = book["TDS"]
    total = next(c for row in sheet.iter_rows() for c in row
                 if str(c.value).startswith("=SUM("))
    start, end = total.value[5:-1].split(":")
    assert sum(c[0].value for c in sheet[start:end]) == 1410200


def test_each_schedule_exports(demo, tmp_path):
    reports = app.ReportService(demo)
    model = reports.build(case_of(demo, "DEMO-004"))
    for _, sheets in app.ReportsPage.SCHEDULES:
        assert reports.to_excel(model, tmp_path / "s.xlsx", only=sheets).stat().st_size > 0


def test_long_report_repeats_headers_across_pages(build, tmp_path):
    case = build()
    for number in range(90):
        case.add("tds", record_type="TDS", deductor=f"Deductor {number}", tax_amount="10")
    reports = app.ReportService(case.service)
    path = reports.to_pdf(reports.build(case.case_id), tmp_path / "long.pdf")
    pages = [p.extract_text() for p in PdfReader(str(path)).pages]
    with_rows = [t for t in pages if "Deductor " in t and "10.00" in t]
    assert len(with_rows) > 1 and all("Relates to" in t for t in with_rows)


def test_user_text_is_never_a_formula_or_markup(build, tmp_path):
    case = build()
    case.interest(100, "Other interest", remarks="x")
    case.add("tds", record_type="TDS", deductor='=HYPERLINK("http://x","y")', tax_amount="1")
    case.add("tds", record_type="TDS", deductor="<b>A & B</b>", tax_amount="2")
    reports = app.ReportService(case.service)
    model = reports.build(case.case_id)
    book = load_workbook(reports.to_excel(model, tmp_path / "i.xlsx"))
    cell = next(c for row in book["TDS"].iter_rows() for c in row
                if str(c.value).startswith("=HYPERLINK"))
    assert cell.data_type == "s"
    assert "<b>A & B</b>" in pdf_text(reports.to_pdf(model, tmp_path / "i.pdf"))


def test_full_demo_package_can_be_generated():
    names = ["NRI_TaxDesk_Demo.db", "Expected_Tax_Computations.xlsx",
             "Sample_Tax_Computation.pdf", "Sample_Tax_Computation.xlsx",
             "sample_treaties.csv", "sample_tax_rules.json", "sample_clients_and_years.json",
             *[f"{n}.xlsx" for n in FILES]]
    assert [n for n in names if not (DEMO / n).is_file()] == []
    app.BackupService.validate(DEMO / "NRI_TaxDesk_Demo.db")
    for name in app.IMPORT_TEMPLATES:
        assert (FULL_DEMO.parent / "templates" / f"template_{name}.xlsx").is_file()


def test_load_demo_never_overwrites_existing_records(service):
    mine = service.save("client", {"client_code": "DEMO-001", "name": "My real client",
                                   "country_of_residence": "Qatar"})
    summary = app.DemoService(service).load()
    assert "DEMO-001" in summary["skipped_clients"]
    assert service.get("client", mine)["name"] == "My real client"
    assert service.list("case", mine) == []          # no year was created for the real client
    assert len(service.list("client")) == 5
    assert app.DemoService(service).load()["imported"] == 0
    assert app.DemoService(service).remove() == 4
    assert [c["name"] for c in service.list("client")] == ["My real client"]


def test_no_scientific_notation_in_any_report(demo, tmp_path):
    import re
    reports = app.ReportService(demo)
    for case in demo.case_list():
        model = reports.build(case["id"])
        text = pdf_text(reports.to_pdf(model, tmp_path / "n.pdf"))
        assert not re.search(r"\d[eE]\+\d", text + app.ReportService.to_html(model))


def test_upload_workbook_has_readable_headings_and_real_values(tmp_path):
    book = load_workbook(app.write_demo_upload(tmp_path / "u.xlsx"))
    sheet = book["CapitalGains"]
    headings = [c.value for c in sheet[1]]
    first = {h: c for h, c in zip(headings, sheet[2])}
    assert headings[:3] == ["Client ID", "Financial year", "Asset description"]
    assert first["Sale consideration"].value == 650000
    assert first["Acquisition date"].is_date
    assert first["Financial year"].value == "2025-26"


def test_field_name_headings_are_still_accepted(service, tmp_path):
    path = clients_workbook(tmp_path / "old.xlsx", [GOOD])        # internal names
    assert import_file(service, path)[2]["imported"] == 1


def test_headings_are_unique_per_sheet():
    for key in app.ENTITIES:
        labels = [app.column_label(key, n).lower() for n in app.template_columns(key)]
        assert len(labels) == len(set(labels)), key


def test_built_in_expected_figures_match_the_hand_worked_ones():
    assert [(r[0], r[1], r[11], r[12], r[16]) for r in EXPECTED] == list(app.DEMO_EXPECTED)

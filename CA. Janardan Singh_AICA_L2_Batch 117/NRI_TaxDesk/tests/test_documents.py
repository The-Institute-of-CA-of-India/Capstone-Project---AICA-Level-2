"""Excel, Word and PDF upload."""
from decimal import Decimal

import pytest
from docx import Document
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

import NRI_TaxDesk as app

ENTRY_KEYS = [k for k in app.ENTITIES if app.demo_rows()[k]]


@pytest.mark.parametrize("suffix", ["xlsx", "docx", "pdf"])
@pytest.mark.parametrize("key", ENTRY_KEYS)
def test_every_tab_template_reads_back_the_example(tmp_path, key, suffix):
    record = app.example_record(key)
    path = app.write_entry_template(tmp_path / f"t.{suffix}", key, record)
    [row] = app.DocumentReader(key).read(path)
    assert row.key == key
    for name, value in record.items():
        if name not in app.template_columns(key):
            continue
        got = row.values.get(name, "")
        spec = app.ENTITIES[key].field(name)
        if spec.kind == "date" and value:
            got, value = app.parse_date(got), app.parse_date(value)
        elif spec.kind in ("money", "number", "int") and value:
            got, value = app.D(got), app.D(value)
        assert got == value, (name, got, value)


@pytest.mark.parametrize("suffix", ["xlsx", "docx", "pdf"])
def test_uploaded_record_computes(build, tmp_path, suffix):
    case = build()
    path = app.write_entry_template(tmp_path / f"s.{suffix}", "salary",
                                    app.example_record("salary"))
    rows = app.DocumentReader("salary").read(path)
    rows[0].values.update(client_code="T-1", financial_year="2025-26")
    assert app.ImportService(case.service).process(rows, commit=True)["imported"] == 1
    assert case.compute()["heads"]["Salaries"] == Decimal("1425000")


@pytest.mark.parametrize("suffix", ["docx", "pdf"])
def test_blank_template_has_no_records(tmp_path, suffix):
    path = app.write_entry_template(tmp_path / f"b.{suffix}", "salary")
    with pytest.raises(app.ValidationError, match="No records"):
        app.DocumentReader("salary").read(path)


HEADINGS = ["Description", "Income type", "Gross amount", "Mystery column"]
BODY = [["Interest A", "NRO deposit interest", "Rs. 1,00,000", "x"],
        ["Interest B", "NRO savings interest", "5000", "y"]]


def word_table(path, rows):
    document = Document()
    grid = document.add_table(rows=len(rows), cols=len(rows[0]))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            grid.cell(r, c).text = value
    document.save(str(path))
    return path


def pdf_table(path, rows):
    grid = Table(rows)
    grid.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    SimpleDocTemplate(str(path)).build([grid])
    return path


@pytest.mark.parametrize("make, name", [(word_table, "a.docx"), (pdf_table, "a.pdf")])
def test_ordinary_tables_with_headings(tmp_path, make, name):
    reader = app.DocumentReader("other")
    rows = reader.read(make(tmp_path / name, [HEADINGS] + BODY))
    assert [r.values["amount"] for r in rows] == ["1,00,000", "5000"]
    assert reader.ignored == ["Mystery column"]          # reported, not silently dropped


def test_field_value_lines_in_word(tmp_path):
    document = Document()
    for line in ("Description: One", "Income type: Other interest", "Gross amount: 10",
                 "Description: Two", "Income type: Other interest", "Gross amount: 20"):
        document.add_paragraph(line)
    document.save(str(tmp_path / "l.docx"))
    rows = app.DocumentReader("other").read(tmp_path / "l.docx")
    assert [r.values["description"] for r in rows] == ["One", "Two"]


def test_filled_pdf_form_by_a_user(tmp_path):
    blank = app.write_entry_template(tmp_path / "f.pdf", "other")
    writer = PdfWriter()
    writer.append(PdfReader(str(blank)))
    for page in writer.pages:
        writer.update_page_form_field_values(page, {
            "other__description__2": "Typed by hand", "other__amount__2": "750",
            "other__income_type__2": "Other interest"})
    with open(tmp_path / "filled.pdf", "wb") as handle:
        writer.write(handle)
    [row] = app.DocumentReader("other").read(tmp_path / "filled.pdf")
    assert (row.values["description"], row.values["amount"]) == ("Typed by hand", "750")


def test_unreadable_and_scanned_files(tmp_path):
    from reportlab.pdfgen import canvas
    scan = canvas.Canvas(str(tmp_path / "scan.pdf"))
    scan.rect(10, 10, 100, 100, fill=1)
    scan.save()
    with pytest.raises(app.ValidationError, match="scanned image"):
        app.DocumentReader("other").read(tmp_path / "scan.pdf")
    for name in ("bad.pdf", "bad.docx", "bad.xlsx"):
        (tmp_path / name).write_text("not a document")
        with pytest.raises(app.ValidationError):
            app.DocumentReader("other").read(tmp_path / name)
    with pytest.raises(app.ValidationError, match="Excel"):
        app.DocumentReader("other").read(tmp_path / "x.txt")


def test_word_file_can_be_used_on_upload_and_check(build, tmp_path):
    case = build()
    path = word_table(tmp_path / "u.docx", [
        ["Record type", "Other Sources"], ["Client ID", "T-1"], ["Financial year", "2025-26"],
        ["Description", "NRO"], ["Income type", "NRO deposit interest"],
        ["Gross amount", "500000"], ["Accrues / arises in India?", "Yes"],
        ["Received in India?", "Yes"], ["Deemed to accrue in India?", "Yes"]])
    uploader = app.UploadService(case.service)
    outcome = uploader.run(*uploader.read(path))
    assert outcome["summary"]["imported"] == 1
    assert outcome["results"][0]["total_income"] == 500000

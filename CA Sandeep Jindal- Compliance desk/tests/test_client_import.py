"""Bulk import: Excel and Word, column matching, preview checks, confirm/cancel, dummy file.
All data is fictional."""
import io
from pathlib import Path

from docx import Document
from openpyxl import Workbook, load_workbook

from tests.conftest import CSRF, add_user, run_sql
from tests.test_validators import make_gstin
from tools import make_dummy_clients

HEADINGS = ["Client Name", "Type", "PAN No", "GSTIN", "Email ID", "Mobile", "Assigned to",
            "GST", "TDS", "ITR", "Notes"]


def xlsx_file(rows, headings=HEADINGS):
    wb = Workbook()
    ws = wb.active
    ws.append(headings)
    for row in rows:
        ws.append(row)
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def docx_file(rows, headings=HEADINGS):
    document = Document()
    document.add_paragraph("Our client list")
    table = document.add_table(rows=1, cols=len(headings))
    for cell, text in zip(table.rows[0].cells, headings):
        cell.text = text
    for row in rows:
        for cell, value in zip(table.add_row().cells, row):
            cell.text = str(value)
    buffer = io.BytesIO()
    document.save(buffer)
    buffer.seek(0)
    return buffer


def upload(client, buffer, filename="clients.xlsx"):
    return client.post("/clients/import/upload", data={"csrf_token": CSRF, "file": (buffer, filename)},
                       content_type="multipart/form-data")


def accept_mapping(client, **extra):
    """Submit the mapping screen as pre-filled by the app's guesses."""
    html = client.get("/clients/import/map").get_data(as_text=True)
    form = {"csrf_token": CSRF, **extra}
    import re
    for i, selected in re.findall(r'name="col_(\d+)">.*?(?:<option value="(\w+)" selected>|</select>)', html, re.S):
        form[f"col_{i}"] = selected
    return client.post("/clients/import/map", data=form)


def preview_html(client):
    return client.get("/clients/import/preview").get_data(as_text=True)


GOOD = ["Demo Alpha Traders", "Firm", "ZZZFA1234B", "", "demo.alpha@example.com", "5551234567", "",
        "", "Yes", "ITR-3/4", "ignored"]


# ---------------------------------------------------------------- template

def test_template_has_headings_and_dropdowns(ready_client):
    response = ready_client.get("/clients/import/template")
    sheet = load_workbook(io.BytesIO(response.data)).worksheets[0]
    assert [c.value for c in sheet[1]][:4] == ["Name", "Type", "PAN", "GSTIN"]
    assert len(sheet.data_validations.dataValidation) == 7


# ---------------------------------------------------------------- the full flow

def test_excel_import_flow(ready_client, app):
    staff_id = add_user(app, "staff", name="Neha Test", email="neha@demo-firm.test")
    gstin = make_gstin("27ZZZCB5678C1Z")
    rows = [
        GOOD,
        ["Demo Beta Infra Pvt Ltd", "Private Limited", "ZZZCB5678C", gstin, "beta@example.com", "", "neha test",
         "Monthly", "No", "Audit", ""],
        ["Demo Gamma Kumar", "", "ZZZPG1111H", "", "", "", "", "", "", "ITR-1/2", ""],   # type from PAN, no email
    ]
    assert upload(ready_client, xlsx_file(rows)).headers["Location"].endswith("/clients/import/map")

    # Column guesses: "Notes" is not recognised, the rest are.
    map_page = ready_client.get("/clients/import/map").get_data(as_text=True)
    assert '<option value="pan" selected>' in map_page and '<option value="assigned_staff" selected>' in map_page

    assert accept_mapping(ready_client).headers["Location"].endswith("/clients/import/preview")
    html = preview_html(ready_client)
    assert "Import 3 clients" in html
    assert "Type taken from the PAN: Individual" in html
    assert "No email address" in html
    assert run_sql(app, "SELECT COUNT(*) FROM clients")[0][0] == 0          # nothing saved before confirm

    ready_client.post("/clients/import/confirm", data={"csrf_token": CSRF})
    clients = {c["name"]: c for c in run_sql(app, "SELECT * FROM clients")}
    assert set(clients) == {"Demo Alpha Traders", "Demo Beta Infra Pvt Ltd", "Demo Gamma Kumar"}
    assert clients["Demo Beta Infra Pvt Ltd"]["type"] == "company"
    assert clients["Demo Beta Infra Pvt Ltd"]["assigned_user_id"] == staff_id
    assert clients["Demo Gamma Kumar"]["type"] == "individual"

    beta_rules = {r["name"] for r in run_sql(
        app, "SELECT r.name FROM client_compliances cc JOIN compliance_rules r ON r.id = cc.rule_id "
             "WHERE cc.client_id = ?", (clients["Demo Beta Infra Pvt Ltd"]["id"],))}
    assert beta_rules == {"GSTR-1 (monthly)", "GSTR-3B (monthly)", "GSTR-9 annual return", "ITR - audit cases"}
    assert list(Path(app.config["UPLOAD_FOLDER"]).iterdir()) == []         # upload and job file both gone
    assert run_sql(app, "SELECT COUNT(*) FROM audit_log WHERE action = 'import'")[0][0] == 1


def test_word_import(ready_client, app):
    upload(ready_client, docx_file([GOOD]), "clients.docx")
    accept_mapping(ready_client)
    ready_client.post("/clients/import/confirm", data={"csrf_token": CSRF})
    assert run_sql(app, "SELECT name FROM clients")[0]["name"] == "Demo Alpha Traders"


def test_problems_are_flagged_and_skipped(ready_client, app):
    run_sql(app, "INSERT INTO clients (name, type, pan) VALUES ('Demo Existing', 'firm', 'ZZZFE7777E')")
    rows = [
        GOOD,
        ["Demo Bad PAN", "Firm", "ZZZF123", "", "x@example.com", "", "", "", "", "", ""],
        ["Demo Copy In File", "Firm", "ZZZFA1234B", "", "y@example.com", "", "", "", "", "", ""],
        ["Demo Copy In DB", "Firm", "ZZZFE7777E", "", "z@example.com", "", "", "", "", "", ""],
        ["Demo Wrong GST", "Firm", "ZZZFW2222W", "", "w@example.com", "", "", "Yearly", "", "", ""],
        ["Demo Strange Type", "Society", "", "", "s@example.com", "", "", "", "", "", ""],
        ["Demo Unknown Staff", "Firm", "ZZZFU3333U", "", "u@example.com", "", "Nobody", "", "", "", ""],
    ]
    upload(ready_client, xlsx_file(rows))
    accept_mapping(ready_client)
    html = preview_html(ready_client)
    assert "PAN &#39;ZZZF123&#39; is not valid" in html
    assert "already used by &#39;row 2 of this file&#39;" in html
    assert "already used by &#39;Demo Existing&#39;" in html
    assert "GST should be Monthly, QRMP or blank" in html
    assert "Unknown type &#39;Society&#39;" in html
    assert "Staff &#39;Nobody&#39; not found" in html
    assert "Import 2 clients (skip 5)" in html

    ready_client.post("/clients/import/confirm", data={"csrf_token": CSRF})
    names = {r["name"] for r in run_sql(app, "SELECT name FROM clients")}
    assert names == {"Demo Existing", "Demo Alpha Traders", "Demo Unknown Staff"}


def test_default_type_for_rows_without_one(ready_client, app):
    upload(ready_client, xlsx_file([["Demo No Type", "", "", "", "n@example.com", "", "", "", "", "", ""]]))
    accept_mapping(ready_client)
    assert "Type is missing" in preview_html(ready_client)
    accept_mapping(ready_client, default_type="firm")
    assert "Import 1 client" in preview_html(ready_client)


def test_mapping_needs_a_name_column(ready_client):
    upload(ready_client, xlsx_file([GOOD]))
    response = ready_client.post("/clients/import/map", data={"csrf_token": CSRF, "col_2": "pan"})
    assert "Choose which column holds the client name" in response.get_data(as_text=True)


def test_cancel_deletes_the_job(ready_client, app):
    upload(ready_client, xlsx_file([GOOD]))
    assert len(list(Path(app.config["UPLOAD_FOLDER"]).iterdir())) == 1      # only the job file
    ready_client.post("/clients/import/cancel", data={"csrf_token": CSRF})
    assert list(Path(app.config["UPLOAD_FOLDER"]).iterdir()) == []
    assert run_sql(app, "SELECT COUNT(*) FROM clients")[0][0] == 0


def test_wrong_file_type_and_empty_file(ready_client):
    response = upload(ready_client, io.BytesIO(b"a,b"), "clients.csv")
    assert "/clients/import" in response.headers["Location"]
    response = ready_client.post("/clients/import/upload",
                                 data={"csrf_token": CSRF, "file": (xlsx_file([]), "empty.xlsx")},
                                 content_type="multipart/form-data", follow_redirects=True)
    assert "at least one client row" in response.get_data(as_text=True)


def test_staff_cannot_import(app, client, login_as):
    login_as("staff")
    assert client.get("/clients/import").status_code == 403
    assert upload(client, xlsx_file([GOOD])).status_code == 403


# ---------------------------------------------------------------- the dummy file

def test_dummy_file_gives_25_good_rows_and_flags_the_problems(ready_client, app, tmp_path):
    path = make_dummy_clients.write_workbook(tmp_path / "dummy.xlsx")
    upload(ready_client, io.BytesIO(path.read_bytes()), "dummy.xlsx")
    accept_mapping(ready_client)
    html = preview_html(ready_client)
    # 25 good rows + the "no email" row are importable; bad PAN, duplicate and wrong GSTIN are skipped.
    assert "Import 26 clients (skip 3)" in html
    ready_client.post("/clients/import/confirm", data={"csrf_token": CSRF})
    pans = [r["pan"] for r in run_sql(app, "SELECT pan FROM clients")]
    assert len(pans) == 26 and all(p.startswith("ZZZ") for p in pans)


def test_dummy_file_clean_option():
    rows = make_dummy_clients.build_rows(clean=True)
    assert len(rows) == 25 and all(r[0].startswith("Demo ") for r in rows)

"""Navigation, DTAA by country, links between tabs, checklist, reports and sample coverage."""
import re
import sys
from decimal import Decimal

import pytest
from conftest import ROOT
from docx import Document
from PyQt6.QtWidgets import QLabel, QPushButton, QTabWidget
from test_ui import qapp, ui  # noqa: F401  (fixtures)
from test_ui import select_case

import NRI_TaxDesk as app

sys.path.insert(0, str(ROOT / "tools"))
import make_sample_data as samples  # noqa: E402

CASE_PAGES = {"Residential Status", "Income Details", "DTAA Analysis", "Foreign Tax Credit",
              "Tax Computation", "Reports"}


def tab_names(widget):
    tabs = widget.findChildren(QTabWidget)
    return [tabs[0].tabText(i) for i in range(tabs[0].count())] if tabs else []


def test_requested_screens_are_removed_and_merged(ui):  # noqa: F811
    window, recorder = ui
    names = [n for n, _ in window.PAGES]
    for gone in ("Tax Cases", "Capital Gains", "TDS Analysis"):
        assert gone not in names
    assert tab_names(window.pages["Client Master"]) == []        # no Tax Cases tab any more
    assert "Capital Gains" in tab_names(window.pages["Income Details"])
    assert {"Checklist", "TDS and Withholding"} <= set(tab_names(window.pages["Tax Computation"]))
    assert {"Case analysis", "Treaty articles"} <= set(tab_names(window.pages["DTAA Analysis"]))
    settings = window.pages["Settings"]
    assert not any("Audit" in label.text() for label in settings.findChildren(QLabel))
    window.goto("Upload & Check")
    texts = {b.text() for b in window.pages["Upload & Check"].findChildren(QPushButton)}
    assert "Upload file and check..." in texts
    assert not [t for t in texts if "demo file" in t.lower() or "blank" in t.lower()]


def test_active_case_selector_only_on_screens_that_use_it(ui):  # noqa: F811
    window, recorder = ui
    for name, _ in window.PAGES:
        window.goto(name)
        assert window.case_box.isVisible() == (name in CASE_PAGES), name
        assert window.case_label.isVisible() == (name in CASE_PAGES), name


def test_added_year_becomes_the_active_year(ui, monkeypatch):  # noqa: F811
    window, recorder = ui
    client = window.service.save("client", {"client_code": "NEW-1", "name": "New Person",
                                            "country_of_residence": "Qatar"})
    window.goto("Client Master")
    page = window.pages["Client Master"]
    page.panel.record_id = client
    monkeypatch.setattr(app.QDialog, "exec", lambda self: app.QDialog.DialogCode.Accepted)
    page.add_year()
    assert recorder.errors == []
    case = next(c for c in window.service.case_list() if c["client_code"] == "NEW-1")
    assert window.case_id == case["id"] and case["financial_year"] == "2025-26"
    assert window.current_page() is window.pages["Residential Status"]
    assert window.case_box.currentText() == "NEW-1 | New Person | FY 2025-26"


def test_remove_year_deletes_its_records(ui):  # noqa: F811
    window, recorder = ui
    case_id = select_case(window, "DEMO-003")
    assert window.service.list("salary", case_id) or window.service.list("other", case_id)
    window.remove_year()
    assert recorder.errors == [] and window.case_id != case_id
    assert not window.service.db.one("SELECT id FROM tax_cases WHERE id = ?", (case_id,))
    assert not window.service.db.one("SELECT id FROM tds_records WHERE case_id = ?", (case_id,))


def test_dtaa_tab_follows_the_nris_country(ui, tmp_path):  # noqa: F811
    window, recorder = ui
    select_case(window, "DEMO-003")                              # resides in Singapore
    window.goto("DTAA Analysis")
    page = window.pages["DTAA Analysis"]
    assert "Singapore" in page.country_note.text()
    grid = page.articles.grid
    assert {grid.item(r, 0).text() for r in range(grid.rowCount())} == {"Singapore"}
    assert grid.rowCount() == len(window.service.treaty_articles("Singapore")) >= 8
    page.show_all.setChecked(True)
    assert grid.rowCount() > 40
    page.show_all.setChecked(False)
    page.articles.new_record()
    assert page.articles.form.widgets["country"].currentText() == "Singapore"
    assert page.articles.form.widgets["status"].currentText() == "UNVERIFIED"   # defaults kept


def article_file(path, *blocks):
    document = Document()
    for pairs in blocks:
        table = document.add_table(rows=len(pairs), cols=2)
        for r, (label, value) in enumerate(pairs):
            table.cell(r, 0).text, table.cell(r, 1).text = label, value
        document.add_paragraph("")
    document.save(str(path))
    return path


def test_upload_of_treaty_articles_uses_the_nris_country(ui, tmp_path, monkeypatch):  # noqa: F811
    window, recorder = ui
    select_case(window, "DEMO-003")
    window.goto("DTAA Analysis")
    page = window.pages["DTAA Analysis"]
    old = next(a for a in window.service.treaty_articles("Singapore") if a["category"] == "Other")
    window.service.delete("treaty", old["id"])
    path = article_file(
        tmp_path / "a.docx",
        [("Record type", "Treaty Master"), ("Income category", "Other"),
         ("Article", "Art. 21 (sample)"), ("Treaty rate %", "10")],
        [("Record type", "Treaty Master"), ("Country", "Qatar"), ("Income category", "Other"),
         ("Article", "Art. X")])
    recorder.confirm = False                                     # do not import other countries
    rows, ignored = page.articles.read_upload(str(path))
    assert [r.values["country"] for r in rows] == ["Singapore"]
    seen = []

    def accept(dialog):
        seen.append(dialog)
        dialog.commit()
        return 0

    monkeypatch.setattr(app.ImportDialog, "exec", accept)
    page.articles.import_path(str(path))
    assert seen[0].imported == 1 and recorder.errors == []
    assert any(a["article"] == "Art. 21 (sample)"
               for a in window.service.treaty_articles("Singapore"))
    assert not any(a["article"] == "Art. X" for a in window.service.treaty_articles("Qatar"))
    recorder.confirm = True                                      # now accept the other country
    rows, _ = page.articles.read_upload(str(path))
    assert sorted(r.values["country"] for r in rows) == ["Qatar", "Singapore"]


def test_add_all_articles_for_the_nris_country(ui):  # noqa: F811
    window, recorder = ui
    case_id = select_case(window, "DEMO-005")                    # United States
    before = window.service.compute(case_id)["net_payable"]
    have = len(window.service.list("dtaa", case_id))
    assert window.service.dtaa_add_all(case_id) == len(DTAA_CATEGORIES) - have
    assert window.service.dtaa_add_all(case_id) == 0
    assert window.service.compute(case_id)["net_payable"] == before    # no claim without consent
    window.goto("DTAA Analysis")
    window.pages["DTAA Analysis"].add_all_articles()
    assert recorder.errors == []


DTAA_CATEGORIES = app.DTAA_CATEGORIES


def test_withholding_picks_up_treaty_country_rate_and_documents(service, build):
    case = build()                                                # resides in Singapore
    service.save("treaty", {"country": "Singapore", "category": "Interest", "rate": "15"}) \
        if not service.treaty_for("Singapore", "Interest") else None
    case.add("dtaa", country="Singapore", category="Interest", treaty_rate="15", trc="Yes",
             form10f="Yes", no_pe="Yes", conditions_met="Yes", apply_benefit="No")
    case.add("withholding", payer="Bank", payment_nature="NRO interest", gross_payment="100000",
             chargeable="Yes")
    [record] = service.list("withholding", case.case_id)
    assert (record["dtaa_country"], record["treaty_rate"]) == ("Singapore", "15")
    assert (record["trc"], record["form10f"], record["no_pe"]) == ("Yes", "Yes", "Yes")
    assert record["analysed_rate"] == "15" and "filled" in record["analysis"]
    assert record["tds_amount"] == "15000.00"


def test_withholding_can_become_a_tds_credit_once(service, build):
    case = build()
    case.add("withholding", payer="Tenant", payment_nature="Rent", gross_payment="100000",
             chargeable="Yes")
    [record] = service.list("withholding", case.case_id)
    service.withholding_to_credit(record["id"])
    [credit] = service.list("tds", case.case_id)
    assert (credit["deductor"], credit["tax_amount"]) == ("Tenant", "31200.00")
    with pytest.raises(app.AppError, match="already recorded"):
        service.withholding_to_credit(record["id"])
    case.add("withholding", payer="Someone", payment_nature="Salary", gross_payment="100000",
             chargeable="Yes")
    review = next(r for r in service.list("withholding", case.case_id) if r["payer"] == "Someone")
    with pytest.raises(app.AppError, match="no TDS amount"):
        service.withholding_to_credit(review["id"])


def test_foreign_tax_line_takes_the_treaty_cap(service, build):
    case = build(status="ROR")
    case.add("ftc", country="United States", income_nature="Dividend from US company",
             income_inr="100000", foreign_tax_inr="30000", dtaa_available="Yes")
    [row] = service.list("ftc", case.case_id)
    assert row["treaty_rate"] == "25"


def test_checklist_links_the_tabs(demo, build):
    for case in demo.case_list():
        levels = {c["level"] for c in demo.case_checklist(case["id"])}
        assert "ACTION" not in levels, (case["client_code"], case["financial_year"])
    case_id = next(c["id"] for c in demo.case_list() if c["client_code"] == "DEMO-005")
    text = " | ".join(c["message"] for c in demo.case_checklist(case_id))
    assert "Demo Bank Ltd" in text and "differs from the credit" in text
    empty = build(status=None)
    items = empty.service.case_checklist(empty.case_id)
    assert {c["level"] for c in items} >= {"ACTION", "CHECK"}
    nr = build()
    nr.interest(1000)
    nr.add("ftc", country="Canada", income_nature="x", income_inr="100", foreign_tax_inr="10")
    assert any("non-resident" in c["message"] for c in nr.service.case_checklist(nr.case_id))


def test_report_carries_the_linked_tabs(demo, tmp_path):
    from pypdf import PdfReader
    case = next(c for c in demo.case_list() if c["client_code"] == "DEMO-005")
    reports = app.ReportService(demo)
    model = reports.build(case["id"])
    html = app.ReportService.to_html(model)
    for needle in ("Treaty articles: India - United States", "Supporting documents",
                   "Data checks across the tabs", "Beneficial ownership"):
        assert needle in html, needle
    pdf = reports.to_pdf(model, tmp_path / "r.pdf")
    text = "\n".join(p.extract_text() for p in PdfReader(str(pdf)).pages)
    assert "Treaty articles: India - United States" in text and "Data checks" in text


# -- sample data covers every tab, systematically ----------------------------------------------
@pytest.fixture
def sample_db(service):
    data = app.demo_rows()
    for key, rows in samples.extra_rows().items():
        data[key] = data[key] + rows
    workbook = app.write_template(ROOT.parent / f"_cover_{id(service)}.xlsx", app.UPLOAD_KEYS,
                                  data, [*app.DEMO_EXPECTED, *[
                                      (c, fy, ti, float(tax), net)
                                      for c, fy, ti, tax, net in samples.EXTRA_EXPECTED]])
    try:
        uploader = app.UploadService(service)
        outcome = uploader.run(*uploader.read(workbook))
    finally:
        workbook.unlink(missing_ok=True)
    return service, outcome


def test_every_case_has_records_on_every_relevant_tab(sample_db):
    service, outcome = sample_db
    assert [r["check"] for r in outcome["results"]] == ["MATCHES expected"] * 11
    assert outcome["problems"] == []
    for case in service.case_list():
        label = (case["client_code"], case["financial_year"])
        counts = {k: len(service.list(k, case["id"])) for k in
                  ("history", "document", "tds", "withholding", "dtaa", "ftc")}
        assert service.profile(case["id"]), label
        assert counts["history"] == 10 and counts["document"] >= 2 and counts["tds"] >= 1, label
        assert sum(len(service.list(k, case["id"])) for k in app.INCOME_KEYS) >= 1, label
        status = service.residency(case["id"])["effective"]
        if status == "NR":
            assert counts["dtaa"] >= 1 and counts["withholding"] >= 1, label
        assert "ACTION" not in {c["level"] for c in service.case_checklist(case["id"])}, label
    assert len(service.treaty_articles("Qatar")) == len(app.DTAA_CATEGORIES)
    for country in samples.app.SAMPLE_TREATY_COUNTRIES:
        assert len(service.treaty_articles(country)) == len(app.DTAA_CATEGORIES), country


def test_uploaded_demo_and_sample_clients_can_be_removed_as_demo(sample_db):
    service, _ = sample_db
    assert service.dashboard()["demo_clients"] == 9
    assert app.DemoService(service).remove() == 9
    assert service.list("client") == []
    assert re.search("DEMO", "(DEMO)")

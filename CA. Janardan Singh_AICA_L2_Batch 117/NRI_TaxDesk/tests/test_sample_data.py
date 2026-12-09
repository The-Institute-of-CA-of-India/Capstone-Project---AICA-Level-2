"""The hand-test files behave as HOW_TO_TEST.docx says, driven through the real screens."""
from decimal import Decimal

import pytest
from conftest import ROOT
from test_ui import qapp, ui  # noqa: F401  (fixtures)

import NRI_TaxDesk as app

import sys
sys.path.insert(0, str(ROOT / "tools"))
import make_sample_data as samples  # noqa: E402


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    return samples.build(tmp_path_factory.mktemp("Sample_Data"))


def empty(window):
    app.DemoService(window.service).remove()
    window.reload_cases()


def test_all_cases_file_matches_every_hand_worked_figure(ui, folder):  # noqa: F811
    window, recorder = ui
    empty(window)
    window.goto("Upload & Check")
    page = window.pages["Upload & Check"]
    page.process(str(folder / "1_Upload_and_Check" / "Sample_All_Cases.xlsx"))
    assert recorder.errors == []
    checks = [page.grid.item(r, 7).text() for r in range(page.grid.rowCount())]
    assert checks == ["MATCHES expected"] * 11, (checks, page.log.toPlainText())
    assert "0 with errors" in page.message.text()


PANEL_PAGE = {"client": "Client Master", "history": "Residential Status",
              "salary": "Income Details",
              "house": "Income Details", "business": "Income Details",
              "other": "Income Details", "deduction": "Income Details",
              "document": "Income Details", "capital_gain": "Income Details",
              "dtaa": "DTAA Analysis", "ftc": "Foreign Tax Credit", "tds": "Tax Computation",
              "withholding": "Tax Computation", "treaty": "DTAA Analysis", "rule": "Tax Rules"}


def accept_imports(monkeypatch, seen):
    def accept(dialog):
        seen.append(dialog)
        if dialog.summary["valid"]:
            dialog.commit()
        return 0

    monkeypatch.setattr(app.ImportDialog, "exec", accept)


def panel_for(window, key):
    window.goto(PANEL_PAGE[key])
    return next(p for p in window.pages[PANEL_PAGE[key]].editors() if p.key == key)


def test_tab_by_tab_files_give_the_stated_result(ui, folder, monkeypatch):  # noqa: F811
    window, recorder = ui
    empty(window)
    seen = []
    accept_imports(monkeypatch, seen)
    case_id = None
    for name, key, records, _ in samples.tab_files():
        path = str(folder / "2_Tab_by_Tab" / name)
        if key == "profile":
            window.goto("Residential Status")
            window.pages["Residential Status"].fill_facts(path)
            window.pages["Residential Status"].save_facts()
        else:
            panel_for(window, key).import_path(path)
            assert seen[-1].imported == len(records), (name, [r.errors for r in seen[-1].rows])
        assert recorder.errors == [], name
        if key == "client":                  # the 'Add year' step that replaced file 02
            client = window.service.list("client")[0]
            case_id = window.service.add_year(client["id"], samples.FY)
            window.set_case(case_id)
    result = window.service.compute(case_id)
    assert result["residential_status"] == "NR"
    assert {k: result[k] for k in samples.TAB_EXPECTED} == {
        k: Decimal(v) for k, v in samples.TAB_EXPECTED.items()}
    assert not result["provisional"]


def test_error_files_report_what_the_guide_says(ui, folder, monkeypatch):  # noqa: F811
    window, recorder = ui
    seen = []
    accept_imports(monkeypatch, seen)
    errors = folder / "3_Error_Tests"
    panel_for(window, "client").import_path(str(errors / "E1_Client_rows_with_errors.xlsx"))
    messages = " | ".join(e for r in seen[-1].rows for e in r.errors)
    assert seen[-1].imported == 1, messages
    for needle in ("Client name is required", "PAN", "date", "Duplicate"):
        assert needle in messages, needle
    window.set_case(window.service.case_list()[0]["id"])
    panel = panel_for(window, "other")
    path = str(errors / "E2_Other_Sources_negative_and_unknown_column.docx")
    rows, ignored = panel.read_upload(path)
    assert ignored == ["Broker remarks"]
    panel.import_path(path)
    assert "negative" in seen[-1].rows[0].errors[0] and seen[-1].imported == 0
    panel.import_path(str(errors / "E3_Scanned_image.pdf"))
    assert "scanned image" in recorder.errors[-1][1]

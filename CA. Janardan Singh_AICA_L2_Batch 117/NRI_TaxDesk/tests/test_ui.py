"""User interface behaviour, run with Qt's offscreen platform.

Modal dialogs are replaced by recorders so that every control can be exercised.
"""
from decimal import Decimal

import pytest
from PyQt6.QtWidgets import (QApplication, QDialog, QFileDialog, QInputDialog, QPushButton,
                             QTabWidget)

import NRI_TaxDesk as app


@pytest.fixture(scope="session")
def qapp():
    application = QApplication.instance() or QApplication([])
    application.setStyleSheet(app.STYLE)
    return application


class Recorder:
    def __init__(self, monkeypatch, tmp_path):
        self.errors, self.infos, self.exit_prompts = [], [], 0
        self.confirm, self.unsaved, self.exit, self.location = True, "discard", "no", ""
        patch = monkeypatch.setattr
        patch(app.Dialogs, "error", lambda p, m, t="": self.errors.append((t, m)))
        patch(app.Dialogs, "info", lambda p, m, t="": self.infos.append(m))
        patch(app.Dialogs, "confirm", lambda p, m, t="": self.confirm)
        patch(app.Dialogs, "unsaved", lambda p: self.unsaved)
        patch(app.Dialogs, "exit_choice", self._exit)
        patch(app.Dialogs, "backup_location", lambda p, d: self.location)
        patch(QDialog, "exec", lambda dialog: 0)
        # Print dialogs are native on Windows and do not inherit the patch above.
        for native in (app.QPageSetupDialog, app.QPrintDialog, app.QPrintPreviewDialog):
            patch(native, "exec", lambda dialog: 0)
        counter = iter(range(10000))
        patch(QFileDialog, "getSaveFileName", lambda *a, **k: (
            str(tmp_path / f"out{next(counter)}{'.pdf' if 'PDF' in str(a) else '.xlsx'}"), ""))
        patch(QFileDialog, "getOpenFileName", lambda *a, **k: ("", ""))
        patch(QInputDialog, "getItem", lambda *a, **k: ("2026-27", False))
        patch(app.QDesktopServices, "openUrl", lambda url: True)

    def _exit(self, parent):
        self.exit_prompts += 1
        return self.exit

    def unexpected(self):
        return [m for t, m in self.errors if t == "Error" or "Unexpected" in m]


@pytest.fixture
def ui(qapp, demo, monkeypatch, tmp_path):
    recorder = Recorder(monkeypatch, tmp_path)
    window = app.MainWindow(demo)
    window.show()
    yield window, recorder
    for page in window.pages.values():
        for worker in getattr(page, "workers", []):
            worker.wait(10000)
    window._closing = True
    window.close()


def select_case(window, code, fy="2025-26"):
    case = next(c for c in window.service.case_list()
                if c["client_code"] == code and c["financial_year"] == fy)
    window.set_case(case["id"])
    return case["id"]


def test_navigation_lists_all_modules_and_opens_on_upload_and_check(ui):
    window, recorder = ui
    assert [window.nav.item(i).text() for i in range(window.nav.count())] == [
        "Upload & Check", "Client Master", "Residential Status", "Income Details",
        "DTAA Analysis", "Foreign Tax Credit", "Tax Computation", "Reports", "Tax Rules",
        "Backup and Restore", "Settings"]
    assert "Dashboard" not in window.pages
    assert window.current_page() is window.pages["Upload & Check"]
    assert window.service.dashboard()["clients"] == 5        # figures remain available to code


def test_every_button_on_every_page_runs_without_unexpected_errors(ui):
    window, recorder = ui
    recorder.confirm = False        # destructive prompts answered "No"
    recorder.location = None
    for code in ("DEMO-003", "DEMO-004", "DEMO-005"):
        for name, _ in window.PAGES:
            select_case(window, code)
            assert window.goto(name), name
            page = window.pages[name]
            for tabs in page.findChildren(QTabWidget):
                for index in range(tabs.count()):
                    tabs.setCurrentIndex(index)
            for panel in page.editors():
                if panel.grid.rowCount():
                    panel.grid.selectRow(0)
            clicked = 0
            for widget in page.findChildren(QPushButton):
                if widget.isEnabled():
                    widget.click()
                    clicked += 1
            QApplication.processEvents()
            assert recorder.unexpected() == [], f"{code} {name}"
            assert clicked, name
    assert len(window.service.list("client")) == 5


def test_client_crud_search_filter_sort(ui):
    window, recorder = ui
    window.goto("Client Master")
    panel = window.pages["Client Master"].panel
    panel.new_record()
    panel.save_record()
    assert "required" in recorder.errors[-1][1]
    for name, value in (("client_code", "UI-1"), ("name", "Zed Person"),
                        ("dob", "15-08-1980")):
        panel.form.widgets[name].setText(value)
    panel.form.widgets["country_of_residence"].setCurrentText("Qatar")
    new_id = panel.save_record()
    assert window.service.get("client", new_id)["dob"] == "1980-08-15"
    assert panel.btn_save.text() == "Update"
    panel.form.widgets["name"].setText("Zed Renamed")
    panel.save_record()
    assert window.service.get("client", new_id)["name"] == "Zed Renamed"
    panel.search.setText("renamed")
    assert panel.grid.rowCount() == 1
    panel.search.setText("")
    panel.filter_field.setCurrentIndex(panel.filter_field.findData("classification"))
    panel.filter_value.setCurrentText("Individual - Returning NRI")
    assert panel.grid.rowCount() == 1
    panel.filter_field.setCurrentIndex(0)
    panel.grid.sortItems(1)
    names = [panel.grid.item(r, 1).text() for r in range(panel.grid.rowCount())]
    assert names == sorted(names, key=str.lower)
    panel.grid.select_id(new_id)
    recorder.confirm = False
    panel.delete_record()
    assert len(window.service.list("client")) == 6
    recorder.confirm = True
    panel.delete_record()
    assert len(window.service.list("client")) == 5


def test_unsaved_changes_are_never_silently_discarded(ui):
    window, recorder = ui
    window.goto("Client Master")
    panel = window.pages["Client Master"].panel
    panel.grid.selectRow(0)
    panel.form.widgets["occupation"].setText("Changed")
    recorder.unsaved = "cancel"
    assert not window.goto("Reports")
    assert window.current_page() is window.pages["Client Master"]
    assert panel.form.widgets["occupation"].text() == "Changed"
    record_id = panel.record_id
    recorder.unsaved = "save"
    assert window.goto("Reports")
    assert window.service.get("client", record_id)["occupation"] == "Changed"


def test_computation_screen_shows_expected_figures(ui):
    window, recorder = ui
    select_case(window, "DEMO-005")
    window.goto("Tax Computation")
    page = window.pages["Tax Computation"]
    page.compute()
    assert "1,05,150.00" in page.banner.text()
    page.compare()
    assert page.comparison.rowCount() == 5
    assert recorder.errors == []


def test_report_export_and_print(ui, tmp_path):
    window, recorder = ui
    select_case(window, "DEMO-003")
    window.goto("Reports")
    page = window.pages["Reports"]
    page.generate()
    assert "5,21,482.00" in page.preview.toPlainText()
    page.export_pdf()
    page.export_excel()
    for worker in page.workers:
        worker.wait(20000)
    QApplication.processEvents()
    assert len(list(tmp_path.glob("out*"))) == 2
    printer = app.QPrinter()
    printer.setOutputFormat(app.QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(tmp_path / "printed.pdf"))
    assert page.render_to_printer(printer, page.model()) >= 2
    assert (tmp_path / "printed.pdf").stat().st_size > 1000


def test_exit_prompt_cancel_no_yes_and_single_dialog(ui):
    window, recorder = ui
    recorder.exit = "cancel"
    assert not window.close() and window.isVisible()
    window._asking = True
    assert not window.close()
    assert recorder.exit_prompts == 1          # no second dialog while one is open
    window._asking = False
    recorder.exit, recorder.location = "yes", None
    assert not window.close()                  # backup cancelled: stay open
    recorder.location = ""
    assert window.close()
    assert list(window.service.paths.backup_dir.glob("NRI_TaxDesk_Backup_*.db"))


def test_exit_without_backup(ui):
    window, recorder = ui
    recorder.exit = "no"
    assert window.close()
    assert not list(window.service.paths.backup_dir.glob("*.db"))


def test_restore_from_ui_needs_confirmation(ui):
    window, recorder = ui
    snapshot = str(app.BackupService(window.service).backup())
    app.DemoService(window.service).remove()
    recorder.confirm = False
    assert not window.restore_from(snapshot)
    assert window.service.list("client") == []
    recorder.confirm = True
    assert window.restore_from(snapshot)
    assert len(window.service.list("client")) == 5
    assert window.case_box.count() == 8


def test_import_dialog_preview_correct_and_import(ui, tmp_path):
    window, recorder = ui
    path = app.write_template(tmp_path / "c.xlsx", ("client",), {"client": [
        {"client_code": "IMP-1", "name": "", "citizenship": "Indian Citizen",
         "nationality": "Indian", "country_of_residence": "Qatar",
         "classification": "Individual - NRI"}]})
    dialog = app.ImportDialog(window, window.service, str(path))
    assert dialog.summary["invalid"] == 1
    column = next(c for c in range(dialog.grid.columnCount())
                  if dialog.grid.horizontalHeaderItem(c).text() == "name")
    dialog.grid.item(0, column).setText("Corrected")
    dialog.commit()
    assert dialog.imported == 1
    assert "Imported: 1" in recorder.infos[-1]


def test_residency_page_and_withholding_preview(ui):
    window, recorder = ui
    select_case(window, "DEMO-004")
    window.goto("Residential Status")
    assert "Ordinarily Resident" in window.pages["Residential Status"].conclusion.text()
    select_case(window, "DEMO-002")
    window.goto("Tax Computation")
    page = window.pages["Tax Computation"].payments
    page.withholding.grid.selectRow(0)
    page.preview()
    assert "31.20" in page.output.toPlainText()
    assert Decimal("31.20") > 0 and recorder.errors == []


def test_client_master_has_no_tax_cases_tab_and_a_working_add_year_button(ui):
    window, recorder = ui
    window.goto("Client Master")
    page = window.pages["Client Master"]
    assert not page.findChildren(app.QTabWidget)
    texts = {b.text() for b in page.panel.findChildren(QPushButton)}
    assert "Add financial year" in texts and "View tax cases" not in texts
    page.panel.record_id = None
    page.add_year()
    assert any("Select a client" in m for _, m in recorder.errors)


def upload_page(window, recorder, path):
    window.goto("Upload & Check")
    page = window.pages["Upload & Check"]
    page.process(str(path))
    assert recorder.errors == []
    return page


def column(page, index):
    return [page.grid.item(r, index).text() for r in range(page.grid.rowCount())]


def test_upload_demo_file_into_empty_app_and_check(ui, tmp_path):
    window, recorder = ui
    app.DemoService(window.service).remove()
    window.reload_cases()
    path = app.write_demo_upload(tmp_path / "demo.xlsx")
    page = upload_page(window, recorder, path)
    assert column(page, 7) == ["MATCHES expected"] * 7
    assert "7 of 7 case(s) match" in page.message.text()
    assert len(window.service.list("client")) == 5
    assert window.case_box.count() == 8
    page.grid.selectRow(0)
    page.open_selected()
    assert window.current_page() is window.pages["Tax Computation"]


def test_upload_again_keeps_data_and_still_shows_results(ui, tmp_path):
    window, recorder = ui                       # demo records already loaded
    page = upload_page(window, recorder, app.write_demo_upload(tmp_path / "demo.xlsx"))
    total = sum(len(v) for v in app.demo_rows().values())
    assert f"0 row(s) imported, {total} already present, 0 with errors" in page.message.text()
    assert column(page, 7) == ["MATCHES expected"] * 7


def test_upload_shows_effect_of_an_edited_amount(ui, tmp_path):
    from openpyxl import load_workbook
    window, recorder = ui
    app.DemoService(window.service).remove()
    path = app.write_demo_upload(tmp_path / "demo.xlsx")
    book = load_workbook(path)
    sheet = book["Salary"]
    headings = [c.value for c in sheet[1]]
    for row in range(2, sheet.max_row + 1):
        for name in ("Salary due", "Salary received"):
            cell = sheet.cell(row, headings.index(name) + 1)
            cell.value = cell.value + 100000
    book.save(path)
    page = upload_page(window, recorder, path)
    assert sum(t.startswith("DIFFERS") for t in column(page, 7)) == 3   # three salary cases


def test_wrong_file_gives_a_clear_message(ui):
    from conftest import FULL_DEMO
    window, recorder = ui
    window.goto("Upload & Check")
    window.pages["Upload & Check"].process(
        str(FULL_DEMO / "Expected_Tax_Computations.xlsx"))
    assert "not an upload file" in recorder.errors[-1][1]


# -- per-tab upload and selection ---------------------------------------------------
def all_panels(window):
    return [(name, panel) for name, _ in window.PAGES for panel in window.pages[name].editors()]


def test_every_data_tab_has_upload_manual_entry_and_selection(ui):
    window, recorder = ui
    panels = all_panels(window)
    assert {p.key for _, p in panels} == {
        "client", "history", "salary", "house", "business", "other",
        "deduction", "document", "capital_gain", "dtaa", "treaty", "ftc", "withholding",
        "tds", "rule"}
    for _, panel in panels:
        texts = {b.text() for b in panel.findChildren(QPushButton)}
        assert {"New", "Save", "Template...", "Select", "Select All",
                "Unselect All"} <= texts, panel.key
        assert any(t.startswith("Upload") and "Word" in t for t in texts), panel.key


@pytest.mark.parametrize("suffix", ["xlsx", "docx", "pdf"])
def test_upload_into_a_tab(ui, tmp_path, monkeypatch, suffix):
    window, recorder = ui
    case_id = select_case(window, "DEMO-004")
    window.goto("Income Details")
    panel = next(p for p in window.pages["Income Details"].editors() if p.key == "house")
    before = len(window.service.list("house", case_id))
    path = app.write_entry_template(tmp_path / f"h.{suffix}", "house",
                                    app.example_record("house"))

    def accept(dialog):
        if isinstance(dialog, app.ImportDialog):
            dialog.commit()
        return 0

    monkeypatch.setattr(app.ImportDialog, "exec", accept)
    panel.import_path(str(path))
    assert recorder.errors == []
    assert len(window.service.list("house", case_id)) == before + 1
    assert panel.grid.rowCount() == before + 1


def test_select_select_all_and_bulk_delete(ui):
    window, recorder = ui
    window.goto("Client Master")
    panel = window.pages["Client Master"].panel
    panel.grid.selectRow(1)
    panel.selection.btn_select.click()
    assert len(panel.grid.checked_ids()) == 1
    panel.selection.btn_all.click()
    assert len(panel.grid.checked_ids()) == 5
    assert panel.selection.count.text() == "5 selected"
    panel.grid.sortItems(1)
    assert len(panel.grid.checked_ids()) == 5             # ticks survive sorting
    panel.selection.btn_none.click()
    assert panel.grid.checked_ids() == []
    panel.grid.set_checked([0, 1], True)
    chosen = panel.grid.checked_ids()
    recorder.confirm = False
    panel.delete_record()
    assert len(window.service.list("client")) == 5
    recorder.confirm = True
    panel.delete_record()
    remaining = {c["id"] for c in window.service.list("client")}
    assert len(remaining) == 3 and not remaining & set(chosen)
    assert list(window.service.paths.backup_dir.glob("*_before_delete*.db"))


def test_bulk_delete_is_all_or_nothing(ui):
    window, recorder = ui
    clients = window.service.list("client")
    with pytest.raises(app.AppError):
        window.service.delete_many("client", [clients[0]["id"], 999999])
    assert len(window.service.list("client")) == len(clients)


def test_export_selected_rows_and_schedules(ui, tmp_path):
    from openpyxl import load_workbook
    window, recorder = ui
    window.goto("Client Master")
    panel = window.pages["Client Master"].panel
    panel.grid.set_checked([0, 2], True)
    panel.selection.export_selected()
    [path] = tmp_path.glob("out*.xlsx")
    assert load_workbook(path).active.max_row == 3
    select_case(window, "DEMO-003")
    window.goto("Reports")
    page = window.pages["Reports"]
    assert page.ticked_sheets() == ()
    page.tick_all(True)
    assert len(page.ticked_sheets()) == 7
    page.export_schedule()
    for worker in page.workers:
        worker.wait(20000)
    assert len(list(tmp_path.glob("out*.xlsx"))) == 2


def test_residency_upload_fills_form_without_saving(ui, tmp_path):
    window, recorder = ui
    case_id = select_case(window, "DEMO-003")
    window.goto("Residential Status")
    page = window.pages["Residential Status"]
    record = {**app.example_record("profile"), "days_current": "77"}
    path = app.write_entry_template(tmp_path / "r.docx", "profile", record)
    page.fill_facts(str(path))
    assert page.form.widgets["days_current"].text() == "77"
    assert window.service.profile(case_id)["days_current"] != "77" and page.form.is_dirty()
    page.save_facts()
    assert window.service.profile(case_id)["days_current"] == "77"


# -- dates and years are picked, not typed ------------------------------------------------
def test_date_fields_are_calendar_pickers_and_years_are_dropdowns(ui):
    from PyQt6.QtWidgets import QComboBox, QLineEdit
    window, recorder = ui
    window.goto("Client Master")
    form = window.pages["Client Master"].panel.form
    dob = form.widgets["dob"]
    assert isinstance(dob, app.DateField) and not any(
        isinstance(w, QLineEdit) and w.parent() is dob for w in dob.children())
    assert dob.text() == ""
    dob.pick.click()                                        # 'Select date...' starts a picker
    assert dob.edit.calendarPopup() and dob.text() != ""
    dob.edit.setDate(app.QDate(1980, 8, 15))
    assert dob.text() == "15-08-1980" and form.is_dirty()
    dob.clear_button.click()
    assert dob.text() == ""
    form.set_values({"dob": "1979-02-03"})
    assert dob.text() == "03-02-1979" and not form.is_dirty()

    select_case(window, "DEMO-003")
    window.goto("Residential Status")
    history = window.pages["Residential Status"].history.form.widgets["fy"]
    assert isinstance(history, QComboBox) and not history.isEditable()
    assert history.findText("2024-25") >= 0 and history.findText("2010-11") >= 0


def test_every_date_and_year_field_in_every_form_is_a_picker(ui):
    from PyQt6.QtWidgets import QComboBox
    window, recorder = ui
    for name, _ in window.PAGES:
        for panel in window.pages[name].editors():
            for spec in panel.entity.fields:
                if not spec.form:
                    continue
                widget = panel.form.widgets[spec.name]
                if spec.kind == "date":
                    assert isinstance(widget, app.DateField), (panel.key, spec.name)
                if spec.name in ("fy", "financial_year"):
                    assert isinstance(widget, QComboBox), (panel.key, spec.name)

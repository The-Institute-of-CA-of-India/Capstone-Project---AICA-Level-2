"""Database layer, validation, relationships and persistence."""
import sqlite3

import pytest

import NRI_TaxDesk as app

CLIENT = {"client_code": "C1", "name": "Sample One", "country_of_residence": "Canada",
          "pan": "ABCPE1234F"}


def test_first_run_creates_folders_database_tables_and_masters(tmp_path):
    paths = app.AppPaths(tmp_path / "fresh")
    service = app.TaxDeskService(paths)
    assert service.first_run
    for folder in (paths.database_dir, paths.backup_dir, paths.reports_dir, paths.logs_dir):
        assert folder.is_dir()
    tables = {r["name"] for r in service.db.query(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert set(app.Database.REQUIRED_TABLES) <= tables
    assert service.db.one("PRAGMA user_version")["user_version"] == app.SCHEMA_VERSION
    assert len(service.list("rule")) == len(app.seed_rules())
    assert len(service.list("treaty")) == len(app.seed_treaties())
    assert service.list("client") == []  # demo data is never loaded silently
    assert service.db.integrity_errors() == []
    service.close()


def test_insert_edit_delete_and_persistence_after_restart(tmp_path):
    paths = app.AppPaths(tmp_path / "p")
    service = app.TaxDeskService(paths)
    client_id = service.save("client", CLIENT)
    service.save("client", {"occupation": "Pilot"}, client_id)
    service.close()
    again = app.TaxDeskService(paths)
    assert not again.first_run
    record = again.get("client", client_id)
    assert record["occupation"] == "Pilot" and record["name"] == "Sample One"
    assert len(again.list("rule")) == len(app.seed_rules())  # no duplicate seeding
    again.delete("client", client_id)
    assert again.list("client") == []
    again.close()


def test_search_is_literal_and_case_insensitive(service):
    service.save("client", CLIENT)
    service.save("client", {**CLIENT, "client_code": "C2", "name": "100% Other", "pan": ""})
    assert [c["client_code"] for c in service.list("client", search="sample")] == ["C1"]
    assert [c["client_code"] for c in service.list("client", search="100%")] == ["C2"]
    assert service.list("client", search="'; DROP TABLE clients;--") == []
    assert len(service.list("client")) == 2


@pytest.mark.parametrize("change, message", [
    ({"name": ""}, "Client name is required"),
    ({"pan": "123"}, "PAN must look like"),
    ({"dob": "31-02-2000"}, "not a valid date"),
    ({"dob": "2999-01-01"}, "future"),
    ({"email": "nobody"}, "Email"),
    ({"citizenship": "Martian"}, "is not one of"),
])
def test_client_validation(service, change, message):
    with pytest.raises(app.ValidationError, match=message):
        service.save("client", {**CLIENT, **change})
    assert service.list("client") == []


@pytest.mark.parametrize("amount", ["abc", "-5", "NaN", "1e20"])
def test_invalid_amounts_rejected(build, amount):
    case = build()
    with pytest.raises(app.ValidationError):
        case.interest(amount)


def test_duplicates_prevented(service):
    client_id = service.save("client", CLIENT)
    with pytest.raises(app.DuplicateError):
        service.save("client", {**CLIENT, "pan": ""})
    with pytest.raises(app.DuplicateError, match="PAN"):
        service.save("client", {**CLIENT, "client_code": "C9"})
    service.save("case", {"financial_year": "2025-26"}, parent_id=client_id)
    with pytest.raises(app.DuplicateError):
        service.save("case", {"financial_year": "2025-26"}, parent_id=client_id)


def test_transaction_rollback(service):
    with pytest.raises(RuntimeError):
        with service.db.transaction():
            service.save("client", CLIENT)
            raise RuntimeError("boom")
    assert service.list("client") == []


def test_foreign_keys_enforced_and_cascade(build, service):
    case = build()
    case.interest(1000, tds="100")
    with pytest.raises(sqlite3.IntegrityError):
        service.db.insert("tax_cases", {"client_id": 9999, "financial_year": "2025-26",
                                        "regime": "NEW", "status": "Draft",
                                        "created_at": "x", "updated_at": "x"})
    case.compute()
    service.delete("client", case.client_id)
    for table in ("tax_cases", "other_income_details", "tds_records", "tax_computations",
                  "taxpayer_profiles"):
        assert service.db.query(f"SELECT * FROM {table}") == [], table


def test_income_tds_field_stays_linked_to_credit_record(build, service):
    case = build()
    income = case.interest(1000, tds="100")
    [record] = service.list("tds", case.case_id)
    assert record["tax_amount"] == "100.00"
    service.save("tds", {"tax_amount": "150"}, record["id"])
    assert service.get("other", income)["tds"] == "150.00"
    service.save("other", {"tds": ""}, income)
    assert service.list("tds", case.case_id) == []
    service.save("other", {"tds": "10"}, income)
    service.delete("other", income)
    assert service.list("tds", case.case_id) == []


def test_audit_trail_does_not_store_pan(service):
    client_id = service.save("client", CLIENT)
    service.save("client", {"pan": "ZZZPE9999Z"}, client_id)
    text = str(service.db.query("SELECT * FROM audit_logs"))
    assert "ABCPE1234F" not in text and "ZZZPE9999Z" not in text
    assert "Changed: pan" in text


def test_migration_from_version_1_and_newer_schema_rejected(tmp_path):
    path = tmp_path / "old.db"
    db = app.Database(path).open()
    db.execute("DROP INDEX ix_audit_at")
    db.execute("PRAGMA user_version = 1")
    db.close()
    db = app.Database(path).open()
    assert db.one("SELECT name FROM sqlite_master WHERE name='ix_audit_at'")
    db.execute(f"PRAGMA user_version = {app.SCHEMA_VERSION + 1}")
    db.close()
    with pytest.raises(app.AppError, match="newer version"):
        app.Database(path).open()


def test_data_location_rules(tmp_path, monkeypatch):
    monkeypatch.delenv("NRI_TAXDESK_HOME", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert app.AppPaths().db_path == tmp_path / "NRI_TaxDesk" / "database" / "NRI_TaxDesk.db"
    assert app.AppPaths(portable=True).root.name == "NRI_TaxDesk_Data"
    monkeypatch.setattr(app.sys, "frozen", True, raising=False)
    monkeypatch.setattr(app.sys, "_MEIPASS", str(tmp_path / "_MEI123"), raising=False)
    assert app.AppPaths().root == tmp_path / "NRI_TaxDesk"  # never the temp bundle folder


def test_every_demo_year_still_reports(demo, tmp_path):
    reports = app.ReportService(demo)
    for case in demo.case_list():
        model = reports.build(case["id"])
        assert model["summary"]
        reports.to_pdf(model, tmp_path / "x.pdf")
        reports.to_excel(model, tmp_path / "x.xlsx")


def test_financial_year_link_is_created_automatically_and_has_no_tab_or_sheet(service):
    client_id = service.save("client", CLIENT)
    first = service.ensure_case(client_id, "2025-26")
    assert service.ensure_case(client_id, "2025-26") == first       # one link per year
    with pytest.raises(app.DuplicateError, match="already has FY"):
        service.add_year(client_id, "2025-26")
    with pytest.raises(app.ValidationError, match="Financial year"):
        service.ensure_case(client_id, "1999-00")
    assert app.ENTITIES["case"].hidden
    assert "case" not in app.UPLOAD_KEYS and "tax_cases" not in app.IMPORT_TEMPLATES
    sheets = {e.sheet for e in app.ENTITIES.values() if not e.hidden}
    assert "TaxCases" not in sheets
    service.remove_year(first)
    assert service.case_list() == []


def test_regime_dates_and_losses_live_on_residency_facts(build, service):
    case = build(regime="OLD", bf_stcl="1000", filing_date="2026-09-10")
    view = service.case_view(case.case_id)
    assert (view["regime"], view["bf_stcl"], view["filing_date"]) == (
        "OLD", "1000.00", "2026-09-10")
    assert service.compute(case.case_id)["regime"] == "OLD"
    for name in ("status", "working_papers", "remarks"):
        assert name not in app.ENTITIES["profile"].names


def test_data_from_version_1_3_1_keeps_its_regime_until_facts_are_saved(build, service):
    case = build()
    service.db.execute("UPDATE tax_cases SET regime = 'OLD' WHERE id = ?", (case.case_id,))
    service.db.execute("UPDATE taxpayer_profiles SET regime = '' WHERE case_id = ?",
                       (case.case_id,))
    assert service.compute(case.case_id)["regime"] == "OLD"
    service.save_profile(case.case_id, service.facts_values(case.case_id))
    assert service.compute(case.case_id)["regime"] == "OLD"

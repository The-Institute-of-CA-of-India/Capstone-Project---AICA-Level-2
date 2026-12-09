"""Backup and restore safety."""
import re
import sqlite3

import pytest

import NRI_TaxDesk as app


def names(service):
    return sorted(c["client_code"] for c in service.list("client"))


def test_default_and_custom_backup_names(demo, tmp_path):
    backups = app.BackupService(demo)
    default = backups.backup()
    custom = backups.backup(tmp_path / "my folder")
    assert default.parent == demo.paths.backup_dir
    assert custom.parent == tmp_path / "my folder"
    for path in (default, custom):
        assert re.fullmatch(r"NRI_TaxDesk_Backup_\d{8}_\d{6}(_\d+)?\.db", path.name)
        backups.validate(path)
    assert backups.backup() != default            # never overwrites an earlier backup


def test_restore_round_trip_with_pre_restore_backup(demo):
    backups = app.BackupService(demo)
    snapshot = backups.backup()
    demo.save("client", {"client_code": "AFTER", "name": "Later",
                         "country_of_residence": "Qatar"})
    safety = backups.restore(snapshot)
    assert "AFTER" not in names(demo) and len(names(demo)) == 5
    assert safety.name.endswith("_pre_restore.db") and safety.exists()
    assert demo.db.integrity_errors() == []
    backups.restore(safety)
    assert "AFTER" in names(demo)


def corrupt_files(tmp_path, good):
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"this is not a database" * 100)
    truncated = tmp_path / "truncated.db"
    truncated.write_bytes(good.read_bytes()[:6000])
    damaged = tmp_path / "damaged.db"
    data = bytearray(good.read_bytes())
    data[4096:20000] = b"\xAB" * len(data[4096:20000])
    damaged.write_bytes(data)
    other = tmp_path / "other.db"
    connection = sqlite3.connect(other)
    connection.execute("CREATE TABLE t(x)")
    connection.commit()
    connection.close()
    newer = tmp_path / "newer.db"
    newer.write_bytes(good.read_bytes())
    connection = sqlite3.connect(newer)
    connection.execute("PRAGMA user_version = 99")
    connection.commit()
    connection.close()
    return [junk, truncated, damaged, other, newer, tmp_path / "absent.db"]


def test_corrupt_and_incompatible_backups_rejected(demo, tmp_path):
    backups = app.BackupService(demo)
    good = backups.backup()
    before = names(demo)
    for bad in corrupt_files(tmp_path, good):
        with pytest.raises(app.AppError):
            backups.restore(bad)
        assert names(demo) == before, bad.name


def test_failed_replacement_keeps_current_data(demo, monkeypatch):
    backups = app.BackupService(demo)
    snapshot = backups.backup()
    demo.save("client", {"client_code": "KEEP", "name": "Keep me",
                         "country_of_residence": "Qatar"})
    real_replace = app.os.replace

    def failing(source, target):
        if str(source).endswith("restore_incoming.tmp"):
            raise PermissionError("file is locked")
        return real_replace(source, target)

    monkeypatch.setattr(app.os, "replace", failing)
    with pytest.raises(app.AppError, match="existing data was kept"):
        backups.restore(snapshot)
    assert "KEEP" in names(demo) and demo.db.integrity_errors() == []
    assert not demo.db.path.with_name("restore_incoming.tmp").exists()


def test_demo_database_can_be_restored(service):
    from conftest import FULL_DEMO
    app.BackupService(service).restore(FULL_DEMO / "NRI_TaxDesk_Demo.db")
    assert len(service.list("client")) == 5

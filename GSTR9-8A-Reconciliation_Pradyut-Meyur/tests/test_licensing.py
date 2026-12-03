"""Licensing: trial, signed keys, machine binding, expiry, renewal, clock and tamper protection."""
import json
import os
from datetime import date, timedelta

import pytest

from gstrecon import ed25519
from gstrecon import licensing as L
from gstrecon.db import Database

D0 = date(2026, 12, 1)


@pytest.fixture()
def env(tmp_path, monkeypatch):
    sk = ed25519.generate_private_key()
    cfg = tmp_path / "license_config.json"
    cfg.write_text(json.dumps({"public_key": ed25519.public_key(sk).hex(), "vendor_name": "Demo Vendor",
                               "vendor_contact": "98xxxxxx"}))
    monkeypatch.setattr(L, "config_path", lambda: cfg)
    monkeypatch.setenv("GST_RECON_MARKER_DIR", str(tmp_path / "home"))
    monkeypatch.setenv("GST_RECON_MACHINE_ID_SEED", "PC-ONE")
    return {"sk": sk, "db": Database(tmp_path / "a.db"), "tmp": tmp_path}


def test_unconfigured_runs_freely(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "config_path", lambda: tmp_path / "missing.json")
    st = L.status(Database(tmp_path / "x.db"))
    assert st["state"] == "unconfigured" and st["ok"]


def test_seven_day_trial(env):
    db = env["db"]
    assert L.status(db, D0)["state"] == "trial" and L.status(db, D0)["days_left"] == 6
    last = L.status(db, D0 + timedelta(days=6))
    assert last["state"] == "trial" and last["days_left"] == 0
    over = L.status(db, D0 + timedelta(days=7))
    assert over["state"] == "trial_over" and not over["ok"]


def test_deleting_data_does_not_restart_trial(env):
    L.status(env["db"], D0)
    fresh = Database(env["tmp"] / "new.db")              # data folder deleted / reinstalled
    assert L.status(fresh, D0 + timedelta(days=8))["state"] == "trial_over"


def test_clock_set_back_is_detected(env):
    L.status(env["db"], D0 + timedelta(days=5))
    assert L.status(env["db"], D0)["state"] == "clock"
    assert L.status(env["db"], D0 + timedelta(days=4))["state"] == "trial"   # small tolerance


def test_activation_expiry_and_renewal(env):
    db, sk = env["db"], env["sk"]
    L.status(db, D0)
    mid = L.machine_id()
    key = L.issue(sk, "ABC Traders", mid, L.add_years(D0, 1))
    info = L.activate(db, key, D0 + timedelta(days=10))
    assert info["cust"] == "ABC Traders"
    st = L.status(db, D0 + timedelta(days=10))
    assert st["state"] == "licensed" and st["expiry"] == date(2027, 12, 1) and st["ok"]
    assert L.status(db, date(2027, 11, 15))["renew_soon"]
    assert L.status(db, date(2027, 12, 2))["state"] == "expired"
    renewal = L.issue(sk, "ABC Traders", mid, L.add_years(date(2027, 12, 1), 1))
    L.activate(db, renewal, date(2027, 12, 2))
    st = L.status(db, date(2027, 12, 2))
    assert st["state"] == "licensed" and st["expiry"] == date(2028, 12, 1)


def test_key_for_other_pc_tampered_or_expired_is_refused(env, monkeypatch):
    db, sk = env["db"], env["sk"]
    other = L.issue(sk, "X", "AAAA-BBBB-CCCC-DDDD", date(2030, 1, 1))
    with pytest.raises(L.LicenceError, match="another computer"):
        L.activate(db, other, D0)
    good = L.issue(sk, "X", L.machine_id(), date(2030, 1, 1))
    body, sig = good[len(L.PREFIX):].split(".")
    forged_body = L._b64e(L._b64d(body).replace(b"2030-01-01", b"2099-01-01"))
    with pytest.raises(L.LicenceError, match="not valid"):
        L.activate(db, L.PREFIX + forged_body + "." + sig, D0)
    other_vendor = L.issue(ed25519.generate_private_key(), "X", L.machine_id(), date(2030, 1, 1))
    with pytest.raises(L.LicenceError, match="not valid"):
        L.activate(db, other_vendor, D0)
    with pytest.raises(L.LicenceError, match="expired"):
        L.activate(db, L.issue(sk, "X", L.machine_id(), date(2026, 1, 1)), D0)
    with pytest.raises(L.LicenceError, match="not a licence key"):
        L.activate(db, "hello", D0)
    # key copied with line breaks from an e-mail still works
    wrapped = "\n".join(good[i:i + 40] for i in range(0, len(good), 40))
    assert L.activate(db, wrapped, D0)["cust"] == "X"
    # a licence stored for this PC stops working if the database is copied to another PC
    monkeypatch.setenv("GST_RECON_MACHINE_ID_SEED", "PC-TWO")
    assert L.status(db, D0)["state"] != "licensed"


def test_any_pc_key_and_leap_year():
    sk = ed25519.generate_private_key()
    key = L.issue(sk, "Firm", "*", date(2028, 2, 29))
    assert L.parse_key(key, ed25519.public_key(sk).hex())["mid"] == "*"
    assert L.add_years(date(2028, 2, 29), 1) == date(2029, 2, 28)


def test_licence_manager_renewal_extends_from_current_expiry(tmp_path, monkeypatch):
    import importlib.util
    import builtins
    spec = importlib.util.spec_from_file_location("lm", os.path.join(os.path.dirname(__file__), "..", "license_admin",
                                                                      "license_manager.py"))
    lm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lm)
    monkeypatch.setattr(lm, "PRIVATE", tmp_path / "private_key.txt")
    monkeypatch.setattr(lm, "LOG", tmp_path / "issued.csv")
    monkeypatch.setattr(lm, "CONFIG", tmp_path / "license_config.json")
    monkeypatch.setattr(lm, "HERE", tmp_path)
    answers = iter(["My Firm", "99999"])
    monkeypatch.setattr(builtins, "input", lambda *_: next(answers))
    lm.setup()
    assert (tmp_path / "private_key.txt").exists()
    answers = iter(["1111-2222-3333-4444", "Client A", "1", ""])
    monkeypatch.setattr(builtins, "input", lambda *_: next(answers))
    lm.issue()
    first = lm.load_log()[-1]
    answers = iter(["1111-2222-3333-4444", "", "1", ""])          # renewal: name remembered
    monkeypatch.setattr(builtins, "input", lambda *_: next(answers))
    lm.issue()
    second = lm.load_log()[-1]
    assert second["customer"] == "Client A"
    assert date.fromisoformat(second["valid_till"]) == L.add_years(date.fromisoformat(first["valid_till"]), 1)
    pub = json.loads((tmp_path / "license_config.json").read_text())["public_key"]
    assert L.parse_key(second["key"], pub)["mid"] == "1111-2222-3333-4444"

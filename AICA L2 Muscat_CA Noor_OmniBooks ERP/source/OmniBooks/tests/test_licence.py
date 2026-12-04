"""Licensing: trial, signed keys, expiry/grace, machine binding, user cap, support and reset tokens."""
import base64
import json
from datetime import date, datetime, timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app import brand, licence
from app.db import connect, init_db, set_user


@pytest.fixture
def keys():
    priv = Ed25519PrivateKey.generate()
    return priv, priv.public_key()


@pytest.fixture
def conn(tmp_path):
    c = connect(str(tmp_path / "lic.db"))
    init_db(c)
    set_user(c, "tester")
    yield c
    c.close()


def lic_key(priv, **over):
    payload = dict(t="lic", v=1, id="L-TEST", c="Test Customer LLC", u=3, exp=(date.today() + timedelta(days=200)).isoformat(),
                   m="*", plan="Business")
    payload.update(over)
    return licence.encode_token(payload, priv)


def test_trial_starts_at_first_run_and_counts_down(conn, keys):
    st = licence.status(conn, testing=True)
    assert st["mode"] == "TRIAL" and st["ok"] and not st["blocked"]
    assert st["days_left"] == brand.TRIAL_DAYS and st["max_users"] == brand.TRIAL_MAX_USERS
    later = date.today() + timedelta(days=brand.TRIAL_DAYS + 1)
    st2 = licence.status(conn, testing=True, today=later)
    assert st2["mode"] == "EXPIRED" and st2["blocked"]


def test_first_run_cannot_be_moved_forward(conn):
    first = licence.first_run_date(conn, testing=True)
    conn.execute("UPDATE settings SET value=? WHERE key='licence_first_run'", ((first + timedelta(days=40)).isoformat(),))
    # a recorded date in the future is ignored (clock games) -> today
    assert licence.first_run_date(conn, testing=True) == date.today()


def test_valid_key_licenses_and_sets_user_cap(conn, keys):
    priv, pub = keys
    data = licence.apply_key(conn, lic_key(priv, u=7), testing=True, public_key=pub)
    assert data["u"] == 7
    st = licence.status(conn, testing=True, public_key=pub)
    assert st["mode"] == "LICENSED" and st["max_users"] == 7 and st["customer"] == "Test Customer LLC"
    assert licence.user_limit_message(conn, st, adding=3) is None          # 4 seeded users + 3 = 7
    assert "allows 7" in licence.user_limit_message(conn, st, adding=4)


def test_tampered_or_foreign_key_is_rejected(conn, keys):
    priv, pub = keys
    k = lic_key(priv)
    bad = k[:-6] + ("AAAAAA" if not k.endswith("AAAAAA") else "BBBBBB")
    with pytest.raises(licence.LicenceError):
        licence.decode_token(bad, pub)
    other = Ed25519PrivateKey.generate()
    with pytest.raises(licence.LicenceError):
        licence.decode_token(lic_key(other), pub)
    with pytest.raises(licence.LicenceError):
        licence.apply_key(conn, lic_key(priv, m="ZZZZ-ZZZZ-ZZZZ-ZZZZ"), testing=True, public_key=pub)


def test_key_bound_to_this_machine_is_accepted(conn, keys):
    priv, pub = keys
    licence.apply_key(conn, lic_key(priv, m=licence.install_id()), testing=True, public_key=pub)
    assert licence.status(conn, testing=True, public_key=pub)["mode"] == "LICENSED"


def test_expiry_grace_then_block(conn, keys):
    priv, pub = keys
    exp = date.today() - timedelta(days=2)
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('licence_key', ?)", (lic_key(priv, exp=exp.isoformat()),))
    st = licence.status(conn, testing=True, public_key=pub)
    assert st["mode"] == "GRACE" and st["ok"] and st["warn"]
    st = licence.status(conn, testing=True, public_key=pub, today=date.today() + timedelta(days=brand.GRACE_DAYS))
    assert st["mode"] == "EXPIRED" and st["blocked"]
    # an expired key cannot be applied at all
    with pytest.raises(licence.LicenceError):
        licence.apply_key(conn, lic_key(priv, exp=(date.today() - timedelta(days=30)).isoformat()), testing=True, public_key=pub)


def test_invalid_key_falls_back_to_trial_while_trial_runs(conn, keys):
    priv, pub = keys
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('licence_key', 'OMNI-garbage.garbage')")
    st = licence.status(conn, testing=True, public_key=pub)
    assert st["mode"] == "TRIAL" and "not valid" in st["message"] or "incomplete" in st["message"]


def test_support_and_reset_tokens_need_matching_challenge(conn, keys):
    priv, pub = keys
    code = licence.new_challenge(conn, "support")
    good = licence.encode_token(dict(t="support", m=licence.install_id(), ch=code,
                                     exp=(datetime.now() + timedelta(hours=1)).isoformat(timespec="minutes")), priv)
    assert licence.verify_signed_request(conn, good, "support", testing=True, public_key=pub)["ch"] == code
    wrong_code = licence.encode_token(dict(t="support", m=licence.install_id(), ch="XXXX-XXXX-XXXX",
                                           exp=(datetime.now() + timedelta(hours=1)).isoformat(timespec="minutes")), priv)
    with pytest.raises(licence.LicenceError):
        licence.verify_signed_request(conn, wrong_code, "support", testing=True, public_key=pub)
    expired = licence.encode_token(dict(t="support", m=licence.install_id(), ch=code,
                                        exp=(datetime.now() - timedelta(hours=1)).isoformat(timespec="minutes")), priv)
    with pytest.raises(licence.LicenceError):
        licence.verify_signed_request(conn, expired, "support", testing=True, public_key=pub)
    with pytest.raises(licence.LicenceError):                      # a support token is not a reset token
        licence.verify_signed_request(conn, good, "reset", testing=True, public_key=pub)
    licence.clear_challenge(conn, "support")
    with pytest.raises(licence.LicenceError):                      # one-time: nothing pending any more
        licence.verify_signed_request(conn, good, "support", testing=True, public_key=pub)


def test_embedded_public_key_matches_vendor_file():
    """The key compiled into the program must be the one the vendor tool signs with (when the vendor folder exists)."""
    import os
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "vendor", "public_key.b64")
    if os.path.exists(p):
        assert open(p).read().strip() == licence.PUBLIC_KEY_B64
    base64.b64decode(licence.PUBLIC_KEY_B64)                        # decodes to 32 bytes
    assert len(base64.b64decode(licence.PUBLIC_KEY_B64)) == 32

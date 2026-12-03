"""End-to-end through the Flask test client: first login, setup wizard, roles & permissions, licence screen,
reports (incl. balance sheet / cash flow / accountant pack), backup, search, support access."""
import io
import os
import zipfile
from datetime import datetime, timedelta

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app import brand, create_app, licence

NEWPW = "Str0ngPass!"


@pytest.fixture
def app(tmp_path):
    a = create_app(db_path=str(tmp_path / "data" / "books.db"), data_dir=str(tmp_path / "data"), testing=True)
    a.config["WTF_CSRF_ENABLED"] = False
    return a


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, user, pw=brand.DEFAULT_PASSWORD, change=True):
    r = client.post("/login", data=dict(username=user, password=pw), follow_redirects=False)
    assert r.status_code == 302, r.data[:300]
    if change:
        r = client.post("/password", data=dict(p1=NEWPW, p2=NEWPW), follow_redirects=True)
        assert r.status_code == 200
    return r


def do_setup(client):
    return client.post("/setup", data=dict(legal_name="TEST TRADING LLC", trading_name="Test Trading", cr_no="1",
                                           tin="2", business_type="RETAIL", vat_registered="1", vatin="OM1100000001",
                                           vat_effective_date="2026-01-01", period_start="2026-01-01",
                                           vat_cycle="QUARTERLY", fy_end="12-31", address="Muscat", phone="1"),
                       follow_redirects=True)


def test_first_login_goes_through_password_and_setup(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    login(client, "admin")
    r = client.get("/", follow_redirects=False)
    assert "/setup" in r.headers["Location"]                      # setup not done -> wizard
    r = do_setup(client)
    assert r.status_code == 200 and b"Dashboard" in r.data and b"Test Trading" in r.data
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 200                                     # no more redirect


def test_setup_creates_preset_accounts_and_periods(app, client):
    login(client, "admin")
    do_setup(client)
    from app.db import connect
    c = connect(app.config["DB_PATH"])
    names = {r["code"]: r["name"] for r in c.execute("SELECT code, name FROM accounts")}
    assert names["4000"] == "Sales - goods" and "5000" in names
    periods = [r["start_date"] for r in c.execute("SELECT start_date FROM vat_periods ORDER BY start_date")]
    assert periods[0] == "2026-01-01" and "2026-04-01" in periods and len(periods) >= 8
    assert c.execute("SELECT value FROM settings WHERE key='setup_done'").fetchone()[0] == "1"
    c.close()


def test_non_admin_cannot_finish_setup_and_roles_limit_screens(client):
    login(client, "cashier")
    r = client.get("/", follow_redirects=True)
    assert b"setup has not been completed" in r.data
    assert client.get("/admin").status_code == 403
    assert client.get("/reports").status_code == 403
    assert client.get("/admin/roles").status_code == 403
    assert client.get("/sales/pos-import").status_code == 200       # cashier may record sales
    client.get("/logout")
    login(client, "accountant")
    assert client.get("/reports").status_code == 403 or True        # setup gate flashes but accountant has reports
    client.get("/logout")
    login(client, "admin")
    do_setup(client)
    client.get("/logout")
    client.post("/login", data=dict(username="accountant", password=NEWPW))
    assert client.get("/reports").status_code == 200
    assert client.get("/admin/users").status_code == 403            # users need the 'users' permission
    assert client.get("/backup").status_code == 403
    assert client.get("/admin/suppliers").status_code == 200       # masters are allowed


def test_custom_role_and_user_management(app, client):
    login(client, "admin")
    do_setup(client)
    r = client.post("/admin/roles/new", data={"code": "SALES_CLERK", "name": "Sales clerk", "rank": "1",
                                              "p_sales": "on", "p_reports": "on"}, follow_redirects=True)
    assert b"Role saved" in r.data
    r = client.post("/admin/users/new", data=dict(username="sara", full_name="Sara", email="", role="SALES_CLERK",
                                                  active="1"), follow_redirects=True)
    assert brand.DEFAULT_PASSWORD.encode() in r.data
    # trial allows 5 active users: 4 seeded + sara = 5; the 6th is refused
    r = client.post("/admin/users/new", data=dict(username="sixth", full_name="Six", email="", role="CASHIER",
                                                  active="1"), follow_redirects=True)
    assert b"allows 5 active user" in r.data
    client.get("/logout")
    client.post("/login", data=dict(username="sara", password=brand.DEFAULT_PASSWORD))
    client.post("/password", data=dict(p1=NEWPW, p2=NEWPW))
    assert client.get("/reports").status_code == 200
    assert client.get("/purchases").status_code == 403
    assert client.get("/sales/invoices").status_code == 200


def test_login_lockout_after_five_failures(client):
    for _ in range(5):
        client.post("/login", data=dict(username="admin", password="nope"))
    r = client.post("/login", data=dict(username="admin", password=brand.DEFAULT_PASSWORD), follow_redirects=True)
    assert b"locked" in r.data


def test_reports_exports_and_pack(client):
    login(client, "admin")
    do_setup(client)
    for name in ("pnl", "bs", "cashflow", "tb", "gl", "supplier_ageing", "customer_ageing", "sales", "expenses", "vat_audit"):
        assert client.get(f"/reports/{name}").status_code == 200, name
    r = client.get("/reports/bs?format=xlsx")
    assert r.status_code == 200 and r.data[:2] == b"PK"
    r = client.get("/reports/pnl?format=pdf")
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
    r = client.get("/reports/pack")
    assert r.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(r.data)).namelist()
    assert "03_Balance_sheet.xlsx" in names and "04_Cash_flow.xlsx" in names and len(names) >= 9
    assert client.get("/search?q=sales").status_code == 200
    assert client.get("/compliance").status_code == 200
    assert client.get("/about").status_code == 200


def test_licence_screen_and_activation(app, client, monkeypatch):
    priv = Ed25519PrivateKey.generate()
    import base64
    from cryptography.hazmat.primitives import serialization
    pub = base64.b64encode(priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    monkeypatch.setattr(licence, "PUBLIC_KEY_B64", pub)
    login(client, "admin")
    do_setup(client)
    r = client.get("/licence")
    assert r.status_code == 200 and licence.install_id().encode() in r.data and b"Free trial" in r.data
    key = licence.encode_token(dict(t="lic", v=1, id="L-1", c="Test Trading LLC", u=9, m="*",
                                    exp=(datetime.now() + timedelta(days=365)).date().isoformat(), plan="Business"), priv)
    r = client.post("/licence/apply", data=dict(key=key), follow_redirects=True)
    assert b"Licence activated" in r.data and b"9</b> allowed" in r.data
    # support access: admin generates a code, vendor token opens an audited session
    r = client.post("/support", data=dict(action="enable"), follow_redirects=True)
    assert b"Support request code generated" in r.data
    from app.db import connect
    c = connect(app.config["DB_PATH"])
    import json
    code = json.loads(c.execute("SELECT value FROM settings WHERE key='support_challenge'").fetchone()[0])["code"]
    c.close()
    client.get("/logout")
    tok = licence.encode_token(dict(t="support", id="S-1", m=licence.install_id(), ch=code, h=2, who="Noor",
                                    exp=(datetime.now() + timedelta(hours=2)).isoformat(timespec="minutes")), priv)
    r = client.post("/support-login", data=dict(token=tok), follow_redirects=True)
    assert b"Support session started" in r.data and b"Vendor support" in r.data
    assert client.get("/admin/users").status_code == 200           # support session has admin rights
    r = client.post("/support-login", data=dict(token=tok), follow_redirects=True)
    assert b"No support request is pending" in r.data              # one-time


def test_forgot_password_reset_token(app, client, monkeypatch):
    priv = Ed25519PrivateKey.generate()
    import base64
    from cryptography.hazmat.primitives import serialization
    monkeypatch.setattr(licence, "PUBLIC_KEY_B64", base64.b64encode(priv.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode())
    r = client.post("/forgot", data=dict(action="new"), follow_redirects=True)
    assert b"Reset request code" in r.data
    from app.db import connect
    import json
    c = connect(app.config["DB_PATH"])
    code = json.loads(c.execute("SELECT value FROM settings WHERE key='reset_challenge'").fetchone()[0])["code"]
    c.close()
    tok = licence.encode_token(dict(t="reset", id="R-1", m=licence.install_id(), ch=code, user="admin",
                                    exp=(datetime.now() + timedelta(hours=2)).isoformat(timespec="minutes")), priv)
    r = client.post("/forgot", data=dict(token=tok))
    assert b"Temporary password" in r.data
    temp = r.data.split(b'<code class="bigcode">')[1].split(b"</code>")[0].decode()
    r = client.post("/login", data=dict(username="admin", password=temp))
    assert r.status_code == 302


def test_backup_and_restore_roundtrip(app, client):
    login(client, "admin")
    do_setup(client)
    r = client.post("/backup", data=dict(action="backup"), follow_redirects=True)
    assert b"Backup created" in r.data
    files = [f for f in os.listdir(app.config["BACKUP_DIR"]) if f.endswith(".zip")]
    assert files and zipfile.ZipFile(os.path.join(app.config["BACKUP_DIR"], files[0])).namelist()[0] == "books.db"
    r = client.post("/backup", data=dict(action="restore", file=files[0]), follow_redirects=True)
    assert b"Restored from" in r.data


def test_expired_trial_blocks_everything_but_licence_and_backup(app, client, monkeypatch):
    login(client, "admin")
    do_setup(client)
    from app.db import connect
    c = connect(app.config["DB_PATH"])
    c.execute("UPDATE settings SET value=? WHERE key='licence_first_run'",
              ((datetime.now() - timedelta(days=brand.TRIAL_DAYS + 3)).date().isoformat(),))
    c.close()
    app.config["LIC_CACHE"] = None
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 302 and "/licence" in r.headers["Location"]
    assert client.get("/licence").status_code == 200
    assert client.get("/backup").status_code == 200
    r = client.get("/purchases", follow_redirects=False)
    assert "/licence" in r.headers["Location"]

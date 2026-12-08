"""Client master: compliance list, add/edit with checks, search, deactivate and who sees what.
All names, PANs and GSTINs are fictional."""
from app import db as dbmod
from app.duedates import DEFAULT_RULES
from tests.conftest import CSRF, add_user, run_sql
from tests.test_validators import make_gstin

PAN = "ZZZPA1234B"
COMPANY_PAN = "ZZZCB5678C"


def rule_id(app, name):
    return run_sql(app, "SELECT id FROM compliance_rules WHERE name = ?", (name,))[0]["id"]


def client_form(**overrides):
    data = {"csrf_token": CSRF, "name": "Demo Alpha Kumar", "type": "individual", "pan": PAN,
            "gstin": "", "email": "demo.alpha@example.com", "mobile": "55512 34567",
            "contact_person": "", "assigned_user_id": ""}
    data.update(overrides)
    return data


def add_client(client, **overrides):
    return client.post("/clients/new", data=client_form(**overrides))


def clear_messages(client):
    """Open one page so waiting 'Saved ...' messages are shown and gone before we check a list."""
    client.get("/clients/import")


# ---------------------------------------------------------------- compliance list

def test_default_rules_seeded_once(app):
    rows = run_sql(app, "SELECT name, needs_verification FROM compliance_rules")
    assert len(rows) == len(DEFAULT_RULES) == 29                   # 17 tax + 12 ROC, EPF/ESIC and FCRA
    assert all(r["needs_verification"] == 1 for r in rows)
    dbmod.init_db(app.config["DATABASE"])                  # running again adds nothing
    assert len(run_sql(app, "SELECT id FROM compliance_rules")) == 29


def test_existing_version_1_database_gets_the_rules(tmp_path):
    """A database made by Phase 1-3 (version 1) is upgraded when the app starts."""
    path = str(tmp_path / "old.db")
    conn = dbmod.connect(path)
    conn.executescript((dbmod.Path(dbmod.__file__).parent / "schema.sql").read_text(encoding="utf-8"))
    dbmod._seed_modules(conn)
    conn.execute("PRAGMA user_version = 1")
    conn.commit()
    conn.close()

    dbmod.init_db(path)
    conn = dbmod.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == dbmod.SCHEMA_VERSION
    assert conn.execute("SELECT COUNT(*) FROM compliance_rules").fetchone()[0] == 29
    conn.close()


def test_version_2_database_gets_advance_tax_instalments(tmp_path):
    """A Phase 4 database (version 2) had the old advance-tax code; version 3 corrects it."""
    path = str(tmp_path / "v2.db")
    dbmod.init_db(path)
    conn = dbmod.connect(path)
    conn.execute("UPDATE compliance_rules SET due_rule = 'fixed:06-15,09-15,12-15,03-15' WHERE name = 'Advance tax'")
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    conn.close()

    dbmod.init_db(path)
    conn = dbmod.connect(path)
    code = conn.execute("SELECT due_rule FROM compliance_rules WHERE name = 'Advance tax'").fetchone()[0]
    conn.close()
    assert code == "instalments:06-15,09-15,12-15,03-15"


# ---------------------------------------------------------------- add / edit

def test_add_client_with_compliances(ready_client, app):
    gstr1, gstr3b = rule_id(app, "GSTR-1 (monthly)"), rule_id(app, "GSTR-3B (monthly)")
    gstin = make_gstin(f"27{PAN}1Z")
    response = add_client(ready_client, gstin=gstin, rule_ids=[str(gstr1), str(gstr3b)])
    assert "/clients/" in response.headers["Location"]

    c = run_sql(app, "SELECT * FROM clients")[0]
    assert (c["name"], c["pan"], c["gstin"], c["mobile"]) == ("Demo Alpha Kumar", PAN, gstin, "915551234567")
    assert {r["rule_id"] for r in run_sql(app, "SELECT rule_id FROM client_compliances")} == {gstr1, gstr3b}
    assert "with 2 compliances" in run_sql(app, "SELECT details FROM audit_log WHERE table_name = 'clients'")[0][0]


def test_bad_pan_and_gstin_are_errors(ready_client, app):
    good = make_gstin(f"27{PAN}1Z")
    bad = good[:-1] + ("1" if good[-1] != "1" else "2")         # wrong check digit
    html = add_client(ready_client, pan="ABC123", gstin=bad).get_data(as_text=True)
    assert "PAN &#39;ABC123&#39; is not valid" in html
    assert f"GSTIN &#39;{bad}&#39; is not valid" in html
    assert run_sql(app, "SELECT COUNT(*) FROM clients")[0][0] == 0


def test_gstin_must_contain_pan(ready_client):
    html = add_client(ready_client, gstin=make_gstin("27ZZZPZ9999Z1Z")).get_data(as_text=True)
    assert "does not contain the PAN" in html


def test_pan_taken_from_gstin(ready_client, app):
    gstin = make_gstin(f"29{PAN}1Z")
    response = add_client(ready_client, pan="", gstin=gstin)
    assert response.status_code == 302
    assert run_sql(app, "SELECT pan FROM clients")[0]["pan"] == PAN


def test_duplicate_pan_rejected(ready_client):
    add_client(ready_client)
    html = add_client(ready_client, name="Demo Other").get_data(as_text=True)
    assert f"PAN {PAN} is already used by &#39;Demo Alpha Kumar&#39;" in html


def test_pan_letter_mismatch_is_only_a_warning(ready_client, app):
    response = add_client(ready_client, type="company", name="Demo Beta Pvt Ltd")   # PAN says 'P' = individual
    assert response.status_code == 302
    page = ready_client.get(response.headers["Location"]).get_data(as_text=True)
    assert "usually means an individual" in page


def test_missing_email_is_only_a_warning(ready_client):
    response = add_client(ready_client, email="")
    assert response.status_code == 302
    assert "No email address" in ready_client.get(response.headers["Location"]).get_data(as_text=True)


def test_rule_that_does_not_fit_the_type_is_rejected(ready_client, app):
    itr1 = rule_id(app, "ITR-1 / ITR-2 (non-audit)")
    html = add_client(ready_client, type="company", pan=COMPANY_PAN, rule_ids=[str(itr1)]).get_data(as_text=True)
    assert "does not apply to a company" in html


def test_edit_client_changes_compliances_and_logs_it(ready_client, app):
    advance = rule_id(app, "Advance tax")
    add_client(ready_client)
    cid = run_sql(app, "SELECT id FROM clients")[0]["id"]
    ready_client.post(f"/clients/{cid}/edit",
                      data=client_form(email="new@example.com", rule_ids=[str(advance)]))
    assert run_sql(app, "SELECT email FROM clients")[0]["email"] == "new@example.com"
    details = run_sql(app, "SELECT details FROM audit_log WHERE action = 'update'")[0]["details"]
    assert "email: demo.alpha@example.com -> new@example.com" in details and "added Advance tax" in details


def test_deactivate_and_reactivate(ready_client, app):
    add_client(ready_client)
    cid = run_sql(app, "SELECT id FROM clients")[0]["id"]
    ready_client.post(f"/clients/{cid}/active", data={"csrf_token": CSRF})
    assert run_sql(app, "SELECT active FROM clients")[0]["active"] == 0
    clear_messages(ready_client)
    assert "Demo Alpha Kumar" not in ready_client.get("/clients").get_data(as_text=True)          # active only
    assert "Demo Alpha Kumar" in ready_client.get("/clients?status=inactive").get_data(as_text=True)
    ready_client.post(f"/clients/{cid}/active", data={"csrf_token": CSRF})
    assert run_sql(app, "SELECT active FROM clients")[0]["active"] == 1


# ---------------------------------------------------------------- list and search

def test_search_by_name_pan_and_gstin(ready_client):
    gstin = make_gstin(f"27{COMPANY_PAN}1Z")
    add_client(ready_client)
    add_client(ready_client, name="Demo Beta Infra Pvt Ltd", type="company", pan=COMPANY_PAN, gstin=gstin)
    clear_messages(ready_client)
    for term in ("beta", COMPANY_PAN.lower(), gstin[:6]):
        html = ready_client.get(f"/clients?q={term}").get_data(as_text=True)
        assert "Demo Beta Infra" in html and "Demo Alpha Kumar" not in html, term
    html = ready_client.get("/clients?type=individual").get_data(as_text=True)
    assert "Demo Alpha Kumar" in html and "Demo Beta Infra" not in html


# ---------------------------------------------------------------- who sees what

def test_staff_see_only_their_own_clients_read_only(app, client, login_as):
    me = login_as("staff")
    other = add_user(app, "staff")
    run_sql(app, "INSERT INTO clients (name, type, assigned_user_id) VALUES ('Demo Mine', 'firm', ?)", (me,))
    run_sql(app, "INSERT INTO clients (name, type, assigned_user_id) VALUES ('Demo Theirs', 'firm', ?)", (other,))
    mine, theirs = (r["id"] for r in run_sql(app, "SELECT id FROM clients ORDER BY id"))

    html = client.get("/clients").get_data(as_text=True)
    assert "Demo Mine" in html and "Demo Theirs" not in html
    assert "+ Add client" not in html
    assert client.get(f"/clients/{mine}").status_code == 200
    assert client.get(f"/clients/{theirs}").status_code == 404
    assert client.get("/clients/new").status_code == 403
    assert client.get(f"/clients/{mine}/edit").status_code == 403


def test_manager_can_add_partner_cannot_open(app, client, login_as):
    login_as("manager")
    assert add_client(client).status_code == 302
    login_as("partner")
    assert client.get("/clients").status_code == 403

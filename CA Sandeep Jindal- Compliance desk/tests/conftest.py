"""Shared test setup: every test gets a fresh app with its own temporary database and .env file,
and a valid TEST licence (signed with a throwaway key made here, for a pretend Machine ID)."""
import base64
import itertools
import json
from datetime import datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from werkzeug.security import generate_password_hash

from app import auth, create_app, licensing
from app.db import connect

CSRF = "test-csrf-token"
PASSWORD = "Demo1234pass"          # password given to test users unless a test says otherwise
_email_numbers = itertools.count(1)

# A throwaway key pair for tests only - NOT the owner's real keys.
TEST_PRIVATE_KEY = Ed25519PrivateKey.generate()
TEST_PUBLIC_KEY = base64.b64encode(TEST_PRIVATE_KEY.public_key().public_bytes(
    serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
TEST_MACHINE = "CD-0000-0000-0000-0001"


def make_licence(machine=TEST_MACHINE, expiry="2099-12-31", max_users=100, firm="Demo & Associates",
                 private_key=TEST_PRIVATE_KEY, contact="owner@example.com"):
    """A licence file's text, signed the same way license_generator.py signs it."""
    payload = {"licence_id": "TEST00000001", "firm": firm, "machine_id": machine, "expiry": expiry,
               "max_users": max_users, "issued": "2026-12-01", "contact": contact}
    signature = base64.b64encode(private_key.sign(licensing.canonical_bytes(payload))).decode()
    return json.dumps({"format": licensing.LICENCE_FORMAT, "payload": payload, "signature": signature})


def install_licence(app, text):
    """Put a licence straight into the database (as if uploaded) and forget the cached check."""
    run_sql(app, "INSERT OR REPLACE INTO licence (id, licence_text) VALUES (1, ?)", (text,))
    licensing._cache.clear()


@pytest.fixture
def app(tmp_path, monkeypatch):
    # Start each test with no Gmail details; monkeypatch restores the real values afterwards.
    monkeypatch.setenv("GMAIL_ADDRESS", "")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "")
    # Tests use the throwaway key and a pretend Machine ID instead of this PC's real one.
    monkeypatch.setattr(licensing, "PUBLIC_KEY", TEST_PUBLIC_KEY)
    monkeypatch.setattr(licensing, "machine_id", lambda: TEST_MACHINE)
    licensing._cache.clear()
    test_app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only",
        "DATABASE": str(tmp_path / "test.db"),
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        "ENV_FILE": str(tmp_path / ".env"),      # never touch the real .env in tests
    })
    install_licence(test_app, make_licence())
    return test_app


@pytest.fixture(autouse=True)
def reset_lockouts():
    """The wrong-password counter lives in memory, so clear it between tests."""
    auth._failures.clear()
    yield
    auth._failures.clear()


@pytest.fixture
def client(app):
    """A pretend web browser, already holding a known CSRF token so it can submit forms."""
    test_client = app.test_client()
    with test_client.session_transaction() as session:
        session["_csrf_token"] = CSRF
    return test_client


def run_sql(app, sql, params=()):
    """Run one SQL statement on the test database and return the rows."""
    conn = connect(app.config["DATABASE"])
    rows = conn.execute(sql, params).fetchall()
    conn.commit()
    conn.close()
    return rows


def mark_setup_done(app):
    run_sql(app, "INSERT OR REPLACE INTO settings (key, value) VALUES ('setup_complete', '1')")


def add_user(app, role="staff", email=None, password=PASSWORD, must_change=0, active=1, name=None):
    """Create a user directly in the database and return their id."""
    email = email or f"{role}{next(_email_numbers)}@demo-firm.test"
    conn = connect(app.config["DATABASE"])
    cursor = conn.execute(
        "INSERT INTO users (name, email, role, password_hash, must_change_password, active) VALUES (?, ?, ?, ?, ?, ?)",
        (name or f"Test {role.title()}", email, role, generate_password_hash(password), must_change, active),
    )
    conn.commit()
    conn.close()
    return cursor.lastrowid


@pytest.fixture
def login_as(app, client):
    """Finish setup, create a user of the given role and log the test browser in as them."""
    mark_setup_done(app)

    def _login(role="admin", **user_fields):
        user_id = add_user(app, role, **user_fields)
        with client.session_transaction() as session:
            session["user_id"] = user_id
            session["login_at"] = datetime.now().isoformat(timespec="seconds")
        return user_id
    return _login


@pytest.fixture
def ready_client(client, login_as):
    """A browser logged in as an Admin, on an app whose setup is finished."""
    login_as("admin")
    return client

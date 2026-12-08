"""Shared fixtures. The credentials below are throwaway test values only."""

import tempfile
from pathlib import Path

from starlette.testclient import TestClient

from caoffice.app import create_app
from caoffice.config import Settings

TEST_USER = "testadmin"
TEST_PASSWORD = "test-only-passphrase"
HEADERS = {"X-CAOffice": "1"}


class TempDir:
    def __init__(self):
        self._dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.path = Path(self._dir.name)

    def cleanup(self):
        self._dir.cleanup()


def make_app(directory: Path, **overrides):
    settings = Settings(data_dir=directory, allowed_hosts=("testserver",), **overrides)
    app = create_app(settings)
    app.state.setup_hosts.add("testclient")  # TestClient's pretend peer address
    return app


def client_for(app, *, signed_in=True) -> TestClient:
    client = TestClient(app, headers=HEADERS)
    if signed_in:
        if not app.state.auth.has_users():
            app.state.auth.create_user(TEST_USER, TEST_PASSWORD)
        response = client.post("/api/auth/login",
                               json={"username": TEST_USER, "password": TEST_PASSWORD})
        assert response.status_code == 200, response.text
    return client

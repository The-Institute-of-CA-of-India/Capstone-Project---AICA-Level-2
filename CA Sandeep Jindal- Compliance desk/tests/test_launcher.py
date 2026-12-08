"""Packaging and start-up: folders next to the exe, first-run .env, the "already running" check,
the build safety check, and the Start-with-Windows shortcut."""
import http.server
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

import launcher
from app import base_dir as app_base_dir
from tools import build_exe

PROJECT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- folders

def test_folders_when_run_from_source():
    assert launcher.base_dir() == PROJECT
    assert app_base_dir() == PROJECT


def test_folders_when_packaged_as_exe(monkeypatch, tmp_path):
    exe = tmp_path / "Compliance Desk" / "Compliance Desk.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)       # what PyInstaller sets
    monkeypatch.setattr(sys, "executable", str(exe))
    assert launcher.base_dir() == exe.parent                      # data\ and .env next to the exe
    assert app_base_dir() == exe.parent


def test_first_run_creates_env_once(tmp_path):
    assert launcher.ensure_env_file(tmp_path) is True
    text = (tmp_path / ".env").read_text()
    assert "SECRET_KEY=" in text and len(text.split("SECRET_KEY=")[1].split()[0]) == 64
    (tmp_path / ".env").write_text("SECRET_KEY=mine\n")
    assert launcher.ensure_env_file(tmp_path) is False            # never overwritten
    assert (tmp_path / ".env").read_text() == "SECRET_KEY=mine\n"


@pytest.mark.parametrize("value, port", [("", 5000), ("5080", 5080), ("80", 5000), ("abc", 5000)])
def test_port_setting(monkeypatch, value, port):
    monkeypatch.setenv("COMPLIANCE_DESK_PORT", value)
    assert launcher.read_port() == port


# ---------------------------------------------------------------- "already running?"

def serve_text(text):
    """A tiny web server on a free port that answers every request with 'text'."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(text.encode())

        def log_message(self, *args):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_recognises_compliance_desk_on_the_port():
    ours, other = serve_text("Compliance Desk OK"), serve_text("Some other program")
    try:
        assert launcher.port_in_use(ours.server_port) and launcher.is_compliance_desk(ours.server_port)
        assert launcher.port_in_use(other.server_port) and not launcher.is_compliance_desk(other.server_port)
    finally:
        ours.shutdown()
        other.shutdown()


def test_free_port_is_not_in_use():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    assert not launcher.port_in_use(free)


def test_health_works_without_licence_or_login(app, client):
    from app import licensing
    from tests.conftest import run_sql
    run_sql(app, "DELETE FROM licence")
    licensing._cache.clear()
    response = client.get("/health")
    assert response.status_code == 200 and response.get_data(as_text=True) == "Compliance Desk OK"


def test_lan_addresses_are_not_loopback():
    from app.server_info import lan_addresses
    assert all(not ip.startswith("127.") for ip in lan_addresses())


# ---------------------------------------------------------------- build safety check

def test_build_check_finds_secrets(tmp_path):
    (tmp_path / "_internal" / "certifi").mkdir(parents=True)
    (tmp_path / "_internal" / "certifi" / "cacert.pem").write_text("-----BEGIN CERTIFICATE-----\nabc\n")  # fine
    (tmp_path / "Compliance Desk.exe").write_bytes(b"MZ")
    assert build_exe.find_problems(tmp_path) == []

    (tmp_path / "license_generator.py").write_text("print('x')")
    (tmp_path / "_internal" / "keys.pem").write_text("-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----")
    (tmp_path / "licence.key").write_text("{}")
    (tmp_path / ".env").write_text("SECRET_KEY=x")
    (tmp_path / "data").mkdir()
    problems = "\n".join(build_exe.find_problems(tmp_path))
    for expected in ("secret file: license_generator.py", "contains a private key", "licence.key", ".env",
                     "folder not allowed: data"):
        assert expected in problems, expected


def test_rebuild_keeps_live_data(tmp_path):
    """Rebuilding must never lose data\\ and .env kept next to the program in dist\\."""
    dist, holding = tmp_path / "Compliance Desk", tmp_path / "kept-during-build"
    (dist / "data").mkdir(parents=True)
    (dist / "data" / "compliance.db").write_bytes(b"precious")
    (dist / ".env").write_text("SECRET_KEY=mine")
    moved = build_exe.set_aside_live_data(dist, holding)
    assert moved == ["data", ".env"] and not (dist / "data").exists()
    shutil.rmtree(dist)                                   # what PyInstaller does to the folder
    (dist / "_internal").mkdir(parents=True)              # ...before writing the new program
    build_exe.put_back_live_data(dist, holding, moved)
    assert (dist / "data" / "compliance.db").read_bytes() == b"precious"
    assert (dist / ".env").read_text() == "SECRET_KEY=mine" and not holding.exists()


def test_spec_never_bundles_the_generator():
    spec = (PROJECT / "compliance_desk.spec").read_text()
    assert '"license_generator"' in spec and "launcher.py" in spec


# ---------------------------------------------------------------- Start with Windows

@pytest.mark.skipif(sys.platform != "win32", reason="Windows shortcuts")
def test_start_with_windows_shortcut(tmp_path):
    startup = tmp_path / "Startup"
    startup.mkdir()
    exe = tmp_path / "Compliance Desk.exe"
    exe.write_bytes(b"MZ")
    scripts = PROJECT / "tools" / "autostart"

    def powershell(script, *args):
        return subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                               str(scripts / script), *args], capture_output=True, text=True, timeout=60)

    result = powershell("install_autostart.ps1", "-ExePath", str(exe), "-StartupFolder", str(startup))
    assert result.returncode == 0, result.stdout + result.stderr
    link = startup / "Compliance Desk.lnk"
    assert link.exists()
    details = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command",
         f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{link}'); "
         "Write-Output $s.TargetPath; Write-Output $s.Arguments; Write-Output $s.WindowStyle"],
        capture_output=True, text=True, timeout=60).stdout.splitlines()
    assert details == [str(exe), "--no-browser", "7"]                # start minimised, no browser

    assert powershell("remove_autostart.ps1", "-StartupFolder", str(startup)).returncode == 0
    assert not link.exists()

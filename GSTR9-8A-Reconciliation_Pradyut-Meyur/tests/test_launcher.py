"""The window-less .exe writes its output to Logs/launcher.log and must detect a missing console."""
import sys

import launcher


def test_no_console_detection(monkeypatch):
    monkeypatch.delenv("GST_RECON_NO_CONSOLE", raising=False)
    monkeypatch.setattr(sys, "stdout", None)
    assert launcher.no_console()
    monkeypatch.setattr(sys, "stdout", sys.__stdout__)
    monkeypatch.setenv("GST_RECON_NO_CONSOLE", "1")
    assert launcher.no_console()


def test_output_goes_to_log_file(tmp_path, monkeypatch):
    monkeypatch.setenv("GST_RECON_HOME", str(tmp_path))
    out, err = sys.stdout, sys.stderr
    try:
        path = launcher.redirect_output()
        print("hello from the hidden launcher")
    finally:
        sys.stdout.flush()
        sys.stdout, sys.stderr = out, err
    assert path == tmp_path / "Logs" / "launcher.log"
    assert "hello from the hidden launcher" in path.read_text(encoding="utf-8")


def test_active_tabs_without_server():
    assert launcher.active_tabs() is None

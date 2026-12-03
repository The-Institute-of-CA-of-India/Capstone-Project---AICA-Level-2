"""Window switching must be a harmless no-op off Windows and must never raise."""
from gstrecon import winfocus as WF
from gstrecon.config import default_settings


def test_noop_off_windows(monkeypatch):
    monkeypatch.setattr(WF, "IS_WINDOWS", False)
    assert WF.find_windows("anything") == []
    assert WF.bring_to_front(123) is False
    assert WF.minimize(123) is False
    assert WF.find_by_title_marker("x", timeout_s=0.1) is None
    assert WF.minimize_tool() == 0
    assert WF.restore_tool() is False


def test_default_setting_on():
    assert default_settings()["portal"]["switch_windows"] is True


def test_tool_title_matches_page_title():
    src = open("app.py", encoding="utf-8").read()
    assert f'page_title="{WF.TOOL_TITLE}"' in src

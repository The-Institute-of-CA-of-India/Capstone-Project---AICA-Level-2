"""Portal module tests against a LOCAL mock page (never the real GST Portal)."""
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from gstrecon.portal import automation as A

MOCK = """<html><body>
<a href="login.html">Login</a>
</body></html>"""
LOGIN = """<html><body><label for=u>Username</label><input id=u>
<label for=p>Password</label><input id=p type=password>
<button onclick="location.href='auth/home.html'">LOGIN</button></body></html>"""
HOME = """<html><body><a href="#">Logout</a>
<a href="../ar.html">Services</a></body></html>"""
AR = """<html><body><a href="#">Returns</a><a href="#">Annual Return</a>
<label for=fy>Financial Year</label><select id=fy><option>2024-25</option><option>2025-26</option></select>
<button>Search</button><button>FILE GSTR-9</button>
<a href="t8a.zip" download>Download Table 8A document</a></body></html>"""


def test_verify_download(tmp_path, sample_files):
    empty = tmp_path / "e.zip"
    empty.write_bytes(b"")
    assert not A.verify_download(empty, tmp_path / "x").ok
    z = tmp_path / "t.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(sample_files["8a"], "Table8A.xlsx")
    r = A.verify_download(z, tmp_path / "x")
    assert r.ok and r.data_file.name == "Table8A.xlsx" and r.data_rows == 90
    bad = tmp_path / "b.xlsx"
    bad.write_bytes(b"not excel")
    assert not A.verify_download(bad, tmp_path / "x").ok


def _browser():
    """Return launch settings for an available Chromium, or None."""
    import os
    from playwright.sync_api import sync_playwright
    candidates = [None, os.environ.get("GSTRECON_TEST_CHROMIUM"), "/opt/pw-browsers/chromium"]
    with sync_playwright() as p:
        for exe in candidates:
            if exe is not None and not exe:
                continue
            try:
                p.chromium.launch(headless=True, **({"executable_path": exe} if exe else {})).close()
                return {"executable_path": exe} if exe else {}
            except Exception:
                continue
    return None


BROWSER = _browser()


@pytest.mark.skipif(BROWSER is None, reason="Chromium not available")
def test_one_click_flow_against_mock(tmp_path, sample_files):
    import mock_portal
    srv, base = mock_portal.serve(tmp_path / "site", sample_files["8a"])
    cfg = A.default_portal_config()
    cfg["portal_home_url"] = base + "index.html"
    ps = A.PortalSession(tmp_path / "dl", tmp_path / "ex",
                         {"headless": True, "browser_channels": ["chromium"], "step_timeout_ms": 4000,
                          "optional_step_timeout_ms": 2000, **BROWSER}, cfg)
    ps.start()
    try:
        ps.open_portal()
        ps.open_login()
        ps.fill_credentials("demo_user", "pw")
        assert ps.focus_captcha()
        assert not ps.check_login()
        for _ in range(20):                     # mock "user" types CAPTCHA and clicks LOGIN
            if ps.check_login():
                break
            ps.call(lambda: ps.page.wait_for_timeout(500))
        assert ps.status.logged_in
        res = ps.run_flow("2025-26", 0, download_wait_s=20)
        assert res is not None and res.ok and res.data_rows == 90
        assert res.data_file.name == "GSTR9_Table8A_Document.xlsx"
        assert len(ps.status.downloads) == 1 and len(list((tmp_path / "dl").iterdir())) == 1
        log = "\n".join(ps.status.events)
        assert "Nil return question: select NO" in log and "WRONG" not in ps.call(lambda: ps.page.inner_text("body"))
        # forbidden buttons are never clicked
        with pytest.raises(A.PortalError):
            ps.call(lambda: ps._click_step({"description": "x", "locators": ["text=COMPUTE LIABILITIES"]}))
        # on the real tile page, INITIATE-FILING (GSTR-9C) and PREPARE OFFLINE are refused, not just "not found"
        ps.call(lambda: ps.page.goto(base + "returns2/auth/annualreturn.html"))
        ps.call(lambda: ps.page.get_by_role("button", name="SEARCH").click())
        for label in ("INITIATE-FILING", "PREPARE OFFLINE"):
            with pytest.raises(A.PortalError) as refused:
                ps.call(lambda: ps._click_step({"description": "x", "locators": [f"text={label}"]}))
            assert not isinstance(refused.value, A.ManualActionRequired)
            assert "Refused" in str(refused.value)
        assert "WRONG" not in ps.call(lambda: ps.page.inner_text("body"))
        # a missing element pauses with the step index (for "continue"/"retry")
        ps.call(lambda: ps.page.goto(base + "returns/auth/gstr9dash.html"))
        with pytest.raises(A.ManualActionRequired) as exc:
            ps.run_flow("2025-26", 5, download_wait_s=1)   # 'PREPARE ONLINE' is not on this page
        assert exc.value.index == 5
    finally:
        ps.close()
        srv.shutdown()


@pytest.mark.skipif(BROWSER is None, reason="Chromium not available")
def test_generated_file_with_confirm_popup(tmp_path, sample_files):
    """Portal asks OK/Cancel, first says 'request accepted', later offers 'Click here to download'."""
    import mock_portal
    srv, base = mock_portal.serve(tmp_path / "site", sample_files["8a"], generating=True)
    cfg = A.default_portal_config()
    cfg["portal_home_url"] = base + "index.html"
    ps = A.PortalSession(tmp_path / "dl", tmp_path / "ex",
                         {"headless": True, "browser_channels": ["chromium"], "step_timeout_ms": 4000,
                          "optional_step_timeout_ms": 1500, **BROWSER}, cfg)
    ps.start()
    try:
        ps.open_portal()
        ps.open_login()
        ps.fill_credentials("demo_user", "pw")
        for _ in range(20):
            if ps.check_login():
                break
            ps.call(lambda: ps.page.wait_for_timeout(500))
        first = ps.run_flow("2025-26", 0, download_wait_s=6)
        assert first is None                                  # portal is still generating
        assert any("download Table 8A" in m for m in ps.status.portal_messages)   # pop-up accepted
        diag = ps.diagnose(tmp_path / "logs")
        assert any("accepted" in n for n in diag["notes"]) and diag["screenshot"].exists()
        second = ps.run_flow("2025-26", ps.download_step_index(), download_wait_s=15)
        assert second is not None and second.ok and second.data_rows == 90
    finally:
        ps.close()
        srv.shutdown()

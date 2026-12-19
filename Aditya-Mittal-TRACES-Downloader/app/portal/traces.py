"""Live TRACES driver (Playwright, synchronous API).

Design principles
-----------------
* The browser is visible. CAPTCHA is never solved or bypassed by software:
  the CAPTCHA image is shown to the user (in-app dialog) who types it, or the
  user types it straight into the browser (captcha_mode = "browser").
* Every locator comes from selectors.json so site changes need no code edit.
* If an automated step cannot find what it needs, the driver switches to
  *assisted mode*: it asks the user to do that one step in the open browser
  and then continues automatically (for example reading the request number
  from the success page). Nothing is ever guessed or submitted blindly.
* Passwords are typed with ``fill`` and never logged; screenshots are taken
  only after login fields are cleared and are stored locally.
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Optional

from .. import paths, years
from ..log_setup import log
NEW_CAPTCHA = "__NEW_CAPTCHA__"   # answer from the app: "show me a different picture"

from .base import (_parse_date, classify_status, CaptchaError, Interaction, LoginError, ManualAttention, NoDataError,
                   PortalError, RequestOutcome, RequestRow, UserAbort)


class TracesPortal:
    def __init__(self, settings, selectors: dict, stop_check=None):
        self.s = settings
        self.sel = selectors
        self.stop_check = stop_check or (lambda: None)
        self._pw = None
        self._browser = None
        self._ctx = None
        self.page = None
        self.new_page = None          # tab on the new Flutter portal
        self.old_page = None          # tab/pop-up on the old (Income-tax Act 1961) portal
        self.want_sites = {"new", "old"}
        self._row_site: dict[str, str] = {}
        self._streams: list = []
        self._api_lists: list = []
        self._downloads: list = []

    # ------------------------------------------------------------------ browser
    def open(self) -> None:
        if self.page:
            return
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._launch(hidden_window=False)

    def _launch(self, hidden_window: bool) -> None:
        """Start Chrome. By default it runs in the background (headless): nothing opens on screen and
        the CAPTCHA is shown in the app. hidden_window=True is the fallback for a portal page that will
        not work headless: a normal Chrome window placed off-screen (still not shown to the user)."""
        self._headless = bool(self.s.get("headless")) and not hidden_window
        self._hidden_window = hidden_window
        kwargs = dict(headless=self._headless, slow_mo=int(self.s.get("slow_mo_ms") or 0))
        if self.s.get("allow_local_apps", True):
            # TRACES asks "Access other apps and services on this device" (Chrome/Edge Local Network
            # Access) after login - used for DSC signer apps. The automation browser only ever visits
            # TRACES, so the prompt is pre-answered instead of blocking the run.
            kwargs["args"] = ["--disable-features=LocalNetworkAccessChecks,LocalNetworkAccessPermissionPrompt"]
        if hidden_window:
            kwargs["args"] = kwargs.get("args", []) + ["--window-position=-32000,-32000", "--window-size=1366,860"]
        channel = (self.s.get("browser_channel") or "").strip()
        try:
            self._browser = self._pw.chromium.launch(channel=channel or None, **kwargs)
        except Exception as exc:
            log.warning("Could not start browser channel '%s' (%s); using bundled Chromium", channel, exc)
            self._browser = self._pw.chromium.launch(**kwargs)
        self._ctx = self._make_context()
        self.page = self._ctx.new_page()
        self.page.on("download", self._on_download)
        self.new_page = self.page
        self._default_state = self._state()

    @property
    def background(self) -> bool:
        """True when the user cannot see the browser (headless or off-screen window)."""
        return bool(getattr(self, "_headless", False) or getattr(self, "_hidden_window", False))

    def _relaunch_hidden_window(self) -> None:
        log.warning("TRACES page did not load in background mode - continuing with a hidden Chrome window")
        key = getattr(self, "_cur_key", None)
        for k in list(getattr(self, "_sessions", {})):
            self.close_session(k)
        for obj in (self._ctx, self._browser):
            try:
                if obj:
                    obj.close()
            except Exception:
                pass
        self._launch(hidden_window=True)
        if key is not None:
            self.new_session(key)

    def _make_context(self):
        kw = dict(accept_downloads=True, viewport={"width": 1366, "height": 860})
        if getattr(self, "_headless", False):
            # a headless browser announces itself as 'HeadlessChrome'; present the normal Chrome name
            try:
                major = (self._browser.version or "131").split(".")[0]
            except Exception:
                major = "131"
            kw["user_agent"] = (f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                f"(KHTML, like Gecko) Chrome/{major}.0.0.0 Safari/537.36")
        ctx = self._browser.new_context(**kw)
        if self.s.get("allow_local_apps", True):
            for origin in ("https://traces.tdscpc.gov.in", "https://www.tdscpc.gov.in",
                           "https://traces-app.tdscpc.gov.in"):
                for perm in ("local-network-access", "local-network", "loopback-network"):
                    try:
                        ctx.grant_permissions([perm], origin=origin)
                    except Exception:
                        pass   # permission name not known to this browser version
        ctx.set_default_timeout(int(self.s.get("page_timeout_s") or 60) * 1000)
        # Make the portal's own file saving observable: remember the name it gives a downloaded file and
        # force the plain <a download> path (no native "Save as" picker that would block automation).
        ctx.add_init_script(r"""
            try { window.showSaveFilePicker = undefined; } catch (e) {}
            (function () {
                const oc = HTMLAnchorElement.prototype.click;
                HTMLAnchorElement.prototype.click = function () {
                    try { if (this.download) { window.__tdlNames = (window.__tdlNames || []).concat([this.download]); } } catch (e) {}
                    return oc.apply(this, arguments);
                };
            })();
        """)
        ctx.on("response", self._on_response)
        ctx.on("page", lambda pg: pg.on("download", self._on_download))
        return ctx

    # ---- passive observation of the portal's own traffic (no extra requests are made) ------------
    def _on_response(self, resp) -> None:
        try:
            url = resp.url
        except Exception:
            return
        if "tdscertificatesservice" not in url:
            return
        if "streamFile" in url:
            self._streams.append(resp)                    # the certificate ZIP itself
        elif "getActiveRequests" in url or "request-history" in url:
            self._api_lists.append(resp)                  # JSON list of the user's requests

    def _on_download(self, dl) -> None:
        self._downloads.append(dl)

    # ---- one isolated browser session per client (multi-client CAPTCHA rounds) -------------
    def _state(self) -> dict:
        return {"ctx": self._ctx, "page": self.page, "new_page": self.new_page, "old_page": self.old_page,
                "row_site": self._row_site}

    def _restore(self, st: dict) -> None:
        self._cards_cache = None
        self._ctx, self.page, self.new_page = st["ctx"], st["page"], st["new_page"]
        self.old_page, self._row_site = st["old_page"], st["row_site"]

    def new_session(self, key) -> None:
        """Fresh cookie jar for one client; becomes the current session."""
        if not hasattr(self, "_sessions"):
            self._sessions = {}
        if self._sessions.get(key):
            self.close_session(key)
        self._ctx = self._make_context()
        self.page = self.new_page = self._ctx.new_page()
        self.page.on("download", self._on_download)
        self.old_page, self._row_site = None, {}
        self._cards_cache = None
        self._sessions[key] = self._state()
        self._cur_key = key

    def use_session(self, key) -> None:
        st = getattr(self, "_sessions", {}).get(key)
        if not st:
            raise PortalError("Browser session for this client is no longer open")
        self._restore(st)
        self._cur_key = key
        try:
            self.page.bring_to_front()
        except Exception:
            pass

    def close_session(self, key) -> None:
        st = getattr(self, "_sessions", {}).pop(key, None)
        if not st:
            return
        try:
            st["ctx"].close()
        except Exception:
            pass
        if self._ctx is st["ctx"]:
            self._restore(self._default_state)

    def close(self) -> None:
        for key in list(getattr(self, "_sessions", {})):
            self.close_session(key)
        for obj, meth in ((self._ctx, "close"), (self._browser, "close"), (self._pw, "stop")):
            try:
                if obj:
                    getattr(obj, meth)()
            except Exception:
                pass
        self._pw = self._browser = self._ctx = self.page = self.new_page = self.old_page = None

    def screenshot(self, name: str) -> Optional[Path]:
        if not self.page:
            return None
        p = paths.SCREENSHOT_DIR / f"{time.strftime('%Y%m%d_%H%M%S')}_{re.sub(r'[^A-Za-z0-9_-]', '_', name)}.png"
        try:
            self.page.screenshot(path=str(p), full_page=True)
            return p
        except Exception:
            return None

    # ------------------------------------------------------------------ helpers
    def _find(self, candidates: list[str], timeout_ms: int = 4000, fmt: dict | None = None):
        """First visible locator among candidates or None."""
        deadline = time.time() + timeout_ms / 1000
        while True:
            for c in candidates:
                sel = c.format(**fmt) if fmt else c
                try:
                    loc = self.page.locator(sel)
                    n = loc.count()
                    for i in range(min(n, 10)):
                        el = loc.nth(i)
                        if el.is_visible():
                            return el
                except Exception:
                    continue
            if time.time() >= deadline:
                return None
            time.sleep(0.25)

    def _text(self) -> str:
        try:
            return self.page.inner_text("body", timeout=5000)
        except Exception:
            return ""

    def _wait_idle(self) -> None:
        try:
            self.page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        self._enable_semantics()

    # ---- Flutter support (new TRACES site, 2026) -------------------------------------
    def _is_flutter(self) -> bool:
        try:
            return bool(self.page.evaluate(
                "() => !!document.querySelector('flutter-view, flt-glass-pane, flt-semantics-placeholder')"))
        except Exception:
            return False

    def _enable_semantics(self, wait_s: float = 8.0) -> None:
        """The new TRACES portal is a Flutter web app drawn on a canvas. Its form fields and
        buttons only exist as HTML after Flutter's accessibility layer is switched on, which is
        done by clicking the hidden 'Enable accessibility' placeholder."""
        deadline = time.time() + wait_s
        while time.time() < deadline:
            try:
                state = self.page.evaluate(
                    """() => {
                        const ph = document.querySelector('flt-semantics-placeholder');
                        const n = document.querySelectorAll('flt-semantics').length;
                        if (n > 3) return 'on';
                        if (ph) { ph.click(); return 'clicked'; }
                        return document.querySelector('flutter-view, flt-glass-pane') ? 'loading' : 'html';
                    }""")
            except Exception:
                return
            if state in ("on", "html"):
                return
            time.sleep(0.4)

    def _type(self, el, text: str) -> None:
        """Type like a user. Flutter ignores values that are set without key events."""
        el.click()
        try:
            el.fill("")
        except Exception:
            pass
        el.press_sequentially(text, delay=35)

    def dump_page_map(self, name: str) -> Optional[Path]:
        """Save the labels of every field/button on the current page (no values, no passwords).
        Used to adapt selectors.json when TRACES changes its screens."""
        try:
            data = self.page.evaluate(
                r"""() => [...document.querySelectorAll('flt-semantics, input, textarea, select, button, a')]
                    .map(e => {
                        const b = e.getBoundingClientRect();
                        const own = e.tagName === 'FLT-SEMANTICS' && e.children.length ? '' : (e.innerText || '');
                        return [e.tagName.toLowerCase(), e.getAttribute('role') || e.type || '',
                                (e.getAttribute('aria-label') || '').replace(/\s+/g, ' ').slice(0, 300),
                                own.replace(/\s+/g, ' ').slice(0, 90), Math.round(b.x), Math.round(b.y)];
                    })
                    .filter(r => (r[2] || r[3] || r[0] === 'input') && r[0] !== 'flt-semantics-placeholder')""")
            p = paths.SCREENSHOT_DIR / f"{time.strftime('%Y%m%d_%H%M%S')}_{re.sub(r'[^A-Za-z0-9_-]', '_', name)}_pagemap.txt"
            lines = [f"URL: {self.page.url}", "tag | role/type | aria-label | text | x | y"]
            lines += [" | ".join(str(c) for c in r) for r in data]
            p.write_text("\n".join(lines), encoding="utf-8")
            return p
        except Exception:
            return None

    def _assist(self, ui: Interaction, title: str, message: str) -> None:
        """Ask user to perform a step in the visible browser; raise if they skip/abort.
        When Chrome runs in the background there is no window to work in: the item is marked
        'Needs attention' (with a screenshot) instead of waiting for the user."""
        tag = re.sub(r"[^A-Za-z0-9]+", "_", title)[:40]
        shot = self.screenshot(tag)
        self.dump_page_map(tag)
        if self.background:
            raise ManualAttention(f"{title} - TRACES needs a manual step"
                                  + (f" (screenshot {shot.name})" if shot else "")
                                  + ". Retry later, or switch on 'Show TRACES browser window' in Settings for this step")
        try:
            self.page.bring_to_front()
        except Exception:
            pass
        choice = ui.ask_manual(title, message, ("Done", "Skip", "Stop all"))
        if choice == "Stop all":
            raise UserAbort("Stopped by user")
        if choice != "Done":
            raise ManualAttention(f"{title}: skipped by user")

    @staticmethod
    def _select_matching(select_el, wanted: list[str]) -> bool:
        """Pick the <option> whose text matches any of wanted (case/space-insensitive)."""
        opts = select_el.locator("option")
        norm = lambda t: re.sub(r"\s+", "", t or "").lower()  # noqa: E731
        targets = [norm(w) for w in wanted]
        for i in range(opts.count()):
            o = opts.nth(i)
            t = norm(o.inner_text())
            v = norm(o.get_attribute("value") or "")
            if t in targets or v in targets:
                select_el.select_option(index=i)
                return True
        for i in range(opts.count()):
            t = norm(opts.nth(i).inner_text())
            if any(w and w in t for w in targets):
                select_el.select_option(index=i)
                return True
        return False

    # ------------------------------------------------------------------ login
    def _repair_browser(self) -> None:
        """Before a (re)try of the login: if Chrome closed the page or crashed, open a fresh one, so the
        retries do not all fail with 'Target page, context or browser has been closed'."""
        try:
            page_dead = self.page is None or self.page.is_closed()
            browser_dead = not (self._browser and self._browser.is_connected())
        except Exception:
            page_dead = browser_dead = True
        if not (page_dead or browser_dead):
            return
        log.warning("Chrome page was closed - opening a fresh one")
        key = getattr(self, "_cur_key", None)
        if browser_dead:
            for k in list(getattr(self, "_sessions", {})):
                self._sessions.pop(k, None)
            try:
                if self._browser:
                    self._browser.close()
            except Exception:
                pass
            self._launch(hidden_window=bool(getattr(self, "_hidden_window", False)))
        if key is not None:
            self.new_session(key)
        elif page_dead:
            try:
                self.page = self.new_page = self._ctx.new_page()
            except Exception:                      # the context itself is gone
                self._ctx = self._make_context()
                self.page = self.new_page = self._ctx.new_page()
            self.page.on("download", self._on_download)
            self._default_state = self._state()

    def login(self, user_id: str, password: str, tan: str, ui: Interaction, context: str) -> None:
        L = self.sel["login"]
        self._repair_browser()
        self.page.goto(self.s.get("login_url"), wait_until="domcontentloaded")
        self._wait_idle()
        for step in L.get("pre_login_steps", []):
            el = self._find([step], 3000)
            if el:
                try:
                    el.click()
                except Exception:
                    pass
                self._wait_idle()

        uid = self._find(L["user_id"], 20000)
        pwd = self._find(L["password"], 5000)
        if not (uid and pwd) and getattr(self, "_headless", False):
            self._relaunch_hidden_window()
            return self.login(user_id, password, tan, ui, context)
        if not (uid and pwd):
            self._assist(ui, "Login page not recognised",
                         f"{context}\n\nThe TRACES login fields could not be located automatically. "
                         "Please log in manually in the browser window (including CAPTCHA), then click Done.\n\n"
                         "(A screenshot and page map were saved in the Screenshots folder for support.)")
            self._confirm_logged_in(ui, context, assisted=True)
            return
        self._type(uid, user_id)
        self._type(pwd, password)
        tanf = self._find(L.get("tan") or [], 800) if L.get("tan") else None
        if tanf:
            self._type(tanf, tan)

        mode = "dialog" if self.background else self.s.get("captcha_mode", "dialog")
        cap_in = self._find(L["captcha_input"], 4000)
        if cap_in:
            if mode == "dialog":
                for _ in range(6):
                    png = self._captcha_png()
                    code = ui.ask_captcha(png, context)
                    if code != NEW_CAPTCHA:
                        break
                    # user could not read it: ask TRACES for a new picture
                    if not self._click_text(r"^\s*Refresh\s*CAPTCHA", roles=["button"], timeout=3):
                        self.page.goto(self.s.get("login_url"), wait_until="domcontentloaded")
                        self._wait_idle()
                        return self.login(user_id, password, tan, ui, context)
                    self.page.wait_for_timeout(1500)
                if code is None or code == NEW_CAPTCHA:
                    raise UserAbort("CAPTCHA entry cancelled")
                self._type(cap_in, code.strip())
                self._click_login(cap_in)
            else:
                self._assist(ui, "Enter CAPTCHA",
                             f"{context}\n\nType the CAPTCHA (verification code) in the browser window and "
                             "click Login there. Then click Done here.")
        else:
            self._click_login(pwd)
        self._wait_idle()
        self._confirm_logged_in(ui, context)

    def _click_login(self, fallback_el) -> None:
        self._login_before = {l.strip() for l in self._text().splitlines() if l.strip()}
        btn = self._find(self.sel["login"]["submit"], 4000)
        if btn:
            # Flutter keeps the (inner) button aria-disabled until it has processed the typed text
            for _ in range(24):
                try:
                    disabled = self.page.evaluate(
                        """() => [...document.querySelectorAll("flt-semantics[role='button']")]
                               .some(e => e.innerText.trim() === 'Login' && e.getAttribute('aria-disabled') === 'true')""")
                except Exception:
                    disabled = False
                if not disabled:
                    break
                time.sleep(0.25)
            btn.click()
        else:
            fallback_el.press("Enter")

    def _captcha_png(self) -> bytes:
        """Picture of the CAPTCHA only (falls back to the whole visible page)."""
        L = self.sel["login"]
        img = self._find(L.get("captcha_image") or [], 1500)
        if img:
            try:
                return img.screenshot()
            except Exception:
                pass
        # New Flutter portal: the CAPTCHA is an unlabelled image beside the
        # 'Read Aloud' / 'Refresh CAPTCHA' buttons.
        try:
            box = self.page.evaluate(
                """(words) => {
                    const btns = [...document.querySelectorAll('flt-semantics[role=button], button')]
                        .filter(b => words.some(w => (b.innerText || b.getAttribute('aria-label') || '')
                                                     .toLowerCase().includes(w)));
                    if (!btns.length) return null;
                    const rs = btns.map(b => b.getBoundingClientRect());
                    const top = Math.min(...rs.map(r => r.top)), bottom = Math.max(...rs.map(r => r.bottom));
                    const left = Math.min(...rs.map(r => r.left));
                    const imgs = [...document.querySelectorAll('flt-semantics[role=img], img')]
                        .map(e => e.getBoundingClientRect())
                        .filter(r => r.width > 60 && r.right <= left + 5 && r.bottom > top - 10 && r.top < bottom + 10);
                    if (imgs.length) { const r = imgs[0]; return {x: r.left, y: r.top, width: r.width, height: r.height}; }
                    return {x: Math.max(0, left - 360), y: top - 4, width: 360, height: bottom - top + 8};
                }""", [w.lower() for w in L.get("captcha_near_buttons", ["refresh captcha", "read aloud"])])
            if box and box["width"] > 10 and box["height"] > 10:
                return self.page.screenshot(clip=box)
        except Exception:
            pass
        return self.page.screenshot()

    def _on_login_page(self) -> bool:
        url = (self.page.url or "").lower()
        return any(k in url for k in self.sel["login"].get("login_url_markers", ["/auth/login", "login.xhtml"]))

    def _login_messages(self) -> list[str]:
        """Lines that appeared on the login page after Login was clicked (TRACES' alerts/toasts)."""
        before = getattr(self, "_login_before", set())
        return [l.strip() for l in self._text().splitlines()
                if l.strip() and l.strip() not in before and len(l.strip()) > 6]

    def _confirm_logged_in(self, ui: Interaction, context: str, assisted: bool = False) -> None:
        L = self.sel["login"]
        wait_s = float(self.s.get("login_wait_s") or 45)       # the new portal can be slow after Login
        deadline = time.time() + wait_s
        msgs: list[str] = []
        while time.time() < deadline:
            self._enable_semantics(1.5)
            if not self._on_login_page() or self._find(L["success_markers"], 300):
                return
            body = self._text().lower()
            # live TRACES (Dec 2026) does not expose the dialog's wording, only its Cancel / Continue buttons;
            # the login page itself has no Continue button, so a new 'Continue' line means this dialog
            dup_btn = any(re.fullmatch(L.get("duplicate_session_button", "^Continue$").strip("^$"), m.strip(), re.I)
                          for m in self._login_messages())
            if dup_btn or any(w in body for w in L.get("duplicate_session_words", [])):
                # "You've initiated login in another tab/browser window ... Continue" -> take over the session
                if self._click_text(L.get("duplicate_session_button", "^Continue$"), roles=["button"], timeout=3):
                    log.info("TRACES reported another open session for this user - clicked Continue")
                    self._wait_idle()
                    deadline = max(deadline, time.time() + wait_s)
                    continue
            msgs = self._login_messages()
            pw_words = L.get("password_notice_words", [])
            notice = [m for m in msgs if any(w in m.lower() for w in pw_words)]
            if notice or any(w in body for w in pw_words):
                if not getattr(self, "_pw_notice_logged", False):
                    self._pw_notice_logged = True
                    log.warning("TRACES notice: %s (update the password on TRACES soon)",
                                (notice[0] if notice else "password is about to expire")[:160])
                    self.dump_page_map("password_notice")
                if self._click_text(L.get("password_notice_dismiss", "^(OK|Close|Skip|Later)$"), roles=["button"],
                                    timeout=2):
                    log.info("Password notice dismissed - continuing the login")
                    self._wait_idle()
                    deadline = max(deadline, time.time() + wait_s)
                # the notice is not an error: leave it out of the checks below
                msgs = [m for m in msgs if not any(w in m.lower() for w in pw_words)
                        and not re.fullmatch(L.get("password_notice_dismiss", "^$"), m.strip(), re.I)]
                body = " ".join(l for l in body.splitlines() if not any(w in l for w in pw_words))
            joined = " | ".join(msgs).lower()
            # 1) phrases known from TRACES, checked on the whole page
            if any(w in body for w in L["captcha_error_words"]):
                raise CaptchaError(next((m for m in msgs if "captcha" in m.lower() or "verification" in m.lower()),
                                        "Incorrect CAPTCHA"))
            hit = next((w for w in L["credential_error_words"] if w in body), None)
            # 2) any NEW message after Login that talks about the CAPTCHA / the credentials
            if not hit and msgs:
                if any(k in joined for k in ("captcha", "verification code")):
                    raise CaptchaError(msgs[0][:200])
                if any(k in joined for k in L.get("credential_hint_words", [])):
                    hit = msgs[0]
            if hit:
                raise LoginError(next((m for m in msgs if m), "") or f"TRACES rejected the login ({hit})")
            time.sleep(0.8)
        if not assisted:
            shown = ("\n\nTRACES shows: " + " | ".join(msgs[:3])) if msgs else ""
            log.warning("Still on the login page after %ds%s", int(wait_s), (" - " + " | ".join(msgs[:3])) if msgs else "")
            self._assist(ui, "Login needs attention",
                         f"{context}\n\nTRACES did not leave the login page.{shown}\n\n"
                         "Complete it in the browser (or log in yourself) and click Done.")
            if not self._on_login_page() or self._find(L["success_markers"], 8000):
                return
        self.screenshot("login_unknown")
        raise PortalError(("TRACES: " + " | ".join(msgs[:2])) if msgs else "Login could not be confirmed")

    def logout(self) -> None:
        if self.old_page:
            try:
                self.page = self.old_page
                el = self._find(self.sel["logout"], 1500)
                if el:
                    el.click()
                self.old_page.close()
            except Exception:
                pass
            self.old_page = None
        self.page = self.new_page
        N = self.sel["new_site"]
        try:
            if self._click_text(N["profile_menu"], timeout=3) and self._click_text(N["logout"], timeout=3):
                time.sleep(1)
                self._click_text(N["logout_confirm"], timeout=2)
                self._wait_idle()
            else:
                el = self._find(self.sel["logout"], 1500)
                if el:
                    el.click()
                    self._wait_idle()
        except Exception:
            pass
        try:
            self._ctx.clear_cookies()
            self.page.evaluate("() => { try { localStorage.clear(); sessionStorage.clear(); } catch (e) {} }")
        except Exception:
            pass

    # ------------------------------------------------------------------ navigation
    def _goto_form_page(self, portal_name: str) -> bool:
        url = (self.sel.get("direct_urls") or {}).get(portal_name, "")
        if url:
            self.page.goto(url, wait_until="domcontentloaded")
            self._wait_idle()
            return True
        menu = self._find(self.sel["menu"]["downloads"], 8000)
        if not menu:
            return False
        menu.hover()
        time.sleep(0.4)
        # exact text match matters: "Form 16" must not click "Form 16A"
        link = None
        try:
            cand = self.page.get_by_role("link", name=portal_name, exact=True)
            if cand.count() and cand.first.is_visible():
                link = cand.first
        except Exception:
            link = None
        if not link:
            menu.click()
            time.sleep(0.4)
            link = self._find(self.sel["menu"]["form_link"], 4000, fmt={"form": portal_name})
        if not link:
            return False
        link.click()
        self._wait_idle()
        return True

    def _goto_requested_downloads(self) -> bool:
        url = (self.sel.get("direct_urls") or {}).get("requested_downloads", "")
        if url:
            self.page.goto(url, wait_until="domcontentloaded")
            self._wait_idle()
            return True
        menu = self._find(self.sel["menu"]["downloads"], 8000)
        if not menu:
            return False
        menu.hover()
        time.sleep(0.4)
        link = self._find(self.sel["menu"]["requested_downloads"], 4000)
        if not link:
            menu.click()
            link = self._find(self.sel["menu"]["requested_downloads"], 4000)
        if not link:
            return False
        link.click()
        self._wait_idle()
        return True

    # ------------------------------------------------------------------ new (Flutter) portal helpers
    def _click_text(self, pattern: str, roles: Optional[list[str]] = None, timeout: float = 6,
                    fmt: Optional[dict] = None) -> bool:
        """Click (real mouse click) the visible Flutter element whose text/label matches regex."""
        if fmt:
            pattern = pattern.format(**fmt)
        deadline = time.time() + timeout
        while True:
            self._enable_semantics(1)
            try:
                pt = self.page.evaluate(
                    r"""([pat, roles]) => {
                        const rx = new RegExp(pat, 'i');
                        const els = [...document.querySelectorAll('flt-semantics, button, a, [role]')];
                        const hits = els.filter(e => {
                            if (roles && roles.length && !roles.includes(e.getAttribute('role') || '')) return false;
                            const t = ((e.children.length ? '' : e.innerText) || e.getAttribute('aria-label') || '')
                                      .replace(/\s+/g, ' ').trim();
                            if (!rx.test(t)) return false;
                            const r = e.getBoundingClientRect();
                            return r.width > 2 && r.height > 2 && e.getAttribute('aria-disabled') !== 'true';
                        });
                        if (!hits.length) return null;
                        const e = hits[0];
                        let r = e.getBoundingClientRect();
                        const vis = r.top >= 0 && r.bottom <= window.innerHeight && r.left >= 0 && r.right <= window.innerWidth;
                        if (!vis) { e.scrollIntoView({block: 'center'}); return {scrolled: true}; }
                        return {x: r.left + r.width / 2, y: r.top + r.height / 2};
                    }""", [pattern, roles or []])
            except Exception:
                pt = None
            if pt and pt.get("scrolled"):
                self.page.wait_for_timeout(700)       # let Flutter finish scrolling, then measure again
                continue
            if pt:
                time.sleep(0.2)
                self.page.mouse.click(pt["x"], pt["y"])
                time.sleep(0.5)
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.4)

    def _click_text_exists(self, pattern: str) -> bool:
        try:
            return bool(self.page.evaluate(
                r"""(pat) => { const rx = new RegExp(pat, 'i');
                    return [...document.querySelectorAll('flt-semantics[role=button]')]
                        .some(e => rx.test((e.innerText || e.getAttribute('aria-label') || '').replace(/\s+/g, ' '))); }""",
                pattern))
        except Exception:
            return True

    # visible labels on the page (used to see which entries a drop-down added when it opened)
    _LABELS_JS = r"""() => [...document.querySelectorAll('flt-semantics, [role=option], [role=menuitem]')]
        .filter(e => { const r = e.getBoundingClientRect(); e.dataset.tdlPre = '1'; return r.width > 2 && r.height > 2; })
        .map(e => ((e.children.length ? '' : e.innerText) || e.getAttribute('aria-label') || '')
                   .replace(/,/g, ' ').replace(/\s+/g, ' ').trim())
        .filter(t => t)"""

    _OPTIONS_JS = r"""([value, mode, before]) => {
        // drop-down entries read e.g. "Form No. 131 not selected 1 of 2" / "2026-27 selected 1 of 1";
        // since Dec 2026 TRACES separates the parts with commas: "Form No. 131, not selected, 1 of 2".
        // Entries are also recognised simply as labels that appeared when the drop-down opened.
        const lab = e => ((e.children.length ? '' : e.innerText) || e.getAttribute('aria-label') || '')
                         .replace(/,/g, ' ').replace(/\s+/g, ' ').trim();
        const nav = t => /combo box|submenu|\bmenu \d+ of|link \d+ of|list with/i.test(t);
        const fresh = e => !e.dataset.tdlPre;          // not on the page before the drop-down opened
        const isOpt = (e, t) => !nav(t) && (/\b\d+\s+of\s+\d+$/i.test(t) ||
                                (before && before.length && (fresh(e) || !before.includes(t))));
        const nodes = [...document.querySelectorAll('flt-semantics, [role=option], [role=menuitem]')]
            .filter(e => { const r = e.getBoundingClientRect(); const t = lab(e);
                           return r.width > 2 && r.height > 2 && t && t.length < 120 && isOpt(e, t); })
            .sort((x, y) => (fresh(y) ? 1 : 0) - (fresh(x) ? 1 : 0));   // new entries first
        const labels = nodes.map(lab);
        if (mode === 'list') return {labels};
        const norm = t => t.toLowerCase().replace(/,/g, ' ').replace(/\s+/g, ' ').trim();
        const v = norm(value);
        const hit = nodes.find(e => norm(lab(e)).startsWith(v + ' ') || norm(lab(e)) === v);
        if (!hit) return {labels, found: false};
        let r = hit.getBoundingClientRect();
        if (r.top < 0 || r.bottom > window.innerHeight) { hit.scrollIntoView({block: 'nearest'}); r = hit.getBoundingClientRect(); }
        if (mode === 'jsclick') { hit.click(); return {labels, found: true, clicked: 'js'}; }
        if (mode === 'pointer') {
            const o = {bubbles: true, cancelable: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2,
                       pointerId: 1, pointerType: 'mouse', button: 0, buttons: 1, isPrimary: true};
            hit.dispatchEvent(new PointerEvent('pointerdown', o));
            hit.dispatchEvent(new PointerEvent('pointerup', Object.assign({}, o, {buttons: 0})));
            hit.click();
            return {labels, found: true, clicked: 'pointer'};
        }
        return {labels, found: true, x: r.left + r.width / 2, y: r.top + r.height / 2};
    }"""

    # open a drop-down without the mouse: Flutter's accessibility 'tap' (click on the semantics node),
    # or keyboard focus + Enter
    _OPEN_COMBO_JS = r"""([cp, how]) => { const rc = new RegExp(cp, 'i');
        const e = [...document.querySelectorAll('flt-semantics[role=button], [role=combobox]')].find(x =>
            rc.test((x.innerText || x.getAttribute('aria-label') || '').replace(/\s+/g, ' ')));
        if (!e) return false;
        e.scrollIntoView({block: 'center'});
        if (how === 'tap') e.click(); else { e.setAttribute('tabindex', e.getAttribute('tabindex') || '0'); e.focus(); }
        return true; }"""

    def _combo_value_shown(self, combo_pattern: str, value: str) -> bool:
        """True when the combo box now shows the chosen value, e.g.
        'Form No. 131, selected. Form Type , is required, , combo box, collapsed'."""
        try:
            return bool(self.page.evaluate(
                r"""([cp, v]) => { const rc = new RegExp(cp, 'i');
                    const ws = t => t.replace(/\s+/g, ' ').trim().toLowerCase();
                    const norm = t => ws(t.replace(/,/g, ' '));      // 'Form No. 131, selected' = 'Form No. 131 selected'
                    return [...document.querySelectorAll('flt-semantics[role=button], [role=combobox]')].some(e => {
                        const raw = ws(e.innerText || e.getAttribute('aria-label') || '');
                        return rc.test(raw) && raw.includes('combo box') && norm(raw).startsWith(norm(v)); }); }""",
                [combo_pattern, value]))
        except Exception:
            return False

    def _open_combo(self, combo_pattern: str, how: str) -> bool:
        if how == "mouse":
            return self._click_text(combo_pattern, roles=["button"], timeout=8)
        try:
            if not self.page.evaluate(self._OPEN_COMBO_JS, [combo_pattern, how]):
                return False
            if how == "key":
                self.page.wait_for_timeout(200)
                self.page.keyboard.press("Enter")
            return True
        except Exception:
            return False

    def _combo(self, combo_pattern: str, option_pattern: str) -> bool:
        """Flutter drop-down: open the combo box, pick the entry, and check the combo shows it.
        TRACES' drop-down does not always react to a mouse click, so it is opened in three ways in turn
        (mouse click, Flutter accessibility tap, keyboard Enter), and an entry is picked by mouse click,
        Flutter tap or pointer events."""
        value = re.sub(r"\\(.)", r"\1", option_pattern.split("\\s+(not")[0].lstrip("^"))
        if self._combo_value_shown(combo_pattern, value):
            return True
        if getattr(self, "_combo_keys_mode", False):    # learnt earlier in this session
            if self._combo_by_keys(combo_pattern, value):
                return True
        seen: list = []
        dumped = tried_keys = False
        for how, pick in (("mouse", "mouse"), ("tap", "jsclick"), ("key", "mouse"), ("tap", "pointer"), ("mouse", "jsclick")):
            self._enable_semantics(1)
            try:
                before = self.page.evaluate(self._LABELS_JS)
            except Exception:
                before = []
            if not self._open_combo(combo_pattern, how):
                if how == "mouse":
                    log.warning("Drop-down not found on the TRACES page: %s", combo_pattern)
                    return False
                continue
            info = None
            for _ in range(12):                        # wait up to ~3 s for the entries to appear
                self.page.wait_for_timeout(250)
                try:
                    info = self.page.evaluate(self._OPTIONS_JS, [value, pick, before])
                except Exception:
                    info = None
                if info and info.get("found"):
                    break
            if info and info.get("labels"):
                seen = info["labels"]
            if info and info.get("found"):
                if pick == "mouse":
                    self.page.wait_for_timeout(200)
                    self.page.mouse.click(info["x"], info["y"])
                self.page.wait_for_timeout(900)
                if self._combo_value_shown(combo_pattern, value):
                    if how != "mouse" or pick != "mouse":
                        log.info("TRACES drop-down: '%s' chosen (opened by %s, picked by %s)", value, how, pick)
                    return True
            else:
                try:
                    blank = self._labelled_count() < 3
                except Exception:
                    blank = False
                if blank:
                    # the open list hides the whole accessibility layer (live TRACES, Dec 2026):
                    # use the keyboard for this and every later drop-down of the session
                    if not dumped:
                        tag = "dropdown_open_" + re.sub(r"[^A-Za-z0-9]+", "_", value)[:24]
                        self.dump_page_map(tag)
                        self.screenshot(tag)
                    try:
                        self.page.keyboard.press("Escape")
                    except Exception:
                        pass
                    self.page.wait_for_timeout(500)
                    tried_keys = True
                    if self._combo_by_keys(combo_pattern, value):
                        self._combo_keys_mode = True
                        return True
                    break
            if not (info and info.get("found")) and not dumped:
                # keep what the page showed while the drop-down was (supposed to be) open
                dumped = True
                tag = "dropdown_open_" + how + "_" + re.sub(r"[^A-Za-z0-9]+", "_", value)[:24]
                self.dump_page_map(tag)
                self.screenshot(tag)
            try:
                self.page.keyboard.press("Escape")
            except Exception:
                pass
            self.page.wait_for_timeout(500)
        if not tried_keys and self._combo_by_keys(combo_pattern, value):
            return True
        log.warning("Could not choose '%s' in the TRACES drop-down; entries shown: %s",
                    value, "; ".join(seen[:12]) or "none")
        self.dump_page_map("dropdown_" + re.sub(r"[^A-Za-z0-9]+", "_", value)[:30])
        return False

    @staticmethod
    def _key_guess(value: str) -> int:
        """Expected position of an entry in TRACES' list (0 = first), tried before any other."""
        m = re.fullmatch(r"Q([1-4])", value.strip(), re.I)
        if m:
            return int(m.group(1)) - 1
        m = re.search(r"\b(130|131|133)$", value.strip())
        if m:
            return {"130": 0, "131": 0, "133": 1}[m.group(1)]
        return 0

    def _shown_value(self, combo_pattern: str) -> str:
        """What the combo box shows now, e.g. 'Form No. 133' from 'Form No. 133, selected. Form Type ...'."""
        try:
            return self.page.evaluate(
                r"""(cp) => { const rc = new RegExp(cp, 'i');
                    const e = [...document.querySelectorAll('flt-semantics[role=button], [role=combobox]')]
                        .find(x => rc.test((x.innerText || x.getAttribute('aria-label') || '').replace(/\s+/g, ' ')));
                    return e ? (e.innerText || e.getAttribute('aria-label') || '').split(', selected')[0].trim() : ''; }""",
                combo_pattern) or ""
        except Exception:
            return ""

    def _labelled_count(self) -> int:
        try:
            return int(self.page.evaluate("""() => [...document.querySelectorAll('flt-semantics')].filter(e =>
                (e.getAttribute('aria-label') || (e.children.length ? '' : e.innerText) || '').trim()).length"""))
        except Exception:
            return 99

    def _combo_rect(self, combo_pattern: str) -> Optional[dict]:
        try:
            return self.page.evaluate(
                r"""(cp) => { const rc = new RegExp(cp, 'i');
                    const e = [...document.querySelectorAll('flt-semantics[role=button], [role=combobox]')]
                        .find(x => rc.test((x.innerText || x.getAttribute('aria-label') || '').replace(/\s+/g, ' ')));
                    if (!e) return null; const r = e.getBoundingClientRect();
                    return {x: r.left + r.width / 2, bottom: r.bottom, h: r.height}; }""", combo_pattern)
        except Exception:
            return None

    def _combo_by_keys(self, combo_pattern: str, value: str, max_entries: int = 12) -> bool:
        """Live TRACES (Dec 2026): while its drop-down list is open the page has no labelled
        accessibility nodes, so the entries cannot be read (they are drawn, and the first one is
        highlighted). Choose blind instead and check the combo box shows the wanted value afterwards:
          a) keyboard: Down k times from the highlighted first entry, Enter;
          b) mouse: click the k-th entry, drawn in rows of ~47 px right under the combo box.
        The expected position is tried first and every position learnt is remembered, because each
        wrong pick is a real selection on TRACES (and may show an alert for that wrong period)."""
        known = self.__dict__.setdefault("_key_index", {}).setdefault(combo_pattern, {})   # value -> k
        if value in known:
            order = [known[value]]
        else:
            g = self._key_guess(value)
            order = [g] + [k for k in range(max_entries) if k != g and k not in known.values()]
        log.info("TRACES drop-down: choosing '%s' without reading the list", value)
        kb = self.page.keyboard
        row = float(self.s.get("dropdown_row_px") or 47)
        for k in order:
            for how in ("keys", "click"):
                self._enable_semantics(2)
                rect = self._combo_rect(combo_pattern)
                if not rect or not self._open_combo(combo_pattern, "mouse"):
                    return False
                self.page.wait_for_timeout(900)
                if self._labelled_count() >= 3 and self.page.evaluate(self._OPTIONS_JS, [value, "list", []]).get("labels"):
                    kb.press("Escape")                # the list can be read: not a case for this
                    self.page.wait_for_timeout(400)
                    return False
                if how == "keys":
                    for _ in range(k):
                        kb.press("ArrowDown")
                    self.page.wait_for_timeout(150)
                    kb.press("Enter")
                else:
                    self.page.mouse.click(rect["x"], rect["bottom"] + 10 + row * (k + 0.5))
                self.page.wait_for_timeout(1200)
                self._enable_semantics(3)
                shown = self._shown_value(combo_pattern)
                if self._combo_value_shown(combo_pattern, value):
                    known[value] = k
                    log.info("TRACES drop-down: '%s' chosen (entry %d, %s)", value, k + 1, how)
                    return True
                if self._labelled_count() < 3:        # list still open: close it
                    kb.press("Escape")
                    self.page.wait_for_timeout(500)
                if shown and not shown.lower().startswith("select "):
                    known[shown] = k                  # learnt where that entry is
                    # a wrong pick may make TRACES show an alert for that period: not about ours
                    self.__dict__.setdefault("_key_alerts", set()).update(self._alert_lines())
                    break                             # this k is another entry: next k
        return False

    def _use_new_site(self) -> None:
        if self.new_page and self.page is not self.new_page:
            self.page = self.new_page
            try:
                self.page.bring_to_front()
            except Exception:
                pass

    def _open_new_cert_page(self) -> bool:
        N = self.sel["new_site"]
        if N["cert_url_part"] in (self.page.url or ""):
            return True
        if self._click_text(N["menu_downloads"], roles=["button"], timeout=8):
            if self._click_text(N["menu_certificate"], timeout=5):
                self._wait_idle()
                if N["cert_url_part"] in (self.page.url or ""):
                    return True
        try:
            self.page.goto(N["cert_url"], wait_until="domcontentloaded")
            self._wait_idle()
            time.sleep(2)
            self._enable_semantics()
        except Exception:
            pass
        return N["cert_url_part"] in (self.page.url or "") and not self._on_login_page()

    def _fresh_cert_page(self) -> bool:
        """Start every request from a clean certificate page: no left-over alert, selection or dialog
        from the previous quarter (e.g. after 'No statement is available for the selected period')."""
        N = self.sel["new_site"]
        try:
            self.page.keyboard.press("Escape")
        except Exception:
            pass
        self._click_text(N["close_alert"], roles=["button"], timeout=0.5)
        self._click_text(N["close_dialog"], roles=["button"], timeout=0.5)
        if not self._open_new_cert_page():
            return False
        try:
            self.page.reload(wait_until="domcontentloaded")
            self._wait_idle()
            time.sleep(1.0)
            self._enable_semantics()
        except Exception:
            pass
        if self._on_login_page():
            return False
        if N["cert_url_part"] not in (self.page.url or ""):
            return self._open_new_cert_page()
        return True

    def _no_data_alert(self, ignore: Optional[set] = None) -> Optional[str]:
        """Text of a TRACES 'no statement / no data for this period' alert, if one is on screen."""
        N = self.sel["new_site"]
        for line in self._text().splitlines():
            low = line.strip().lower()
            if low and low not in (ignore or set()) and any(w in low for w in N["no_data_alerts"]):
                return line.strip()[:200]
        return None

    def _alert_lines(self) -> set:
        N = self.sel["new_site"]
        return {l.strip().lower() for l in self._text().splitlines()
                if any(w in l.lower() for w in N["no_data_alerts"])}

    def _fill_request_form(self, pf: years.PortalForm, quarter: str) -> bool:
        N = self.sel["new_site"]
        self._click_text(N["reset"], roles=["button"], timeout=1)
        for name, combo, opt in (("Form Type", N["combo_form"], N["option_form"].format(form=re.escape(pf.form))),
                                 ("Tax year", N["combo_year"], N["option_year"].format(year=re.escape(pf.year)))):
            if not self._combo(combo, opt):
                log.warning("TRACES request form: could not choose %s (%s %s %s)", name, pf.form, pf.year, quarter)
                return False
        stale = self._alert_lines()          # alerts already on screen are not about this quarter
        self._key_alerts = set()
        quarter_ok = self._combo(N["combo_quarter"], N["option_quarter"].format(quarter=quarter))
        stale |= getattr(self, "_key_alerts", set())   # shown for a wrong keyboard pick on the way
        # TRACES answers an empty period straight away, e.g. "No statement is available for the
        # selected period. Please choose a valid period to generate the certificate."
        for _ in range(3):
            alert = self._no_data_alert(ignore=stale)
            if alert:
                self._last_alert_quarter = quarter
                raise NoDataError(alert)
            time.sleep(0.5)
        self._stale_alerts = stale
        if not quarter_ok:
            log.warning("TRACES request form: could not choose Quarter %s (%s %s)", quarter, pf.form, pf.year)
            return False
        if not self._click_text(N["radio_all_pans"], timeout=4):
            log.warning("TRACES request form: 'All PANs' option not found (%s %s %s)", pf.form, pf.year, quarter)
            self.dump_page_map("all_pans_missing")
            return False
        return True

    def _new_lines(self, before: set) -> str:
        return " | ".join(l.strip() for l in self._text().splitlines() if l.strip() and l.strip() not in before)

    def _request_new(self, pf: years.PortalForm, quarter: str, kyc: Optional[dict],
                     ui: Interaction, context: str) -> RequestOutcome:
        """Always initiates a fresh request. If TRACES refuses a duplicate for the same period, the
        earlier request is used. 'Return not filed / no data' is reported as NoDataError."""
        N = self.sel["new_site"]
        desc = f"Form No. {pf.form} | Tax Year {pf.year} | {quarter} | All PANs"
        syn = f"T{pf.form}-{pf.year}-{quarter}"
        if not self._fresh_cert_page():
            self._assist(ui, "Open certificate page",
                         f"{context}\n\nPlease open Downloads > Download TDS/TCS Certificate in the browser, "
                         "then click Done.")
        if self.s.get("reuse_existing_requests", False):
            existing = self._existing_request(syn)
            if existing:
                return existing
        ok = self._fill_request_form(pf, quarter)
        if not ok:                                   # one clean retry from a reloaded page
            self._fresh_cert_page()
            ok = self._fill_request_form(pf, quarter)
        before = {l.strip() for l in self._text().splitlines() if l.strip()}
        clicked = ok and self._click_text(N["initiate"], roles=["button"], timeout=5)
        if ok and not clicked:
            log.warning("TRACES request form filled for %s, but 'Initiate Request' is missing or disabled", desc)
            self.screenshot("initiate_not_clickable")
            self.dump_page_map("initiate_not_clickable")
        if clicked:
            self._wait_idle()
            time.sleep(1.5)
            self._enable_semantics()
            self._click_text(N["confirm"], roles=["button"], timeout=2)   # "Are you sure? Proceed"
            alert = self._no_data_alert(ignore=getattr(self, "_stale_alerts", set()))
            if alert:
                raise NoDataError(alert)
            news = self._new_lines(before).lower()
            if any(w in news for w in N["no_data_words"]):
                raise NoDataError(self._new_lines(before)[:200] or "Return not filed / no data for this period")
            if any(w in news for w in N["already_words"]):
                existing = self._existing_request(syn, refresh=True)
                if existing:
                    return existing
            self._cards_cache = None
            return RequestOutcome(syn, "Initiated")
        # Initiate not possible: TRACES does not allow a second request while one exists for the period
        alert = self._no_data_alert(ignore=getattr(self, "_stale_alerts", set()))
        if alert:
            raise NoDataError(alert)
        news = self._new_lines(before).lower() if ok else ""
        if any(w in news for w in N["no_data_words"]):
            raise NoDataError("Return not filed / no data for this period")
        existing = self._existing_request(syn, refresh=True)
        if existing:
            return existing
        self._assist(ui, "Select period",
                     f"{context}\n\nPlease select: {desc}\nand click 'Initiate Request' in the browser. "
                     "When the confirmation is shown, click Done.")
        self._wait_idle()
        return self._after_submit(pf, quarter, kyc, ui, context, desc, new_site=True)

    def _after_submit(self, pf, quarter, kyc, ui, context, desc, new_site: bool) -> RequestOutcome:
        R = self.sel["request"]
        N = self.sel["new_site"]
        body = self._text().lower()
        if any(w in body for w in R["no_data_words"]) and not self._find(R["kyc_marker"], 1000):
            raise NoDataError(self._first_message() or "Portal reports no data for this period")
        req = self._extract_request_no()
        if not req and self._find(R["kyc_marker"], 5000):
            self._do_kyc(kyc, ui, context, desc)
            self._click_text(N["confirm"], roles=["button"], timeout=2) if new_site else None
            req = self._extract_request_no()
        if new_site:
            self._cards_cache = None   # list changed - read it again next time
        if not req and new_site and any(w in self._text().lower() for w in N["already_words"]):
            existing = self._existing_request(f"T{pf.form}-{pf.year}-{quarter}", refresh=True)
            if existing:
                return existing
        if not req and new_site and any(w in self._text().lower() for w in N["success_words"]):
            # New portal may only show the request in 'Initiated & Available Files'
            req = f"T{pf.form}-{pf.year}-{quarter}"
            self.dump_page_map("request_confirmation")
            return RequestOutcome(req, "Initiated (no request number shown)")
        if not req:
            body = self._text().lower()
            if any(w in body for w in R["no_data_words"]):
                raise NoDataError(self._first_message() or "No data")
            self._assist(ui, "Request number not found",
                         f"{context}\n{desc}\n\nThe request number could not be read. If TRACES shows an error, "
                         "resolve it in the browser. When the request is confirmed, click Done.")
            req = self._extract_request_no()
            if not req and new_site:
                req = f"T{pf.form}-{pf.year}-{quarter}"
        if not req:
            self.screenshot("no_request_no")
            raise PortalError("Request submitted but no request number could be read")
        return RequestOutcome(req)

    _CARD_JS = r"""(rx) => {
        const R = new RegExp(rx.card, 'i');
        return [...document.querySelectorAll('flt-semantics[role=group], flt-semantics[aria-label]')]
            .filter(g => g.getBoundingClientRect().width > 0 && R.test((g.getAttribute('aria-label') || '').replace(/\s+/g, ' ')))
            .map(g => (g.getAttribute('aria-label') || '').replace(/\s+/g, ' '));
    }"""

    def _parse_cards(self) -> list[RequestRow]:
        N = self.sel["new_site"]
        rows = []
        for label in self.page.evaluate(self._CARD_JS, {"card": N["card_regex"]}):
            f = re.search(N["card_form"], label, re.I)
            y = re.search(N["card_year"], label, re.I)
            q = re.search(N["card_quarter"], label, re.I)
            st = re.search(N["card_status"], label, re.I)
            if f and y and q:
                rows.append(RequestRow(f"T{f.group(1)}-{y.group(1)}-{q.group(1)}",
                                       (st.group(1).strip() if st else "Request Initiated"), label[:300], "", "new"))
        return rows

    def _open_all_requests(self) -> bool:
        N = self.sel["new_site"]
        if self.page.evaluate(self._CARD_JS, {"card": N["card_regex"]}):
            return True
        if self._click_text(N["view_all_requests"], roles=["button"], timeout=4):
            for _ in range(10):
                self.page.wait_for_timeout(500)
                self._enable_semantics(1)
                if self.page.evaluate(self._CARD_JS, {"card": N["card_regex"]}):
                    return True
        return False

    def _existing_request(self, syn: str, refresh: bool = False) -> Optional[RequestOutcome]:
        """Earlier request for this period that is still usable (processing or ready, link not expired)."""
        N = self.sel["new_site"]
        if refresh or getattr(self, "_cards_cache", None) is None:
            try:
                self._cards_cache = {r.request_no: r for r in self._list_new()}
            except Exception as exc:
                log.debug("Could not read existing requests: %s", exc)
                self._cards_cache = {}
            self._click_text(N["close_dialog"], roles=["button"], timeout=1)   # close 'All Initiated Requests'
        row = self._cards_cache.get(syn)
        if not row:
            return None
        st = classify_status(row.status)
        if st in ("EXPIRED", "FAILED"):
            return None
        log.info("%s already initiated earlier on TRACES (%s) - using it instead of a new request", syn, row.status)
        return RequestOutcome(syn, f"Already initiated earlier - {row.status}")

    def _list_new(self) -> list[RequestRow]:
        """Current status of all requests on the new portal. Always read from a freshly loaded page:
        the 'All Initiated Requests' box and the page cards show the status as it was when they were
        opened, so re-reading an open box would never see 'Ready for Download'."""
        N = self.sel["new_site"]
        self._use_new_site()
        n_api = len(self._api_lists)
        if not self._fresh_cert_page():
            raise PortalError("Download TDS/TCS Certificate page not found")
        rows: list[RequestRow] = []
        # the latest request's card has a 'Refresh' button that updates its status on the spot
        if self._click_text(N["refresh_card"], roles=["button"], timeout=3):
            self.page.wait_for_timeout(3000)
            self._enable_semantics(1)
        text_rows = self._list_new_text()
        api_rows = self._rows_from_api(since=n_api)
        rows += text_rows + api_rows
        card_rows: list[RequestRow] = []
        try:   # 'Initiated & Available Files (0)': nothing to read in the box, no retry / warning needed
            none_open = bool(self.page.evaluate(r"""() => [...document.querySelectorAll('flt-semantics')].some(e =>
                /Initiated\s*&\s*Available Files\s*\(0\)/i.test(e.innerText || e.getAttribute('aria-label') || ''))"""))
        except Exception:
            none_open = False
        for attempt in range(1 if none_open else 2):   # live box can be slow to fill: one more, longer try
            if not self._click_text(N["view_all_requests"], roles=["button"], timeout=4 + 4 * attempt):
                continue
            for _ in range(12 + 12 * attempt):
                self.page.wait_for_timeout(500)
                self._enable_semantics(1)
                if self.page.evaluate(self._CARD_JS, {"card": N["card_regex"]}):
                    break
            for _page in range(25):
                card_rows += self._parse_cards()
                if not self._click_text(N["next_page"], roles=["button"], timeout=0.5):
                    break
                self.page.wait_for_timeout(1500)
            if not card_rows and not none_open:
                log.warning("TRACES 'View All Initiated Requests': no request cards could be read (try %d)",
                            attempt + 1)
                self.dump_page_map("view_all_no_cards")
            self._click_text(N["close_dialog"], roles=["button"], timeout=1.5)
            if card_rows:
                break
            self.page.wait_for_timeout(1500)
        rows += card_rows
        if not rows:
            self.dump_page_map("new_requests_list")
        # several requests may exist for one period (old ones with expired links, a new one in progress):
        # a valid file wins, then a request still being prepared; expired / failed ones count last
        rank = {"AVAILABLE": 5, "NO_DATA": 4, "REQUESTED": 3, "FAILED": 1, "EXPIRED": 0}
        best: dict[str, RequestRow] = {}
        for r in rows:  # same period seen in several places -> keep the most advanced status
            cur = best.get(r.request_no)
            if not cur or rank.get(classify_status(r.status), 0) > rank.get(classify_status(cur.status), 0):
                best[r.request_no] = r
        log.info("TRACES request status: %s  [page card %d, portal data %d, list %d]",
                 ", ".join(f"{k}={v.status[:40]}" for k, v in sorted(best.items())) or "nothing found",
                 len(text_rows), len(api_rows), len(card_rows))
        return list(best.values())

    def _rows_from_api(self, since: int = 0) -> list[RequestRow]:
        """Parse the JSON lists the portal itself loaded (getActiveRequests / request-history)."""
        rows: list[RequestRow] = []
        for resp in self._api_lists[since:][-6:]:
            try:
                data = resp.json()
            except Exception:
                continue
            items: list = []

            def walk(o):
                if isinstance(o, dict):
                    if any(isinstance(v, (str, int)) for v in o.values()):
                        items.append(o)
                    for v in o.values():
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)
            walk(data)
            for it in items:
                vals = {str(k).lower(): ("" if v is None else str(v)) for k, v in it.items()
                        if isinstance(v, (str, int, float)) or v is None}
                blob = " | ".join(vals.values())
                form = next((v for k, v in vals.items() if "form" in k and re.fullmatch(r"(?:form\s*(?:no\.?)?\s*)?13[0-3]", v.strip(), re.I)), None)
                form = re.search(r"13[0-3]", form).group(0) if form else None
                year = re.search(r"\b(20\d{2}-\d{2})\b", blob)
                q = next((v.upper() for k, v in vals.items() if "quarter" in k and re.fullmatch(r"q?[1-4]", v.strip(), re.I)), None)
                status = next((v for k, v in vals.items() if "status" in k and v and not v.isdigit()), "")
                exp_raw = next((v for k, v in vals.items() if "expir" in k and v), "")
                exp = _parse_date(exp_raw) if exp_raw else None
                if exp and status and "valid till" not in status.lower():
                    status = f"{status} | Link Valid till {exp.strftime('%d-%b-%Y')}"
                if form and year and q:
                    q = q if q.startswith("Q") else f"Q{q}"
                    rows.append(RequestRow(f"T{form}-{year.group(1)}-{q}", status or "Request Initiated",
                                           "api", "", "new"))
            if items and not getattr(self, "_api_shape_logged", False):
                # one line per session describing the portal's list format (field names + status values only)
                self._api_shape_logged = True
                st_vals = sorted({str(v)[:40] for it in items for k, v in it.items() if "status" in str(k).lower()})
                log.info("Portal request data: %d record(s); fields %s; status values %s",
                         len(items), sorted({str(k) for it in items for k in it})[:25], st_vals[:10])
        return rows

    def _list_new_text(self) -> list[RequestRow]:
        """Fallback: read the 'latest request' card on the main page from plain text."""
        N = self.sel["new_site"]
        lines = [l.strip() for l in self._text().splitlines() if l.strip()]
        status_rx = re.compile(N["status_regex"], re.I)
        rows: list[RequestRow] = []
        for i, line in enumerate(lines):
            m = status_rx.search(line)
            if not m or any(w in line.lower() for w in N["success_words"]):
                continue
            window = " | ".join(lines[max(0, i - 8): i + 3])
            form = re.search(r"\b(13[0-3])\b", window)
            yr = re.search(r"\b(20\d{2}-\d{2})\b", window)
            q = re.search(r"\b(Q[1-4])\b", window)
            if form and yr and q:
                rows.append(RequestRow(f"T{form.group(1)}-{yr.group(1)}-{q.group(1)}", m.group(0), window[:300], "", "new"))
        return rows

    def _card_download_point(self, request_no: str) -> Optional[dict]:
        N = self.sel["new_site"]
        m = re.match(r"T(\d+)-(\d{4}-\d{2})-(Q\d)", request_no)
        if not m:
            return None
        return self.page.evaluate(
            r"""([rx, form, year, q, btnPat]) => {
                const R = new RegExp(rx, 'i'), B = new RegExp(btnPat, 'i');
                const ok = l => new RegExp('Form\\s+(?:Form\\s+)?' + form + '\\b', 'i').test(l)
                    && l.includes(year) && new RegExp('Quarter\\s+(?:Quarter\\s+)?' + q + '\\b', 'i').test(l);
                // the same period can have several cards (old requests with expired links have no
                // Download button) - use the first card that does have one
                const cards = [...document.querySelectorAll('flt-semantics[aria-label]')]
                    .filter(g => g.getBoundingClientRect().width > 0 && R.test((g.getAttribute('aria-label') || '').replace(/\s+/g, ' '))
                               && ok((g.getAttribute('aria-label') || '').replace(/\s+/g, ' ')));
                // every card on the page (any period), top to bottom: a card's own Download button lies
                // between its top and the next card's top (live TRACES, Dec 2026: drawn BELOW the card)
                const allTops = [...document.querySelectorAll('flt-semantics[aria-label]')]
                    .filter(g => g.getBoundingClientRect().width > 0 && R.test((g.getAttribute('aria-label') || '').replace(/\s+/g, ' ')))
                    .map(g => g.getBoundingClientRect().top).sort((a, b) => a - b);
                const btnText = b => (b.innerText || b.getAttribute('aria-label') || '').trim();
                let btn = null;
                for (const card of cards) {
                    const cr = card.getBoundingClientRect();
                    btn = [...card.querySelectorAll('flt-semantics[role=button]')]
                        .find(b => B.test((b.innerText || b.getAttribute('aria-label') || '').trim()));
                    if (!btn) {   // the button may be a sibling drawn on top of the card
                        btn = [...document.querySelectorAll('flt-semantics[role=button]')].find(b => {
                            const r = b.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
                            return B.test((b.innerText || b.getAttribute('aria-label') || '').trim())
                                && cx >= cr.left && cx <= cr.right && cy >= cr.top && cy <= cr.bottom;
                        });
                    }
                    if (!btn) {   // ... or drawn right below it, before the next card starts
                        const next = allTops.find(t => t > cr.top + 2);
                        const limit = next !== undefined ? next : cr.bottom + 160;
                        btn = [...document.querySelectorAll('flt-semantics[role=button]')].filter(b => {
                            const r = b.getBoundingClientRect(), cy = r.top + r.height / 2;
                            return r.width > 0 && B.test(btnText(b)) && cy >= cr.top && cy < limit;
                        }).sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top)[0] || null;
                    }
                    if (btn) break;
                }
                if (!btn) return null;
                btn.scrollIntoView({block: 'center'});
                const r = btn.getBoundingClientRect();
                return {x: r.left + r.width / 2, y: r.top + r.height / 2};
            }""", [N["card_regex"], m.group(1), m.group(2), m.group(3), N["download_button"]])

    def _main_card_download_point(self, request_no: str) -> Optional[dict]:
        """Download button of the latest-request card on the page (reading order: Form, Tax Year, Quarter, ...)."""
        N = self.sel["new_site"]
        m = re.match(r"T(\d+)-(\d{4}-\d{2})-(Q\d)", request_no)
        if not m:
            return None
        return self.page.evaluate(
            r"""([parts, btnPat]) => {
                const txt = e => (e.innerText || e.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
                const leaves = [...document.querySelectorAll('flt-semantics')]
                    .filter(e => !e.children.length && e.getBoundingClientRect().width > 0);
                const rx = new RegExp(btnPat, 'i');
                const btns = leaves.filter(b => (b.getAttribute('role') || '') === 'button' && rx.test(txt(b)));
                for (const b of btns) {
                    const i = leaves.indexOf(b);
                    const around = leaves.slice(Math.max(0, i - 14), i + 14).map(txt).join(' | ');
                    if (parts.every(p => around.includes(p))) {
                        b.scrollIntoView({block: 'center'});
                        const r = b.getBoundingClientRect();
                        return {x: r.left + r.width / 2, y: r.top + r.height / 2};
                    }
                }
                return null;
            }""", [list(m.groups()), N["download_button"]])

    def _download_new(self, request_no: str, dest: Path) -> Path:
        N = self.sel["new_site"]
        dest.mkdir(parents=True, exist_ok=True)
        key = request_no
        m = re.match(r"T(\d+)-(\d{4}-\d{2})-(Q\d)", request_no)
        pt = None
        self._fresh_cert_page()
        if self._click_text(N["refresh_card"], roles=["button"], timeout=2):
            self.page.wait_for_timeout(2500)
        pt = self._main_card_download_point(request_no)
        if pt:
            return self._save_download(pt, request_no, dest)
        if self._open_all_requests():
            for _page in range(25):
                pt = self._card_download_point(request_no)
                if pt or not self._click_text(N["next_page"], roles=["button"], timeout=0.5):
                    break
                self.page.wait_for_timeout(1200)
        if pt:
            return self._save_download(pt, request_no, dest)
        pt = self.page.evaluate(
            r"""([key, parts, btnPat]) => {
                const txt = e => (e.innerText || e.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
                const leaves = [...document.querySelectorAll('flt-semantics')]
                    .filter(e => !e.children.length && e.getBoundingClientRect().width > 0);
                const rx = new RegExp(btnPat, 'i');
                const btns = leaves.filter(b => ['button', 'link'].includes(b.getAttribute('role') || '') && rx.test(txt(b)));
                // text of the 'row' = all leaves whose vertical centre is close to the button's
                const rowText = b => {
                    const r = b.getBoundingClientRect(), cy = r.top + r.height / 2;
                    return leaves.filter(e => { const q = e.getBoundingClientRect();
                                                return Math.abs(q.top + q.height / 2 - cy) < 30; })
                                 .map(txt).join(' | ');
                };
                const match = b => { const t = rowText(b);
                    return t.includes(key) || (parts && parts.every(p => t.includes(p))); };
                // fallback: the few cells just before the button in reading order (stacked/card layouts)
                const before = b => { const i = leaves.indexOf(b);
                    return leaves.slice(Math.max(0, i - 8), i).map(txt).join(' | '); };
                const match2 = b => { const t = before(b);
                    return t.includes(key) || (parts && parts.every(p => t.includes(p))); };
                const hit = btns.find(match) || btns.find(match2);
                if (!hit) return null;
                hit.scrollIntoView({block: 'center'});
                const r = hit.getBoundingClientRect();
                return {x: r.left + r.width / 2, y: r.top + r.height / 2};
            }""", [key, list(m.groups()) if m else None, N["download_button"]])
        if not pt:
            self.dump_page_map("new_download")
            raise PortalError(f"Download button for {request_no} not found on the new portal")
        return self._save_download(pt, request_no, dest)

    def _save_download(self, pt: dict, request_no: str, dest: Path) -> Path:
        """Click Download and save the file. The ZIP is taken from the portal's own response (or the browser
        download event, whichever comes first). Never waits longer than download_wait_s."""
        N = self.sel["new_site"]
        dest.mkdir(parents=True, exist_ok=True)
        n_streams, n_dl = len(self._streams), len(self._downloads)
        try:
            names_before = len(self.page.evaluate("() => window.__tdlNames || []"))
        except Exception:
            names_before = 0
        log.info("Clicking Download for %s", request_no)
        self.page.mouse.click(pt["x"], pt["y"])
        self.page.wait_for_timeout(800)
        self._click_text(N["confirm"], roles=["button"], timeout=1.5)
        wait_s = float(self.s.get("download_wait_s") or 90)
        deadline = time.time() + wait_s
        data, name = None, None
        while time.time() < deadline:
            self.page.wait_for_timeout(500)              # keeps browser events flowing
            if len(self._downloads) > n_dl:
                dl = self._downloads[-1]
                target = dest / (dl.suggested_filename or f"{request_no}.zip")
                dl.save_as(str(target))
                return target
            if len(self._streams) > n_streams:
                try:
                    data = self._streams[-1].body()
                except Exception:
                    data = None
                if data:
                    break
        if not data:
            self.dump_page_map("download_no_file")
            raise PortalError(f"No file received from TRACES within {int(wait_s)}s after clicking Download")
        try:
            names = self.page.evaluate("() => window.__tdlNames || []")
            name = names[-1] if len(names) > names_before else None
        except Exception:
            name = None
        name = re.sub(r'[<>:"/\\|?*]', "_", name or f"{request_no}.zip")
        if not name.lower().endswith(".zip") and data[:2] == b"PK":
            name += ".zip"
        target = dest / name
        target.write_bytes(data)
        return target

    # ------------------------------------------------------------------ old (Income-tax Act 1961) portal
    def _use_old_site(self, ui: Interaction, context: str) -> None:
        if self.old_page and not self.old_page.is_closed():
            self.page = self.old_page
            return
        self._use_new_site()
        N = self.sel["new_site"]
        before = set(self._ctx.pages)
        url = (self.sel.get("direct_urls") or {}).get("old_site_entry", "")
        if url:
            self.page.goto(url, wait_until="domcontentloaded")
        elif self._click_text(N["menu_old_site"], roles=["button"], timeout=8):
            self._click_text(N["confirm"], roles=["button"], timeout=4)
        deadline = time.time() + 25
        while time.time() < deadline:
            try:
                self.page.wait_for_timeout(500)   # keeps Playwright events flowing (pop-ups)
            except Exception:
                time.sleep(0.5)
            new_pages = [p for p in self._ctx.pages if p not in before]
            for p in new_pages + [self.page]:
                if re.search(N["old_site_url_regex"], p.url or "", re.I):
                    self.old_page = p
                    self.page = p
                    try:
                        p.wait_for_load_state("domcontentloaded", timeout=20000)
                    except Exception:
                        pass
                    self._wait_idle()
                    return
        self._assist(ui, "Open old TRACES website",
                     f"{context}\n\nFY 2025-26 and earlier are on the old TRACES website. Please open it from the "
                     "menu 'Compliance under Income-tax Act, 1961' in the browser window, then click Done.")
        try:
            self.new_page.wait_for_timeout(300)
        except Exception:
            pass
        for p in reversed(self._ctx.pages):
            if re.search(N["old_site_url_regex"], p.url or "", re.I) or p is not self.new_page:
                self.old_page = p
                self.page = p
                return
        raise ManualAttention("Old TRACES website could not be opened")

    def session_expired(self) -> bool:
        """True when the new portal tab has fallen back to the login page / shows a session-timeout."""
        if not self.new_page or self.new_page.is_closed():
            return False
        url = (self.new_page.url or "").lower()
        if any(k in url for k in self.sel["login"].get("login_url_markers", ["/auth/login"])):
            return True
        try:
            txt = self.new_page.inner_text("body", timeout=3000).lower()
        except Exception:
            return False
        return any(w in txt for w in ("session has expired", "session expired", "session timed out",
                                      "please login again", "please log in again"))

    # ------------------------------------------------------------------ public API (routes to the right site)
    def request_certificate(self, pf: years.PortalForm, quarter: str, kyc: Optional[dict],
                            ui: Interaction, context: str) -> RequestOutcome:
        if pf.new_act:
            self._use_new_site()
            return self._request_new(pf, quarter, kyc, ui, context)
        self._use_old_site(ui, context)
        return self._request_old(pf, quarter, kyc, ui, context)

    def list_requests(self) -> list[RequestRow]:
        rows: list[RequestRow] = []
        errors = []
        if "new" in self.want_sites:
            try:
                rows += self._list_new()
            except Exception as exc:
                errors.append(f"new portal: {exc}")
        if "old" in self.want_sites:
            try:
                if not (self.old_page and not self.old_page.is_closed()):
                    raise PortalError("old portal not open in this session")
                self.page = self.old_page
                rows += self._list_old()
            except Exception as exc:
                errors.append(f"old portal: {exc}")
        if not rows and errors:
            raise PortalError("; ".join(errors))
        self._row_site = {r.request_no: r.site for r in rows}
        return rows

    def download(self, request_no: str, dest: Path) -> Path:
        if self._row_site.get(request_no) == "new" or request_no.startswith("T"):
            self._use_new_site()
            return self._download_new(request_no, dest)
        if self.old_page and not self.old_page.is_closed():
            self.page = self.old_page
        return self._download_old(request_no, dest)

    # ------------------------------------------------------------------ request
    def _request_old(self, pf: years.PortalForm, quarter: str, kyc: Optional[dict],
                     ui: Interaction, context: str) -> RequestOutcome:
        R = self.sel["request"]
        desc = f"{pf.portal_name} | {pf.year_term} {pf.year} | {quarter} | {pf.statement}"
        if not self._goto_form_page(pf.portal_name):
            self._assist(ui, "Open certificate page",
                         f"{context}\n\nPlease open Downloads > {pf.portal_name} in the browser, "
                         "then click Done.")

        filled = True
        bulk = self._find(R["bulk_option"], 1500)
        if bulk:
            try:
                bulk.click()
            except Exception:
                pass
        y = self._find(R["year_select"], 6000)
        yr = years.parse_year(pf.year)
        if y:
            filled &= self._select_matching(y, [pf.year, f"{yr}-{yr + 1}", f"{yr}-{(yr + 1) % 100:02d}"])
            self._wait_idle()
        else:
            filled = False
        if pf.form in ("131", "133"):
            qe = self._find(R["quarter_select"], 3000)
            if qe:
                filled &= self._select_matching(qe, [quarter])
                self._wait_idle()
            else:
                filled = False
            fe = self._find(R["form_type_select"], 3000)
            if fe:
                filled &= self._select_matching(fe, [pf.statement, years.OLD_STMT_TO_NEW.get(pf.statement, pf.statement),
                                                     years.NEW_STMT_TO_OLD.get(pf.statement, pf.statement)])
        if filled:
            go = self._find(R["go"], 3000)
            if go:
                go.click()
                self._wait_idle()
            else:
                filled = False
        if not filled:
            self._assist(ui, "Select period",
                         f"{context}\n\nPlease select: {desc}\nand click Go/Submit in the browser. "
                         "Stop at the KYC page (or the success page) and click Done.")

        body = self._text().lower()
        if any(w in body for w in R["no_data_words"]) and not self._find(R["kyc_marker"], 1000):
            raise NoDataError(self._first_message() or "Portal reports no data for this period")

        req = self._extract_request_no()
        if req:
            return RequestOutcome(req, "Request number shown without KYC")

        if self._find(R["kyc_marker"], 8000):
            self._do_kyc(kyc, ui, context, desc)
        req = self._extract_request_no()
        if not req:
            body = self._text().lower()
            if any(w in body for w in R["no_data_words"]):
                raise NoDataError(self._first_message() or "No data")
            self._assist(ui, "Request number not found",
                         f"{context}\n\nThe request number could not be read. If TRACES shows an error, "
                         "resolve it in the browser. When the success page with the request number is "
                         "visible, click Done.")
            req = self._extract_request_no()
        if not req:
            self.screenshot("no_request_no")
            raise PortalError("Request submitted but no request number could be read")
        return RequestOutcome(req)

    def _first_message(self) -> str:
        for sel in self.sel["login"]["error_markers"] + [".ui-messages-info", ".ui-messages-warn"]:
            el = self._find([sel], 500)
            if el:
                try:
                    return el.inner_text().strip()[:300]
                except Exception:
                    continue
        return ""

    def _extract_request_no(self) -> Optional[str]:
        text = self._text()
        for rx in self.sel["success"]["request_no_regex"]:
            m = re.search(rx, text, re.IGNORECASE)
            if m:
                return m.group(1)
        return None

    def _do_kyc(self, kyc: Optional[dict], ui: Interaction, context: str, desc: str) -> None:
        K = self.sel["kyc"]
        if not kyc or not kyc.get("token_no"):
            self._assist(ui, "KYC validation required",
                         f"{context}\n{desc}\n\nNo KYC details are stored for this period. Please complete "
                         "KYC in the browser (DSC or token/challan/PAN details) and submit. "
                         "When the success page with the request number appears, click Done.")
            return
        ok = True

        def put(key: str, value: str, idx: int = 0) -> bool:
            if not value:
                return True
            loc = None
            for c in K[key]:
                l = self.page.locator(c)
                if l.count() > idx and l.nth(idx).is_visible():
                    loc = l.nth(idx)
                    break
            if not loc:
                return False
            loc.fill(str(value))
            return True

        ok &= put("token", kyc.get("token_no", ""))
        ok &= put("bsr", kyc.get("bsr", ""))
        ok &= put("challan_date", kyc.get("challan_date", ""))
        ok &= put("challan_serial", kyc.get("challan_serial", ""))
        ok &= put("challan_amount", kyc.get("challan_amount", ""))
        for i, pa in enumerate(kyc.get("pans", [])[:3]):
            ok &= put("pan_inputs", pa.get("pan", ""), i)
            ok &= put("pan_amount_inputs", pa.get("amount", ""), i)
        if not ok:
            self._assist(ui, "Complete KYC",
                         f"{context}\n{desc}\n\nSome KYC fields could not be filled automatically. Please "
                         "check/complete the KYC form in the browser, submit it, and click Done when the "
                         "request number is shown.")
            return
        btn = self._find(K["submit"], 3000)
        if btn:
            btn.click()
            self._wait_idle()
        if not self._extract_request_no():
            msg = self._first_message()
            self._assist(ui, "KYC not accepted",
                         f"{context}\n{desc}\n\nTRACES did not accept the KYC automatically"
                         f"{': ' + msg if msg else ''}.\nCorrect it in the browser (or use DSC) and click Done "
                         "when the request number is shown.")

    # ------------------------------------------------------------------ requested downloads
    def _list_old(self) -> list[RequestRow]:
        D = self.sel["requested_downloads"]
        if not self._goto_requested_downloads():
            raise PortalError("Requested Downloads page not found")
        va = self._find(D["view_all"], 4000)
        if va:
            va.click()
            go = self._find(D["go"], 2000)
            if go:
                go.click()
            self._wait_idle()
        rows: list[RequestRow] = []
        for _page in range(30):
            rows.extend(self._parse_table())
            nxt = self._find(D["next_page"], 800)
            if not nxt:
                break
            nxt.click()
            self._wait_idle()
        uniq = {r.request_no: r for r in rows}
        return list(uniq.values())

    def _parse_table(self) -> list[RequestRow]:
        D = self.sel["requested_downloads"]
        data = self.page.evaluate(
            """() => Array.from(document.querySelectorAll('table')).map(t => ({
                   head: Array.from(t.querySelectorAll('thead th, tr:first-child th')).map(h => h.innerText.trim()),
                   rows: Array.from(t.querySelectorAll('tbody tr')).map(r =>
                         Array.from(r.querySelectorAll('td')).map(c => c.innerText.trim()))
               }))"""
        )
        out: list[RequestRow] = []
        for t in data:
            head = [h.lower() for h in t["head"]]
            try:
                ri = next(i for i, h in enumerate(head)
                          if any(x.lower() in h for x in D["request_no_column_header"]))
                si = next(i for i, h in enumerate(head)
                          if any(x.lower() == h or x.lower() in h for x in D["status_column_header"]))
            except StopIteration:
                continue
            for r in t["rows"]:
                if len(r) <= max(ri, si):
                    continue
                rn = re.sub(r"\D", "", r[ri])
                if rn:
                    out.append(RequestRow(rn, r[si], " | ".join(r), "", "old"))
        return out

    def _download_old(self, request_no: str, dest: Path) -> Path:
        D = self.sel["requested_downloads"]
        dest.mkdir(parents=True, exist_ok=True)
        row = self.page.locator("tr", has_text=request_no).first
        if not row.count():
            # list may be on another page - reload list
            self._list_old()
            row = self.page.locator("tr", has_text=request_no).first
            if not row.count():
                raise PortalError(f"Request {request_no} not visible in Requested Downloads")
        picker = None
        for c in D["row_select"]:
            l = row.locator(c)
            if l.count():
                picker = l.first
                break
        (picker or row).click()
        btn = self._find(D["http_download"], 5000)
        if not btn:
            raise PortalError("HTTP Download button not found")
        with self.page.expect_download(timeout=10 * 60 * 1000) as dl_info:
            btn.click()
        dl = dl_info.value
        name = dl.suggested_filename or f"{request_no}.zip"
        target = dest / name
        dl.save_as(str(target))
        return target

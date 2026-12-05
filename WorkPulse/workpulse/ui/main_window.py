"""Main application window, tray icon, notifications and reminder orchestration."""
from __future__ import annotations

import queue
import time
from datetime import datetime, date

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QAction, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QDialog, QFrame, QGraphicsOpacityEffect,
                               QHBoxLayout, QLabel, QMainWindow, QMenu, QPushButton, QStackedWidget, QSystemTrayIcon,
                               QVBoxLayout, QWidget)

from ..analytics import fmt_duration
from ..config import APP_NAME, APP_TAGLINE
from ..gamification import ACH_MAP
from ..logger import get_logger
from ..system_info import display_name, initials
from ..tracker import local_day
from . import theme
from .pages.activity import AppsPage, LivePage, WebsitesPage
from .pages.insights import FocusPage, GoalsPage, ProductivityPage, WrappedPage
from .pages.manage import HistoryPage, ProfilePage, ReportsPage, ServerPage
from .pages.overview import OverviewPage
from .pages.settings_page import SettingsPage
from .pages.team import ProjectsPage, UsersPage
from .pages.wellness import WellnessPage
from .popups import EyeReminder, FloatingPulse, IdleReasonPopup, MiniReminder
from .widgets import Avatar, PulseDot, label, run_async

log = get_logger("ui")


def make_icon(state: str = "active", size: int = 256) -> QIcon:
    return QIcon(icon_pixmap(state, size))


def icon_pixmap(state: str = "active", size: int = 256) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(size * 0.04, size * 0.04, size * 0.92, size * 0.92)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    if state == "paused":
        g.setColorAt(0, QColor("#F59E0B"))
        g.setColorAt(1, QColor("#EF4444"))
    else:
        g.setColorAt(0, QColor("#A855F7"))
        g.setColorAt(0.6, QColor("#EC4899"))
        g.setColorAt(1, QColor("#22D3EE"))
    path = QPainterPath()
    path.addRoundedRect(r, size * 0.24, size * 0.24)
    p.fillPath(path, g)
    pen = QPen(QColor("white"), size * 0.075, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    pts = [(0.18, 0.55), (0.36, 0.55), (0.45, 0.30), (0.56, 0.75), (0.65, 0.48), (0.82, 0.48)]
    line = QPainterPath(QPointF(pts[0][0] * size, pts[0][1] * size))
    for x, y in pts[1:]:
        line.lineTo(QPointF(x * size, y * size))
    p.drawPath(line)
    p.end()
    return pm


class ConsentDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Welcome to WorkPulse")
        self.setWindowIcon(make_icon())
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(12)
        lay.addWidget(label("hey 👋 welcome to WorkPulse", style="font-size: 24px; font-weight: 900;"))
        lay.addWidget(label("Before we start, here's exactly what happens on this PC:", "muted"))
        txt = ("✅ <b>Tracked:</b> which app is in the foreground, for how long, idle/locked time, and (optional) "
               "window titles & website domains.<br><br>"
               "🚫 <b>Never tracked:</b> keystrokes, clipboard, screenshots, passwords, document contents, chat prompts "
               "or full URLs.<br><br>"
               "👀 <b>Always visible:</b> a tray icon and live indicator show when monitoring is on. "
               "Pause or stop anytime.<br><br>"
               "💾 <b>Stays local:</b> data lives in a database on this computer. Server sync is off unless you turn it "
               "on, and then sends only daily summaries.<br><br>"
               "🗑 <b>Your call:</b> export or delete your data anytime from Settings → Data.")
        body = QLabel(txt)
        body.setWordWrap(True)
        body.setTextFormat(Qt.RichText)
        lay.addWidget(body)
        self.ok = QCheckBox("I understand and agree to monitoring on this computer")
        lay.addWidget(self.ok)
        row = QHBoxLayout()
        row.addStretch()
        no = QPushButton("Not now")
        no.clicked.connect(self.reject)
        yes = QPushButton("Let's go 🚀")
        yes.setObjectName("primary")
        yes.setEnabled(False)
        self.ok.toggled.connect(yes.setEnabled)
        yes.clicked.connect(self.accept)
        row.addWidget(no)
        row.addWidget(yes)
        lay.addLayout(row)


class Toast(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setMaximumWidth(460)
        lay.addWidget(self.text)
        self.eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.eff)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_msg(self, title: str, msg: str, error: bool = False):
        t = theme.current()
        col = t["bad"] if error else t["accent"]
        self.setStyleSheet(f"QFrame#card {{ border: 1px solid {col}; background: {t['card2']}; }}")
        self.text.setText(f"<b>{title}</b><br><span style='color:{t['muted']}'>{msg}</span>" if msg else f"<b>{title}</b>")
        self.adjustSize()
        par = self.parentWidget()
        self.move(par.width() - self.width() - 24, par.height() - self.height() - 24)
        self.show()
        self.raise_()
        self._timer.start(4200 if not error else 7000)


class MainWindow(QMainWindow):
    NAV = [OverviewPage, LivePage, AppsPage, WebsitesPage, ProductivityPage, ProjectsPage, FocusPage, GoalsPage,
           WrappedPage, ReportsPage, HistoryPage, ServerPage, ProfilePage, UsersPage, WellnessPage, SettingsPage]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{APP_NAME} — {APP_TAGLINE}  ·  {ctx.user.get('display_name')} (@{ctx.user.get('username')})")
        self.setWindowIcon(make_icon())
        self.resize(1400, 900)
        self.setMinimumSize(1100, 700)
        self._popups: list[QWidget] = []
        self._snooze_until = 0.0
        self._quitting = False
        self._tray_hint_shown = False
        self._build()
        self._build_tray()
        self.floating = FloatingPulse()
        self.floating.open_main.connect(self.show_main)
        self._timers()
        self.update_header()
        self.ctx.settings.on_change(self._setting_changed)

    # layout
    def _build(self):
        root = QWidget()
        root.setObjectName("root")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(238)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 20, 14, 16)
        sl.setSpacing(4)
        logo = QLabel()
        logo.setPixmap(icon_pixmap("active", 40))
        brand = QVBoxLayout()
        brand.setSpacing(0)
        brand.addWidget(label("WorkPulse", "brand"))
        brand.addWidget(label("productivity, but make it fun", "brandSub"))
        top = QHBoxLayout()
        top.addWidget(logo)
        top.addLayout(brand)
        top.addStretch()
        sl.addLayout(top)
        sl.addSpacing(16)
        self.stack = QStackedWidget()
        self.pages = [None] * len(self.NAV)   # pages are built the first time they are opened
        self.nav_group = QButtonGroup(self)
        for i, cls in enumerate(self.NAV):
            self.stack.addWidget(QWidget())      # cheap placeholder keeps the stack indices stable
            b = QPushButton(f"  {cls.emoji}   {cls.title.replace('&', '&&')}")
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.nav_group.addButton(b, i)
            sl.addWidget(b)
            if cls in (WebsitesPage, WrappedPage, ServerPage, UsersPage):
                sl.addSpacing(8)
        self.nav_group.idClicked.connect(self.go)
        sl.addStretch()
        me = QFrame()
        me.setObjectName("cardFlat")
        me.setCursor(Qt.PointingHandCursor)
        ml = QHBoxLayout(me)
        ml.setContentsMargins(10, 8, 10, 8)
        self.side_avatar = Avatar(40)
        ml.addWidget(self.side_avatar)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.side_name = label("", style="font-weight: 800;")
        self.side_status = label("", "brandSub")
        col.addWidget(self.side_name)
        col.addWidget(self.side_status)
        ml.addLayout(col, 1)
        me.mousePressEvent = lambda e: self.go(self.NAV.index(ProfilePage))
        sl.addWidget(me)
        h.addWidget(side)

        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        bar = QFrame()
        bar.setObjectName("topbar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(28, 20, 28, 8)
        tcol = QVBoxLayout()
        tcol.setSpacing(0)
        self.page_title = label("", "pageTitle")
        self.page_sub = label("", "pageSub")
        tcol.addWidget(self.page_title)
        tcol.addWidget(self.page_sub)
        bl.addLayout(tcol, 1)
        self.live_dot = PulseDot(size=9)
        self.live_text = label("LIVE", style="font-weight: 900; letter-spacing: 2px; font-size: 11px;")
        bl.addWidget(self.live_dot)
        bl.addWidget(self.live_text)
        bl.addSpacing(16)
        ccol = QVBoxLayout()
        ccol.setSpacing(0)
        self.clock = label("", "clock")
        self.clock_date = label("", "clockDate")
        ccol.addWidget(self.clock, 0, Qt.AlignRight)
        ccol.addWidget(self.clock_date, 0, Qt.AlignRight)
        bl.addLayout(ccol)
        bl.addSpacing(16)
        self.pause_btn = QPushButton("⏸  PAUSE MONITORING")
        self.pause_btn.setObjectName("pause")
        self.pause_btn.setCursor(Qt.PointingHandCursor)
        self.pause_btn.clicked.connect(self.toggle_pause)
        bl.addWidget(self.pause_btn)
        main.addWidget(bar)
        main.addWidget(self.stack, 1)
        self.statusline = label("", "muted", style="padding: 2px 28px 6px 28px; font-size: 11px;")
        main.addWidget(self.statusline)
        wrap = QWidget()
        wrap.setLayout(main)
        h.addWidget(wrap, 1)
        self.setCentralWidget(root)
        self.toaster = Toast(root)
        self.go(0)

    def _build_tray(self):
        self.tray = QSystemTrayIcon(make_icon(), self)
        menu = QMenu()
        menu.addAction("📊 Open WorkPulse", self.show_main)
        self.tray_pause = QAction("⏸ Pause monitoring", self)
        self.tray_pause.triggered.connect(self.toggle_pause)
        menu.addAction(self.tray_pause)
        menu.addAction("🎯 Start 25-min focus", lambda: (self.ctx.focus.start(25, "Quick focus"),
                                                       self.toast("Focus mode ON 🔒", "25 minutes. Go!")))
        menu.addAction("📄 Today's report (PDF)", self._quick_report)
        menu.addAction("📊 Open Excel activity log", self.open_excel_log)
        menu.addSeparator()
        menu.addAction("🔁 Switch user / sign out", self.switch_user)
        menu.addAction("❌ Quit WorkPulse", self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.show_main() if r in (QSystemTrayIcon.Trigger,
                                                                         QSystemTrayIcon.DoubleClick) else None)
        self.tray.setToolTip("WorkPulse — monitoring active")
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _timers(self):
        self.t_live = QTimer(self)
        self.t_live.timeout.connect(self._live)
        self.t_live.start(1000)
        self.t_refresh = QTimer(self)
        self.t_refresh.timeout.connect(self._refresh_visible)
        self.t_refresh.start(15000)
        self.t_alerts = QTimer(self)
        self.t_alerts.timeout.connect(self._alerts)
        self.t_alerts.start(60000)
        self.t_maint = QTimer(self)
        self.t_maint.timeout.connect(self._maintenance)
        self.t_maint.start(5 * 60000)
        self.t_mail = QTimer(self)
        self.t_mail.timeout.connect(self._scheduled_email)
        self.t_mail.start(60000)
        QTimer.singleShot(20000, self._maintenance)
        self._focus_was_active = False
        self.t_excel = QTimer(self)
        self.t_excel.timeout.connect(self._excel_autosave)
        xl = self.ctx.settings.get("excel_log") or {}
        self.t_excel.start(max(5, int(xl.get("interval_minutes", 15))) * 60000)
        QTimer.singleShot(45000, self._excel_autosave)

    # navigation
    def _page(self, idx: int):
        """Build page `idx` on first use (keeps startup fast and the first seconds light)."""
        page = self.pages[idx]
        if page is None:
            page = self.NAV[idx](self.ctx, self)
            self.pages[idx] = page
            old = self.stack.widget(idx)
            self.stack.removeWidget(old)
            old.deleteLater()
            self.stack.insertWidget(idx, page)
        return page

    def go(self, idx: int):
        self.nav_group.button(idx).setChecked(True)
        page = self._page(idx)
        self.stack.setCurrentIndex(idx)
        self.page_title.setText(f"{page.emoji}  {page.title}")
        self.page_sub.setText(page.subtitle)
        page.refresh()

    def current_page(self):
        return self._page(self.stack.currentIndex())

    def show_main(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.current_page().refresh()

    # live loop
    def _live(self):
        now = datetime.now()
        self.clock.setText(now.strftime("%H:%M:%S"))
        self.clock_date.setText(now.strftime("%a, %d %b %Y"))
        snap = self.ctx.tracker.snapshot()
        t = theme.current()
        st = snap["state"]
        paused = self.ctx.tracker.paused or not self.ctx.settings.get("monitoring_enabled")
        if paused:
            self.live_dot.set_color(t["warn"], animate=False)
            self.live_text.setText("PAUSED")
        elif st == "active":
            self.live_dot.set_color(t["good"])
            self.live_text.setText("LIVE")
        else:
            self.live_dot.set_color(t["idle"], animate=False)
            self.live_text.setText({"idle": "IDLE", "locked": "LOCKED", "excluded": "PRIVATE"}.get(st, st.upper()))
        self.tray.setToolTip(f"WorkPulse — {self.live_text.text().lower()}"
                             + (f" · {snap['app']} {fmt_duration(snap['elapsed'], True)}" if snap["app"] else ""))
        page = self.current_page()
        if page.live and self.isVisible():
            page.live_tick(snap)
        if self.ctx.settings.get("floating_widget"):
            self.floating.set_state(snap)
            if not self.floating.isVisible():
                self.floating.place_bottom_right(160)
                self.floating.show()
        elif self.floating.isVisible():
            self.floating.hide()
        # reminder / break events from the tracker thread
        while True:
            try:
                ev = self.ctx.tracker.events.get_nowait()
            except queue.Empty:
                break
            self.handle_event(ev)
        # focus completion even when the focus page isn't open
        if self.ctx.focus.is_active():
            self._focus_was_active = True
            res = self.ctx.focus.status()
            if res and res["status"] != "running":
                self.focus_finished(res)
        self._popups = [p for p in self._popups if p.isVisible()]

    def _refresh_visible(self):
        if self.isVisible() and not self.isMinimized():
            self.current_page().refresh()

    def _alerts(self):
        snap = self.ctx.tracker.snapshot()
        run_async(lambda: self.ctx.alerts.check(snap),
                  lambda alerts: [self.notify(a["title"], a["message"]) for a in alerts])

    def _maintenance(self):
        run_async(self.ctx.periodic_maintenance_isolated, lambda new: [self.achievement(c) for c in new])

    def _scheduled_email(self):
        cfg = self.ctx.settings.get("email_reports") or {}
        freq = cfg.get("schedule", "Off")
        now = datetime.now()
        if freq not in ("Daily", "Weekly") or now.strftime("%H:%M") != cfg.get("time", "17:00"):
            return
        if freq == "Weekly" and now.weekday() != 4:  # Friday
            return
        period_key = date.today().isoformat() if freq == "Daily" else f"{now.isocalendar().year}-W{now.isocalendar().week:02d}"
        if self.ctx.settings.get("email_last_sent") == period_key:
            return
        if getattr(self, "_mail_sending", False):
            return
        try:
            import keyring
            from ..email_reports import send
            password = keyring.get_password("WorkPulse SMTP", cfg.get("account", ""))
            if not password or not cfg.get("recipients"):
                return
            self.ctx.tracker.flush()
            kind = "daily" if freq == "Daily" else "weekly"
            self._mail_sending = True
            def deliver():
                paths = self.ctx.reports.generate(kind, date.today(), ["pdf"], include_titles=False, include_person=True)
                if not paths: raise RuntimeError("Report generation returned no file.")
                send(cfg["host"], cfg["port"], cfg["account"], cfg["recipients"], password,
                     f"WorkPulse {kind} report", f"Your scheduled WorkPulse {kind} report is attached.", paths[0])
                return period_key
            def sent(key):
                self._mail_sending = False
                self.ctx.settings.set("email_last_sent", key)
                self.notify("WorkPulse report sent", f"Sent to {', '.join(cfg['recipients'])}")
            def failed(msg):
                self._mail_sending = False
                log.warning("scheduled report delivery failed: %s", msg)
            run_async(deliver, sent, failed)
        except Exception as exc:
            self._mail_sending = False
            log.warning("scheduled report delivery failed: %s", exc)

    # tracker / hotkey events
    def handle_event(self, ev: dict):
        kind = ev.get("type")
        if kind in ("app_reminder", "break"):
            self.show_reminder(ev)
        elif kind == "idle_return":
            pop = IdleReasonPopup(ev["idle_id"], ev["duration"])
            pop.chosen.connect(self._idle_reason)
            pop.place_bottom_right(0)
            pop.show()
            pop.raise_()
        elif kind == "hotkey_pause":
            self.toggle_pause()
            paused = self.ctx.tracker.paused
            self.notify("⏸ Monitoring paused" if paused else "▶ Monitoring resumed", "Ctrl+Alt+P")
        elif kind == "unlocked":
            auth = self.ctx.auth
            if auth is not None and auth.get_meta("photo_on_unlock", False):
                from .auth_dialogs import run_checkin
                run_checkin(auth, self.ctx.user, self.ctx.paths.photos_dir, "screen unlock")

    def _idle_reason(self, idle_id: int, reason: str):
        self.ctx.db.execute("UPDATE idle_periods SET reason=? WHERE id=?", (reason, idle_id))
        self.toast("Tagged ✅", f"Away time saved as: {reason}")

    def _excel_autosave(self):
        if (self.ctx.settings.get("excel_log") or {}).get("enabled"):
            run_async(self.ctx.write_excel_log_isolated, lambda p: self.status(f"Excel log updated: {p.name}"),
                      lambda m: log.warning("excel log failed: %s", m))

    def open_excel_log(self):
        from .pages.manage import open_path
        run_async(self.ctx.write_excel_log_isolated, open_path, lambda m: self.toast("Excel log failed", m, error=True))

    def switch_user(self):
        import subprocess
        import sys as _sys
        from ..config import IS_FROZEN, install_dir
        if self.ctx.auth is not None:
            self.ctx.auth.log_event(self.ctx.user["username"], "switch_user", "signed out to switch user")
            self.ctx.auth.set_meta("auto_login_user", None)
        cmd = [_sys.executable, "--relogin"] if IS_FROZEN else [_sys.executable, str(install_dir() / "main.py"),
                                                               "--relogin"]
        try:
            subprocess.Popen(cmd, cwd=str(install_dir()))
        except OSError as exc:
            self.toast("Could not restart", str(exc), error=True)
            return
        self.quit_app()

    # reminders
    def _log_reminder(self, ev: dict, modes: list[str], message: str, suppressed: bool) -> int:
        ts = time.time()
        cur = self.ctx.db.execute(
            "INSERT INTO reminder_logs(ts, day, kind, app_name, exe, elapsed, modes, message, suppressed) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (ts, local_day(ts), "app" if ev["type"] == "app_reminder" else "break", ev.get("app"), ev.get("exe"),
             ev.get("elapsed", 0), ",".join(modes), message, 1 if suppressed else 0))
        return int(cur.lastrowid)

    def _ack(self, log_id: int):
        self.ctx.db.execute("UPDATE reminder_logs SET acknowledged=1, ack_ts=? WHERE id=?", (time.time(), log_id))

    def show_reminder(self, ev: dict, test: bool = False):
        s = self.ctx.settings
        modes_cfg = s.get("reminder_modes")
        modes = [m for m in ("eye", "toast", "mini") if modes_cfg.get(m)]
        if not s.get("notifications"):
            modes = [m for m in modes if m != "toast"]
        is_break = ev["type"] == "break"
        if is_break:
            title = "🌿 Touch-grass break"
            message = (f"You've been on screen for {fmt_duration(ev['elapsed'], True)} straight. Look 20 ft away for "
                       "20 seconds, stretch, sip some water 💧")
            modes = modes or ["toast"]
        else:
            mins = int(round(ev["elapsed"] / 60))
            title = "👀 Screen check"
            message = f"You have been using {ev['app']} for {mins} minute{'s' if mins != 1 else ''}."
        visible = any(p.isVisible() for p in self._popups)
        snoozed = time.time() < self._snooze_until and not test and not is_break
        if (visible or snoozed or not modes) and not test:
            if not test:
                self._log_reminder(ev, modes, message, suppressed=True)
            return
        log_id = 0 if test else self._log_reminder(ev, modes, message, suppressed=False)
        auto = int(s.get("reminder_auto_hide"))
        offset = 0
        if "eye" in modes:
            pop = EyeReminder(title, message, None if is_break else ev.get("app"), ev.get("elapsed", 0), log_id, auto,
                              "Later" if is_break else f"Snooze {s.get('reminder_interval')}m")
            pop.acknowledged.connect(self._ack)
            pop.snoozed.connect(lambda _i: setattr(self, "_snooze_until",
                                                   time.time() + float(s.get("reminder_interval")) * 60))
            pop.show_animated()
            self._popups.append(pop)
            offset = pop.height() + 4
        if "mini" in modes:
            mini = MiniReminder(message if len(message) < 70 else title, log_id, auto or 30)
            mini.acknowledged.connect(self._ack)
            mini.place_bottom_right(offset)
            mini.show()
            self._popups.append(mini)
        if "toast" in modes:
            self.tray.showMessage(title, message, make_icon(), 8000)

    # focus
    def update_focus_state(self):
        pass

    def focus_finished(self, res: dict):
        self._focus_was_active = False
        if res["status"] == "completed":
            self.notify("Focus session complete 🎉", f"{fmt_duration(res['elapsed'], True)} locked in · "
                                                    f"{res['interruptions']} interruption(s). +25 XP")
        else:
            self.toast("Focus ended", f"Stopped after {fmt_duration(res['elapsed'], True)}.")
        if isinstance(self.current_page(), FocusPage):
            self.current_page().refresh()

    def achievement(self, code: str):
        a = ACH_MAP.get(code)
        if a:
            self.notify(f"🏅 Achievement unlocked: {a[2]} {a[1]}", a[3])

    # notifications
    def toast(self, title: str, msg: str = "", error: bool = False):
        if self.isVisible() and not self.isMinimized():
            self.toaster.show_msg(title, msg, error)
        elif self.ctx.settings.get("notifications"):
            self.tray.showMessage(title, msg, QSystemTrayIcon.Critical if error else make_icon(), 5000)

    def notify(self, title: str, msg: str):
        if self.ctx.settings.get("notifications"):
            self.tray.showMessage(title, msg, make_icon(), 7000)
        if self.isVisible():
            self.toaster.show_msg(title, msg)

    def status(self, text: str):
        self.statusline.setText(text)
        QTimer.singleShot(6000, lambda: self.statusline.setText(""))

    # actions
    def toggle_pause(self):
        tr = self.ctx.tracker
        if tr.paused or not self.ctx.settings.get("monitoring_enabled"):
            self.ctx.settings.set("monitoring_enabled", True)
            tr.resume()
        else:
            tr.pause()
        self._sync_pause_ui()

    def _sync_pause_ui(self):
        paused = self.ctx.tracker.paused or not self.ctx.settings.get("monitoring_enabled")
        self.pause_btn.setText("▶  RESUME MONITORING" if paused else "⏸  PAUSE MONITORING")
        self.pause_btn.setObjectName("resume" if paused else "pause")
        self.pause_btn.style().unpolish(self.pause_btn)
        self.pause_btn.style().polish(self.pause_btn)
        self.tray_pause.setText("▶ Resume monitoring" if paused else "⏸ Pause monitoring")
        self.tray.setIcon(make_icon("paused" if paused else "active"))

    def _setting_changed(self, key, _value):
        if key == "monitoring_enabled":
            QTimer.singleShot(0, self._sync_pause_ui)
        if key in ("profile",):
            QTimer.singleShot(0, self.update_header)

    def update_header(self):
        prof = self.ctx.settings.get("profile")
        det = self.ctx.person()
        name = prof.get("nickname") or self.ctx.user.get("display_name") or display_name(det, prof)
        av = self.ctx.paths.avatar_path
        self.side_avatar.set(initials(name), str(av) if av.exists() else None)
        self.side_name.setText(name[:22])
        role = "👑 admin" if self.ctx.is_admin else "user"
        self.side_status.setText(f"@{self.ctx.user.get('username')} · {role}"[:30])

    def apply_theme(self, key: str):
        t = theme.set_theme(key)
        QApplication.instance().setStyleSheet(theme.build_qss(t))
        self.ctx.settings.set("theme", key)
        for w in QApplication.allWidgets():
            w.update()
        self.toast(f"{t['emoji']} {t['name']}", "Theme applied. Slay.")

    def _quick_report(self):
        from datetime import date
        self.ctx.tracker.flush()
        run_async(lambda: self.ctx.reports.generate("daily", date.today(), ["pdf"]),
                  lambda paths: self.notify("Report ready 📄", str(paths[0])),
                  lambda m: self.notify("Report failed", m))

    def closeEvent(self, e):
        if not self._quitting and self.ctx.settings.get("minimize_to_tray") and self.tray.isVisible():
            e.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self.tray.showMessage("WorkPulse is still running 👀",
                                      "Monitoring continues in the tray. Right-click the icon to pause or quit.",
                                      make_icon(), 5000)
                self._tray_hint_shown = True
            return
        self._quitting = True
        e.accept()
        self.quit_app()

    def quit_app(self):
        self._quitting = True
        for p in self._popups:
            p.close()
        self.floating.close()
        self.tray.hide()
        QApplication.instance().quit()

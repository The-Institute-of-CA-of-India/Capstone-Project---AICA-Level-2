"""Settings — changes save instantly."""
from __future__ import annotations

import secrets
from pathlib import Path

from PySide6.QtCore import QDate, QTime
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QMessageBox, QPushButton, QSpinBox, QTabWidget, QTimeEdit,
                               QVBoxLayout, QWidget)

from ...analytics import Period
from ...config import APP_VERSION
from ...data_manager import autostart_enabled, set_autostart
from .. import theme
from ..widgets import Card, hbox, label
from .base import BasePage


class ListEditor(QWidget):
    """Editable list of strings (excluded apps/sites, monitored apps)."""

    def __init__(self, items: list[str], placeholder: str, on_change):
        super().__init__()
        self.on_change = on_change
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.setMaximumHeight(140)
        self.list.addItems(items)
        lay.addWidget(self.list)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        add = QPushButton("Add")
        rm = QPushButton("Remove selected")
        add.clicked.connect(self._add)
        self.edit.returnPressed.connect(self._add)
        rm.clicked.connect(self._rm)
        lay.addLayout(hbox(self.edit, add, rm))

    def items(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count())]

    def _add(self):
        v = self.edit.text().strip().lower()
        if v and v not in self.items():
            self.list.addItem(v)
            self.edit.clear()
            self.on_change(self.items())

    def _rm(self):
        for it in self.list.selectedItems():
            self.list.takeItem(self.list.row(it))
        self.on_change(self.items())


class SettingsPage(BasePage):
    title = "Settings"
    subtitle = "Changes save instantly ⚡"
    emoji = "⚙️"

    def build(self):
        s = self.ctx.settings
        self.tabs = QTabWidget()
        self.tabs.addTab(self._general(s), "✨ General")
        self.tabs.addTab(self._reminders(s), "👁️ Reminders")
        self.tabs.addTab(self._privacy(s), "🔐 Privacy")
        self.tabs.addTab(self._alerts(s), "🚨 Alerts")
        self.tabs.addTab(self._data(s), "💾 Data")
        self.tabs.addTab(self._integrations(s), "🧩 Browser extension")
        self.lay.addWidget(self.tabs)
        self.lay.addWidget(label(f"WorkPulse v{APP_VERSION} · data folder: {self.ctx.paths.root}", "muted"))

    # helpers
    def _page(self) -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 14, 4, 4)
        lay.setSpacing(14)
        return w, lay

    def _check(self, text, key, sub=None):
        cb = QCheckBox(text)
        s = self.ctx.settings
        if sub:
            cb.setChecked(bool(s.get(key).get(sub)))
            cb.toggled.connect(lambda v: s.update(key, **{sub: v}))
        else:
            cb.setChecked(bool(s.get(key)))
            cb.toggled.connect(lambda v: s.set(key, v))
        return cb

    def _spin(self, key, lo, hi, suffix="", sub=None):
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sp.setSuffix(suffix)
        sp.setMaximumWidth(320)
        sp.setToolTip("Type a value or use the mouse wheel")
        s = self.ctx.settings
        if sub:
            sp.setValue(int(s.get(key).get(sub, lo)))
            sp.valueChanged.connect(lambda v: s.update(key, **{sub: v}))
        else:
            sp.setValue(int(s.get(key)))
            sp.valueChanged.connect(lambda v: s.set(key, v))
        return sp

    # tabs
    def _general(self, s):
        w, lay = self._page()
        mon = Card("Monitoring")
        f = QFormLayout()
        f.addRow("", self._check("Monitoring enabled (master switch)", "monitoring_enabled"))
        auto = QCheckBox("Start WorkPulse when I sign in to Windows")
        auto.setChecked(autostart_enabled() or bool(s.get("autostart")))
        auto.toggled.connect(self._autostart)
        f.addRow("", auto)
        f.addRow("", self._check("Close button minimises to the system tray", "minimize_to_tray"))
        f.addRow("", self._check("Show the floating Pulse widget on the desktop", "floating_widget"))
        f.addRow("", self._check("Desktop notifications", "notifications"))
        f.addRow("Idle after", self._spin("idle_threshold", 30, 1800, " s without input"))
        f.addRow("", self._check("Meeting awareness: while the microphone is in use (Teams/Zoom call) you are "
                                 "not idle", "meeting_aware"))
        f.addRow("Ask 'where were you?' after", self._spin("idle_prompt_minutes", 0, 240, " min away (0 = never)"))
        f.addRow("", self._check("Global hotkey Ctrl+Alt+P pauses / resumes (restart to apply)", "hotkey_enabled"))
        mon.add(f)
        lay.addWidget(mon)
        sch = Card("Monitoring schedule", "Outside these hours WorkPulse records nothing (shown as paused).")
        sc = s.get("schedule")
        g = QHBoxLayout()
        g.addWidget(self._check("Only monitor during schedule", "schedule", "enabled"))
        self.t_start = QTimeEdit(QTime.fromString(sc.get("start", "09:00"), "HH:mm"))
        self.t_end = QTimeEdit(QTime.fromString(sc.get("end", "18:00"), "HH:mm"))
        for te in (self.t_start, self.t_end):
            te.setDisplayFormat("HH:mm")
            te.timeChanged.connect(self._save_schedule)
        g.addWidget(QLabel("from"))
        g.addWidget(self.t_start)
        g.addWidget(QLabel("to"))
        g.addWidget(self.t_end)
        g.addStretch()
        sch.add(g)
        days = QHBoxLayout()
        self.day_boxes = []
        for i, d in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]):
            cb = QCheckBox(d)
            cb.setChecked(i in sc.get("days", []))
            cb.toggled.connect(self._save_schedule)
            self.day_boxes.append(cb)
            days.addWidget(cb)
        days.addStretch()
        sch.add(days)
        lay.addWidget(sch)
        th = Card("Theme", "Pick your aesthetic")
        row = QHBoxLayout()
        for key, t in theme.THEMES.items():
            b = QPushButton(f"{t['emoji']}  {t['name']}")
            b.setMinimumHeight(54)
            b.setStyleSheet(f"QPushButton {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent']}, "
                            f"stop:1 {t['accent3']}); color: white; border: 2px solid {t['bg']}; border-radius: 16px;"
                            f"font-weight: 800; }}")
            b.clicked.connect(lambda _c=False, k=key: self.window.apply_theme(k))
            row.addWidget(b)
        th.add(row)
        lay.addWidget(th)
        lay.addStretch()
        return w

    def _reminders(self, s):
        w, lay = self._page()
        c = Card("Smart reminder 👁️", "After every interval of continuous use of the same app, WorkPulse pings you. "
                                     "The counter resets when you switch apps or go idle, and never fires while idle.")
        f = QFormLayout()
        f.addRow("", self._check("Reminders enabled", "reminder_enabled"))
        iv = QComboBox()
        opts = [5, 10, 15, 20, 30]
        iv.addItems([f"{m} minutes" for m in opts])
        cur = int(s.get("reminder_interval"))
        iv.setCurrentIndex(opts.index(cur) if cur in opts else 0)
        iv.currentIndexChanged.connect(lambda i: s.set("reminder_interval", opts[i]))
        f.addRow("Interval", iv)
        f.addRow("Modes", hbox(self._check("Blinking eye", "reminder_modes", "eye"),
                               self._check("Desktop toast", "reminder_modes", "toast"),
                               self._check("Mini floating window", "reminder_modes", "mini"), None))
        f.addRow("", self._check("Mute app reminders during focus sessions", "reminder_suppress_in_focus"))
        f.addRow("Auto-hide unanswered after", self._spin("reminder_auto_hide", 0, 600, " s (0 = never)"))
        c.add(f)
        c.add(label("Monitored apps (executable names, e.g. excel.exe). Leave empty to monitor every app:", "muted"))
        c.add(ListEditor(s.get("reminder_apps"), "excel.exe", lambda v: s.set("reminder_apps", v)))
        test = QPushButton("🧪 Test reminder")
        test.clicked.connect(lambda: self.window.show_reminder({"type": "app_reminder", "app": "WorkPulse (test)",
                                                                "exe": "test", "elapsed": 300, "ts": 0}, test=True))
        c.add(hbox(test, None))
        lay.addWidget(c)
        b = Card("Touch-grass breaks 🌿", "A nudge to rest your eyes (20-20-20 rule) after long continuous screen time.")
        f2 = QFormLayout()
        f2.addRow("", self._check("Break reminders enabled", "break_enabled"))
        f2.addRow("Remind after", self._spin("break_interval", 10, 240, " min continuous screen time"))
        b.add(f2)
        lay.addWidget(b)
        lay.addStretch()
        return w

    def _privacy(self, s):
        w, lay = self._page()
        c = Card("What WorkPulse collects", "Never: keystrokes, clipboard, screenshots, document contents, passwords, "
                                           "chat prompts or full URLs.")
        f = QFormLayout()
        f.addRow("", self._check("Store window titles (e.g. 'Budget.xlsx - Excel')", "collect_titles"))
        f.addRow("", self._check("Detect website domains in browsers", "detect_sites"))
        c.add(f)
        c.add(label("Titles from ChatGPT/Claude/Gemini, email, messaging, sign-in and banking pages are replaced with "
                    "just the site name. Private/incognito windows are never recorded in detail. Email addresses in "
                    "titles are masked.", "muted", wrap=True))
        lay.addWidget(c)
        e = Card("Excluded apps 🙈", "These executables are never tracked")
        e.add(ListEditor(s.get("excluded_apps"), "e.g. keepass.exe", lambda v: s.set("excluded_apps", v)))
        lay.addWidget(e)
        e2 = Card("Excluded websites 🙈", "Domains (and their subdomains) never tracked")
        e2.add(ListEditor(s.get("excluded_sites"), "e.g. mybank.com", lambda v: s.set("excluded_sites", v)))
        lay.addWidget(e2)
        cons = s.get("consent")
        cc = Card("Consent")
        cc.add(label(f"Consent given: {'yes' if cons.get('accepted') else 'no'}"
                     + (f" on {__import__('datetime').datetime.fromtimestamp(cons['ts']):%d %b %Y %H:%M}" if cons.get('ts') else ""),
                     "muted"))
        rv = QPushButton("Withdraw consent && stop monitoring")
        rv.setObjectName("danger")
        rv.clicked.connect(self._revoke)
        cc.add(hbox(rv, None))
        lay.addWidget(cc)
        lay.addStretch()
        return w

    def _alerts(self, s):
        w, lay = self._page()
        c = Card("Automated alerts", "Each alert fires at most once per day (long-session alerts once per session).")
        f = QFormLayout()
        f.addRow("", self._check("Alerts enabled", "alerts_enabled"))
        f.addRow("Long-session alert after", self._spin("long_session_minutes", 15, 600, " min in one app"))
        f.addRow("Idle alert after", self._spin("idle_alert_minutes", 10, 600, " min idle per day"))
        f.addRow("Late-night alert from", self._spin("late_night_hour", 18, 23, ":00"))
        c.add(f)
        c.add(label("Daily usage limits and goal alerts are configured on Goals & Badges and App Analytics.", "muted"))
        lay.addWidget(c)
        lay.addStretch()
        return w

    def _data(self, s):
        w, lay = self._page()
        st = Card("Storage locations")
        f = QFormLayout()
        self.db_lab = QLabel(str(self.ctx.db.path))
        self.db_lab.setWordWrap(True)
        mv = QPushButton("Open data folder")
        mv.clicked.connect(lambda: __import__("workpulse.ui.pages.manage", fromlist=["open_path"]).open_path(
            self.ctx.paths.root))
        f.addRow("Your database", hbox(self.db_lab, mv))
        self.rep_lab = QLabel(str(self.ctx.paths.reports_dir))
        rp = QPushButton("Change…")
        rp.clicked.connect(self._reports_dir)
        f.addRow("Reports", hbox(self.rep_lab, rp))
        f.addRow("Keep history for", self._spin("retention_days", 0, 3650, " days (0 = forever)"))
        st.add(f)
        lay.addWidget(st)
        xc = Card("Excel activity log 📊", "A workbook per month with every session, website, idle period (and "
                                           "reason), reminder, focus session and sign-in. Saved in logs\\excel.")
        xf = QFormLayout()
        xf.addRow("", self._check("Keep the Excel log updated automatically", "excel_log", "enabled"))
        xf.addRow("Update every", self._spin("excel_log", 5, 240, " min", "interval_minutes"))
        xc.add(xf)
        ob = QPushButton("📊 Update && open this month's log")
        ob.clicked.connect(self.window.open_excel_log)
        xc.add(hbox(ob, None))
        lay.addWidget(xc)
        bk = Card("Backups")
        bf = QFormLayout()
        bf.addRow("", self._check("Automatic daily backup", "auto_backup"))
        bf.addRow("Keep", self._spin("backup_keep", 1, 100, " automatic backups"))
        bk.add(bf)
        b1 = QPushButton("💾 Back up now")
        b1.clicked.connect(self._backup)
        b2 = QPushButton("♻️ Restore from backup…")
        b2.clicked.connect(self._restore)
        b3 = QPushButton("📁 Open backups folder")
        b3.clicked.connect(lambda: __import__("workpulse.ui.pages.manage", fromlist=["open_path"]).open_path(
            self.ctx.paths.backups_dir))
        bk.add(hbox(b1, b2, b3, None))
        lay.addWidget(bk)
        ex = Card("Export & delete")
        self.d_from = QDateEdit(QDate.currentDate().addDays(-30))
        self.d_to = QDateEdit(QDate.currentDate())
        for d in (self.d_from, self.d_to):
            d.setCalendarPopup(True)
            d.setDisplayFormat("dd MMM yyyy")
        ex.add(hbox(QLabel("From"), self.d_from, QLabel("to"), self.d_to, None))
        e1 = QPushButton("⬇️ Export raw records (CSV/XLSX)")
        e1.clicked.connect(self._export)
        e2 = QPushButton("🗑 Delete this range")
        e2.setObjectName("danger")
        e2.clicked.connect(self._delete_range)
        e3 = QPushButton("💣 Delete ALL history")
        e3.setObjectName("danger")
        e3.clicked.connect(self._delete_all)
        ex.add(hbox(e1, e2, e3, None))
        lay.addWidget(ex)
        lay.addStretch()
        return w

    def _integrations(self, s):
        w, lay = self._page()
        b = s.get("bridge")
        c = Card("Browser extension (optional)", "Gives exact domains instead of guessing from window titles. "
                                                 "Sends only the active tab's domain to 127.0.0.1 — never URLs, "
                                                 "page content or incognito tabs.")
        f = QFormLayout()
        f.addRow("", self._check("Enable local extension bridge (restart required)", "bridge", "enabled"))
        f.addRow("Port", self._spin("bridge", 1024, 65535, "", "port"))
        self.token = QLineEdit(b.get("token", ""))
        self.token.setReadOnly(True)
        regen = QPushButton("New token")
        regen.clicked.connect(self._regen)
        f.addRow("Pairing token", hbox(self.token, regen))
        br = self.ctx.bridge
        f.addRow("Status", QLabel(("🟢 connected" if br.connected else "⚪ waiting for extension") if br and not br.error
                                  else (br.error if br else "disabled")))
        c.add(f)
        c.add(label("Install: open chrome://extensions (or edge://extensions) → enable Developer mode → Load unpacked → "
                    "choose the 'extension' folder next to WorkPulse → open the extension's options → paste the port "
                    "and token.", "muted", wrap=True))
        lay.addWidget(c)
        lay.addStretch()
        return w

    # actions
    def _autostart(self, on: bool):
        ok = set_autostart(on)
        self.ctx.settings.set("autostart", on)
        self.window.toast("Autostart " + ("on" if on else "off"), "" if ok else "Only available on Windows.",
                          error=not ok)

    def _save_schedule(self, *_):
        self.ctx.settings.update("schedule", start=self.t_start.time().toString("HH:mm"),
                                 end=self.t_end.time().toString("HH:mm"),
                                 days=[i for i, cb in enumerate(self.day_boxes) if cb.isChecked()])

    def _revoke(self):
        if QMessageBox.question(self, "Withdraw consent", "Stop monitoring and withdraw consent? WorkPulse will ask "
                                "again next time it starts.") == QMessageBox.Yes:
            self.ctx.settings.set("consent", {"accepted": False, "ts": 0, "version": 1})
            self.ctx.settings.set("monitoring_enabled", False)
            self.ctx.db.audit("consent_withdrawn", "")
            self.window.toast("Consent withdrawn", "Monitoring is off.")

    def _move_db(self):
        path, _ = QFileDialog.getSaveFileName(self, "New database location", "workpulse.db", "SQLite (*.db)")
        if not path:
            return
        self.ctx.tracker.stop()
        try:
            self.ctx.db.move_to(Path(path))
            self.ctx.paths.save_bootstrap(db_path=path)
            self.db_lab.setText(path)
            self.window.toast("Database moved", path)
        finally:
            self.ctx.tracker.start()

    def _reports_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Reports folder", str(self.ctx.paths.reports_dir))
        if path:
            self.ctx.paths.save_bootstrap(reports_dir=path)
            self.rep_lab.setText(path)

    def _backup(self):
        self.background(lambda: self.ctx.data.backup("manual"), lambda p: self.window.toast("Backup saved 💾", str(p)))

    def _restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose backup", str(self.ctx.paths.backups_dir), "SQLite (*.db)")
        if not path:
            return
        if QMessageBox.question(self, "Restore", "Replace current data with this backup? (A safety backup of the "
                                "current data is made first.)") != QMessageBox.Yes:
            return
        self.ctx.tracker.stop()
        try:
            self.ctx.data.restore(Path(path))
            self.ctx.classifier.refresh()
            self.window.toast("Restored ♻️", path)
        except Exception as exc:
            self.window.toast("Restore failed", str(exc), error=True)
        finally:
            self.ctx.tracker.start()

    def _period(self) -> Period:
        a, b = self.d_from.date().toPython(), self.d_to.date().toPython()
        return Period(min(a, b), max(a, b), "export")

    def _export(self):
        p = self._period()
        path, _ = QFileDialog.getSaveFileName(self, "Export raw records", str(self.ctx.paths.reports_dir /
                                              f"WorkPulse_raw_{p.start:%Y%m%d}_{p.end:%Y%m%d}.csv"),
                                              "CSV (*.csv);;Excel (*.xlsx)")
        if path:
            self.background(lambda: self.ctx.data.export_raw(self.ctx.analytics, p, Path(path)),
                            lambda f: self.window.toast("Exported ⬇️", str(f)))

    def _delete_range(self):
        p = self._period()
        if QMessageBox.question(self, "Delete", f"Permanently delete activity from {p.start} to {p.end}?") == QMessageBox.Yes:
            self.background(lambda: self.ctx.data.delete_range(*p.args),
                            lambda n: self.window.toast("Deleted", f"{n} record(s) removed."))

    def _delete_all(self):
        if QMessageBox.warning(self, "Delete ALL", "Permanently delete ALL tracked history? This cannot be undone.",
                               QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            self.ctx.data.backup("pre_delete_all")
            self.background(self.ctx.data.delete_all, lambda _r: self.window.toast("All history deleted",
                                                                                  "A safety backup was saved first."))

    def _regen(self):
        tok = secrets.token_urlsafe(18)
        self.ctx.settings.update("bridge", token=tok)
        if self.ctx.bridge:
            self.ctx.bridge.token = tok
        self.token.setText(tok)

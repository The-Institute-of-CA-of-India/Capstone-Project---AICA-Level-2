"""Reports, Historical Data, Server Connectivity and Me (profile) pages."""
from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import QDate, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSpinBox, QVBoxLayout)

from ...analytics import Period, fmt_duration
from ...sync import SyncError
from ...system_info import display_name, initials
from .. import theme
from ..charts import GroupedBars, LineChart
from ..widgets import Avatar, Card, GradientHero, StatCard, fill_table, grid, hbox, label, make_table
from .base import BasePage


def open_path(path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class ReportsPage(BasePage):
    title = "Reports"
    subtitle = "Professional Word, PDF, Excel & CSV reports from your real data"
    emoji = "📄"

    def build(self):
        c = Card("Generate a report")
        form = QFormLayout()
        form.setSpacing(10)
        self.kind = QComboBox()
        self.kind.addItems(["Daily", "Weekly", "Monthly"])
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd MMM yyyy")
        form.addRow("Report type", self.kind)
        form.addRow("Date (any day in the period)", self.date)
        fm = QHBoxLayout()
        self.fmt = {}
        for key, text in (("docx", "📝 Word"), ("pdf", "📕 PDF"), ("xlsx", "📊 Excel"), ("csv", "🧾 CSV")):
            cb = QCheckBox(text)
            cb.setChecked(key in ("docx", "pdf"))
            self.fmt[key] = cb
            fm.addWidget(cb)
        fm.addStretch()
        form.addRow("Formats", fm)
        self.inc_titles = QCheckBox("Include high-level activity from window titles")
        self.inc_titles.setChecked(True)
        self.inc_person = QCheckBox("Include my name && device details (from the Me page)")
        self.inc_person.setChecked(True)
        form.addRow("", self.inc_titles)
        form.addRow("", self.inc_person)
        c.add(form)
        self.gen = QPushButton("✨ Generate report")
        self.gen.setObjectName("primary")
        self.gen.clicked.connect(self._generate)
        folder = QPushButton("📁 Open reports folder")
        folder.clicked.connect(lambda: open_path(self.ctx.paths.reports_dir))
        xl = QPushButton("📊 Open Excel activity log")
        xl.setToolTip("Always-current workbook: sessions, websites, idle reasons, reminders, focus, sign-ins")
        xl.clicked.connect(self.window.open_excel_log)
        c.add(hbox(self.gen, folder, xl, None))
        c.add(label("Includes: executive summary, active usage, app-wise usage, average session, most-used app, "
                    "longest session, idle analysis, switching analysis, productivity classification, hourly analysis, "
                    "reminder statistics, observations & recommendations — plus comparisons/trends for weekly & monthly.",
                    "muted", wrap=True))
        self.lay.addWidget(c)
        mail = Card("Email reports", "Optional SMTP or Gmail app password. Password is stored in Windows Credential Manager; reports go only to the recipients you enter.")
        mf = QFormLayout()
        self.smtp_host = QLineEdit("smtp.gmail.com"); self.smtp_port = QSpinBox(); self.smtp_port.setRange(1, 65535); self.smtp_port.setValue(465)
        self.smtp_account = QLineEdit(); self.smtp_account.setPlaceholderText("sender@example.com")
        self.smtp_secret = QLineEdit(); self.smtp_secret.setEchoMode(QLineEdit.Password); self.smtp_secret.setPlaceholderText("App password")
        self.recipients = QLineEdit(); self.recipients.setPlaceholderText("one@example.com, two@example.com")
        self.mail_period = QComboBox(); self.mail_period.addItems(["Off", "Daily", "Weekly"])
        self.mail_time = QLineEdit("17:00"); self.mail_time.setMaximumWidth(100)
        mf.addRow("SMTP server", self.smtp_host); mf.addRow("Port (SSL)", self.smtp_port)
        mf.addRow("Sender account", self.smtp_account); mf.addRow("Password", self.smtp_secret)
        mf.addRow("Send to", self.recipients); mf.addRow("Schedule", self.mail_period); mf.addRow("Local send time (HH:MM)", self.mail_time)
        mail.add(mf)
        save_mail = QPushButton("Save email settings"); save_mail.clicked.connect(self._save_email)
        send_mail = QPushButton("Send a report now"); send_mail.setObjectName("primary"); send_mail.clicked.connect(self._send_email)
        mail.add(hbox(save_mail, send_mail, None)); self.lay.addWidget(mail)
        r = Card("Recent reports", "Double-click to open")
        self.list = QListWidget()
        self.list.setMinimumHeight(300)
        self.list.itemDoubleClicked.connect(lambda it: open_path(it.data(Qt.UserRole)))
        r.add(self.list)
        self.lay.addWidget(r)
        cfg = self.ctx.settings.get("email_reports") or {}
        self.smtp_host.setText(cfg.get("host", "smtp.gmail.com")); self.smtp_port.setValue(int(cfg.get("port", 465)))
        self.smtp_account.setText(cfg.get("account", "")); self.recipients.setText(", ".join(cfg.get("recipients", [])))
        self.mail_period.setCurrentText(cfg.get("schedule", "Off")); self.mail_time.setText(cfg.get("time", "17:00"))

    def _save_email(self):
        from ..email_reports import save_password
        account = self.smtp_account.text().strip()
        cfg = {"host": self.smtp_host.text().strip(), "port": self.smtp_port.value(), "account": account,
               "recipients": [x.strip() for x in self.recipients.text().split(",") if x.strip()],
               "schedule": self.mail_period.currentText(), "time": self.mail_time.text().strip()}
        if not cfg["host"] or not account or not cfg["recipients"] or len(cfg["time"]) != 5 or cfg["time"][2] != ":":
            return self.window.toast("Check email settings", "Enter a server, sender, recipient and time as HH:MM.", error=True)
        self.ctx.settings.set("email_reports", cfg)
        if self.smtp_secret.text():
            try: save_password(account, self.smtp_secret.text())
            except Exception as exc: return self.window.toast("Credential Manager unavailable", str(exc), error=True)
            self.smtp_secret.clear()
        self.window.toast("Email settings saved", "Delivery is limited to the recipient addresses shown.")

    def _send_email(self):
        self._save_email()
        cfg = self.ctx.settings.get("email_reports") or {}
        try:
            from ..email_reports import send
            import keyring
            password = keyring.get_password("WorkPulse SMTP", cfg.get("account", ""))
        except Exception as exc:
            return self.window.toast("Email is not ready", str(exc), error=True)
        if not password:
            return self.window.toast("Add an app password", "Enter and save the SMTP password first.", error=True)
        self.ctx.tracker.flush()
        def work():
            paths = self.ctx.reports.generate("daily", date.today(), ["pdf"], include_titles=False, include_person=True)
            if not paths: raise RuntimeError("Report generation returned no file.")
            send(cfg["host"], cfg["port"], cfg["account"], cfg["recipients"], password,
                 "WorkPulse daily report", "Your requested WorkPulse report is attached.", paths[0])
            return paths[0].name
        self.background(work, lambda name: self.window.toast("Report sent", name), "Sending report…")

    def compute(self):
        folder = self.ctx.paths.reports_dir
        files = sorted([p for p in folder.glob("*") if p.suffix.lower() in (".docx", ".pdf", ".xlsx", ".csv", ".png")],
                       key=lambda p: p.stat().st_mtime, reverse=True)[:60]
        return files

    def apply(self, files):
        self.list.clear()
        icons = {".docx": "📝", ".pdf": "📕", ".xlsx": "📊", ".csv": "🧾", ".png": "📸"}
        for f in files:
            it = QListWidgetItem(f"{icons.get(f.suffix.lower(), '📄')}  {f.name}    ·    "
                                 f"{datetime.fromtimestamp(f.stat().st_mtime):%d %b %H:%M}")
            it.setData(Qt.UserRole, str(f))
            self.list.addItem(it)

    def _generate(self):
        formats = [k for k, cb in self.fmt.items() if cb.isChecked()]
        if not formats:
            return self.window.toast("Pick a format", "Choose at least one output format.", error=True)
        kind = self.kind.currentText().lower()
        anchor = self.date.date().toPython()
        self.gen.setEnabled(False)
        self.gen.setText("⏳ Generating…")
        self.ctx.tracker.flush()

        def work():
            return self.ctx.reports.generate(kind, anchor, formats, include_titles=self.inc_titles.isChecked(),
                                             include_person=self.inc_person.isChecked())

        def done(paths):
            self.gen.setEnabled(True)
            self.gen.setText("✨ Generate report")
            self.window.toast("Report ready 🎉", ", ".join(p.name for p in paths))
            if paths:
                open_path(paths[0])
            self.refresh()

        def fail(msg):
            self.gen.setEnabled(True)
            self.gen.setText("✨ Generate report")
            self.window.toast("Report failed", msg, error=True)

        from ..widgets import run_async
        run_async(work, done, fail)


class HistoryPage(BasePage):
    title = "History"
    subtitle = "Trends, comparisons and your all-time stats"
    emoji = "🕰️"

    def build(self):
        t = theme.current()
        self.cmp = {k: StatCard(e, lab, c) for k, e, lab, c in (
            ("d_active", "📅", "Today vs yesterday · screen", t["accent"]),
            ("d_prod", "🚀", "Today vs yesterday · productive", t["good"]),
            ("w_active", "🗓️", "This week vs last · screen", t["accent2"]),
            ("w_prod", "📈", "This week vs last · productive", t["accent3"]))}
        self.lay.addLayout(grid(list(self.cmp.values()), 4))
        self.story = Card("This week in words ✍️", "Automatic summary built from your stored totals")
        self.story_lab = label("", wrap=True, style="font-size: 13.5px; line-height: 150%;")
        self.story.add(self.story_lab)
        self.lay.addWidget(self.story)
        c1 = Card("Last 30 days")
        self.line = LineChart()
        c1.add(self.line)
        self.lay.addWidget(c1)
        row = QGridLayout()
        row.setSpacing(14)
        c2 = Card("This week vs last week")
        self.week = GroupedBars()
        c2.add(self.week)
        c3 = Card("Most-used app by month")
        self.months = make_table(["Month", "Top app", "App time", "Total"])
        c3.add(self.months)
        row.addWidget(c2, 0, 0)
        row.addWidget(c3, 0, 1)
        self.lay.addLayout(row)
        c4 = Card("Daily log")
        self.table = make_table(["Day", "Screen", "Productive", "Neutral", "Entertainment", "Idle", "Sessions"])
        self.table.setMinimumHeight(360)
        c4.add(self.table)
        self.lay.addWidget(c4)

    def compute(self):
        a = self.ctx.analytics
        today = date.today()
        return {"d": a.compare(Period.day(today), Period.day(today).previous()),
                "w": a.compare(Period.week_of(today), Period.week_of(today).previous()),
                "series": a.daily_series(Period.last_n(30)), "week": a.weekday_comparison(today),
                "months": a.monthly_top_apps(6), "story": a.narrative(Period.week_of(today))}

    def apply(self, d):
        t = theme.current()

        def show(card, c):
            ch = c["pct"]
            card.set(fmt_duration(c["current"], True),
                     "new" if ch is None else f"{'▲' if ch >= 0 else '▼'} {abs(ch):.0f}%",
                     f"previous: {fmt_duration(c['previous'], True)}")
        self.story_lab.setText("<br><br>".join(d["story"]))
        show(self.cmp["d_active"], d["d"]["active"])
        show(self.cmp["d_prod"], d["d"]["productive"])
        show(self.cmp["w_active"], d["w"]["active"])
        show(self.cmp["w_prod"], d["w"]["productive"])
        ser = d["series"]
        labels = [datetime.strptime(x["day"], "%Y-%m-%d").strftime("%d %b") for x in ser]
        self.line.set_data(labels, [("Screen", t["accent"], [x["active"] for x in ser]),
                                    ("Productive", t["productive"], [x["productive"] for x in ser])])
        wk = d["week"]
        self.week.set_data([x["day"] for x in wk], [("Last week", t["idle"], [x["last"] for x in wk]),
                                                    ("This week", t["accent"], [x["this"] for x in wk])])
        fill_table(self.months, [[m["month"], m["app"], fmt_duration(m["app_seconds"], True),
                                  fmt_duration(m["total"], True)] for m in d["months"]])
        fill_table(self.table, [[datetime.strptime(x["day"], "%Y-%m-%d").strftime("%a %d %b"),
                                 fmt_duration(x["active"], True), fmt_duration(x["productive"], True),
                                 fmt_duration(x["neutral"], True), fmt_duration(x["entertainment"], True),
                                 fmt_duration(x["idle"], True), x["sessions"]] for x in reversed(ser)], 1)


class ServerPage(BasePage):
    title = "Server Sync"
    subtitle = "Optional, opt-in central dashboard. WorkPulse works 100% offline without it."
    emoji = "☁️"

    def build(self):
        info = Card("What gets shared 🔍")
        info.add(label("Only daily summaries: total active/idle time, productive/neutral/entertainment totals, session "
                       "and switch counts, focus minutes, score and (optionally) per-app totals. Never window titles, "
                       "websites' page titles, files, documents, keystrokes or screenshots. Uploads use HTTPS.",
                       wrap=True))
        self.lay.addWidget(info)
        c = Card("Connection")
        form = QFormLayout()
        cfg = self.ctx.settings.get("server")
        self.enabled = QCheckBox("Enable server synchronisation")
        self.enabled.setChecked(bool(cfg.get("enabled")))
        self.url = QLineEdit(cfg.get("url", ""))
        self.url.setPlaceholderText("https://workpulse.yourcompany.com")
        self.dev = QLineEdit(cfg.get("device_name") or "")
        self.dev.setPlaceholderText("e.g. Finance-Laptop-07")
        self.code = QLineEdit()
        self.code.setEchoMode(QLineEdit.Password)
        self.code.setPlaceholderText("registration code from your administrator")
        self.verify = QCheckBox("Verify TLS certificate")
        self.verify.setChecked(bool(cfg.get("verify_ssl", True)))
        self.share_apps = QCheckBox("Share per-application totals")
        self.share_apps.setChecked(bool(cfg.get("share_app_names", True)))
        self.interval = QSpinBox()
        self.interval.setRange(5, 1440)
        self.interval.setSuffix(" min")
        self.interval.setValue(int(cfg.get("interval_minutes", 30)))
        form.addRow("", self.enabled)
        form.addRow("Server URL", self.url)
        form.addRow("Device name", self.dev)
        form.addRow("Registration code", self.code)
        form.addRow("Sync every", self.interval)
        form.addRow("", self.verify)
        form.addRow("", self.share_apps)
        c.add(form)
        save = QPushButton("💾 Save")
        save.clicked.connect(self._save)
        reg = QPushButton("🔑 Register device")
        reg.setObjectName("primary")
        reg.clicked.connect(self._register)
        test = QPushButton("📶 Test connection")
        test.clicked.connect(self._test)
        sync = QPushButton("🔄 Sync now")
        sync.clicked.connect(self._sync)
        c.add(hbox(save, reg, test, sync, None))
        self.status = label("", "muted", wrap=True)
        c.add(self.status)
        self.lay.addWidget(c)
        lc = Card("Sync log")
        self.table = make_table(["Time", "Status", "Message", "Records"], 2)
        lc.add(self.table)
        self.lay.addWidget(lc)

    def _cfg(self) -> dict:
        cfg = self.ctx.settings.get("server")
        cfg.update(enabled=self.enabled.isChecked(), url=self.url.text().strip(), device_name=self.dev.text().strip(),
                   verify_ssl=self.verify.isChecked(), share_app_names=self.share_apps.isChecked(),
                   interval_minutes=self.interval.value())
        return cfg

    def _save(self):
        self.ctx.settings.set("server", self._cfg())
        self.ctx.db.audit("server_settings_changed", "enabled" if self.enabled.isChecked() else "disabled")
        self.window.toast("Saved", "Server settings updated.")
        self.refresh()

    def _register(self):
        self._save()
        url, code, dev = self.url.text().strip(), self.code.text().strip(), self.dev.text().strip()
        self.background(lambda: self.ctx.sync.register(url, code, dev),
                        lambda _t: (self.window.toast("Registered ✅", "This device is now authorised."), self.refresh()),
                        "Registering…")

    def _test(self):
        self._save()
        self.background(self.ctx.sync.test_connection, lambda s: self.window.toast("Server reachable", f"Status: {s}"))

    def _sync(self):
        self._save()

        def work():
            try:
                return self.ctx.sync.sync_now()
            except SyncError as exc:
                raise RuntimeError(str(exc)) from exc
        self.background(work, lambda n: (self.window.toast("Synced 🔄", f"{n} day(s) uploaded."), self.refresh()))

    def compute(self):
        return self.ctx.db.query("SELECT * FROM sync_logs ORDER BY ts DESC LIMIT 50")

    def apply(self, rows):
        cfg = self.ctx.settings.get("server")
        reg = "registered ✅" if cfg.get("device_token") else "not registered"
        last = rows[0] if rows else None
        self.status.setText(f"Device ID {self.ctx.settings.device_id[:8]}… · {reg} · sync "
                            f"{'ON' if cfg.get('enabled') else 'OFF'}" +
                            (f" · last: {last['status']} at {datetime.fromtimestamp(last['ts']):%d %b %H:%M}" if last else ""))
        fill_table(self.table, [[datetime.fromtimestamp(r["ts"]).strftime("%d %b %H:%M:%S"),
                                 "✅ ok" if r["status"] == "ok" else "❌ " + r["status"], r["message"], r["records"]]
                                for r in rows])


class ProfilePage(BasePage):
    title = "Me"
    subtitle = "Your profile + details read from this PC (stored locally only)"
    emoji = "🪪"

    def build(self):
        self.hero = GradientHero()
        self.avatar = Avatar(120)
        self.hero.lay.addWidget(self.avatar)
        col = QVBoxLayout()
        self.h_name = label("", style="color:white; font-size: 32px; font-weight: 900;")
        self.h_sub = label("", style="color: rgba(255,255,255,.9); font-size: 14px;")
        self.h_status = label("", style="color:white; font-weight: 700; background: rgba(0,0,0,.2); border-radius: 12px;"
                                        "padding: 5px 12px;")
        col.addWidget(self.h_name)
        col.addWidget(self.h_sub)
        col.addLayout(hbox(self.h_status, None))
        self.hero.lay.addLayout(col, 1)
        self.lay.addWidget(self.hero)

        pc = Card("Profile")
        form = QFormLayout()
        prof = self.ctx.settings.get("profile")
        self.nick = QLineEdit(prof.get("nickname", ""))
        self.nick.setPlaceholderText("What should WorkPulse call you?")
        self.role = QLineEdit(prof.get("role", ""))
        self.role.setPlaceholderText("e.g. Financial Analyst · Student · Dev")
        self.st_emoji = QComboBox()
        self.st_emoji.setEditable(True)
        self.st_emoji.addItems(["🎧", "💻", "📚", "☕", "🚀", "🧠", "🌿", "🎨", "📊", "🔥"])
        self.st_emoji.setCurrentText(prof.get("status_emoji", "🎧"))
        self.st_text = QLineEdit(prof.get("status", ""))
        self.st_text.setPlaceholderText("status, e.g. Locked in")
        self.in_reports = QCheckBox("Show my name && device in reports")
        self.in_reports.setChecked(bool(prof.get("show_in_reports", True)))
        self.sys_vis = QCheckBox("Show system details on this page")
        self.sys_vis.setChecked(bool(prof.get("show_system_details", True)))
        form.addRow("Nickname", self.nick)
        form.addRow("Role / title", self.role)
        form.addRow("Status", hbox(self.st_emoji, self.st_text))
        form.addRow("", self.in_reports)
        form.addRow("", self.sys_vis)
        pc.add(form)
        save = QPushButton("💾 Save profile")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        pic = QPushButton("🖼️ Upload photo")
        pic.clicked.connect(self._photo)
        rm = QPushButton("Remove photo")
        rm.clicked.connect(self._rm_photo)
        pc.add(hbox(save, pic, rm, None))
        self.lay.addWidget(pc)

        t = theme.current()
        self.life = {k: StatCard(e, lab, c) for k, e, lab, c in (
            ("hours", "⌛", "Lifetime tracked time", t["accent"]), ("days", "📆", "Days tracked", t["accent2"]),
            ("since", "🌱", "Member since", t["good"]), ("level", "🏅", "Level", t["accent3"]))}
        self.lay.addLayout(grid(list(self.life.values()), 4))

        self.sys_card = Card("This PC", "Read live from Windows. Nothing here leaves your computer.")
        self.sys_grid = QGridLayout()
        self.sys_grid.setSpacing(10)
        self.sys_card.add(self.sys_grid)
        ref = QPushButton("🔄 Refresh details")
        ref.clicked.connect(lambda: self.refresh(True))
        self.sys_card.add(hbox(ref, None))
        self.lay.addWidget(self.sys_card)
        self._force = False

    def refresh(self, force: bool = False):
        self._force = force
        super().refresh()

    def compute(self):
        return {"p": self.ctx.person(refresh=self._force), "life": self.ctx.analytics.lifetime(),
                "level": self.ctx.gamification.level()}

    def apply(self, d):
        det, prof = d["p"], self.ctx.settings.get("profile")
        name = prof.get("nickname") or self.ctx.user.get("display_name") or display_name(det, prof)
        img = str(self.ctx.paths.avatar_path) if self.ctx.paths.avatar_path.exists() else None
        self.avatar.set(initials(name), img)
        self.h_name.setText(name)
        sub = " · ".join(x for x in (prof.get("role"), f"WorkPulse @{self.ctx.user.get('username')}",
                                     f"Windows {det.get('username')}", det.get("computer")) if x)
        self.h_sub.setText(sub)
        self.h_status.setText(f"{prof.get('status_emoji', '')} {prof.get('status') or 'Vibing'}")
        lf = d["life"]
        self.life["hours"].set(fmt_duration(lf["seconds"], True))
        self.life["days"].set(str(lf["days"]))
        self.life["since"].set(datetime.fromtimestamp(lf["first_ts"]).strftime("%d %b %Y") if lf["first_ts"] else "today")
        self.life["since"].value.setStyleSheet("font-size: 18px; font-weight: 800;")
        self.life["level"].set(str(d["level"]["level"]), d["level"]["title"])
        self.sys_card.setVisible(bool(prof.get("show_system_details", True)))
        while self.sys_grid.count():
            w = self.sys_grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        fields = [("👤", "Windows user", det.get("username")), ("📛", "Full name", det.get("full_name") or "—"),
                  ("🖥️", "Computer", det.get("computer")), ("🏢", "Domain / workgroup", det.get("domain") or "—"),
                  ("🛡️", "Account type", "Administrator" if det.get("is_admin") else "Standard user"),
                  ("🪟", "Operating system", f"{det.get('os')} {det.get('os_version')}"),
                  ("🔢", "OS build", det.get("os_build")), ("🧬", "Architecture", det.get("architecture")),
                  ("⚙️", "Processor", det.get("cpu")), ("🧵", "Cores", det.get("cores")),
                  ("🧠", "Memory", det.get("ram")), ("💽", "System drive", det.get("disk")),
                  ("🔋", "Power", det.get("battery")), ("⏰", "Uptime", f"{det.get('uptime')} (since {det.get('boot_time')})"),
                  ("🌐", "Local IP", det.get("local_ip")), ("🗺️", "Locale / timezone",
                                                           f"{det.get('locale') or '—'} · {det.get('timezone') or '—'}"),
                  ("📦", "WorkPulse", f"v{det.get('app_version')} · Python {det.get('python')}")]
        for i, (e, k, v) in enumerate(fields):
            f = QFrame()
            f.setObjectName("cardFlat")
            lay = QVBoxLayout(f)
            lay.setContentsMargins(12, 10, 12, 10)
            lay.setSpacing(2)
            lay.addWidget(label(f"{e}  {k}", "muted", style="font-size: 11px; font-weight: 700;"))
            v_lab = label(str(v or "—"), wrap=True, style="font-weight: 700;")
            v_lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(v_lab)
            self.sys_grid.addWidget(f, i // 3, i % 3)
        for c in range(3):
            self.sys_grid.setColumnStretch(c, 1)

    def _save(self):
        prof = self.ctx.settings.get("profile")
        prof.update(nickname=self.nick.text().strip(), role=self.role.text().strip(),
                    status=self.st_text.text().strip(), status_emoji=self.st_emoji.currentText().strip(),
                    show_in_reports=self.in_reports.isChecked(), show_system_details=self.sys_vis.isChecked())
        self.ctx.settings.set("profile", prof)
        self.window.toast("Profile saved ✨", "Looking good.")
        self.window.update_header()
        self.refresh()

    def _photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a photo", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            return self.window.toast("Not an image", path, error=True)
        side = min(img.width(), img.height())
        img = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side).scaled(
            256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        img.save(str(self.ctx.paths.avatar_path), "PNG")
        self.window.update_header()
        self.refresh()

    def _rm_photo(self):
        try:
            self.ctx.paths.avatar_path.unlink()
        except FileNotFoundError:
            pass
        self.window.update_header()
        self.refresh()

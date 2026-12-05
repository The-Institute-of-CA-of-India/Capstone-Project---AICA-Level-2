"""Live Activity, Application Analytics and Website Analytics pages."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

from ...analytics import fmt_duration
from .. import theme
from ..charts import DonutChart, HBarChart
from ..widgets import Card, PulseDot, StatCard, fill_table, grid, label, make_table
from .base import BasePage, PeriodBar


def tstr(ts):
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S") if ts else "—"


class LivePage(BasePage):
    title = "Live Activity"
    subtitle = "What's on screen right now — updated every second"
    emoji = "📡"
    live = True

    def build(self):
        t = theme.current()
        big = Card()
        row = QHBoxLayout()
        self.dot = PulseDot(size=18)
        row.addWidget(self.dot)
        col = QVBoxLayout()
        self.state = label("", "muted", style="font-weight: 800; letter-spacing: 2px; font-size: 11px;")
        self.app = label("—", style="font-size: 30px; font-weight: 900;")
        self.meta = label("", "muted", wrap=True)
        col.addWidget(self.state)
        col.addWidget(self.app)
        col.addWidget(self.meta)
        row.addLayout(col, 1)
        self.timer = label("00:00", style="font-size: 54px; font-weight: 900; font-family: 'Cascadia Code', Consolas, monospace;")
        row.addWidget(self.timer)
        big.add(row)
        self.lay.addWidget(big)
        self.c_streak = StatCard("🔋", "Continuous screen streak", t["accent"])
        self.c_idle = StatCard("⌨️", "Since last input", t["accent2"])
        self.c_switch = StatCard("🔀", "Switches in last hour", t["accent3"])
        self.c_next = StatCard("👁️", "Next reminder in", t["warn"])
        self.lay.addLayout(grid([self.c_streak, self.c_idle, self.c_switch, self.c_next], 4))
        card = Card("Recent sessions", "Each row is one continuous stint of an app in the foreground")
        self.table = make_table(["App", "Window / site", "Start", "End", "Duration", "Category", "Ended by"], 1)
        self.table.setMinimumHeight(420)
        card.add(self.table)
        self.lay.addWidget(card)

    def compute(self):
        return {"recent": self.ctx.analytics.recent_sessions(40), "switches": self.ctx.analytics.switches_last_hour()}

    def apply(self, d):
        rows = []
        for r in d["recent"]:
            rows.append([r["app_name"], (r["window_title"] or "")[:80], tstr(r["start_ts"]),
                         "● live" if r["is_open"] else tstr(r["end_ts"]), fmt_duration(r["duration"]),
                         r["category"], r["end_reason"] or ""])
        fill_table(self.table, rows)
        self.c_switch.set(str(d["switches"]))

    def live_tick(self, snap):
        t = theme.current()
        st = snap["state"]
        self.state.setText({"active": "● TRACKING", "idle": "AFK / IDLE", "locked": "LOCKED", "paused": "PAUSED",
                            "excluded": "EXCLUDED APP", "stopped": "STOPPED"}.get(st, st.upper()))
        if snap["app"]:
            self.app.setText(snap["app"])
            bits = [snap["exe"] or "", f"PID {snap['pid']}", snap["category"] or ""]
            if snap.get("site"):
                bits.append(f"🌐 {snap['site']}")
            if snap.get("title"):
                bits.append(f"🪟 {snap['title'][:70]}")
            self.meta.setText("   ·   ".join(b for b in bits if b))
            secs = int(snap["elapsed"])
            self.timer.setText(f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}")
            self.dot.set_color(theme.kind_color(snap["kind"]))
        else:
            self.app.setText({"idle": "Away from keyboard", "locked": "Screen locked", "paused": "Paused"}.get(st, "—"))
            self.meta.setText(f"for {fmt_duration(snap.get('idle_for', 0))}" if snap.get("idle_kind") else
                              ("" if snap.get("provider") else "Foreground tracking is available on Windows only."))
            self.timer.setText("--:--")
            self.dot.set_color(t["warn"] if st == "paused" else t["idle"], animate=False)
        self.c_streak.set(fmt_duration(snap["streak"], True))
        self.c_idle.set(fmt_duration(snap["idle_seconds"]))
        s = self.ctx.settings
        if s.get("reminder_enabled") and snap["app"]:
            interval = float(s.get("reminder_interval")) * 60
            left = interval - (snap["continuous"] % interval)
            apps = s.get("reminder_apps")
            self.c_next.set(fmt_duration(left) if (not apps or snap["exe"] in apps) else "not monitored")
        else:
            self.c_next.set("off" if not s.get("reminder_enabled") else "—")


class AppsPage(BasePage):
    title = "App Analytics"
    subtitle = "Every app, every minute — from real foreground tracking"
    emoji = "📱"

    def build(self):
        self.pbar = PeriodBar()
        self.pbar.changed.connect(lambda _p: self.refresh())
        self.lay.addWidget(self.pbar)
        top = QGridLayout()
        top.setSpacing(14)
        c1 = Card("Usage ranking")
        self.bars = HBarChart(max_items=10)
        c1.add(self.bars)
        c2 = Card("Share of time")
        self.donut = DonutChart()
        c2.add(self.donut)
        top.addWidget(c1, 0, 0)
        top.addWidget(c2, 0, 1)
        top.setColumnStretch(0, 3)
        top.setColumnStretch(1, 2)
        self.lay.addLayout(top)
        card = Card("Application table", "Click a row to see window activity and change its category")
        self.table = make_table(["Application", "Category", "Total usage", "Sessions", "Avg session", "Longest",
                                 "Launches", "Last active", "Share"])
        self.table.setMinimumHeight(340)
        self.table.itemSelectionChanged.connect(self._selected)
        card.add(self.table)
        self.lay.addWidget(card)
        self.detail = Card("Select an app ☝️")
        self.d_title = self.detail.lay.itemAt(0).layout().itemAt(0).widget()
        ctrl = QHBoxLayout()
        ctrl.addWidget(QLabel("Category:"))
        self.cat = QComboBox()
        ctrl.addWidget(self.cat)
        self.apply_hist = QCheckBox("apply to history")
        self.apply_hist.setChecked(True)
        ctrl.addWidget(self.apply_hist)
        save = QPushButton("Save category")
        save.setObjectName("primary")
        save.clicked.connect(self._save_cat)
        ctrl.addWidget(save)
        ren = QPushButton("Rename")
        ren.clicked.connect(self._rename)
        ctrl.addWidget(ren)
        self.excl = QPushButton("🙈 Exclude from tracking")
        self.excl.clicked.connect(self._exclude)
        ctrl.addWidget(self.excl)
        lim = QPushButton("⛔ Set daily limit")
        lim.clicked.connect(self._limit)
        ctrl.addWidget(lim)
        ctrl.addStretch()
        self.detail.add(ctrl)
        self.titles = make_table(["Window title (activity)", "Time", "Times seen", "Last seen"])
        self.detail.add(self.titles)
        self.lay.addWidget(self.detail)
        self._exe = None
        self._rows = []

    def compute(self):
        p = self.pbar.period()
        return {"p": p, "apps": self.ctx.analytics.app_usage(p), "cats": self.ctx.classifier.categories()}

    def apply(self, d):
        self._rows = d["apps"]
        self._period = d["p"]
        rows = [[r["app_name"], r["category"], fmt_duration(r["total"]), r["sessions"], fmt_duration(r["avg"]),
                 fmt_duration(r["longest"]), r["launches"],
                 datetime.fromtimestamp(r["last_active"]).strftime("%d %b %H:%M") if r["last_active"] else "",
                 f"{r['share']:.1f}%"] for r in self._rows]
        fill_table(self.table, rows, 2, data=[r["exe"] for r in self._rows])
        colors = {c["name"]: c["color"] for c in d["cats"]}
        self.bars.set_data([(r["app_name"], r["total"], colors.get(r["category"]),
                             f"{r['sessions']} sessions · avg {fmt_duration(r['avg'], True)}") for r in self._rows])
        palette = [theme.current()[k] for k in ("accent", "accent3", "accent2", "good", "warn", "neutral")]
        top = self._rows[:6]
        rest = sum(r["total"] for r in self._rows[6:])
        segs = [(r["app_name"], r["total"], palette[i % 6]) for i, r in enumerate(top)]
        if rest:
            segs.append(("Other", rest, theme.current()["idle"]))
        self.donut.set_data(segs, str(len(self._rows)), "apps used")
        self.cat.clear()
        self.cat.addItems([c["name"] for c in d["cats"]])

    def _selected(self):
        items = self.table.selectedItems()
        if not items:
            return
        exe = self.table.item(items[0].row(), 0).data(Qt.UserRole)
        self._exe = exe
        row = next((r for r in self._rows if r["exe"] == exe), None)
        if not row:
            return
        self.d_title.setText(f"🔎 {row['app_name']}  ·  {exe}")
        self.cat.setCurrentText(row["category"])
        p = self._period

        def work():
            return self.ctx.analytics.window_activity(p, exe, 100)

        def done(rows):
            data = [[r["window_title"], fmt_duration(r["total"]), r["n"],
                     datetime.fromtimestamp(r["last"]).strftime("%d %b %H:%M")] for r in rows]
            if not data:
                data = [["No window titles stored (titles disabled or none captured)", "", "", ""]]
            fill_table(self.titles, data, 1)
        self.background(work, done)

    def _save_cat(self):
        if self._exe:
            self.ctx.classifier.set_app_category(self._exe, self.cat.currentText(), self.apply_hist.isChecked())
            self.window.toast("Category updated ✅", f"{self._exe} → {self.cat.currentText()}")
            self.refresh()

    def _rename(self):
        if not self._exe:
            return
        name, ok = QInputDialog.getText(self, "Rename app", "Display name:")
        if ok and name.strip():
            self.ctx.classifier.rename_app(self._exe, name.strip())
            self.refresh()

    def _exclude(self):
        if not self._exe:
            return
        ex = self.ctx.settings.get("excluded_apps")
        if self._exe not in ex:
            ex.append(self._exe)
            self.ctx.settings.set("excluded_apps", ex)
        self.window.toast("Excluded 🙈", f"{self._exe} will no longer be tracked (Settings → Privacy to undo).")

    def _limit(self):
        if not self._exe:
            return
        goals = self.ctx.settings.get("goals")
        cur = int(goals.get("app_limits", {}).get(self._exe, 60))
        mins, ok = QInputDialog.getInt(self, "Daily limit", f"Minutes per day for {self._exe} (0 = no limit):", cur, 0, 1440)
        if ok:
            limits = goals.get("app_limits", {})
            if mins:
                limits[self._exe] = mins
            else:
                limits.pop(self._exe, None)
            goals["app_limits"] = limits
            self.ctx.settings.set("goals", goals)
            self.window.toast("Limit saved", f"{self._exe}: {mins or 'no'} min/day")


class WebsitesPage(BasePage):
    title = "Website Analytics"
    subtitle = "Domains from browser window metadata (or the optional extension) — never page contents"
    emoji = "🌐"

    def build(self):
        self.pbar = PeriodBar()
        self.pbar.changed.connect(lambda _p: self.refresh())
        self.lay.addWidget(self.pbar)
        t = theme.current()
        self.c_gpt = StatCard("🤖", "ChatGPT foreground time (browser + app)", t["good"])
        self.c_visits = StatCard("🔁", "ChatGPT visits", t["accent2"])
        self.c_avg = StatCard("⏱️", "Avg ChatGPT visit", t["accent"])
        self.c_browser = StatCard("🧭", "Total browser time", t["accent3"])
        self.c_ext = StatCard("🧩", "Browser extension", t["warn"])
        self.lay.addLayout(grid([self.c_gpt, self.c_visits, self.c_avg, self.c_browser, self.c_ext], 5))
        note = label("ℹ️ ChatGPT time = time a ChatGPT tab/app was the active window. It is not conversation time, "
                     "and prompts or chat titles are never stored.", "muted", wrap=True)
        self.lay.addWidget(note)
        c = Card("Top websites")
        self.bars = HBarChart(max_items=10)
        c.add(self.bars)
        self.lay.addWidget(c)
        card = Card("All websites", "Select a row to recategorise a domain")
        self.table = make_table(["Domain", "Total", "Visits", "Avg visit", "Days", "Browser(s)", "Category"])
        self.table.itemSelectionChanged.connect(self._sel)
        card.add(self.table)
        row = QHBoxLayout()
        self.domain = QLineEdit()
        self.domain.setPlaceholderText("domain, e.g. youtube.com")
        self.cat = QComboBox()
        b = QPushButton("Set category")
        b.setObjectName("primary")
        b.clicked.connect(self._save)
        ex = QPushButton("🙈 Exclude site")
        ex.clicked.connect(self._exclude)
        row.addWidget(self.domain, 2)
        row.addWidget(self.cat, 1)
        row.addWidget(b)
        row.addWidget(ex)
        card.add(row)
        self.lay.addWidget(card)

    def compute(self):
        p = self.pbar.period()
        a = self.ctx.analytics
        return {"sites": a.site_usage(p), "gpt": a.chatgpt(p), "browser": a.browser_time(p),
                "cats": self.ctx.classifier.categories()}

    def apply(self, d):
        g = d["gpt"]
        self.c_gpt.set(fmt_duration(g["total"], True), f"web {fmt_duration(g['web'], True)} · app {fmt_duration(g['app'], True)}")
        self.c_visits.set(str(g["visits"]))
        self.c_avg.set(fmt_duration(g["avg"], True))
        self.c_browser.set(fmt_duration(d["browser"], True))
        br = self.ctx.bridge
        self.c_ext.set("Connected ✅" if br and br.connected else ("Not paired" if br else "Off"),
                       br.browser if br and br.connected else "")
        self.c_ext.value.setStyleSheet("font-size: 16px; font-weight: 800;")
        colors = {c["name"]: c["color"] for c in d["cats"]}
        self.bars.set_data([(r["site"], r["total"], colors.get(r["category"]), f"{r['visits']} visits")
                            for r in d["sites"]])
        fill_table(self.table, [[r["site"], fmt_duration(r["total"]), r["visits"], fmt_duration(r["avg"]), r["days"],
                                 r["browsers"] or "", r["category"]] for r in d["sites"]], 1)
        self.cat.clear()
        self.cat.addItems([c["name"] for c in d["cats"]])

    def _sel(self):
        items = self.table.selectedItems()
        if items:
            r = items[0].row()
            self.domain.setText(self.table.item(r, 0).text())
            self.cat.setCurrentText(self.table.item(r, 6).text())

    def _save(self):
        dom = self.domain.text().strip()
        if dom:
            self.ctx.classifier.set_site_category(dom, self.cat.currentText())
            self.window.toast("Site category saved ✅", f"{dom} → {self.cat.currentText()}")
            self.refresh()

    def _exclude(self):
        dom = self.domain.text().strip().lower()
        if dom:
            ex = self.ctx.settings.get("excluded_sites")
            if dom not in ex:
                ex.append(dom)
                self.ctx.settings.set("excluded_sites", ex)
            self.window.toast("Site excluded 🙈", f"{dom} won't be tracked.")

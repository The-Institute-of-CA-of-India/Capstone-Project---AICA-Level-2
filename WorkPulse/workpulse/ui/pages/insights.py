"""Productivity, Focus, Goals & Badges and Pulse Wrapped pages."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QColorDialog, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QProgressBar, QPushButton, QSpinBox, QVBoxLayout)

from ...analytics import Period, fmt_duration
from ...gamification import ACHIEVEMENTS
from .. import theme
from ..charts import DonutChart, LineChart
from ..widgets import Card, GradientHero, RingProgress, StatCard, fill_table, grid, hbox, label, make_table
from .base import BasePage


class ProductivityPage(BasePage):
    title = "Productivity"
    subtitle = "How your time splits across productive, neutral & entertainment apps"
    emoji = "📈"

    def build(self):
        top = QGridLayout()
        top.setSpacing(14)
        sc = Card("Daily productivity score", "Configurable — weights live below")
        row = QHBoxLayout()
        self.ring = RingProgress(170, 16)
        row.addWidget(self.ring)
        self.expl = QVBoxLayout()
        row.addLayout(self.expl, 1)
        sc.add(row)
        dc = Card("Today by type")
        self.donut = DonutChart()
        dc.add(self.donut)
        top.addWidget(sc, 0, 0)
        top.addWidget(dc, 0, 1)
        top.setColumnStretch(0, 3)
        top.setColumnStretch(1, 2)
        self.lay.addLayout(top)
        lc = Card("Productivity ratio — last 14 days", "Productive usage ÷ total active usage × 100")
        self.line = LineChart(percent=True)
        lc.add(self.line)
        self.lay.addWidget(lc)
        cc = Card("Categories", "Usage per category today. Add your own custom categories.")
        self.cat_table = make_table(["Category", "Counts as", "Today", "Apps assigned"])
        cc.add(self.cat_table)
        add = QHBoxLayout()
        self.new_name = QLineEdit()
        self.new_name.setPlaceholderText("New category name (e.g. Accounting)")
        self.new_kind = QComboBox()
        self.new_kind.addItems(["productive", "neutral", "entertainment"])
        self._color = theme.current()["accent2"]
        self.color_btn = QPushButton("🎨 Colour")
        self.color_btn.clicked.connect(self._pick)
        b = QPushButton("➕ Add")
        b.setObjectName("primary")
        b.clicked.connect(self._add)
        d = QPushButton("🗑 Delete selected")
        d.clicked.connect(self._delete)
        for w in (self.new_name, self.new_kind, self.color_btn, b, d):
            add.addWidget(w)
        cc.add(add)
        self.lay.addWidget(cc)
        wc = Card("Score weights", "How much each part counts toward the 0–100 score")
        wrow = QHBoxLayout()
        self.w = {}
        for k, lab in (("productive", "Productive share"), ("focus", "Focus time"), ("idle", "Low idle")):
            sp = QSpinBox()
            sp.setRange(0, 100)
            self.w[k] = sp
            wrow.addWidget(QLabel(lab))
            wrow.addWidget(sp)
        sv = QPushButton("Save weights")
        sv.clicked.connect(self._save_w)
        wrow.addWidget(sv)
        wrow.addStretch()
        wc.add(wrow)
        wc.add(label("⚠️ Time in a 'productive' app is not automatically productive work. The score describes "
                     "where time went, not the value of what was produced.", "muted", wrap=True))
        self.lay.addWidget(wc)

    def compute(self):
        a = self.ctx.analytics
        today = date.today()
        p = Period.day(today)
        series = a.daily_series(Period.last_n(14))
        cats = a.category_breakdown(p)
        counts = {r["category"]: r["n"] for r in self.ctx.db.query(
            "SELECT category, COUNT(*) n FROM applications GROUP BY category")}
        return {"s": a.summary(p), "score": a.productivity_score(p), "series": series,
                "cats": self.ctx.classifier.categories(), "usage": {c["name"]: c["secs"] for c in cats},
                "counts": counts}

    def apply(self, d):
        t = theme.current()
        sc = d["score"]
        self.ring.set(sc["score"] / 100, f"{sc['score']:.0f}", f"grade {sc['grade']}")
        while self.expl.count():
            w = self.expl.takeAt(0).widget()
            if w:
                w.deleteLater()
        for line in sc["explanation"]:
            self.expl.addWidget(label("• " + line, wrap=True))
        s = d["s"]
        self.donut.set_data([("Productive", s["productive"], t["productive"]), ("Neutral", s["neutral"], t["neutral"]),
                             ("Entertainment", s["entertainment"], t["entertainment"])],
                            f"{s['productivity_ratio']:.0f}%", "productive")
        ser = d["series"]
        self.line.set_data([datetime.strptime(x["day"], "%Y-%m-%d").strftime("%d %b") for x in ser],
                           [("Productivity %", t["accent"],
                             [x["productive"] / x["active"] * 100 if x["active"] else 0 for x in ser])])
        fill_table(self.cat_table, [[c["name"], c["kind"], fmt_duration(d["usage"].get(c["name"], 0)),
                                     d["counts"].get(c["name"], 0)] for c in d["cats"]])
        for i, c in enumerate(d["cats"]):
            self.cat_table.item(i, 0).setForeground(QColor(c["color"]))
        weights = self.ctx.settings.get("score_weights")
        for k, sp in self.w.items():
            sp.setValue(int(weights.get(k, 0)))

    def _pick(self):
        c = QColorDialog.getColor(QColor(self._color), self)
        if c.isValid():
            self._color = c.name()
            self.color_btn.setStyleSheet(f"border-color: {self._color}; color: {self._color};")

    def _add(self):
        name = self.new_name.text().strip()
        if not name:
            return
        try:
            self.ctx.classifier.add_category(name, self.new_kind.currentText(), self._color)
            self.new_name.clear()
            self.refresh()
        except Exception as exc:
            self.window.toast("Could not add category", str(exc), error=True)

    def _delete(self):
        items = self.cat_table.selectedItems()
        if not items:
            return
        name = self.cat_table.item(items[0].row(), 0).text()
        try:
            self.ctx.classifier.delete_category(name)
            self.refresh()
        except ValueError as exc:
            self.window.toast("Not allowed", str(exc), error=True)

    def _save_w(self):
        self.ctx.settings.set("score_weights", {k: sp.value() for k, sp in self.w.items()})
        self.window.toast("Weights saved", "Score recalculated with your weights.")
        self.refresh()


class FocusPage(BasePage):
    title = "Focus Sessions"
    subtitle = "Pomodoro-style deep work. Entertainment apps count as interruptions."
    emoji = "🎯"
    live = True

    def build(self):
        hero = Card()
        row = QHBoxLayout()
        self.ring = RingProgress(230, 18)
        row.addWidget(self.ring)
        col = QVBoxLayout()
        col.addWidget(label("Ready to lock in? 🔒", style="font-size: 22px; font-weight: 900;"))
        self.status = label("Pick a length and hit start.", "muted", wrap=True)
        col.addWidget(self.status)
        self.name = QLineEdit()
        self.name.setPlaceholderText("What are you working on? (optional)")
        col.addWidget(self.name)
        presets = QHBoxLayout()
        self.group = QButtonGroup(self)
        default = int(self.ctx.settings.get("focus_minutes"))
        for m in (15, 25, 50, 90):
            b = QPushButton(f"{m} min")
            b.setObjectName("pill")
            b.setCheckable(True)
            b.setProperty("m", m)
            b.setChecked(m == default)
            self.group.addButton(b)
            presets.addWidget(b)
        self.custom = QSpinBox()
        self.custom.setRange(5, 240)
        self.custom.setValue(default)
        self.custom.setSuffix(" min")
        presets.addWidget(self.custom)
        self.group.buttonClicked.connect(lambda b: self.custom.setValue(b.property("m")))
        col.addLayout(presets)
        btns = QHBoxLayout()
        self.start_btn = QPushButton("▶  Start focus")
        self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self._start)
        self.stop_btn = QPushButton("■  End session")
        self.stop_btn.clicked.connect(self._stop)
        btns.addWidget(self.start_btn)
        btns.addWidget(self.stop_btn)
        col.addLayout(btns)
        col.addStretch()
        row.addLayout(col, 1)
        hero.add(row)
        self.lay.addWidget(hero)
        t = theme.current()
        self.c = {k: StatCard(e, lab, c) for k, e, lab, c in (
            ("today", "📅", "Focus time today", t["accent"]), ("done", "✅", "Completed today", t["good"]),
            ("rate", "🎯", "Completion rate (7 days)", t["accent2"]), ("intr", "📵", "Interruptions (7 days)", t["bad"]))}
        self.lay.addLayout(grid(list(self.c.values()), 4))
        card = Card("History")
        self.table = make_table(["Label", "Started", "Planned", "Actual", "Status", "Interruptions", "Main app"])
        card.add(self.table)
        self.lay.addWidget(card)

    def _start(self):
        mins = self.custom.value()
        self.ctx.settings.set("focus_minutes", mins)
        self.ctx.focus.start(mins, self.name.text().strip())
        self.window.toast("Focus mode ON 🔒", f"{mins} minutes. App reminders are muted. You got this.")
        self.window.update_focus_state()

    def _stop(self):
        res = self.ctx.focus.stop()
        if res:
            self.window.focus_finished(res)
        self.refresh()

    def compute(self):
        a = self.ctx.analytics
        return {"today": a.focus_stats(Period.day(date.today())), "week": a.focus_stats(Period.last_n(7)),
                "hist": a.focus_history(40)}

    def apply(self, d):
        self.c["today"].set(fmt_duration(d["today"]["seconds"], True))
        self.c["done"].set(str(d["today"]["completed"]), f"of {d['today']['sessions']}")
        self.c["rate"].set(f"{d['week']['completion_rate']:.0f}%", f"{d['week']['sessions']} sessions")
        self.c["intr"].set(str(d["week"]["interruptions"]))
        fill_table(self.table, [[r["label"], datetime.fromtimestamp(r["start_ts"]).strftime("%d %b %H:%M"),
                                 fmt_duration(r["planned"], True), fmt_duration(r["actual"], True),
                                 {"completed": "✅ completed", "abandoned": "🟡 ended early",
                                  "interrupted": "🔴 interrupted", "running": "⏳ running"}.get(r["status"], r["status"]),
                                 r["interruptions"], r["primary_app"] or ""] for r in d["hist"]])

    def live_tick(self, snap):
        st = self.ctx.focus.status() if self.ctx.focus.is_active() else None
        running = st is not None and st["status"] == "running"
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        if running:
            rem = int(st["remaining"])
            self.ring.set(st["elapsed"] / st["planned"], f"{rem // 60:02d}:{rem % 60:02d}", st["label"][:22])
            self.status.setText(f"🔒 Locked in · {st['interruptions']} interruption(s) so far. "
                                f"Currently in {snap.get('app') or '—'}.")
        else:
            m = self.custom.value()
            self.ring.set(0, f"{m:02d}:00", "ready")
            self.status.setText("Pick a length and hit start.")


class GoalsPage(BasePage):
    title = "Goals & Badges"
    subtitle = "Level up, keep the streak alive, collect achievements"
    emoji = "🏅"

    def build(self):
        self.hero = GradientHero()
        col = QVBoxLayout()
        self.lvl = label("Level 1", style="color:white; font-size: 34px; font-weight: 900;")
        self.lvl_sub = label("", style="color: rgba(255,255,255,.9); font-size: 13px;")
        self.xpbar = QProgressBar()
        self.xpbar.setStyleSheet("QProgressBar{background: rgba(0,0,0,.25); height: 14px; border-radius: 7px; color: white;}"
                                 "QProgressBar::chunk{background: white; border-radius: 7px;}")
        col.addWidget(self.lvl)
        col.addWidget(self.lvl_sub)
        col.addWidget(self.xpbar)
        self.hero.lay.addLayout(col, 2)
        scol = QVBoxLayout()
        self.streak = label("🔥 0", style="color:white; font-size: 44px; font-weight: 900;")
        self.streak_sub = label("", style="color: rgba(255,255,255,.9);")
        scol.addWidget(self.streak, 0, Qt.AlignRight)
        scol.addWidget(self.streak_sub, 0, Qt.AlignRight)
        self.hero.lay.addLayout(scol, 1)
        self.lay.addWidget(self.hero)

        gc = Card("Daily goals", "Progress updates from today's tracked data")
        self.goal_rows = {}
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        defs = [("min_productive_minutes", "🚀 Productive time (minimum)", True),
                ("min_focus_minutes", "🎯 Focus time (minimum)", True),
                ("max_entertainment_minutes", "🎮 Entertainment (maximum)", False),
                ("max_screen_minutes", "📵 Total screen time (maximum)", False)]
        for i, (key, text, is_min) in enumerate(defs):
            sp = QSpinBox()
            sp.setRange(0, 1440)
            sp.setSuffix(" min")
            bar = QProgressBar()
            bar.setRange(0, 100)
            info = QLabel("")
            info.setObjectName("muted")
            g.addWidget(QLabel(text), i, 0)
            g.addWidget(sp, i, 1)
            g.addWidget(bar, i, 2)
            g.addWidget(info, i, 3)
            self.goal_rows[key] = (sp, bar, info, is_min)
        g.setColumnStretch(2, 1)
        gc.add(g)
        save = QPushButton("💾 Save goals")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        gc.add(hbox(save, None))
        self.lay.addWidget(gc)
        lc = Card("App limits", "Set limits from App Analytics → select an app → ⛔ Set daily limit")
        self.limits = make_table(["App", "Limit", "Used today", "Status"])
        self.limits.setMinimumHeight(140)
        lc.add(self.limits)
        self.lay.addWidget(lc)
        ac = Card("Achievements")
        self.ach_grid = QGridLayout()
        self.ach_grid.setSpacing(12)
        ac.add(self.ach_grid)
        self.lay.addWidget(ac)

    def compute(self):
        g = self.ctx.gamification
        new = g.evaluate()
        p = Period.day(date.today())
        a = self.ctx.analytics
        return {"level": g.level(), "streak": g.streak(), "unlocked": g.unlocked(), "new": new,
                "s": a.summary(p), "f": a.focus_stats(p), "apps": {r["exe"]: r for r in a.app_usage(p)}}

    def apply(self, d):
        t = theme.current()
        lv = d["level"]
        self.lvl.setText(f"Level {lv['level']} · {lv['title']}")
        self.lvl_sub.setText(f"{lv['xp']:.0f} XP total · {lv['need'] - lv['into']:.0f} XP to next level  "
                             "(1 XP per productive minute, +25 per focus session, +50 per badge)")
        self.xpbar.setValue(int(lv["into"] / lv["need"] * 100))
        st = d["streak"]
        self.streak.setText(f"🔥 {st['current']}")
        self.streak_sub.setText(f"day streak · best {st['best']} · goal {st['goal_minutes']:.0f} productive min/day")
        goals = self.ctx.settings.get("goals")
        used = {"min_productive_minutes": d["s"]["productive"], "min_focus_minutes": d["f"]["seconds"],
                "max_entertainment_minutes": d["s"]["entertainment"], "max_screen_minutes": d["s"]["active"]}
        for key, (sp, bar, info, is_min) in self.goal_rows.items():
            target = int(goals.get(key, 0))
            sp.setValue(target)
            u = used[key]
            pct = int(min(100, u / (target * 60) * 100)) if target else 0
            bar.setValue(pct)
            if is_min:
                info.setText(("✅ done! " if pct >= 100 else "") + f"{fmt_duration(u, True)} / {target}m")
            else:
                info.setText(("⚠️ over! " if u > target * 60 and target else "") + f"{fmt_duration(u, True)} / {target}m")
        lim = goals.get("app_limits", {})
        rows = []
        for exe, mins in lim.items():
            u = d["apps"].get(exe, {}).get("total", 0)
            name = d["apps"].get(exe, {}).get("app_name", exe)
            rows.append([name, f"{mins} min", fmt_duration(u, True), "⛔ reached" if u >= mins * 60 else "✅ ok"])
        fill_table(self.limits, rows or [["No app limits yet", "", "", ""]])
        while self.ach_grid.count():
            w = self.ach_grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, (code, emoji, title, desc) in enumerate(ACHIEVEMENTS):
            got = code in d["unlocked"]
            f = QFrame()
            f.setObjectName("cardFlat")
            if got:
                f.setStyleSheet(f"QFrame#cardFlat {{ border: 1px solid {t['accent']}; }}")
            lay = QVBoxLayout(f)
            lay.setContentsMargins(12, 12, 12, 12)
            e = QLabel(emoji if got else "🔒")
            e.setStyleSheet("font-size: 30px;" + ("" if got else "color: grey;"))
            lay.addWidget(e)
            lay.addWidget(label(title, style="font-weight: 800;"))
            lay.addWidget(label(desc, "muted", wrap=True))
            if got:
                lay.addWidget(label("Unlocked " + datetime.fromtimestamp(d["unlocked"][code]).strftime("%d %b %Y"),
                                    style=f"color: {t['accent']}; font-size: 11px; font-weight: 700;"))
            self.ach_grid.addWidget(f, i // 4, i % 4)
        for c in range(4):
            self.ach_grid.setColumnStretch(c, 1)
        for code in d["new"]:
            self.window.achievement(code)

    def _save(self):
        goals = self.ctx.settings.get("goals")
        for key, (sp, *_rest) in self.goal_rows.items():
            goals[key] = sp.value()
        self.ctx.settings.set("goals", goals)
        self.window.toast("Goals saved 🎯", "Progress and alerts use your new targets.")
        self.refresh()


class WrappedPage(BasePage):
    title = "Pulse Wrapped"
    subtitle = "Your screen-time recap, story style. Screenshot-ready 📸"
    emoji = "🎁"

    def build(self):
        bar = QHBoxLayout()
        self.group = QButtonGroup(self)
        for text, key in (("Today", "day"), ("Yesterday", "yday"), ("This week", "week"), ("This month", "month")):
            b = QPushButton(text)
            b.setObjectName("pill")
            b.setCheckable(True)
            b.setProperty("k", key)
            b.setChecked(key == "day")
            self.group.addButton(b)
            bar.addWidget(b)
        self.group.buttonClicked.connect(lambda _b: self.refresh())
        bar.addStretch()
        save = QPushButton("📸 Save as image")
        save.clicked.connect(self._save_img)
        bar.addWidget(save)
        self.lay.addLayout(bar)
        self.board = QFrame()
        self.board_lay = QGridLayout(self.board)
        self.board_lay.setSpacing(14)
        self.lay.addWidget(self.board)
        mc = Card("Vibe check 💬", "How are you feeling right now? (stored locally, shows up in your recap)")
        row = QHBoxLayout()
        self.moods = QButtonGroup(self)
        for m in ("🤩", "😊", "😐", "😮‍💨", "😩", "🤯", "😴"):
            b = QPushButton(m)
            b.setObjectName("mood")
            b.setCheckable(True)
            self.moods.addButton(b)
            row.addWidget(b)
        row.addStretch()
        self.moods.buttonClicked.connect(self._mood)
        mc.add(row)
        self.lay.addWidget(mc)

    def _period(self) -> Period:
        k = self.group.checkedButton().property("k")
        today = date.today()
        return {"day": Period.day(today), "yday": Period.day(today - timedelta(days=1)),
                "week": Period.week_of(today), "month": Period.month_of(today)}[k]

    def compute(self):
        return self.ctx.gamification.wrapped(self._period())

    def _tile(self, top: str, big: str, sub: str, c1: str, c2: str, big_px: int = 34) -> QFrame:
        f = QFrame()
        f.setStyleSheet(f"QFrame {{ border-radius: 24px; background: qlineargradient(x1:0,y1:0,x2:1,y2:1, "
                        f"stop:0 {c1}, stop:1 {c2}); }} QLabel {{ color: white; background: transparent; }}")
        f.setMinimumHeight(170)
        lay = QVBoxLayout(f)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.addWidget(label(top, style="font-size: 12px; font-weight: 800; letter-spacing: 1px;"))
        lay.addStretch()
        lay.addWidget(label(big, wrap=True, style=f"font-size: {big_px}px; font-weight: 900;"))
        lay.addWidget(label(sub, wrap=True, style="font-size: 12.5px;"))
        return f

    def apply(self, w):
        t = theme.current()
        while self.board_lay.count():
            it = self.board_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        s = w["summary"]
        p = s["period"]
        e, vibe, cap = w["vibe"]
        tiles = [
            (self._tile(f"PULSE WRAPPED · {p.label.upper()}", w["screen_time_text"], "total screen time (foreground, non-idle)",
                        t["accent"], t["accent3"], 54), 0, 0, 1, 2),
            (self._tile("YOUR VIBE", f"{e} {vibe}", cap, "#0EA5E9", "#6366F1"), 0, 2, 1, 1),
        ]
        if w["apps"]:
            a0 = w["apps"][0]
            tiles.append((self._tile("TOP APP 🏆", a0["app_name"], f"{fmt_duration(a0['total'], True)} · "
                                     f"{a0['sessions']} sessions", "#F59E0B", "#EF4444"), 1, 0, 1, 1))
            lst = "\n".join(f"{i + 1}. {a['app_name'][:24]} — {fmt_duration(a['total'], True)}"
                            for i, a in enumerate(w["apps"]))
            tiles.append((self._tile("TOP 5 APPS", "", lst, "#10B981", "#0D9488", 4), 1, 1, 1, 1))
        else:
            tiles.append((self._tile("TOP APP", "—", "Nothing tracked yet", "#64748B", "#334155"), 1, 0, 1, 2))
        ph = w["peak_hour"]
        tiles.append((self._tile("PEAK HOUR ⚡", f"{ph:02d}:00" if ph is not None else "—",
                                 "when you were most active", "#8B5CF6", "#EC4899"), 1, 2, 1, 1))
        tiles.append((self._tile("PRODUCTIVE 🚀", f"{s['productivity_ratio']:.0f}%",
                                 f"{fmt_duration(s['productive'], True)} in productive apps", "#22C55E", "#14B8A6"), 2, 0, 1, 1))
        tiles.append((self._tile("SWITCHES 🔀", str(s["switches"]), w["switches_caption"], "#F43F5E", "#F97316"), 2, 1, 1, 1))
        f = w["focus"]
        tiles.append((self._tile("FOCUS 🎯", fmt_duration(f["seconds"], True),
                                 f"{f['completed']} session(s) completed", "#6366F1", "#06B6D4"), 2, 2, 1, 1))
        site = w["sites"][0]["site"] if w["sites"] else "—"
        tiles.append((self._tile("TOP WEBSITE 🌐", site, fmt_duration(w["sites"][0]["total"], True) if w["sites"] else
                                 "no browser data", "#0EA5E9", "#22D3EE", 24), 3, 0, 1, 1))
        tiles.append((self._tile("IDLE / AFK 😴", fmt_duration(s["idle"], True), "time away from the keyboard",
                                 "#475569", "#1E293B"), 3, 1, 1, 1))
        tiles.append((self._tile("MOOD 💬", w["top_mood"] or "—", "most-logged vibe check", "#DB2777", "#9333EA"), 3, 2, 1, 1))
        for tile, r, c, rs, cs in tiles:
            self.board_lay.addWidget(tile, r, c, rs, cs)
        for c in range(3):
            self.board_lay.setColumnStretch(c, 1)

    def _mood(self, b):
        self.ctx.gamification.log_mood(b.text())
        self.window.toast("Vibe logged", f"Feeling {b.text()} — noted.")
        QTimer.singleShot(300, self.refresh)

    def _save_img(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save Wrapped", str(self.ctx.paths.reports_dir /
                                              f"PulseWrapped_{date.today():%Y%m%d}.png"), "PNG (*.png)")
        if path:
            self.board.grab().save(path, "PNG")
            self.window.toast("Saved 📸", path)

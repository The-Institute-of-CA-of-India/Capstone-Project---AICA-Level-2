"""Home / Overview — Digital-Wellbeing style dashboard."""
from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout

from ...analytics import Period, fmt_duration
from ...gamification import vibe_for
from ...system_info import display_name
from .. import theme
from ..charts import DonutChart, HBarChart, StackedColumns
from ..widgets import Card, GradientHero, PulseDot, RingProgress, StatCard, chip, grid, hbox, label
from .base import BasePage


def greeting() -> str:
    h = datetime.now().hour
    return ("Up late" if h < 5 else "Good morning" if h < 12 else "Good afternoon" if h < 17
            else "Good evening")


class OverviewPage(BasePage):
    title = "Overview"
    subtitle = "Your day at a glance — refreshed live"
    emoji = "🏠"
    live = True

    def build(self):
        # hero
        self.hero = GradientHero()
        left = QVBoxLayout()
        left.setSpacing(4)
        self.hello = label("", style="color:white; font-size: 15px; font-weight:600;")
        self.screen = label("0m", style="color:white; font-size: 52px; font-weight: 900;")
        self.screen_sub = label("screen time today", style="color: rgba(255,255,255,0.85); font-size: 13px;")
        self.vibe = label("", style="color:white; font-size: 14px; font-weight:700; background: rgba(0,0,0,0.18);"
                                    "border-radius: 12px; padding: 5px 12px;")
        left.addWidget(self.hello)
        left.addWidget(self.screen)
        left.addWidget(self.screen_sub)
        left.addSpacing(6)
        left.addLayout(hbox(self.vibe, None))
        self.hero.lay.addLayout(left, 2)
        self.ring_ratio = RingProgress(130, 13)
        self.ring_score = RingProgress(130, 13)
        for r, cap in ((self.ring_ratio, "productive"), (self.ring_score, "score")):
            col = QVBoxLayout()
            col.addWidget(r, 0, Qt.AlignCenter)
            col.addWidget(label(cap, style="color:white; font-weight:600;"), 0, Qt.AlignCenter)
            self.hero.lay.addLayout(col)
        side = QVBoxLayout()
        self.streak = label("🔥 0", style="color:white; font-size: 26px; font-weight: 900;")
        self.streak_sub = label("day streak", style="color: rgba(255,255,255,.85);")
        self.level = label("Lv 1", style="color:white; font-size: 18px; font-weight: 800;")
        self.level_sub = label("", style="color: rgba(255,255,255,.85);")
        for w in (self.streak, self.streak_sub, self.level, self.level_sub):
            side.addWidget(w, 0, Qt.AlignRight)
        side.addStretch()
        self.hero.lay.addLayout(side, 1)
        self.lay.addWidget(self.hero)

        # now playing
        self.now = Card()
        row = QHBoxLayout()
        self.dot = PulseDot()
        row.addWidget(self.dot)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.now_label = label("NOW VIBING IN", "muted", style="font-size: 10.5px; font-weight: 800; letter-spacing: 2px;")
        self.now_app = label("—", style="font-size: 20px; font-weight: 800;")
        self.now_title = label("", "muted")
        col.addWidget(self.now_label)
        col.addWidget(self.now_app)
        col.addWidget(self.now_title)
        row.addLayout(col, 1)
        self.now_chip = chip("")
        row.addWidget(self.now_chip)
        self.now_time = label("00:00", style="font-size: 30px; font-weight: 900; font-family: 'Cascadia Code', Consolas, monospace;")
        row.addWidget(self.now_time)
        self.now.add(row)
        self.lay.addWidget(self.now)

        t = theme.current()
        self.cards = {
            "productive": StatCard("🚀", "Productive", t["productive"]),
            "neutral": StatCard("🧩", "Neutral", t["neutral"]),
            "entertainment": StatCard("🎮", "Entertainment", t["entertainment"]),
            "idle": StatCard("😴", "Idle", t["idle"]),
            "top": StatCard("🏆", "Most-used app", t["accent"]),
            "opens": StatCard("📂", "App openings", t["accent2"]),
            "switches": StatCard("🔀", "App switches", t["accent3"]),
            "avg": StatCard("⏱️", "Average session", t["warn"]),
            "longest": StatCard("🤿", "Longest session", t["good"]),
            "focus": StatCard("🎯", "Focus time", t["accent"]),
        }
        self.lay.addLayout(grid(list(self.cards.values()), 5))

        charts = QGridLayout()
        charts.setSpacing(14)
        c1 = Card("Top apps today", "Foreground time only — background apps don't count")
        self.bars = HBarChart()
        c1.add(self.bars)
        c2 = Card("Time split")
        self.donut = DonutChart()
        c2.add(self.donut)
        charts.addWidget(c1, 0, 0)
        charts.addWidget(c2, 0, 1)
        charts.setColumnStretch(0, 3)
        charts.setColumnStretch(1, 2)
        self.lay.addLayout(charts)
        c3 = Card("Hourly activity timeline")
        self.hourly = StackedColumns()
        c3.add(self.hourly)
        self.lay.addWidget(c3)
        self.ins_card = Card("Smart insights ✨")
        self.ins_box = QVBoxLayout()
        self.ins_card.add(self.ins_box)
        self.lay.addWidget(self.ins_card)

    def compute(self):
        a = self.ctx.analytics
        p = Period.day(date.today())
        s = a.summary(p)
        f = a.focus_stats(p)
        return {"s": s, "f": f, "score": a.productivity_score(p), "apps": a.app_usage(p, limit=8),
                "hourly": a.hourly(p), "insights": a.insights(date.today()),
                "streak": self.ctx.gamification.streak(), "level": self.ctx.gamification.level(),
                "person": self.ctx.person()}

    def apply(self, d):
        t = theme.current()
        s, f = d["s"], d["f"]
        name = display_name(d["person"], self.ctx.settings.get("profile"))
        self.hello.setText(f"{greeting()}, {name.split()[0] if name else 'there'} 👋")
        self.screen.setText(fmt_duration(s["active"], True))
        e, lab, cap = vibe_for(s, f)
        self.vibe.setText(f"{e} Today's vibe: {lab}")
        self.vibe.setToolTip(cap)
        self.ring_ratio.set(s["productivity_ratio"] / 100, f"{s['productivity_ratio']:.0f}%", "of app time",
                            ("#FFFFFF", "#FFFFFF"), on_gradient=True)
        sc = d["score"]
        self.ring_score.set(sc["score"] / 100, f"{sc['score']:.0f}", f"grade {sc['grade']}", ("#FFFFFF", "#FFFFFF"),
                            on_gradient=True)
        self.ring_score.setToolTip("\n".join(sc["explanation"]))
        st, lv = d["streak"], d["level"]
        self.streak.setText(f"🔥 {st['current']}")
        self.streak_sub.setText(f"day streak · best {st['best']}")
        self.level.setText(f"Lv {lv['level']} · {lv['title']}")
        self.level_sub.setText(f"{lv['xp']:.0f} XP")
        prev = self.ctx.analytics.summary(Period.day(date.today()).previous())

        def badge(k):
            if not prev[k]:
                return ""
            ch = (s[k] - prev[k]) / prev[k] * 100
            return f"{'▲' if ch >= 0 else '▼'} {abs(ch):.0f}% vs yday"

        for k in ("productive", "neutral", "entertainment", "idle"):
            self.cards[k].set(fmt_duration(s[k], True), badge(k))
        top = s["top_app"]
        self.cards["top"].set(top["app_name"] if top else "—", fmt_duration(top["secs"], True) if top else "")
        self.cards["top"].value.setStyleSheet("font-size: 17px; font-weight: 800;")
        self.cards["opens"].set(str(s["sessions"]), f"{s['launches']} launches")
        self.cards["switches"].set(str(s["switches"]), f"{s['apps']} apps")
        self.cards["avg"].set(fmt_duration(s["avg_session"], True))
        lg = s["longest"]
        self.cards["longest"].set(fmt_duration(lg["duration"], True) if lg else "—", lg["app_name"][:18] if lg else "")
        self.cards["focus"].set(fmt_duration(f["seconds"], True), f"{f['completed']} done")
        self.bars.set_data([(r["app_name"], r["total"], None, f"{r['sessions']} sessions · {r['category']}")
                            for r in d["apps"]])
        self.donut.set_data([("Productive", s["productive"], t["productive"]), ("Neutral", s["neutral"], t["neutral"]),
                             ("Entertainment", s["entertainment"], t["entertainment"]), ("Idle", s["idle"], t["idle"])],
                            fmt_duration(s["active"] + s["idle"], True), "tracked")
        hrs = d["hourly"]
        self.hourly.set_data([f"{h['hour']:02d}" for h in hrs],
                             [("Productive", t["productive"], [h["productive"] for h in hrs]),
                              ("Neutral", t["neutral"], [h["neutral"] for h in hrs]),
                              ("Entertainment", t["entertainment"], [h["entertainment"] for h in hrs]),
                              ("Idle", t["idle"], [h["idle"] for h in hrs])], highlight=datetime.now().hour)
        while self.ins_box.count():
            w = self.ins_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        colors = {"good": t["good"], "warn": t["warn"], "info": t["muted"]}
        for emoji, text, lvl in d["insights"]:
            lab = QLabel(f"{emoji}  {text}")
            lab.setWordWrap(True)
            c = QColor(colors[lvl])
            lab.setStyleSheet(f"padding: 9px 14px; border-radius: 12px; background: {t['card2']};"
                              f"border: 1px solid rgba({c.red()},{c.green()},{c.blue()},110);")
            self.ins_box.addWidget(lab)

    def live_tick(self, snap):
        t = theme.current()
        state = snap["state"]
        if state == "active" and snap["app"]:
            self.now_label.setText("NOW VIBING IN")
            self.now_app.setText(snap["app"])
            extra = f"🎧 on a call ({snap['in_call']}) · " if snap.get("in_call") else ""
            self.now_title.setText(extra + (snap.get("site") or snap.get("title") or "")[:90])
            self.now_chip.setText(snap["category"] or "")
            self.now_chip.setStyleSheet(f"border-color: {theme.kind_color(snap['kind'])}; color: {theme.kind_color(snap['kind'])};")
            secs = int(snap["elapsed"])
            self.now_time.setText(f"{secs // 3600:d}:{secs % 3600 // 60:02d}:{secs % 60:02d}" if secs >= 3600
                                  else f"{secs // 60:02d}:{secs % 60:02d}")
            self.dot.set_color(theme.kind_color(snap["kind"]))
        else:
            label_map = {"idle": ("AFK", "Idle 😴", t["idle"]), "locked": ("LOCKED", "Screen locked 🔒", t["idle"]),
                         "paused": ("PAUSED", "Monitoring paused ⏸", t["warn"]),
                         "excluded": ("PRIVATE", "Excluded app — not tracked 🙈", t["muted"]),
                         "stopped": ("OFF", "Tracker stopped", t["bad"])}
            top, text, col = label_map.get(state, ("READY", "Desktop", t["muted"]))
            if not snap.get("provider"):
                top, text = "UNAVAILABLE", "Foreground tracking needs Windows"
            self.now_label.setText(top)
            self.now_app.setText(text)
            self.now_title.setText(f"for {fmt_duration(snap.get('idle_for', 0), True)}" if snap.get("idle_kind") else "")
            self.now_chip.setText("")
            self.now_time.setText("--:--")
            self.dot.set_color(col, animate=state in ("idle",))

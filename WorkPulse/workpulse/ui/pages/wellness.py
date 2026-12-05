"""Private wellbeing check-ins, short guided breaks and personal goals."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPushButton, QSpinBox,
                               QVBoxLayout, QProgressBar)

from ..widgets import Card, hbox, label
from .base import BasePage


ROUTINES = {
    "Neck reset": ["Sit tall; gently tilt your ear toward each shoulder.", "Turn your head slowly left and right.", "Relax your jaw and shoulders."] ,
    "Shoulder reset": ["Roll shoulders backward five times.", "Reach both arms overhead; breathe comfortably.", "Let arms rest and unclench your hands."],
    "Wrist reset": ["伸 your arms; gently circle both wrists.", "Open and close your hands slowly.", "Shake out your hands and rest them."],
    "Back reset": ["Stand if comfortable and lengthen your spine.", "Gently stretch your sides, without forcing.", "Take a few easy steps or sit comfortably."],
    "Eye break": ["Look at a distant object for 20 seconds.", "Blink gently and relax your eyes.", "Return when you feel ready."],
    "Breathing pause": ["Breathe in gently for 4 counts.", "Breathe out slowly for 6 counts.", "Repeat at a comfortable pace; stop if uncomfortable."],
    "Mindful pause": ["Notice three things you can see.", "Notice your feet on the floor and one sound.", "Take a comfortable breath and continue."],
}


class WellnessPage(BasePage):
    title = "Wellbeing"
    subtitle = "Small movement and mindful breaks, shaped around your day"
    emoji = "🌿"

    def build(self):
        self.ctx.db.execute("CREATE TABLE IF NOT EXISTS wellness_log (id INTEGER PRIMARY KEY, day TEXT NOT NULL, kind TEXT NOT NULL, amount INTEGER NOT NULL DEFAULT 1, note TEXT NOT NULL DEFAULT '', ts REAL NOT NULL)")
        intro = Card("A gentle nudge", "General wellbeing ideas, not medical advice")
        intro.add(label("Long stretches at a screen can make it easy to forget your eyes, posture, movement and rest. Take a comfortable break when you need one. Stop any movement that feels uncomfortable.", "muted", wrap=True))
        self.lay.addWidget(intro)

        routine = Card("Guided 1–3 minute break", "A suggestion based on a long sitting stretch")
        self.choice = QComboBox(); self.choice.addItems(ROUTINES)
        self.duration = QComboBox(); self.duration.addItems(["1 minute", "2 minutes", "3 minutes"])
        self.instructions = label("Choose a routine and start when ready.", wrap=True)
        self.clock = label("01:00", style="font-size: 32px; font-weight: 900;")
        self.start = QPushButton("Start break"); self.start.setObjectName("primary"); self.start.clicked.connect(self._start)
        routine.add(hbox(self.choice, self.duration, self.start, None)); routine.add(self.instructions); routine.add(self.clock)
        self.lay.addWidget(routine)
        self.timer = QTimer(self); self.timer.setInterval(1000); self.timer.timeout.connect(self._tick); self.remaining = 0

        check = Card("Today’s check-in", "Your entries stay in this Windows user profile")
        self.mood = QComboBox(); self.mood.addItems(["Choose mood…", "Low", "Okay", "Good", "Great"])
        mood_btn = QPushButton("Save mood"); mood_btn.clicked.connect(lambda: self._log("mood", 1, self.mood.currentText()))
        self.steps = QSpinBox(); self.steps.setRange(0, 100000); self.steps.setSingleStep(500); self.steps.setSuffix(" steps")
        step_btn = QPushButton("Save steps"); step_btn.clicked.connect(lambda: self._log("steps", self.steps.value()))
        check.add(hbox(label("Mood"), self.mood, mood_btn, label("Steps"), self.steps, step_btn, None))
        self.counts = label("", "muted", wrap=True); check.add(self.counts)
        row = QHBoxLayout()
        for kind, text in (("water", "💧 Water"), ("break", "☕ Break"), ("stretch", "🧘 Stretch")):
            b = QPushButton(text); b.clicked.connect(lambda _=False, k=kind: self._log(k)); row.addWidget(b)
        row.addStretch(); check.add(row)
        self.score = QProgressBar(); self.score.setRange(0, 100); check.add(self.score)
        self.lay.addWidget(check)
        mental = Card("Mental wellbeing", "Short breathing and mindfulness options are available in the guided break menu.")
        mental.add(label("Mood check-ins can help you notice patterns over time. Screen time does not explain mood on its own; use this as a private reflection aid.", "muted", wrap=True))
        self.lay.addWidget(mental)

    def _start(self):
        self.remaining = int(self.duration.currentIndex() + 1) * 60
        self._show_step(); self.timer.start(); self.start.setEnabled(False); self.start.setText("Pause and return any time")

    def _tick(self):
        self.remaining -= 1
        self.clock.setText(f"{self.remaining // 60:02}:{self.remaining % 60:02}")
        self._show_step()
        if self.remaining <= 0:
            self.timer.stop(); self.start.setEnabled(True); self.start.setText("Start break")
            self._log("stretch"); self.window.toast("Break complete", "Take what felt useful and continue at your pace.")

    def _show_step(self):
        items = ROUTINES[self.choice.currentText()]
        elapsed = max(0, (self.duration.currentIndex() + 1) * 60 - self.remaining)
        self.instructions.setText(items[min(len(items)-1, elapsed // max(1, (self.duration.currentIndex()+1)*20))])

    def _log(self, kind, amount=1, note=""):
        if kind == "mood" and note == "Choose mood…":
            return self.window.toast("Choose a mood", "Select an option first.")
        self.ctx.db.execute("INSERT INTO wellness_log(day,kind,amount,note,ts) VALUES(?,?,?,?,strftime('%s','now'))", (date.today().isoformat(), kind, int(amount), note))
        self.refresh()

    def compute(self):
        rows = self.ctx.db.query("SELECT kind, SUM(amount) amount FROM wellness_log WHERE day=? GROUP BY kind", (date.today().isoformat(),))
        return {r["kind"]: r["amount"] for r in rows}

    def apply(self, data):
        self.counts.setText("   ·   ".join(f"{k.title()}: {v}" for k, v in sorted(data.items())) or "Log water, breaks, stretches, steps or a mood check-in.")
        self.score.setValue(min(100, data.get("water", 0)*10 + data.get("break", 0)*20 + data.get("stretch", 0)*20 + (20 if data.get("steps", 0) else 0) + (10 if data.get("mood", 0) else 0)))

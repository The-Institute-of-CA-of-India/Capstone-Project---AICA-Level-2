"""Base class for pages + the period selector bar."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import QButtonGroup, QDateEdit, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ...analytics import Period
from ..widgets import run_async, scroll_page


class BasePage(QWidget):
    title = "Page"
    subtitle = ""
    emoji = "•"
    live = False   # receives live_tick every second when visible

    def __init__(self, ctx, window):
        super().__init__()
        self.ctx = ctx
        self.window = window
        self.setObjectName("page")
        self._busy = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.body = QWidget()
        self.body.setObjectName("page")
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(28, 8, 28, 28)
        self.lay.setSpacing(16)
        outer.addWidget(scroll_page(self.body))
        self.build()

    def build(self):  # override
        pass

    def compute(self):  # override: runs on a worker thread, returns data
        return None

    def apply(self, data):  # override: runs on UI thread
        pass

    def refresh(self):
        if self._busy:
            return
        self._busy = True

        def done(data):
            self._busy = False
            try:
                self.apply(data)
            except Exception:
                import logging
                logging.getLogger("workpulse.ui").exception("apply failed on %s", self.title)

        def fail(msg):
            self._busy = False
            self.window.toast("Something went wrong", msg, error=True)

        run_async(self.compute, done, fail)

    def live_tick(self, snap: dict):
        pass

    def background(self, fn: Callable, on_done: Callable, busy_text: str = ""):
        if busy_text:
            self.window.status(busy_text)
        run_async(fn, on_done, lambda m: self.window.toast("Operation failed", m, error=True))


class PeriodBar(QWidget):
    changed = Signal(object)

    OPTIONS = [("Today", "today"), ("Yesterday", "yesterday"), ("7 days", "7"), ("30 days", "30"),
               ("This month", "month")]

    def __init__(self, default: str = "today", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.group = QButtonGroup(self)
        for text, key in self.OPTIONS:
            b = QPushButton(text)
            b.setObjectName("pill")
            b.setCheckable(True)
            b.setProperty("key", key)
            if key == default:
                b.setChecked(True)
            self.group.addButton(b)
            lay.addWidget(b)
        self.group.buttonClicked.connect(lambda _b: self._emit())
        lay.addWidget(QLabel("  or day:"))
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd MMM yyyy")
        self.date.dateChanged.connect(self._custom)
        lay.addWidget(self.date)
        lay.addStretch()
        self._custom_day: date | None = None

    def _custom(self, qd: QDate):
        self._custom_day = qd.toPython()
        for b in self.group.buttons():
            b.setChecked(False)
        self.group.setExclusive(False)
        for b in self.group.buttons():
            b.setChecked(False)
        self.group.setExclusive(True)
        self.changed.emit(self.period())

    def _emit(self):
        self._custom_day = None
        self.changed.emit(self.period())

    def period(self) -> Period:
        if self._custom_day:
            return Period.day(self._custom_day)
        btn = self.group.checkedButton()
        key = btn.property("key") if btn else "today"
        today = date.today()
        if key == "yesterday":
            return Period.day(today - timedelta(days=1))
        if key in ("7", "30"):
            return Period.last_n(int(key))
        if key == "month":
            return Period(today.replace(day=1), today, today.strftime("%B %Y"))
        return Period.day(today)

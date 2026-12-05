"""Test doubles: a scriptable foreground provider and a controllable clock."""
from __future__ import annotations

from workpulse.win_api import BaseProvider, ForegroundInfo


class FakeClock:
    def __init__(self, start: float):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeProvider(BaseProvider):
    available = True

    def __init__(self):
        self.window: ForegroundInfo | None = None
        self.idle = 0.0
        self.locked = False

    def focus(self, exe: str, title: str = "", pid: int = 100) -> None:
        self.window = ForegroundInfo(hwnd=1, pid=pid, exe=exe, exe_path="", title=title)
        self.idle = 0.0

    def foreground(self):
        return self.window

    def idle_seconds(self) -> float:
        return self.idle

    def is_locked(self) -> bool:
        return self.locked


def run(tracker, clock, seconds: int, step: float = 1.0, provider: FakeProvider | None = None,
        idle_growing: bool = False):
    """Advance the clock tick by tick."""
    t = 0.0
    while t < seconds:
        clock.advance(step)
        if provider is not None and idle_growing:
            provider.idle += step
        tracker.tick()
        t += step

"""Process-wide objects shared by every browser tab of the Streamlit app.

The download engine runs in its own thread. When it needs the user (CAPTCHA, a manual step
such as DSC PIN entry in the PDF utility) it calls WebInteraction, which parks the request here
and blocks until the browser page answers it.
"""
from __future__ import annotations

import collections
import itertools
import logging
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from .. import engine as eng
from ..database import Database
from ..log_setup import log, setup_logging
from ..security import Vault
from ..settings import Settings


@dataclass
class Prompt:
    id: int
    kind: str                      # "captcha" | "manual"
    title: str
    message: str
    image: Optional[bytes] = None
    buttons: tuple = ("Done", "Skip")
    created: float = field(default_factory=time.time)
    result: Any = None
    done: threading.Event = field(default_factory=threading.Event)


class WebInteraction:
    """Engine thread -> browser page. One open prompt at a time (the engine is sequential)."""

    def __init__(self, timeout_min_getter):
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self.current: Optional[Prompt] = None
        self.notices: "collections.deque[tuple[float, str]]" = collections.deque(maxlen=20)
        self.timeout_min = timeout_min_getter

    def _ask(self, p: Prompt) -> Any:
        with self._lock:
            self.current = p
        try:
            p.done.wait(timeout=max(60.0, float(self.timeout_min()) * 60))
            return p.result
        finally:
            with self._lock:
                if self.current is p:
                    self.current = None

    # -- Interaction protocol (called from the engine thread) ------------------------------
    def ask_captcha(self, image_png: bytes, context: str) -> Optional[str]:
        return self._ask(Prompt(next(self._ids), "captcha", "Enter CAPTCHA", context, image=image_png))

    def ask_manual(self, title: str, message: str, buttons=("Done", "Skip")) -> str:
        return self._ask(Prompt(next(self._ids), "manual", title, message, buttons=tuple(buttons))) or "Skip"

    def notify(self, message: str) -> None:
        self.notices.append((time.time(), message))

    # -- browser side ---------------------------------------------------------------------------
    def pending(self) -> Optional[Prompt]:
        p = self.current
        return p if p is not None and not p.done.is_set() else None

    def answer(self, prompt_id: int, value: Any) -> None:
        p = self.current
        if p is not None and p.id == prompt_id and not p.done.is_set():
            p.result = value
            p.done.set()


class _BufferHandler(logging.Handler):
    def __init__(self, buf):
        super().__init__(logging.INFO)
        self.buf = buf
        self.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%H:%M:%S"))

    def emit(self, record):
        try:
            self.buf.append(self.format(record))
        except Exception:
            pass


class Runtime:
    def __init__(self):
        setup_logging()
        self.settings = Settings()
        self.db = Database()
        self.vault = Vault()
        self.ui = WebInteraction(lambda: self.settings.get("manual_wait_timeout_min") or 15)
        self.engine = eng.Engine(self.db, self.vault, self.settings, self.ui)
        self.log_lines: "collections.deque[str]" = collections.deque(maxlen=1500)
        h = _BufferHandler(self.log_lines)
        lg = logging.getLogger("traces")
        for old in [x for x in lg.handlers if isinstance(x, _BufferHandler)]:
            lg.removeHandler(old)
        lg.addHandler(h)
        for f in getattr(lg, "filters", []):
            h.addFilter(f)
        for x in lg.handlers:            # reuse the password-redaction filter of the file handler
            for f in x.filters:
                if f not in h.filters:
                    h.addFilter(f)
        self.progress = eng.Progress()
        self._plock = threading.Lock()
        log.info("Application started (browser interface, %s mode)", self.settings.get("portal_mode"))

    def poll(self) -> eng.Progress:
        """Drain the engine's progress events; returns the latest snapshot."""
        with self._plock:
            while True:
                try:
                    self.progress = self.engine.events.get_nowait()
                except queue.Empty:
                    break
            if not self.engine.running and self.progress.running:
                self.progress.running = False
            return self.progress

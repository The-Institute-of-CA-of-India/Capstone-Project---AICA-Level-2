"""Global hotkey (Ctrl+Alt+P) to pause / resume monitoring from any app (Windows)."""
from __future__ import annotations

import ctypes
import queue
import sys
import threading

from .logger import get_logger

log = get_logger("hotkey")

MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012


class GlobalHotkey:
    def __init__(self, events: "queue.Queue[dict]", key: str = "P"):
        self.events = events
        self.key = key.upper()
        self._thread: threading.Thread | None = None
        self._tid = 0
        self.registered = False
        self.error = ""

    def start(self) -> None:
        if sys.platform != "win32" or (self._thread and self._thread.is_alive()):
            return
        self._thread = threading.Thread(target=self._loop, name="WorkPulseHotkey", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._tid = kernel32.GetCurrentThreadId()
        if not user32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord(self.key)):
            self.error = f"Ctrl+Alt+{self.key} is already used by another program."
            log.warning(self.error)
            return
        self.registered = True
        log.info("Global hotkey Ctrl+Alt+%s registered", self.key)
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    self.events.put({"type": "hotkey_pause"})
        finally:
            user32.UnregisterHotKey(None, 1)
            self.registered = False

    def stop(self) -> None:
        if sys.platform == "win32" and self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)

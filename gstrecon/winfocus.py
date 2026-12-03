"""Window switching on Windows: minimise the tool while the GST Portal window is used, then bring it back.

Windows does not let a background program simply put its window in front ("focus stealing
protection"), which is why the portal window only blinked in the taskbar. Here the standard
techniques are used: maximise with ShowWindow, briefly make the window top-most, and attach
to the foreground thread's input queue before SetForegroundWindow. Minimising the tool also
hands the foreground to the portal window, which sits right behind it.
On other operating systems every function does nothing and returns False.
"""
from __future__ import annotations

import sys
import time

IS_WINDOWS = sys.platform == "win32"
TOOL_TITLE = "GSTR-9 8A Reconciliation"          # browser window title while the tool's tab is shown

SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE = 3, 6, 9
HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
SWP_NOSIZE, SWP_NOMOVE, SWP_SHOWWINDOW = 0x0001, 0x0002, 0x0040


def _user32():
    import ctypes
    return ctypes.windll.user32


def find_windows(title_part: str, exclude: str | None = None) -> list[int]:
    """Top-level windows whose title contains title_part (case-insensitive)."""
    if not IS_WINDOWS:
        return []
    import ctypes
    from ctypes import wintypes
    u = _user32()
    found: list[int] = []
    want, skip = title_part.lower(), (exclude or "").lower()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lparam):
        n = u.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, buf, n + 1)
            t = buf.value.lower()
            if want in t and not (skip and skip in t):
                found.append(hwnd)
        return True
    u.EnumWindows(cb, 0)
    return found


def bring_to_front(hwnd: int, maximize: bool = True) -> bool:
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        import ctypes
        u = _user32()
        k = ctypes.windll.kernel32
        u.ShowWindow(hwnd, SW_MAXIMIZE if maximize else SW_RESTORE)
        flags = SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
        u.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags)       # on top, even without focus
        u.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, flags)
        fg = u.GetForegroundWindow()
        me = k.GetCurrentThreadId()
        fg_thread = u.GetWindowThreadProcessId(fg, None) if fg else 0
        attached = bool(fg_thread and fg_thread != me and u.AttachThreadInput(fg_thread, me, True))
        try:
            u.BringWindowToTop(hwnd)
            u.SetForegroundWindow(hwnd)
            u.SetFocus(hwnd)
        finally:
            if attached:
                u.AttachThreadInput(fg_thread, me, False)
        return True
    except Exception:
        return False


def minimize(hwnd: int) -> bool:
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        _user32().ShowWindow(hwnd, SW_MINIMIZE)
        return True
    except Exception:
        return False


def find_by_title_marker(marker: str, timeout_s: float = 6.0) -> int | None:
    """Wait for a window whose title contains the marker (used to identify the portal window)."""
    if not IS_WINDOWS:
        return None
    end = time.time() + timeout_s
    while time.time() < end:
        hits = find_windows(marker)
        if hits:
            return hits[0]
        time.sleep(0.2)
    return None


def minimize_tool(exclude_hwnd: int | None = None) -> int:
    """Minimise the browser window(s) showing this tool. Returns how many were minimised."""
    n = 0
    for h in find_windows(TOOL_TITLE):
        if h != exclude_hwnd and minimize(h):
            n += 1
    return n


def restore_tool() -> bool:
    """Bring the tool's browser window back: maximised and in front."""
    wins = find_windows(TOOL_TITLE)
    return bring_to_front(wins[0], maximize=True) if wins else False

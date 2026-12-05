"""Windows foreground-window, idle-time and lock detection (ctypes, no hooks).

Only metadata is read: foreground window handle, owning process, window title,
time since last input and whether the session is locked. Nothing here reads
keystrokes, clipboard, screen pixels or document contents.
"""
from __future__ import annotations

import ctypes
import os
import sys
import threading
from dataclasses import dataclass
from typing import Optional

import psutil

from .logger import get_logger

log = get_logger("winapi")
IS_WINDOWS = sys.platform == "win32"


@dataclass
class ForegroundInfo:
    hwnd: int
    pid: int
    exe: str          # lower-case executable name, e.g. "excel.exe"
    exe_path: str
    title: str


class BaseProvider:
    """Interface used by the tracker (also implemented by test fakes)."""

    available = False

    def foreground(self) -> Optional[ForegroundInfo]:
        return None

    def idle_seconds(self) -> float:
        return 0.0

    def is_locked(self) -> bool:
        return False

    def display_name(self, exe: str, exe_path: str) -> str:
        return friendly_from_exe(exe)

    def mic_in_use(self) -> Optional[str]:
        """Name of an app currently using the microphone (a call/meeting), else None."""
        return None


def friendly_from_exe(exe: str) -> str:
    stem = os.path.splitext(exe)[0]
    return stem.replace("_", " ").replace("-", " ").strip().title() or exe


if IS_WINDOWS:
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    version = ctypes.WinDLL("version", use_last_error=True)

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.SwitchDesktop.argtypes = [wintypes.HANDLE]
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    kernel32.GetTickCount.restype = wintypes.DWORD
    EnumChildProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumChildWindows.argtypes = [wintypes.HWND, EnumChildProc, wintypes.LPARAM]

    version.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    version.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    version.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR,
                                       ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT)]

    DESKTOP_SWITCHDESKTOP = 0x0100


class WindowsProvider(BaseProvider):
    available = True

    def __init__(self):
        self._proc_cache: dict[int, tuple[float, str, str]] = {}
        self._desc_cache: dict[str, str] = {}
        self._lock = threading.Lock()

    # helpers
    def _window_pid(self, hwnd) -> int:
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)

    def _title(self, hwnd) -> str:
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value

    def _process(self, pid: int) -> tuple[str, str]:
        with self._lock:
            try:
                proc = psutil.Process(pid)
                created = proc.create_time()
                cached = self._proc_cache.get(pid)
                if cached and cached[0] == created:
                    return cached[1], cached[2]
                name = proc.name().lower()
                try:
                    path = proc.exe()
                except (psutil.AccessDenied, psutil.ZombieProcess):
                    path = ""
                self._proc_cache[pid] = (created, name, path)
                if len(self._proc_cache) > 512:
                    self._proc_cache.clear()
                return name, path
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                return "", ""

    def _uwp_child_pid(self, hwnd, host_pid: int) -> int:
        """UWP apps are hosted by ApplicationFrameHost.exe; find the real app process."""
        found = []

        def _cb(child, _lparam):
            pid = self._window_pid(child)
            if pid and pid != host_pid:
                found.append(pid)
                return False
            return True

        user32.EnumChildWindows(hwnd, EnumChildProc(_cb), 0)
        return found[0] if found else host_pid

    # public API
    def foreground(self) -> Optional[ForegroundInfo]:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = self._window_pid(hwnd)
        if not pid:
            return None
        exe, path = self._process(pid)
        if exe == "applicationframehost.exe":
            real = self._uwp_child_pid(hwnd, pid)
            if real != pid:
                pid = real
                exe, path = self._process(pid)
        if not exe:
            return None
        return ForegroundInfo(int(hwnd), pid, exe, path, self._title(hwnd))

    def idle_seconds(self) -> float:
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        elapsed_ms = (kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF
        return elapsed_ms / 1000.0

    def is_locked(self) -> bool:
        hdesk = user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
        if not hdesk:
            return True
        try:
            return not user32.SwitchDesktop(hdesk)
        finally:
            user32.CloseDesktop(hdesk)

    def mic_in_use(self) -> Optional[str]:
        """Windows records microphone use per app in the privacy consent store:
        LastUsedTimeStop == 0 while an app is actively using the mic (e.g. a Teams/Zoom call)."""
        import winreg
        base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"

        def scan(path: str) -> Optional[str]:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                    i = 0
                    while True:
                        try:
                            sub = winreg.EnumKey(key, i)
                        except OSError:
                            return None
                        i += 1
                        if sub == "NonPackaged":
                            continue
                        try:
                            with winreg.OpenKey(key, sub) as k:
                                start = winreg.QueryValueEx(k, "LastUsedTimeStart")[0]
                                stop = winreg.QueryValueEx(k, "LastUsedTimeStop")[0]
                            if start and stop == 0:
                                return sub.split("#")[-1].replace(".exe", "")
                        except OSError:
                            continue
            except OSError:
                return None

        try:
            return scan(base + r"\NonPackaged") or scan(base)
        except Exception:
            return None

    def display_name(self, exe: str, exe_path: str) -> str:
        if exe in self._desc_cache:  # noqa: SIM401
            return self._desc_cache[exe]
        name = self._file_description(exe_path) or friendly_from_exe(exe)
        self._desc_cache[exe] = name
        return name

    @staticmethod
    def _file_description(path: str) -> str:
        if not path or not os.path.exists(path):
            return ""
        try:
            size = version.GetFileVersionInfoSizeW(path, None)
            if not size:
                return ""
            buf = ctypes.create_string_buffer(size)
            if not version.GetFileVersionInfoW(path, 0, size, buf):
                return ""
            ptr, length = ctypes.c_void_p(), wintypes.UINT()
            if not version.VerQueryValueW(buf, r"\VarFileInfo\Translation", ctypes.byref(ptr), ctypes.byref(length)):
                return ""
            if length.value < 4:
                return ""
            lang, codepage = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint16 * 2)).contents
            key = rf"\StringFileInfo\{lang:04x}{codepage:04x}\FileDescription"
            if version.VerQueryValueW(buf, key, ctypes.byref(ptr), ctypes.byref(length)) and length.value and ptr.value:
                return ctypes.wstring_at(ptr.value, max(0, length.value - 1)).strip("\x00 ")
        except Exception as exc:  # never let a bad version resource break tracking
            log.debug("version info failed for %s: %s", path, exc)
        return ""


def get_provider() -> BaseProvider:
    if IS_WINDOWS:
        try:
            return WindowsProvider()
        except Exception as exc:  # pragma: no cover - only on broken systems
            log.error("Windows provider unavailable: %s", exc)
    log.warning("Foreground tracking is only available on Windows; running without a provider.")
    return BaseProvider()

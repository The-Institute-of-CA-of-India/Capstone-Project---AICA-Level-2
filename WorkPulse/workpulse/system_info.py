"""Local person & device details read from the operating system.

Shown on the "Me" page and (optionally) in report headers. Nothing here is sent
anywhere; no network requests are made.
"""
from __future__ import annotations

import ctypes
import getpass
import locale
import os
import platform
import socket
import sys
import time
from datetime import datetime

import psutil

from .config import APP_VERSION, IS_WINDOWS
from .logger import get_logger

log = get_logger("sysinfo")


def _reg(root_name: str, path: str, name: str):
    if not IS_WINDOWS:
        return None
    try:
        import winreg
        root = getattr(winreg, root_name)
        with winreg.OpenKey(root, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _full_name() -> str:
    if IS_WINDOWS:
        try:
            size = ctypes.c_ulong(0)
            secur32 = ctypes.WinDLL("secur32")
            NameDisplay = 3
            secur32.GetUserNameExW(NameDisplay, None, ctypes.byref(size))
            if size.value:
                buf = ctypes.create_unicode_buffer(size.value)
                if secur32.GetUserNameExW(NameDisplay, buf, ctypes.byref(size)):
                    return buf.value
        except OSError:
            pass
        try:
            import win32net  # type: ignore
            info = win32net.NetUserGetInfo(None, getpass.getuser(), 2)
            if info.get("full_name"):
                return info["full_name"]
        except Exception:
            pass
    else:
        try:
            import pwd
            gecos = pwd.getpwnam(getpass.getuser()).pw_gecos.split(",")[0]
            if gecos:
                return gecos
        except Exception:
            pass
    return ""


def _is_admin() -> bool:
    try:
        if IS_WINDOWS:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        return os.geteuid() == 0
    except Exception:
        return False


def _os_details() -> dict:
    if IS_WINDOWS:
        key = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
        product = _reg("HKEY_LOCAL_MACHINE", key, "ProductName") or "Windows"
        build = str(_reg("HKEY_LOCAL_MACHINE", key, "CurrentBuild") or platform.version())
        display = _reg("HKEY_LOCAL_MACHINE", key, "DisplayVersion") or _reg("HKEY_LOCAL_MACHINE", key, "ReleaseId") or ""
        try:
            if int(build) >= 22000:  # Windows 11 still reports "Windows 10" in ProductName
                product = product.replace("Windows 10", "Windows 11")
        except ValueError:
            pass
        return {"os": product, "os_version": display, "os_build": build}
    return {"os": f"{platform.system()} {platform.release()}", "os_version": platform.version()[:40],
            "os_build": platform.release()}


def _cpu_name() -> str:
    if IS_WINDOWS:
        name = _reg("HKEY_LOCAL_MACHINE", r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
        if name:
            return " ".join(str(name).split())
    if sys.platform.startswith("linux"):
        try:
            for line in open("/proc/cpuinfo", encoding="utf-8"):
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or platform.machine()


def _gb(n: float) -> str:
    return f"{n / (1024 ** 3):.1f} GB"


def _uptime(seconds: float) -> str:
    d, rem = divmod(int(seconds), 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    return f"{d}d {h}h {m}m" if d else f"{h}h {m}m"


def person_details() -> dict:
    """Collect user + device details. Every field degrades gracefully."""
    info: dict = {}
    try:
        info["username"] = getpass.getuser()
    except Exception:
        info["username"] = os.environ.get("USERNAME", "user")
    info["full_name"] = _full_name()
    info["computer"] = platform.node() or os.environ.get("COMPUTERNAME", "")
    info["domain"] = os.environ.get("USERDOMAIN", "") if IS_WINDOWS else ""
    info["is_admin"] = _is_admin()
    info["home"] = str(os.path.expanduser("~"))
    info.update(_os_details())
    info["architecture"] = platform.machine()
    info["cpu"] = _cpu_name()
    info["cores"] = f"{psutil.cpu_count(logical=False) or '?'} cores / {psutil.cpu_count() or '?'} threads"
    vm = psutil.virtual_memory()
    info["ram"] = f"{_gb(vm.total)} ({vm.percent:.0f}% in use)"
    try:
        disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\" if IS_WINDOWS else "/")
        info["disk"] = f"{_gb(disk.free)} free of {_gb(disk.total)}"
    except Exception:
        info["disk"] = "—"
    try:
        bat = psutil.sensors_battery()
        info["battery"] = (f"{bat.percent:.0f}% {'⚡ charging' if bat.power_plugged else '🔋 on battery'}"
                           if bat else "Desktop (no battery)")
    except Exception:
        info["battery"] = "—"
    boot = psutil.boot_time()
    info["boot_time"] = datetime.fromtimestamp(boot).strftime("%d %b %Y, %H:%M")
    info["uptime"] = _uptime(time.time() - boot)
    try:
        info["local_ip"] = socket.gethostbyname(socket.gethostname())
    except OSError:
        info["local_ip"] = "—"
    try:
        info["locale"] = locale.getlocale()[0] or ""
    except Exception:
        info["locale"] = ""
    info["timezone"] = time.strftime("%Z") or ""
    info["python"] = platform.python_version()
    info["app_version"] = APP_VERSION
    return info


def display_name(details: dict, profile: dict) -> str:
    return (profile.get("nickname") or details.get("full_name") or details.get("username") or "there").strip()


def initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").replace("_", " ").split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()

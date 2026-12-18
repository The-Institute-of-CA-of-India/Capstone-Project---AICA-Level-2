"""
PC Health Check and Temp Cleaner  -  by CA Rohit Ranade
(Capstone project, ICAI AICA Level-2)

Safe, two-step cleaner for Windows temporary files:
  1. SCAN   : counts files and size in the ticked locations. Nothing is deleted.
  2. DELETE : only after you click "Delete" and confirm.

Safety rules built in:
  * Works ONLY inside the fixed temp locations listed below. Every file path is
    re-checked to be inside its location before deletion.
  * Never follows shortcuts / symbolic links / junctions out of a temp folder.
  * Files in use (locked) or needing admin rights are skipped, not forced.
  * By default only files older than 24 hours are touched, so that programs
    running right now (installers, Office, etc.) are not disturbed.
"""

import ctypes
import os
import stat
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from glob import glob

APP_TITLE = "Temp Files Cleaner"


# --------------------------------------------------------------------------
# Locations
# --------------------------------------------------------------------------
def _env(name, default=""):
    return os.environ.get(name, default)


def user_temp_dirs():
    paths = {os.path.normcase(os.path.abspath(p)) for p in (_env("TEMP"), _env("TMP")) if p}
    return sorted(paths)


def windows_temp_dirs():
    windir = _env("WINDIR", r"C:\Windows")
    return [os.path.join(windir, "Temp")]


def browser_cache_dirs():
    local = _env("LOCALAPPDATA")
    if not local:
        return []
    patterns = [
        # Google Chrome (all profiles)
        r"Google\Chrome\User Data\*\Cache\Cache_Data",
        r"Google\Chrome\User Data\*\Code Cache",
        r"Google\Chrome\User Data\*\GPUCache",
        # Microsoft Edge (all profiles)
        r"Microsoft\Edge\User Data\*\Cache\Cache_Data",
        r"Microsoft\Edge\User Data\*\Code Cache",
        r"Microsoft\Edge\User Data\*\GPUCache",
        # Mozilla Firefox
        r"Mozilla\Firefox\Profiles\*\cache2",
    ]
    found = []
    for pat in patterns:
        found.extend(p for p in glob(os.path.join(local, pat)) if os.path.isdir(p))
    return sorted(set(found))


# --------------------------------------------------------------------------
# Windows helpers (Recycle Bin, admin check)
# --------------------------------------------------------------------------
class SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong),
                ("i64Size", ctypes.c_longlong),
                ("i64NumItems", ctypes.c_longlong)]


def is_windows():
    return sys.platform.startswith("win")


def is_admin():
    if not is_windows():
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def recycle_bin_info():
    """Returns (item_count, total_bytes) for all drives' Recycle Bins."""
    if not is_windows():
        return 0, 0
    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(SHQUERYRBINFO)
    res = ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
    if res != 0:
        return 0, 0
    return int(info.i64NumItems), int(info.i64Size)


def empty_recycle_bin():
    """Empties Recycle Bin without Windows' own prompt/sound. Returns True on success."""
    if not is_windows():
        return False
    SHERB_NOCONFIRMATION, SHERB_NOPROGRESSUI, SHERB_NOSOUND = 0x1, 0x2, 0x4
    res = ctypes.windll.shell32.SHEmptyRecycleBinW(
        None, None, SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND)
    # 0 = S_OK; 0x8000FFFF (E_UNEXPECTED) is returned when the bin is already empty
    return res == 0 or (res & 0xFFFFFFFF) == 0x8000FFFF


# --------------------------------------------------------------------------
# Scanning and deleting
# --------------------------------------------------------------------------
def is_link_or_junction(path):
    try:
        if os.path.islink(path):
            return True
        if hasattr(os.path, "isjunction") and os.path.isjunction(path):
            return True
        st = os.lstat(path)
        return bool(getattr(st, "st_file_attributes", 0) & 0x400)  # REPARSE_POINT
    except OSError:
        return True  # cannot inspect -> treat as unsafe, skip


def is_own_runtime(path):
    """True for the folder the .exe version unpacks itself into while running."""
    mei = getattr(sys, "_MEIPASS", None)
    if not mei:
        return False
    return os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(mei))


def inside(root, path):
    try:
        root_n = os.path.normcase(os.path.abspath(root))
        path_n = os.path.normcase(os.path.abspath(path))
        return path_n != root_n and os.path.commonpath([root_n, path_n]) == root_n
    except ValueError:
        return False


def scan_folder(root, min_age_seconds):
    """Returns list of (path, size) for deletable candidate files, plus count unreadable."""
    files, unreadable = [], 0
    if not os.path.isdir(root) or is_link_or_junction(root):
        return files, unreadable
    cutoff = time.time() - min_age_seconds

    def onerror(_err):
        nonlocal unreadable
        unreadable += 1

    for dirpath, dirnames, filenames in os.walk(root, topdown=True, onerror=onerror,
                                                followlinks=False):
        # never descend into links/junctions, or into this app's own running files
        dirnames[:] = [d for d in dirnames
                       if not is_link_or_junction(os.path.join(dirpath, d))
                       and not is_own_runtime(os.path.join(dirpath, d))]
        for name in filenames:
            p = os.path.join(dirpath, name)
            try:
                st = os.lstat(p)
                if stat.S_ISLNK(st.st_mode):
                    continue
                if min_age_seconds and st.st_mtime > cutoff:
                    continue
                files.append((p, st.st_size))
            except OSError:
                unreadable += 1
    return files, unreadable


def delete_files(root, files, log):
    deleted = skipped = freed = 0
    for path, size in files:
        if not inside(root, path) or is_link_or_junction(path):
            skipped += 1
            continue
        try:
            try:
                os.chmod(path, stat.S_IWRITE)  # clear read-only flag
            except OSError:
                pass
            os.remove(path)
            deleted += 1
            freed += size
        except OSError:
            skipped += 1  # in use / access denied
    # remove now-empty sub-folders (bottom-up); never the root itself
    for dirpath, dirnames, filenames in os.walk(root, topdown=False, followlinks=False):
        if os.path.normcase(dirpath) == os.path.normcase(root):
            continue
        if not inside(root, dirpath) or is_link_or_junction(dirpath):
            continue
        mei = getattr(sys, "_MEIPASS", None)
        if mei and (is_own_runtime(dirpath) or inside(mei, dirpath)):
            continue
        try:
            os.rmdir(dirpath)  # succeeds only when empty
        except OSError:
            pass
    return deleted, skipped, freed


def human(n):
    n = float(n)
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:,.0f} {unit}" if unit == "bytes" else f"{n:,.2f} {unit}"
        n /= 1024


# --------------------------------------------------------------------------
# PC health check (read-only: it only looks, it never changes or deletes)
# --------------------------------------------------------------------------
import datetime
import json
import shutil
import subprocess
from xml.sax.saxutils import escape as xml_escape

CREATE_NO_WINDOW = 0x08000000
TASK_NAME = "PC Health Check - CA Rohit Ranade"
FROZEN = bool(getattr(sys, "frozen", False))  # True when running as the .exe
if FROZEN:
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    # the .exe may sit on a shared drive, so each user keeps reports in their own profile
    REPORT_DIR = os.path.join(_env("LOCALAPPDATA", APP_DIR), "PC Health and Cleaner", "Health_Reports")
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    REPORT_DIR = os.path.join(APP_DIR, "Health_Reports")


def run_hidden(args, timeout=None):
    """Runs a command with no console window. stdin is closed so it also works from the .exe."""
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                          stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)

OK, WATCH, ACTION, INFO = "OK", "WATCH", "ACTION", "INFO"


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def fixed_drives():
    if not is_windows():
        return ["/"]
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    drives = []
    for i in range(26):
        if mask & (1 << i):
            d = f"{chr(65 + i)}:\\"
            if ctypes.windll.kernel32.GetDriveTypeW(d) == 3:  # DRIVE_FIXED
                drives.append(d)
    return drives


def memory_info():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return int(m.dwMemoryLoad), int(m.ullTotalPhys), int(m.ullAvailPhys)


def cpu_percent(seconds=2.0):
    ft = ctypes.c_ulonglong

    def times():
        idle, kern, user = ft(), ft(), ft()
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
        return idle.value, kern.value, user.value

    i1, k1, u1 = times()
    time.sleep(seconds)
    i2, k2, u2 = times()
    total = (k2 - k1) + (u2 - u1)  # kernel time already includes idle time
    return 0.0 if total <= 0 else max(0.0, min(100.0, 100.0 * (1 - (i2 - i1) / total)))


def uptime_days():
    ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
    return ctypes.windll.kernel32.GetTickCount64() / 1000 / 86400


def restart_pending():
    import winreg
    keys = [r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired"]
    for k in keys:
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, k))
            return True
        except OSError:
            pass
    return False


def startup_programs():
    """Counts programs that start with Windows and are not disabled in Task Manager."""
    import winreg
    run = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
    approved = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
    sources = [
        (winreg.HKEY_CURRENT_USER, run, "Run"),
        (winreg.HKEY_LOCAL_MACHINE, run, "Run"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "Run32"),
    ]

    def disabled(hive, sub, name):
        try:
            with winreg.OpenKey(hive, approved + "\\" + sub) as k:
                data, _ = winreg.QueryValueEx(k, name)
                return bool(data) and data[0] % 2 == 1  # 03 / 07 = disabled
        except OSError:
            return False

    names = []
    for hive, path, sub in sources:
        try:
            with winreg.OpenKey(hive, path) as k:
                i = 0
                while True:
                    try:
                        name = winreg.EnumValue(k, i)[0]
                    except OSError:
                        break
                    i += 1
                    if not disabled(hive, sub, name):
                        names.append(name)
        except OSError:
            pass
    folders = [(os.path.join(_env("APPDATA"), r"Microsoft\Windows\Start Menu\Programs\Startup"),
                winreg.HKEY_CURRENT_USER),
               (os.path.join(_env("PROGRAMDATA"), r"Microsoft\Windows\Start Menu\Programs\StartUp"),
                winreg.HKEY_LOCAL_MACHINE)]
    for folder, hive in folders:
        if os.path.isdir(folder):
            for f in os.listdir(folder):
                if f.lower() != "desktop.ini" and not disabled(hive, "StartupFolder", f):
                    names.append(f)
    return names


# --------------------------------------------------------------------------
# Startup programs review (reads only; changes need approval and are reversible)
# --------------------------------------------------------------------------
import codecs
import re

STARTUP_APPROVED = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
KEEP, CHOICE, REMOVE = "KEEP", "CHOICE", "REMOVE"


def _filetime_to_dt(ft):
    if not ft:
        return None
    try:
        utc = datetime.datetime(1601, 1, 1, tzinfo=datetime.timezone.utc) + \
            datetime.timedelta(microseconds=ft // 10)
        return utc.astimezone().replace(tzinfo=None)
    except (OverflowError, ValueError):
        return None


def userassist_usage():
    """How often and how recently YOU opened each program (from the Start menu, desktop,
    taskbar or a double-click), as Windows records it in UserAssist. Returns
    {lower-case file name: {"count", "focus_ms", "last"}} and whether tracking is on."""
    import winreg
    base = r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist"
    usage, total = {}, 0
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, base)
    except OSError:
        return usage, False
    with root:
        i = 0
        while True:
            try:
                guid = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                k = winreg.OpenKey(root, guid + r"\Count")
            except OSError:
                continue
            with k:
                j = 0
                while True:
                    try:
                        name, data, _ = winreg.EnumValue(k, j)
                    except OSError:
                        break
                    j += 1
                    if not isinstance(data, bytes) or len(data) < 68:
                        continue
                    path = codecs.decode(name, "rot13")
                    base_name = path.replace("/", "\\").rsplit("\\", 1)[-1].lower()
                    if not base_name.endswith((".exe", ".lnk")):
                        continue
                    count = int.from_bytes(data[4:8], "little")
                    focus = int.from_bytes(data[12:16], "little")
                    last = _filetime_to_dt(int.from_bytes(data[60:68], "little"))
                    total += 1
                    u = usage.setdefault(base_name, {"count": 0, "focus_ms": 0, "last": None})
                    u["count"] += count
                    u["focus_ms"] += focus
                    if last and (u["last"] is None or last > u["last"]):
                        u["last"] = last
    return usage, total >= 10


def exe_from_command(cmd):
    cmd = os.path.expandvars((cmd or "").strip())
    if cmd.startswith('"'):
        path = cmd[1:].split('"', 1)[0]
    else:
        m = re.match(r"(.+?\.(?:exe|com|bat|cmd|lnk|vbs))(?=\s|$)", cmd, re.I)
        path = m.group(1) if m else cmd.split(" ")[0]
    if path and not os.path.isabs(path):
        found = shutil.which(path) or shutil.which(path + ".exe")
        path = found or path
    return path


def file_company(path):
    """CompanyName and FileDescription from a program's version information."""
    try:
        ver = ctypes.windll.version
        size = ver.GetFileVersionInfoSizeW(path, None)
        if not size:
            return "", ""
        buf = ctypes.create_string_buffer(size)
        if not ver.GetFileVersionInfoW(path, 0, size, buf):
            return "", ""
        ptr, ln = ctypes.c_void_p(), ctypes.c_uint()
        langs = ["040904b0", "040904e4", "000004b0"]
        if ver.VerQueryValueW(buf, "\\VarFileInfo\\Translation", ctypes.byref(ptr), ctypes.byref(ln)) and ln.value >= 4:
            lang, cp = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_ushort * 2)).contents
            langs.insert(0, f"{lang:04x}{cp:04x}")
        out = []
        for field in ("CompanyName", "FileDescription"):
            val = ""
            for lc in langs:
                if ver.VerQueryValueW(buf, f"\\StringFileInfo\\{lc}\\{field}", ctypes.byref(ptr), ctypes.byref(ln)) and ln.value:
                    val = ctypes.wstring_at(ptr, ln.value).rstrip("\x00").strip()
                    break
            out.append(val)
        return out[0], out[1]
    except Exception:
        return "", ""


def resolve_shortcuts(paths):
    """Targets of .lnk files in the Startup folders (one hidden PowerShell call)."""
    if not paths:
        return {}
    lst = ",".join("'" + p.replace("'", "''") + "'" for p in paths)
    ps = ("$s=New-Object -ComObject WScript.Shell;$r=@{};"
          f"foreach($p in @({lst})){{try{{$r[$p]=$s.CreateShortcut($p).TargetPath}}catch{{}}}};"
          "$r|ConvertTo-Json -Compress")
    try:
        out = run_hidden(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=30).stdout.strip()
        return json.loads(out) if out else {}
    except Exception:
        return {}


def startup_entries():
    """Every program set to start with Windows (the same list as Task Manager > Startup apps,
    except Microsoft Store apps), with whether it is currently on or off."""
    import winreg
    run = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
    sources = [
        (winreg.HKEY_CURRENT_USER, run, winreg.HKEY_CURRENT_USER, "Run", "Your account"),
        (winreg.HKEY_LOCAL_MACHINE, run, winreg.HKEY_LOCAL_MACHINE, "Run", "All users"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run",
         winreg.HKEY_LOCAL_MACHINE, "Run32", "All users"),
    ]
    entries = []
    for hive, path, a_hive, a_sub, scope in sources:
        try:
            with winreg.OpenKey(hive, path) as k:
                i = 0
                while True:
                    try:
                        name, cmd, _ = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    entries.append({"name": name, "command": str(cmd), "exe": exe_from_command(str(cmd)),
                                    "a_hive": a_hive, "a_sub": a_sub, "scope": scope})
        except OSError:
            pass
    folders = [(os.path.join(_env("APPDATA"), r"Microsoft\Windows\Start Menu\Programs\Startup"),
                winreg.HKEY_CURRENT_USER, "Your account"),
               (os.path.join(_env("PROGRAMDATA"), r"Microsoft\Windows\Start Menu\Programs\StartUp"),
                winreg.HKEY_LOCAL_MACHINE, "All users")]
    lnks = []
    for folder, a_hive, scope in folders:
        if os.path.isdir(folder):
            for f in os.listdir(folder):
                if f.lower() == "desktop.ini":
                    continue
                full = os.path.join(folder, f)
                e = {"name": f, "command": full, "exe": full, "a_hive": a_hive,
                     "a_sub": "StartupFolder", "scope": scope}
                entries.append(e)
                if f.lower().endswith(".lnk"):
                    lnks.append(full)
    targets = resolve_shortcuts(lnks)
    for e in entries:
        if e["exe"] in targets and targets[e["exe"]]:
            e["lnk"] = e["exe"]
            e["exe"] = targets[e["exe"]]
        e["enabled"] = startup_state(e)
        e["company"], e["desc"] = file_company(e["exe"]) if os.path.isfile(e["exe"]) else ("", "")
    return entries


def startup_state(e):
    import winreg
    try:
        with winreg.OpenKey(e["a_hive"], STARTUP_APPROVED + "\\" + e["a_sub"]) as k:
            data, _ = winreg.QueryValueEx(k, e["name"])
            return not (bool(data) and data[0] % 2 == 1)  # 02/06 = on, 03/07 = off
    except OSError:
        return True


def set_startup_state(e, enable):
    """Turns a program on/off at startup exactly the way Task Manager does (reversible).
    Returns (ok, message)."""
    import winreg
    if enable:
        data = bytes([2]) + bytes(11)
    else:
        ft = int((time.time() + 11644473600) * 10_000_000)
        data = bytes([3, 0, 0, 0]) + ft.to_bytes(8, "little")
    try:
        with winreg.CreateKeyEx(e["a_hive"], STARTUP_APPROVED + "\\" + e["a_sub"], 0,
                                winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, e["name"], 0, winreg.REG_BINARY, data)
    except PermissionError:
        return False, "ADMIN"
    except OSError as ex:
        return False, str(ex)
    return startup_state(e) == enable, ""


_SECURITY = ("defender", "securityhealth", "windows security", "antivirus", "anti-virus", "quick heal",
             "quickheal", "seqrite", "k7 ", "k7tsecurity", "kaspersky", "norton", "mcafee", "eset",
             "bitdefender", "avast", "avg ", "sophos", "trend micro", "malwarebytes", "symantec",
             "sentinel", "crowdstrike", "npav", "net protector", "total security", "firewall")
_DSC = ("emsigner", "epass", "proxkey", "watchdata", "mtoken", "safenet", "trustkey", "hyp2003",
        "dsc ", "dscsigner", "signer", "longmai", "cryptoid", "embridge", "gemalto", "e-mudhra", "emudhra", "capricorn", "token manager")
_HARDWARE = ("realtek", "intel", "nvidia", "amd ", "radeon", "synaptics", "elan ", "etdctrl", "dolby",
             "conexant", "maxxaudio", "waves", "nahimic", "bluetooth", "touchpad", "hotkey", "igfx",
             "rtkaud", "rthdvcpl", "audio", "fingerprint", "smart card", "lenovo vantage", "dell ",
             "hp system", "asus", "acer", "logitech", "battery", "power manager", "display")
_SYNC = ("onedrive", "google drive", "googledrivefs", "dropbox", "backup", "box sync", "icloud",
         "sync center")
_SYSTEM = ("ctfmon", "windows explorer", "securityhealthsystray", "rundll32", "userinit")
_PRINT = ("canon", "epson", "epsdnmon", "eeventmanager", "brother", "printer", "kyocera", "ricoh", "xerox", "scanner")
_UPDATER = ("update", "updater", "autolaunch", "auto launch", "jusched", "itunes", "quicktime",
            "steam", "spotify", "discord", "epic games", "origin", "ccleaner", "utorrent",
            "bittorrent", "cortana", "skype", "adobe genuine", "adobegc", "acrotray", "ai assistant",
            "msedge", "microsoft edge", "opera", "brave", "chrome", "copilot", "game", "booster")
_PRACTICE = ("nsdl", "protean", "e-gov", "egov", "winman", "tally", "farpost", "speed4ca", "compu",
             "taxbase", "saral", "genius", "spectrum", "cleartax", "gen gst", "income tax", "traces")
_VPN_REMOTE = ("vpn", "netextender", "forticlient", "anydesk", "teamviewer", "ultraviewer", "zoho assist")


def classify_startup(e, usage, tracking):
    """Returns (verdict, reason, usage_text, risk_level_if_turned_off)."""
    text = " ".join([e["name"], e["command"], e.get("company", ""), e.get("desc", "")]).lower() + " "
    exe_name = os.path.basename(e["exe"]).lower()
    stem = os.path.splitext(exe_name)[0]
    u = usage.get(exe_name)
    if not u:  # programs started through a launcher, e.g. Teams via Update.exe
        u = usage.get(e["name"].lower() + ".exe") or usage.get(os.path.splitext(e["name"])[0].lower() + ".exe")
    if not u:  # try shortcut names such as "Zoom.lnk"
        for key, val in usage.items():
            if key.endswith(".lnk") and (key[:-4] == stem or key[:-4] == e["name"].lower()):
                u = val
                break

    now = datetime.datetime.now()
    days = None
    if u and u["last"]:
        days = max(0, (now - u["last"]).days)
        hours = u["focus_ms"] / 3_600_000
        when = "today" if days == 0 else ("yesterday" if days == 1 else f"{days} days ago")
        usage_text = f"Last opened by you: {when} ({u['last']:%d-%m-%Y})."
        if u["count"]:
            usage_text += f" Opened {u['count']:,} time{'s' if u['count'] != 1 else ''} so far"
            usage_text += f", about {hours:,.0f} hours in use." if hours >= 1 else "."
    elif tracking:
        usage_text = "You have not opened it yourself. It only starts in the background with Windows."
    else:
        usage_text = "No usage history (Windows app-launch tracking is switched off on this PC)."

    def has(words):
        return any(w in text for w in words)

    if has(_SECURITY):
        return KEEP, "Security / antivirus software. It must start with Windows to protect the PC.", usage_text, "HIGH"
    if has(_DSC):
        return KEEP, "Digital signature (DSC) token software. Needed for e-filing and signing on portals.", usage_text, "HIGH"
    if has(_SYSTEM):
        return KEEP, "Part of Windows itself.", usage_text, "HIGH"
    if has(_HARDWARE):
        return KEEP, "Driver or hardware helper (sound, display, touchpad, keys, battery). " \
                     "Turning it off can stop a device feature from working.", usage_text, "MEDIUM"
    if has(_SYNC):
        return KEEP, "Backup / file sync. If it does not start, files stop syncing or backing up.", usage_text, "MEDIUM"
    if has(_PRACTICE):
        if days is not None and days <= 7:
            return KEEP, "Tax / accounting / e-filing software you use regularly.", usage_text, "MEDIUM"
        return CHOICE, "Helper for tax, accounting or e-filing software (e.g. Tally, TDS, GST). Turn it " \
                       "off only if you no longer use that software.", usage_text, "MEDIUM"
    if has(_VPN_REMOTE):
        if days is not None and days <= 30:
            return CHOICE, "VPN / remote access tool you use. Keep it if you connect to the office or " \
                           "get remote support often.", usage_text, "MEDIUM"
        return REMOVE, "VPN / remote access tool not used in the last 30 days. You can still open it " \
                       "when you need it.", usage_text, "LOW"
    if has(_PRINT):
        return CHOICE, "Printer / scanner helper. Printing normally works without it, but scan " \
                       "buttons or ink alerts may need it.", usage_text, "MEDIUM"
    if has(_UPDATER):
        if days is not None and days <= 7:
            return CHOICE, "Updater or app launcher for a program you use often. It is not needed " \
                           "at startup: the program still opens and updates when you start it.", usage_text, "LOW"
        return REMOVE, "Updater / launcher that is not needed at startup. The program still works and " \
                       "updates itself when you open it.", usage_text, "LOW"
    # decide on how much you actually use it
    if days is not None:
        if days <= 7:
            return KEEP, "You use it regularly (opened in the last 7 days). Starting with Windows " \
                         "keeps it ready.", usage_text, "MEDIUM"
        if days <= 30:
            return CHOICE, "Used in the last month, but not every week. Turning it off speeds up " \
                           "start-up; open it yourself when needed.", usage_text, "LOW"
        return REMOVE, f"Not opened by you for {days} days. It slows down start-up for no benefit.", \
            usage_text, "LOW"
    if tracking:
        return REMOVE, "You never open it yourself and it is not security, driver or backup software.", \
            usage_text, "LOW"
    return CHOICE, "Not enough information to judge. Keep it if you recognise and need it.", usage_text, "MEDIUM"


def startup_review():
    usage, tracking = userassist_usage()
    rows = []
    for e in startup_entries():
        verdict, reason, usage_text, risk = classify_startup(e, usage, tracking)
        rows.append(dict(e, verdict=verdict, reason=reason, usage=usage_text, risk=risk))
    order = {REMOVE: 0, CHOICE: 1, KEEP: 2}
    rows.sort(key=lambda r: (not r["enabled"], order[r["verdict"]], r["name"].lower()))
    return rows, tracking


def defender_and_updates():
    """Reads Microsoft Defender status and last Windows update date (no admin needed)."""
    ps = ("$r=@{};"
          "try{$m=Get-MpComputerStatus -ErrorAction Stop;$r.rt=$m.RealTimeProtectionEnabled;"
          "$r.sig=$m.AntivirusSignatureAge;$r.qs=$m.QuickScanAge}catch{};"
          "try{$h=Get-HotFix -ErrorAction Stop|Where-Object{$_.InstalledOn}|"
          "Sort-Object InstalledOn -Descending|Select-Object -First 1;"
          "$r.upd=$h.InstalledOn.ToString('yyyy-MM-dd')}catch{};"
          "$r|ConvertTo-Json -Compress")
    try:
        out = run_hidden(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                         timeout=60).stdout.strip()
        return json.loads(out) if out else {}
    except Exception:
        return {}


def collect_health():
    """Gathers raw readings. Every part is protected so one failure does not stop the rest."""
    data = {"time": datetime.datetime.now().strftime("%d-%m-%Y %I:%M %p")}

    def attempt(key, fn):
        try:
            data[key] = fn()
        except Exception:
            data[key] = None

    def disks():
        out = []
        for d in fixed_drives():
            u = shutil.disk_usage(d)
            out.append((d, u.total, u.free))
        return out

    attempt("disks", disks)
    attempt("memory", memory_info)
    attempt("cpu", cpu_percent)
    attempt("uptime", uptime_days)
    attempt("restart", restart_pending)
    attempt("startup", startup_programs)
    attempt("temp", lambda: sum(s for r in user_temp_dirs() for _, s in scan_folder(r, 0)[0]))
    attempt("recycle", lambda: recycle_bin_info()[1])
    attempt("security", defender_and_updates)
    return data


GB = 1024 ** 3


def recommend(d):
    """Turns readings into (status, item, reading, what to do) rows in plain language."""
    rows = []

    for drive, total, free in d.get("disks") or []:
        pct = 100 * free / total if total else 0
        reading = f"{human(free)} free of {human(total)} ({pct:.0f}%)"
        if pct < 10 or free < 10 * GB:
            rows.append((ACTION, f"Disk {drive}", reading,
                         "Space is very low. Run the temp cleaner, empty the Recycle Bin, and move "
                         "old downloads or client archives to an external drive or cloud."))
        elif pct < 20:
            rows.append((WATCH, f"Disk {drive}", reading,
                         "Space is getting low. Clean temp files and review the Downloads folder."))
        else:
            rows.append((OK, f"Disk {drive}", reading, "Enough free space."))

    mem = d.get("memory")
    if mem:
        load, total, avail = mem
        reading = f"{load}% in use, {human(avail)} free of {human(total)}"
        if load >= 85:
            rows.append((ACTION, "Memory (RAM)", reading,
                         "Memory is nearly full. Close unused programs and browser tabs, or restart the PC."))
        elif load >= 70:
            rows.append((WATCH, "Memory (RAM)", reading, "Memory use is high. Close programs you are not using."))
        else:
            rows.append((OK, "Memory (RAM)", reading, "Normal."))
        if total < 7.5 * GB:
            rows.append((INFO, "Installed RAM", human(total),
                         "Less than 8 GB. Upgrading to 16 GB would make the PC noticeably faster."))

    cpu = d.get("cpu")
    if cpu is not None:
        reading = f"{cpu:.0f}% busy"
        if cpu >= 80:
            rows.append((WATCH, "Processor (CPU)", reading,
                         "The processor is very busy. Open Task Manager (Ctrl+Shift+Esc) and see "
                         "which program is using it."))
        else:
            rows.append((OK, "Processor (CPU)", reading, "Normal."))

    up = d.get("uptime")
    if up is not None:
        reading = f"{up:.1f} days since last restart"
        if up >= 7:
            rows.append((ACTION, "Restart", reading, "Restart the PC. Restarting weekly keeps it fast and applies updates."))
        else:
            rows.append((OK, "Restart", reading, "Fine."))

    if d.get("restart"):
        rows.append((ACTION, "Pending restart", "Windows is waiting for a restart",
                     "Save your work and restart the PC to finish installing updates."))

    st = d.get("startup")
    if st is not None:
        reading = f"{len(st)} programs start with Windows"
        if len(st) > 10:
            rows.append((WATCH, "Startup programs", reading,
                         "Too many programs start automatically. Open the 'Startup programs' tab: it "
                         "suggests which to keep and which can be turned off, based on how you use them."))
        else:
            rows.append((OK, "Startup programs", reading, "Reasonable."))

    tmp = d.get("temp")
    if tmp is not None:
        reading = human(tmp)
        if tmp > 2 * GB:
            rows.append((ACTION, "Temp files", reading, "Approve 'Clean temp files' in the actions list below, or use the 'Clean temp files' tab."))
        elif tmp > 500 * 1024 ** 2:
            rows.append((WATCH, "Temp files", reading, "Consider running the temp cleaner."))
        else:
            rows.append((OK, "Temp files", reading, "Small."))

    rb = d.get("recycle")
    if rb is not None and rb > 1 * GB:
        rows.append((WATCH, "Recycle Bin", human(rb), "Check the Recycle Bin and empty it if nothing is needed."))

    sec = d.get("security") or {}
    if "rt" in sec:
        if not sec.get("rt"):
            rows.append((ACTION, "Antivirus (Defender)", "Real-time protection is OFF",
                         "Turn it on: Windows Security > Virus & threat protection. (Ignore this if "
                         "another antivirus is installed and active.)"))
        else:
            rows.append((OK, "Antivirus (Defender)", "Real-time protection is ON", "Protected."))
        sig = sec.get("sig")
        if isinstance(sig, int) and sig > 3:
            rows.append((ACTION, "Virus definitions", f"{sig} days old",
                         "Update: Windows Security > Virus & threat protection > Protection updates."))
        qs = sec.get("qs")
        if isinstance(qs, int) and qs > 7:
            reading = "never run" if qs > 3650 else f"last quick scan {qs} days ago"
            rows.append((WATCH, "Virus scan", reading, "Run a Quick scan from Windows Security."))
    else:
        rows.append((INFO, "Antivirus (Defender)", "Could not be read",
                     "Check Windows Security yourself, or another antivirus may be in use."))
    upd = sec.get("upd")
    if upd:
        try:
            age = (datetime.date.today() - datetime.date.fromisoformat(upd)).days
            reading = f"last update installed {datetime.date.fromisoformat(upd):%d-%m-%Y} ({age} days ago)"
            if age > 35:
                rows.append((ACTION, "Windows Update", reading,
                             "Open Settings > Windows Update and click 'Check for updates'."))
            else:
                rows.append((OK, "Windows Update", reading, "Up to date in the last month."))
        except ValueError:
            pass

    rows.append((INFO, "Backup reminder", "-",
                 "Make sure client data and Tally/working files are backed up (external drive or cloud)."))
    order = {ACTION: 0, WATCH: 1, INFO: 2, OK: 3}
    rows.sort(key=lambda r: order[r[0]])
    return rows


def format_report(d, rows):
    n_act = sum(r[0] == ACTION for r in rows)
    n_watch = sum(r[0] == WATCH for r in rows)
    if n_act:
        overall = f"NEEDS ATTENTION: {n_act} action(s) recommended"
    elif n_watch:
        overall = f"FAIR: {n_watch} item(s) to watch"
    else:
        overall = "GOOD: nothing urgent"
    lines = [f"PC HEALTH CHECK  -  {d.get('time')}", "Tool by CA Rohit Ranade", f"Overall: {overall}", ""]
    labels = {ACTION: "[DO THIS]", WATCH: "[WATCH]  ", INFO: "[NOTE]   ", OK: "[OK]     "}
    for status, item, reading, todo in rows:
        lines.append(f"{labels[status]} {item}: {reading}")
        if status != OK:
            lines.append(f"           -> {todo}")
    lines += ["", "This check only reads information. Recommended actions run only after you approve each one."]
    return "\n".join(lines), n_act, n_watch


REPORT_KEEP_DAYS = 7


def prune_reports(keep_days=REPORT_KEEP_DAYS):
    """Deletes this app's own health reports (Health_YYYY-MM-DD.txt) older than keep_days.
    Touches nothing else in the folder. Returns the number deleted."""
    if not os.path.isdir(REPORT_DIR):
        return 0
    cutoff = datetime.date.today() - datetime.timedelta(days=keep_days - 1)  # today + 6 days before
    deleted = 0
    for name in os.listdir(REPORT_DIR):
        m = re.fullmatch(r"Health_(\d{4}-\d{2}-\d{2})\.txt", name)
        if not m:
            continue
        try:
            if datetime.date.fromisoformat(m.group(1)) < cutoff:
                os.remove(os.path.join(REPORT_DIR, name))
                deleted += 1
        except (ValueError, OSError):
            pass
    return deleted


def save_report(text):
    try:
        os.makedirs(REPORT_DIR, exist_ok=True)
        path = os.path.join(REPORT_DIR, f"Health_{datetime.date.today():%Y-%m-%d}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        prune_reports()  # keep only the last week of reports
        return path
    except OSError:
        return None


# --------------------------------------------------------------------------
# Recommended actions: each one runs ONLY after the user clicks "Approve"
# --------------------------------------------------------------------------
def _open(target):
    os.startfile(target)
    return "Opened. Follow the steps shown on screen."


def _ps(cmd, timeout=900):
    r = run_hidden(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def act_clean_temp():
    d = s = fr = 0
    for root in user_temp_dirs():
        files, _ = scan_folder(root, 24 * 3600)
        dd, ss, ff = delete_files(root, files, None)
        d, s, fr = d + dd, s + ss, fr + ff
    return f"Temp files cleaned.\nDeleted: {d:,}   Skipped (in use): {s:,}   Space freed: {human(fr)}"


def act_empty_bin():
    n, b = recycle_bin_info()
    return (f"Recycle Bin emptied ({n:,} items, {human(b)})." if empty_recycle_bin()
            else "The Recycle Bin could not be emptied.")


def act_restart():
    run_hidden(["shutdown", "/r", "/t", "120", "/c",
                "Restart approved in PC Health Check. Save your work."])
    return "RESTART_SCHEDULED"


def act_quick_scan():
    code, out = _ps("Start-MpScan -ScanType QuickScan")
    if code == 0:
        return "Quick virus scan finished. Open Windows Security to see the result."
    _open("windowsdefender://threat")
    return "The quick scan could not be started from here. Windows Security has been opened: click 'Quick scan'."


def act_update_sig():
    code, out = _ps("Update-MpSignature", timeout=600)
    if code == 0:
        return "Virus definitions updated."
    _open("windowsdefender://threat")
    return "Could not update automatically (may need admin rights). Windows Security has been " \
           "opened: click 'Protection updates' > 'Check for updates'."


# key: (title, what it will do, risk, risk level, function)
ACTIONS = {
    "clean_temp": ("Clean temp files",
                   "Deletes files older than 24 hours from your temp folder (%TEMP%). "
                   "Files in use are skipped.",
                   "Very small. These are leftover working files of programs. A program that is "
                   "open for more than a day could lose its unsaved recovery data.",
                   "LOW", act_clean_temp),
    "empty_bin": ("Empty the Recycle Bin",
                  "Permanently deletes everything in the Recycle Bin on all drives.",
                  "Files deleted by mistake can no longer be restored. Open the Recycle Bin and check "
                  "first if you are unsure.",
                  "MEDIUM", act_empty_bin),
    "restart": ("Restart the PC",
                "Restarts Windows after a 2-minute warning, which also finishes pending updates.",
                "Any unsaved work (Excel, Word, Tally, browser forms) will be lost. Save and close "
                "everything first. You can still cancel during the 2 minutes.",
                "MEDIUM", act_restart),
    "startup": ("Review startup programs",
                "Opens the 'Startup programs' tab. It shows each program that starts with Windows, "
                "when you last used it, and whether to keep it or turn it off.",
                "None from opening it. Each change there needs its own approval and can be undone.",
                "LOW", lambda: "OPEN_STARTUP_TAB"),
    "taskmgr": ("Open Task Manager",
                "Opens Task Manager so you can see which program is using memory or the processor.",
                "None from opening it. Ending an unknown process can close a program without saving.",
                "LOW", lambda: _open("taskmgr")),
    "storage": ("Open Storage settings",
                "Opens Windows Settings > Storage, where Windows shows what is using disk space.",
                "None from opening it. Read each item before deleting anything there.",
                "LOW", lambda: _open("ms-settings:storagesense")),
    "winupdate": ("Open Windows Update",
                  "Opens Settings > Windows Update. You click 'Check for updates' yourself.",
                  "Updates may need a restart and can take time. Do it when you are not in the "
                  "middle of a filing deadline.",
                  "LOW", lambda: _open("ms-settings:windowsupdate")),
    "security": ("Open Windows Security",
                 "Opens Windows Security so you can turn real-time protection back on.",
                 "None. Keeping protection off is the real risk.",
                 "LOW", lambda: _open("windowsdefender:")),
    "update_sig": ("Update virus definitions",
                   "Downloads the latest virus definitions for Microsoft Defender.",
                   "Uses a little internet data. No effect on your files.",
                   "LOW", act_update_sig),
    "quick_scan": ("Run a quick virus scan",
                   "Runs a Microsoft Defender quick scan (usually 5 to 15 minutes).",
                   "The PC may feel slower during the scan. If a threat is found, Defender may "
                   "quarantine that file.",
                   "LOW", act_quick_scan),
}

ACTION_FOR_ITEM = {
    "Memory (RAM)": "taskmgr", "Processor (CPU)": "taskmgr", "Restart": "restart",
    "Pending restart": "restart", "Startup programs": "startup", "Temp files": "clean_temp",
    "Recycle Bin": "empty_bin", "Antivirus (Defender)": "security", "Virus definitions": "update_sig",
    "Virus scan": "quick_scan", "Windows Update": "winupdate",
}


def actions_for(rows):
    keys = []
    for status, item, _, _ in rows:
        if status in (OK,) or item == "Backup reminder" or item == "Installed RAM":
            continue
        if item.startswith("Disk "):
            new = ["clean_temp", "storage"]
        else:
            new = [ACTION_FOR_ITEM[item]] if item in ACTION_FOR_ITEM else []
        keys += [k for k in new if k not in keys]
    return keys


RISK_COLOUR = {"LOW": "#1b7f3b", "MEDIUM": "#a15c00", "HIGH": "#b00020"}


# --------------------------------------------------------------------------
# Daily schedule (Windows Task Scheduler, current user, no admin needed)
# --------------------------------------------------------------------------
def pythonw_exe():
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.isfile(cand) else exe


def _schtasks(args):
    r = run_hidden(["schtasks"] + args)
    return r.returncode, (r.stdout + r.stderr).strip()


def schedule_exists():
    try:
        return _schtasks(["/Query", "/TN", TASK_NAME])[0] == 0
    except Exception:
        return False


def create_schedule():
    """Daily at 11:00 AM. If the PC was off at 11, it runs as soon as possible afterwards."""
    if FROZEN:  # the .exe runs itself; no Python needed
        exe, args = os.path.abspath(sys.executable), "--health"
    else:
        exe, args = pythonw_exe(), f'"{os.path.abspath(__file__)}" --health'
    user = f"{_env('USERDOMAIN')}\\{_env('USERNAME')}" if _env("USERDOMAIN") else _env("USERNAME")
    xml = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Daily PC health check at 11 AM (only checks and recommends; deletes nothing).</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{datetime.date.today():%Y-%m-%d}T11:00:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{xml_escape(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT8H</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{xml_escape(exe)}</Command>
      <Arguments>{xml_escape(args)}</Arguments>
      <WorkingDirectory>{xml_escape(APP_DIR)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""
    import tempfile
    xml_path = os.path.join(tempfile.gettempdir(), "pc_health_task.xml")
    try:
        with open(xml_path, "w", encoding="utf-16") as f:
            f.write(xml)
        code, out = _schtasks(["/Create", "/TN", TASK_NAME, "/XML", xml_path, "/F"])
    finally:
        try:
            os.remove(xml_path)
        except OSError:
            pass
    if code != 0:  # fallback: plain daily task
        code, out = _schtasks(["/Create", "/TN", TASK_NAME, "/SC", "DAILY", "/ST", "11:00",
                               "/TR", f'"{exe}" {args}', "/F"])
    return code == 0, out


def delete_schedule():
    code, out = _schtasks(["/Delete", "/TN", TASK_NAME, "/F"])
    return code == 0, out


# --------------------------------------------------------------------------
# Dashboard helpers (turn the readings into a score and summary cards)
# --------------------------------------------------------------------------
BG = "#eef2f7"
CARD = "#ffffff"
NAVY = "#1f3a5f"
TEXT = "#1d2633"
MUTED = "#5f6b7a"
BORDER = "#d9e0e8"
GREY = "#9aa5b1"
STATUS_STYLE = {  # status: (badge text, strong colour, light tint)
    ACTION: ("DO THIS", "#c62828", "#fdecea"),
    WATCH: ("WATCH", "#d97a00", "#fff4e0"),
    INFO: ("NOTE", "#1f6fb2", "#e8f1fb"),
    OK: ("OK", "#2e7d32", "#e8f5e9"),
}


def health_score(rows):
    """Score out of 100 plus an overall status. Each 'do this' costs 12, each 'watch' 5."""
    n_act = sum(r[0] == ACTION for r in rows)
    n_watch = sum(r[0] == WATCH for r in rows)
    score = 100 - 12 * n_act - 5 * n_watch
    if n_act:
        score = min(score, 74)
        label, colour = "Needs attention", STATUS_STYLE[ACTION][1]
        sub = (f"{n_act} item{'s' if n_act > 1 else ''} to fix. "
               "See the findings and approve the recommended actions below.")
    elif n_watch:
        score = min(score, 89)
        label, colour = "Fair", STATUS_STYLE[WATCH][1]
        sub = f"Nothing urgent. {n_watch} item{'s' if n_watch > 1 else ''} to keep an eye on."
    else:
        label, colour = "Healthy", STATUS_STYLE[OK][1]
        sub = "Everything checked is fine. No action needed today."
    return max(score, 5), label, colour, sub


def short_size(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024


def key_metrics(d, rows):
    """The small cards across the dashboard: (title, big value, small line, status)."""
    st = {r[1]: r[0] for r in rows}
    out = []

    disks = d.get("disks") or []
    sysd = _env("SYSTEMDRIVE", "C:").rstrip("\\").upper() + "\\"
    pick = next((x for x in disks if x[0].upper() == sysd), disks[0] if disks else None)
    if pick:
        drive, total, free = pick
        pct = 100 * free / total if total else 0
        out.append((f"Disk {drive.rstrip(chr(92))}", f"{pct:.0f}% free",
                    f"{short_size(free)} of {short_size(total)}", st.get(f"Disk {drive}")))
    else:
        out.append(("Disk space", "n/a", "", None))

    mem = d.get("memory")
    out.append(("Memory (RAM)", f"{mem[0]}% used", f"{short_size(mem[1])} installed",
                st.get("Memory (RAM)")) if mem else ("Memory (RAM)", "n/a", "", None))

    cpu = d.get("cpu")
    out.append(("Processor", f"{cpu:.0f}% busy", "right now", st.get("Processor (CPU)"))
               if cpu is not None else ("Processor", "n/a", "", None))

    up = d.get("uptime")
    if up is not None:
        status = st.get("Restart")
        small = "since last restart"
        if "Pending restart" in st:
            status, small = ACTION, "updates need a restart"
        out.append(("Last restart", "today" if up < 1 else f"{up:.0f} day{'s' if up >= 1.5 else ''}",
                    small, status))
    else:
        out.append(("Last restart", "n/a", "", None))

    tmp = d.get("temp")
    out.append(("Temp files", short_size(tmp), "in your temp folder", st.get("Temp files"))
               if tmp is not None else ("Temp files", "n/a", "", None))

    sec = d.get("security") or {}
    if "rt" in sec:
        out.append(("Antivirus", "ON" if sec.get("rt") else "OFF", "Microsoft Defender",
                    st.get("Antivirus (Defender)")))
    else:
        out.append(("Antivirus", "Unknown", "could not be read", INFO))

    upd = sec.get("upd")
    try:
        age = (datetime.date.today() - datetime.date.fromisoformat(upd)).days
        out.append(("Windows Update", f"{age} days", "since last update", st.get("Windows Update")))
    except (TypeError, ValueError):
        out.append(("Windows Update", "n/a", "could not be read", None))
    return out


def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# --------------------------------------------------------------------------
# GUI
# --------------------------------------------------------------------------
class ScrollFrame(tk.Frame):
    """A vertically scrolling area for the findings list."""

    def __init__(self, parent, bg):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._resize)
        self.on_width = None

    def _resize(self, e):
        self.canvas.itemconfigure(self.win, width=e.width)
        if self.on_width:
            self.on_width(e.width)

    def wheel(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120), "units")

    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0)


TAB_COLOURS = {  # (strong colour, light tint) for each tab
    "health": ("#1f6fb2", "#e3eefa"),   # blue
    "clean": ("#00897b", "#dff3f1"),    # teal green
    "startup": ("#6a4fb3", "#eee9fa"),  # purple
}
STARTUP_STYLE = {  # verdict: (badge, strong colour, tint)
    KEEP: ("KEEP", "#2e7d32", "#e8f5e9"),
    CHOICE: ("YOUR CHOICE", "#d97a00", "#fff4e0"),
    REMOVE: ("CAN REMOVE", "#c62828", "#fdecea"),
    "OFF": ("ALREADY OFF", "#6b7785", "#eceff3"),
}


class ColourTabs(tk.Frame):
    """Tabs where each tab has its own colour. The selected tab is filled solid,
    the other shows a light tint, and a strip in the selected colour runs below."""

    def __init__(self, parent, px):
        super().__init__(parent, bg=BG)
        self.px = px
        self.bar = tk.Frame(self, bg=BG)
        self.bar.pack(fill="x")
        self.strip = tk.Frame(self, bg=GREY, height=px(4))
        self.strip.pack(fill="x")
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.pages = []  # (frame, label, strong, tint)
        self.current = None
        self.on_select = None

    def add(self, frame, text, strong, tint):
        lbl = tk.Label(self.bar, text=text, font=("Segoe UI", 11, "bold"), cursor="hand2",
                       padx=self.px(22), pady=self.px(7))
        lbl.pack(side="left", padx=(0, self.px(4)))
        lbl.bind("<Button-1>", lambda e, f=frame: self.select(f))
        self.pages.append((frame, lbl, strong, tint))
        if self.current is None:
            self.select(frame)

    def select(self, frame):
        for f, lbl, strong, tint in self.pages:
            if f is frame:
                lbl.config(bg=strong, fg="white")
                self.strip.config(bg=strong)
                f.pack(fill="both", expand=True)
            else:
                lbl.config(bg=tint, fg=strong)
                f.pack_forget()
        self.current = frame
        if self.on_select:
            self.on_select(frame)


class App(tk.Tk):
    def __init__(self, health_mode=False):
        super().__init__()
        self.k = max(1.0, self.winfo_fpixels("1i") / 96.0)  # screen scaling (125%, 150% ...)
        self.title("PC Health Check and Temp Cleaner  -  CA Rohit Ranade")
        try:
            self.iconbitmap(default=resource_path("app.ico"))
        except tk.TclError:
            pass
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(self.px(1040), sw - 40), min(self.px(780), sh - 80)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - 20)}")
        self.minsize(min(self.px(860), sw - 40), min(self.px(600), sh - 80))
        self.configure(bg=BG)
        self.scan_result = None
        self.busy = False
        self.pending_actions = []
        self.last_report = None
        self.wrap_labels = []

        style = ttk.Style(self)
        style.configure("Treeview", rowheight=self.px(24), font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        style.configure("Big.TButton", font=("Segoe UI", 10, "bold"), padding=(self.px(12), self.px(5)))
        style.configure("TButton", padding=(self.px(8), self.px(4)))
        style.configure("TNotebook.Tab", font=("Segoe UI", 10), padding=(self.px(14), self.px(5)))

        # header banner
        head = tk.Frame(self, bg=NAVY)
        head.pack(fill="x")
        tk.Label(head, text="PC Health Check and Temp Cleaner", bg=NAVY, fg="white",
                 font=("Segoe UI", 16, "bold")).pack(side="left", padx=self.px(16), pady=self.px(10))
        tk.Label(head, text="CA Rohit Ranade", bg=NAVY, fg="#c9d6e8",
                 font=("Segoe UI", 10)).pack(side="right", padx=self.px(16))

        self.tabs = ColourTabs(self, self.px)
        self.tabs.pack(fill="both", expand=True, padx=self.px(8), pady=self.px(8))
        self.tab_health = tk.Frame(self.tabs.body, bg=BG)
        self.tab_clean = ttk.Frame(self.tabs.body)
        self.tabs.add(self.tab_health, "PC health check", *TAB_COLOURS["health"])
        self.tabs.add(self.tab_clean, "Clean temp files", *TAB_COLOURS["clean"])
        self.tab_startup = tk.Frame(self.tabs.body, bg=BG)
        self.tabs.add(self.tab_startup, "Startup programs", *TAB_COLOURS["startup"])
        self.build_startup_tab(self.tab_startup)
        self.tabs.on_select = self.on_tab_change
        self.build_health_tab(self.tab_health)
        self.build_clean_tab(self.tab_clean)
        self.tabs.select(self.tab_health)
        self.bind_all("<MouseWheel>", self._on_wheel)

        if health_mode:  # started by the 11 AM schedule: come to the front
            self.attributes("-topmost", True)
            self.after(3000, lambda: self.attributes("-topmost", False))
        # the check only reads information, so it runs straight away on opening
        self.after(400, self.on_health)

    def px(self, n):
        return int(round(n * self.k))

    def _on_wheel(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            return
        if w is None:
            return
        for sf in (self.findings, self.s_list):
            if str(w).startswith(str(sf) + ".") or str(w) == str(sf):
                sf.wheel(e)
                return

    # ================= Health tab =================
    def card(self, parent, **kw):
        return tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1, **kw)

    def build_health_tab(self, f):
        p = self.px
        # toolbar
        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", padx=p(10), pady=(p(10), p(6)))
        self.b_health = ttk.Button(bar, text="Check PC health now", style="Big.TButton",
                                   command=self.on_health)
        self.b_health.pack(side="left")
        ttk.Button(bar, text="View full report", command=self.view_report).pack(side="left", padx=(p(8), 0))
        ttk.Button(bar, text="Open past reports", command=self.open_reports).pack(side="left", padx=p(6))
        self.h_progress = ttk.Progressbar(bar, mode="determinate", length=p(160))
        self.h_progress.pack(side="right", padx=(p(6), 0))
        self.h_status = tk.Label(bar, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.h_status.pack(side="right")

        # hero: score gauge + overall status + count chips
        hero = self.card(f)
        hero.pack(fill="x", padx=p(10), pady=p(4))
        g = p(124)
        self.gauge = tk.Canvas(hero, width=g, height=g, bg=CARD, highlightthickness=0)
        self.gauge.pack(side="left", padx=p(14), pady=p(10))
        mid = tk.Frame(hero, bg=CARD)
        mid.pack(side="left", fill="both", expand=True, pady=p(10))
        tk.Label(mid, text="OVERALL PC HEALTH", bg=CARD, fg=MUTED,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.h_title = tk.Label(mid, text="Checking...", bg=CARD, fg=TEXT, font=("Segoe UI", 22, "bold"))
        self.h_title.pack(anchor="w")
        self.h_sub = tk.Label(mid, text="", bg=CARD, fg=TEXT, font=("Segoe UI", 10),
                              justify="left", anchor="w", wraplength=p(360))
        self.h_sub.pack(anchor="w", fill="x")
        self.h_time = tk.Label(mid, text="", bg=CARD, fg=MUTED, font=("Segoe UI", 9))
        self.h_time.pack(anchor="w", pady=(p(4), 0))
        chips = tk.Frame(hero, bg=CARD)
        chips.pack(side="right", padx=p(12), pady=p(10))
        self.chip_num = {}
        for i, (status, name) in enumerate(((ACTION, "To fix"), (WATCH, "To watch"),
                                            (INFO, "Notes"), (OK, "OK"))):
            _, strong, tint = STATUS_STYLE[status]
            c = tk.Frame(chips, bg=tint, width=p(86), height=p(80))
            c.grid(row=0, column=i, padx=p(4))
            c.pack_propagate(False)
            num = tk.Label(c, text="-", bg=tint, fg=strong, font=("Segoe UI", 22, "bold"))
            num.pack(pady=(p(6), 0))
            tk.Label(c, text=name, bg=tint, fg=strong, font=("Segoe UI", 9, "bold")).pack()
            self.chip_num[status] = num

        # key readings
        self.metrics = tk.Frame(f, bg=BG)
        self.metrics.pack(fill="x", padx=p(6), pady=p(4))
        self.metric_widgets = []
        for i in range(7):
            self.metrics.grid_columnconfigure(i, weight=1, uniform="m")
            c = self.card(self.metrics)
            c.grid(row=0, column=i, sticky="nsew", padx=p(4))
            strip = tk.Frame(c, bg=GREY, height=p(4))
            strip.pack(fill="x")
            t = tk.Label(c, text="", bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold"))
            t.pack(anchor="w", padx=p(8), pady=(p(5), 0))
            v = tk.Label(c, text="--", bg=CARD, fg=GREY, font=("Segoe UI", 14, "bold"))
            v.pack(anchor="w", padx=p(8))
            s = tk.Label(c, text="", bg=CARD, fg=MUTED, font=("Segoe UI", 8))
            s.pack(anchor="w", padx=p(8), pady=(0, p(6)))
            self.metric_widgets.append((strip, t, v, s))

        # bottom part first (so it always stays visible), then findings fill the middle
        sch = tk.Frame(f, bg=BG)
        sch.pack(side="bottom", fill="x", padx=p(10), pady=(0, p(8)))
        tk.Label(sch, text="Daily check at 11:00 AM:", bg=BG, fg=TEXT,
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        self.sched_lbl = tk.Label(sch, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.sched_lbl.pack(side="left", padx=p(6))
        ttk.Button(sch, text="Remove daily check", command=self.on_unschedule).pack(side="right")
        ttk.Button(sch, text="Set daily check at 11 AM", command=self.on_schedule).pack(side="right", padx=p(6))

        act = self.card(f)
        act.pack(side="bottom", fill="x", padx=p(10), pady=p(6))
        tk.Label(act, text="Recommended actions", bg=CARD, fg=TEXT,
                 font=("Segoe UI", 11, "bold")).grid(row=0, column=0, sticky="w", padx=p(10), pady=(p(8), 0))
        tk.Label(act, text="Nothing runs without your approval. Each action shows what it does and its risk first.",
                 bg=CARD, fg=MUTED, font=("Segoe UI", 9)).grid(row=1, column=0, sticky="w", padx=p(10))
        self.act_tree = ttk.Treeview(act, columns=("risk", "status"), height=4)
        self.act_tree.heading("#0", text="Action")
        self.act_tree.heading("risk", text="Risk level")
        self.act_tree.heading("status", text="Status")
        self.act_tree.column("#0", width=p(330))
        self.act_tree.column("risk", width=p(90), anchor="center")
        self.act_tree.column("status", width=p(220))
        self.act_tree.grid(row=2, column=0, sticky="ew", padx=p(10), pady=p(8))
        act.grid_columnconfigure(0, weight=1)
        self.act_tree.bind("<Double-1>", lambda e: self.review_selected())
        for lvl, col in RISK_COLOUR.items():
            self.act_tree.tag_configure(lvl, foreground=col)
        side = tk.Frame(act, bg=CARD)
        side.grid(row=0, column=1, rowspan=3, sticky="ns", padx=p(10), pady=p(8))
        ttk.Button(side, text="Review all, one by one", style="Big.TButton",
                   command=self.review_all).pack(fill="x", pady=(p(18), p(4)))
        ttk.Button(side, text="Review selected", command=self.review_selected).pack(fill="x")

        # findings list
        tk.Label(f, text="What the check found", bg=BG, fg=TEXT,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=p(12), pady=(p(6), p(2)))
        self.findings = ScrollFrame(f, BG)
        self.findings.pack(fill="both", expand=True, padx=p(10))
        self.findings.on_width = self._rewrap
        self.draw_gauge(None, GREY)
        self.refresh_sched_label()

    def _rewrap(self, width):
        for lbl in self.wrap_labels:
            try:
                lbl.configure(wraplength=max(self.px(240), width - self.px(150)))
            except tk.TclError:
                pass

    def draw_gauge(self, score, colour):
        c, g, pad, w = self.gauge, self.px(124), self.px(10), self.px(12)
        c.delete("all")
        c.create_oval(pad, pad, g - pad, g - pad, outline="#e6eaf0", width=w)
        if score is not None:
            extent = -359.9 if score >= 100 else -3.6 * score
            c.create_arc(pad, pad, g - pad, g - pad, start=90, extent=extent,
                         style="arc", outline=colour, width=w)
        c.create_text(g / 2, g / 2 - self.px(6), text="--" if score is None else str(score),
                      fill=colour, font=("Segoe UI", 24, "bold"))
        c.create_text(g / 2, g / 2 + self.px(20), text="out of 100", fill=MUTED, font=("Segoe UI", 8))

    def show_message_in_findings(self, text):
        self.findings.clear()
        self.wrap_labels = []
        tk.Label(self.findings.inner, text=text, bg=BG, fg=MUTED, font=("Segoe UI", 10),
                 justify="left").pack(anchor="w", padx=self.px(4), pady=self.px(8))

    def add_finding(self, status, item, reading, todo):
        p = self.px
        badge, strong, tint = STATUS_STYLE[status]
        row = self.card(self.findings.inner)
        row.pack(fill="x", padx=p(2), pady=p(3))
        tk.Frame(row, bg=strong, width=p(6)).pack(side="left", fill="y")
        tk.Label(row, text=badge, bg=tint, fg=strong, font=("Segoe UI", 8, "bold"),
                 width=9).pack(side="left", padx=p(10), pady=p(8), anchor="n")
        body = tk.Frame(row, bg=CARD)
        body.pack(side="left", fill="x", expand=True, pady=p(6), padx=(0, p(8)))
        line = tk.Frame(body, bg=CARD)
        line.pack(fill="x")
        tk.Label(line, text=item, bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(side="left")
        if reading and reading != "-":
            tk.Label(line, text="   " + reading, bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        if status != OK:
            lbl = tk.Label(body, text=todo, bg=CARD, fg=TEXT, font=("Segoe UI", 9),
                           justify="left", anchor="w")
            lbl.pack(fill="x", anchor="w")
            self.wrap_labels.append(lbl)

    def refresh_sched_label(self):
        on = schedule_exists()
        self.sched_lbl.config(text="ON. The check opens by itself every day at 11:00 AM."
                              if on else "OFF. No daily check is set.",
                              fg=STATUS_STYLE[OK][1] if on else MUTED)

    def on_schedule(self):
        ok, out = create_schedule()
        self.refresh_sched_label()
        if ok:
            messagebox.showinfo(APP_TITLE, "Done. The PC health check will open every day at 11:00 AM.\n"
                                           "If the PC is off at 11, it opens soon after you switch it on.")
        else:
            messagebox.showerror(APP_TITLE, "Could not set the daily check.\n\n" + out)

    def on_unschedule(self):
        if not schedule_exists():
            messagebox.showinfo(APP_TITLE, "No daily check is set.")
            return
        ok, out = delete_schedule()
        self.refresh_sched_label()
        messagebox.showinfo(APP_TITLE, "Daily check removed." if ok else "Could not remove it.\n\n" + out)

    def open_reports(self):
        os.makedirs(REPORT_DIR, exist_ok=True)
        if is_windows():
            os.startfile(REPORT_DIR)

    def view_report(self):
        if self.last_report and os.path.isfile(self.last_report):
            os.startfile(self.last_report)
        else:
            messagebox.showinfo(APP_TITLE, "Run the check first. The full report opens here afterwards.")

    def on_health(self):
        if self.busy:
            return
        self.busy = True
        self.b_health.config(state="disabled")
        self.h_progress.config(mode="indeterminate")
        self.h_progress.start(12)
        self.h_status.config(text="Checking your PC, about 10 to 30 seconds...  ")
        self.h_title.config(text="Checking...", fg=TEXT)
        self.h_sub.config(text="The check only reads information. It does not change or delete anything.")
        self.draw_gauge(None, GREY)
        self.show_message_in_findings("Checking disks, memory, processor, restarts, startup programs, "
                                      "temp files, antivirus and Windows Update...")
        threading.Thread(target=self._health_worker, daemon=True).start()

    def _health_worker(self):
        try:
            d = collect_health()
            rows = recommend(d)
            actions = actions_for(rows)
            text, _, _ = format_report(d, rows)
            path = save_report(text)
            self.after(0, self._health_done, d, rows, actions, path, None)
        except Exception as e:  # never leave the window stuck on "Checking..."
            self.after(0, self._health_done, None, [], [], None, e)

    def _health_done(self, d, rows, actions, path, error):
        self.busy = False
        self.b_health.config(state="normal")
        self.h_progress.stop()
        self.h_progress.config(mode="determinate", value=0)
        self.h_status.config(text="")
        if error is not None:
            self.h_title.config(text="Check could not finish", fg=STATUS_STYLE[ACTION][1])
            self.h_sub.config(text=str(error))
            return
        self.pending_actions = actions
        self.last_report = path

        score, label, colour, sub = health_score(rows)
        self.draw_gauge(score, colour)
        self.h_title.config(text=label, fg=colour)
        self.h_sub.config(text=sub)
        self.h_time.config(text=f"Last checked: {d.get('time')}" +
                           ("   |   Report saved" if path else ""))
        for status, lbl in self.chip_num.items():
            lbl.config(text=str(sum(r[0] == status for r in rows)))

        for (strip, t, v, s), (title, value, small, status) in zip(self.metric_widgets,
                                                                     key_metrics(d, rows)):
            col = STATUS_STYLE[status][1] if status else GREY
            strip.config(bg=col)
            t.config(text=title.upper())
            v.config(text=value, fg=col if status not in (None, INFO) else TEXT)
            s.config(text=small)

        self.findings.clear()
        self.wrap_labels = []
        for status, item, reading, todo in rows:
            self.add_finding(status, item, reading, todo)
        self.after(50, lambda: self._rewrap(self.findings.canvas.winfo_width()))

        self.act_tree.delete(*self.act_tree.get_children())
        self.act_tree.configure(height=max(2, min(4, len(self.pending_actions))))
        for key in self.pending_actions:
            title, _, _, level, _ = ACTIONS[key]
            self.act_tree.insert("", "end", iid=key, text=title, values=(level, "Waiting for your approval"),
                                 tags=(level,))
        if not self.pending_actions:
            self.act_tree.insert("", "end", iid="none", text="No action needed today", values=("-", "-"))

    # ---- approval of actions
    def review_selected(self):
        sel = [i for i in self.act_tree.selection() if i in ACTIONS]
        if not sel:
            messagebox.showinfo(APP_TITLE, "Select an action in the list first.")
            return
        self.ask_and_run(sel[0])

    def review_all(self):
        waiting = [k for k in self.act_tree.get_children()
                   if k in ACTIONS and self.act_tree.set(k, "status") == "Waiting for your approval"]
        if not waiting:
            messagebox.showinfo(APP_TITLE, "There are no actions waiting for your approval.")
            return
        for key in waiting:
            if self.ask_and_run(key) == "stop":
                break

    def ask_and_run(self, key):
        """Shows what the action does, its risk and risk level. Runs only on Approve."""
        title, what, risk, level, fn = ACTIONS[key]
        choice = self.approve_dialog(title, what, risk, level)
        if choice != "approve":
            self.act_tree.set(key, "status", "Skipped by you")
            return choice
        self.act_tree.set(key, "status", "Running...")
        self.update_idletasks()
        out = {}

        def run():
            try:
                out["msg"] = fn()
            except Exception as e:
                out["msg"] = f"Could not complete: {e}"
        t = threading.Thread(target=run, daemon=True)
        t.start()
        while t.is_alive():  # keep the window responsive while the action runs
            self.update()
            time.sleep(0.05)
        msg = out.get("msg", "")
        if msg == "RESTART_SCHEDULED":
            self.act_tree.set(key, "status", "Restart in 2 minutes")
            if not messagebox.askokcancel(APP_TITLE, "The PC will restart in 2 minutes.\n"
                                          "Save your work now.\n\nClick Cancel to STOP the restart."):
                run_hidden(["shutdown", "/a"])
                self.act_tree.set(key, "status", "Restart cancelled")
            return "approve"
        if msg == "OPEN_STARTUP_TAB":
            self.act_tree.set(key, "status", "Opened the Startup programs tab")
            self.tabs.select(self.tab_startup)
            return "stop"
        self.act_tree.set(key, "status", "Done (approved by you)")
        messagebox.showinfo(APP_TITLE, msg)
        return "approve"

    def approve_dialog(self, title, what, risk, level, allow_stop=True):
        """Shows what will happen, the risk and the risk level. Returns approve / skip / stop."""
        p = self.px
        dlg = tk.Toplevel(self)
        dlg.title("Approve this action?")
        dlg.transient(self)
        dlg.resizable(False, False)
        dlg.configure(bg=CARD)
        tk.Frame(dlg, bg=RISK_COLOUR[level], height=p(6)).pack(fill="x")
        tk.Label(dlg, text=title, bg=CARD, fg=TEXT,
                 font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=p(16), pady=(p(12), p(6)))
        body = tk.Frame(dlg, bg=CARD)
        body.pack(fill="x", padx=p(16))
        for row, (lbl, txt) in enumerate((("What it will do:", what), ("Risk:", risk))):
            tk.Label(body, text=lbl, bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).grid(
                row=row, column=0, sticky="nw", pady=p(4))
            tk.Label(body, text=txt, bg=CARD, fg=TEXT, font=("Segoe UI", 10), wraplength=p(430),
                     justify="left").grid(row=row, column=1, sticky="w", padx=p(8), pady=p(4))
        tk.Label(body, text="Risk level:", bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).grid(
            row=2, column=0, sticky="w", pady=p(4))
        tk.Label(body, text=f"  {level}  ", bg=RISK_COLOUR[level], fg="white",
                 font=("Segoe UI", 10, "bold")).grid(row=2, column=1, sticky="w", padx=p(8), pady=p(4))
        choice = {"v": "skip"}
        btns = tk.Frame(dlg, bg=CARD)
        btns.pack(fill="x", padx=p(16), pady=p(14))

        def pick(v):
            choice["v"] = v
            dlg.destroy()
        ttk.Button(btns, text="Approve", style="Big.TButton", command=lambda: pick("approve")).pack(side="left")
        ttk.Button(btns, text="Skip", command=lambda: pick("skip")).pack(side="left", padx=p(8))
        if allow_stop:
            ttk.Button(btns, text="Stop reviewing", command=lambda: pick("stop")).pack(side="right")
        dlg.protocol("WM_DELETE_WINDOW", lambda: pick("skip"))
        dlg.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - dlg.winfo_width()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - dlg.winfo_height()) // 3
        dlg.geometry(f"+{max(0, x)}+{max(0, y)}")
        dlg.grab_set()
        self.wait_window(dlg)
        return choice["v"]

    # ================= Startup programs tab =================
    def build_startup_tab(self, f):
        p = self.px
        self.startup_rows = []
        self.startup_loaded = False
        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", padx=p(10), pady=(p(10), p(6)))
        self.b_startup = ttk.Button(bar, text="Check startup programs", style="Big.TButton",
                                    command=self.on_startup_scan)
        self.b_startup.pack(side="left")
        ttk.Button(bar, text="Review suggested removals, one by one",
                   command=self.review_startup_removals).pack(side="left", padx=(p(8), 0))
        ttk.Button(bar, text="Open Task Manager (Startup apps)",
                   command=self.open_startup_taskmgr).pack(side="left", padx=p(6))
        self.s_progress = ttk.Progressbar(bar, mode="determinate", length=p(140))
        self.s_progress.pack(side="right")

        top = self.card(f)
        top.pack(fill="x", padx=p(10), pady=p(4))
        txt = tk.Frame(top, bg=CARD)
        txt.pack(side="left", fill="both", expand=True, padx=p(14), pady=p(10))
        tk.Label(txt, text="PROGRAMS THAT START WITH WINDOWS", bg=CARD, fg=MUTED,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.s_title = tk.Label(txt, text="Not checked yet", bg=CARD, fg=TEXT, font=("Segoe UI", 18, "bold"))
        self.s_title.pack(anchor="w")
        self.s_sub = tk.Label(txt, text="Suggestions are based on when you last opened each program and how "
                                         "often you use it, plus what kind of software it is.",
                              bg=CARD, fg=TEXT, font=("Segoe UI", 10), justify="left", anchor="w",
                              wraplength=p(470))
        self.s_sub.pack(anchor="w", fill="x")
        chips = tk.Frame(top, bg=CARD)
        chips.pack(side="right", padx=p(12), pady=p(10))
        self.s_chip = {}
        for i, (key, name) in enumerate(((KEEP, "Keep"), (CHOICE, "Your choice"),
                                         (REMOVE, "Can remove"), ("OFF", "Already off"))):
            _, strong, tint = STARTUP_STYLE[key]
            c = tk.Frame(chips, bg=tint, width=p(96), height=p(80))
            c.grid(row=0, column=i, padx=p(4))
            c.pack_propagate(False)
            num = tk.Label(c, text="-", bg=tint, fg=strong, font=("Segoe UI", 22, "bold"))
            num.pack(pady=(p(6), 0))
            tk.Label(c, text=name, bg=tint, fg=strong, font=("Segoe UI", 9, "bold")).pack()
            self.s_chip[key] = num

        tk.Label(f, text="Turning a program off only stops it starting by itself. It is NOT uninstalled: "
                         "you can still open it, and turn it back on here or in Task Manager. "
                         "Changes apply from the next sign-in.",
                 bg=BG, fg=MUTED, font=("Segoe UI", 9), justify="left", anchor="w").pack(
            side="bottom", fill="x", padx=p(12), pady=(p(2), p(8)))
        tk.Label(f, text="Suggestions", bg=BG, fg=TEXT,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=p(12), pady=(p(6), p(2)))
        self.s_list = ScrollFrame(f, BG)
        self.s_list.pack(fill="both", expand=True, padx=p(10))
        self.s_list.on_width = self._rewrap_startup
        self.s_wrap = []
        tk.Label(self.s_list.inner, text="Click 'Check startup programs'. It only reads information.",
                 bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", padx=p(4), pady=p(8))

    def _rewrap_startup(self, width):
        for lbl in self.s_wrap:
            try:
                lbl.configure(wraplength=max(self.px(240), width - self.px(330)))
            except tk.TclError:
                pass

    def on_tab_change(self, frame):
        if frame is self.tab_startup and not self.startup_loaded:
            self.on_startup_scan()

    def open_startup_taskmgr(self):
        try:
            subprocess.Popen(["taskmgr", "/0", "/startup"], stdin=subprocess.DEVNULL)
        except OSError:
            os.startfile("taskmgr")

    def on_startup_scan(self):
        if getattr(self, "s_busy", False):
            return
        self.s_busy = True
        self.startup_loaded = True
        self.b_startup.config(state="disabled")
        self.s_progress.config(mode="indeterminate")
        self.s_progress.start(12)
        self.s_title.config(text="Checking...", fg=TEXT)

        def work():
            try:
                rows, tracking = startup_review()
                err = None
            except Exception as e:
                rows, tracking, err = [], False, e
            self.after(0, self._startup_done, rows, tracking, err)
        threading.Thread(target=work, daemon=True).start()

    def _startup_done(self, rows, tracking, err):
        self.s_busy = False
        self.b_startup.config(state="normal")
        self.s_progress.stop()
        self.s_progress.config(mode="determinate", value=0)
        if err is not None:
            self.s_title.config(text="Could not read the startup list", fg=STATUS_STYLE[ACTION][1])
            self.s_sub.config(text=str(err))
            return
        self.startup_rows = rows
        self.render_startup()
        if not tracking:
            self.s_sub.config(text="Windows app-launch tracking is switched off on this PC, so suggestions "
                                   "use the type of software only. (Settings > Privacy > General: "
                                   "'Let Windows improve Start and search results by tracking app launches'.)")

    def render_startup(self):
        rows = self.startup_rows
        on = [r for r in rows if r["enabled"]]
        counts = {k: sum(r["verdict"] == k for r in on) for k in (KEEP, CHOICE, REMOVE)}
        counts["OFF"] = len(rows) - len(on)
        for k, lbl in self.s_chip.items():
            lbl.config(text=str(counts[k]))
        n_rem = counts[REMOVE]
        if n_rem:
            self.s_title.config(text=f"{n_rem} program{'s' if n_rem > 1 else ''} can be removed from startup",
                                fg=STARTUP_STYLE[REMOVE][1])
            self.s_sub.config(text=f"{len(on)} programs start with Windows. Turning off the ones marked "
                                   "'Can remove' will make the PC start faster. Nothing changes until you approve.")
        else:
            self.s_title.config(text="Startup list looks fine", fg=STARTUP_STYLE[KEEP][1])
            self.s_sub.config(text=f"{len(on)} programs start with Windows. None clearly needs to be removed.")
        self.s_list.clear()
        self.s_wrap = []
        for r in rows:
            self.add_startup_row(r)
        self.after(50, lambda: self._rewrap_startup(self.s_list.canvas.winfo_width()))

    def add_startup_row(self, r):
        p = self.px
        key = r["verdict"] if r["enabled"] else "OFF"
        badge, strong, tint = STARTUP_STYLE[key]
        row = self.card(self.s_list.inner)
        row.pack(fill="x", padx=p(2), pady=p(3))
        tk.Frame(row, bg=strong, width=p(6)).pack(side="left", fill="y")
        tk.Label(row, text=badge, bg=tint, fg=strong, font=("Segoe UI", 8, "bold"),
                 width=12).pack(side="left", padx=p(10), pady=p(8), anchor="n")
        btn_txt = "Turn off..." if r["enabled"] else "Turn on again..."
        ttk.Button(row, text=btn_txt, command=lambda r=r: self.change_startup(r)).pack(
            side="right", padx=p(10), pady=p(8), anchor="n")
        body = tk.Frame(row, bg=CARD)
        body.pack(side="left", fill="x", expand=True, pady=p(6))
        line = tk.Frame(body, bg=CARD)
        line.pack(fill="x")
        name = r["name"][:-4] if r["name"].lower().endswith(".lnk") else r["name"]
        name = re.sub(r"_[0-9A-Fa-f]{16,}$", "", name)  # e.g. GoogleChromeAutoLaunch_9AFC...
        tk.Label(line, text=name, bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(side="left")
        who = " | ".join(x for x in (r.get("desc") if r.get("desc") and r.get("desc") != name else "",
                                     r.get("company"), r["scope"]) if x)
        tk.Label(line, text="   " + who, bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        for txt, colour in ((r["usage"], "#3d4a5c"), (r["reason"], TEXT)):
            lbl = tk.Label(body, text=txt, bg=CARD, fg=colour, font=("Segoe UI", 9),
                           justify="left", anchor="w")
            lbl.pack(fill="x", anchor="w")
            self.s_wrap.append(lbl)
        if not r["enabled"] and r["verdict"] == KEEP:
            lbl = tk.Label(body, text="This one looks essential. Consider turning it back on.",
                           bg=CARD, fg=STATUS_STYLE[ACTION][1], font=("Segoe UI", 9, "bold"), anchor="w")
            lbl.pack(fill="x")

    def change_startup(self, r, allow_stop=False):
        name = r["name"][:-4] if r["name"].lower().endswith(".lnk") else r["name"]
        if r["enabled"]:
            title = f"Turn off at startup: {name}"
            what = (f"Stops '{name}' from starting by itself when you sign in to Windows. It is not "
                    "uninstalled: you can still open it yourself, and turn it back on here or in Task Manager.")
            level = r["risk"]
            risk = {
                KEEP: f"This looks ESSENTIAL. {r['reason']} Turn it off only if you are sure.",
                CHOICE: f"{r['reason']} It will not be ready or show notifications until you open it.",
                REMOVE: f"Small. {r['reason']}",
            }[r["verdict"]]
        else:
            title = f"Turn on again at startup: {name}"
            what = f"Makes '{name}' start by itself again every time you sign in to Windows."
            level, risk = "LOW", "Small. The PC may start a little slower."
        choice = self.approve_dialog(title, what, risk, level, allow_stop=allow_stop)
        if choice != "approve":
            return choice
        ok, msg = set_startup_state(r, not r["enabled"])
        if ok:
            r["enabled"] = not r["enabled"]
            self.render_startup()
        elif msg == "ADMIN":
            messagebox.showinfo(APP_TITLE, f"'{name}' is set for all users, so Windows needs administrator "
                                           "permission to change it.\n\nTask Manager will open now: click "
                                           f"'Startup apps', select '{name}' and click "
                                           f"'{'Disable' if r['enabled'] else 'Enable'}'.")
            self.open_startup_taskmgr()
        else:
            messagebox.showerror(APP_TITLE, f"Could not change '{name}'.\n\n{msg}")
        return choice

    def review_startup_removals(self):
        todo = [r for r in self.startup_rows if r["enabled"] and r["verdict"] == REMOVE]
        if not todo:
            messagebox.showinfo(APP_TITLE, "There are no programs marked 'Can remove' right now."
                                if self.startup_loaded else "Click 'Check startup programs' first.")
            return
        for r in todo:
            if self.change_startup(r, allow_stop=True) == "stop":
                break

    # ================= Cleaner tab =================
    def build_clean_tab(self, f):
        pad = {"padx": self.px(10), "pady": self.px(4)}
        admin_txt = ("Running as Administrator" if is_admin() else
                     "Not running as Administrator: some Windows Temp files will be skipped "
                     "(that is normal).")
        ttk.Label(f, text=admin_txt, foreground="#555").pack(anchor="w", **pad)

        box = ttk.LabelFrame(f, text=" What to clean ")
        box.pack(fill="x", **pad)
        self.v_user = tk.BooleanVar(value=True)
        self.v_win = tk.BooleanVar(value=True)
        self.v_bin = tk.BooleanVar(value=False)
        self.v_browser = tk.BooleanVar(value=False)
        self.v_old = tk.BooleanVar(value=True)
        ttk.Checkbutton(box, text="My temp folder  (%TEMP%)", variable=self.v_user).pack(anchor="w", padx=8)
        ttk.Checkbutton(box, text=r"Windows temp folder  (C:\Windows\Temp)", variable=self.v_win).pack(anchor="w", padx=8)
        ttk.Checkbutton(box, text="Recycle Bin  (deleted files cannot be restored after this)",
                        variable=self.v_bin).pack(anchor="w", padx=8)
        ttk.Checkbutton(box, text="Browser cache  (Chrome, Edge, Firefox; close the browsers first)",
                        variable=self.v_browser).pack(anchor="w", padx=8)
        ttk.Separator(box).pack(fill="x", padx=8, pady=4)
        ttk.Checkbutton(box, text="Safe mode: only files older than 24 hours (recommended)",
                        variable=self.v_old).pack(anchor="w", padx=8, pady=(0, 6))

        btns = ttk.Frame(f)
        btns.pack(fill="x", **pad)
        self.b_scan = ttk.Button(btns, text="1.  Scan", style="Big.TButton", command=self.on_scan)
        self.b_scan.pack(side="left")
        self.b_delete = ttk.Button(btns, text="2.  Delete", style="Big.TButton",
                                   command=self.on_delete, state="disabled")
        self.b_delete.pack(side="left", padx=8)
        ttk.Button(btns, text="Close", command=self.destroy).pack(side="right")

        # result cards
        cards = tk.Frame(f, bg=BG)
        cards.pack(fill="x", **pad)
        self.clean_cards = {}
        for i, (key, title) in enumerate((("found", "FOUND TO CLEAN"), ("freed", "SPACE FREED"),
                                          ("skipped", "SKIPPED (IN USE)"))):
            cards.grid_columnconfigure(i, weight=1, uniform="c")
            c = self.card(cards)
            c.grid(row=0, column=i, sticky="nsew", padx=self.px(4), pady=self.px(4))
            tk.Label(c, text=title, bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(
                anchor="w", padx=self.px(10), pady=(self.px(6), 0))
            v = tk.Label(c, text="--", bg=CARD, fg=GREY, font=("Segoe UI", 16, "bold"))
            v.pack(anchor="w", padx=self.px(10), pady=(0, self.px(6)))
            self.clean_cards[key] = v

        self.progress = ttk.Progressbar(f, mode="determinate")
        self.progress.pack(fill="x", padx=self.px(10))
        self.log = tk.Text(f, height=12, wrap="word", font=("Consolas", 10))
        self.log.pack(fill="both", expand=True, **pad)
        self.write("Tick what you want to clean and click 1. Scan.\n"
                   "Nothing is deleted until you click 2. Delete and confirm.\n")
        for v in (self.v_user, self.v_win, self.v_bin, self.v_browser, self.v_old):
            v.trace_add("write", lambda *_: self.invalidate())

    def write(self, text):
        self.log.insert("end", text)
        self.log.see("end")

    def safe_write(self, text):
        self.after(0, self.write, text)

    def invalidate(self):
        if self.scan_result is not None and not self.busy:
            self.scan_result = None
            self.b_delete.config(state="disabled")
            self.clean_cards["found"].config(text="--", fg=GREY)
            self.write("\nOptions changed. Please scan again.\n")

    def set_busy(self, flag):
        self.busy = flag
        self.b_scan.config(state="disabled" if flag else "normal")
        if flag:
            self.b_delete.config(state="disabled")
            self.progress.config(mode="indeterminate")
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.config(mode="determinate", value=0)

    def selected_groups(self):
        groups = []
        if self.v_user.get():
            groups.append(("My temp folder", user_temp_dirs()))
        if self.v_win.get():
            groups.append(("Windows temp folder", windows_temp_dirs()))
        if self.v_browser.get():
            groups.append(("Browser cache", browser_cache_dirs()))
        return groups

    def on_scan(self):
        if self.busy:
            return
        if not (self.v_user.get() or self.v_win.get() or self.v_bin.get() or self.v_browser.get()):
            messagebox.showinfo(APP_TITLE, "Please tick at least one location.")
            return
        self.log.delete("1.0", "end")
        for v in self.clean_cards.values():
            v.config(text="--", fg=GREY)
        self.set_busy(True)
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self):
        min_age = 24 * 3600 if self.v_old.get() else 0
        result, total_n, total_b = {}, 0, 0
        self.safe_write("Scanning...\n\n")
        for label, roots in self.selected_groups():
            g_files, g_n, g_b, g_unread = [], 0, 0, 0
            for root in roots:
                files, unread = scan_folder(root, min_age)
                g_files.append((root, files))
                g_n += len(files)
                g_b += sum(s for _, s in files)
                g_unread += unread
            result[label] = g_files
            total_n += g_n
            total_b += g_b
            extra = f"   ({g_unread} items could not be read)" if g_unread else ""
            where = "; ".join(roots) if roots else "not found on this PC"
            self.safe_write(f"{label}: {g_n:,} files, {human(g_b)}{extra}\n   {where}\n")
        if self.v_bin.get():
            n, b = recycle_bin_info()
            result["Recycle Bin"] = (n, b)
            total_n += n
            total_b += b
            self.safe_write(f"Recycle Bin: {n:,} items, {human(b)}\n")
        self.safe_write(f"\nTOTAL found: {total_n:,} files, {human(total_b)}\n"
                        "Click 2. Delete to remove them.\n")
        self.after(0, self._scan_done, result, total_n, total_b)

    def _scan_done(self, result, n, b):
        self.set_busy(False)
        self.scan_result = (result, n, b)
        self.b_delete.config(state="normal" if n else "disabled")
        self.clean_cards["found"].config(text=f"{short_size(b)}  ({n:,} files)",
                                         fg=STATUS_STYLE[WATCH][1] if n else STATUS_STYLE[OK][1])
        if not n:
            self.write("Nothing to clean.\n")

    def on_delete(self):
        if not self.scan_result or self.busy:
            return
        result, n, b = self.scan_result
        msg = (f"Delete {n:,} files ({human(b)})?\n\n"
               "Files that are in use will be skipped.\n"
               "This cannot be undone.")
        if "Recycle Bin" in result:
            msg += "\n\nThe Recycle Bin will also be emptied."
        if not messagebox.askyesno(APP_TITLE, msg, icon="warning"):
            return
        self.set_busy(True)
        threading.Thread(target=self._delete_worker, args=(result,), daemon=True).start()

    def _delete_worker(self, result):
        t_del = t_skip = t_freed = 0
        self.safe_write("\nDeleting...\n\n")
        for label, groups in result.items():
            if label == "Recycle Bin":
                continue
            d = s = fr = 0
            for root, files in groups:
                dd, ss, ff = delete_files(root, files, self.safe_write)
                d, s, fr = d + dd, s + ss, fr + ff
            self.safe_write(f"{label}: deleted {d:,}, skipped {s:,}, freed {human(fr)}\n")
            t_del, t_skip, t_freed = t_del + d, t_skip + s, t_freed + fr
        if "Recycle Bin" in result:
            n, b = result["Recycle Bin"]
            if empty_recycle_bin():
                self.safe_write(f"Recycle Bin: emptied ({n:,} items, {human(b)})\n")
                t_del, t_freed = t_del + n, t_freed + b
            else:
                self.safe_write("Recycle Bin: could not be emptied\n")
                t_skip += n
        self.safe_write(f"\nDONE\n  Files deleted : {t_del:,}\n  Files skipped : {t_skip:,}"
                        f"  (in use or need admin rights)\n  Space freed   : {human(t_freed)}\n")
        self.after(0, self._delete_done, t_del, t_skip, t_freed)

    def _delete_done(self, d, s, f):
        self.set_busy(False)
        self.scan_result = None
        self.b_delete.config(state="disabled")
        self.clean_cards["freed"].config(text=short_size(f), fg=STATUS_STYLE[OK][1])
        self.clean_cards["skipped"].config(text=f"{s:,} files", fg=MUTED)
        messagebox.showinfo(APP_TITLE, f"Cleaning finished.\n\nDeleted: {d:,}\nSkipped: {s:,}\n"
                                       f"Space freed: {human(f)}")


def main():
    if is_windows():
        try:  # sharp text on high-resolution screens
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
        try:  # own taskbar icon instead of the Python one
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CARohitRanade.PCHealthCleaner")
        except Exception:
            pass
    try:
        prune_reports()  # reports older than 7 days go automatically
    except Exception:
        pass
    app = App(health_mode="--health" in sys.argv)
    if "--startup" in sys.argv:  # open straight on the Startup programs tab
        app.after(600, lambda: app.tabs.select(app.tab_startup))
    app.mainloop()


if __name__ == "__main__":
    main()

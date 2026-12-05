"""Application/website classification and privacy-safe window-title handling."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Optional

from .database import Database

# exe -> (display name, default category)
KNOWN_APPS: dict[str, tuple[str, str]] = {
    "chrome.exe": ("Google Chrome", "Neutral"),
    "msedge.exe": ("Microsoft Edge", "Neutral"),
    "firefox.exe": ("Mozilla Firefox", "Neutral"),
    "brave.exe": ("Brave", "Neutral"),
    "opera.exe": ("Opera", "Neutral"),
    "vivaldi.exe": ("Vivaldi", "Neutral"),
    "arc.exe": ("Arc", "Neutral"),
    "excel.exe": ("Microsoft Excel", "Productive"),
    "winword.exe": ("Microsoft Word", "Productive"),
    "powerpnt.exe": ("Microsoft PowerPoint", "Productive"),
    "outlook.exe": ("Microsoft Outlook", "Communication"),
    "olk.exe": ("Outlook (new)", "Communication"),
    "onenote.exe": ("Microsoft OneNote", "Productive"),
    "msaccess.exe": ("Microsoft Access", "Productive"),
    "ms-teams.exe": ("Microsoft Teams", "Communication"),
    "teams.exe": ("Microsoft Teams", "Communication"),
    "slack.exe": ("Slack", "Communication"),
    "zoom.exe": ("Zoom", "Communication"),
    "whatsapp.exe": ("WhatsApp", "Communication"),
    "telegram.exe": ("Telegram", "Communication"),
    "acrobat.exe": ("Adobe Acrobat", "Productive"),
    "acrord32.exe": ("Adobe Acrobat Reader", "Productive"),
    "code.exe": ("Visual Studio Code", "Productive"),
    "devenv.exe": ("Visual Studio", "Productive"),
    "pycharm64.exe": ("PyCharm", "Productive"),
    "python.exe": ("Python", "Productive"),
    "pythonw.exe": ("Python / IDLE", "Productive"),
    "idle.exe": ("Python IDLE", "Productive"),
    "jupyter-lab.exe": ("JupyterLab", "Productive"),
    "windowsterminal.exe": ("Windows Terminal", "Productive"),
    "cmd.exe": ("Command Prompt", "Productive"),
    "powershell.exe": ("PowerShell", "Productive"),
    "chatgpt.exe": ("ChatGPT", "Productive"),
    "claude.exe": ("Claude", "Productive"),
    "notion.exe": ("Notion", "Productive"),
    "obsidian.exe": ("Obsidian", "Productive"),
    "figma.exe": ("Figma", "Productive"),
    "tally.exe": ("TallyPrime", "Productive"),
    "tallyprime.exe": ("TallyPrime", "Productive"),
    "quickbooks.exe": ("QuickBooks", "Productive"),
    "powerbi.exe": ("Power BI", "Productive"),
    "pbidesktop.exe": ("Power BI Desktop", "Productive"),
    "explorer.exe": ("File Explorer", "Neutral"),
    "systemsettings.exe": ("Settings", "Neutral"),
    "calculatorapp.exe": ("Calculator", "Neutral"),
    "calc.exe": ("Calculator", "Neutral"),
    "notepad.exe": ("Notepad", "Neutral"),
    "taskmgr.exe": ("Task Manager", "Neutral"),
    "snippingtool.exe": ("Snipping Tool", "Neutral"),
    "spotify.exe": ("Spotify", "Entertainment"),
    "vlc.exe": ("VLC Media Player", "Entertainment"),
    "steam.exe": ("Steam", "Entertainment"),
    "epicgameslauncher.exe": ("Epic Games", "Entertainment"),
    "discord.exe": ("Discord", "Entertainment"),
    "netflix.exe": ("Netflix", "Entertainment"),
    "riotclientservices.exe": ("Riot Client", "Entertainment"),
    "valorant.exe": ("VALORANT", "Entertainment"),
    "minecraft.exe": ("Minecraft", "Entertainment"),
    "robloxplayerbeta.exe": ("Roblox", "Entertainment"),
}

BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
            "vivaldi.exe", "arc.exe", "iexplore.exe"}

# Processes that are not real user activity
IGNORED_EXES = {"lockapp.exe", "logonui.exe", "workpulse.exe", "searchhost.exe",
                "shellexperiencehost.exe", "startmenuexperiencehost.exe"}

_BROWSER_SUFFIX = re.compile(
    r"\s+[-–—]\s+(Google Chrome|Microsoft\u200b? ?Edge|Mozilla Firefox|Firefox|Brave|Opera|Vivaldi|Arc)\s*$", re.I)
_PROFILE_SUFFIX = re.compile(r"\s+[-–—]\s+(Profile \d+|Personal|Work|Default)\s*$", re.I)
_MORE_PAGES = re.compile(r"\s+and \d+ more pages?\s*$", re.I)

# (pattern, domain, category, sensitive) - sensitive => window title never stored
SITE_RULES: list[tuple[str, str, str, bool]] = [
    (r"\bchatgpt\b|chat\.openai", "chatgpt.com", "Productive", True),
    (r"\bclaude\b", "claude.ai", "Productive", True),
    (r"\bgemini\b", "gemini.google.com", "Productive", True),
    (r"\bperplexity\b", "perplexity.ai", "Productive", True),
    (r"\bcopilot\b", "copilot.microsoft.com", "Productive", True),
    (r"\bgmail\b", "mail.google.com", "Communication", True),
    (r"outlook\b.*\b(mail|calendar)|outlook\.(office|live)", "outlook.office.com", "Communication", True),
    (r"\bwhatsapp\b", "web.whatsapp.com", "Communication", True),
    (r"\bmessenger\b", "messenger.com", "Communication", True),
    (r"\bgoogle docs\b", "docs.google.com", "Productive", False),
    (r"\bgoogle sheets\b", "sheets.google.com", "Productive", False),
    (r"\bgoogle slides\b", "slides.google.com", "Productive", False),
    (r"\bgoogle drive\b", "drive.google.com", "Productive", False),
    (r"\bgithub\b", "github.com", "Productive", False),
    (r"stack overflow", "stackoverflow.com", "Productive", False),
    (r"\bnotion\b", "notion.so", "Productive", False),
    (r"\bcanva\b", "canva.com", "Productive", False),
    (r"\blinkedin\b", "linkedin.com", "Neutral", False),
    (r"\bwikipedia\b", "wikipedia.org", "Learning", False),
    (r"\bcoursera\b", "coursera.org", "Learning", False),
    (r"\budemy\b", "udemy.com", "Learning", False),
    (r"\byoutube\b", "youtube.com", "Entertainment", False),
    (r"\bnetflix\b", "netflix.com", "Entertainment", False),
    (r"prime video", "primevideo.com", "Entertainment", False),
    (r"\bhotstar\b|jiohotstar", "hotstar.com", "Entertainment", False),
    (r"\binstagram\b", "instagram.com", "Entertainment", True),
    (r"\bfacebook\b", "facebook.com", "Entertainment", True),
    (r"\breddit\b", "reddit.com", "Entertainment", False),
    (r"\btwitch\b", "twitch.tv", "Entertainment", False),
    (r"/ x$|\btwitter\b", "x.com", "Entertainment", True),
    (r"\bspotify\b", "open.spotify.com", "Entertainment", False),
    (r"\bamazon\b", "amazon.in", "Neutral", False),
    (r"\bflipkart\b", "flipkart.com", "Neutral", False),
]
_SITE_RULES_C = [(re.compile(p, re.I), d, c, s) for p, d, c, s in SITE_RULES]
_DOMAIN_IN_TITLE = re.compile(r"\b((?:[a-z0-9-]+\.)+(?:com|org|net|io|ai|in|co|dev|app|gov|edu|so|tv))\b", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PRIVATE_MARKERS = re.compile(r"InPrivate|Incognito|Private Browsing", re.I)
_SENSITIVE_WORDS = re.compile(r"password|sign[ -]?in|log[ -]?in|bank|net ?banking|otp|2fa|verify", re.I)
SENSITIVE_DOMAINS = {d for _, d, _, s in SITE_RULES if s}


# keyword -> category, used to guess a category for apps WorkPulse has never seen
SUGGEST_RULES: list[tuple[str, str]] = [
    (r"office|excel|word|powerpnt|onenote|acrobat|pdf|tally|sap|erp|quickbooks|zoho|busy|marg", "Productive"),
    (r"game|steam|epic|riot|battle\.?net|ubisoft|origin|xbox|minecraft|roblox|valorant|fortnite|league", "Entertainment"),
    (r"player|vlc|media ?player|netflix|prime ?video|spotify|music|tv\b|video|movie|twitch", "Entertainment"),
    (r"teams|zoom|webex|skype|slack|discord|whatsapp|telegram|signal|outlook|mail|thunderbird", "Communication"),
    (r"code|studio|idea|pycharm|eclipse|netbeans|sublime|notepad\+\+|vim|git|terminal|powershell|sql|"
     r"postman|docker|python|java|node|jupyter|rstudio|matlab|autocad|solidworks|revit|figma|photoshop|"
     r"illustrator|premiere|blender|canva|power ?bi|tableau", "Productive"),
    (r"learn|course|udemy|coursera|kindle|reader|dictionary", "Learning"),
]
_SUGGEST_C = [(re.compile(p, re.I), c) for p, c in SUGGEST_RULES]


def suggest_category(exe: str, display: str = "", path: str = "") -> str:
    text = f"{exe} {display} {path}"
    for rx, cat in _SUGGEST_C:
        if rx.search(text):
            return cat
    return "Neutral"


@dataclass
class Resolved:
    title: Optional[str]     # title safe to store (None if not stored)
    site: Optional[str]      # domain if identifiable


def normalize_domain(domain: str) -> str:
    d = domain.strip().lower()
    d = re.sub(r"^https?://", "", d).split("/")[0].split(":")[0]
    return d[4:] if d.startswith("www.") else d


def strip_browser_suffix(title: str) -> str:
    t = _BROWSER_SUFFIX.sub("", title)
    t = _PROFILE_SUFFIX.sub("", t)
    return _MORE_PAGES.sub("", t).strip()


def detect_site(title: str) -> tuple[Optional[str], bool]:
    """Return (domain, sensitive) guessed from a browser window title."""
    page = strip_browser_suffix(title)
    for rx, domain, _cat, sensitive in _SITE_RULES_C:
        if rx.search(page):
            return domain, sensitive
    m = _DOMAIN_IN_TITLE.search(page)
    if m:
        dom = normalize_domain(m.group(1))
        return dom, dom in SENSITIVE_DOMAINS
    return None, False


def sanitize_title(title: str) -> str:
    title = _EMAIL.sub("[email]", title)
    return title[:200]


def resolve_window(exe: str, title: str, collect_titles: bool, detect_sites: bool,
                   bridge_domain: Optional[str] = None) -> Resolved:
    """Turn raw foreground metadata into what is safe to store."""
    title = title or ""
    if _PRIVATE_MARKERS.search(title):
        return Resolved(title="Private window" if collect_titles else None, site=None)
    site, sensitive = None, False
    if exe in BROWSERS and detect_sites:
        if bridge_domain:
            site = normalize_domain(bridge_domain)
            sensitive = site in SENSITIVE_DOMAINS
        else:
            site, sensitive = detect_site(title)
    stored: Optional[str] = None
    if collect_titles and title:
        if sensitive or _SENSITIVE_WORDS.search(title):
            stored = site or "Protected page"
        elif exe in BROWSERS:
            stored = sanitize_title(strip_browser_suffix(title))
        else:
            stored = sanitize_title(title)
    return Resolved(title=stored, site=site)


def default_site_category(domain: str) -> Optional[str]:
    for _rx, d, cat, _s in _SITE_RULES_C:
        if d == domain:
            return cat
    return None


def document_name(app_name: str, title: Optional[str]) -> Optional[str]:
    """'Budget 2026.xlsx - Excel' -> 'Budget 2026.xlsx' (high-level activity label)."""
    if not title:
        return None
    parts = re.split(r"\s+[-–—|]\s+", title)
    if len(parts) > 1:
        return parts[0].strip() or None
    return title.strip() or None


class Classifier:
    """Looks up / caches categories for applications and websites."""

    def __init__(self, db: Database):
        self.db = db
        self._app_cache: dict[str, tuple[str, str, bool]] = {}
        self._site_cache: dict[str, str] = {}
        self._kinds: dict[str, str] = {}
        self.version = 0
        self.refresh()

    def refresh(self) -> None:
        self.version += 1
        self._app_cache.clear()
        self._site_cache.clear()
        self._kinds = {r["name"]: r["kind"] for r in
                       self.db.query("SELECT name, kind FROM application_categories")}

    def kind_of(self, category: str) -> str:
        return self._kinds.get(category, "neutral")

    def categories(self) -> list[dict]:
        return self.db.query("SELECT * FROM application_categories ORDER BY builtin DESC, name")

    def ensure_app(self, exe: str, display_hint: str, exe_path: str, now: float) -> tuple[int, str, str, bool]:
        """Insert/refresh an application row. Returns (id, display_name, category, excluded)."""
        row = self.db.query_one("SELECT id, display_name, category, excluded FROM applications WHERE exe=?", (exe,))
        if row:
            self.db.execute("UPDATE applications SET last_seen=? WHERE id=?", (now, row["id"]))
            return row["id"], row["display_name"], row["category"], bool(row["excluded"])
        known = KNOWN_APPS.get(exe)
        display = known[0] if known else (display_hint or exe)
        category = known[1] if known else suggest_category(exe, display, exe_path)
        cur = self.db.execute(
            "INSERT INTO applications(exe, display_name, exe_path, category, excluded, first_seen, last_seen) "
            "VALUES (?,?,?,?,0,?,?)", (exe, display, exe_path, category, now, now))
        return int(cur.lastrowid), display, category, False

    def site_category(self, domain: str) -> Optional[str]:
        if domain in self._site_cache:
            return self._site_cache[domain]
        cat = self.db.scalar("SELECT category FROM site_categories WHERE domain=?", (domain,))
        if cat is None:
            cat = default_site_category(domain)
        if cat:
            self._site_cache[domain] = cat
        return cat

    def set_app_category(self, exe: str, category: str, apply_history: bool = True) -> None:
        with self.db.transaction() as c:
            c.execute("UPDATE applications SET category=? WHERE exe=?", (category, exe))
            if apply_history:
                c.execute("UPDATE activity_sessions SET category=? WHERE exe=?", (category, exe))
                c.execute("UPDATE activity_segments SET category=? WHERE exe=? AND site IS NULL",
                          (category, exe))
        self.db.audit("category_changed", f"app {exe} -> {category}")
        self.refresh()

    def set_site_category(self, domain: str, category: str, apply_history: bool = True) -> None:
        domain = normalize_domain(domain)
        with self.db.transaction() as c:
            c.execute("INSERT INTO site_categories(domain, category, updated_ts) VALUES(?,?,?) "
                      "ON CONFLICT(domain) DO UPDATE SET category=excluded.category, updated_ts=excluded.updated_ts",
                      (domain, category, time.time()))
            if apply_history:
                c.execute("UPDATE activity_segments SET category=? WHERE site=?", (category, domain))
        self.db.audit("category_changed", f"site {domain} -> {category}")
        self.refresh()

    def set_app_excluded(self, exe: str, excluded: bool) -> None:
        self.db.execute("UPDATE applications SET excluded=? WHERE exe=?", (1 if excluded else 0, exe))
        self.refresh()

    def rename_app(self, exe: str, name: str) -> None:
        self.db.execute("UPDATE applications SET display_name=? WHERE exe=?", (name, exe))
        self.refresh()

    def add_category(self, name: str, kind: str, color: str) -> None:
        self.db.execute("INSERT INTO application_categories(name, kind, color, builtin, created_ts) "
                        "VALUES (?,?,?,0,?)", (name.strip(), kind, color, time.time()))
        self.refresh()

    def delete_category(self, name: str) -> None:
        row = self.db.query_one("SELECT builtin FROM application_categories WHERE name=?", (name,))
        if not row or row["builtin"]:
            raise ValueError("Built-in categories cannot be deleted.")
        with self.db.transaction() as c:
            for table in ("applications", "activity_sessions", "activity_segments"):
                c.execute(f"UPDATE {table} SET category='Neutral' WHERE category=?", (name,))
            c.execute("UPDATE site_categories SET category='Neutral' WHERE category=?", (name,))
            c.execute("DELETE FROM application_categories WHERE name=?", (name,))
        self.refresh()

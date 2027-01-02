"""MSME Compliance Desk - understands the Ask box. Works offline, by looking for known words.

You do not need to open this file. Run app.py.
"""
import re

from md_db import year_choices

EXAMPLES = ["give me MSME-1 download", "tax audit report", "interest working in PDF", "how much is disallowed", "what is overdue", "section 22 note 2025-26",
            "ageing in Excel", "dues of (vendor name)", "do the filings agree", "download all", "lock the year", "pay first list", "dashboard", "remind the client"]
# The first line that fits is used, so the narrower words come first.
REPORT_WORDS = [
    ("agree", r"agree(?!ment)|tally with each|filings|reconcil"), ("clause26", r"clause 26|utility|csv"), ("msme1", r"msme ?1\b|msme form|form 1\b|form msme|\bmca\b|half year"),
    ("s22", r"section 22|sec 22|disclosure|note for|notes to account"), ("confirm", r"confirmation|vendor letter|letters? to (the )?(vendor|supplier)"), ("mrl", r"representation|\bmrl\b|rep letter|management letter"),
    ("ageing", r"age?ing|schedule (iii|3)|payables"), ("interest", r"interest|journal"), ("tax", r"deferred|advance tax|tax effect|estimated tax"),
    ("vendors", r"evidence|udyam|vendor status|vendor (report|list)|certificates?"), ("register", r"register|year to year|carried forward|brought forward|allowed later"), 
    ("exceptions", r"assumption|exception"), ("audit", r"tax audit|3cd|form 26|clause|observation|audit|tax working|disallow")]
PAGE_WORDS = [("Dues", r"pay first|dues|due in|due this|to pay|what if"), ("Problems", r"problem|error|missing"), ("Compare with Tally", r"bills payable|compare"), ("Payments", r"payment|matching"),
              ("Add files", r"add file|import|load|day ?book"), ("Vendors", r"vendor|supplier"), ("Bills", r"\bbills?\b"), ("Reports", r"report|download"), ("Tax result", r"result|tax"), ("Home", r"home|start")]


def _clean(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text.lower())).strip()


def _year(text, fy):
    """A year such as 2025-26, 25-26, AY 2026-27 or 'last year'."""
    m = re.search(r"\b(ay\s*|assessment year\s*)?(?:20)?(\d\d)\s*[-/]\s*(?:20)?(\d\d)\b", text.lower())
    if m and int(m.group(3)) == (int(m.group(2)) + 1) % 100:
        y = 2000 + int(m.group(2)) - (1 if m.group(1) else 0)
        return f"{y}-{str(y + 1)[2:]}"
    if re.search(r"\b(last|previous) year", text.lower()):
        return f"{int(fy[:4]) - 1}-{fy[2:4]}"
    return fy


def understand(text, fy, vendors=(), upto=None):
    """Returns a dict: what = 'report', 'page', 'answer', 'all', 'lock', 'vendor' or 'unknown'."""
    q = _clean(text)
    year = _year(text, fy)
    out = dict(what="unknown", fy=year if year in year_choices() else fy)
    if not q:
        return out
    for page, words in (("Reminders", r"remind|whats ?app|\be ?mail\b|draft"), ("Dashboard", r"dashboard|overview|chart|graph"), ("Add files", r"template")):
        if re.search(words, q):
            return dict(out, what="page", page=page)
    save = bool(re.search(r"download|save|give|export|print|send|excel|pdf|word|docx|xlsx|csv|zip|file\b|get me", q))
    kind = "pdf" if "pdf" in q else "docx" if re.search(r"\bword\b|docx", q) else "xlsx" if re.search(r"excel|xlsx|spreadsheet", q) else None
    if re.search(r"(download|save|give|export|zip).*\b(all|everything|every report)\b|\ball reports\b|\bzip\b", q):
        return dict(out, what="all")
    if re.search(r"\b(un)?lock\b|finali[sz]e", q):
        return dict(out, what="lock")
    if re.search(r"how much|what is|what s|how many|total|amount", q) and not save:
        for key, words in (("overdue", r"overdue|late|pending payment"), ("interest", r"interest"), ("allowed", r"\ballowed|allowable|claim"), ("risk", r"risk"), ("disallowed", r"disallow|43b|37 2")):
            if re.search(words, q):
                return dict(out, what="answer", key=key)
    name = _vendor(q, vendors)
    if name:
        return dict(out, what="vendor", vendor=name)
    for key, words in REPORT_WORDS:
        if re.search(words, q):
            if key == "msme1":
                key = f"msme1_{_half(q, out['fy'], upto)}"
                kind = kind if kind == "pdf" or "working" in q else "mca" if save else None
            return dict(out, what="report", key=key, kind=kind, save=save)
    for page, words in PAGE_WORDS:
        if re.search(words, q):
            return dict(out, what="page", page=page)
    return out


def _half(q, fy, upto):
    if re.search(r"\b(april|apr|sept?|september|first|h1|1st|oct 31|31 oct)\b", q):
        return 1
    if re.search(r"\b(march|mar|october|oct|second|h2|2nd)\b", q):
        return 2
    return 2 if upto and upto >= f"{int(fy[:4]) + 1}-03-31" else 1       # the last half-year that is complete


def _vendor(q, vendors):
    """A vendor whose name, or its first word if no other vendor shares it, is in the question."""
    for v in sorted(vendors, key=len, reverse=True):
        if len(_clean(v)) > 3 and re.search(rf"\b{re.escape(_clean(v))}\b", q):
            return v
    firsts = {}
    for v in vendors:
        w = _clean(v).split(" ")[0]
        firsts.setdefault(w, []).append(v)
    for w in q.split(" "):
        if len(w) >= 4 and w in firsts and w not in {"vendor", "interest", "audit", "section", "report", "register", "schedule", "form", "national", "india", "indian", "msme"}:
            return min(firsts[w], key=len)
    return None



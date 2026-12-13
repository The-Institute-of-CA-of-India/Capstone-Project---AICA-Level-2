# ============================================================================
#  GST RETURN FILING TRACKER  —  desktop version of "GST Practice Helper"
#  Author: CA Vipin Jain (FCA, LLB) — V. Rawal & Co., Chartered Accountants, New Delhi
#  Capstone project — ICAI AI Training (Level 2)
#
#  • Segregates clients into Monthly, Quarterly (QRMP) and Composition dealers
#  • Tracks GSTR-1 / GSTR-3B (monthly & QRMP) and CMP-08 / GSTR-4 (composition)
#    for every month / quarter / year with DATE OF FILING
#  • Highlights returns near the due date and still not filed / overdue
#  • Portal Check (public Search Taxpayer, no login): the GSTIN is filled in,
#    you type only the captcha and press Enter; the program then reads the
#    client's name, location, GSTIN status, return type and filing dates.
#    (An "after login" mode is also available.)
#  • Excel report, backup / restore (compatible with the Chrome extension)
#
#  Run:  open in IDLE and press F5   (or:  python GST_Return_Tracker.py)
#  First run installs PyQt5, openpyxl and playwright automatically.
# ============================================================================
import subprocess, sys, importlib


def _ensure(module, package):
    try:
        importlib.import_module(module)
    except ImportError:
        print(f"Installing {package} (first run only) ...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", package])


for _m, _p in (("PyQt5", "PyQt5"), ("openpyxl", "openpyxl"), ("playwright", "playwright")):
    _ensure(_m, _p)

# ============================================================================
#  ENGINE  (periods, due dates, status, portal-table parsing, data store)
#  Same data format as the "GST Practice Helper" Chrome extension backup.
# ============================================================================
import json, os, re, shutil
from datetime import date

RETURNS = ["GSTR1", "GSTR3B", "CMP08", "GSTR4"]
REGULAR_RETURNS = ["GSTR1", "GSTR3B"]          # monthly and QRMP filers
COMPOSITION_RETURNS = ["CMP08", "GSTR4"]       # composition dealers
RET_LABEL = {"GSTR1": "GSTR-1", "GSTR3B": "GSTR-3B", "CMP08": "CMP-08", "GSTR4": "GSTR-4"}
RET_SHORT = {"GSTR1": "R1", "GSTR3B": "3B", "CMP08": "CMP", "GSTR4": "R4"}
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
QUARTER_NAMES = {6: "Apr-Jun", 9: "Jul-Sep", 12: "Oct-Dec", 3: "Jan-Mar"}
FREQ_LABEL = {"M": "Monthly", "Q": "Quarterly (QRMP)", "C": "Composition", "": "Not set"}
FREQ_SHORT = {"M": "Monthly", "Q": "Quarterly", "C": "Composition", "": "Frequency not set"}

# QRMP GSTR-3B: 22nd for these state codes, 24th for all others
GROUP_A_STATES = {"22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37"}
DEFAULT_OVERRIDES = [
    {"ret": "GSTR3B", "period": "2026-03", "applies": "M", "date": "2026-04-21", "note": "N/N 01/2026-CT dt 21.04.2026"}
]
DEFAULT_SETTINGS = {"warnDays": 5, "trackFrom": ""}

STATE_CODES = {
    "01": "Jammu & Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand",
    "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
    "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya",
    "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh",
    "24": "Gujarat", "25": "Daman & Diu (old)", "26": "DNH and Daman & Diu", "27": "Maharashtra", "28": "Andhra Pradesh (old)",
    "29": "Karnataka", "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman & Nicobar", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh", "97": "Other Territory",
    "99": "Centre Jurisdiction",
}
GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


# ---------- GSTIN check ----------
def gstin_check_char(first14):
    total = 0
    for i, ch in enumerate(first14):
        v = GST_CHARS.find(ch)
        if v < 0:
            return None
        p = v * ((i % 2) + 1)
        total += p // 36 + p % 36
    return GST_CHARS[(36 - total % 36) % 36]


def validate_gstin(g):
    g = re.sub(r"\s+", "", str(g or "")).upper()
    if len(g) != 15 or not re.fullmatch(r"[0-9]{2}[A-Z0-9]{13}", g):
        return False, "Must be 15 characters"
    if g[:2] not in STATE_CODES:
        return False, "Unknown state code"
    exp = gstin_check_char(g[:14])
    if exp != g[14]:
        return False, f"Check digit should be {exp}"
    return True, "OK"


# ---------- dates & periods (dates are 'YYYY-MM-DD', periods 'YYYY-MM') ----------
def today_str():
    return date.today().isoformat()


def ymd(y, m, d):
    return f"{y:04d}-{m:02d}-{d:02d}"


def days_between(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def add_years(d, n):
    y, m, dd = map(int, d.split("-"))
    if m == 2 and dd == 29:
        dd = 28
    return ymd(y + n, m, dd)


def fmt_date(s):
    if not s:
        return ""
    y, m, d = s.split("-")
    return f"{d}/{m}/{y}"


def key_parts(k):
    y, m = k.split("-")
    return int(y), int(m)


def next_month(k):
    y, m = key_parts(k)
    m += 1
    if m > 12:
        m, y = 1, y + 1
    return y, m


def fy_of_key(k):
    y, m = key_parts(k)
    return y if m >= 4 else y - 1


def fy_label(fy):
    return f"{fy}-{str(fy + 1)[2:]}"


def fy_months(fy):
    out = []
    for i in range(12):
        m = ((3 + i) % 12) + 1
        out.append(f"{fy if m >= 4 else fy + 1}-{m:02d}")
    return out


def is_quarter_end(k):
    return key_parts(k)[1] in (3, 6, 9, 12)


def quarter_id(k):
    _, m = key_parts(k)
    q = (m - 4) // 3 + 1 if m >= 4 else 4
    return f"{fy_label(fy_of_key(k))}-Q{q}"


def period_label(k, freq="", ret=None):
    y, m = key_parts(k)
    if ret == "GSTR4":
        return f"FY {fy_label(fy_of_key(k))} (annual)"
    if freq in ("Q", "C") and m in QUARTER_NAMES:
        return f"{QUARTER_NAMES[m]} {y}"
    return f"{MONTH_NAMES[m - 1]} {y}"


def current_fy():
    return fy_of_key(today_str()[:7])


def months_from(start, end):
    out, k = [], start
    for _ in range(72):
        if k > end:
            break
        out.append(k)
        y, m = next_month(k)
        k = f"{y}-{m:02d}"
    return out


# ---------- client helpers ----------
def state_group(c):
    return c.get("group") or ("A" if str(c.get("gstin", ""))[:2] in GROUP_A_STATES else "B")


def eff_freq(c, k):
    return (c.get("qfreq") or {}).get(quarter_id(k)) or c.get("freq") or ""


def track_from(data):
    t = (data.get("settings") or {}).get("trackFrom")
    return t or f"{current_fy()}-04"


def due_date(c, ret, k, overrides):
    freq = eff_freq(c, k)
    if not freq:
        return None
    y, m = key_parts(k)
    ny, nm = next_month(k)
    grp = state_group(c)
    # which returns apply to this client and period
    if freq == "C":
        if ret == "CMP08" and is_quarter_end(k):
            default = ymd(ny, nm, 18)                                   # CMP-08: 18th after the quarter
        elif ret == "GSTR4" and m == 3:
            default = ymd(y, 6, 30) if k >= "2025-03" else ymd(y, 4, 30)  # GSTR-4: 30 June (30 April up to FY 2023-24)
        else:
            return None
    else:
        if ret not in REGULAR_RETURNS:
            return None
        if freq == "Q" and not is_quarter_end(k):
            return None
        if ret == "GSTR1":
            day = 13 if freq == "Q" else 11
        else:
            day = (22 if grp == "A" else 24) if freq == "Q" else 20
        default = ymd(ny, nm, day)
    for o in overrides or []:
        if o.get("ret") == ret and o.get("period") == k and o.get("date"):
            a = o.get("applies", "ALL")
            if a == "ALL" or a == freq or (a == "QA" and freq == "Q" and grp == "A") or (a == "QB" and freq == "Q" and grp == "B"):
                return o["date"]
    return default


SEQUENTIAL_FROM = "2022-10"  # sec 37(4) / 39(10): GSTR-1 and GSTR-3B can be filed only in sequence


def sequentially_filed(data, gstin, ret, k):
    """True when a LATER return proves this one was filed: the portal allows GSTR-1 only after the previous
    GSTR-1, and GSTR-3B only after the previous GSTR-3B and the same period's GSTR-1 (from Oct 2022).
    The public Search Taxpayer table shows only the latest 10 returns of a year, so April/May dates are often hidden."""
    if ret not in REGULAR_RETURNS or k < SEQUENTIAL_FROM:
        return False
    st = (data.get("status") or {}).get(gstin) or {}
    if any(v.get("filed") for kk, v in (st.get(ret) or {}).items() if kk > k):
        return True
    if ret == "GSTR1":  # GSTR-3B of this or a later period is filed -> this GSTR-1 was filed
        return any(v.get("filed") for kk, v in (st.get("GSTR3B") or {}).items() if kk >= k)
    return False


def cell_state(c, ret, k, data, today=None):
    """codes: na | nofreq | future | filed | late | pending | soon | unverified | overdue"""
    today = today or today_str()
    settings = dict(DEFAULT_SETTINGS, **(data.get("settings") or {}))
    if k < "2017-07":  # GST started on 1 July 2017
        return {"code": "na"}
    if k < track_from(data):
        return {"code": "na", "untracked": True}
    if c.get("from") and k < c["from"]:
        return {"code": "na"}
    freq = eff_freq(c, k)
    ny, nm = next_month(k)
    period_over = today >= ymd(ny, nm, 1)
    if not freq:
        return {"code": "nofreq"} if period_over else {"code": "na"}
    due = due_date(c, ret, k, data.get("overrides") or DEFAULT_OVERRIDES)
    if not due:
        return {"code": "na", "freq": freq}
    rec = ((data.get("status") or {}).get(c["gstin"]) or {}).get(ret, {}).get(k)
    if not (rec and rec.get("filed")) and sequentially_filed(data, c["gstin"], ret, k):
        # Filing date not available, but the return must have been filed (sequential filing rule)
        return {"code": "filed", "due": due, "freq": freq, "lateBy": 0, "inferred": True,
                "rec": {"filed": True, "date": "", "inferred": True}}
    if rec and rec.get("filed"):
        late = bool(rec.get("date")) and rec["date"] > due
        return {"code": "late" if late else "filed", "due": due, "rec": rec, "freq": freq,
                "lateBy": days_between(due, rec["date"]) if late else 0}
    if not period_over:
        return {"code": "future", "due": due, "freq": freq}
    days = days_between(today, due)
    out = {"due": due, "days": days, "freq": freq, "rec": rec}
    if days < 0:
        chk = (((data.get("checks") or {}).get(c["gstin"]) or {}).get(ret) or {}).get(fy_label(fy_of_key(k)))
        verified = bool(chk and chk.get("at", "") > due and chk.get("minKey") and chk["minKey"] <= k)
        out["code"] = "overdue" if verified else "unverified"
        out["checkedAt"] = chk.get("at") if chk else ""
        if k >= "2025-07" and ret != "CMP08":  # 3-year time limit (GSTR-1, GSTR-3B, GSTR-4)
            bar = add_years(due, 3)
            out["timeBar"] = bar
            out["timeBarDays"] = days_between(today, bar)
    else:
        out["code"] = "soon" if days <= settings["warnDays"] else "pending"
    return out


def alerts_for(data, today=None, include_pending=False):
    today = today or today_str()
    keys = months_from(track_from(data), today[:7])
    items = []
    for c in data.get("clients", []):
        if c.get("inactive"):
            continue
        if not c.get("freq"):
            items.append({"client": c, "code": "nofreq", "ret": "", "key": "", "sort": -99999})
            continue
        for k in keys:
            for ret in RETURNS:
                s = cell_state(c, ret, k, data, today)
                if s["code"] in ("overdue", "unverified", "soon") or (include_pending and s["code"] == "pending"):
                    items.append(dict(s, client=c, ret=ret, key=k, sort=s["days"]))
    items.sort(key=lambda x: x["sort"])
    return items


def counts(data, today=None):
    a = alerts_for(data, today, include_pending=True)
    out = {k: 0 for k in ("overdue", "unverified", "soon", "pending", "nofreq")}
    for x in a:
        out[x["code"]] += 1
    return out


# ---------- parsing tables read from the GST portal ----------
MONTH_MAP = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
             "oct": 10, "nov": 11, "dec": 12, "january": 1, "february": 2, "march": 3, "april": 4, "june": 6,
             "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12}


def norm_ret(s):
    t = re.sub(r"[\s_]", "", str(s or "").upper())
    if re.search(r"GSTR-?3B", t):
        return "GSTR3B"
    if re.search(r"CMP-?0?8", t):
        return "CMP08"
    if re.search(r"GSTR-?4(?![0-9A-Z])", t):
        return "GSTR4"
    if re.search(r"GSTR-?1(?![0-9A-Z])", t) or "IFF" in t:
        return "GSTR1"
    return None


def parse_date(s):
    s = str(s or "").strip()
    m = re.search(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", s)
    if m:
        return ymd(int(m[3]), int(m[2]), int(m[1]))
    m = re.search(r"(\d{1,2})[\s\-/]([A-Za-z]{3,9})[\s\-/,]*(\d{4})", s)
    if m and m[2].lower() in MONTH_MAP:
        return ymd(int(m[3]), MONTH_MAP[m[2].lower()], int(m[1]))
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return ymd(int(m[1]), int(m[2]), int(m[3]))
    return ""


def parse_period(period_text, fy_text=""):
    t = str(period_text or "").strip()
    fy_re = re.compile(r"(20\d{2})\s*[-–/]\s*(20\d{2}|\d{2})(?!\d)")
    fy_col = fy_re.search(str(fy_text or ""))
    fy_in = fy_re.search(t)
    fy_start = int(fy_col[1]) if fy_col else (int(fy_in[1]) if fy_in else None)
    low = (t.replace(fy_in[0], " ") if fy_in else t).lower()

    def year_for(m):
        return None if fy_start is None else (fy_start if m >= 4 else fy_start + 1)

    m = re.fullmatch(r"(\d{2})(\d{4})", t)
    if m:
        return f"{m[2]}-{m[1]}"
    m = re.fullmatch(r"(\d{4})-(\d{2})", t)
    if m:
        return f"{m[1]}-{m[2]}"
    m = re.fullmatch(r"(\d{1,2})[/\-](\d{4})", t)
    if m:
        return f"{m[2]}-{int(m[1]):02d}"
    m = re.search(r"\bq\s*([1-4])\b", low)
    if m and fy_start:
        end_m = [6, 9, 12, 3][int(m[1]) - 1]
        return f"{year_for(end_m)}-{end_m:02d}"
    names = [w for w in re.findall(r"[a-z]+", low) if w in MONTH_MAP]
    if not names:
        return None
    end_m = MONTH_MAP[names[-1]]
    ys = re.findall(r"\b(20\d{2})\b", low)
    y = int(ys[-1]) if ys else year_for(end_m)
    if y is None:
        return None
    return f"{y}-{end_m:02d}"


def parse_filing_tables(tables):
    entries = []
    for tb in tables or []:
        rows = tb.get("rows") or []
        h = -1
        for i in range(min(len(rows), 4)):
            r = [x.lower() for x in rows[i]]
            if any(re.search(r"period|month|quarter", x) for x in r) and any(re.search(r"status|date of filing|filing date|filed", x) for x in r):
                h = i
                break
        if h < 0:
            continue
        head = [x.lower() for x in rows[h]]

        def col(pat, nopat=None):
            for i, x in enumerate(head):
                if re.search(pat, x) and not (nopat and re.search(nopat, x)):
                    return i
            return -1

        c_ret = col(r"return\s*type|^return$|form")
        c_fy = col(r"financial\s*year|^f\.?y")
        c_per = col(r"tax\s*period|return\s*period|period|month|quarter", r"financial")
        c_date = col(r"date\s*of\s*filing|filing\s*date|filed\s*on|date")
        c_stat = col(r"status")
        c_arn = col(r"\barn\b")
        title_ret = norm_ret(tb.get("title"))
        for r in rows[h + 1:]:
            get = lambda i: r[i] if 0 <= i < len(r) else ""
            ret = (norm_ret(get(c_ret)) if c_ret >= 0 else None) or title_ret
            if not ret or c_per < 0:
                continue
            key = parse_period(get(c_per), get(c_fy) if c_fy >= 0 else "")
            if ret == "GSTR4":  # annual return -> stored against March of that FY
                fym = re.search(r"(20\d{2})\s*[-–/]\s*(?:20)?\d{2}", (get(c_fy) if c_fy >= 0 else "") + " " + get(c_per))
                fy = int(fym[1]) if fym else (fy_of_key(key) if key else None)
                key = f"{fy + 1}-03" if fy else None
            if not key:
                continue
            st = get(c_stat) if c_stat >= 0 else ""
            dt = parse_date(get(c_date)) if c_date >= 0 else ""
            if st:
                filed = bool(re.search(r"filed", st, re.I)) and not re.search(r"not\s*filed|submitted", st, re.I)
            else:
                filed = bool(dt)
            entries.append({"ret": ret, "key": key, "filed": filed, "date": dt, "arn": get(c_arn) if c_arn >= 0 else "", "statusText": st})
    return entries


def parse_freq_tables(tables):
    out = {}
    for tb in tables or []:
        fy_ctx = None
        mt = re.search(r"(20\d{2})\s*-\s*(?:20)?\d{2}", str(tb.get("title") or ""))
        if mt:
            fy_ctx = mt[1]
        for r in tb.get("rows") or []:
            line = " | ".join(r)
            fym = re.search(r"(20\d{2})\s*-\s*(?:20)?\d{2}", line)
            if fym:
                fy_ctx = fym[1]
            fm = re.search(r"\b(monthly|quarterly)\b", line, re.I)
            if not fm or not fy_ctx:
                continue
            q = None
            m = re.search(r"\bq(?:uarter)?\s*[-:]?\s*([1-4])\b", line, re.I)
            if m:
                q = int(m[1])
            else:
                m = re.search(r"\b(apr|jul|oct|jan)[a-z]*\b", line, re.I)
                if m:
                    q = {"apr": 1, "jul": 2, "oct": 3, "jan": 4}[m[1].lower()]
            if not q:
                continue
            out[f"{fy_label(int(fy_ctx))}-Q{q}"] = "M" if fm[1].lower().startswith("m") else "Q"
    return out


def apply_freq_map(c, fmap):
    ids = sorted(fmap)
    if not ids:
        return False
    latest = fmap[ids[-1]]
    c["freq"] = latest
    q = c.setdefault("qfreq", {})
    for i in ids:
        if fmap[i] != latest:
            q[i] = fmap[i]
        else:
            q.pop(i, None)
    c["freqSource"] = "portal"
    return True


def infer_freq(entries):
    if any(e["filed"] and e["ret"] in COMPOSITION_RETURNS for e in entries):
        return "C"
    def pick(ret):
        return sorted({e["key"] for e in entries if e["filed"] and e["ret"] == ret})
    keys = pick("GSTR3B")
    if len(keys) < 2:
        keys = pick("GSTR1")
    if not keys:
        return None
    recent = keys[-6:]
    if any(not is_quarter_end(k) for k in recent):
        return "M"
    return "Q" if len(recent) >= 2 else None


def apply_entries(data, gstin, entries, src="portal"):
    st = data.setdefault("status", {}).setdefault(gstin, {})
    n = 0
    if src != "manual":
        ck = data.setdefault("checks", {}).setdefault(gstin, {})
        ck["last"] = today_str()
        for e in entries:
            fy = fy_label(fy_of_key(e["key"]))
            cur = ck.setdefault(e["ret"], {}).get(fy)
            if not cur or cur.get("at") != today_str():
                ck[e["ret"]][fy] = {"at": today_str(), "minKey": e["key"]}
            elif e["key"] < cur["minKey"]:
                cur["minKey"] = e["key"]
    for e in entries:
        if not e["filed"]:
            continue
        old = st.setdefault(e["ret"], {}).get(e["key"])
        if old and old.get("filed") and old.get("date") == e["date"]:
            continue
        st[e["ret"]][e["key"]] = {"filed": True, "date": e["date"] or (old or {}).get("date", ""),
                                  "arn": e.get("arn") or (old or {}).get("arn", ""), "src": src, "at": today_str()}
        n += 1
    return n


def parse_client_rows(text):
    """Rows pasted from Excel: GSTIN | Name | Frequency | Staff (any order for frequency)."""
    out = []
    for line in str(text).splitlines():
        if not line.strip():
            continue
        cols = [x.strip() for x in (line.split("\t") if "\t" in line else re.split(r"[,;]", line))]
        gi = next((i for i, x in enumerate(cols) if re.fullmatch(r"[0-9]{2}[A-Z0-9]{13}", re.sub(r"\s", "", x).upper())), -1)
        if gi < 0:
            continue
        g = re.sub(r"\s", "", cols[gi]).upper()
        rest = [x for i, x in enumerate(cols) if i != gi]
        freq = None
        for i, x in enumerate(rest):
            if re.fullmatch(r"(m|monthly|q|quarterly|qrmp|c|comp|composition)", x, re.I):
                freq = {"m": "M", "q": "Q", "c": "C"}[x.lower()[0]]
                rest.pop(i)
                break
        out.append({"gstin": g, "name": rest[0] if rest else "", "staff": rest[1] if len(rest) > 1 else "", "freq": freq})
    return out


# ---------- data store (JSON file next to the program) ----------
class Store:
    def __init__(self, path):
        self.path = path
        self.data = {"clients": [], "status": {}, "checks": {}, "overrides": [dict(o) for o in DEFAULT_OVERRIDES],
                     "settings": dict(DEFAULT_SETTINGS)}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    self.load_dict(json.load(f))
            except Exception:
                pass

    def load_dict(self, d):
        self.data = {
            "clients": d.get("clients") or [],
            "status": d.get("status") or {},
            "checks": d.get("checks") or {},
            "overrides": d.get("overrides") or [dict(o) for o in DEFAULT_OVERRIDES],
            "settings": dict(DEFAULT_SETTINGS, **(d.get("settings") or {})),
        }

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dict(app="gst-helper-tracker", v=1, **self.data), f, indent=1, ensure_ascii=False)
        if os.path.exists(self.path):
            shutil.copyfile(self.path, self.path + ".bak")
        os.replace(tmp, self.path)

    def client(self, g):
        return next((c for c in self.data["clients"] if c["gstin"] == g), None)

    def add_or_update(self, rows):
        added = updated = 0
        for r in rows:
            c = self.client(r["gstin"])
            if c:
                for k in ("name", "staff"):
                    if r.get(k):
                        c[k] = r[k]
                if r.get("freq"):
                    c["freq"] = r["freq"]
                updated += 1
            else:
                self.data["clients"].append({"gstin": r["gstin"], "name": r.get("name", ""), "staff": r.get("staff", ""),
                                             "freq": r.get("freq") or "", "added": today_str()})
                added += 1
        return added, updated

    def apply_portal_result(self, res):
        """res = {gstin, profile, freqMap, entries}"""
        c = self.client(res["gstin"])
        if not c:
            return None
        p = res.get("profile") or {}
        c["portal"] = dict(c.get("portal") or {}, **p)
        if not c.get("name"):
            L, T = p.get("legalName", ""), p.get("tradeName", "")
            c["name"] = f"{T} ({L})" if L and T and T.upper() != L.upper() else (L or T)
        msg = ""
        if "composition" in str(p.get("taxpayerType", "")).lower():
            c["freq"], c["freqSource"] = "C", "portal"
            c.get("qfreq", {}).clear()
            msg = "composition dealer (from portal)"
        elif apply_freq_map(c, res.get("freqMap") or {}):
            msg = "frequency from portal"
        elif not c.get("freq"):
            f = infer_freq(res.get("entries") or [])
            if f:
                c["freq"], c["freqSource"] = f, "guessed"
                msg = "frequency guessed"
        n = apply_entries(self.data, c["gstin"], res.get("entries") or [], "portal")
        return c, n, msg


# ============================================================================
#  GST PORTAL READER  (Playwright drives a real Chrome / Edge window)
#  You log in yourself (captcha typed by you, once). After login the
#  Search Taxpayer page needs no captcha; each client is searched on the
#  SAME page (no reload), exactly as you would do by hand.
# ============================================================================
import os, re, time

PORTAL_LOGIN_URL = "https://services.gst.gov.in/services/login"
PUBLIC_SEARCH_URL = "https://services.gst.gov.in/services/searchtp"

# Helper injected into the portal page (reads tables / label-value pairs, clicks buttons)
JS_HELPER = r"""
(() => {
  if (window.__gh) return;
  const clean = (s) => String(s || "").replace(/\s+/g, " ").trim();
  const norm = (s) => clean(s).toLowerCase().replace(/[^a-z0-9]/g, "");
  const visible = (el) => !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));

  function tables() {
    return [...document.querySelectorAll("table")].filter(visible).map((t) => {
      const rows = [...t.rows].map((r) => [...r.cells].map((c) => clean(c.innerText))).filter((r) => r.some((c) => c));
      let title = clean(t.caption && t.caption.innerText);
      if (!title) {
        let p = t;
        for (let i = 0; i < 6 && p && !title; i++) {
          let s = p.previousElementSibling;
          while (s && !title) { const x = clean(s.innerText); if (x && x.length < 90) title = x; s = s.previousElementSibling; }
          p = p.parentElement;
        }
      }
      return { title, rows };
    }).filter((t) => t.rows.length >= 2 && Math.max(...t.rows.map((r) => r.length)) >= 2);
  }

  const LABELS = ["GSTIN/UIN", "Legal Name of Business", "Trade Name", "Effective Date of registration",
    "Effective Date of Cancellation", "Date of Cancellation", "Constitution of Business", "GSTIN / UIN Status",
    "Taxpayer Type", "Administrative Office", "Other Office", "Principal Place of Business",
    "Nature Of Core Business Activity", "Date of Registration"].sort((a, b) => b.length - a.length);
  const labelSet = new Set(LABELS.map(norm));
  function details() {
    const found = {};
    const nextText = (el) => {
      if (el.tagName === "TH" || el.tagName === "TD") { const c = el.nextElementSibling; if (c) return clean(c.innerText); }
      let node = el;
      for (let lvl = 0; lvl < 4 && node; lvl++) {
        let s = node.nextElementSibling;
        while (s) { const t = clean(s.innerText); if (t) return labelSet.has(norm(t)) ? "" : t; s = s.nextElementSibling; }
        node = node.parentElement;
        if (node && clean(node.innerText).length > 400) break;
      }
      return "";
    };
    for (const el of document.body.querySelectorAll("*")) {
      if (!visible(el) || el.children.length > 3) continue;
      const t = clean(el.innerText);
      if (!t || t.length > 160) continue;
      const n = norm(t);
      for (const label of LABELS) {
        if (found[label]) continue;
        const nl = norm(label);
        let v = "";
        if (n === nl || n === nl + "s") v = nextText(el);
        else if (n.startsWith(nl) && t.includes(":")) v = clean(t.slice(t.indexOf(":") + 1));
        else continue;
        if (v && v.length < 400) found[label] = v;
        break;
      }
    }
    return found;
  }

  const gstinInput = () => [...document.querySelectorAll("input")].find((i) => visible(i) && (!i.type || i.type === "text") &&
      /gstin|uin/i.test((i.placeholder || "") + (i.id || "") + (i.name || "") + (i.getAttribute("aria-label") || ""))) || null;
  const captcha = () => [...document.querySelectorAll("input")].find((i) => visible(i) &&
      /captcha|characters you see/i.test((i.id || "") + (i.name || "") + (i.placeholder || "") + (i.getAttribute("aria-label") || "")));
  const btn = (re, scope) => [...(scope || document).querySelectorAll("button, a, input[type=button], input[type=submit], [role=tab]")]
      .find((b) => visible(b) && re.test(clean(b.innerText || b.value)));
  function mainSearch() {
    const inp = gstinInput(); if (!inp) return null;
    for (let box = inp.parentElement, i = 0; box && i < 6; box = box.parentElement, i++) { const b = btn(/^search$/i, box); if (b) return b; }
    return btn(/^search$/i);
  }
  function resultGstin() {
    const m = document.body.innerText.match(/Search Result based on GSTIN\/UIN\s*:\s*([0-9]{2}[A-Z0-9]{13})/i);
    if (m) return m[1].toUpperCase();
    const m2 = String(details()["GSTIN/UIN"] || "").toUpperCase().match(/[0-9]{2}[A-Z0-9]{13}/);
    return m2 ? m2[0] : "";
  }
  function allResultsAre(g) {
    const all = [...document.body.innerText.matchAll(/Search Result based on GSTIN\/UIN\s*:\s*([0-9]{2}[A-Z0-9]{13})/gi)].map((m) => m[1].toUpperCase());
    return all.length === 0 ? resultGstin() === g : all.every((x) => x === g);
  }
  function errorText() {
    const m = document.body.innerText.match(/(invalid gstin[^\n]*|no records? found[^\n]*|gstin\/uin (?:entered )?(?:is )?(?:invalid|not found)[^\n]*|session (?:has )?expired[^\n]*)/i);
    return m ? clean(m[1]).slice(0, 120) : "";
  }
  function setValue(input, value) {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    input.focus(); setter.call(input, value);
    for (const ev of ["input", "change", "keyup", "blur"]) input.dispatchEvent(new Event(ev, { bubbles: true }));
  }
  const fySelect = () => [...document.querySelectorAll("select")].find((s) => visible(s) && [...s.options].some((o) => /20\d{2}\s*-\s*(20)?\d{2}/.test(o.text)));
  function yearButton(sel) {
    for (let box = sel.parentElement, i = 0; box && i < 4; box = box.parentElement, i++) {
      if (box.contains(gstinInput())) break;
      const b = [...box.querySelectorAll("button, input[type=button], input[type=submit]")]
        .find((x) => visible(x) && /^(search|go|submit|view|show)$/i.test(clean(x.innerText || x.value)));
      if (b) return b;
    }
    return null;
  }
  // "Next page" controls that belong to a filing table: text arrows, icon-only arrows, or numbered page links
  function nearTable(el) {
    for (let box = el.parentElement, i = 0; box && i < 5; box = box.parentElement, i++) if (box.querySelector("table")) return box;
    return null;
  }
  const disabledEl = (el) => el.disabled || el.getAttribute("aria-disabled") === "true" ||
    /disabled/i.test(String(el.className || "")) || /disabled/i.test(String((el.parentElement && el.parentElement.className) || ""));
  function nextPagers() {
    const out = [], seenBox = new Set();
    const clickable = [...document.querySelectorAll("a, button, li, span, i")].filter((el) => visible(el) && !disabledEl(el));
    // 1) explicit "next" controls: text, aria-label, title or class name (icon-only arrows)
    for (const el of clickable) {
      const label = clean(el.innerText || el.value || "") + " " + (el.getAttribute("aria-label") || "") + " " + (el.getAttribute("title") || "");
      const cls = String(el.className || "") + " " + [...el.querySelectorAll("i, span")].map((x) => String(x.className || "")).join(" ");
      const isNext = /^(next|›|»|>|>>|next\s*[›»>])$/i.test(clean(el.innerText || el.value || "")) || /\bnext\b/i.test(label) ||
        /(^|[\s-])(next|chevron-right|angle-right|arrow-right|angle-double-right|pagination-next|page-next)([\s-]|$)/i.test(cls);
      if (!isNext) continue;
      const target = el.tagName === "LI" ? (el.querySelector("a, button") || el) : el.tagName === "I" ? (el.closest("a, button") || el) : el;
      const box = nearTable(target);
      if (box && !seenBox.has(box) && !disabledEl(target)) { seenBox.add(box); out.push(target); }
    }
    // 2) numbered pages: the number right after the active/current page
    for (const act of document.querySelectorAll(".active, [aria-current], .current, .selected")) {
      const box = nearTable(act);
      if (!box || seenBox.has(box) || !/^\d+$/.test(clean(act.innerText))) continue;
      const n = +clean(act.innerText);
      const nxt = [...box.querySelectorAll("a, button")].find((x) => visible(x) && clean(x.innerText) === String(n + 1) && !disabledEl(x));
      if (nxt) { seenBox.add(box); out.push(nxt); }
    }
    return out;
  }
  function banner(text) {
    let bn = document.getElementById("__gh_banner");
    if (!bn) {
      bn = document.createElement("div");
      bn.id = "__gh_banner";
      bn.style.cssText = "position:fixed;left:0;right:0;bottom:0;z-index:2147483647;background:#0B1F3A;color:#F5EBD7;" +
        "font:bold 15px Arial,sans-serif;padding:11px 16px;border-top:4px solid #C9A25A;text-align:center;box-shadow:0 -4px 16px rgba(0,0,0,.3)";
      document.body.appendChild(bn);
    }
    bn.textContent = text;
  }
  window.__gh = {
    banner,
    // Public search: fill GSTIN, put the cursor in the captcha box, and make Enter in that box press SEARCH
    prepPublic(a) {
      const i = gstinInput();
      if (!i) return "no-input";
      if (String(i.value || "").toUpperCase() !== a.g) setValue(i, a.g);
      const c = captcha();
      if (!c) return "no-captcha";
      if (!c.__ghEnter) {
        c.addEventListener("keydown", (e) => {
          if (e.key === "Enter") { e.preventDefault(); setTimeout(() => { const b = mainSearch(); if (b) b.click(); }, 80); }
        });
        c.__ghEnter = true;
      }
      banner(a.label);
      if (!a.nofocus) { c.focus(); c.select && c.select(); }
      return "ok";
    },
    pagerCount: () => nextPagers().length,
    nextPages() { const p = nextPagers(); p.forEach((el) => el.click()); return p.length; },
    tables, details, resultGstin, allResultsAre, errorText,
    isSearchPage: () => !!gstinInput() && /search taxpayer/i.test(document.body.innerText.slice(0, 5000)),
    hasCaptcha: () => !!captcha(),
    snap: () => JSON.stringify(tables()),
    search(g) { const i = gstinInput(); if (!i) return "no-input"; setValue(i, g); const b = mainSearch(); if (!b) return "no-button"; b.click(); return "ok"; },
    click(p) { const b = btn(new RegExp(p, "i")); if (b) { b.click(); return true; } return false; },
    fyOptions() { const s = fySelect(); return s ? [...s.options].map((o) => ({ value: o.value, text: o.text, selected: o.selected })) : []; },
    selectFy(v) { const s = fySelect(); if (!s) return false; s.value = v; s.dispatchEvent(new Event("change", { bubbles: true }));
      const b = yearButton(s); if (b) b.click(); return true; }
  };
})();
"""


class StopRequested(Exception):
    pass


def ensure_helper(page):
    if not page.evaluate("() => !!window.__gh"):
        page.evaluate(JS_HELPER)


def gh(page, expr, arg=None):
    ensure_helper(page)
    if arg is None:
        return page.evaluate(f"() => window.__gh.{expr}")
    return page.evaluate(f"(a) => window.__gh.{expr}", arg)


def wait_until(fn, timeout, check_stop=None, step=0.4):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if check_stop and check_stop():
            raise StopRequested()
        try:
            v = fn()
        except Exception:
            v = None
        if v:
            return v
        time.sleep(step)
    return None


JS_LOGGED_IN = r"""() => {
  const vis = (el) => !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
  const txt = (el) => String(el.textContent || "").replace(/\s+/g, " ").trim();
  // Still on the login form (password / captcha box visible) -> NOT logged in, never touch this page
  if ([...document.querySelectorAll("input[type=password]")].some(vis)) return false;
  // A visible "Login" link or button -> NOT logged in
  if ([...document.querySelectorAll("a, button")].some((a) => vis(a) && /^log\s*in$/i.test(txt(a)))) return false;
  // Logged in: post-login address, or the user's GSTIN shown in the page header next to a Logout item
  const auth = /\/services\/auth\//i.test(location.href);
  const head = String(document.body.innerText || "").slice(0, 1500);
  const gstinInHeader = /\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b/.test(head);
  const logout = [...document.querySelectorAll("a, button")].some((a) => /^log\s*out$/i.test(txt(a)));
  return auth || (logout && gstinInHeader);
}"""

JS_OPEN_SEARCH = r"""() => {
  const txt = (el) => String(el.textContent || "").replace(/\s+/g, " ").trim();
  // links first (a list item wrapping the link would swallow the click), then other elements
  const all = [...document.querySelectorAll("a"), ...document.querySelectorAll("button, [role=menuitem], li, span")];
  const item = all.find((a) => /^search by gstin\s*\/\s*uin$/i.test(txt(a)));
  if (item) { (item.querySelector("a") || item.closest("a") || item).click(); return "clicked-item"; }
  const menu = all.find((a) => /^search taxpayer$/i.test(txt(a)));          // open the drop-down first
  if (menu) { (menu.querySelector("a") || menu.closest("a") || menu).click(); return "opened-menu"; }
  return "none";
}"""


def is_logged_in(page):
    try:
        return bool(page.evaluate(JS_LOGGED_IN))
    except Exception:
        return False


def open_search_taxpayer(page):
    """After login: go to Search Taxpayer -> Search by GSTIN/UIN through the portal's own menu."""
    try:
        r = page.evaluate(JS_OPEN_SEARCH)
        if r == "opened-menu":
            time.sleep(0.8)
            r = page.evaluate(JS_OPEN_SEARCH)
        return r
    except Exception:
        return "error"


def find_search_page(context, logged_in_only=False):
    for pg in context.pages:
        try:
            ensure_helper(pg)
            if gh(pg, "isSearchPage()"):
                if logged_in_only and gh(pg, "hasCaptcha()"):
                    continue  # public (pre-login) search page - not the one we want
                return pg
        except Exception:
            continue
    return None


def process_client_public(page, g, label, from_fy, log=print, check_stop=None, skip_check=None, debug_dir=None):
    """PUBLIC search (no login): opens Search Taxpayer with the GSTIN filled in and the cursor in the captcha box.
    You type the captcha and press Enter in the browser - nothing to click in this program.
    Waits as long as you need; a wrong captcha can simply be typed again."""
    page.goto(PUBLIC_SEARCH_URL)
    if not wait_until(lambda: gh(page, "isSearchPage()"), 25, check_stop):
        raise ValueError("Search Taxpayer page did not load")
    r = gh(page, "prepPublic(a)", {"g": g, "label": label})
    if r == "no-input":
        raise ValueError("GSTIN box not found on the page")
    try:
        page.bring_to_front()
    except Exception:
        pass
    err_before = gh(page, "errorText()")
    last = time.time()
    while True:
        if check_stop and check_stop():
            raise StopRequested()
        if skip_check and skip_check():
            raise ValueError("skipped by you")
        try:
            if gh(page, "resultGstin()") == g:
                break
            e = gh(page, "errorText()")
            if e and e != err_before and re.search(r"invalid gstin|not found|no records?", e, re.I):
                raise ValueError(e)
            if time.time() - last > 2:  # keep GSTIN filled and Enter working if the page re-draws (e.g. wrong captcha)
                gh(page, "prepPublic(a)", {"g": g, "label": label, "nofocus": True})
                last = time.time()
        except ValueError:
            raise
        except Exception:
            pass  # page busy / re-loading
        time.sleep(0.4)
    try:
        gh(page, "banner(a)", f"Reading {g} … please wait")
    except Exception:
        pass
    return process_client(page, g, from_fy, log, check_stop, None, debug_dir, already_searched=True)


def process_client(page, g, from_fy, log=print, check_stop=None, wait_user=None, debug_dir=None, already_searched=False):
    """Search one GSTIN on the (post-login) Search Taxpayer page and read everything.
    Returns {gstin, profile, freqMap, entries} or raises ValueError(reason)."""
    ensure_helper(page)
    if already_searched:
        time.sleep(0.8)
        return read_result(page, g, from_fy, log, check_stop, debug_dir)
    err_before = gh(page, "errorText()")
    r = gh(page, "search(a)", g)
    if r != "ok":
        raise ValueError("GSTIN box / Search button not found on the page")
    got = wait_until(lambda: gh(page, "resultGstin()") == g or (gh(page, "errorText()") not in ("", err_before)) or gh(page, "hasCaptcha()"),
                     20, check_stop)
    if gh(page, "resultGstin()") != g:
        if gh(page, "hasCaptcha()") and wait_user:
            wait_user("The portal is asking for a captcha. Type it in the browser and press Search, then click Continue here.")
            if gh(page, "resultGstin()") != g:
                raise ValueError("no result after captcha")
        else:
            err = gh(page, "errorText()")
            if re.search(r"session", err or "", re.I):
                raise ValueError("SESSION: " + err)
            raise ValueError(err or "no result")
    time.sleep(0.8)
    return read_result(page, g, from_fy, log, check_stop, debug_dir)


def read_result(page, g, from_fy, log=print, check_stop=None, debug_dir=None):
    """Read profile, return-filing frequency, filing tables (every FY) and place of business for the result on screen."""
    # 1. profile
    d = gh(page, "details()")
    adm = d.get("Administrative Office", "")
    pick = lambda pat: (re.search(pat, adm, re.I) or [None, ""])[1].strip()
    profile = {
        "legalName": d.get("Legal Name of Business", ""), "tradeName": d.get("Trade Name", ""),
        "status": d.get("GSTIN / UIN Status", ""), "constitution": d.get("Constitution of Business", ""),
        "taxpayerType": d.get("Taxpayer Type", ""),
        "regDate": d.get("Date of Registration") or d.get("Effective Date of registration", ""),
        "cancelDate": d.get("Effective Date of Cancellation") or d.get("Date of Cancellation", ""),
        "state": pick(r"State\s*-\s*(.+?)(?=\s+(?:Range|District|Zone|Ward|Division|Commissionerate|Circle|Unit|Sector|Charge)\s*-|$)"),
        "district": pick(r"District\s*-\s*(.+?)(?=\s+(?:Range|Ward|Zone|Division|Circle|Unit|Sector|Charge)\s*-|$)"),
        "jurisdiction": adm, "coreActivity": d.get("Nature Of Core Business Activity", ""),
        "at": time.strftime("%Y-%m-%d"),
    }
    who = profile["tradeName"] or profile["legalName"] or g
    log(f"{who}: profile read")

    # 2. return filing frequency
    fmap = {}
    snap = gh(page, "snap()")
    if gh(page, "click(a)", r"show\s*return\s*filing\s*frequency"):
        wait_until(lambda: gh(page, "snap()") != snap and parse_freq_tables(gh(page, "tables()")), 8, check_stop)
        time.sleep(0.4)
        fmap = parse_freq_tables(gh(page, "tables()"))

    # 3. filing table for each tracked FY
    entries = []

    def read_all_pages():
        """Read the filing tables now on screen, then follow 'next page' links (portal shows ~10 rows at a time)."""
        got = parse_filing_tables(gh(page, "tables()")) if gh(page, "allResultsAre(a)", g) else []
        if not gh(page, "pagerCount()"):
            full = [t for t in gh(page, "tables()") if len(t.get("rows") or []) == 11 and parse_filing_tables([t])]
            if full:  # exactly 10 returns shown and nothing to click -> older months of this year are not on the page
                log(f"{g}: portal shows only the latest 10 returns for this year and no next page — "
                    "earlier months are marked ✓* where a later return proves filing")
                if debug_dir:
                    try:
                        os.makedirs(debug_dir, exist_ok=True)
                        shot = os.path.join(debug_dir, "filing_table_10_rows.png")
                        if not os.path.exists(shot):
                            page.screenshot(path=shot, full_page=True)
                            log(f"Saved a picture of this page for checking: {shot}")
                    except Exception:
                        pass
        for _ in range(6):
            if not gh(page, "pagerCount()"):
                break
            before = gh(page, "snap()")
            gh(page, "nextPages()")
            if not wait_until(lambda: gh(page, "snap()") != before, 6, check_stop):
                break
            time.sleep(0.5)
            if gh(page, "allResultsAre(a)", g):
                got += parse_filing_tables(gh(page, "tables()"))
        return got

    snap = gh(page, "snap()")
    gh(page, "click(a)", r"show\s*filing\s*table")
    wait_until(lambda: gh(page, "snap()") != snap and parse_filing_tables(gh(page, "tables()")), 12, check_stop)
    time.sleep(0.6)
    entries += read_all_pages()
    opts = gh(page, "fyOptions()") or []
    for fy in range(current_fy(), from_fy - 1, -1):
        opt = next((o for o in opts if re.match(rf"\s*{fy}\s*-", o["text"])), None)
        if not opt:
            continue
        have = any((int(e["key"][:4]) if int(e["key"][5:]) >= 4 else int(e["key"][:4]) - 1) == fy for e in entries)
        if opt.get("selected") and have:
            continue
        log(f"{who}: reading FY {fy}-{str(fy + 1)[2:]}")
        snap = gh(page, "snap()")
        gh(page, "selectFy(a)", opt["value"])
        wait_until(lambda: gh(page, "snap()") != snap, 8, check_stop)
        time.sleep(0.7)
        entries += read_all_pages()
        opts = gh(page, "fyOptions()") or opts

    # 4. principal place of business
    if gh(page, "click(a)", r"^place of business$"):
        wait_until(lambda: gh(page, "details()").get("Principal Place of Business"), 5, check_stop)
        time.sleep(0.3)
        profile["address"] = gh(page, "details()").get("Principal Place of Business", "")
        gh(page, "click(a)", r"^profile$")

    return {"gstin": g, "profile": profile, "freqMap": fmap, "entries": entries}


def launch_browser(playwright, profile_dir, log=print):
    """Opens the user's installed Chrome (or Edge) with a separate profile kept next to the program."""
    last = None
    for channel in ("chrome", "msedge", None):
        try:
            kw = dict(user_data_dir=profile_dir, headless=False, no_viewport=True, args=["--start-maximized"])
            if channel:
                kw["channel"] = channel
            return playwright.chromium.launch_persistent_context(**kw)
        except Exception as e:
            last = e
            log(f"Could not open {channel or 'built-in Chromium'}: {str(e).splitlines()[0][:120]}")
    raise RuntimeError(f"No browser could be opened. Install Google Chrome. ({last})")


# ============================================================================
#  USER INTERFACE  (PyQt5)
# ============================================================================
import os, sys, json, time, threading, subprocess, queue
from datetime import date
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QRectF, QSize, QTimer
from PyQt5.QtGui import QColor, QPainter, QPen, QFont, QBrush, QLinearGradient, QFontMetrics
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QGridLayout,
    QStackedWidget, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QComboBox, QLineEdit,
    QCheckBox, QSpinBox, QDialog, QDialogButtonBox, QPlainTextEdit, QTextEdit, QMessageBox, QFileDialog,
    QProgressBar, QRadioButton, QButtonGroup, QStyledItemDelegate, QStyle, QGraphicsDropShadowEffect, QFormLayout,
    QSizePolicy, QToolTip,
)

APP_TITLE = "GST Return Filing Tracker"
BASE_DIR = os.path.dirname(os.path.abspath(sys.argv[0] if getattr(sys, "frozen", False) else __file__))
DATA_FILE = os.path.join(BASE_DIR, "gst_tracker_data.json")
BROWSER_PROFILE = os.path.join(BASE_DIR, "gst_tracker_browser_profile")

NAVY, GOLD, CREAM = "#0B1F3A", "#C9A25A", "#F5EBD7"
PILL = {  # code: (background, text, border, dashed)
    "filed": ("#DCFCE7", "#166534", "#86EFAC", False),
    "late": ("#FEF3C7", "#92400E", "#F59E0B", False),
    "overdue": ("#DC2626", "#FFFFFF", "#B91C1C", False),
    "unverified": ("#FFFFFF", "#C2410C", "#F97316", True),
    "soon": ("#FBBF24", "#0B1F3A", "#D97706", False),
    "pending": ("#DBEAFE", "#1D4ED8", "#93C5FD", False),
    "future": ("#F3F4F6", "#9CA3AF", "#E5E7EB", False),
    "nofreq": ("#FFFFFF", "#6B7280", "#9CA3AF", True),
}
STATUS_TXT = {"filed": "Filed", "late": "Filed late", "overdue": "NOT FILED (overdue)", "unverified": "Past due - not checked",
              "soon": "Due soon", "pending": "Pending", "future": "", "nofreq": "Frequency not set", "na": ""}

QSS = f"""
* {{ font-family: 'Segoe UI', 'Noto Sans', Arial; font-size: 10pt; }}
QMainWindow, #page {{ background: #F4F6FB; }}
#sidebar {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 {NAVY}, stop:0.6 #1E3A8A, stop:1 #4C1D95); }}
#brand {{ color: {GOLD}; font-size: 15pt; font-weight: 700; padding: 18px 16px 2px 16px; }}
#brandSub {{ color: #C7D2FE; font-size: 9pt; padding: 0 16px 16px 16px; }}
#nav {{ color: #E0E7FF; background: transparent; border: none; text-align: left; padding: 11px 18px; font-size: 10.5pt; border-radius: 10px; margin: 2px 10px; }}
#nav:hover {{ background: rgba(255,255,255,0.10); }}
#nav:checked {{ background: {GOLD}; color: {NAVY}; font-weight: 700; }}
#title {{ font-size: 18pt; font-weight: 700; color: {NAVY}; }}
#subtitle {{ color: #64748B; }}
#panel {{ background: white; border-radius: 14px; }}
#panelTitle {{ font-size: 12pt; font-weight: 700; color: {NAVY}; }}
QPushButton {{ background: white; color: {NAVY}; border: 1px solid #CBD5E1; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: #EEF2FF; border-color: #818CF8; }}
QPushButton:disabled {{ color: #94A3B8; background: #F1F5F9; }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #4F46E5, stop:1 #7C3AED); color: white; border: none; font-weight: 600; }}
QPushButton#primary:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #4338CA, stop:1 #6D28D9); }}
QPushButton#gold {{ background: {GOLD}; color: {NAVY}; border: none; font-weight: 700; }}
QPushButton#green {{ background: #16A34A; color: white; border: none; font-weight: 600; }}
QPushButton#danger {{ background: white; color: #DC2626; border: 1px solid #FCA5A5; }}
QPushButton#seg {{ border-radius: 0; padding: 7px 14px; }}
QPushButton#seg:checked {{ background: {NAVY}; color: white; border-color: {NAVY}; }}
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextEdit {{ background: white; border: 1px solid #CBD5E1; border-radius: 8px; padding: 6px 8px; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border-color: #6366F1; }}
QTableWidget {{ background: white; border: none; gridline-color: #E2E8F0; selection-background-color: #E0E7FF; selection-color: {NAVY}; }}
QHeaderView::section {{ background: {NAVY}; color: white; padding: 6px; border: none; border-right: 1px solid #1E3A8A; font-weight: 600; }}
QProgressBar {{ border: none; background: #E2E8F0; border-radius: 7px; height: 14px; text-align: center; color: {NAVY}; }}
QProgressBar::chunk {{ border-radius: 7px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #22C55E, stop:1 #06B6D4); }}
QToolTip {{ background: {NAVY}; color: white; border: none; padding: 6px; }}
"""


def shadow(w, blur=18, alpha=40):
    e = QGraphicsDropShadowEffect(w)
    e.setBlurRadius(blur)
    e.setOffset(0, 3)
    e.setColor(QColor(15, 23, 42, alpha))
    w.setGraphicsEffect(e)
    return w


def panel():
    f = QFrame()
    f.setObjectName("panel")
    shadow(f)
    return f


def btn(text, kind=None, tip=None):
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def ddmm(d):
    return f"{d[8:10]}/{d[5:7]}" if d else "✓"


# ---------------------------------------------------------------- stat card
class StatCard(QFrame):
    clicked = pyqtSignal(str)

    def __init__(self, key, title, c1, c2):
        super().__init__()
        self.key, self.c1, self.c2 = key, QColor(c1), QColor(c2)
        self.setMinimumHeight(104)
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        self.num = QLabel("0")
        self.num.setStyleSheet("color:white; font-size:26pt; font-weight:800; background:transparent;")
        self.lbl = QLabel(title)
        self.lbl.setWordWrap(True)
        self.lbl.setStyleSheet("color:rgba(255,255,255,0.93); font-size:9.5pt; font-weight:600; background:transparent;")
        lay.addWidget(self.num)
        lay.addWidget(self.lbl)
        self.selected = False
        shadow(self, 22, 60)

    def set(self, n, title=None):
        self.num.setText(str(n))
        if title:
            self.lbl.setText(title)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, self.c1)
        g.setColorAt(1, self.c2)
        p.setBrush(QBrush(g))
        p.setPen(QPen(QColor("white"), 3) if self.selected else Qt.NoPen)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5), 16, 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 28))
        p.drawEllipse(QRectF(self.width() - 70, -30, 110, 110))

    def mousePressEvent(self, e):
        self.clicked.emit(self.key)


# ---------------------------------------------------------------- grid pills
class PillDelegate(QStyledItemDelegate):
    ROLE = Qt.UserRole + 1

    def paint(self, p, opt, idx):
        pills = idx.data(self.ROLE)
        if pills is None:
            return super().paint(p, opt, idx)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if opt.state & QStyle.State_Selected:
            p.fillRect(opt.rect, QColor("#EEF2FF"))
        r = opt.rect.adjusted(5, 5, -5, -5)
        n = max(1, len(pills))
        h = min(22, (r.height() - 4 * (n - 1)) / n)
        y = r.top() + (r.height() - (h * n + 4 * (n - 1))) / 2
        f = QFont(opt.font)
        f.setPointSizeF(8.5)
        for short, text, code in pills:
            box = QRectF(r.left(), y, r.width(), h)
            if code == "qmid":
                p.setPen(QColor("#CBD5E1"))
                p.setFont(f)
                p.drawText(box, Qt.AlignCenter, "·")
            else:
                bg, fg, bd, dashed = PILL.get(code, PILL["future"])
                pen = QPen(QColor(bd), 1.3)
                if dashed:
                    pen.setStyle(Qt.DashLine)
                p.setPen(pen)
                p.setBrush(QColor(bg))
                p.drawRoundedRect(box, 6, 6)
                f.setBold(code in ("overdue", "soon", "unverified"))
                p.setPen(QColor(fg))
                fm = QFontMetrics(f)
                if fm.horizontalAdvance(short) + fm.horizontalAdvance(text) + 16 <= box.width():
                    p.setFont(f)
                    p.drawText(box.adjusted(6, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, short)
                    p.drawText(box.adjusted(4, 0, -6, 0), Qt.AlignVCenter | Qt.AlignRight, text)
                else:  # narrow column: smaller text, label and date together
                    f2 = QFont(f)
                    f2.setPointSizeF(7.3)
                    p.setFont(f2)
                    label = f"{short} {text}".strip()
                    p.drawText(box.adjusted(2, 0, -2, 0), Qt.AlignCenter, QFontMetrics(f2).elidedText(label, Qt.ElideRight, int(box.width()) - 4))
                    f.setPointSizeF(8.5)
            y += h + 4
        p.restore()

    def sizeHint(self, opt, idx):
        return QSize(86, 58)


# ---------------------------------------------------------------- portal worker thread
class PortalWorker(QThread):
    """One browser session for many checks: after a check finishes, the browser and your login
    stay open and the next Start reuses them. Stop = stop the current check; Close browser = end."""
    log = pyqtSignal(str, str)
    progress = pyqtSignal(int, int, str)
    result = pyqtSignal(dict)
    failed = pyqtSignal(str, str)
    need_user = pyqtSignal(str)
    done = pyqtSignal(str)

    def __init__(self, gstins, from_fy, pace, mode="public", names=None):
        super().__init__()
        self.pace = pace
        self.mode = mode            # "public" = no login, you type each captcha | "login" = after login, no captcha
        self.names = names or {}
        self._skip = False
        self.jobs = queue.Queue()
        self.jobs.put((list(gstins), from_fy))
        self.go_evt = threading.Event()
        self.paused = False
        self.busy = True
        self._stop = False      # close the browser and end
        self._abort = False     # stop only the current check

    def skip(self):
        self._skip = True

    def submit(self, gstins, from_fy, pace=None, names=None):
        if pace:
            self.pace = pace
        if names:
            self.names.update(names)
        self._abort = False
        self.busy = True
        self.jobs.put((list(gstins), from_fy))

    def abort(self):
        self._abort = True
        self.go_evt.set()

    def stop(self):
        self._stop = True
        self.go_evt.set()

    def _halt(self):
        return self._stop or self._abort

    def wait_user(self, msg):
        self.go_evt.clear()
        self.need_user.emit(msg)
        while not self.go_evt.wait(0.3):
            if self._halt():
                raise StopRequested()
        if self._halt():
            raise StopRequested()

    def reach_search_page(self, ctx, first=False):
        """Wait (as long as you need) for the login to finish, then open Search Taxpayer -> Search by GSTIN/UIN.
        The login page is never touched while you are typing. ▶ Continue works as a manual fallback."""
        self.go_evt.clear()
        self.need_user.emit(("Log in to the GST portal in the browser window — take your time, there is no time limit.\n"
                             "When the login is complete, Search Taxpayer opens by itself.") if first else
                            "Please log in again in the browser window — the check resumes by itself.")
        hits, tries, t_login, asked, last_wait_log = 0, 0, None, False, time.time()
        while True:
            if self._halt():
                raise StopRequested()
            sp = find_search_page(ctx, logged_in_only=True)
            if sp:
                self.need_user.emit("")  # clears the prompt
                return sp
            logged = next((pg for pg in list(ctx.pages) if is_logged_in(pg)), None)
            hits = hits + 1 if logged else 0
            if hits >= 2:  # confirmed on two checks in a row (about 3 seconds apart)
                if t_login is None:
                    t_login = time.time()
                    self.log.emit("ok", "Login confirmed — opening Search Taxpayer → Search by GSTIN/UIN…")
                if tries < 8:
                    open_search_taxpayer(logged)
                    tries += 1
                if not asked and time.time() - t_login > 30:
                    self.need_user.emit("Could not open Search Taxpayer automatically. In the browser open  Search Taxpayer → "
                                        "Search by GSTIN/UIN,  then click ▶ Continue.")
                    asked = True
            elif time.time() - last_wait_log > 60:
                self.log.emit("info", "Still waiting for the login to finish…")
                last_wait_log = time.time()
            if self.go_evt.wait(1.5):  # manual Continue
                self.go_evt.clear()
                sp = find_search_page(ctx)
                if sp:
                    self.need_user.emit("")
                    return sp
                self.need_user.emit("Search Taxpayer page not found yet. Open  Search Taxpayer → Search by GSTIN/UIN  in the browser, "
                                    "then click ▶ Continue.")

    def run_job(self, ctx, sp, gstins, from_fy):
        ok = bad = 0
        n, i = len(gstins), 0
        years = ", ".join(fy_label(y) for y in range(current_fy(), from_fy - 1, -1))
        if self.mode == "public":
            self.log.emit("ok", f"Checking {n} client(s) — FY {years}. In the browser: type the captcha and press Enter for each client.")
        else:
            self.log.emit("ok", f"Checking {n} client(s) — FY {years}. Please don't use the GST browser tab while it runs.")
        try:
            while i < n:
                if self._halt():
                    raise StopRequested()
                while self.paused and not self._halt():
                    time.sleep(0.3)
                g = gstins[i]
                self.progress.emit(i, n, g)
                try:
                    self._skip = False
                    if self.mode == "public":
                        name = self.names.get(g, "")
                        label = (f"Client {i + 1} of {n}:  {name + '  ' if name else ''}{g}   —   "
                                 "type the captcha and press ENTER")
                        res = process_client_public(sp, g, label, from_fy, log=lambda m: self.log.emit("info", m),
                                                    check_stop=self._halt, skip_check=lambda: self._skip,
                                                    debug_dir=os.path.join(BASE_DIR, "portal_debug"))
                    else:
                        res = process_client(sp, g, from_fy, log=lambda m: self.log.emit("info", m),
                                             check_stop=self._halt, wait_user=self.wait_user,
                                             debug_dir=os.path.join(BASE_DIR, "portal_debug"))
                    self.result.emit(res)
                    ok += 1
                except StopRequested:
                    raise
                except ValueError as e:
                    if str(e).startswith("SESSION"):
                        self.log.emit("warn", "Session expired.")
                        sp = self.reach_search_page(ctx)
                        continue  # retry same client
                    self.failed.emit(g, str(e))
                    bad += 1
                except Exception as e:
                    self.failed.emit(g, str(e).splitlines()[0][:160])
                    bad += 1
                    if self.mode == "public":
                        sp = ctx.pages[0] if ctx.pages else ctx.new_page()
                    else:
                        sp = find_search_page(ctx, logged_in_only=True) or self.reach_search_page(ctx)
                i += 1
                self.progress.emit(i, n, "")
                if i < n and self.mode != "public":  # public mode: your captcha typing already paces the searches
                    t0 = time.time()
                    while time.time() - t0 < self.pace:
                        if self._halt():
                            raise StopRequested()
                        time.sleep(0.2)
            self.done.emit(f"Finished — {ok} saved, {bad} not done.")
        except StopRequested:
            self.done.emit(f"Stopped — {ok} saved, {bad} not done.")
        return sp

    def browser_open(self, ctx):
        try:
            return bool(ctx.pages)
        except Exception:
            return False

    def run(self):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                try:
                    ctx = launch_browser(pw, BROWSER_PROFILE, log=lambda m: self.log.emit("warn", m))
                except RuntimeError:
                    self.log.emit("info", "Downloading a browser for first use (one time, a few minutes)...")
                    subprocess.call([sys.executable, "-m", "playwright", "install", "chromium"])
                    ctx = launch_browser(pw, BROWSER_PROFILE, log=lambda m: self.log.emit("warn", m))
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                if self.mode == "public":
                    self.log.emit("info", "Browser opened — public Search Taxpayer (no login).")
                else:
                    page.goto(PORTAL_LOGIN_URL)
                    self.log.emit("info", "Browser opened at the GST login page.")
                sp = None
                first = True
                while not self._stop:
                    try:
                        gstins, from_fy = self.jobs.get(timeout=0.5)
                    except queue.Empty:
                        if not self.browser_open(ctx):
                            self.log.emit("warn", "The browser window was closed.")
                            break
                        continue
                    self.busy = True
                    self._abort = False
                    try:
                        if self.mode == "public":
                            sp = sp or (ctx.pages[0] if ctx.pages else ctx.new_page())
                        elif not (sp and find_search_page(ctx, logged_in_only=True)):
                            sp = self.reach_search_page(ctx, first=first)
                        first = False
                        sp = self.run_job(ctx, sp, gstins, from_fy)
                    except StopRequested:
                        self.done.emit("Stopped.")
                    self.busy = False
                try:
                    ctx.close()
                except Exception:
                    pass
        except Exception as e:
            self.log.emit("error", f"{type(e).__name__}: {str(e).splitlines()[0][:200]}")
            self.done.emit("Stopped because of an error.")


# ---------------------------------------------------------------- dialogs
class AddClientsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Add clients")
        self.resize(640, 440)
        lay = QVBoxLayout(self)
        t = QLabel("<b>Paste from Excel</b> — one client per row:<br>GSTIN | Name | Type (Monthly / Quarterly / Composition) | Staff. "
                   "Only GSTIN is required; the portal check fills name, location and frequency.")
        t.setWordWrap(True)
        lay.addWidget(t)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("07AABCD1234E1ZA\tABC Traders Pvt Ltd\tMonthly\tStaff A\n27AAACX5678K1ZO\tXYZ Enterprises\tQuarterly\tStaff B\n09AAAFS4321Q1ZV\tShree Stores\tComposition\tStaff A")
        lay.addWidget(self.text)
        self.info = QLabel("")
        lay.addWidget(self.info)
        self.text.textChanged.connect(self.preview)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Add / update")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def rows(self):
        return parse_client_rows(self.text.toPlainText())

    def preview(self):
        rows = self.rows()
        bad = [r["gstin"] for r in rows if not validate_gstin(r["gstin"])[0]]
        msg = f"{len(rows)} GSTIN(s) read."
        if bad:
            msg += f"  <span style='color:#DC2626'><b>{len(bad)} fail the GSTIN check:</b> {', '.join(bad[:6])}</span> (still added)"
        self.info.setText(msg)


class ClientDialog(QDialog):
    def __init__(self, parent, c, fy):
        super().__init__(parent)
        self.c, self.deleted = c, False
        self.setWindowTitle(c.get("name") or c["gstin"])
        self.resize(560, 520)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(c.get("name", ""))
        self.freq = QComboBox()
        for k in ("M", "Q", "C", ""):
            self.freq.addItem(FREQ_LABEL[k], k)
        self.freq.setCurrentIndex(["M", "Q", "C", ""].index(c.get("freq", "")))
        self.group = QComboBox()
        for t, v in (("Auto from state code", ""), ("22nd", "A"), ("24th", "B")):
            self.group.addItem(t, v)
        self.group.setCurrentIndex(["", "A", "B"].index(c.get("group", "")))
        self.staff = QLineEdit(c.get("staff", ""))
        self.frm = QLineEdit(c.get("from", ""))
        self.frm.setPlaceholderText("YYYY-MM (optional)")
        self.inactive = QCheckBox("Inactive / cancelled — hide from alerts")
        self.inactive.setChecked(bool(c.get("inactive")))
        g = QLineEdit(c["gstin"])
        g.setReadOnly(True)
        form.addRow("GSTIN", g)
        form.addRow("Name", self.name)
        form.addRow("Return type", self.freq)
        form.addRow("QRMP GSTR-3B due day", self.group)
        form.addRow("Staff", self.staff)
        form.addRow("Track from (month)", self.frm)
        form.addRow("", self.inactive)
        lay.addLayout(form)
        p = c.get("portal")
        info = QLabel()
        info.setWordWrap(True)
        info.setStyleSheet("background:#FFF7ED; border:1px solid #FED7AA; border-radius:8px; padding:8px;")
        if p:
            bits = [p.get("status", ""), p.get("constitution", ""), p.get("taxpayerType", ""), p.get("regDate") and "Regd " + p["regDate"]]
            info.setText(f"<b>From GST portal ({fmt_date(p.get('at', ''))})</b><br>Legal name: {p.get('legalName', '')}"
                         f"<br>Trade name: {p.get('tradeName', '')}<br>{' · '.join(b for b in bits if b)}"
                         f"<br>Location: {', '.join(x for x in (p.get('district'), p.get('state')) if x)}"
                         f"<br>Principal place: {p.get('address', '')}"
                         + ("<br><i>Frequency taken from portal</i>" if c.get("freqSource") == "portal" else
                            "<br><i>Frequency guessed from filings — please confirm</i>" if c.get("freqSource") == "guessed" else ""))
        else:
            info.setText("<i>Not yet checked on the GST portal.</i>")
        lay.addWidget(info)
        lay.addWidget(QLabel(f"<b>Return type by quarter — FY {fy_label(fy)}</b> (only if it changed during the year, e.g. opted in/out of composition)"))
        qrow = QHBoxLayout()
        self.qcombos = []
        for i, m in enumerate((6, 9, 12, 3)):
            key = f"{fy + 1 if m == 3 else fy}-{m:02d}"
            qid = quarter_id(key)
            cb = QComboBox()
            for t, v in (("Default", ""), ("Monthly", "M"), ("QRMP", "Q"), ("Composition", "C")):
                cb.addItem(t, v)
            cb.setCurrentIndex(["", "M", "Q", "C"].index((c.get("qfreq") or {}).get(qid, "")))
            box = QVBoxLayout()
            box.addWidget(QLabel(f"Q{i + 1} {QUARTER_NAMES[m]}"))
            box.addWidget(cb)
            qrow.addLayout(box)
            self.qcombos.append((qid, cb))
        lay.addLayout(qrow)
        row = QHBoxLayout()
        d = btn("Delete client", "danger")
        d.clicked.connect(self.delete)
        row.addWidget(d)
        row.addStretch()
        cancel, save = btn("Cancel"), btn("Save", "primary")
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self.save)
        row.addWidget(cancel)
        row.addWidget(save)
        lay.addLayout(row)

    def delete(self):
        if QMessageBox.question(self, "Delete", "Delete this client and its filing history?") == QMessageBox.Yes:
            self.deleted = True
            self.accept()

    def save(self):
        c = self.c
        c["name"] = self.name.text().strip()
        c["freq"] = self.freq.currentData()
        c["group"] = self.group.currentData()
        c["staff"] = self.staff.text().strip()
        c["from"] = self.frm.text().strip()
        c["inactive"] = self.inactive.isChecked()
        q = c.setdefault("qfreq", {})
        for qid, cb in self.qcombos:
            if cb.currentData():
                q[qid] = cb.currentData()
            else:
                q.pop(qid, None)
        if self.freq.currentData():
            c["freqSource"] = "manual"
        self.accept()


class CellDialog(QDialog):
    """Mark GSTR-1 / GSTR-3B for one client and period."""

    def __init__(self, parent, store, c, key, data=None):
        super().__init__(parent)
        self.store, self.c, self.key = store, c, key
        view = data or store.data
        freq = eff_freq(c, key)
        self.setWindowTitle(f"{c.get('name') or c['gstin']} — {period_label(key, freq)}")
        self.resize(520, 300)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<b>{c.get('name') or ''}</b> ({c['gstin']}) — <b>{period_label(key, freq)}</b>"))
        self.rows = {}
        for ret in RETURNS:
            s = cell_state(c, ret, key, view)
            if s["code"] in ("na",):
                continue
            rec = ((store.data["status"].get(c["gstin"]) or {}).get(ret) or {}).get(key) or {}
            box = QFrame()
            box.setStyleSheet("QFrame{background:#F8FAFC;border-radius:8px;}")
            g = QGridLayout(box)
            title = QLabel(f"<b>{RET_LABEL[ret]}</b>{' (FY ' + fy_label(fy_of_key(key)) + ', annual)' if ret == 'GSTR4' else ''}  "
                           f"<span style='color:#64748B'>due {fmt_date(s.get('due'))} · {STATUS_TXT.get(s['code'], '')}</span>")
            g.addWidget(title, 0, 0, 1, 4)
            filed = QCheckBox("Filed")
            filed.setChecked(bool(rec.get("filed")))
            dt = QLineEdit(fmt_date(rec.get("date", "")))
            dt.setPlaceholderText("dd/mm/yyyy")
            arn = QLineEdit(rec.get("arn", ""))
            arn.setPlaceholderText("ARN (optional)")
            today = btn("Filed today")
            today.clicked.connect(lambda _, f=filed, d=dt: (f.setChecked(True), d.setText(date.today().strftime("%d/%m/%Y"))))
            g.addWidget(filed, 1, 0)
            g.addWidget(dt, 1, 1)
            g.addWidget(arn, 1, 2)
            g.addWidget(today, 1, 3)
            lay.addWidget(box)
            self.rows[ret] = (filed, dt, arn)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def save(self):
        st = self.store.data["status"].setdefault(self.c["gstin"], {})
        for ret, (filed, dt, arn) in self.rows.items():
            d = parse_date(dt.text())
            if filed.isChecked() or d:
                st.setdefault(ret, {})[self.key] = {"filed": True, "date": d, "arn": arn.text().strip(), "src": "manual", "at": today_str()}
            else:
                st.setdefault(ret, {}).pop(self.key, None)
        self.accept()


# ---------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.store = Store(DATA_FILE)
        self.fy = current_fy()
        self.view = "all"
        self.alert_filter = "urgent"
        self.worker = None
        self.setWindowTitle(APP_TITLE)
        self.resize(1440, 880)
        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        # sidebar
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(230)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 14)
        b1 = QLabel("GST Tracker")
        b1.setObjectName("brand")
        b2 = QLabel("Return filing · due dates · portal check")
        b2.setObjectName("brandSub")
        b2.setWordWrap(True)
        sv.addWidget(b1)
        sv.addWidget(b2)
        self.stack = QStackedWidget()
        self.navs = []
        for i, (icon, name) in enumerate([("📊", "Dashboard"), ("🗓️", "Return Grid"), ("👥", "Clients"), ("🌐", "Portal Check"), ("⚙️", "Settings")]):
            b = QPushButton(f"  {icon}   {name}")
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _, k=i: self.go(k))
            sv.addWidget(b)
            self.navs.append(b)
        sv.addStretch()
        self.side_info = QLabel("")
        self.side_info.setStyleSheet("color:#C7D2FE; padding:0 16px; font-size:8.5pt;")
        self.side_info.setWordWrap(True)
        sv.addWidget(self.side_info)
        h.addWidget(side)
        h.addWidget(self.stack, 1)

        self.stack.addWidget(self.build_dashboard())
        self.stack.addWidget(self.build_grid())
        self.stack.addWidget(self.build_clients())
        self.stack.addWidget(self.build_portal())
        self.stack.addWidget(self.build_settings())
        self.go(0)
        self.refresh_all()
        t = QTimer(self)  # re-evaluate due dates every 30 minutes (date may roll over)
        t.timeout.connect(self.refresh_all)
        t.start(30 * 60 * 1000)

    # ---------- helpers ----------
    def page(self, title, subtitle):
        w = QWidget()
        w.setObjectName("page")
        v = QVBoxLayout(w)
        v.setContentsMargins(26, 20, 26, 20)
        v.setSpacing(14)
        t = QLabel(title)
        t.setObjectName("title")
        s = QLabel(subtitle)
        s.setObjectName("subtitle")
        hdr = QVBoxLayout()
        hdr.setSpacing(2)
        hdr.addWidget(t)
        hdr.addWidget(s)
        v.addLayout(hdr)
        return w, v

    def view_data(self, fy=None):
        """Data as seen for a chosen FY: if that FY starts before the 'Track from' setting,
        the FY is shown/checked in full anyway (the setting only controls the Dashboard)."""
        d = self.store.data
        start = f"{self.fy if fy is None else fy}-04"
        if start < track_from(d):
            return dict(d, settings=dict(d["settings"], trackFrom=start))
        return d

    def go(self, k):
        self.stack.setCurrentIndex(k)
        for i, b in enumerate(self.navs):
            b.setChecked(i == k)

    def save(self, msg=None):
        self.store.save()
        self.refresh_all()
        if msg:
            self.statusBar().showMessage(msg, 5000)

    def refresh_all(self):
        self.refresh_dashboard()
        self.refresh_grid()
        self.refresh_clients()
        d = self.store.data
        act = [c for c in d["clients"] if not c.get("inactive")]
        self.side_info.setText(f"{len(act)} clients · {sum(c.get('freq') == 'M' for c in act)} monthly · "
                               f"{sum(c.get('freq') == 'Q' for c in act)} QRMP · {sum(c.get('freq') == 'C' for c in act)} composition\nTracking from {period_label(track_from(d))}\n"
                               f"Today {fmt_date(today_str())}\nData: {os.path.basename(DATA_FILE)}")

    # ======================================================= DASHBOARD
    def build_dashboard(self):
        w, v = self.page("Dashboard", "What needs attention today — click a card to filter the action list")
        cards = QGridLayout()
        cards.setSpacing(14)
        self.cards = {
            "overdue": StatCard("overdue", "Overdue — NOT filed\n(confirmed on portal)", "#F87171", "#B91C1C"),
            "unverified": StatCard("unverified", "Past due — not yet\nchecked on portal", "#FB923C", "#C2410C"),
            "soon": StatCard("soon", "Due within 5 days", "#FCD34D", "#D97706"),
            "pending": StatCard("pending", "Pending — not near\ndue date yet", "#60A5FA", "#1D4ED8"),
            "nofreq": StatCard("nofreq", "Type not set\n(monthly / QRMP / composition)", "#94A3B8", "#475569"),
            "clients": StatCard("clients", "Clients", "#A78BFA", "#6D28D9"),
        }
        for i, c in enumerate(self.cards.values()):
            cards.addWidget(c, 0, i)
            c.clicked.connect(self.card_clicked)
        v.addLayout(cards)
        p = panel()
        pv = QVBoxLayout(p)
        pv.setContentsMargins(16, 14, 16, 14)
        top = QHBoxLayout()
        self.alert_title = QLabel("Action list")
        self.alert_title.setObjectName("panelTitle")
        top.addWidget(self.alert_title)
        top.addStretch()
        b_all = btn("Show overdue + due soon")
        b_all.clicked.connect(lambda: self.card_clicked("urgent"))
        b_xl = btn("⬇ Export to Excel", "green")
        b_xl.clicked.connect(self.export_excel)
        b_chk = btn("🌐 Check these on portal", "primary")
        b_chk.clicked.connect(lambda: (self.go(3), self.ck_open.setChecked(True)))
        for b in (b_all, b_chk, b_xl):
            top.addWidget(b)
        pv.addLayout(top)
        self.alerts = QTableWidget(0, 8)
        self.alerts.setHorizontalHeaderLabels(["Client", "GSTIN", "Frequency", "Return", "Period", "Due date", "Status", "Staff"])
        self.alerts.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.alerts.horizontalHeader().setStretchLastSection(True)
        self.alerts.verticalHeader().setVisible(False)
        self.alerts.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.alerts.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.alerts.cellDoubleClicked.connect(self.alert_open)
        for i, wd in enumerate((260, 140, 120, 80, 110, 95, 260)):
            self.alerts.setColumnWidth(i, wd)
        pv.addWidget(self.alerts)
        tip = QLabel("Double-click a row to mark it filed or to set the client's frequency.")
        tip.setObjectName("subtitle")
        pv.addWidget(tip)
        v.addWidget(p, 1)
        return w

    def card_clicked(self, key):
        if key == "clients":
            return self.go(2)
        self.alert_filter = key
        self.refresh_dashboard()

    def current_alerts(self):
        items = alerts_for(self.store.data, include_pending=True)
        if self.alert_filter == "urgent":
            return [x for x in items if x["code"] in ("overdue", "unverified", "soon", "nofreq")]
        return [x for x in items if x["code"] == self.alert_filter]

    def refresh_dashboard(self):
        d = self.store.data
        cnt = counts(d)
        for k in ("overdue", "unverified", "soon", "pending", "nofreq"):
            self.cards[k].set(cnt[k])
            self.cards[k].selected = (k == self.alert_filter)
            self.cards[k].update()
        self.cards["soon"].set(cnt["soon"], f"Due within {d['settings']['warnDays']} days")
        act = [c for c in d["clients"] if not c.get("inactive")]
        self.cards["clients"].set(len(act), f"Clients — {sum(c.get('freq') == 'M' for c in act)} monthly, "
                                            f"{sum(c.get('freq') == 'Q' for c in act)} QRMP, {sum(c.get('freq') == 'C' for c in act)} composition")
        titles = {"urgent": "Action list — overdue, not checked & due soon", "overdue": "Overdue — not filed (confirmed)",
                  "unverified": "Past due — not yet checked on portal", "soon": "Due soon", "pending": "Pending", "nofreq": "Frequency not set"}
        self.alert_title.setText(titles.get(self.alert_filter, "Action list"))
        items = self.current_alerts()
        self._alert_items = items
        t = self.alerts
        t.setRowCount(len(items))
        tint = {"overdue": "#FEE2E2", "unverified": "#FFEDD5", "soon": "#FEF3C7", "pending": "#EFF6FF", "nofreq": "#F1F5F9"}
        for r, x in enumerate(items):
            c = x["client"]
            if x["code"] == "nofreq":
                vals = [c.get("name") or "—", c["gstin"], "—", "", "", "", "Set monthly / QRMP / composition to start tracking", c.get("staff", "")]
            else:
                if x["code"] == "overdue":
                    st = f"{-x['days']} days overdue — NOT filed"
                elif x["code"] == "unverified":
                    st = f"{-x['days']} days past due — check portal"
                else:
                    st = "due TODAY" if x["days"] == 0 else f"{x['days']} days left"
                if x.get("timeBar") and x.get("timeBarDays", 999) < 180:
                    st += f"  (time-bar {fmt_date(x['timeBar'])})"
                vals = [c.get("name") or "—", c["gstin"], FREQ_LABEL[x["freq"]], RET_LABEL[x["ret"]], period_label(x["key"], x["freq"], x["ret"]),
                        fmt_date(x["due"]), st, c.get("staff", "")]
            for col, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                it.setBackground(QColor(tint.get(x["code"], "white")))
                if col == 6:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                    it.setForeground(QColor({"overdue": "#B91C1C", "unverified": "#C2410C", "soon": "#92400E"}.get(x["code"], NAVY)))
                t.setItem(r, col, it)
        if not items:
            t.setRowCount(1)
            msg = "No clients yet — go to Clients → Add clients." if not d["clients"] else "Nothing here — all clear. 🎉"
            it = QTableWidgetItem(msg)
            t.setItem(0, 0, it)
            t.setSpan(0, 0, 1, 8)
            self._alert_items = []
        else:
            t.clearSpans()

    def alert_open(self, row, col):
        if row >= len(self._alert_items):
            return
        x = self._alert_items[row]
        if x["code"] == "nofreq":
            self.edit_client(x["client"]["gstin"])
        else:
            self.edit_cell(x["client"]["gstin"], x["key"])

    # ======================================================= RETURN GRID
    def build_grid(self):
        w, v = self.page("Return Grid", "R1 = GSTR-1 · 3B = GSTR-3B · CMP = CMP-08 · R4 = GSTR-4 (annual, shown in March) — filed cells show the date of filing")
        f = QHBoxLayout()
        self.fy_box = QComboBox()
        for y in range(2017, current_fy() + 2):  # GST from July 2017
            self.fy_box.addItem(f"FY {fy_label(y)}", y)
        self.fy_box.setCurrentIndex(self.fy_box.findData(current_fy()))
        self.fy_box.currentIndexChanged.connect(self.fy_changed)
        f.addWidget(self.fy_box)
        seg = QHBoxLayout()
        seg.setSpacing(0)
        self.seg_btns = []
        grp = QButtonGroup(self)
        for k, t in (("all", "All"), ("M", "Monthly filers"), ("Q", "Quarterly (QRMP)"), ("C", "Composition"), ("", "Not classified")):
            b = btn(t, "seg")
            b.setCheckable(True)
            b.setChecked(k == "all")
            grp.addButton(b)
            b.clicked.connect(lambda _, kk=k: (setattr(self, "view", kk), self.refresh_grid()))
            seg.addWidget(b)
        f.addLayout(seg)
        self.ret_box = QComboBox()
        for t, k in (("All returns", "both"), ("GSTR-1 only", "GSTR1"), ("GSTR-3B only", "GSTR3B"), ("CMP-08 only", "CMP08"), ("GSTR-4 only", "GSTR4")):
            self.ret_box.addItem(t, k)
        self.ret_box.currentIndexChanged.connect(self.refresh_grid)
        f.addWidget(self.ret_box)
        self.staff_box = QComboBox()
        self.staff_box.currentIndexChanged.connect(self.refresh_grid)
        f.addWidget(self.staff_box)
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔍 Search name / GSTIN / city")
        self.search.textChanged.connect(self.refresh_grid)
        f.addWidget(self.search, 1)
        self.only_open = QCheckBox("Only open items")
        self.only_open.stateChanged.connect(self.refresh_grid)
        f.addWidget(self.only_open)
        v.addLayout(f)
        leg = QHBoxLayout()
        for code, label in (("filed", "Filed (date)"), ("late", "Filed late"), ("soon", "Due soon"), ("overdue", "Overdue – not filed"),
                            ("unverified", "Past due – not checked"), ("pending", "Pending"), ("future", "Period not over")):
            bg, fg, bd, dashed = PILL[code]
            l = QLabel(f"  {label}  ")
            l.setStyleSheet(f"background:{bg}; color:{fg}; border:1px {'dashed' if dashed else 'solid'} {bd}; border-radius:6px; padding:2px; font-size:8.5pt;")
            leg.addWidget(l)
        star = QLabel("  ✓* = filed, date not shown on portal search  ")
        star.setToolTip("The portal's Search Taxpayer table lists only the latest 10 returns of a year (so April/May dates are hidden).\n"
                        "These returns must have been filed because a later return is filed and, from Oct 2022, the portal\n"
                        "allows GSTR-1 / GSTR-3B only in sequence (sec 37(4) / 39(10)). Double-click a cell to enter the date if you have it.")
        star.setStyleSheet("color:#166534; font-size:8.5pt;")
        leg.addWidget(star)
        leg.addStretch()
        v.addLayout(leg)
        p = panel()
        pv = QVBoxLayout(p)
        pv.setContentsMargins(6, 6, 6, 6)
        self.grid = QTableWidget()
        self.grid.setItemDelegate(PillDelegate(self.grid))
        self.grid.verticalHeader().setVisible(False)
        self.grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.grid.setMouseTracking(True)
        self.grid.cellDoubleClicked.connect(self.grid_dbl)
        pv.addWidget(self.grid)
        v.addWidget(p, 1)
        hint = QLabel("Double-click a client to edit it, or a month to mark returns filed. Hover a cell for due date and details.")
        hint.setObjectName("subtitle")
        v.addWidget(hint)
        return w

    def fy_changed(self):
        self.fy = self.fy_box.currentData()
        self.refresh_grid()
        if hasattr(self, "pc_fy"):  # Portal Check reads the same year
            i = self.pc_fy.findData(min(self.fy, current_fy()))
            if i >= 0:
                self.pc_fy.setCurrentIndex(i)

    def filtered_clients(self):
        d = self.view_data()
        q = self.search.text().strip().lower() if hasattr(self, "search") else ""
        staff = self.staff_box.currentData() if hasattr(self, "staff_box") else ""
        out = []
        for c in d["clients"]:
            if self.view in ("M", "Q", "C") and c.get("freq") != self.view:
                continue
            if self.view == "" and c.get("freq"):
                continue
            if staff and c.get("staff", "") != staff:
                continue
            loc = " ".join(str((c.get("portal") or {}).get(k, "")) for k in ("district", "state", "legalName", "tradeName"))
            if q and q not in (c["gstin"] + " " + c.get("name", "") + " " + loc).lower():
                continue
            if hasattr(self, "only_open") and self.only_open.isChecked():
                if not any(cell_state(c, r, k, d)["code"] in ("overdue", "unverified", "soon", "pending", "nofreq")
                           for k in fy_months(self.fy) for r in RETURNS):
                    continue
            out.append(c)
        return out

    def refresh_grid(self):
        if not hasattr(self, "grid"):
            return
        d = self.view_data()
        staff = sorted({c.get("staff") for c in d["clients"] if c.get("staff")})
        cur = self.staff_box.currentData()
        self.staff_box.blockSignals(True)
        self.staff_box.clear()
        self.staff_box.addItem("All staff", "")
        for s in staff:
            self.staff_box.addItem(s, s)
        i = self.staff_box.findData(cur)
        self.staff_box.setCurrentIndex(max(0, i))
        self.staff_box.blockSignals(False)

        months = fy_months(self.fy)
        rets = RETURNS if self.ret_box.currentData() == "both" else [self.ret_box.currentData()]
        g = self.grid
        g.clearSpans()
        g.setColumnCount(13)
        now = today_str()[:7]
        g.setHorizontalHeaderLabels(["Client"] + [f"{MONTH_NAMES[int(k[5:]) - 1]}\n{k[:4]}" for k in months])
        for i, k in enumerate(months):
            hi = QTableWidgetItem(f"{MONTH_NAMES[int(k[5:]) - 1]}\n{k[:4]}")
            if k == now:
                hi.setBackground(QColor(GOLD))
            g.setHorizontalHeaderItem(i + 1, hi)
        g.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        g.setColumnWidth(0, 300)
        for i in range(1, 13):
            g.horizontalHeader().setSectionResizeMode(i, QHeaderView.Stretch)
        clients = self.filtered_clients()
        groups = [("M", "📅  Monthly filers — GSTR-1 & GSTR-3B", "#E0E7FF"),
                  ("Q", "🗂️  Quarterly filers (QRMP) — GSTR-1 & GSTR-3B shown in the quarter-end month", "#FCE7F3"),
                  ("C", "🧾  Composition dealers — CMP-08 quarterly (18th), GSTR-4 annual (30 June) shown in March", "#DCFCE7"),
                  ("", "❔  Type not set — choose Monthly / QRMP / Composition", "#F1F5F9")]
        rows = []
        for fk, label, color in groups:
            cs = sorted([c for c in clients if (c.get("freq") or "") == fk], key=lambda c: (c.get("name") or c["gstin"]).lower())
            if cs:
                rows.append(("hdr", f"{label}  ({len(cs)})", color))
                rows += [("c", c, None) for c in cs]
        g.setRowCount(len(rows))
        self._grid_rows = rows
        for r, (kind, obj, color) in enumerate(rows):
            if kind == "hdr":
                it = QTableWidgetItem(obj)
                it.setBackground(QColor(color))
                f = it.font()
                f.setBold(True)
                it.setFont(f)
                g.setItem(r, 0, it)
                g.setSpan(r, 0, 1, 13)
                g.setRowHeight(r, 30)
                continue
            c = obj
            p = c.get("portal") or {}
            loc = ", ".join(x for x in (p.get("district"), p.get("state")) if x)
            stat = p.get("status", "")
            line2 = f"{c['gstin']} · {FREQ_SHORT[c.get('freq', '')]}" + (f" · {c['staff']}" if c.get("staff") else "")
            line3 = (loc or "") + (f"  [{stat}]" if stat else "")
            chk = (d["checks"].get(c["gstin"]) or {}).get("last")
            it = QTableWidgetItem(f"{c.get('name') or '(no name)'}\n{line2}\n{line3 or ('Portal checked ' + fmt_date(chk) if chk else 'Not checked on portal yet')}")
            tip = [f"Legal name: {p.get('legalName', '')}", f"Trade name: {p.get('tradeName', '')}", f"Principal place: {p.get('address', '')}",
                   f"Status: {stat}", f"Last portal check: {fmt_date(chk) or 'never'}"] if p else ["Not yet checked on the GST portal"]
            it.setToolTip("\n".join(tip))
            if stat and stat.lower() != "active":
                it.setBackground(QColor("#FEE2E2"))
            if c.get("inactive"):
                it.setForeground(QColor("#94A3B8"))
            g.setItem(r, 0, it)
            for col, k in enumerate(months, start=1):
                pills, tips = [], []
                for ret in rets:
                    s = cell_state(c, ret, k, d)
                    code = s["code"]
                    if code == "na":
                        continue
                    if code in ("filed", "late"):
                        txt = "✓*" if s.get("inferred") else ddmm(s["rec"].get("date"))
                    elif code in ("overdue", "unverified"):
                        txt = f"{-s['days']}d" if code == "overdue" else "?"
                    elif code == "soon":
                        txt = "today" if s["days"] == 0 else f"{s['days']}d"
                    elif code == "pending":
                        txt = "•"
                    elif code == "nofreq":
                        txt = "?"
                    else:
                        txt = ""
                    pills.append((RET_SHORT[ret], txt, code))
                    tips.append(self.cell_tip(c, ret, k, s))
                if not pills and eff_freq(c, k) in ("Q", "C"):
                    pills = [("", "", "qmid")]
                    tips = ["QRMP — no GSTR-1 / GSTR-3B for this month" if eff_freq(c, k) == "Q" else "Composition — nothing due for this month"]
                it = QTableWidgetItem("")
                it.setData(PillDelegate.ROLE, pills)
                it.setToolTip("\n\n".join(tips))
                g.setItem(r, col, it)
            g.setRowHeight(r, 62)

    def cell_tip(self, c, ret, k, s):
        t = f"{RET_LABEL[ret]} {period_label(k, s.get('freq', ''), ret)}"
        if s.get("due"):
            t += f" — due {fmt_date(s['due'])}"
        code = s["code"]
        if s.get("inferred"):
            t += ("\nFILED — date not available: the portal's Search Taxpayer table lists only the latest 10 returns of a year."
                  "\nIt must have been filed, because a later return is filed and the portal allows filing only in sequence "
                  "(sec 37(4) / 39(10), from Oct 2022). Double-click to enter the date if you have it.")
        elif code in ("filed", "late"):
            t += f"\nFiled on {fmt_date(s['rec'].get('date')) or '(date not recorded)'}"
            if code == "late":
                t += f"  — late by {s['lateBy']} day(s)"
        elif code == "overdue":
            t += f"\nNOT FILED as per portal check on {fmt_date(s.get('checkedAt'))} — {-s['days']} day(s) overdue"
        elif code == "unverified":
            t += f"\nPast due by {-s['days']} day(s); no filing recorded — run Portal Check"
        elif code in ("soon", "pending"):
            t += f"\nNot filed — {s['days']} day(s) left"
        elif code == "nofreq":
            t += "\nSet the client's filing frequency"
        if s.get("timeBar"):
            t += f"\nCannot be filed after {fmt_date(s['timeBar'])} (3-year limit)"
        return t

    def grid_dbl(self, row, col):
        if row >= len(self._grid_rows):
            return
        kind, obj, _ = self._grid_rows[row]
        if kind != "c":
            return
        if col == 0:
            self.edit_client(obj["gstin"])
        else:
            k = fy_months(self.fy)[col - 1]
            if eff_freq(obj, k) in ("Q", "C") and not is_quarter_end(k):
                return
            self.edit_cell(obj["gstin"], k)

    def edit_cell(self, g, k):
        c = self.store.client(g)
        if c and CellDialog(self, self.store, c, k, self.view_data(fy_of_key(k))).exec_():
            self.save("Saved")

    def edit_client(self, g):
        c = self.store.client(g)
        if not c:
            return
        dlg = ClientDialog(self, c, self.fy)
        if dlg.exec_():
            if dlg.deleted:
                self.store.data["clients"] = [x for x in self.store.data["clients"] if x["gstin"] != g]
                self.store.data["status"].pop(g, None)
                self.store.data["checks"].pop(g, None)
            self.save("Client saved")

    # ======================================================= CLIENTS
    def build_clients(self):
        w, v = self.page("Clients", "Your GST return-filing clients — names, location, status and frequency come from the portal check")
        top = QHBoxLayout()
        for text, kind, fn in (("➕ Add / paste clients", "primary", self.add_clients), ("📥 Import from Excel", None, self.import_excel),
                               ("✏️ Edit", None, lambda: self.edit_client(self.sel_gstin())), ("🗑 Delete", "danger", self.delete_selected)):
            b = btn(text, kind)
            b.clicked.connect(fn)
            top.addWidget(b)
        top.addStretch()
        self.cl_search = QLineEdit()
        self.cl_search.setPlaceholderText("🔍 Search")
        self.cl_search.textChanged.connect(self.refresh_clients)
        top.addWidget(self.cl_search)
        v.addLayout(top)
        p = panel()
        pv = QVBoxLayout(p)
        pv.setContentsMargins(6, 6, 6, 6)
        self.cl_table = QTableWidget(0, 10)
        self.cl_table.setHorizontalHeaderLabels(["Name", "GSTIN", "Legal name", "Trade name", "Location", "GSTIN status",
                                                 "Frequency", "Staff", "Last portal check", "Principal place of business"])
        self.cl_table.verticalHeader().setVisible(False)
        self.cl_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.cl_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.cl_table.setSortingEnabled(True)
        self.cl_table.horizontalHeader().setStretchLastSection(True)
        for i, wd in enumerate((220, 150, 200, 170, 160, 105, 190, 100, 120)):
            self.cl_table.setColumnWidth(i, wd)
        self.cl_table.cellDoubleClicked.connect(lambda r, c: self.edit_client(self.cl_table.item(r, 1).text()))
        pv.addWidget(self.cl_table)
        v.addWidget(p, 1)
        return w

    def refresh_clients(self):
        if not hasattr(self, "cl_table"):
            return
        q = self.cl_search.text().lower()
        t = self.cl_table
        t.setSortingEnabled(False)
        cs = [c for c in self.store.data["clients"] if not q or q in json.dumps(c, ensure_ascii=False).lower()]
        t.setRowCount(len(cs))
        for r, c in enumerate(cs):
            p = c.get("portal") or {}
            chk = (self.store.data["checks"].get(c["gstin"]) or {}).get("last", "")
            freq = FREQ_LABEL[c.get("freq", "")] + (" (portal)" if c.get("freqSource") == "portal" else " (guessed)" if c.get("freqSource") == "guessed" else "")
            vals = [c.get("name", ""), c["gstin"], p.get("legalName", ""), p.get("tradeName", ""),
                    ", ".join(x for x in (p.get("district"), p.get("state")) if x) or STATE_CODES.get(c["gstin"][:2], ""),
                    p.get("status", ""), freq, c.get("staff", ""), fmt_date(chk), p.get("address", "")]
            for col, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if col == 5 and val:
                    it.setForeground(QColor("#166534" if val.lower() == "active" else "#DC2626"))
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                if col == 6:
                    it.setForeground(QColor({"M": "#1D4ED8", "Q": "#BE185D", "C": "#15803D"}.get(c.get("freq", ""), "#64748B")))
                t.setItem(r, col, it)
        t.setSortingEnabled(True)

    def sel_gstin(self):
        r = self.cl_table.currentRow()
        return self.cl_table.item(r, 1).text() if r >= 0 and self.cl_table.item(r, 1) else None

    def add_clients(self):
        dlg = AddClientsDialog(self)
        if dlg.exec_():
            a, u = self.store.add_or_update(dlg.rows())
            self.save(f"{a} added, {u} updated")

    def import_excel(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import clients from Excel", "", "Excel (*.xlsx *.xlsm);;CSV (*.csv)")
        if not path:
            return
        try:
            if path.lower().endswith(".csv"):
                text = open(path, encoding="utf-8-sig").read()
            else:
                import openpyxl
                ws = openpyxl.load_workbook(path, read_only=True, data_only=True).active
                text = "\n".join("\t".join("" if v is None else str(v) for v in row) for row in ws.iter_rows(values_only=True))
            rows = parse_client_rows(text)
            a, u = self.store.add_or_update(rows)
            self.save(f"Imported: {a} added, {u} updated")
            QMessageBox.information(self, "Import", f"{len(rows)} GSTIN(s) found.\n{a} added, {u} updated.")
        except Exception as e:
            QMessageBox.warning(self, "Import failed", str(e))

    def delete_selected(self):
        rows = sorted({i.row() for i in self.cl_table.selectedItems()})
        gs = [self.cl_table.item(r, 1).text() for r in rows]
        if not gs or QMessageBox.question(self, "Delete", f"Delete {len(gs)} client(s) and their history?") != QMessageBox.Yes:
            return
        self.store.data["clients"] = [c for c in self.store.data["clients"] if c["gstin"] not in gs]
        for g in gs:
            self.store.data["status"].pop(g, None)
            self.store.data["checks"].pop(g, None)
        self.save(f"{len(gs)} deleted")

    # ======================================================= PORTAL CHECK
    def build_portal(self):
        w, v = self.page("Portal Check", "Reads name, location, GSTIN status, return type (monthly / QRMP / composition) and filing dates from the GST portal")
        p = panel()
        pv = QVBoxLayout(p)
        pv.setContentsMargins(20, 16, 20, 16)
        self.mode_public = QRadioButton("Public search — no login  (recommended)")
        self.mode_login = QRadioButton("After login — no captcha")
        self.mode_public.setChecked(True)
        self.mode_group = QButtonGroup(self)  # separate from the "which clients" choice
        self.mode_group.addButton(self.mode_public)
        self.mode_group.addButton(self.mode_login)
        mrow = QHBoxLayout()
        mrow.addWidget(QLabel("<b>Mode:</b>"))
        mrow.addWidget(self.mode_public)
        mrow.addWidget(self.mode_login)
        mrow.addStretch()
        pv.addLayout(mrow)
        steps = QLabel()
        self.steps_lbl = steps

        def show_steps():
            if self.mode_public.isChecked():
                steps.setText(
                    "<b>How it works (public search)</b><ol style='margin-left:-20px'>"
                    "<li>Click <b>Start</b> — a browser opens at Search Taxpayer with the first client's GSTIN already filled in "
                    "and the cursor in the captcha box.</li>"
                    "<li><b>Type the captcha and press Enter</b> — in the browser. Nothing to click in this program.</li>"
                    "<li>The program reads everything, loads the next client and puts the cursor back in the captcha box. "
                    "Wrong captcha? Just type it again. Use <b>⏭ Skip client</b> to leave one out.</li></ol>")
            else:
                steps.setText(
                    "<b>How it works (after login)</b><ol style='margin-left:-20px'>"
                    "<li>Click <b>Start</b> — a browser window opens at the GST login page.</li>"
                    "<li><b>Log in yourself</b> (captcha once). The program detects the login and opens "
                    "<b>Search Taxpayer → Search by GSTIN/UIN</b> by itself.</li>"
                    "<li>Every client is then searched on the same page with no further captcha. "
                    "(<b>▶ Continue</b> is only needed if the program asks for it.)</li></ol>"
                    "<span style='color:#64748B'>Your login ID and password are typed only in the browser; this program never sees or stores them.</span>")
        self.mode_public.toggled.connect(show_steps)
        show_steps()
        steps.setWordWrap(True)
        pv.addWidget(steps)
        opt = QHBoxLayout()
        self.ck_open = QRadioButton("Clients with past-due / unchecked returns")
        self.ck_all = QRadioButton("All active clients")
        self.ck_new = QRadioButton("Clients never checked")
        self.ck_open.setChecked(True)
        self.ck_group = QButtonGroup(self)
        for r in (self.ck_open, self.ck_all, self.ck_new):
            self.ck_group.addButton(r)
            opt.addWidget(r)
        opt.addStretch()
        opt.addWidget(QLabel("Read filing data from:"))
        self.pc_fy = QComboBox()
        for y in range(2017, current_fy() + 1):  # GST from July 2017
            self.pc_fy.addItem(f"FY {fy_label(y)}" + (" (current)" if y == current_fy() else "") + " onwards", y)
        self.pc_fy.setCurrentIndex(self.pc_fy.findData(min(fy_of_key(track_from(self.store.data)), current_fy())))
        self.pc_fy.setToolTip("Every financial year from this one up to the current year is read from the portal.\n"
                              "Changing the year on the Return Grid sets this too.")
        opt.addWidget(self.pc_fy)
        opt.addSpacing(16)
        opt.addWidget(QLabel("Pause between clients (sec):"))
        self.pace = QSpinBox()
        self.pace.setRange(2, 30)
        self.pace.setValue(4)
        opt.addWidget(self.pace)
        pv.addLayout(opt)
        row = QHBoxLayout()
        self.b_start = btn("🚀 Start", "primary")
        self.b_cont = btn("▶ Continue", "gold")
        self.b_pause = btn("⏸ Pause")
        self.b_stop = btn("⏹ Stop", "danger")
        self.b_close = btn("✖ Close browser")
        self.b_skip = btn("⏭ Skip client")
        self.b_skip.clicked.connect(lambda: self.worker and (self.worker.skip(), self.log("warn", "Skipping this client…")))
        self.b_start.clicked.connect(self.portal_start)
        self.b_cont.clicked.connect(self.portal_continue)
        self.b_pause.clicked.connect(self.portal_pause)
        self.b_stop.clicked.connect(self.portal_stop)
        self.b_close.clicked.connect(self.portal_close)
        for b in (self.b_start, self.b_skip, self.b_cont, self.b_pause, self.b_stop, self.b_close):
            row.addWidget(b)
        row.addStretch()
        pv.addLayout(row)
        self.instr = QLabel("Ready.")
        self.instr.setWordWrap(True)
        self.instr.setStyleSheet(f"background:{CREAM}; color:{NAVY}; border-left:5px solid {GOLD}; border-radius:8px; padding:10px; font-size:10.5pt;")
        pv.addWidget(self.instr)
        self.prog = QProgressBar()
        self.prog.setFormat("%v of %m clients")
        pv.addWidget(self.prog)
        v.addWidget(p)
        lp = panel()
        lv = QVBoxLayout(lp)
        lv.setContentsMargins(16, 12, 16, 12)
        t = QLabel("Activity log")
        t.setObjectName("panelTitle")
        lv.addWidget(t)
        self.logbox = QTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setStyleSheet("background:#0F172A; color:#E2E8F0; font-family:Consolas,monospace; font-size:9.5pt; border-radius:10px;")
        lv.addWidget(self.logbox)
        v.addWidget(lp, 1)
        self.portal_buttons(False)
        return w

    def portal_buttons(self, running, waiting=False):
        """running = a check is in progress. The browser may stay open between checks."""
        browser = self.worker is not None
        self.b_start.setEnabled(not running)
        self.b_start.setText("🚀 Start again (same browser)" if browser and not running else "🚀 Start")
        self.b_cont.setEnabled(running and waiting)
        public = self.worker.mode == "public" if self.worker else self.mode_public.isChecked()
        self.b_cont.setVisible(not public)
        self.b_skip.setVisible(public)
        self.b_skip.setEnabled(running)
        self.mode_public.setEnabled(not browser)
        self.mode_login.setEnabled(not browser)
        self.b_pause.setEnabled(running)
        self.b_stop.setEnabled(running)
        self.b_close.setEnabled(browser)

    def log(self, level, msg):
        color = {"ok": "#4ADE80", "warn": "#FBBF24", "error": "#F87171", "info": "#93C5FD", "user": "#F0ABFC"}.get(level, "#E2E8F0")
        self.logbox.append(f"<span style='color:#64748B'>{time.strftime('%H:%M:%S')}</span>  <span style='color:{color}'>{msg}</span>")

    def portal_list(self):
        d = self.view_data(self.pc_fy.currentData())
        if self.ck_open.isChecked():
            seen = []
            for x in alerts_for(d):
                if x["code"] in ("unverified", "overdue") and x["client"]["gstin"] not in seen:
                    seen.append(x["client"]["gstin"])
            return seen
        if self.ck_new.isChecked():
            return [c["gstin"] for c in d["clients"] if not c.get("inactive") and not (d["checks"].get(c["gstin"]) or {}).get("last")]
        return [c["gstin"] for c in d["clients"] if not c.get("inactive")]

    def portal_start(self):
        gs = self.portal_list()
        if not gs:
            QMessageBox.information(self, "Portal check", "No clients to check for this choice.")
            return
        self.prog.setMaximum(len(gs))
        self.prog.setValue(0)
        from_fy = self.pc_fy.currentData()
        self.b_pause.setText("⏸ Pause")
        names = {c["gstin"]: c.get("name", "") for c in self.store.data["clients"]}
        if self.worker is not None and self.worker.isRunning():  # browser already open -> reuse it
            self.log("info", f"New check of {len(gs)} client(s) in the same browser.")
            self.worker.paused = False
            self.worker.submit(gs, from_fy, self.pace.value(), names)
            self.portal_buttons(True)
            self.instr.setText("Starting…")
            return
        self.log("info", f"Starting check of {len(gs)} client(s).")
        mode = "public" if self.mode_public.isChecked() else "login"
        self.worker = PortalWorker(gs, from_fy, self.pace.value(), mode=mode, names=names)
        w = self.worker
        w.log.connect(self.log)
        w.progress.connect(self.portal_progress)
        w.result.connect(self.portal_result)
        w.failed.connect(lambda g, why: self.log("error", f"{g}: not done — {why}"))
        w.need_user.connect(self.portal_need_user)
        w.done.connect(self.portal_done)
        w.finished.connect(self.portal_thread_ended)
        self.portal_buttons(True)
        self.instr.setText("Opening the browser…")
        w.start()

    def portal_need_user(self, msg):
        if not msg:
            self.instr.setText("Working… please don't use the GST browser tab until it finishes.")
            self.portal_buttons(True, waiting=False)
            return
        self.instr.setText("👉 " + msg)
        self.log("user", msg.replace("\n", " "))
        self.portal_buttons(True, waiting=True)
        QApplication.alert(self)

    def portal_continue(self):
        if self.worker:
            self.portal_buttons(True, waiting=False)
            self.instr.setText("Working… please don't use the GST browser tab until it finishes.")
            self.worker.go_evt.set()

    def portal_pause(self):
        if not self.worker:
            return
        self.worker.paused = not self.worker.paused
        self.b_pause.setText("▶ Resume" if self.worker.paused else "⏸ Pause")
        self.log("warn", "Paused." if self.worker.paused else "Resumed.")

    def portal_stop(self):
        if self.worker:
            self.worker.abort()
            self.log("warn", "Stopping this check… (browser stays open)")

    def portal_close(self):
        if self.worker:
            self.worker.stop()
            self.log("warn", "Closing the browser…")

    def portal_progress(self, i, n, g):
        self.prog.setValue(i)
        if g:
            c = self.store.client(g) or {}
            extra = "  —  👉 type the captcha in the browser and press <b>Enter</b>" if (self.worker and self.worker.mode == "public") else ""
            self.instr.setText(f"Checking {i + 1} of {n}:  <b>{c.get('name') or ''}</b>  {g}{extra}")

    def portal_result(self, res):
        try:
            self._portal_result(res)
        except Exception as e:
            log_error(e)
            self.log("error", f"{res.get('gstin')}: data saved, but showing it failed ({type(e).__name__}: {e})")

    def _portal_result(self, res):
        out = self.store.apply_portal_result(res)
        if not out:
            return
        c, n, msg = out
        self.store.save()
        filed = sorted([e for e in res["entries"] if e["filed"]], key=lambda e: e["key"], reverse=True)

        def last(ret):
            e = next((x for x in filed if x["ret"] == ret), None)
            return f"{RET_LABEL[ret]} {period_label(e['key'], c.get('freq'), ret)} filed {fmt_date(e['date'])}" if e else f"{RET_LABEL[ret]}: none found"
        r1, r2 = COMPOSITION_RETURNS if c.get("freq") == "C" else REGULAR_RETURNS
        p = res["profile"]
        self.log("ok", f"✔ {c.get('name') or c['gstin']} — {', '.join(x for x in (p.get('district'), p.get('state')) if x)} · "
                       f"{p.get('status', '')} · {FREQ_LABEL[c.get('freq', '')]} ({msg or 'type unchanged'}) · {last(r1)} · {last(r2)} · {n} new")
        self.refresh_all()

    def portal_done(self, msg):
        self.log("ok" if msg.startswith("Finished") else "warn", msg)
        self.instr.setText(msg + "  See Dashboard for what still needs attention.<br>"
                           "The browser stays open and logged in — choose clients / year and click <b>🚀 Start again</b> "
                           "for another check, or <b>✖ Close browser</b> when you are done.")
        self.b_pause.setText("⏸ Pause")
        self.portal_buttons(False)
        self.refresh_all()

    def portal_thread_ended(self):
        self.worker = None
        self.portal_buttons(False)
        self.instr.setText("Browser closed. Click 🚀 Start for a new check (you will log in again).")
        self.log("info", "Browser closed.")

    # ======================================================= SETTINGS
    def closeEvent(self, e):
        if self.worker:
            self.worker.stop()
            self.worker.wait(5000)
        e.accept()

    def build_settings(self):
        w, v = self.page("Settings", "Due-date extensions, alert window, backups")
        p = panel()
        pv = QVBoxLayout(p)
        pv.setContentsMargins(20, 16, 20, 16)
        form = QFormLayout()
        self.st_warn = QSpinBox()
        self.st_warn.setRange(1, 30)
        self.st_warn.setValue(self.store.data["settings"]["warnDays"])
        self.st_from = QLineEdit(track_from(self.store.data))
        self.st_from.setPlaceholderText("YYYY-MM")
        form.addRow("Highlight as 'due soon' within (days)", self.st_warn)
        form.addRow("Track from month (earlier periods ignored)", self.st_from)
        pv.addLayout(form)
        t = QLabel("Due-date extensions")
        t.setObjectName("panelTitle")
        pv.addWidget(t)
        info = QLabel("Built in: GSTR-1 — 11th (monthly) / 13th after quarter (QRMP);  GSTR-3B — 20th (monthly) / 22nd or 24th after quarter (QRMP, by state);  "
                      "CMP-08 — 18th after quarter;  GSTR-4 — 30 June after the FY.\n"
                      "Add notified extensions below.  Return: GSTR1 / GSTR3B / CMP08 / GSTR4 · Period: YYYY-MM (quarter-end month for QRMP and CMP-08; "
                      "March of the FY for GSTR-4) · Applies: ALL, M (monthly), Q (QRMP), QA (QRMP 22nd states), QB (QRMP 24th states), C (composition) · Date: dd/mm/yyyy")
        info.setWordWrap(True)
        info.setObjectName("subtitle")
        pv.addWidget(info)
        self.ov = QTableWidget(0, 5)
        self.ov.setHorizontalHeaderLabels(["Return", "Period", "Applies to", "Extended due date", "Notification / note"])
        self.ov.horizontalHeader().setStretchLastSection(True)
        self.ov.verticalHeader().setVisible(False)
        self.ov.setMinimumHeight(170)
        pv.addWidget(self.ov)
        r = QHBoxLayout()
        a, d, s = btn("➕ Add row"), btn("Remove row", "danger"), btn("💾 Save settings", "primary")
        a.clicked.connect(lambda: self.ov_add({"ret": "GSTR3B", "period": "", "applies": "ALL", "date": "", "note": ""}))
        d.clicked.connect(lambda: self.ov.removeRow(self.ov.currentRow()) if self.ov.currentRow() >= 0 else None)
        s.clicked.connect(self.save_settings)
        for b in (a, d):
            r.addWidget(b)
        r.addStretch()
        r.addWidget(s)
        pv.addLayout(r)
        v.addWidget(p)
        p2 = panel()
        p2v = QHBoxLayout(p2)
        p2v.setContentsMargins(20, 16, 20, 16)
        lab = QLabel(f"<b>Data &amp; backup</b><br><span style='color:#64748B'>Data file: {DATA_FILE}<br>"
                     "Backups are compatible with the Chrome extension (Backup / Restore there too).</span>")
        lab.setWordWrap(True)
        p2v.addWidget(lab, 1)
        for text, kind, fn in (("⬇ Export Excel report", "green", self.export_excel), ("💾 Backup", None, self.backup),
                               ("♻ Restore / import extension backup", None, self.restore)):
            b = btn(text, kind)
            b.clicked.connect(fn)
            p2v.addWidget(b)
        v.addWidget(p2)
        v.addStretch()
        for o in self.store.data["overrides"]:
            self.ov_add(o)
        return w

    def ov_add(self, o):
        r = self.ov.rowCount()
        self.ov.insertRow(r)
        for c, val in enumerate((o.get("ret", ""), o.get("period", ""), o.get("applies", "ALL"), fmt_date(o.get("date", "")), o.get("note", ""))):
            self.ov.setItem(r, c, QTableWidgetItem(val))

    def save_settings(self):
        d = self.store.data
        d["settings"]["warnDays"] = self.st_warn.value()
        tf = self.st_from.text().strip()
        d["settings"]["trackFrom"] = tf if re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", tf) else ""
        ovs = []
        for r in range(self.ov.rowCount()):
            get = lambda c: (self.ov.item(r, c).text().strip() if self.ov.item(r, c) else "")
            ret = get(0).upper().replace("-", "")
            per, ap, dt = get(1), get(2).upper() or "ALL", parse_date(get(3))
            if ret in RETURNS and re.fullmatch(r"20\d{2}-\d{2}", per) and dt and ap in ("ALL", "M", "Q", "QA", "QB", "C"):
                ovs.append({"ret": ret, "period": per, "applies": ap, "date": dt, "note": get(4)})
        d["overrides"] = ovs
        self.save(f"Settings saved — {len(ovs)} extension(s)")

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, "Backup", f"GST_tracker_backup_{today_str()}.json", "JSON (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(dict(app="gst-helper-tracker", v=1, **self.store.data), f, indent=1, ensure_ascii=False)
            self.statusBar().showMessage("Backup saved", 5000)

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore backup", "", "JSON (*.json)")
        if not path:
            return
        try:
            j = json.load(open(path, encoding="utf-8"))
            if not isinstance(j.get("clients"), list):
                raise ValueError("Not a tracker backup file")
            if QMessageBox.question(self, "Restore", f"Replace current data with this backup ({len(j['clients'])} clients)?") == QMessageBox.Yes:
                self.store.load_dict(j)
                self.save("Backup restored")
        except Exception as e:
            QMessageBox.warning(self, "Restore failed", str(e))

    # ======================================================= EXCEL REPORT
    def export_excel(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Excel report", f"GST_Filing_Status_{today_str()}.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        try:
            write_excel(path, self.view_data(), self.fy)
            self.statusBar().showMessage(f"Saved {path}", 6000)
            if sys.platform.startswith("win"):
                os.startfile(path)
        except Exception as e:
            QMessageBox.warning(self, "Export failed", str(e))


def write_excel(path, d, fy):
    import openpyxl
    from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    wb = openpyxl.Workbook()
    hdr_fill, hdr_font = PatternFill("solid", fgColor="0B1F3A"), Font(color="FFFFFF", bold=True)
    thin = Side(style="thin", color="E2E8F0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    fills = {k: PatternFill("solid", fgColor=v[0].lstrip("#")) for k, v in PILL.items()}
    fonts = {k: Font(color=v[1].lstrip("#"), bold=k in ("overdue", "soon")) for k, v in PILL.items()}

    def header(ws, cols, widths):
        ws.append(cols)
        for i, w in enumerate(widths, 1):
            c = ws.cell(row=ws.max_row, column=i)
            c.fill, c.font, c.alignment = hdr_fill, hdr_font, Alignment(horizontal="center", vertical="center", wrap_text=True)
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = ws.cell(row=ws.max_row + 1, column=3)

    # Sheet 1: filing status
    ws = wb.active
    ws.title = f"Status FY {fy_label(fy)}"
    months = fy_months(fy)
    cols = ["Client", "GSTIN", "Frequency", "Location", "Staff"]
    for k in months:
        for r in REGULAR_RETURNS:
            cols.append(f"{RET_SHORT[r]} {MONTH_NAMES[int(k[5:]) - 1]}-{k[2:4]}")
    header(ws, cols, [32, 18, 12, 20, 12] + [11] * 24)
    for fk in ("M", "Q", ""):
        for c in sorted([c for c in d["clients"] if (c.get("freq") or "") == fk], key=lambda c: (c.get("name") or "").lower()):
            p = c.get("portal") or {}
            row = [c.get("name", ""), c["gstin"], FREQ_LABEL[c.get("freq", "")], ", ".join(x for x in (p.get("district"), p.get("state")) if x), c.get("staff", "")]
            codes = []
            for k in months:
                for r in REGULAR_RETURNS:
                    s = cell_state(c, r, k, d)
                    code = s["code"]
                    if code in ("filed", "late"):
                        txt = fmt_date(s["rec"].get("date")) or ("Filed (date n/a)" if s.get("inferred") else "Filed")
                    elif code in ("overdue", "unverified"):
                        txt = ("NOT FILED " if code == "overdue" else "Check? ") + f"{-s['days']}d"
                    elif code == "soon":
                        txt = f"Due in {s['days']}d"
                    elif code == "pending":
                        txt = "Pending"
                    elif code == "nofreq":
                        txt = "Freq?"
                    else:
                        txt = ""
                    row.append(txt)
                    codes.append(code)
            ws.append(row)
            rr = ws.max_row
            for i, code in enumerate(codes):
                cell = ws.cell(row=rr, column=6 + i)
                cell.border = border
                cell.alignment = Alignment(horizontal="center")
                if code in fills and code != "future":
                    cell.fill, cell.font = fills[code], fonts[code]
    # Sheet 1b: composition dealers
    wsc = wb.create_sheet(f"Composition FY {fy_label(fy)}")
    qends = [k for k in months if is_quarter_end(k)]
    header(wsc, ["Client", "GSTIN", "Location", "Staff"] + [f"CMP-08 {QUARTER_NAMES[int(k[5:])]} {k[:4]}" for k in qends] + [f"GSTR-4 FY {fy_label(fy)}"],
           [32, 18, 20, 12] + [16] * 5)
    for c in sorted([c for c in d["clients"] if c.get("freq") == "C"], key=lambda c: (c.get("name") or "").lower()):
        p = c.get("portal") or {}
        row = [c.get("name", ""), c["gstin"], ", ".join(x for x in (p.get("district"), p.get("state")) if x), c.get("staff", "")]
        codes = []
        for r, k in [("CMP08", k) for k in qends] + [("GSTR4", months[-1])]:
            s = cell_state(c, r, k, d)
            code = s["code"]
            txt = (fmt_date(s["rec"].get("date")) or "Filed") if code in ("filed", "late") else \
                  (("NOT FILED " if code == "overdue" else "Check? ") + f"{-s['days']}d") if code in ("overdue", "unverified") else \
                  f"Due in {s['days']}d" if code == "soon" else "Pending" if code == "pending" else ""
            row.append(txt)
            codes.append(code)
        wsc.append(row)
        for i, code in enumerate(codes):
            cell = wsc.cell(row=wsc.max_row, column=5 + i)
            cell.border, cell.alignment = border, Alignment(horizontal="center")
            if code in fills and code != "future":
                cell.fill, cell.font = fills[code], fonts[code]
    # Sheet 2: action list
    ws2 = wb.create_sheet("Action list")
    header(ws2, ["Client", "GSTIN", "Frequency", "Return", "Period", "Due date", "Status", "Days", "Staff"], [32, 18, 14, 10, 14, 12, 26, 8, 12])
    for x in alerts_for(d, include_pending=True):
        c = x["client"]
        if x["code"] == "nofreq":
            ws2.append([c.get("name", ""), c["gstin"], "Not set", "", "", "", "Set frequency", "", c.get("staff", "")])
            code = "nofreq"
        else:
            ws2.append([c.get("name", ""), c["gstin"], FREQ_LABEL[x["freq"]], RET_LABEL[x["ret"]], period_label(x["key"], x["freq"], x["ret"]),
                        fmt_date(x["due"]), STATUS_TXT[x["code"]], x["days"], c.get("staff", "")])
            code = x["code"]
        cell = ws2.cell(row=ws2.max_row, column=7)
        cell.fill, cell.font = fills.get(code, fills["future"]), fonts.get(code, fonts["future"])
    # Sheet 3: clients
    ws3 = wb.create_sheet("Clients")
    header(ws3, ["Name", "GSTIN", "Legal name", "Trade name", "District", "State", "GSTIN status", "Constitution", "Frequency",
                 "Staff", "Registered", "Principal place of business", "Last portal check"],
           [30, 18, 30, 26, 16, 16, 12, 22, 16, 12, 12, 50, 14])
    for c in d["clients"]:
        p = c.get("portal") or {}
        ws3.append([c.get("name", ""), c["gstin"], p.get("legalName", ""), p.get("tradeName", ""), p.get("district", ""), p.get("state", ""),
                    p.get("status", ""), p.get("constitution", ""), FREQ_LABEL[c.get("freq", "")], c.get("staff", ""), p.get("regDate", ""),
                    p.get("address", ""), fmt_date((d["checks"].get(c["gstin"]) or {}).get("last", ""))])
    wb.save(path)


ERROR_LOG = os.path.join(BASE_DIR, "gst_tracker_errors.log")


def log_error(e, tb=None):
    import traceback
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
            f.write("".join(traceback.format_exception(type(e), e, tb or e.__traceback__)))
    except Exception:
        pass


def _excepthook(etype, value, tb):
    """Any unexpected error is logged and shown — the app keeps running instead of closing."""
    log_error(value, tb)
    try:
        QMessageBox.warning(None, APP_TITLE, f"An unexpected error occurred (the app keeps running):\n\n"
                                             f"{etype.__name__}: {value}\n\nDetails saved in {os.path.basename(ERROR_LOG)}")
    except Exception:
        pass


def main():
    sys.excepthook = _excepthook
    if hasattr(Qt, "AA_EnableHighDpiScaling"):
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyleSheet(QSS)
    win = MainWindow()
    win.show()
    app.exec_()


if __name__ == "__main__":
    main()

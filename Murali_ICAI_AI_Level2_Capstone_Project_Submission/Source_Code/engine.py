"""MigrateSure check engine. Rule-based, offline, never changes source files."""
import datetime as dt
import difflib
import hashlib
import io
import json
import re
from pathlib import Path

import pandas as pd
from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

try:
    from rapidfuzz import fuzz
except ImportError:  # slower standard-library fallback
    fuzz = None

VERSION = "1.0"
ERP_LABEL = "Prototype layout - verify against the new ERP system's official import template before use"
CORRECTION_NOTE = ("Correct the data in the source (legacy) system wherever possible. Recording a correction in this file "
                   "is allowed only by exception and with approval.")
# older column headings that are still recognised
ALIASES = {"legacy_ledger": ["tally_ledger"], "new_erp_account": ["oracle_natural_account"],
           "account_code": ["ledger_code", "legacy_code", "legacy_account_code"],
           "legacy_account_code": ["legacy_code", "account_code", "ledger_code"]}
# columns used when present
OPTIONAL = {"tb": ["account_code"], "mapping": ["legacy_account_code", "account_type"]}

# dataset key -> (title, required columns)
DATASETS = {
    "masters": ("Customers and suppliers", ["code", "name", "type", "gstin", "pan", "state", "address", "pin_code"]),
    "tb": ("Trial balance", ["ledger", "group", "debit", "credit"]),
    "mapping": ("Ledger mapping", ["legacy_ledger", "new_erp_account", "account_description"]),
    "ap": ("AP open invoices", ["party_code", "invoice_number", "invoice_date", "due_date", "amount"]),
    "ar": ("AR open invoices", ["party_code", "invoice_number", "invoice_date", "due_date", "amount"]),
}

STATE_CODES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
    "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur",
    "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
    "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
    "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka",
    "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
    "97": "Other Territory",
}
STATE_BY_NAME = {v.lower(): k for k, v in STATE_CODES.items()}

GSTIN_RE = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]")
PAN_RE = re.compile(r"[A-Z]{5}\d{4}[A-Z]")
PIN_RE = re.compile(r"[1-9]\d{5}")

# rule id -> (check, severity, suggested fix)
RULES = {
    "MD-01": ("Mandatory field missing or invalid", "High", "Fill in the field in the legacy system and re-export."),
    "MD-02": ("Exact duplicate party", "High", "Merge or remove the duplicate master."),
    "MD-03": ("Possible duplicate party", "Medium", "Confirm whether these are separate ledgers or true duplicates."),
    "MD-04": ("Invalid GSTIN format", "High", "Correct the GSTIN: state code, PAN, entity number, Z, last character."),
    "MD-05": ("Invalid PAN format", "High", "Correct the PAN: 5 letters, 4 digits, 1 letter."),
    "MD-06": ("Invalid PIN code", "Medium", "Enter a 6-digit PIN code."),
    "MD-07": ("PAN and GSTIN mismatch", "High", "Confirm the correct PAN and fix the wrong field."),
    "MD-08": ("GSTIN state code mismatch", "High", "Correct the State or the GSTIN so that they correspond."),
    "MD-09": ("Wrong GSTIN check digit", "High", "Verify the GSTIN against the registration certificate and correct it."),
    "LM-00": ("Mandatory field missing in mapping", "High", "Complete the mapping row."),
    "LM-01": ("Unmapped ledger", "High", "Map this ledger to an account in the new ERP system."),
    "LM-02": ("Ledger mapped to more than one account", "High", "Keep a single mapping for the ledger."),
    "LM-03": ("Legacy code matches, name differs", "Medium", "Confirm it is a rename and not a wrong or reused code."),
    "LM-04": ("Legacy code matches, name and account type differ", "High", "Correct the legacy code or the new ERP account."),
    "LM-05": ("Ledger name matches, legacy code differs", "High", "Confirm the legacy code and correct the mapping."),
    "LM-06": ("Matched by name only", "Medium", "Add the legacy account code to both files."),
    "TB-00": ("Missing or invalid trial balance field", "High", "Correct the trial balance extract."),
    "TB-01": ("Trial balance does not balance", "High", "Re-extract the trial balance from the legacy system."),
    "TB-02": ("Mapped total differs from trial balance", "High", "Look for ledgers dropped by the mapping."),
}
for _p, _n in (("AP", "supplier"), ("AR", "customer")):
    RULES.update({
        f"{_p}-00": ("Missing or invalid invoice field", "High", "Complete the field and re-export."),
        f"{_p}-01": ("Duplicate invoice number", "High", "Confirm in the legacy system; remove or renumber the duplicate."),
        f"{_p}-02": (f"Invoice for unknown {_n}", "High", f"Add the {_n} to the master or correct the code."),
        f"{_p}-03": ("Invalid date or after cut-over", "High", "Correct the date, or leave the invoice out of this batch."),
        f"{_p}-04": ("Due date before invoice date", "Medium", "Correct the due date."),
        f"{_p}-05": ("Zero or negative open amount", "Medium", "Check whether this item should be migrated."),
        f"{_p}-06": ("Control total difference", "High", "Look for missing or extra invoices and check the control ledger."),
    })

SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}
FINDING_COLUMNS = ["rule_id", "severity", "dataset", "record", "row", "field", "value", "check", "reason", "suggested_fix"]


# ---------- reading ----------
def norm_header(h):
    return re.sub(r"[^a-z0-9]+", "_", str(h).strip().lower()).strip("_")


def read_table(name, data):
    """Read an .xlsx or .csv file held in memory."""
    buf = io.BytesIO(data)
    if name.lower().endswith(".csv"):
        try:
            df = pd.read_csv(buf, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        except UnicodeDecodeError:
            buf.seek(0)
            df = pd.read_csv(buf, dtype=str, keep_default_na=False, encoding="cp1252")
    else:
        df = pd.read_excel(buf, dtype=object, keep_default_na=False)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def columns_for(key):
    return DATASETS[key][1] + OPTIONAL.get(key, [])


def auto_columns(df, key):
    """Guess the source column for each required column."""
    found = {norm_header(c): c for c in df.columns}
    return {need: next((found[n] for n in [need] + ALIASES.get(need, []) if n in found), None)
            for need in columns_for(key)}


def has_required(df, key):
    found = auto_columns(df, key)
    return all(found[c] for c in DATASETS[key][1])


def detect(name, df):
    """Return the data set a file belongs to, 'settings', or None if unsure."""
    heads = {norm_header(c) for c in df.columns}
    if {"setting", "value"} <= heads:
        return "settings"
    for key in ("masters", "tb", "mapping"):
        if has_required(df, key):
            return key
    if has_required(df, "ap"):  # AP and AR share headings, so use the file name
        words = set(re.findall(r"[a-z]+", Path(name).stem.lower()))
        is_ap = bool(words & {"ap", "payable", "payables", "creditors", "purchase", "supplier", "suppliers"})
        is_ar = bool(words & {"ar", "receivable", "receivables", "debtors", "sales", "customer", "customers"})
        if is_ap != is_ar:
            return "ap" if is_ap else "ar"
    return None


def apply_columns(df, key, colmap):
    missing = [c for c in DATASETS[key][1] if not colmap.get(c) or colmap[c] not in df.columns]
    if missing:
        raise ValueError(f"{DATASETS[key][0]}: choose a column for {', '.join(missing)}")
    out = pd.DataFrame({c: df[colmap[c]] for c in DATASETS[key][1]})
    for c in OPTIONAL.get(key, []):
        out[c] = df[colmap[c]] if colmap.get(c) in df.columns else ""
    out["_row"] = range(2, len(out) + 2)  # row number as seen in Excel
    blank = out[DATASETS[key][1]].apply(lambda r: all(text(v) == "" for v in r), axis=1) if len(out) else []
    return out[~blank] if len(out) else out


def text(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def number(v):
    s = text(v).replace(",", "")
    if s == "":
        return None
    try:
        n = float(s)
    except ValueError:
        return None
    return n if n == n and abs(n) != float("inf") else None


def date_value(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = text(v)
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def norm_name(name):
    s = name.lower().replace("&", " and ")
    s = re.sub(r"[.'`]", "", s)
    s = " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())
    s = re.sub(r"\b(private limited|pvt limited|private ltd|pvt ltd)\b", "", s)
    return " ".join(s.split())


GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check_digit(first14):
    """Mod-36 check character for the first 14 characters of a GSTIN."""
    total = 0
    for i, ch in enumerate(first14):
        quotient, remainder = divmod(GSTIN_CHARS.index(ch) * (1 if i % 2 == 0 else 2), 36)
        total += quotient + remainder
    return GSTIN_CHARS[(36 - total % 36) % 36]


# ---------- checks ----------
class Findings:
    def __init__(self):
        self.rows = []

    def add(self, rule, dataset, record, reason, row="", field="", value=""):
        check, severity, fix = RULES[rule]
        self.rows.append(dict(rule_id=rule, severity=severity, dataset=dataset, record=record, row=row,
                              field=field, value=text(value), check=check, reason=reason, suggested_fix=fix))

    def frame(self):
        df = pd.DataFrame(self.rows, columns=FINDING_COLUMNS)
        if len(df):
            df = df.sort_values(["severity", "rule_id", "record"],
                                key=lambda s: s.map(SEVERITY_ORDER) if s.name == "severity" else s.astype(str))
        return df.reset_index(drop=True)


def similar_pairs(items, threshold=90):
    """items: list of (index, normalised name). Yields index pairs with similar names."""
    items = [(i, n) for i, n in items if n]
    if fuzz:
        for a, (i, n) in enumerate(items):
            for j, m in items[a + 1:]:
                if fuzz.ratio(n, m, score_cutoff=threshold):
                    yield i, j
        return
    blocks = {}
    for i, n in items:
        blocks.setdefault(n[:2], []).append((i, n))
    for block in blocks.values():
        for a, (i, n) in enumerate(block):
            sm = difflib.SequenceMatcher(None, autojunk=False)
            sm.set_seq2(n)
            for j, m in block[a + 1:]:
                sm.set_seq1(m)
                t = threshold / 100
                if sm.real_quick_ratio() >= t and sm.quick_ratio() >= t and sm.ratio() >= t:
                    yield i, j


def check_masters(df, f):
    ds = DATASETS["masters"][0]
    recs = []
    for r in df.to_dict("records"):
        v = {c: text(r[c]) for c in DATASETS["masters"][1]}
        v["_row"] = r["_row"]
        v["gstin"], v["pan"] = v["gstin"].upper(), v["pan"].upper()
        v["type"] = v["type"].capitalize()
        recs.append(v)
    for v in recs:
        rec, row = v["code"] or f"row {v['_row']}", v["_row"]
        for c in ("code", "name", "type", "state", "address", "pin_code"):
            if not v[c]:
                f.add("MD-01", ds, rec, f"{c} is blank", row, c)
        if v["type"] and v["type"] not in ("Customer", "Supplier"):
            f.add("MD-01", ds, rec, "type must be Customer or Supplier", row, "type", v["type"])
        gst_ok = bool(GSTIN_RE.fullmatch(v["gstin"]))
        pan_ok = bool(PAN_RE.fullmatch(v["pan"]))
        if v["gstin"] and not gst_ok:
            f.add("MD-04", ds, rec, f"GSTIN does not match the 15-character pattern (length {len(v['gstin'])})", row, "gstin", v["gstin"])
        if gst_ok and gstin_check_digit(v["gstin"][:14]) != v["gstin"][14]:
            f.add("MD-09", ds, rec, "Last character does not match the GSTIN check digit", row, "gstin", v["gstin"])
        if v["pan"] and not pan_ok:
            f.add("MD-05", ds, rec, "PAN does not match the pattern AAAAA9999A", row, "pan", v["pan"])
        if v["pin_code"] and not PIN_RE.fullmatch(v["pin_code"]):
            f.add("MD-06", ds, rec, "PIN code is not 6 digits starting 1 to 9", row, "pin_code", v["pin_code"])
        if gst_ok and pan_ok and v["gstin"][2:12] != v["pan"]:
            f.add("MD-07", ds, rec, f"PAN inside GSTIN is {v['gstin'][2:12]}", row, "pan", v["pan"])
        if gst_ok and v["state"]:
            code = STATE_BY_NAME.get(v["state"].lower())
            if code != v["gstin"][:2]:
                named = STATE_CODES.get(v["gstin"][:2], "an unknown state")
                why = f"GSTIN code {v['gstin'][:2]} is {named}, but State is {v['state']}"
                f.add("MD-08", ds, rec, why, row, "state", v["state"])

    # exact duplicates: repeated code, or identical apart from the code
    exact, codes, bodies = set(), {}, {}
    for i, v in enumerate(recs):
        body = tuple(" ".join(v[c].lower().split()) for c in DATASETS["masters"][1][1:])
        if v["code"] and v["code"].upper() in codes:
            exact.add((codes[v["code"].upper()], i))
            f.add("MD-02", ds, v["code"], "The same code appears more than once", v["_row"], "code", v["code"])
        elif v["name"] and body in bodies:
            first = bodies[body]
            exact.add((first, i))
            f.add("MD-02", ds, v["code"], f"Identical to {recs[first]['code']} except for the code", v["_row"], "code", v["code"])
        codes.setdefault(v["code"].upper(), i)
        bodies.setdefault(body, i)

    # possible duplicates within the same type
    possible = {}
    for kind in ("Customer", "Supplier"):
        group = [i for i, v in enumerate(recs) if v["type"] == kind]
        by_gstin = {}
        for i in group:
            g = recs[i]["gstin"]
            if GSTIN_RE.fullmatch(g):
                if g in by_gstin:
                    possible.setdefault((by_gstin[g], i), "same GSTIN")
                else:
                    by_gstin[g] = i
        for i, j in similar_pairs([(i, norm_name(recs[i]["name"])) for i in group]):
            a, b = recs[i], recs[j]
            # same PAN with another state's GSTIN is a separate registration
            if (GSTIN_RE.fullmatch(a["gstin"]) and GSTIN_RE.fullmatch(b["gstin"])
                    and a["gstin"][2:12] == b["gstin"][2:12] and a["gstin"][:2] != b["gstin"][:2]):
                continue
            key = (min(i, j), max(i, j))
            possible[key] = "same GSTIN and similar name" if possible.get(key) == "same GSTIN" else possible.get(key, "similar name")
    exact_later = {j for _, j in exact}
    for (i, j), why in sorted(possible.items()):
        if (i, j) in exact or j in exact_later:
            continue
        f.add("MD-03", ds, recs[j]["code"], f"{why[0].upper() + why[1:]} as {recs[i]['code']} ({recs[i]['name']})",
              recs[j]["_row"], "name", recs[j]["name"])
    return recs


# ---------- legacy code and name matching ----------
def plain(name):
    return " ".join(re.findall(r"[a-z0-9]+", name.lower())) or name.lower()


GROUP_TYPES = [("loans and advances", "Asset"), ("bank od", "Liability"), ("cost of", "Expense"), ("purchase", "Expense"),
               ("expense", "Expense"), ("income", "Income"), ("sales", "Income"), ("capital", "Equity"),
               ("reserve", "Equity"), ("liabilit", "Liability"), ("loan", "Liability"), ("creditor", "Liability"),
               ("provision", "Liability"), ("asset", "Asset"), ("bank", "Asset"), ("cash", "Asset"),
               ("debtor", "Asset"), ("stock", "Asset"), ("deposit", "Asset"), ("investment", "Asset")]


def group_type(group):
    """Account type implied by a legacy group name, or None when it cannot be told."""
    g = group.lower()
    return next((t for word, t in GROUP_TYPES if word in g), None)


def type_name(value):
    v = value.strip().lower()
    for start, name in (("asset", "Asset"), ("liabilit", "Liability"), ("equit", "Equity"), ("capital", "Equity"),
                        ("income", "Income"), ("revenue", "Income"), ("expense", "Expense")):
        if v.startswith(start):
            return name
    return None


def legacy_key(code, name):
    return ("code", code.upper()) if code else ("name", name.lower())


def match_legacy(items, entries):
    """Match trial balance ledgers to mapping rows: legacy code first, name as the cross-check.

    items and entries are dicts with 'code' and 'name'. Returns (results, note). results holds one
    (matching entries, issue) per item; note explains a whole file that has no codes.
    """
    by_code, by_name, by_plain = {}, {}, {}
    for e in entries:
        if e["code"]:
            by_code.setdefault(e["code"].upper(), []).append(e)
        by_name.setdefault(e["name"].lower(), []).append(e)
        by_plain.setdefault(plain(e["name"]), []).append(e)
    tb_codes, map_codes = any(i["code"] for i in items), bool(by_code)
    note = None
    if tb_codes != map_codes:
        side = "mapping" if tb_codes else "trial balance"
        note = f"The {side} file has no legacy account codes, so ledgers were matched by name only"
    results = []
    for item in items:
        code, name = item["code"], item["name"]
        if code and map_codes:
            found = by_code.get(code.upper())
            if found:
                same = any(plain(e["name"]) == plain(name) for e in found)
                results.append((found, None if same else "name_differs"))
                continue
            named = by_plain.get(plain(name), [])
            if any(e["code"] for e in named):
                results.append(([], "code_differs"))
                continue
        named = by_name.get(name.lower(), [])
        if len({e["code"].upper() for e in named}) > 1:
            results.append(([], "ambiguous"))
        elif named and tb_codes and map_codes:
            results.append((named, "name_only"))
        else:
            results.append((named, None))
    return results, note


def zero_hint(code, entries):
    near = next((e["code"] for e in entries if e["code"] and e["code"] != code
                 and e["code"].lstrip("0") == code.lstrip("0")), None)
    return f" (the mapping has {near}: check leading zeros)" if near else ""


def check_ledgers(tb, mapping, f, tol):
    tds, mds = DATASETS["tb"][0], DATASETS["mapping"][0]
    ledgers = []
    for r in tb.to_dict("records"):
        name, code = text(r["ledger"]), text(r.get("account_code"))
        rec = name or f"row {r['_row']}"
        if not name:
            f.add("TB-00", tds, rec, "ledger is blank", r["_row"], "ledger")
        if not text(r["group"]):
            f.add("TB-00", tds, rec, "group is blank", r["_row"], "group")
        amounts = {}
        for c in ("debit", "credit"):
            n = number(r[c])
            if n is None and text(r[c]):
                f.add("TB-00", tds, rec, f"{c} is not a number", r["_row"], c, r[c])
            amounts[c] = n or 0.0
        ledgers.append(dict(ledger=name, code=code, group=text(r["group"]), _row=r["_row"], account=None, **amounts))
    names = [l["ledger"].lower() for l in ledgers]
    label = lambda l: f"{l['ledger']} [{l['code']}]" if l["code"] and names.count(l["ledger"].lower()) > 1 else l["ledger"]
    seen = set()
    for l in ledgers:
        key = legacy_key(l["code"], l["ledger"])
        if l["ledger"] and key in seen:
            what, field = ("Account code", "account_code") if l["code"] else ("Ledger", "ledger")
            f.add("TB-00", tds, label(l), f"{what} appears more than once", l["_row"], field, l["code"] or l["ledger"])
        seen.add(key)

    entries = []
    for r in mapping.to_dict("records"):
        ledger, account = text(r["legacy_ledger"]), text(r["new_erp_account"])
        rec = ledger or f"row {r['_row']}"
        if not ledger:
            f.add("LM-00", mds, rec, "legacy_ledger is blank", r["_row"], "legacy_ledger")
            continue
        if account and not text(r["account_description"]):
            f.add("LM-00", mds, rec, "account_description is blank", r["_row"], "account_description")
        entries.append(dict(name=ledger, code=text(r.get("legacy_account_code")), account=account,
                            description=text(r["account_description"]), type=type_name(text(r.get("account_type"))),
                            _row=r["_row"]))
    grouped = {}
    for e in entries:
        grouped.setdefault(legacy_key(e["code"], e["name"]), []).append(e)
    for key, rows in grouped.items():
        distinct = sorted({e["account"] for e in rows if e["account"]})
        if len(distinct) > 1:
            what = f"Legacy code {rows[0]['code']}: m" if key[0] == "code" else "M"
            f.add("LM-02", mds, rows[0]["name"], f"{what}apped to {', '.join(distinct)}", field="new_erp_account")

    usable = [l for l in ledgers if l["ledger"]]
    results, note = match_legacy([dict(name=l["ledger"], code=l["code"]) for l in usable], entries)
    if note:
        f.add("LM-06", mds, "Whole file", note, field="legacy_account_code")
    used = set()
    for l, (found, issue) in zip(usable, results):
        used.update(id(e) for e in found)
        code, rec = l["code"], label(l)
        with_account = [e for e in found if e["account"]]
        if issue == "code_differs":
            other = sorted({e["code"] for e in entries if plain(e["name"]) == plain(l["ledger"]) and e["code"]})
            used.update(id(e) for e in entries if plain(e["name"]) == plain(l["ledger"]))
            f.add("LM-05", mds, rec, f"Trial balance code {code}, mapping code {', '.join(other)}" + zero_hint(code, entries),
                  l["_row"], "legacy_account_code", code)
        elif issue == "ambiguous":
            used.update(id(e) for e in entries if e["name"].lower() == l["ledger"].lower())
            f.add("LM-02", mds, rec, "Several legacy codes carry this name. Add the code to the trial balance",
                  l["_row"], "legacy_account_code")
        elif not with_account:
            extra = f" (legacy code {code})" + zero_hint(code, entries) if code else ""
            f.add("LM-01", mds, rec, "No new ERP account for this trial balance ledger" + extra, field="new_erp_account")
        elif issue == "name_differs":
            want, got = group_type(l["group"]), with_account[0]["type"]
            why = f"Code {code}: trial balance says '{l['ledger']}', mapping says '{found[0]['name']}'"
            if want and got and want != got:
                f.add("LM-04", mds, rec, f"{why}. Group '{l['group']}' is {want}, new account is {got}",
                      l["_row"], "legacy_ledger", l["ledger"])
            else:
                f.add("LM-03", mds, rec, why, l["_row"], "legacy_ledger", l["ledger"])
        elif issue == "name_only" and not note:
            f.add("LM-06", mds, rec, "Legacy code missing on one side, so matched by name only", l["_row"], "legacy_account_code")
        if with_account:
            l["account"] = (with_account[0]["account"], with_account[0]["description"])
    for rows in grouped.values():
        if not any(e["account"] for e in rows) and not any(id(e) in used for e in rows):
            f.add("LM-01", mds, rows[0]["name"], "New ERP account is blank", field="new_erp_account")

    dr, cr = sum(l["debit"] for l in ledgers), sum(l["credit"] for l in ledgers)
    if round(abs(dr - cr), 2) > tol:
        f.add("TB-01", tds, "Whole file", f"Debits {dr:,.2f} and credits {cr:,.2f} differ by {dr - cr:,.2f}")
    mapped = [l for l in ledgers if l["account"]]
    mdr, mcr = sum(l["debit"] for l in mapped), sum(l["credit"] for l in mapped)
    if round(abs(mdr - dr), 2) > tol or round(abs(mcr - cr), 2) > tol:
        f.add("TB-02", tds, "Whole file", f"Left out by mapping: debit {dr - mdr:,.2f}, credit {cr - mcr:,.2f}")
    return ledgers, dict(tb_debit=dr, tb_credit=cr, mapped_debit=mdr, mapped_credit=mcr)


def check_invoices(df, key, parties, ledgers, control, cutover, tol, f):
    prefix, kind = ("AP", "Supplier") if key == "ap" else ("AR", "Customer")
    ds = DATASETS[key][0]
    valid = {p["code"].upper() for p in parties if p["type"] == kind}
    seen, total, out, bad_amount = set(), 0.0, [], False
    for r in df.to_dict("records"):
        code, inv, row = text(r["party_code"]), text(r["invoice_number"]), r["_row"]
        rec = f"{code} {inv}".strip() or f"row {row}"
        for c in ("party_code", "invoice_number", "invoice_date", "due_date", "amount"):
            if not text(r[c]):
                f.add(f"{prefix}-00", ds, rec, f"{c} is blank", row, c)
        amount = number(r["amount"])
        if amount is None:
            bad_amount = True
            if text(r["amount"]):
                f.add(f"{prefix}-00", ds, rec, "amount is not a number", row, "amount", r["amount"])
        else:
            total += amount
            if amount <= 0:
                f.add(f"{prefix}-05", ds, rec, f"Open amount is {amount:,.2f}", row, "amount", r["amount"])
        if code and inv:
            k = (code.upper(), inv.upper())
            if k in seen:
                f.add(f"{prefix}-01", ds, rec, "Invoice number repeated for this party", row, "invoice_number", inv)
            seen.add(k)
        if code and code.upper() not in valid:
            f.add(f"{prefix}-02", ds, rec, f"{code} is not a {kind.lower()} in the master", row, "party_code", code)
        dates = {}
        for c in ("invoice_date", "due_date"):
            dates[c] = date_value(r[c])
            if text(r[c]) and dates[c] is None:
                f.add(f"{prefix}-03", ds, rec, f"{c} is not a valid date", row, c, r[c])
        idate, due = dates["invoice_date"], dates["due_date"]
        if idate and idate > cutover:
            f.add(f"{prefix}-03", ds, rec, f"Invoice date is after cut-over {cutover:%d-%m-%Y}", row, "invoice_date", f"{idate:%d-%m-%Y}")
        if idate and due and due < idate:
            f.add(f"{prefix}-04", ds, rec, "Due date is earlier than invoice date", row, "due_date", f"{due:%d-%m-%Y}")
        out.append(dict(party_code=code, invoice_number=inv, invoice_date=idate, due_date=due, amount=amount))

    matches = [l for l in ledgers if l["ledger"].lower() == control.strip().lower()]
    balance = None
    if not matches:
        f.add(f"{prefix}-06", ds, control or "Control ledger", "Control ledger not found in the trial balance")
    else:
        sign = 1 if key == "ap" else -1
        balance = sum(sign * (l["credit"] - l["debit"]) for l in matches)
        if bad_amount:
            f.add(f"{prefix}-06", ds, control, "Total cannot be confirmed while amounts are blank or invalid")
        elif round(abs(total - balance), 2) > tol:
            f.add(f"{prefix}-06", ds, control, f"Invoices {total:,.2f}, control ledger {balance:,.2f}, difference {balance - total:,.2f}")
    return out, {f"{key}_invoice_total": total, f"{key}_control_balance": balance}


def run_checks(tables, cutover, creditors, debtors, tolerance=1.0, file_info=None):
    """tables: dict of dataset key -> DataFrame already passed through apply_columns."""
    f = Findings()
    empty = [DATASETS[k][0] for k in DATASETS if len(tables[k]) == 0]
    if empty:
        raise ValueError("No data rows in: " + ", ".join(empty))
    parties = check_masters(tables["masters"], f)
    ledgers, totals = check_ledgers(tables["tb"], tables["mapping"], f, tolerance)
    ap, t1 = check_invoices(tables["ap"], "ap", parties, ledgers, creditors, cutover, tolerance, f)
    ar, t2 = check_invoices(tables["ar"], "ar", parties, ledgers, debtors, cutover, tolerance, f)
    findings = f.frame()
    counts = {s: int((findings.severity == s).sum()) for s in SEVERITY_ORDER}
    return dict(
        findings=findings, counts=counts, status="Ready" if counts["High"] == 0 else "Not ready",
        totals={**totals, **t1, **t2},
        rows={DATASETS[k][0]: len(tables[k]) for k in DATASETS},
        run_at=dt.datetime.now().strftime("%d-%m-%Y %H:%M:%S"), cutover=f"{cutover:%d-%m-%Y}",
        creditors=creditors, debtors=debtors, tolerance=tolerance, files=file_info or {},
        clean=dict(parties=parties, ledgers=ledgers, ap=ap, ar=ar))


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()[:16]


# ---------- run history ----------
def save_run(result, folder, keep=10):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    payload = {k: result[k] for k in ("run_at", "status", "counts", "files")}
    payload["findings"] = result["findings"].to_dict("records")
    (folder / f"run_{stamp}.json").write_text(json.dumps(payload, default=str), encoding="utf-8")
    for old in sorted(folder.glob("run_*.json"))[:-keep]:
        old.unlink()


def load_runs(folder):
    runs = []
    for p in sorted(Path(folder).glob("run_*.json")):
        try:
            runs.append(json.loads(p.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            pass
    return runs


def compare_runs(old, new):
    key = lambda r: (r["rule_id"], r["dataset"], str(r["record"]), r["field"])
    a = {key(r): r for r in old["findings"]}
    b = {key(r): r for r in new["findings"]}
    pick = lambda d, keys: pd.DataFrame([d[k] for k in sorted(keys)], columns=FINDING_COLUMNS)
    return pick(a, a.keys() - b.keys()), pick(b, b.keys() - a.keys()), pick(b, a.keys() & b.keys())


# ---------- outputs ----------
def _sheet(wb, title, header, rows):
    ws = wb.create_sheet(title[:31])
    ws.append(header)
    for r in rows:
        ws.append(r)
        for c in ws[ws.max_row]:
            if c.data_type == "f":  # never let source text run as a formula
                c.data_type = "s"
            if isinstance(c.value, dt.date):
                c.number_format = "DD-MM-YYYY"
            elif isinstance(c.value, float):
                c.number_format = "#,##0.00"
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    for col in ws.columns:
        width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(width + 3, 60)
        for c in col:
            c.alignment = Alignment(vertical="top", wrap_text=width > 57)
    ws.freeze_panes = "A2"
    return ws


def _bytes(obj):
    buf = io.BytesIO()
    obj.save(buf)
    return buf.getvalue()


def correction_file(result):
    wb = Workbook()
    wb.remove(wb.active)
    header = FINDING_COLUMNS + ["corrected_value", "remarks", "approved_by", "approval_date"]
    _sheet(wb, "READ FIRST", ["Disclaimer"], [[CORRECTION_NOTE]])
    _sheet(wb, "Errors", header, [list(r) + ["", "", "", ""] for r in result["findings"].itertuples(index=False)])
    found = suggestions(result)
    if found:
        _sheet(wb, "Suggested accounts", SUGGESTION_COLUMNS, found)
    return _bytes(wb)


def summary_lines(result, prepared, reviewed):
    t = result["totals"]
    money = lambda v: "Not available" if v is None else f"{v:,.2f}"
    info = [("Status", result["status"]), ("Run date and time", result["run_at"]),
            ("Cut-over date", result["cutover"]), ("Tolerance (INR)", str(result["tolerance"])),
            ("Prepared by", prepared), ("Reviewed by", reviewed), ("Tool version", VERSION)]
    info += [(f"Open {s} errors", str(n)) for s, n in result["counts"].items() if s != "Low"]
    controls = [("Trial balance debit", money(t["tb_debit"])), ("Trial balance credit", money(t["tb_credit"])),
                ("Mapped debit", money(t["mapped_debit"])), ("Mapped credit", money(t["mapped_credit"])),
                ("AP invoice total", money(t["ap_invoice_total"])),
                (f"Creditors control ({result['creditors']})", money(t["ap_control_balance"])),
                ("AR invoice total", money(t["ar_invoice_total"])),
                (f"Debtors control ({result['debtors']})", money(t["ar_control_balance"]))]
    files = [(DATASETS[k][0], f"{v['name']} | {result['rows'][DATASETS[k][0]]} rows | SHA-256 {v['hash']}")
             for k, v in result["files"].items()]
    return info, controls, files


def signoff_excel(result, prepared, reviewed):
    info, controls, files = summary_lines(result, prepared, reviewed)
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "Summary", ["Item", "Value"], info)
    _sheet(wb, "Control totals", ["Control", "Amount (INR)"], controls)
    _sheet(wb, "Files", ["Data set", "File"], files)
    _sheet(wb, "Open errors", FINDING_COLUMNS, [list(r) for r in result["findings"].itertuples(index=False)])
    _sheet(wb, "Code cross-reference", CROSS_COLUMNS, cross_reference(result))
    return _bytes(wb)


def signoff_word(result, prepared, reviewed):
    info, controls, files = summary_lines(result, prepared, reviewed)
    doc = Document()
    doc.add_heading("MigrateSure - Data Migration Sign-off Report", 0)

    def table(header, rows):
        tb = doc.add_table(rows=1, cols=len(header))
        tb.style = "Light Grid Accent 1"
        for i, h in enumerate(header):
            tb.rows[0].cells[i].text = h
        for row in rows:
            cells = tb.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(v))

    for title, header, rows in (("Summary", ["Item", "Value"], info),
                                ("Control totals", ["Control", "Amount (INR)"], controls),
                                ("Source files", ["Data set", "File"], files)):
        doc.add_heading(title, 1)
        table(header, rows)
    doc.add_heading("Open errors", 1)
    df = result["findings"]
    if len(df):
        table(["Rule", "Severity", "Record", "Reason"], df[["rule_id", "severity", "record", "reason"]].head(200).values)
        if len(df) > 200:
            doc.add_paragraph(f"First 200 of {len(df)} shown. See the Excel report for all.")
    else:
        doc.add_paragraph("No open errors.")
    doc.add_heading("Code cross-reference", 1)
    table(["Legacy code", "Legacy ledger", "New account", "Debit", "Credit"],
          [[r[0], r[1], r[2], f"{r[4]:,.2f}", f"{r[5]:,.2f}"] for r in cross_reference(result)[:300]])
    if len(result["clean"]["ledgers"]) > 300:
        doc.add_paragraph("First 300 ledgers shown. See the Excel report for all.")
    doc.add_paragraph("\nPrepared by: ____________________    Date: ________")
    doc.add_paragraph("Reviewed by: ____________________    Date: ________")
    return _bytes(doc)


def erp_export(result):
    """Simplified import layouts for the new ERP system. Allowed only when status is Ready."""
    if result["status"] != "Ready":
        raise ValueError("Export is available only when the status is Ready.")
    c = result["clean"]
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "READ FIRST", ["Note"], [[ERP_LABEL]])
    for kind in ("Supplier", "Customer"):
        _sheet(wb, f"{kind}s", [f"{kind} Number", f"{kind} Name", "GST Registration Number", "PAN",
                                "Address Line 1", "State", "Postal Code", "Country"],
               [[p["code"], p["name"], p["gstin"], p["pan"], p["address"], p["state"], p["pin_code"], "IN"]
                for p in c["parties"] if p["type"] == kind])
    journal = {}
    for l in c["ledgers"]:
        account, desc = l["account"]
        row = journal.setdefault(account, [account, desc, 0.0, 0.0])
        row[2] += l["debit"]
        row[3] += l["credit"]
    _sheet(wb, "GL Opening Journal", ["Natural Account", "Description", "Entered Debit", "Entered Credit", "Currency"],
           [r + ["INR"] for r in journal.values() if r[2] or r[3]])
    for key, title, party in (("ap", "AP Invoices", "Supplier Number"), ("ar", "AR Transactions", "Customer Number")):
        _sheet(wb, title, [party, "Transaction Number", "Transaction Date", "Due Date", "Amount", "Currency"],
               [[i["party_code"], i["invoice_number"], i["invoice_date"], i["due_date"], i["amount"], "INR"] for i in c[key]])
    return _bytes(wb)


# ---------- suggestions, rule list, cross-reference ----------
SUGGESTION_NOTE = "Suggestions come from similar ledger names. Nothing is applied. Confirm each one and update the mapping file."
SUGGESTION_COLUMNS = ["ledger", "legacy_code", "suggested_account", "description", "based_on", "name_similarity_pct"]


def similarity(a, b):
    a, b = plain(a), plain(b)
    return fuzz.ratio(a, b) if fuzz else difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() * 100


def suggest(unmapped, mapped, limit=2, minimum=60):
    """unmapped: (ledger, code, group). mapped: (ledger, group, account, description). Suggestions only."""
    out = []
    for ledger, code, group in unmapped:
        kind, scored = group_type(group), []
        for name, other_group, account, description in mapped:
            other = group_type(other_group)
            same_group = group.strip().lower() == other_group.strip().lower()
            if not same_group and not (kind and kind == other):
                continue  # only the same group, or a group of the same account type
            score = max(similarity(ledger, name), similarity(ledger, description or ""))
            if score >= minimum:
                scored.append((score, account, description, name))
        chosen = []
        best = max((x[0] for x in scored), default=0)
        for score, account, description, name in sorted(scored, key=lambda x: -x[0]):
            if score >= best - 15 and account not in [c[2] for c in chosen]:
                chosen.append([ledger, code, account, description, f"Similar to '{name}'", int(round(score))])
        out += chosen[:limit] or [[ledger, code, "", "", "No similar ledger found", None]]
    return out


def suggestions(result):
    ledgers = result["clean"]["ledgers"]
    return suggest([(l["ledger"], l["code"], l["group"]) for l in ledgers if l["ledger"] and not l["account"]],
                   [(l["ledger"], l["group"], *l["account"]) for l in ledgers if l["account"]])


def rules_file():
    wb = Workbook()
    wb.remove(wb.active)
    area = {"MD": "Customers and suppliers", "LM": "Ledger mapping", "TB": "Trial balance", "AP": "AP open invoices",
            "AR": "AR open invoices", "CO": "Oracle segmented chart of accounts"}
    _sheet(wb, "Rules", ["rule_id", "area", "check", "severity", "suggested_fix"],
           [[k, area[k[:2]], v[0], v[1], v[2]] for k, v in sorted(RULES.items())])
    return _bytes(wb)


CROSS_COLUMNS = ["legacy_code", "legacy_ledger", "new_erp_account", "description", "debit", "credit"]


def cross_reference(result):
    return [[l["code"], l["ledger"], *(l["account"] or ("NOT MAPPED", "")), l["debit"], l["credit"]]
            for l in result["clean"]["ledgers"]]


def blank_template(key):
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "Data", columns_for(key), [])
    return _bytes(wb)

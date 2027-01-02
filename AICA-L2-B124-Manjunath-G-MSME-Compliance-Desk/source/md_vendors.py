"""MSME Compliance Desk - vendor master, evidence, certificates and bill details.

You do not need to open this file. Run app.py.
"""
import hashlib
import re
import shutil
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from md_checks import HIGH, LOW, MEDIUM, _norm_name, bill_list, data_date
from md_db import (BILLWISE, OLDEST, RECORDS, UDYAM_RE, DeskError, guarded, fy_end, fy_of, fy_start, gstin_ok,
                   now, pan_ok, read_date, rupees, show_date)
from md_import import paise, rework

STATUS = ["Pending", "Verified", "Declared non-MSME"]
CATEGORY = ["Micro", "Small", "Medium"]
ACTIVITY = ["Manufacturer", "Service", "Trader"]
CERT, DECL, OTHER = "Udyam certificate", "Non-MSME declaration", "Other"
KINDS = [CERT, DECL, "Written agreement", "Vendor statement of account", OTHER]
LAW_DAYS, MAX_DAYS = 15, 45


def text(v):
    return re.sub(r"\s+", " ", str(v)).strip() if v not in (None, "") else ""


def cat_years():
    last = int(fy_of(date.today().isoformat())[:4])
    return [f"{y}-{str(y + 1)[2:]}" for y in range(2023, last + 1)]


# ------------------------------------------------------------------ reading a vendor
def vendor(client, vid):
    r = client.one("SELECT * FROM vendors WHERE id=?", (vid,))
    if not r:
        raise DeskError("This vendor is no longer in the list. Please open the page again.")
    v = dict(r)
    v["ledgers"] = [x[0] for x in client.q("SELECT ledger_name FROM vendor_links WHERE vendor_id=? ORDER BY ledger_name", (vid,))]
    v["category"] = {x["fy"]: x["category"] for x in client.q("SELECT * FROM vendor_category WHERE vendor_id=?", (vid,))}
    t = client.one("SELECT * FROM vendor_terms WHERE vendor_id=? ORDER BY id DESC LIMIT 1", (vid,))
    v["written"] = bool(t and t["written"])
    v["credit_days"] = t["credit_days"] if t else None
    v["terms_from"] = t["from_date"] if t else None
    v["terms_known"] = bool(t)          # the user has said yes or no
    v["assumed"] = bool(t and t["assumed"])
    v["evidence"] = client.q("SELECT * FROM evidence WHERE vendor_id=? ORDER BY id", (vid,))
    return v


def vendor_of(client, ledger_name):
    r = client.one("SELECT vendor_id FROM vendor_links WHERE ledger_name=?", (ledger_name,))
    return r and r[0]


def category_for(v, fy):
    """Category for a year, and whether it was carried forward from an earlier year."""
    if fy in v["category"]:
        return v["category"][fy], False
    before = [y for y in v["category"] if y < fy]
    return (v["category"][max(before)], True) if before else ("", False)


def credit_terms(client, v, on=None, law=LAW_DAYS, cap=MAX_DAYS, default=None):
    """(days, explanation, assumed). Used for tax and interest. MSME-1 always uses 45 days."""
    proof = any(e["kind"] == "Written agreement" for e in v["evidence"])
    if v["written"] and v["credit_days"] and not (on and v["terms_from"] and on < v["terms_from"]):
        d = v["credit_days"]
        assumed = v["assumed"] and not proof
        say = f"Written agreement {'ASSUMED' if assumed else 'recorded'}, {d} days" + (f", limited to {cap}" if d > cap else "")
        return min(d, cap), say, assumed and d > law
    if not v["terms_known"] and (default or client.profile()["default_days"]) == MAX_DAYS:
        return cap, f"Written agreement ASSUMED for all vendors of this client, {cap} days", True
    return law, f"No written agreement, {law} days", False


def quality(client, v):
    """Record quality out of 100, and what is weak. Parts that do not apply are left out."""
    marks, weak = [], []
    names = v["ledgers"]
    hold = ",".join("?" * len(names))
    bills = client.q(f"SELECT b.*, x.reference, i.accept_date FROM bills b JOIN ledgers g ON g.id=b.ledger_id "
                     f"LEFT JOIN vouchers x ON x.id=b.voucher_id LEFT JOIN bill_inputs i ON i.bill_key=b.bill_key "
                     f"WHERE g.name COLLATE NOCASE IN ({hold})", names)
    paid = client.q(f"SELECT s.amount, s.unused, COALESCE((SELECT SUM(amount) FROM matches m WHERE m.settlement_id=s.id AND basis='Estimated'),0) AS est "
                    f"FROM settlements s JOIN ledgers g ON g.id=s.ledger_id WHERE s.amount>0 AND g.name COLLATE NOCASE IN ({hold})", names)

    def part(points, good, whole, message):
        if whole:
            marks.append((points, points * good / whole))
            if good < whole:
                weak.append(message)
    total = sum(p["amount"] for p in paid)
    part(40, total - sum(p["est"] + max(p["unused"], 0) for p in paid), total, "payments not linked to bills")
    value = sum(b["gross"] for b in bills)
    part(20, sum(b["gross"] for b in bills if not b["no_ref"] or b["reference"]), value, "bill numbers missing")
    part(20, sum(b["gross"] for b in bills if b["accept_date"]), value, "acceptance dates missing")
    part(10, 1 if pan_ok(v["pan"]) else 0, 1, "PAN missing")
    part(10, 0 if v["status"] == "Pending" else 1, 1, "MSME status pending")
    score = round(100 * sum(m[1] for m in marks) / sum(m[0] for m in marks))
    return score, "Good" if score >= 80 else "Fair" if score >= 50 else "Weak", weak


def vendor_rows(client, fy):
    out = []
    bal = {r["id"]: r["open"] for r in client.q(
        "SELECT k.vendor_id AS id, SUM(b.gross - COALESCE((SELECT SUM(amount) FROM matches m WHERE m.bill_id=b.id),0)) AS open "
        "FROM bills b JOIN ledgers g ON g.id=b.ledger_id JOIN vendor_links k ON k.ledger_name=g.name GROUP BY k.vendor_id")}
    for r in client.q("SELECT id FROM vendors ORDER BY name COLLATE NOCASE"):
        v = vendor(client, r["id"])
        if not v["ledgers"]:
            continue
        v["open"] = bal.get(v["id"], 0) or 0
        v["cat"], v["cat_old"] = category_for(v, fy)
        v["days"], v["days_why"], v["days_flag"] = credit_terms(client, v)
        v["score"], v["grade"], v["weak"] = quality(client, v)
        v["method"] = v["records"] or client.profile()["records"]
        out.append(v)
    return out


# ------------------------------------------------------------------ saving a vendor
def missing_for_verified(v):
    need = []
    if not UDYAM_RE.match(v["udyam"] or ""):
        need.append("a valid Udyam number")
    if not v["udyam_date"]:
        need.append("the Udyam registration date")
    if not v["activity"]:
        need.append("manufacturer, service or trader")
    if not v["category"]:
        need.append("the category for at least one year")
    if not any(e["kind"] == CERT for e in v["evidence"]):
        need.append("the Udyam certificate as evidence")
    return need


def clean_vendor(d, where=""):
    """Checks typed or imported details. Only the keys that are present are checked."""
    d = dict(d)
    for k in ("pan", "gstin", "udyam"):
        if k in d:
            d[k] = re.sub(r"\s", "", d[k] or "").upper()
    if d.get("pan") and not pan_ok(d["pan"]):
        raise DeskError(f"{where}PAN '{d['pan']}' is not in the right form.")
    if d.get("gstin") and not gstin_ok(d["gstin"]):
        raise DeskError(f"{where}GSTIN '{d['gstin']}' is not valid.")
    if d.get("udyam") and not UDYAM_RE.match(d["udyam"]):
        raise DeskError(f"{where}Udyam number '{d['udyam']}' should look like UDYAM-KR-03-0123456.")
    if d.get("udyam_date"):
        d["udyam_date"] = read_date(d["udyam_date"])
        if not "2020-07-01" <= d["udyam_date"] <= date.today().isoformat():
            raise DeskError(f"{where}The Udyam date {show_date(d['udyam_date'])} is not possible. Udyam began on 1 July 2020.")
    if d.get("terms_from"):
        d["terms_from"] = read_date(d["terms_from"])
    for k, allowed in (("activity", ACTIVITY), ("status", STATUS), ("records", RECORDS)):
        if d.get(k) and d[k] not in allowed:
            raise DeskError(f"{where}'{d[k]}' is not allowed. Use one of: {', '.join(allowed)}.")
    for fy, c in (d.get("category") or {}).items():
        if c and c not in CATEGORY:
            raise DeskError(f"{where}Category '{c}' for {fy} is not allowed. Use Micro, Small or Medium.")
    if d.get("credit_days") not in (None, ""):
        try:
            d["credit_days"] = int(float(str(d["credit_days"])))
        except ValueError:
            raise DeskError(f"{where}Credit days must be a number.")
        if not 0 < d["credit_days"] <= 365:
            raise DeskError(f"{where}Credit days must be between 1 and 365.")
    if d.get("written") and not d.get("credit_days"):
        raise DeskError(f"{where}Enter the credit days in the written agreement.")
    return d


@guarded
def save_vendor(client, vid, d, user, source="typed in", commit=True):
    """Saves only the given keys, and logs every change."""
    old, con = vendor(client, vid), client.con
    d = clean_vendor(d, f"{old['name']}: ")
    for k in ("pan", "gstin", "udyam", "udyam_date", "activity", "email", "phone", "notes", "records"):
        if k in d and (d[k] or None) != (old[k] or None):
            con.execute(f"UPDATE vendors SET {k}=? WHERE id=?", (d[k] or None, vid))
            client.log(user, f"Vendor {old['name']}: {k} changed from '{old[k] or ''}' to '{d[k] or ''}' ({source})")
    for fy, c in (d.get("category") or {}).items():
        if (c or "") != old["category"].get(fy, ""):
            con.execute("DELETE FROM vendor_category WHERE vendor_id=? AND fy=?", (vid, fy))
            if c:
                con.execute("INSERT INTO vendor_category VALUES(?,?,?,?)", (vid, fy, c, source))
            client.log(user, f"Vendor {old['name']}: category {fy} changed from '{old['category'].get(fy, '')}' to '{c or ''}' ({source})")
    if d.get("clear_terms") and old["terms_known"]:
        con.execute("DELETE FROM vendor_terms WHERE vendor_id=?", (vid,))
        client.log(user, f"Vendor {old['name']}: agreement set to not recorded ({source})")
    elif "written" in d:
        new = (bool(d["written"]), d.get("credit_days") or None, d.get("terms_from") or None, bool(d.get("assumed")))
        if not old["terms_known"] or new != (old["written"], old["credit_days"], old["terms_from"], old["assumed"]):
            con.execute("DELETE FROM vendor_terms WHERE vendor_id=?", (vid,))
            con.execute("INSERT INTO vendor_terms(vendor_id,written,credit_days,from_date,assumed) VALUES(?,?,?,?,?)", (vid, int(new[0]), new[1], new[2], int(new[3])))
            client.log(user, f"Vendor {old['name']}: agreement set to {('assumed, ' if new[3] else 'written, ') + str(new[1]) + ' days' if new[0] else 'none'} ({source})")
    v = vendor(client, vid)
    want = d.get("status") or v["status"]
    note = ""
    if want == "Verified":
        need = missing_for_verified(v)
        if need:
            note = f"{v['name']}: kept as Pending. Still needed: " + ", ".join(need) + "."
            want = "Pending"
    elif want == "Declared non-MSME":
        if not any(e["kind"] == DECL for e in v["evidence"]):
            note = f"{v['name']}: kept as Pending. Still needed: the signed non-MSME declaration as evidence."
            want = "Pending"
    if want != old["status"]:
        con.execute("UPDATE vendors SET status=? WHERE id=?", (want, vid))
        client.log(user, f"Vendor {old['name']}: status changed from {old['status']} to {want} ({source})")
    if commit:
        con.commit()
    return note


@guarded
def bulk_update(client, vids, d, user):
    """The same change for many vendors at once, for example 'all have a written agreement, 45 days'."""
    if not vids:
        raise DeskError("Please select the vendors first.")
    kept = []
    try:
        for vid in vids:
            v = vendor(client, vid)
            if d.get("assumed") and v["written"] and not v["assumed"]:
                kept.append(v["name"])      # an agreement that was seen is never replaced by an assumption
                rest = {k: x for k, x in d.items() if k not in ("written", "assumed", "credit_days", "terms_from")}
                if rest:
                    save_vendor(client, vid, rest, user, "bulk change", commit=False)
                continue
            save_vendor(client, vid, d, user, "bulk change", commit=False)
        rework(client)
    except Exception:
        client.con.rollback()
        raise
    return kept


@guarded
def merge_vendors(client, keep, other, reason, user):
    """Two Tally ledgers of the same supplier become one vendor. The ledgers stay as they are in Tally."""
    if keep == other:
        raise DeskError("Please choose a different vendor.")
    if not reason.strip():
        raise DeskError("Please give a reason.")
    a, b, con = vendor(client, keep), vendor(client, other), client.con
    for k in ("pan", "udyam"):
        if a[k] and b[k] and a[k] != b[k]:
            raise DeskError(f"These vendors have different {k.upper() if k == 'pan' else 'Udyam number'}s, so they cannot be the same supplier.")
    for k in ("pan", "gstin", "udyam", "udyam_date", "activity", "email", "phone"):
        if b[k] and not a[k]:
            con.execute(f"UPDATE vendors SET {k}=? WHERE id=?", (b[k], keep))
    con.execute("INSERT OR IGNORE INTO vendor_category SELECT ?,fy,category,source FROM vendor_category WHERE vendor_id=?", (keep, other))
    con.execute("DELETE FROM vendor_category WHERE vendor_id=?", (other,))
    if a["credit_days"] is None:
        con.execute("UPDATE vendor_terms SET vendor_id=? WHERE vendor_id=?", (keep, other))
    con.execute("DELETE FROM vendor_terms WHERE vendor_id=?", (other,))
    con.execute("UPDATE evidence SET vendor_id=? WHERE vendor_id=?", (keep, other))
    con.execute("UPDATE vendor_links SET vendor_id=? WHERE vendor_id=?", (keep, other))
    con.execute("DELETE FROM vendors WHERE id=?", (other,))
    con.execute("INSERT INTO overrides(record,field,old,new,reason,user,at) VALUES(?,?,?,?,?,?,?)",
                (f"Vendor {a['name']}", "ledgers", a["name"], f"{a['name']} + {b['name']}", reason.strip(), user, now()))
    client.log(user, f"Vendor {b['name']} joined with {a['name']}: {reason.strip()}")
    rework(client)


@guarded
def separate_ledger(client, vid, ledger, user):
    v = vendor(client, vid)
    if len(v["ledgers"]) < 2 or ledger == v["name"]:
        raise DeskError("Only an added ledger can be separated.")
    new = client.con.execute("INSERT INTO vendors(name) VALUES(?)", (ledger,)).lastrowid
    client.con.execute("UPDATE vendor_links SET vendor_id=? WHERE ledger_name=?", (new, ledger))
    client.log(user, f"Ledger {ledger} separated from vendor {v['name']}")
    rework(client)


# ------------------------------------------------------------------ evidence
@guarded
def add_evidence(client, vid, kind, path, received, note, user, commit=True):
    """A copy of the file is kept in the client's folder. Without a file, a note is needed."""
    received = read_date(received) if received else date.today().isoformat()
    if kind not in KINDS:
        raise DeskError("Please choose the kind of evidence.")
    stored = sha = name = None
    if path:
        path = Path(path)
        if path.suffix.lower() not in (".pdf", ".jpg", ".jpeg", ".png", ".docx", ".doc", ".xlsx", ".eml", ".msg"):
            raise DeskError("Evidence can be a PDF, picture, Word, Excel or e-mail file.")
        if path.stat().st_size > 25_000_000:
            raise DeskError("This file is larger than 25 MB.")
        sha, name = hashlib.sha256(path.read_bytes()).hexdigest(), path.name
        if client.one("SELECT 1 FROM evidence WHERE vendor_id=? AND sha256=? AND kind=?", (vid, sha, kind)):
            return
        stored = sha[:24] + path.suffix.lower()
        target = client.path.parent / "evidence" / stored
        if not target.exists():
            shutil.copyfile(path, target)
    elif not text(note):
        raise DeskError("Choose a file, or write where the original can be seen.")
    client.con.execute("INSERT INTO evidence(vendor_id,kind,received,file_name,stored_as,sha256,note,user) VALUES(?,?,?,?,?,?,?,?)",
                       (vid, kind, received, name, stored, sha, text(note), user))
    client.log(user, f"Evidence added for {vendor(client, vid)['name']}: {kind}, {name or text(note)}")
    if commit:
        client.con.commit()


@guarded
def remove_evidence(client, eid, reason, user):
    if not reason.strip():
        raise DeskError("Please give a reason.")
    e = client.one("SELECT * FROM evidence WHERE id=?", (eid,))
    client.con.execute("DELETE FROM evidence WHERE id=?", (eid,))
    client.log(user, f"Evidence removed ({e['kind']}, {e['file_name'] or e['note']}): {reason.strip()}")
    client.con.commit()
    return save_vendor(client, e["vendor_id"], {}, user)      # status falls back to Pending if proof is gone


def evidence_path(client, e):
    return client.path.parent / "evidence" / e["stored_as"] if e["stored_as"] else None


# ------------------------------------------------------------------ certificates
def read_certificate(path):
    """Reads a Udyam certificate or a non-MSME declaration. Returns what was found; nothing is saved."""
    import logging
    import pdfplumber
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    out = dict(path=str(path), file=Path(path).name, kind=OTHER, name="", udyam="", udyam_date=None, activity="",
               category={}, nic=[], note="")
    try:
        with pdfplumber.open(path) as pdf:
            body = "\n".join((p.extract_text() or "") for p in pdf.pages[:6])
    except Exception:
        out["note"] = "The PDF could not be opened. It may be damaged or have a password."
        return out
    if len(re.sub(r"\s", "", body)) < 60:
        out["note"] = "This is a scan without readable text. Open the vendor, type the details and attach the file."
        return out
    flat = re.sub(r"[ \t]+", " ", body)
    m = re.search(r"UDYAM\s*-\s*([A-Z]{2})\s*-\s*(\d{2})\s*-\s*(\d{7})", flat, re.I)
    low = flat.lower()
    if "declar" in low and re.search(r"\bnot\b[^.]{0,80}\b(registered|micro|msme|enterprise)", low):
        out["kind"] = DECL
        n = re.search(r"(?:name of (?:the )?(?:vendor|supplier|enterprise))\s*:?\s*(.+)", flat, re.I)
        out["name"] = text(n.group(1)) if n else ""
        if m:
            out["note"] = "The declaration also mentions a Udyam number. Please read it."
        return out
    if not m:
        out["note"] = "No Udyam number was found in this PDF."
        return out
    out["kind"], out["udyam"] = CERT, f"UDYAM-{m.group(1).upper()}-{m.group(2)}-{m.group(3)}"
    n = re.search(r"NAME OF ENTERPRISE\s*:?\s*(.+)", flat, re.I)
    out["name"] = re.sub(r"^(M/S\.?|MESSRS\.?)\s*", "", text(n.group(1)), flags=re.I) if n else ""
    for y, c in re.findall(r"(20\d\d-\d\d)\s+(Micro|Small|Medium)\b", flat, re.I):
        out["category"][y] = c.capitalize()
    a = re.search(r"MAJOR ACTIVITY\s*:?\s*(MANUFACTURING|SERVICES?|TRADING)", flat, re.I)
    if a:
        out["activity"] = {"M": "Manufacturer", "S": "Service", "T": "Trader"}[a.group(1)[0].upper()]
    out["nic"] = sorted({x[:2] for x in re.findall(r"^\s*\d+\s+(\d{2})\s*-.*$", flat, re.M)})
    trade = [x for x in out["nic"] if x in ("45", "46", "47")]
    notes = []
    if trade and len(trade) == len(out["nic"]) and out["activity"] != "Trader":
        notes.append(f"All activity codes are trade codes ({', '.join(trade)}), so this was read as a trader.")
        out["activity"] = "Trader"
    elif trade and out["activity"] != "Trader":
        notes.append("The certificate has both trade and other activities. Decide by what was bought.")
    d = re.search(r"DATE OF UDYAM REGISTRATION\s*:?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{4})", flat, re.I)
    if d:
        out["udyam_date"] = read_date(d.group(1))
    lacking = [t for t, ok in (("name", out["name"]), ("registration date", out["udyam_date"]),
                               ("activity", out["activity"]), ("category by year", out["category"])) if not ok]
    if lacking:
        notes.append("Not found: " + ", ".join(lacking) + ".")
    out["note"] = " ".join(notes)
    return out


def find_vendor(client, c):
    """Matches by Udyam number first, then by name. Anything unsure is left for the user."""
    if c["udyam"]:
        r = client.q("SELECT id FROM vendors WHERE udyam=?", (c["udyam"],))
        if len(r) == 1:
            return r[0]["id"]
    key = _norm_name(c["name"])
    if not key:
        return None
    hits = {r["vendor_id"] for r in client.q("SELECT * FROM vendor_links") if _norm_name(r["ledger_name"]) == key}
    hits |= {r["id"] for r in client.q("SELECT id,name FROM vendors") if _norm_name(r["name"]) == key}
    exact = [r["id"] for r in client.q("SELECT id,name FROM vendors") if r["name"].lower() == c["name"].lower()]
    return hits.pop() if len(hits) == 1 else exact[0] if len(exact) == 1 else None


def certificate_conflicts(client, vid, c):
    v, out = vendor(client, vid), []
    if c["kind"] == CERT:
        for k, label in (("udyam", "Udyam number"), ("udyam_date", "registration date"), ("activity", "activity")):
            if v[k] and c[k] and v[k] != c[k]:
                out.append(f"{label} was '{show_date(v[k]) if k == 'udyam_date' else v[k]}'")
        out += [f"category {y} was {v['category'][y]}" for y, x in c["category"].items() if v["category"].get(y, x) != x]
        if v["status"] == "Declared non-MSME":
            out.append("the vendor had declared itself non-MSME")
    elif c["kind"] == DECL and (v["udyam"] or v["status"] == "Verified"):
        out.append("the vendor has Udyam details")
    return out


@guarded
def accept_certificate(client, vid, c, user):
    """Called only after the user has looked at what was read."""
    try:
        add_evidence(client, vid, c["kind"], c["path"], None, "", user, commit=False)
        if c["kind"] == CERT:
            d = {k: c[k] for k in ("udyam", "udyam_date", "activity", "category") if c[k]}
            d["status"] = "Verified"
        elif c["kind"] == DECL:
            if vendor(client, vid)["udyam"]:
                raise DeskError(f"{vendor(client, vid)['name']} has a Udyam number, so the declaration was not accepted.")
            d = {"status": "Declared non-MSME"}
        else:
            raise DeskError(f"{c['file']} is neither a Udyam certificate nor a declaration.")
        note = save_vendor(client, vid, d, user, f"from {c['file']}", commit=False)
        client.con.commit()
        return note
    except Exception:
        client.con.rollback()
        raise


# ------------------------------------------------------------------ Excel helpers
def _make(path, sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, notes, head, rows, widths, lists in sheets:
        ws = wb.create_sheet(title)
        for n in notes:
            ws.append([n])
            ws.cell(ws.max_row, 1).font = Font(italic=True, color="5F6B76")
        ws.append(head)
        hr = ws.max_row
        for c in ws[hr]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")
            c.alignment = Alignment(wrap_text=True, vertical="center")
        for r in rows:
            ws.append(r)
            for c in ws[ws.max_row]:
                if isinstance(c.value, str):
                    c.data_type = "s"
                elif isinstance(c.value, (date, datetime)):
                    c.number_format = "dd-mm-yyyy"
                elif isinstance(c.value, float):
                    c.number_format = "#,##,##0.00"
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        for name, values in lists.items():
            col = get_column_letter(head.index(name) + 1)
            dv = DataValidation(type="list", formula1='"' + ",".join(values) + '"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"{col}{hr + 1}:{col}{hr + len(rows) + 200}")
        ws.freeze_panes = ws.cell(hr + 1, 2)
    try:
        wb.save(path)
    except PermissionError:
        raise DeskError("The file could not be saved. If it is open in Excel, close it and try again.")


def _table(path, must, sheet=None):
    """Rows of a sheet as dictionaries, found by heading."""
    if Path(path).suffix.lower() != ".xlsx":
        raise DeskError("Please choose an Excel file ending in .xlsx.")
    try:
        wb = openpyxl.load_workbook(path, data_only=True)
    except Exception:
        raise DeskError("This Excel file could not be opened.")
    if sheet and sheet not in wb.sheetnames:
        return []
    ws, head, out = wb[sheet] if sheet else wb.worksheets[0], None, []
    for n, row in enumerate(ws.iter_rows(values_only=True), 1):
        if head is None:
            names = [text(x) for x in row]
            if all(m in names for m in must):
                head = names
            continue
        if any(text(x) for x in row):
            out.append((n, {h: x for h, x in zip(head, row) if h}))
    if head is None:
        raise DeskError("The heading row was not found. These columns are needed: " + ", ".join(must) + ".")
    return out


def _day(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return read_date(value)


def _d(iso):
    return date.fromisoformat(iso) if iso else None


# ------------------------------------------------------------------ vendor list in Excel
V_COLS = [("PAN", "pan"), ("GSTIN", "gstin"), ("Udyam number", "udyam"), ("Udyam date", "udyam_date"), ("Activity", "activity"),
          ("E-mail", "email"), ("Phone", "phone"), ("Notes", "notes")]


def export_vendors(client, path):
    years = cat_years()
    head = ["Vendor (as in Tally)"] + [c[0] for c in V_COLS[:5]] + [f"Category {y}" for y in years] + \
           ["Written agreement", "Credit days", "Agreement from", "Status", "Records"] + [c[0] for c in V_COLS[5:]]
    rows = []
    for r in client.q("SELECT id FROM vendors ORDER BY name COLLATE NOCASE"):
        v = vendor(client, r["id"])
        rows.append([v["name"], v["pan"], v["gstin"], v["udyam"], _d(v["udyam_date"]), v["activity"]] + [v["category"].get(y) for y in years] +
                    [("Assumed" if v["assumed"] else "Yes") if v["written"] else "No" if v["terms_known"] else None,
                     v["credit_days"], _d(v["terms_from"]), v["status"], v["records"], v["email"], v["phone"], v["notes"]])
    lists = {"Activity": ACTIVITY, "Written agreement": ["Yes", "Assumed", "No"], "Status": STATUS, "Records": RECORDS,
             **{f"Category {y}": CATEGORY for y in years}}
    _make(path, [("Vendors", ["Fill what you know and load this file again. A blank cell leaves the present detail unchanged. Do not change the first column.",
                              "'Verified' also needs the Udyam certificate, and 'Declared non-MSME' needs the signed declaration."],
                  head, rows, [34, 14, 19, 23, 13, 14] + [12] * len(years) + [12, 9, 13, 19, 22, 24, 14, 30], lists)])
    return len(rows)


@guarded
def import_vendors(client, path, user):
    """All rows are checked first. If one is wrong, nothing is saved."""
    todo, errors, seen = [], [], set()
    for n, r in _table(path, ["Vendor (as in Tally)"]):
        name = text(r["Vendor (as in Tally)"])
        if not name:
            continue
        where = f"Row {n}, {name}: "
        vid = vendor_of(client, name)
        if not vid:
            errors.append(where + "this vendor is not in the Tally data.")
            continue
        if name.lower() in seen:
            errors.append(where + "this vendor appears twice in the file.")
            continue
        seen.add(name.lower())
        d = {}
        try:
            for col, key in V_COLS:
                if text(r.get(col)):
                    d[key] = _day(r[col]) if key == "udyam_date" else text(r[col])
            for h, x in r.items():
                m = re.fullmatch(r"Category (20\d\d-\d\d)", h)
                if m and text(x):
                    d.setdefault("category", {})[m.group(1)] = text(x).capitalize()
            agree = text(r.get("Written agreement")).lower()
            if agree not in ("", "yes", "no", "assumed"):
                raise DeskError(where + "Written agreement must be Yes, Assumed or No.")
            if agree:
                d["written"], d["assumed"] = agree != "no", agree == "assumed"
                d["credit_days"] = r.get("Credit days") if agree != "no" else None
                d["terms_from"] = _day(r["Agreement from"]) if agree != "no" and text(r.get("Agreement from")) else None
            elif text(r.get("Credit days")):
                raise DeskError(where + "credit days are given, so please also say Yes or No for a written agreement.")
            for col, key in (("Status", "status"), ("Records", "records")):
                if text(r.get(col)):
                    d[key] = text(r[col])
            todo.append((vid, clean_vendor(d, where)))
        except DeskError as e:
            errors.append(str(e) if str(e).startswith("Row") else where + str(e))
    if errors:
        raise DeskError("Nothing was loaded. Please correct:\n\n" + "\n".join(errors[:12]) +
                        (f"\n...and {len(errors) - 12} more" if len(errors) > 12 else ""))
    notes = []
    try:
        for vid, d in todo:
            note = save_vendor(client, vid, d, user, f"from {Path(path).name}", commit=False)
            if note:
                notes.append(note)
        rework(client)
    except Exception:
        client.con.rollback()
        raise
    return len(todo), notes


# ------------------------------------------------------------------ bill details and opening bills in Excel
def export_bill_details(client, path):
    inputs = {r["bill_key"]: r for r in client.q("SELECT * FROM bill_inputs")}
    rows = []
    for b in bill_list(client):
        i = inputs.get(b["bill_key"])
        rows.append([b["party"], b["bill_no"], _d(b["bill_date"]), b["gross"] / 100, _d(i and i["accept_date"]), _d(i and i["objection_date"]),
                     _d(i and i["objection_removed"]), "Yes" if i and i["disputed"] else None, b["bill_key"]])
    typed = [[r["ledger_name"], r["ref"], _d(r["bill_date"]), r["amount"] / 100] for r in client.q("SELECT * FROM opening_inputs ORDER BY ledger_name,bill_date")]
    have = {r[0].lower() for r in typed}
    for g in client.q("SELECT * FROM ledgers WHERE opening>0 AND id NOT IN (SELECT ledger_id FROM opening_bills)"):
        if vendor_of(client, g["name"]) and g["name"].lower() not in have:
            typed.append([g["name"], None, None, g["opening"] / 100])
    _make(path, [
        ("Bills", ["Enter the date the goods or service were accepted (delivery date if there was no written objection within 15 days).",
                   "Do not change the last column. It tells the app which bill the row belongs to."],
         ["Vendor", "Bill no.", "Bill date", "Bill amount", "Accepted on", "Written objection on", "Objection removed on", "Disputed", "App key"],
         rows, [34, 16, 13, 15, 13, 14, 14, 10, 20], {"Disputed": ["Yes", "No"]}),
        ("Opening bills", ["Only for vendors whose opening balance is not split into bills in Tally. Insert one row for each old bill.",
                           "If the bills add up to less than the opening balance, the rest stays as 'age not known'."],
         ["Vendor", "Bill no.", "Bill date", "Amount"], typed, [34, 16, 13, 15], {})])
    return len(rows)


def _check_bill_dates(b, acc, obj, rem, where):
    if acc and not b["bill_date"][:4] <= acc[:4] <= str(int(b["bill_date"][:4]) + 2):
        raise DeskError(f"{where}the acceptance date {show_date(acc)} is too far from the bill date.")
    if rem and not obj:
        raise DeskError(f"{where}an objection removal date needs the date of the objection.")
    if rem and rem < obj:
        raise DeskError(f"{where}the objection was removed before it was made.")


@guarded
def save_bill_input(client, b, acc, obj, rem, disputed, user, source="typed in", commit=True):
    acc, obj, rem = (read_date(x) if x else None for x in (acc, obj, rem))
    _check_bill_dates(b, acc, obj, rem, f"{b['party']}, bill {b['bill_no']}: ")
    old = client.one("SELECT * FROM bill_inputs WHERE bill_key=?", (b["bill_key"],))
    new = (acc, obj, rem, 1 if disputed else 0)
    if old and (old["accept_date"], old["objection_date"], old["objection_removed"], old["disputed"]) == new or not old and not any(new):
        return False
    client.con.execute("INSERT OR REPLACE INTO bill_inputs VALUES(?,?,?,?,?,?)", (b["bill_key"], *new, source))
    client.log(user, f"Bill {b['bill_no']} of {b['party']}: accepted {show_date(acc)}, objection {show_date(obj)}, removed {show_date(rem)}, "
                     f"disputed {'yes' if disputed else 'no'} ({source})")
    if commit:
        client.con.commit()
    return True


@guarded
def import_bill_details(client, path, user):
    bills = bill_list(client)
    keys, by_no = {b["bill_key"]: b for b in bills}, defaultdict(list)
    for b in bills:
        by_no[(b["party"].lower(), (b["bill_no"] or "").lower())].append(b)
    errors, todo, opening = [], [], defaultdict(list)
    for n, r in _table(path, ["Vendor", "Bill no.", "Accepted on"], "Bills"):
        where = f"Bills row {n}: "
        try:
            b = keys.get(str(r.get("App key") or ""))
            if not b:
                hits = by_no[(text(r["Vendor"]).lower(), text(r["Bill no."]).lower())]
                if len(hits) > 1 and text(r.get("Bill date")):
                    hits = [x for x in hits if x["bill_date"] == _day(r["Bill date"])]
                if len(hits) != 1:
                    raise DeskError(f"{text(r['Vendor'])}, bill {text(r['Bill no.'])} was " + ("found more than once." if hits else "not found."))
                b = hits[0]
            a, o, m = (_day(r[c]) if text(r.get(c)) else None for c in ("Accepted on", "Written objection on", "Objection removed on"))
            _check_bill_dates(b, a, o, m, "")
            if a or o or m or text(r.get("Disputed")):
                todo.append((b, a, o, m, text(r.get("Disputed")).lower() == "yes"))
        except DeskError as e:
            errors.append(where + str(e))
    opening_rows = _table(path, ["Vendor", "Bill date", "Amount"], "Opening bills")
    from_date = client.profile()["opening_date"]
    for n, r in opening_rows:
        where = f"Opening bills row {n}: "
        try:
            if not text(r.get("Bill date")):
                continue            # the waiting line written by the app
            g = client.one("SELECT * FROM ledgers WHERE name=?", (text(r["Vendor"]),))
            if not g or not vendor_of(client, g["name"]):
                raise DeskError(f"{text(r['Vendor'])} is not a vendor in the Tally data.")
            if client.one("SELECT 1 FROM opening_bills WHERE ledger_id=?", (g["id"],)):
                raise DeskError(f"{g['name']} already has opening bills in Tally.")
            d, amt = _day(r["Bill date"]), paise(r["Amount"])
            if amt <= 0:
                raise DeskError("the amount must be more than zero.")
            if from_date and d >= from_date:
                raise DeskError(f"an opening bill must be dated before {show_date(from_date)}.")
            opening[g["name"]].append((g["opening"], text(r.get("Bill no.")), d, amt))
        except DeskError as e:
            errors.append(where + str(e))
    for name, rows in opening.items():
        if sum(x[3] for x in rows) > rows[0][0]:
            errors.append(f"Opening bills of {name} add up to {rupees(sum(x[3] for x in rows))}, more than the Tally opening balance {rupees(rows[0][0])}.")
    if errors:
        raise DeskError("Nothing was loaded. Please correct:\n\n" + "\n".join(errors[:12]) + (f"\n...and {len(errors) - 12} more" if len(errors) > 12 else ""))
    try:
        done = sum(save_bill_input(client, *t, user, f"from {Path(path).name}", commit=False) for t in todo)
        for name, rows in opening.items():
            client.con.execute("DELETE FROM opening_inputs WHERE ledger_name=?", (name,))
            client.con.executemany("INSERT INTO opening_inputs(ledger_name,ref,bill_date,amount) VALUES(?,?,?,?)", [(name, *x[1:]) for x in rows])
            client.log(user, f"{len(rows)} opening bills loaded for {name} from {Path(path).name}")
        rework(client)
    except Exception:
        client.con.rollback()
        raise
    return done, sum(len(x) for x in opening.values())


# ------------------------------------------------------------------ matching by hand
def settlement_rows(client, search="", only_estimated=False):
    rows = client.q("SELECT s.*, g.name AS party, v.number AS vno, COALESCE((SELECT GROUP_CONCAT(DISTINCT basis) FROM matches m WHERE m.settlement_id=s.id),'') AS basis, "
                    "COALESCE((SELECT GROUP_CONCAT(b.bill_no, ', ') FROM matches m JOIN bills b ON b.id=m.bill_id WHERE m.settlement_id=s.id),'') AS bills "
                    "FROM settlements s JOIN ledgers g ON g.id=s.ledger_id LEFT JOIN vouchers v ON v.id=s.voucher_id ORDER BY g.name COLLATE NOCASE, s.voucher_date, s.id")
    s = search.strip().lower()
    return [r for r in rows if (not s or s in r["party"].lower() or s in (r["bills"] or "").lower()) and (not only_estimated or "Estimated" in r["basis"])]


def match_choices(client, sid):
    """Bills of the same vendor ledger, with what this payment now covers."""
    s = client.one("SELECT s.*, g.name AS party FROM settlements s JOIN ledgers g ON g.id=s.ledger_id WHERE s.id=?", (sid,))
    if not s:
        raise DeskError("This payment has changed. Please open the page again.")
    now_ = {r["bill_id"]: r["a"] for r in client.q("SELECT bill_id, SUM(amount) AS a FROM matches WHERE settlement_id=? GROUP BY bill_id", (sid,))}
    return s, [(b, now_.get(b["id"], 0)) for b in bill_list(client, s["ledger_id"])]


@guarded
def save_manual_match(client, sid, amounts, reason, user):
    """amounts = {bill id: paise}. An empty set goes back to automatic matching."""
    if not reason.strip():
        raise DeskError("Please write the reason for the change.")
    s, choices = match_choices(client, sid)
    if s["amount"] <= 0:
        raise DeskError("A refund or reversal cannot be matched by hand.")
    by_id = {b["id"]: b for b, _ in choices}
    amounts = {k: a for k, a in amounts.items() if a}
    taken = {r["bill_key"]: r["a"] for r in client.q("SELECT bill_key, SUM(amount) AS a FROM manual_matches WHERE skey<>? GROUP BY bill_key", (s["skey"],))}
    for k, a in amounts.items():
        if a < 0 or a > by_id[k]["gross"] - taken.get(by_id[k]["bill_key"], 0):
            raise DeskError(f"The amount for bill {by_id[k]['bill_no']} is more than the bill, or the bill is already matched by hand to another payment.")
    if sum(amounts.values()) > s["amount"]:
        raise DeskError(f"The amounts add up to more than the payment of {rupees(s['amount'])}.")
    say = lambda d: ", ".join(f"{by_id[k]['bill_no']} {rupees(a)}" for k, a in d.items()) or "automatic matching"
    con = client.con
    try:
        con.execute("DELETE FROM manual_matches WHERE skey=?", (s["skey"],))
        con.executemany("INSERT INTO manual_matches(skey,bill_key,amount,reason,user,at) VALUES(?,?,?,?,?,?)",
                        [(s["skey"], by_id[k]["bill_key"], a, reason.strip(), user, now()) for k, a in amounts.items()])
        con.execute("INSERT INTO overrides(record,field,old,new,reason,user,at) VALUES(?,?,?,?,?,?,?)",
                    (f"{s['party']}: {s['kind']} of {rupees(s['amount'])} on {show_date(s['voucher_date'])}", "matching",
                     say({b["id"]: a for b, a in choices if a}), say(amounts), reason.strip(), user, now()))
        rework(client)
    except Exception:
        con.rollback()
        raise


# ------------------------------------------------------------------ checks
def vendor_checks(client, chart, add):
    prof, last = client.profile(), data_date(client)
    dated = defaultdict(list)
    for b in client.q("SELECT b.bill_date, b.gross, g.name FROM bills b JOIN ledgers g ON g.id=b.ledger_id"):
        vid = vendor_of(client, b["name"])
        if vid:
            dated[vid].append(b)
    flagged = []
    for r in client.q("SELECT id FROM vendors"):
        v = vendor(client, r["id"])
        rows = dated.get(v["id"], [])
        if not rows:
            continue
        name, years = v["name"], {fy_of(b["bill_date"]) for b in rows if b["bill_date"] >= "2023-04-01"}
        if v["status"] == "Pending":
            add("STATUS_PENDING", MEDIUM, "MSME status pending", name,
                f"Bills of {rupees(sum(b['gross'] for b in rows))} and no verified certificate or declaration. Ask the vendor for one of them.", name,
                sum(b["gross"] for b in rows))
        if v["status"] == "Verified":
            for fy in sorted(y for y in years if fy_end(y) >= v["udyam_date"]):
                cat, old = category_for(v, fy)
                if not cat or old:
                    add("CATEGORY_GAP", MEDIUM, "Category not known for a year", name,
                        f"No category for {fy}." + (f" The earlier category, {cat}, is carried forward." if cat else ""), f"{name}|{fy}")
            early = [b for b in rows if b["bill_date"] < v["udyam_date"] and b["bill_date"] >= "2023-04-01"]
            if early:
                add("BEFORE_UDYAM", MEDIUM, "Supplies before Udyam registration", name,
                    f"{len(early)} bill(s) of {rupees(sum(b['gross'] for b in early))} are dated before registration on {show_date(v['udyam_date'])}. "
                    "They are treated as not covered.", name, sum(b["gross"] for b in early))
        if v["status"] != "Declared non-MSME" and v["written"] and (v["credit_days"] or 0) > MAX_DAYS:
            add("OVER_45", LOW, "Agreement longer than 45 days", name, f"The agreement gives {v['credit_days']} days. 45 days is used.", name)
        if v["written"] and not v["assumed"] and v["status"] != "Declared non-MSME" and not any(e["kind"] == "Written agreement" for e in v["evidence"]) and (v["credit_days"] or 0) > LAW_DAYS:
            add("AGREEMENT_PROOF", LOW, "Written agreement not attached", name,
                f"{min(v['credit_days'], MAX_DAYS)} days are used instead of 15, so keep the agreement or purchase order as evidence.", name)
        if credit_terms(client, v)[2] and v["status"] != "Declared non-MSME":
            flagged.append(name)
    if flagged:
        add("AGREEMENT_ASSUMED", HIGH, "Written agreement assumed", f"{len(flagged)} vendor(s)",
            "More than 15 days is used although no written agreement was seen. Section 15 allows only 15 days without one, so the disallowance "
            "and interest may be understated. Reports will list this as an assumption. Vendors: "
            + ", ".join(sorted(flagged)[:10]) + (f" and {len(flagged) - 10} more" if len(flagged) > 10 else "") + ".", "x")
    for r in client.q("SELECT ledger_name, SUM(amount) AS a FROM opening_inputs GROUP BY ledger_name"):
        g = client.one("SELECT * FROM ledgers WHERE name=?", (r["ledger_name"],))
        if g and (r["a"] > g["opening"] or client.one("SELECT 1 FROM opening_bills WHERE ledger_id=?", (g["id"],))):
            add("OPENING_TYPED", HIGH, "Opening bills no longer fit", r["ledger_name"],
                "The opening bills you loaded do not fit the Tally opening balance any more, so they are not used. Please load them again.", r["ledger_name"])
    for r in client.q("SELECT mm.*, (SELECT COALESCE(SUM(m.amount),0) FROM matches m JOIN bills b ON b.id=m.bill_id JOIN settlements s ON s.id=m.settlement_id "
                      "WHERE b.bill_key=mm.bill_key AND s.skey=mm.skey AND m.basis='Manual') AS used FROM manual_matches mm"):
        if r["used"] != r["amount"]:
            add("MANUAL_STALE", HIGH, "Matching by hand no longer fits", r["bill_key"].split("|")[1],
                f"A payment was matched by hand for {rupees(r['amount'])}, but only {rupees(r['used'])} can be used because the Tally data changed. Please match it again.",
                f"{r['skey']}|{r['bill_key']}", r["amount"])

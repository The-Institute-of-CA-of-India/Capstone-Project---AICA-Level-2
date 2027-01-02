"""MSME Compliance Desk - reads Tally XML and Bills Payable Excel, and builds the bill ledger.

You do not need to open this file. Run app.py.

Sign used everywhere in the app: credit is plus, debit is minus (same as Tally XML).
All money is held in paise (whole numbers), so nothing is lost in rounding.
"""
import hashlib
import io
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl

from md_db import BILLWISE, OLDEST, DeskError, guarded, fy_of, now, read_date, show_date

NO_ACCOUNTING = {"memorandum", "memo", "purchase order", "sales order", "receipt note", "delivery note",
                 "rejections in", "rejections out", "stock journal", "physical stock",
                 "reversing journal", "material in", "material out", "job work in order",
                 "job work out order", "attendance"}
BASE_TYPES = {"purchase", "payment", "journal", "debit note", "credit note", "receipt",
              "contra", "sales", "payroll"} | NO_ACCOUNTING


# ------------------------------------------------------------------ reading values
def paise(text):
    """'-1,18,000.00' -> -11800000. Foreign currency text keeps the rupee part after '='."""
    if text is None:
        return 0
    s = str(text).strip()
    if not s:
        return 0
    if "=" in s:
        s = s.split("=")[-1]
    neg = "-" in s or "(" in s
    side = re.search(r"\b(dr|cr)\.?\s*$", s, re.I)
    digits = re.sub(r"[^0-9.]", "", re.sub(r"(?i)rs\.?|inr|dr\.?|cr\.?", "", s))
    if not digits:
        raise DeskError(f"The amount '{text}' could not be read.")
    try:
        value = int((Decimal(digits) * 100).quantize(Decimal(1)))
    except InvalidOperation:
        raise DeskError(f"The amount '{text}' could not be read.")
    if side:
        return -value if side.group(1).lower() == "dr" else value
    return -value if neg else value


def tally_date(text):
    s = (text or "").strip()
    if re.fullmatch(r"\d{8}", s):
        try:
            return datetime.strptime(s, "%Y%m%d").date().isoformat()
        except ValueError:
            return None
    try:
        return read_date(s) if s else None
    except DeskError:
        return None


def days_in(text):
    m = re.search(r"(\d+)\s*(day|week|month)?", (text or "").lower())
    if not m or re.search(r"\d+-\w+-\d+", text or ""):
        return None
    return int(m.group(1)) * {"week": 7, "month": 30}.get(m.group(2), 1)


def yes(text):
    return (text or "").strip().lower() == "yes"


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ------------------------------------------------------------------ Tally XML
def read_tally_xml(path):
    """Tally files can contain characters that normal XML readers reject. They are cleaned here."""
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16", errors="replace")
    elif raw[:200].count(b"\x00") > 20:
        text = raw.decode("utf-16-le", errors="replace")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
    del raw
    if "<!DOCTYPE" in text[:5000].upper() or "<!ENTITY" in text.upper():
        raise DeskError("This XML file is not a normal Tally export, so it was not opened.")
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)
    text = re.sub(r"&#(x[0-9a-fA-F]+|\d+);", _good_char, text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", text)
    text = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", text)
    text = re.sub(r"<(/?)([A-Za-z_][\w.-]*):", r"<\1\2_", text)
    if "<TALLYMESSAGE" not in text.upper():
        raise DeskError("This file has no Tally data in it. In TallyPrime, export as 'XML (Data Interchange)'.")
    try:
        for _, el in ET.iterparse(io.BytesIO(text.encode("utf-8")), events=("end",)):
            if el.tag in ("GROUP", "LEDGER", "VOUCHERTYPE", "VOUCHER"):
                yield el
                el.clear()
    except ET.ParseError as e:
        raise DeskError(f"The XML file is damaged or incomplete ({e}). Please export it again from Tally.")


def _good_char(m):
    s = m.group(1)
    n = int(s[1:], 16) if s[0] in "xX" else int(s)
    ok = n in (9, 10, 13) or 32 <= n <= 0xD7FF or 0xE000 <= n <= 0xFFFD or 0x10000 <= n <= 0x10FFFF
    return m.group(0) if ok else ""


def _t(el, *tags):
    for tag in tags:
        v = el.findtext(tag)
        if v and v.strip():
            return v.strip()
    return ""


def _name(el):
    return re.sub(r"\s+", " ", (el.get("NAME") or _t(el, "NAME", "NAME.LIST/NAME", "LANGUAGENAME.LIST/NAME.LIST/NAME"))).strip()


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _ledger(el):
    msme = [f"{x.tag}={x.text.strip()}" for x in el.iter()
            if re.search("MSME|UDYAM", x.tag.upper()) and x.text and x.text.strip()]
    bills = []
    for b in el.findall("BILLALLOCATIONS.LIST"):
        amt = paise(_t(b, "OPENINGBALANCE", "AMOUNT"))
        if amt:
            bills.append((_clean(_t(b, "NAME")), tally_date(_t(b, "BILLDATE")),
                          days_in(_t(b, "BILLCREDITPERIOD")), amt))
    gstin = _t(el, "PARTYGSTIN")
    for g in el.iter("GSTIN"):
        gstin = (g.text or "").strip() or gstin
    return dict(name=_name(el), parent=_clean(_t(el, "PARENT")), opening=paise(_t(el, "OPENINGBALANCE")),
                pan=_t(el, "INCOMETAXNUMBER").upper().replace(" ", ""), gstin=gstin.upper().replace(" ", ""),
                billwise=1 if yes(_t(el, "ISBILLWISEON")) else 0,
                credit_days=days_in(_t(el, "BILLCREDITPERIOD")), tax_type=_t(el, "TAXTYPE"),
                email=_t(el, "EMAIL"), phone=_t(el, "LEDGERMOBILE", "LEDGERPHONE"),
                msme_raw="; ".join(msme), bills=bills)


def _line(e):
    amount = paise(_t(e, "AMOUNT"))
    refs = []
    for b in e.findall("BILLALLOCATIONS.LIST"):
        amt = paise(_t(b, "AMOUNT"))
        if amt:
            refs.append((_clean(_t(b, "BILLTYPE")) or "On Account", _clean(_t(b, "NAME")), amt,
                         days_in(_t(b, "BILLCREDITPERIOD"))))
    banks = [b for b in e.findall("BANKALLOCATIONS.LIST") if _t(b, "AMOUNT", "TRANSACTIONTYPE", "DATE")]
    bank_dates = [tally_date(_t(b, "BANKERSDATE")) for b in banks]
    return dict(ledger=_clean(_t(e, "LEDGERNAME")), amount=amount, refs=refs,
                instrument=", ".join(filter(None, (_t(b, "INSTRUMENTNUMBER") for b in banks))),
                instrument_date=tally_date(_t(banks[0], "INSTRUMENTDATE")) if banks else None,
                bank_date=max(bank_dates) if banks and all(bank_dates) else None,
                pay_mode=_t(banks[0], "TRANSACTIONTYPE") if banks else "")


def _voucher(el):
    """Tally repeats entries under different headings. The set that balances is used."""
    a = [_line(e) for e in el.findall("ALLLEDGERENTRIES.LIST")]
    b = [_line(e) for e in el.findall("LEDGERENTRIES.LIST")]
    inv = []
    for tag in ("ALLINVENTORYENTRIES.LIST", "INVENTORYENTRIES.LIST"):
        for i in el.findall(tag):
            inv += [_line(e) for e in i.findall("ACCOUNTINGALLOCATIONS.LIST")]
        if inv:
            break
    options = [[x for x in o if x["ledger"]] for o in (a, b, a + inv, b + inv)]
    options = [o for o in options if o]
    lines = next((o for o in options if sum(x["amount"] for x in o) == 0), max(options, key=len, default=[]))
    d = tally_date(_t(el, "DATE"))
    guid = _t(el, "GUID") or el.get("REMOTEID") or ""
    body = repr([(x["ledger"], x["amount"], x["refs"], x["instrument"], x["bank_date"]) for x in lines])
    v = dict(guid=guid, alter_id=_t(el, "ALTERID"), number=_t(el, "VOUCHERNUMBER"), date=d,
             vtype=_clean(_t(el, "VOUCHERTYPENAME") or el.get("VCHTYPE") or ""),
             party=_clean(_t(el, "PARTYLEDGERNAME")), reference=_clean(_t(el, "REFERENCE")),
             reference_date=tally_date(_t(el, "REFERENCEDATE")), narration=_t(el, "NARRATION"),
             cancelled=yes(_t(el, "ISCANCELLED")) or yes(_t(el, "ISDELETED")) or
             (el.get("ACTION") or "").lower() in ("cancel", "delete"),
             optional=yes(_t(el, "ISOPTIONAL")), postdated=yes(_t(el, "ISPOSTDATED")), lines=lines,
             balanced=sum(x["amount"] for x in lines) == 0)
    if not guid:
        v["guid"] = "NOGUID-" + hashlib.sha256(
            repr((v["vtype"], v["number"], d, v["party"])).encode()).hexdigest()[:24]
    v["content_hash"] = hashlib.sha256(repr([v[k] for k in (
        "number", "date", "vtype", "party", "reference", "reference_date", "narration",
        "cancelled", "optional", "postdated")]).encode() + body.encode()).hexdigest()
    return v


@guarded
def import_tally(client, path, user, progress=lambda text: None):
    """Masters and Day Book files both come here. Returns a summary in plain words."""
    con = client.con
    sha = file_sha(path)
    old = client.one("SELECT at FROM imports WHERE sha256=?", (sha,))
    if old:
        raise DeskError(f"This same file was already imported on {old['at'].replace('T', ' ')}. Nothing was changed.")
    progress("Reading the Tally file...")
    groups, types, ledgers, vouchers = [], [], [], {}
    repeated = 0
    for el in read_tally_xml(path):
        if el.tag == "GROUP":
            groups.append((_name(el), _clean(_t(el, "PARENT"))))
        elif el.tag == "VOUCHERTYPE":
            types.append((_name(el), _clean(_t(el, "PARENT"))))
        elif el.tag == "LEDGER":
            ledgers.append(_ledger(el))
        else:
            v = _voucher(el)
            if not v["date"]:
                raise DeskError(f"Voucher {v['number'] or '(no number)'} has no readable date. Nothing was imported.")
            repeated += v["guid"] in vouchers
            vouchers[v["guid"]] = v
            if len(vouchers) % 2000 == 0:
                progress(f"Read {len(vouchers)} vouchers...")
    if not (ledgers or vouchers):
        raise DeskError("No ledgers or vouchers were found in this file.")
    kind = "Day Book" if vouchers else "Masters"
    return store(client, path, sha, kind, groups, types, ledgers, vouchers, user, progress, repeated)


EXCEL = "XL"            # the identity of every entry that came from a table and not from Tally XML starts with this


def _carry(client, gone):
    """Details typed for a bill move to the same bill when a Tally Day Book takes the place of Excel rows."""
    now_ = defaultdict(list)
    for b in client.q("SELECT b.bill_key, b.bill_no, b.bill_date, g.name FROM bills b JOIN ledgers g ON g.id=b.ledger_id"):
        now_[(b["name"].lower(), _header(b["bill_no"]) + re.sub(r"[^0-9]", "", b["bill_no"] or ""), fy_of(b["bill_date"]))].append(b["bill_key"])
    for key, who in gone.items():
        new = now_.get(who, [])
        for t in ("bill_inputs", "bill_adjust"):
            if len(new) == 1:
                client.con.execute(f"UPDATE OR IGNORE {t} SET bill_key=? WHERE bill_key=?", (new[0], key))


def store(client, path, sha, kind, groups, types, ledgers, vouchers, user, progress, repeated=0, excel=False, remove=(), after=None):
    """Saves ledgers and vouchers, then builds the bills again. All of it is saved, or nothing."""
    con = client.con
    dates = sorted(v["date"] for v in vouchers.values())
    try:
        cur = con.execute("INSERT INTO imports(kind,file_name,sha256,first_date,last_date,user,at) VALUES(?,?,?,?,?,?,?)",
                          (kind, Path(path).name, sha, dates[0] if dates else None,
                           dates[-1] if dates else None, user, now()))
        imp = cur.lastrowid
        taken, gone = 0, {}
        if vouchers and not excel:      # the full Day Book takes the place of Excel rows of the same dates
            old = [r["id"] for r in client.q("SELECT id FROM vouchers WHERE guid LIKE ? AND date BETWEEN ? AND ?", (EXCEL + "%", dates[0], dates[-1]))]
            for i in old:
                for b in client.q("SELECT b.bill_key, b.bill_no, b.bill_date, g.name FROM bills b JOIN ledgers g ON g.id=b.ledger_id WHERE b.voucher_id=?", (i,)):
                    gone[b["bill_key"]] = (b["name"].lower(), _header(b["bill_no"]) + re.sub(r"[^0-9]", "", b["bill_no"] or ""), fy_of(b["bill_date"]))
                con.execute("DELETE FROM vouchers WHERE id=?", (i,))
            taken = len(old)
        for i in remove:
            con.execute("DELETE FROM vouchers WHERE id=?", (i,))
        con.executemany("INSERT INTO groups VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET parent=excluded.parent",
                        [(n, p, imp) for n, p in groups if n])
        con.executemany("INSERT INTO voucher_types VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET parent=excluded.parent",
                        [(n, p, imp) for n, p in types if n])
        for L in ledgers:
            if not L["name"]:
                continue
            row = client.one("SELECT id, in_masters FROM ledgers WHERE name=?", (L["name"],))
            vals = [L[k] for k in ("parent", "opening", "pan", "gstin", "billwise", "credit_days",
                                   "tax_type", "email", "phone", "msme_raw")]
            if row and row["in_masters"] and kind == "Day Book":
                continue        # opening balances are only taken from a Masters file
            if row:
                con.execute("UPDATE ledgers SET parent=?,opening=?,pan=?,gstin=?,billwise=?,credit_days=?,tax_type=?,"
                            "email=?,phone=?,msme_raw=?,in_masters=1,import_id=? WHERE id=?", vals + [imp, row["id"]])
                lid = row["id"]
                con.execute("DELETE FROM opening_bills WHERE ledger_id=?", (lid,))
            else:
                lid = con.execute("INSERT INTO ledgers(parent,opening,pan,gstin,billwise,credit_days,tax_type,email,"
                                  "phone,msme_raw,import_id,name) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                                  vals + [imp, L["name"]]).lastrowid
            con.executemany("INSERT INTO opening_bills(ledger_id,ref,bill_date,credit_days,amount) VALUES(?,?,?,?,?)",
                            [(lid, *b) for b in L["bills"]])
        ids = {r["name"].lower(): r["id"] for r in client.q("SELECT id,name FROM ledgers")}
        new = changed = same = 0
        for i, v in enumerate(vouchers.values()):
            if i % 2000 == 0:
                progress(f"Saving vouchers... {i} of {len(vouchers)}")
            row = client.one("SELECT id,content_hash,date FROM vouchers WHERE guid=?", (v["guid"],))
            if row and row["content_hash"] == v["content_hash"]:
                con.execute("UPDATE vouchers SET last_seen_import=?, missing_since=NULL WHERE id=?", (imp, row["id"]))
                same += 1
                continue
            if row:
                con.execute("DELETE FROM vouchers WHERE id=?", (row["id"],))
                client.log(user, f"Voucher {v['number']} of {show_date(v['date'])} was replaced by a newer copy")
                changed += 1
            else:
                new += 1
            vid = con.execute(
                "INSERT INTO vouchers(guid,alter_id,content_hash,number,date,vtype,party,reference,reference_date,"
                "narration,counts,why_not,problem,import_id,last_seen_import) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (v["guid"], v["alter_id"], v["content_hash"], v["number"], v["date"], v["vtype"], v["party"],
                 v["reference"], v["reference_date"], v["narration"],
                 0 if v["cancelled"] or v["optional"] else 1,
                 "Cancelled in Tally" if v["cancelled"] else "Optional voucher" if v["optional"] else None,
                 None if v["balanced"] else "Debit and credit do not agree", imp, imp)).lastrowid
            for x in v["lines"]:
                key = x["ledger"].lower()
                if key not in ids:
                    ids[key] = con.execute("INSERT INTO ledgers(name,in_masters,import_id) VALUES(?,0,?)",
                                           (x["ledger"], imp)).lastrowid
                line = con.execute("INSERT INTO lines(voucher_id,ledger_id,amount,instrument,instrument_date,bank_date,"
                                   "pay_mode) VALUES(?,?,?,?,?,?,?)",
                                   (vid, ids[key], x["amount"], x["instrument"], x["instrument_date"],
                                    x["bank_date"], x["pay_mode"])).lastrowid
                con.executemany("INSERT INTO line_refs(line_id,ref_type,ref,amount,credit_days) VALUES(?,?,?,?,?)",
                                [(line, *r) for r in x["refs"]])
        if vouchers and not excel:    # in Tally earlier but absent from the new file for the same dates
            con.execute("UPDATE vouchers SET missing_since=? WHERE date BETWEEN ? AND ? AND last_seen_import<>?",
                        (now(), dates[0], dates[-1], imp))
        progress("Building bills and matching payments...")
        rebuild(client)
        sync_vendors(client)
        if gone:
            _carry(client, gone)
        extra = after() if after else ""
        parts = []
        if ledgers:
            parts.append(f"{len(ledgers)} ledgers")
        if vouchers:
            parts.append(f"{new} new, {changed} changed and {same} unchanged vouchers, "
                         f"{show_date(dates[0])} to {show_date(dates[-1])}")
        if repeated:
            parts.append(f"{repeated} repeated vouchers in the file were read once")
        if taken:
            parts.append(f"{taken} entries loaded earlier from Excel for these dates were replaced by this Day Book")
        if remove:
            parts.append(f"{len(remove)} earlier rows that are no longer in the file were removed")
        if extra:
            parts.append(extra)
        summary = f"{kind}: " + "; ".join(parts)
        con.execute("UPDATE imports SET summary=? WHERE id=?", (summary, imp))
        client.log(user, f"Imported {Path(path).name}. {summary}")
        con.commit()
        return summary
    except Exception:
        con.rollback()
        raise


def clear_tally_data(client, user, reason):
    """Removes imported Tally data so it can be imported afresh. Typed-in information is kept."""
    if client.any_locked():
        raise DeskError("A year is locked for this client, so the Tally data cannot be removed.")
    if not reason.strip():
        raise DeskError("Please give a reason.")
    con = client.con
    try:
        for t in ("matches", "settlements", "bill_results", "bills", "line_refs", "lines", "vouchers", "opening_bills",
                  "ledgers", "groups", "voucher_types", "bp_rows", "imports", "exceptions"):
            con.execute(f"DELETE FROM {t}")
        con.execute("INSERT INTO overrides(record,field,old,new,reason,user,at) VALUES(?,?,?,?,?,?,?)",
                    ("Tally data", "all imports", "present", "removed", reason.strip(), user, now()))
        client.log(user, "Imported Tally data removed: " + reason.strip())
        con.commit()
    except Exception:
        con.rollback()
        raise


# ------------------------------------------------------------------ classifying ledgers
class Chart:
    """Works out what each ledger is, by following its group up to the top."""

    def __init__(self, client):
        self.parent = {r["name"].lower(): (r["parent"] or "").lower() for r in client.q("SELECT name,parent FROM groups")}
        wanted = ((client.profile() or {}).get("creditor_groups") or "Sundry Creditors")
        self.creditor_groups = {x.strip().lower() for x in wanted.split(",") if x.strip()}
        self.kind, self.name, self.row = {}, {}, {}
        for r in client.q("SELECT * FROM ledgers"):
            self.name[r["id"]] = r["name"]
            self.row[r["id"]] = r
            self.kind[r["id"]] = self._kind(r)
        self.vtype = {r["name"].lower(): (r["parent"] or "").lower() for r in client.q("SELECT name,parent FROM voucher_types")}

    def chain(self, group):
        out, g = [], (group or "").lower()
        while g and g not in out:
            out.append(g)
            g = self.parent.get(g, "")
        return out

    def _kind(self, r):
        ch = set(self.chain(r["parent"]))
        name, tax = r["name"].lower(), (r["tax_type"] or "").lower()
        if ch & self.creditor_groups:
            return "creditor"
        if "sundry debtors" in ch:
            return "debtor"
        if ch & {"bank accounts", "bank od a/c", "bank occ a/c"}:
            return "bank"
        if "cash-in-hand" in ch or name == "cash":
            return "cash"
        if "duties & taxes" in ch:
            if tax == "tds" or re.search(r"\btds\b|194[a-z]?\b", name):
                return "tds"
            if tax == "gst" or re.search(r"gst|cess", name):
                return "gst"
            return "other"
        if "fixed assets" in ch:
            return "capital"
        if ch & {"purchase accounts", "direct expenses", "indirect expenses", "expenses (direct)", "expenses (indirect)"}:
            return "expense"
        return "other"

    def base_type(self, vtype):
        seen, t = set(), (vtype or "").lower()
        while t and t not in seen:
            if t in BASE_TYPES:
                return t
            seen.add(t)
            t = self.vtype.get(t, "")
        return (vtype or "").lower()


def records_of(client, ledger_name):
    """Bill-wise or not: the vendor's own setting, otherwise the client's."""
    r = client.one("SELECT v.records FROM vendor_links k JOIN vendors v ON v.id=k.vendor_id WHERE k.ledger_name=?", (ledger_name,))
    return (r and r["records"]) or (client.profile() or {}).get("records") or BILLWISE


def _share(total, weights):
    """Splits a total in proportion, with no paise lost."""
    whole, out, run, given = sum(weights), [], 0, 0
    for w in weights:
        run += w
        upto = total * run // whole if whole else 0
        out.append(upto - given)
        given = upto
    return out


# ------------------------------------------------------------------ bills, payments and matching
def rebuild(client):
    """Re-creates bills, settlements and matching from the stored Tally vouchers."""
    con = client.con
    for t in ("matches", "settlements", "bill_results", "bills"):
        con.execute(f"DELETE FROM {t}")
    chart = Chart(client)
    for r in client.q("SELECT DISTINCT vtype FROM vouchers"):
        base = chart.base_type(r["vtype"])
        con.execute("UPDATE vouchers SET base_type=? WHERE vtype IS ?", (base, r["vtype"]))
        if base in NO_ACCOUNTING:
            con.execute("UPDATE vouchers SET counts=0, why_not='Not an accounting entry' WHERE vtype IS ? AND counts=1",
                        (r["vtype"],))
        else:
            con.execute("UPDATE vouchers SET counts=1, why_not=NULL WHERE vtype IS ? AND why_not='Not an accounting entry'",
                        (r["vtype"],))
    creditors = [i for i, k in chart.kind.items() if k == "creditor"]
    opening_date = (client.profile() or {}).get("opening_date") or \
        (client.one("SELECT MIN(date) FROM vouchers")[0] or "1900-01-01")

    bills, setts = defaultdict(list), defaultdict(list)
    origin = {}     # (ledger, ref) -> +1 if the reference began as a bill, -1 if it began as an advance

    def add_bill(**b):
        b["id"] = con.execute(
            "INSERT INTO bills(bill_key,ledger_id,voucher_id,ref,bill_no,bill_date,book_date,gross,expense,gst,capital,"
            "other,tally_credit_days,no_ref,is_opening) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [b.get(k) for k in ("key", "ledger", "voucher", "ref", "bill_no", "bill_date", "book_date", "gross")] +
            [b.get(k) or 0 for k in ("expense", "gst", "capital", "other")] +
            [b.get("credit_days"), b.get("no_ref") or 0, b.get("is_opening") or 0]).lastrowid
        b["left"] = b["gross"]
        b.setdefault("advance", [])
        bills[b["ledger"]].append(b)
        return b

    guids = {r["id"]: r["guid"] for r in client.q("SELECT id,guid FROM vouchers")}
    serial = defaultdict(int)

    def add_sett(ledger, voucher, kind, rtype, ref, vdate, adate, basis, amount):
        skey = f"{guids.get(voucher, 'OPEN')}|{chart.name[ledger]}|{kind}|{ref}"
        serial[skey] += 1
        skey += f"|{serial[skey]}"
        s = dict(id=con.execute("INSERT INTO settlements(ledger_id,voucher_id,kind,ref_type,ref,voucher_date,"
                                "actual_date,date_basis,amount,skey) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (ledger, voucher, kind, rtype, ref, vdate, adate, basis, amount, skey)).lastrowid,
                 skey=skey, ref=(ref or "").lower(), date=vdate, actual=adate, left=amount)
        setts[ledger].append(s)
        return s

    # opening balances
    for lid in creditors:
        rows = client.q("SELECT * FROM opening_bills WHERE ledger_id=? ORDER BY bill_date,id", (lid,))
        items = [(r["ref"] or "", r["bill_date"] or opening_date, r["credit_days"], r["amount"]) for r in rows]
        if not items:       # bills typed in by the user, when Tally has none
            items = [(r["ref"] or "", r["bill_date"], None, r["amount"]) for r in client.q(
                "SELECT * FROM opening_inputs WHERE ledger_name=? ORDER BY bill_date,id", (chart.name[lid],))]
            if sum(x[3] for x in items) > max(chart.row[lid]["opening"], 0):
                items = []      # no longer fits the Tally balance; listed on the Problems page
        rest = chart.row[lid]["opening"] - sum(x[3] for x in items)
        if rest:
            items.append(("", opening_date, None, rest))
        for n, (ref, d, cd, amt) in enumerate(items):
            origin.setdefault((lid, ref.lower()), 1 if amt > 0 else -1)
            if amt > 0:
                add_bill(key=f"OPEN|{chart.name[lid]}|{ref}|{n}", ledger=lid, voucher=None, ref=ref,
                         bill_no=ref or "Opening balance", bill_date=d, book_date=min(d, opening_date), gross=amt,
                         other=amt, credit_days=cd, no_ref=0 if ref else 1, is_opening=1)
            else:
                add_sett(lid, None, "Opening advance", "Advance" if ref else "On Account", ref, d, d,
                         "Opening balance", -amt)

    lines, refs = defaultdict(list), defaultdict(list)
    for r in client.q("SELECT l.* FROM lines l JOIN vouchers v ON v.id=l.voucher_id WHERE v.counts=1 ORDER BY l.id"):
        lines[r["voucher_id"]].append(r)
    for r in client.q("SELECT * FROM line_refs ORDER BY id"):
        refs[r["line_id"]].append((r["ref_type"], r["ref"] or "", r["amount"], r["credit_days"]))
    todo = [v for v in client.q("SELECT * FROM vouchers WHERE counts=1 ORDER BY date,id")
            if any(chart.kind[x["ledger_id"]] == "creditor" for x in lines[v["id"]])]

    def split(line):
        """Bill references on a line. Anything Tally left without one is 'On Account'."""
        out = [x for x in refs[line["id"]]]
        rest = line["amount"] - sum(x[2] for x in out)
        if rest:
            out.append(("On Account", "", rest, None))
        return [(t, "" if t.lower() == "on account" else ref, a, c) for t, ref, a, c in out]

    for v in todo:
        for x in lines[v["id"]]:
            if chart.kind[x["ledger_id"]] == "creditor":
                for t, ref, amt, _ in split(x):
                    if ref:
                        origin.setdefault((x["ledger_id"], ref.lower()), 1 if amt > 0 else -1)

    for v in todo:
        vl, base = lines[v["id"]], v["base_type"]
        kind = lambda x: chart.kind[x["ledger_id"]]
        party_cr = [x for x in vl if kind(x) == "creditor" and x["amount"] > 0]
        party_dr = [x for x in vl if kind(x) == "creditor" and x["amount"] < 0]
        contra = [x for x in vl if kind(x) != "creditor"]
        tds = sum(x["amount"] for x in contra if kind(x) == "tds" and x["amount"] > 0) if party_cr and not party_dr else 0
        comp = {k: -sum(x["amount"] for x in contra if kind(x) == k) for k in ("expense", "gst", "capital")}
        makes_bill = base not in ("payment", "receipt", "contra", "debit note")

        # ---- credits to a vendor: bills, or reversal of a payment
        weights = [x["amount"] for x in party_cr]
        tds_parts = _share(tds, weights)
        comp_parts = {k: _share(val, weights) for k, val in comp.items()}
        for i, x in enumerate(party_cr):
            lid, parts = x["ledger_id"], split(x)
            fresh, adv, back = [], [], []
            for t, ref, amt, cd in parts:
                if amt < 0:
                    add_sett(lid, v["id"], "Adjustment", t, ref, v["date"], v["date"], "Voucher date", -amt)
                elif not makes_bill:
                    back.append((t, ref, amt, cd))
                elif ref and t.lower() == "agst ref" and origin[(lid, ref.lower())] < 0:
                    adv.append((ref, amt))
                elif ref and t.lower() == "agst ref" and not any(comp[k] > 0 for k in comp):
                    back.append((t, ref, amt, cd))
                else:
                    fresh.append([t, ref, amt, cd])
            for t, ref, amt, _ in back:
                add_sett(lid, v["id"], "Reversal or refund", t, ref, v["date"], v["date"], "Voucher date", -amt)
            if adv and not fresh:
                fresh = [["New Ref", "", 0, None]]
            if not fresh:
                continue
            named = next((f for f in fresh if f[1]), fresh[0])
            named[2] += sum(a for _, a in adv)
            w = [f[2] for f in fresh]
            t_split = _share(tds_parts[i], w)
            c_split = {k: _share(comp_parts[k][i], w) for k in comp}
            for n, (t, ref, amt, cd) in enumerate(fresh):
                gross = amt + t_split[n]
                c = {k: c_split[k][n] for k in comp}
                only = len([f for f in fresh if f[1]]) <= 1
                b = add_bill(key=f"{v['guid']}|{chart.name[lid]}|{ref}|{n}", ledger=lid, voucher=v["id"],
                             ref=ref or v["reference"] or v["number"],
                             bill_no=(v["reference"] if only else "") or ref or v["number"],
                             bill_date=v["reference_date"] or v["date"], book_date=v["date"], gross=gross,
                             other=gross - sum(c.values()), credit_days=cd,
                             no_ref=0 if ref or (adv and fresh[n] is named) else 1, **c)
                if fresh[n] is named:
                    b["advance"] = adv
                if t_split[n]:
                    s = add_sett(lid, v["id"], "TDS", "Agst Ref", b["ref"], v["date"], v["date"], "Voucher date", t_split[n])
                    _match(con, b, s, t_split[n], "Actual")

        # ---- debits to a vendor: payments, advances, debit notes, TDS, set-off
        if party_dr:
            credit_side = [x for x in contra if x["amount"] > 0]
            main = max(credit_side, key=lambda x: x["amount"], default=None)
            mk = kind(main) if main else ""
            if base == "debit note":
                label = "Debit note"
            elif mk == "tds":
                label = "TDS"
            elif mk == "debtor":
                label = "Set-off"
            elif mk in ("bank", "cash"):
                label = "Payment"
            elif party_cr:
                label = "Transfer to another vendor"
            else:
                label = "Journal adjustment"
            actual, basis = v["date"], "Voucher date"
            if mk == "bank":
                if main["bank_date"]:
                    actual, basis = main["bank_date"], "Bank date"
                else:
                    basis = "Voucher date, no bank date in Tally"
            for x in party_dr:
                for t, ref, amt, _ in split(x):
                    add_sett(x["ledger_id"], v["id"], label, t, ref, v["date"], actual, basis, -amt)

    manual = defaultdict(list)
    for r in client.q("SELECT * FROM manual_matches ORDER BY id"):
        manual[r["skey"]].append((r["bill_key"], r["amount"]))
    for lid in creditors:
        if records_of(client, chart.name[lid]) == OLDEST:       # Tally references are ignored
            for b in bills[lid]:
                b["advance"] = []
            for s in setts[lid]:
                s["ref"] = ""
        _match_ledger(con, bills[lid], setts[lid], manual)


def _match(con, b, s, amount, basis):
    con.execute("INSERT INTO matches(bill_id,settlement_id,amount,basis) VALUES(?,?,?,?)", (b["id"], s["id"], amount, basis))
    b["left"] -= amount
    s["left"] -= amount


def _match_ledger(con, bills, setts, manual):
    bills = sorted(bills, key=lambda b: (b["bill_date"], b["id"]))
    setts = sorted(setts, key=lambda s: (s["date"], s["id"]))
    # 0. matching done by the user comes first. What the user leaves over goes oldest first.
    by_key = {b["key"]: b for b in bills}
    for s in setts:
        for bill_key, amt in manual.get(s["skey"], ()):
            b = by_key.get(bill_key)
            n = min(amt, s["left"], b["left"]) if b else 0
            if n > 0:
                _match(con, b, s, n, "Manual")
                s["ref"] = ""
    # 1. advances that Tally itself adjusted in the purchase voucher
    for b in bills:
        for ref, amt in b["advance"]:
            for s in setts:
                if s["ref"] == ref.lower() and s["left"] > 0 and amt > 0:
                    n = min(amt, s["left"], b["left"])
                    if n > 0:
                        _match(con, b, s, n, "Actual")
                        amt -= n
    # 2. bill references given in Tally, in date order
    by_ref = defaultdict(list)
    for b in bills:
        by_ref[(b["ref"] or "").lower()].append(b)
    for s in setts:
        if not s["ref"]:
            continue
        same = by_ref.get(s["ref"], [])
        if s["left"] > 0:
            for b in same:
                n = min(s["left"], b["left"])
                if n > 0:
                    _match(con, b, s, n, "Actual")
        elif s["left"] < 0:
            for o in setts[:setts.index(s)]:
                if o["ref"] == s["ref"] and o["left"] > 0 and s["left"] < 0:
                    n = min(o["left"], -s["left"])
                    o["left"] -= n
                    s["left"] += n
            for b in reversed(same):
                n = min(-s["left"], b["gross"] - b["left"])
                if n > 0:
                    _match(con, b, s, -n, "Actual")
    # 3. refunds without a usable reference reduce the oldest unused payments
    for s in setts:
        for o in (setts if s["left"] < 0 else ()):
            if s["left"] < 0 < o["left"]:
                n = min(o["left"], -s["left"])
                o["left"] -= n
                s["left"] += n
    # 4. everything else: oldest bill first, marked Estimated
    waiting = [b for b in bills if b["left"] > 0]
    for s in setts:
        while waiting and waiting[0]["left"] <= 0:
            waiting.pop(0)
        for b in waiting:
            if s["left"] <= 0:
                break
            n = min(s["left"], b["left"])
            if n > 0:
                _match(con, b, s, n, "Estimated")
    con.executemany("UPDATE settlements SET unused=? WHERE id=?", [(s["left"], s["id"]) for s in setts])


# ------------------------------------------------------------------ Bills Payable Excel
def _header(cell):
    return re.sub(r"[^a-z]", "", str(cell or "").lower())


def _group_summary(ws):
    """Tally's Group Summary of Sundry Creditors: one closing balance per vendor, no bills."""
    rows, col, debit, credit = [], None, None, None
    for n, row in enumerate(ws.iter_rows(), 1):
        vals = [c.value for c in row]
        heads = [_header(x) for x in vals]
        if col is None and "particulars" in heads:
            col = heads.index("particulars")
        if col is None:
            continue
        if credit is None:
            if "credit" in heads and "debit" in heads:
                credit = len(heads) - 1 - heads[::-1].index("credit")
                debit = len(heads) - 1 - heads[::-1].index("debit")
            continue
        name = _clean(str(vals[col] or ""))
        if not name or _header(name) in ("grandtotal", "total"):
            continue
        amt = abs(paise(vals[credit])) - abs(paise(vals[debit]))
        if amt:
            rows.append((name, "", None, amt, n))
    return rows


def read_bills_payable(path):
    """Returns (rows, date found in the heading or None). Also reads a Group Summary."""
    if str(path).lower().endswith(".xls"):
        raise DeskError("This is an old .xls file. In Tally choose Excel (.xlsx), or open it in Excel and save as .xlsx.")
    try:
        wb = openpyxl.load_workbook(path, data_only=True)
    except Exception:
        raise DeskError("This Excel file could not be opened. Please export it again from Tally.")
    ws = wb.active
    cols, as_on, rows, party = None, None, [], None
    for n, row in enumerate(ws.iter_rows(), 1):
        vals = [c.value for c in row]
        if cols is None:
            heads = [_header(x) for x in vals]
            amount = next((i for i, h in enumerate(heads) if h.startswith("pending")), None)
            if amount is not None and any("party" in h for h in heads):
                cols = dict(amount=amount, party=next(i for i, h in enumerate(heads) if "party" in h),
                            date=next((i for i, h in enumerate(heads) if h == "date"), None),
                            ref=next((i for i, h in enumerate(heads) if h.startswith("ref")), None))
                if cols["date"] is None or cols["ref"] is None:
                    raise DeskError("The Date or Ref. No. column is missing. In Tally use Bills Payable, not the group summary.")
                continue
            for x in vals:
                for d in re.findall(r"\d{1,2}-[A-Za-z]{3}-\d{2,4}|\d{1,2}[-/]\d{1,2}[-/]\d{4}", str(x or "")):
                    try:
                        as_on = read_date(d)
                    except DeskError:
                        pass
            continue
        cell = row[cols["amount"]]
        ref, d = vals[cols["ref"]], vals[cols["date"]]
        if vals[cols["party"]]:
            party = _clean(str(vals[cols["party"]]))
        if cell.value in (None, "") or (ref in (None, "") and d in (None, "")):
            continue            # blank line or the total at the bottom
        if not party:
            raise DeskError(f"Row {n} of the Bills Payable file has no party name.")
        if isinstance(cell.value, (int, float)):
            amt = int((Decimal(str(cell.value)) * 100).quantize(Decimal(1)))
            if re.search(r'"?\bDr\b"?', cell.number_format or "") and "Cr" not in cell.number_format:
                amt = -abs(amt)     # Tally can show Dr only through the cell format
        else:
            amt = paise(cell.value)
        d = d.date().isoformat() if isinstance(d, datetime) else tally_date(str(d or ""))
        ref = _clean(str(ref or ""))
        rows.append((party, "" if ref.lower() == "on account" else ref, d, amt, n))
    if cols is None:
        rows = _group_summary(ws)
        if not rows:
            raise DeskError("The heading row was not found. Use Bills Payable (Date, Ref. No., Party's Name, Pending Amount) "
                            "or the Group Summary of Sundry Creditors (Particulars, Debit, Credit).")
    if not rows:
        raise DeskError("No bills were found in this file.")
    return rows, as_on


def import_bills_payable(client, path, as_on, user, rows=None):
    rows = rows or read_bills_payable(path)[0]
    sha = file_sha(path)
    con = client.con
    if client.one("SELECT 1 FROM imports WHERE sha256=? AND as_on=?", (sha, as_on)):
        raise DeskError("This same file was already imported for this date. Nothing was changed.")
    if client.one("SELECT 1 FROM years WHERE fy=? AND locked=1", (fy_of(as_on),)):
        raise DeskError("That year is locked. Nothing was imported.")
    what = "Bills Payable" if any(r[1] or r[2] for r in rows) else "Vendor balances"
    try:
        con.execute("DELETE FROM imports WHERE kind IN ('Bills Payable','Vendor balances') AND as_on=?", (as_on,))
        imp = con.execute("INSERT INTO imports(kind,file_name,sha256,as_on,summary,user,at) VALUES(?,?,?,?,?,?,?)",
                          (what, Path(path).name, sha, as_on,
                           f"{what}: {len(rows)} rows as on {show_date(as_on)}", user, now())).lastrowid
        con.executemany("INSERT INTO bp_rows(import_id,party,ref,bill_date,amount,row_no) VALUES(?,?,?,?,?,?)",
                        [(imp, *r) for r in rows])
        client.log(user, f"Imported {Path(path).name} as on {show_date(as_on)}")
        con.commit()
    except Exception:
        con.rollback()
        raise
    return f"{what}: {len(rows)} rows as on {show_date(as_on)}"


# ------------------------------------------------------------------ vendors
def sync_vendors(client):
    """Every vendor ledger in Tally gets a vendor record. Typed-in details are never overwritten."""
    con, chart = client.con, Chart(client)
    linked = {r["ledger_name"].lower(): r["vendor_id"] for r in client.q("SELECT * FROM vendor_links")}
    used = {r[0] for r in client.q("SELECT DISTINCT l.ledger_id FROM lines l JOIN vouchers v ON v.id=l.voucher_id WHERE v.counts=1")}
    listed = {r[0] for r in client.q("SELECT id FROM imports WHERE kind='Vendor list'")}       # kept although there is no entry yet
    made = 0
    for i, k in chart.kind.items():
        r = chart.row[i]
        if k != "creditor" or not (i in used or r["opening"] or r["import_id"] in listed):
            continue
        vid = linked.get(r["name"].lower())
        if vid is None:
            vid = con.execute("INSERT INTO vendors(name,pan,gstin,email,phone) VALUES(?,?,?,?,?)",
                              (r["name"], r["pan"] or "", r["gstin"] or "", r["email"] or "", r["phone"] or "")).lastrowid
            con.execute("INSERT INTO vendor_links VALUES(?,?)", (r["name"], vid))
            made += 1
        else:
            for f in ("pan", "gstin", "email", "phone"):
                if r[f]:
                    con.execute(f"UPDATE vendors SET {f}=? WHERE id=? AND COALESCE({f},'')=''", (r[f], vid))
    return made


def rework(client):
    """Used after an upgrade, a manual match or new opening bills."""
    rebuild(client)
    sync_vendors(client)
    client.con.commit()

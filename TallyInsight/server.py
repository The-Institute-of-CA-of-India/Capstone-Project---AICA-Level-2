#!/usr/bin/env python3
"""
Tally Insight - a LAN web dashboard for Tally (TallyPrime / Tally.ERP 9) data.

* Pulls masters and the full Day Book from Tally's built-in XML/HTTP server (default port 9000)
* Caches the data locally (./cache) so the dashboard is fast and works even when Tally is closed
* Serves the dashboard on your LAN (default http://<this-pc-ip>:8765)

Pure Python 3.8+ standard library - nothing to install.
"""
import datetime as dt
import gzip
import json
import os
import random
import re
import socket
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from base64 import b64decode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
sys.path.insert(0, BASE)
import zoho_export  # noqa: E402  (Tally -> Zoho Books import files)
CACHE = os.path.join(BASE, "cache")
CONFIG_PATH = os.path.join(BASE, "config.json")
DEMO_COMPANY = "Demo Trading Co. (Sample Data)"

DEFAULT_CONFIG = {
    "tally_host": "localhost",
    "tally_port": 9000,
    "tally_timeout_seconds": 600,
    "balance_timeout_seconds": 120,
    "listen_host": "0.0.0.0",
    "listen_port": 8765,
    "access_password": "",
    "data_source": "tally",
}

PROGRESS = {"busy": False, "message": "", "pct": 0, "log": []}
LOCK = threading.Lock()


# ----------------------------------------------------------------------------- config
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception as e:  # noqa
            print("WARNING: could not read config.json:", e)
    return cfg


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def set_progress(msg, pct=None):
    with LOCK:
        PROGRESS["message"] = msg
        if pct is not None:
            PROGRESS["pct"] = pct
        PROGRESS["log"] = (PROGRESS["log"] + [time.strftime("%H:%M:%S ") + msg])[-200:]
    print("  " + msg)


# ----------------------------------------------------------------------------- Tally XML helpers
class TallyError(Exception):
    pass


class TallyTimeout(TallyError):
    pass


def xesc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def tdate(d):
    """date -> Tally static-variable date string e.g. 1-Apr-2025"""
    return "%d-%s-%d" % (d.day, d.strftime("%b"), d.year)


def decode_bytes(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if len(raw) > 3 and raw[1:2] == b"\x00" and raw[3:4] == b"\x00":
        return raw.decode("utf-16-le", errors="replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


_CHARREF = re.compile(r"&#(x[0-9a-fA-F]+|\d+);")


def sanitize_xml(t):
    def fix(m):
        s = m.group(1)
        try:
            n = int(s[1:], 16) if s[0] in "xX" else int(s)
        except ValueError:
            return ""
        return m.group(0) if (n in (9, 10, 13) or n >= 32) else ""

    t = re.sub(r"^\s*<\?xml[^>]*\?>", "", t.lstrip("\ufeff"))
    t = _CHARREF.sub(fix, t)
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t)
    t = re.sub(r"&(?!(?:[a-zA-Z]+|#\d+|#x[0-9a-fA-F]+);)", "&amp;", t)
    # Tally writes user-defined fields as <UDF:NAME> without declaring the prefix in collection exports
    t = re.sub(r"<(/?)([A-Za-z_][\w.\-]*):", r"<\1\2_", t)
    t = re.sub(r"(\s)xmlns:[\w.\-]+=\"[^\"]*\"", r"\1", t)
    t = re.sub(r"(\s)([A-Za-z_][\w.\-]*):([A-Za-z_][\w.\-]*=)", r"\1\2_\3", t)
    return t


def parse_xml(text):
    try:
        root = ET.fromstring(sanitize_xml(text))
    except ET.ParseError as e:
        raise TallyError("Could not read Tally's response (%s). First 300 chars: %s" % (e, text[:300]))
    err = root.find(".//LINEERROR")
    if err is not None and (err.text or "").strip():
        raise TallyError("Tally returned an error: " + err.text.strip())
    return root


def tally_post(cfg, xml_body, timeout=None):
    url = "http://%s:%s" % (cfg["tally_host"], cfg["tally_port"])
    req = urllib.request.Request(url, data=xml_body.encode("utf-8"),
                                 headers={"Content-Type": "text/xml;charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=float(timeout or cfg.get("tally_timeout_seconds", 600))) as r:
            raw = r.read()
    except urllib.error.URLError as e:
        raise TallyError("Cannot reach Tally at %s (%s). Is Tally open with the company loaded and "
                         "'Enable ODBC / Connectivity' set to Yes on port %s?" % (url, e.reason, cfg["tally_port"]))
    except (socket.timeout, TimeoutError):
        raise TallyTimeout("Tally at %s did not answer in time." % url)
    return decode_bytes(raw)


def txt(el, path, default=""):
    c = el.find(path)
    if c is None or c.text is None:
        return default
    return c.text.strip()


def ename(el):
    n = (el.get("NAME") or "").strip()
    if n:
        return n
    n = txt(el, "NAME")
    if n:
        return n
    return txt(el, "NAME.LIST/NAME")


def yes(s):
    return (s or "").strip().lower() == "yes"


_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def amount(s):
    """Parse a Tally amount string. Negative = Debit in Tally XML.
    Handles forex strings like '-$ 100.00 @ Rs 80/$ = -Rs 8000.00'."""
    if not s:
        return 0.0
    s = s.strip()
    if "=" in s:
        s = s.split("=")[-1]
    m = _NUM.search(s)
    if not m:
        return 0.0
    v = float(m.group(0).replace(",", ""))
    return -v if "-" in s[: m.start()] else v


def r2(x):
    return round(x + 0.0, 2)


def parse_tally_date(s):
    s = (s or "").strip()
    if re.fullmatch(r"\d{8}", s):
        return "%s-%s-%s" % (s[:4], s[4:6], s[6:])
    for fmt in ("%d-%b-%Y", "%d-%b-%y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return ""


def collection_request(cid, typ, fetch, company=None, sv=None, filters=None, childof=None, compute=None):
    svs = "".join("<%s%s>%s</%s>" % (k, ' TYPE="Date"' if k.endswith("DATE") else "", xesc(v), k)
                  for k, v in (sv or {}).items())
    comp = "<SVCURRENTCOMPANY>%s</SVCURRENTCOMPANY>" % xesc(company) if company else ""
    return ("<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>"
            "<ID>%s</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>%s%s"
            "</STATICVARIABLES><TDL><TDLMESSAGE><COLLECTION NAME=\"%s\" ISMODIFY=\"No\"><TYPE>%s</TYPE>"
            "%s<FETCH>%s</FETCH></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>"
            % (cid, comp, svs, cid, typ,
               (("<CHILDOF>%s</CHILDOF><BELONGSTO>Yes</BELONGSTO>" % xesc(childof)) if childof else "") +
               "".join("<COMPUTE>%s</COMPUTE>" % c for c in (compute or [])), fetch))


def daybook_request(company, d1, d2):
    """Method 1: Tally's built-in Day Book report."""
    comp = "<SVCURRENTCOMPANY>%s</SVCURRENTCOMPANY>" % xesc(company) if company else ""
    return ("<ENVELOPE><HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER><BODY><EXPORTDATA><REQUESTDESC>"
            "<REPORTNAME>Day Book</REPORTNAME><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>%s"
            "<SVFROMDATE TYPE=\"Date\">%s</SVFROMDATE><SVTODATE TYPE=\"Date\">%s</SVTODATE>"
            "<EXPLODEFLAG>Yes</EXPLODEFLAG></STATICVARIABLES></REQUESTDESC></EXPORTDATA>"
            "</BODY></ENVELOPE>" % (comp, tdate(d1), tdate(d2)))


VCH_FETCH_FULL = ",".join([
    "AllLedgerEntries.LedgerName", "AllLedgerEntries.Amount", "AllLedgerEntries.IsDeemedPositive",
    "AllLedgerEntries.BillAllocations.Name", "AllLedgerEntries.BillAllocations.BillType",
    "AllLedgerEntries.BillAllocations.Amount",
    "AllLedgerEntries.CategoryAllocations.Category",
    "AllLedgerEntries.CategoryAllocations.CostCentreAllocations.Name",
    "AllLedgerEntries.CategoryAllocations.CostCentreAllocations.Amount",
    "AllInventoryEntries.AccountingAllocations.LedgerName", "AllInventoryEntries.AccountingAllocations.Amount",
    "AllInventoryEntries.AccountingAllocations.CategoryAllocations.Category",
    "AllInventoryEntries.AccountingAllocations.CategoryAllocations.CostCentreAllocations.Name",
    "AllInventoryEntries.AccountingAllocations.CategoryAllocations.CostCentreAllocations.Amount"])
VCH_FETCH_BASIC = "AllLedgerEntries.LedgerName,AllLedgerEntries.Amount,AllInventoryEntries.AccountingAllocations.LedgerName,AllInventoryEntries.AccountingAllocations.Amount"
VCH_HEAD = "Date,GUID,MasterID,VoucherTypeName,VoucherNumber,PartyLedgerName,Narration,Reference,IsCancelled,IsOptional,IsPostDated"


def voucher_collection_request(company, d1, d2, variant="full", filtered=True):
    """Voucher collection filtered to the period, with ledger entries, bills and cost centres fetched
    explicitly (NATIVEMETHOD * alone exports only the voucher header, not its entries)."""
    comp = "<SVCURRENTCOMPANY>%s</SVCURRENTCOMPANY>" % xesc(company) if company else ""
    fetch = VCH_HEAD + "," + (VCH_FETCH_FULL if variant == "full" else VCH_FETCH_BASIC)
    native = "<NATIVEMETHOD>*</NATIVEMETHOD>" if variant == "full" else ""
    return ("<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>"
            "<ID>TIVouchers</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>%s"
            "<SVFROMDATE TYPE=\"Date\">%s</SVFROMDATE><SVTODATE TYPE=\"Date\">%s</SVTODATE></STATICVARIABLES>"
            "<TDL><TDLMESSAGE><COLLECTION NAME=\"TIVouchers\" ISMODIFY=\"No\"><TYPE>Voucher</TYPE>"
            "%s<FETCH>%s</FETCH>%s</COLLECTION>%s"
            "</TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>"
            % (comp, tdate(d1), tdate(d2), native, fetch,
               "<FILTERS>TIInPeriod</FILTERS>" if filtered else "",
               ("<SYSTEM TYPE=\"Formulae\" NAME=\"TIInPeriod\">$Date &gt;= $$Date:\"%s\" AND $Date &lt;= $$Date:\"%s\"</SYSTEM>"
                % (tdate(d1), tdate(d2))) if filtered else ""))


def save_debug(name, text):
    try:
        with open(os.path.join(CACHE, "debug_" + name + ".xml"), "w", encoding="utf-8") as f:
            f.write(text[:3000000])
    except Exception:  # noqa
        pass


def read_vouchers_month(cfg, company, a, b, method_state):
    """Reads vouchers dated a..b. Returns (vouchers, error). error is None when Tally answered properly
    (an empty list then means the period really has no vouchers) and a text reason when it did not.
    The voucher collection (date-filtered) is tried first; Tally's Day Book report is the fallback.
    A Day Book reply containing vouchers outside the requested dates is treated as unreliable."""
    order = ["collection", "collection_basic", "daybook"]
    known = method_state.get("ok")
    if known in order:
        order.remove(known)
        order.insert(0, known)
    order = [m for m in order if not method_state.get("bad_" + m)]
    last_err = None
    for m in order:
        req = daybook_request(company, a, b) if m == "daybook" else \
            voucher_collection_request(company, a, b, "full" if m == "collection" else "basic")
        t0 = time.time()
        try:
            text = tally_post(cfg, req)
        except TallyError as e:   # includes TallyTimeout
            last_err = e
            set_progress("  %s to %s: %s method %s" % (a, b, m, "timed out" if isinstance(e, TallyTimeout) else "failed: " + str(e)[:150]))
            if known == m:
                break   # the method works for other periods: split this period into smaller pieces instead
            continue
        if not method_state.get("debugged_" + m):
            save_debug("%s_%s" % (m, a.strftime("%Y%m")), text)
            method_state["debugged_" + m] = True
        try:
            root = parse_xml(text)
        except TallyError as e:
            last_err = e
            save_debug("failed_%s_%s" % (m, a.strftime("%Y%m%d")), text)
            set_progress("  %s to %s: %s method reply unreadable: %s" % (a, b, m, str(e)[:150]))
            if known == m:
                break
            method_state["bad_" + m] = True
            continue
        parsed = [parse_voucher(v) for v in root.iter("VOUCHER")]
        out = [pv for pv in parsed if pv["d"] and a.isoformat() <= pv["d"] <= b.isoformat()]
        outside = len(parsed) - len(out)
        if parsed and not out and m != "daybook":
            save_debug("dropped_%s_%s" % (m, a.strftime("%Y%m%d")), text)
            set_progress("  %s to %s: Tally sent %d vouchers but none dated in the period (dates seen: %s)" % (
                a, b, len(parsed), ", ".join(sorted({p["d"] or "blank" for p in parsed})[:5])))
        live = [pv for pv in out if not pv.get("x")]
        empty = sum(1 for pv in live if not pv["e"])
        if live and empty > len(live) / 2:
            method_state["bad_" + m] = True
            set_progress("  %s method returned vouchers without ledger entries - trying the next method." % m)
            continue
        if m == "daybook" and outside:
            method_state["bad_daybook"] = True
            set_progress("  Day Book report ignored the requested dates (%d vouchers outside the period) - not used." % outside)
            continue
        if out:
            if method_state.get("ok") != m:
                set_progress("  Using the %s method to read vouchers." % {"daybook": "Day Book report", "collection": "voucher collection", "collection_basic": "voucher collection (basic)"}[m])
            method_state["ok"] = m
            set_progress("  %s to %s: %d vouchers in %.1fs" % (a, b, len(out), time.time() - t0))
            return out, None
        if known == m:
            if (b - a).days > 20:
                save_debug("empty_%s_%s" % (m, a.strftime("%Y%m")), text)
            return [], None   # this method works for other periods: an empty reply is genuinely empty
    if last_err and not method_state.get("ok") and not [m for m in order if not method_state.get("bad_" + m)]:
        raise last_err
    if last_err:
        return [], str(last_err)[:200]
    return [], None


def read_unfiltered(cfg, company, a, b, method_state):
    """Fallback for a month the date-filtered request returns empty: ask Tally for the vouchers WITHOUT the
    TDL date formula (only the period variables) and filter by date here. If Tally ignores the period and
    returns more, everything it returned is kept in a pool and reused for later months - no further requests."""
    pool = method_state.get("pool")
    if pool is not None and method_state.get("pool_all"):
        return [v for v in pool.values() if a.isoformat() <= v["d"] <= b.isoformat()], None
    variant = "basic" if method_state.get("ok") == "collection_basic" else "full"
    set_progress("  %s: re-asking Tally without the date formula ..." % a.strftime("%b-%Y"))
    t0 = time.time()
    try:
        text = tally_post(cfg, voucher_collection_request(company, a, b, variant, filtered=False))
    except TallyError as e:
        return [], str(e)[:200]
    save_debug("unfiltered_%s" % a.strftime("%Y%m"), text)
    try:
        root = parse_xml(text)
    except TallyError as e:
        return [], str(e)[:200]
    parsed = [parse_voucher(v) for v in root.iter("VOUCHER")]
    nodate = sum(1 for v in parsed if not v["d"])
    out = [v for v in parsed if v["d"] and a.isoformat() <= v["d"] <= b.isoformat()]
    dates = sorted(v["d"] for v in parsed if v["d"])
    set_progress("  unfiltered reply: %d vouchers%s%s, %d in %s (%.1fs)" % (
        len(parsed), (" dated %s to %s" % (dates[0], dates[-1])) if dates else "",
        (", %d without a date" % nodate) if nodate else "", len(out), a.strftime("%b-%Y"), time.time() - t0))
    if len(parsed) > len(out) + nodate:   # Tally ignored the period - keep the lot for the other months
        pool = method_state.setdefault("pool", {})
        for v in parsed:
            if v["d"]:
                pool[v["g"] or (v["d"], v["t"], v["n"])] = v
        method_state["pool_all"] = True
    return out, None


def week_chunks(a, b, days=7):
    cur = a
    while cur <= b:
        end = min(b, cur + dt.timedelta(days=days - 1))
        yield cur, end
        cur = end + dt.timedelta(days=1)


def read_month_robust(cfg, company, a, b, method_state):
    """Reads one month. If Tally fails or times out on the whole month - or returns nothing for it -
    the month is re-read week by week, and a failing week day by day, so one heavy month cannot
    silently go missing. Returns (vouchers, status) where status = {month, vouchers, status, note}."""
    out, err = read_vouchers_month(cfg, company, a, b, method_state)
    st = {"month": a.strftime("%Y-%m"), "from": a.isoformat(), "to": b.isoformat()}
    if out:
        st.update(vouchers=len(out), status="ok", note="")
        return out, st
    if not err:
        out, uerr = read_unfiltered(cfg, company, a, b, method_state)
        if out:
            st.update(vouchers=len(out), status="ok", note="read without Tally's date formula")
            return out, st
        if not method_state.get("ok"):
            st.update(vouchers=0, status="empty", note="Tally returned no vouchers" + (" (%s)" % uerr if uerr else ""))
            return [], st
    else:
        save_debug("failed_month_%s" % a.strftime("%Y%m"), err)
    set_progress("  %s: %s - re-reading week by week ..." % (a.strftime("%b-%Y"), "Tally did not answer for the whole month (%s)" % err if err else "no vouchers returned"))
    got, fails = [], []
    for wa, wb in week_chunks(a, b, 7):
        w, werr = read_vouchers_month(cfg, company, wa, wb, method_state)
        if werr:
            for da, db in week_chunks(wa, wb, 1):
                d, derr = read_vouchers_month(cfg, company, da, db, method_state)
                if derr:
                    fails.append("%s (%s)" % (da, derr[:80]))
                got.extend(d)
        else:
            got.extend(w)
    if fails:
        st.update(vouchers=len(got), status="partial" if got else "failed",
                  note="Tally could not return: " + "; ".join(fails[:6]) + (" ..." if len(fails) > 6 else ""))
    elif got:
        st.update(vouchers=len(got), status="ok", note="read week by week")
    else:
        st.update(vouchers=0, status="empty", note="Tally returned no vouchers for this month (checked week by week)")
    set_progress("  %s: %d vouchers (%s)" % (a.strftime("%b-%Y"), len(got), st["status"]))
    return got, st


# ----------------------------------------------------------------------------- MSME details of suppliers
MSME_TAGS = os.path.join(BASE, "cache", "msme_tags.json")


def msme_from_xml(root):
    out = {}
    for l in root.iter("LEDGER"):
        n = ename(l)
        if not n:
            continue
        info = {}
        for el in l.iter():
            tag, val = el.tag.upper(), (el.text or "").strip()
            if not val:
                continue
            if "ENTERPRISETYPE" in tag or tag in ("MSMETYPE", "TYPEOFENTERPRISE"):
                info["type"] = val
            elif "UDYAM" in tag and "DATE" not in tag:
                info["udyam"] = val
            elif "MSME" in tag and "ACTIVITY" in tag:
                info["activity"] = val
        t = (info.get("type") or "").strip()
        if t and t.lower() not in ("not applicable", "none", "no", "unknown"):
            info["type"] = t.title() if t.lower() in ("micro", "small", "medium") else t
            out[n] = info
    return out


def read_msme(cfg, company, creditor_names=None):
    """Reads MSME / Udyam registration from supplier ledgers. Tally keeps it in a sub-list whose name
    differs between releases, so several requests are tried; the first reply that carries any MSME
    field is used. Returns (dict ledger -> {type, udyam, activity}, note)."""
    tries = [("fetch", "Name,LedMSMERegistrationDetails"), ("fetch", "Name,MSMERegistrationDetails"),
             ("native", "Name")]
    for i, (kind, fetch) in enumerate(tries):
        req = collection_request("TIMsme%d" % i, "Ledger", fetch, company, childof="Sundry Creditors")
        if kind == "native":
            req = req.replace("<FETCH>", "<NATIVEMETHOD>*</NATIVEMETHOD><FETCH>", 1)
        try:
            text = tally_post(cfg, req, timeout=float(cfg.get("balance_timeout_seconds", 120)) * 2)
        except TallyError as e:
            set_progress("  MSME request %d failed: %s" % (i + 1, str(e)[:120]))
            continue
        if i == 0:
            save_debug("msme_1", text)
        if not re.search(r"MSME|UDYAM", text, re.I):
            continue
        save_debug("msme_found", text)
        try:
            return msme_from_xml(parse_xml(text)), "read from Tally ledger masters"
        except TallyError as e:
            set_progress("  MSME reply unreadable: %s" % str(e)[:120])
    # last resort: export each supplier ledger in full (slower, but carries every master field)
    names = list(creditor_names or [])[:800]
    if names:
        set_progress("  MSME fields not in the collection reply - reading %d supplier masters one by one ..." % len(names))
        out, seen_field = {}, False
        for k, n in enumerate(names):
            req = ("<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Object</TYPE>"
                   "<SUBTYPE>Ledger</SUBTYPE><ID TYPE=\"Name\">%s</ID></HEADER><BODY><DESC><STATICVARIABLES>"
                   "<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT><SVCURRENTCOMPANY>%s</SVCURRENTCOMPANY></STATICVARIABLES>"
                   "<FETCHLIST><FETCH>*</FETCH></FETCHLIST></DESC></BODY></ENVELOPE>" % (xesc(n), xesc(company)))
            try:
                text = tally_post(cfg, req, timeout=30)
            except TallyError:
                continue
            if k == 0:
                save_debug("msme_object", text)
            if re.search(r"MSME|UDYAM", text, re.I):
                seen_field = True
                try:
                    out.update(msme_from_xml(parse_xml(text)))
                except TallyError:
                    pass
            if k % 50 == 0:
                set_progress("  supplier masters read: %d / %d" % (k, len(names)))
        if seen_field:
            return out, "read from each supplier master"
    return {}, "this Tally release did not export MSME registration fields - mark MSME suppliers in the MSME report"


def load_msme_tags():
    try:
        with open(MSME_TAGS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


# ----------------------------------------------------------------------------- Tally extraction
def tally_companies(cfg):
    root = parse_xml(tally_post(cfg, collection_request("TICompanies", "Company", "Name,StartingFrom,BooksFrom")))
    out = []
    for c in root.iter("COMPANY"):
        n = ename(c)
        if n:
            out.append({"name": n, "startingFrom": parse_tally_date(txt(c, "STARTINGFROM")),
                        "booksFrom": parse_tally_date(txt(c, "BOOKSFROM"))})
    return out


def parse_groups(root):
    out = []
    for g in root.iter("GROUP"):
        n = ename(g)
        if not n:
            continue
        out.append({"name": n, "parent": txt(g, "PARENT"),
                    "isRevenue": yes(txt(g, "ISREVENUE")) if g.find("ISREVENUE") is not None else None,
                    "affectsGP": yes(txt(g, "AFFECTSGROSSPROFIT")) if g.find("AFFECTSGROSSPROFIT") is not None else None,
                    "isDebit": yes(txt(g, "ISDEEMEDPOSITIVE")) if g.find("ISDEEMEDPOSITIVE") is not None else None})
    return out


def parse_ledgers(root):
    out = []
    for l in root.iter("LEDGER"):
        n = ename(l)
        if not n:
            continue
        out.append({"name": n, "parent": txt(l, "PARENT"),
                    # stored Dr-positive (Tally XML is Dr-negative); None = not read from Tally
                    "closing": r2(-amount(txt(l, "CLOSINGBALANCE"))) if l.find("CLOSINGBALANCE") is not None else None,
                    "masterOpening": r2(-amount(txt(l, "OPENINGBALANCE"))),
                    "billwise": yes(txt(l, "ISBILLWISEON")),
                    "gstin": txt(l, "PARTYGSTIN"), "creditPeriod": txt(l, "BILLCREDITPERIOD")})
    return out


def _entries(v, paths):
    out = []
    for p in paths:
        for le in v.findall(p):
            name = txt(le, "LEDGERNAME")
            if not name:
                continue
            e = {"l": name, "a": r2(-amount(txt(le, "AMOUNT")))}
            bills = []
            for b in le.findall("BILLALLOCATIONS.LIST"):
                bn, bt = txt(b, "NAME"), txt(b, "BILLTYPE")
                if bn or bt:
                    bills.append({"n": bn, "t": bt, "a": r2(-amount(txt(b, "AMOUNT")))})
            cc = []
            for cat in le.findall("CATEGORYALLOCATIONS.LIST"):
                cn = txt(cat, "CATEGORY")
                for c in cat.findall("COSTCENTREALLOCATIONS.LIST"):
                    if txt(c, "NAME"):
                        cc.append({"k": cn, "n": txt(c, "NAME"), "a": r2(-amount(txt(c, "AMOUNT")))})
            for c in le.findall("COSTCENTREALLOCATIONS.LIST"):
                if txt(c, "NAME"):
                    cc.append({"k": "", "n": txt(c, "NAME"), "a": r2(-amount(txt(c, "AMOUNT")))})
            if bills:
                e["b"] = bills
            if cc:
                e["c"] = cc
            out.append(e)
    return out


def parse_voucher(v):
    main = _entries(v, ["ALLLEDGERENTRIES.LIST"])
    if not main:
        main = _entries(v, ["LEDGERENTRIES.LIST"])
    alloc = _entries(v, ["ALLINVENTORYENTRIES.LIST/ACCOUNTINGALLOCATIONS.LIST"]) or \
        _entries(v, ["INVENTORYENTRIES.LIST/ACCOUNTINGALLOCATIONS.LIST"])
    s1 = sum(e["a"] for e in main)
    if alloc and (not main or abs(s1 + sum(e["a"] for e in alloc)) < abs(s1) - 0.005):
        main = main + alloc
    vtype = txt(v, "VOUCHERTYPENAME") or (v.get("VCHTYPE") or "")
    out = {
        "g": txt(v, "GUID") or (v.get("REMOTEID") or ""),
        "m": txt(v, "MASTERID"),
        "d": parse_tally_date(txt(v, "DATE")),
        "t": vtype.strip(),
        "n": txt(v, "VOUCHERNUMBER"),
        "p": txt(v, "PARTYLEDGERNAME"),
        "r": txt(v, "NARRATION"),
        "ref": txt(v, "REFERENCE"),
        "e": main,
    }
    if yes(txt(v, "ISCANCELLED")):
        out["x"] = "cancelled"
    elif yes(txt(v, "ISOPTIONAL")):
        out["x"] = "optional"
    elif yes(txt(v, "ISPOSTDATED")):
        out["x"] = "postdated"
    return out


def month_chunks(d1, d2):
    cur = d1
    while cur <= d2:
        nxt = (cur.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        end = min(d2, nxt - dt.timedelta(days=1))
        yield cur, end
        cur = end + dt.timedelta(days=1)


RESERVED_PRIMARY = ["Capital Account", "Loans (Liability)", "Current Liabilities", "Fixed Assets", "Investments",
                    "Current Assets", "Branch / Divisions", "Misc. Expenses (ASSET)", "Suspense A/c", "Sales Accounts",
                    "Purchase Accounts", "Direct Incomes", "Direct Expenses", "Indirect Incomes", "Indirect Expenses"]


def read_closing_balances(cfg, company, groups, sv_to, ledgers):
    """Read closing balances one primary group at a time (short requests, visible progress).
    Stops at the first timeout so Tally is not flooded while it is still busy."""
    prim = [g["name"] for g in groups if (g.get("parent") or "").replace("\x04", "").strip() in ("", "Primary")]
    prim = prim or RESERVED_PRIMARY
    by_name = {l["name"]: l for l in ledgers}
    tmo = float(cfg.get("balance_timeout_seconds", 120))
    done, failed = 0, []
    for i, p in enumerate(prim):
        t0 = time.time()
        set_progress("Closing balances: %s (%d/%d) ..." % (p, i + 1, len(prim)), 8 + int(4 * i / len(prim)))
        try:
            r = parse_xml(tally_post(cfg, collection_request("TIBal%d" % i, "Ledger", "Name,ClosingBalance", company,
                                                             sv_to, childof=p), timeout=tmo))
        except TallyTimeout:
            failed = prim[i:]
            set_progress("  %s took longer than %ds - remaining balances will be calculated from opening "
                         "balances + Day Book instead." % (p, tmo))
            break
        except TallyError as e:
            set_progress("  skipped %s: %s" % (p, e))
            failed.append(p)
            continue
        n = 0
        for l in r.iter("LEDGER"):
            x = by_name.get(ename(l))
            if x is not None and l.find("CLOSINGBALANCE") is not None:
                x["closing"] = r2(-amount(txt(l, "CLOSINGBALANCE")))
                n += 1
        done += n
        set_progress("  %d ledgers in %.1fs" % (n, time.time() - t0))
    return done, failed


def load_from_tally(cfg, company, d1, d2, skip_balances=False):
    set_progress("Connecting to Tally at %s:%s ..." % (cfg["tally_host"], cfg["tally_port"]), 2)
    comps = {c["name"]: c for c in tally_companies(cfg)}
    if company not in comps:
        raise TallyError("Company '%s' is not open in Tally. Open companies: %s" % (company, ", ".join(comps) or "none"))
    cinfo = comps[company]
    sv_to = {"SVFROMDATE": tdate(d1), "SVTODATE": tdate(d2)}

    set_progress("Reading account groups ...", 5)
    groups = parse_groups(parse_xml(tally_post(cfg, collection_request(
        "TIGroups", "Group", "Name,Parent,IsRevenue,AffectsGrossProfit,IsDeemedPositive", company))))

    # ---- ledgers + opening balances -------------------------------------------------------------
    # Opening balances are the anchor: closing = opening + vouchers, so every figure ties to the Day Book.
    # Tally tells us which date it really used (##SVFromDate) - some releases ignore the requested period.
    set_progress("Reading ledgers and opening balances ...", 7)
    t0 = time.time()
    fields = "Name,Parent,OpeningBalance,IsBillWiseOn,PartyGSTIN,BillCreditPeriod,TIFromDt,TIToDt"
    comp_f = ["TIFromDt : ##SVFromDate", "TIToDt : ##SVToDate"]
    try:
        try:
            lroot = parse_xml(tally_post(cfg, collection_request("TILedgers", "Ledger", fields, company, sv_to,
                                                                 compute=comp_f),
                                         timeout=float(cfg.get("balance_timeout_seconds", 120)) * 3))
        except TallyTimeout:
            raise
        except TallyError as e:   # older Tally without COMPUTE support
            set_progress("  retrying without date check (%s)" % str(e)[:120])
            lroot = parse_xml(tally_post(cfg, collection_request(
                "TILedgers1", "Ledger", fields.replace(",TIFromDt,TIToDt", ""), company, sv_to),
                timeout=float(cfg.get("balance_timeout_seconds", 120)) * 3))
    except TallyTimeout:
        set_progress("  Tally was slow with the period; reading opening balances for its current period instead.")
        lroot = parse_xml(tally_post(cfg, collection_request("TILedgers2", "Ledger", fields, company,
                                                             compute=comp_f)))
    ledgers = parse_ledgers(lroot)
    for l in ledgers:
        l["closing"] = None
    used_from = ""
    for l in lroot.iter("LEDGER"):
        used_from = parse_tally_date(txt(l, "TIFROMDT"))
        if used_from:
            break
    set_progress("  %d ledgers in %.1fs; Tally gave opening balances as at %s"
                 % (len(ledgers), time.time() - t0, used_from or "(date not reported - assumed %s)" % d1))
    op_date = dt.date.fromisoformat(used_from) if used_from else d1
    books = cinfo.get("booksFrom") or cinfo.get("startingFrom") or ""
    opening_from_master = True
    bal_status = "opening"
    if not skip_balances:
        got, failed = read_closing_balances(cfg, company, groups, sv_to, ledgers)
        bal_status = "opening+check" if got else "opening"

    set_progress("Reading voucher types and cost centres ...", 11)
    vtypes = [{"name": ename(x), "parent": txt(x, "PARENT")} for x in parse_xml(tally_post(cfg, collection_request(
        "TIVchTypes", "VoucherType", "Name,Parent", company))).iter("VOUCHERTYPE") if ename(x)]
    try:
        ccs = [{"name": ename(x), "parent": txt(x, "PARENT"), "category": txt(x, "CATEGORY")}
               for x in parse_xml(tally_post(cfg, collection_request(
                   "TICostCentres", "CostCentre", "Name,Parent,Category", company))).iter("COSTCENTRE") if ename(x)]
    except TallyError as e:
        ccs = []
        set_progress("Cost centre masters skipped: %s" % e)

    stock = {"opening": 0.0, "closing": 0.0, "source": "items"}
    try:
        set_progress("Reading stock values ...", 13)
        r = parse_xml(tally_post(cfg, collection_request("TIStock", "StockItem", "Name,OpeningValue,ClosingValue",
                                                         company, sv_to)))
        cl = sum(amount(txt(s, "CLOSINGVALUE")) for s in r.iter("STOCKITEM"))
        mo = sum(amount(txt(s, "OPENINGVALUE")) for s in r.iter("STOCKITEM"))
        if books and d1.isoformat() > books:
            r0 = parse_xml(tally_post(cfg, collection_request(
                "TIStock0", "StockItem", "Name,ClosingValue", company,
                {"SVFROMDATE": tdate(d1), "SVTODATE": tdate(d1 - dt.timedelta(days=1))})))
            op = sum(amount(txt(s, "CLOSINGVALUE")) for s in r0.iter("STOCKITEM"))
        else:
            op = mo
        stock = {"opening": r2(abs(op)), "closing": r2(abs(cl)), "source": "items"}
    except TallyError as e:
        set_progress("Stock values skipped: %s" % e)

    msme_map, msme_note = {}, ""
    try:
        set_progress("Reading MSME registration of suppliers ...", 14)
        cred_groups = {"Sundry Creditors"}
        for _ in range(10):
            cred_groups |= {g["name"] for g in groups if g.get("parent") in cred_groups}
        msme_map, msme_note = read_msme(cfg, company, [l["name"] for l in ledgers if l["parent"] in cred_groups])
        set_progress("  MSME: %d suppliers registered (%s)" % (len(msme_map), msme_note))
    except Exception as e:  # noqa - never fail a load because of MSME
        msme_note = "MSME read skipped: %s" % e
        set_progress("  " + msme_note)

    vouchers, seen, method_state, month_status = [], set(), {}, []
    r1 = min(d1, op_date)
    r2_ = max(d2, op_date - dt.timedelta(days=1))
    if (r1, r2_) != (d1, d2):
        set_progress("Opening balances are as at %s, so vouchers from %s to %s are read to roll them to %s."
                     % (op_date, r1, r2_, d1))
    chunks = list(month_chunks(r1, r2_))
    for i, (a, b) in enumerate(chunks):
        set_progress("Reading vouchers %s to %s (%d/%d) ..." % (a, b, i + 1, len(chunks)), 15 + int(80 * i / len(chunks)))
        got, st = read_month_robust(cfg, company, a, b, method_state)
        month_status.append(st)
        for pv in got:
            key = pv["g"] or (pv["d"], pv["t"], pv["n"], json.dumps(pv["e"]))
            if key in seen:
                continue
            seen.add(key)
            vouchers.append(pv)
    # roll opening balances from op_date to d1, keep only vouchers inside d1..d2
    if op_date != d1:
        lo, hi, sign = (op_date, d1, 1) if op_date < d1 else (d1, op_date, -1)
        mv = {}
        for v in vouchers:
            if lo.isoformat() <= v["d"] < hi.isoformat() and not v.get("x"):
                for e in v["e"]:
                    mv[e["l"]] = mv.get(e["l"], 0.0) + e["a"]
        for l in ledgers:
            l["masterOpening"] = r2(l["masterOpening"] + sign * mv.get(l["name"], 0.0))
        set_progress("  Opening balances rolled from %s to %s using %d ledgers' movements." % (op_date, d1, len(mv)))
    vouchers = [v for v in vouchers if d1.isoformat() <= v["d"] <= d2.isoformat()]
    for l in ledgers:
        l["open"] = l["masterOpening"]
    month_status = [m for m in month_status if m["to"] >= d1.isoformat() and m["from"] <= d2.isoformat()]
    bad = [m for m in month_status if m["status"] in ("failed", "partial")]
    set_progress("Read %d vouchers.%s" % (len(vouchers), (" WARNING - incomplete months: " + ", ".join(m["month"] for m in bad)) if bad else ""), 96)
    if not vouchers:
        raise TallyError("Tally returned no vouchers for %s to %s with either method. Check the period has entries in "
                         "Tally's Day Book, then send the files cache\\debug_*.xml for diagnosis." % (d1, d2))
    return {
        "company": company, "from": d1.isoformat(), "to": d2.isoformat(), "source": "tally",
        "booksFrom": cinfo.get("booksFrom", ""), "balances": bal_status, "openingFromMaster": opening_from_master, "openingAsAt": op_date.isoformat(),
        "loadedAt": dt.datetime.now().isoformat(timespec="seconds"),
        "groups": groups, "ledgers": ledgers, "vtypes": vtypes, "costCentres": ccs, "stock": stock,
        "vouchers": vouchers, "monthStatus": month_status, "voucherMethod": method_state.get("ok", ""),
        "msme": msme_map, "msmeNote": msme_note,
    }


def refetch_period(cfg, key, a, b):
    """Re-reads vouchers for a..b only and merges them into an existing cached dataset."""
    p = os.path.join(CACHE, key + ".json.gz")
    if not os.path.exists(p):
        raise TallyError("Dataset not found - load the period again.")
    with gzip.open(p, "rb") as f:
        data = json.loads(f.read().decode("utf-8"))
    a = max(a, dt.date.fromisoformat(data["from"]))
    b = min(b, dt.date.fromisoformat(data["to"]))
    if b < a:
        raise TallyError("That period is outside the loaded data.")
    comps = {c["name"] for c in tally_companies(cfg)}
    if data["company"] not in comps:
        raise TallyError("Company '%s' is not open in Tally." % data["company"])
    ms, new, sts = {"ok": data.get("voucherMethod") or "collection"}, [], []
    chunks = list(month_chunks(a, b))
    for i, (ma, mb) in enumerate(chunks):
        set_progress("Re-reading vouchers %s to %s (%d/%d) ..." % (ma, mb, i + 1, len(chunks)), 10 + int(85 * i / len(chunks)))
        got, st = read_month_robust(cfg, data["company"], ma, mb, ms)
        new.extend(got)
        sts.append(st)
    if not any(s["status"] in ("ok", "partial", "empty") for s in sts):
        raise TallyError("Tally did not return the period: " + "; ".join(s["note"] for s in sts)[:400])
    keep = [v for v in data["vouchers"] if not (a.isoformat() <= v["d"] <= b.isoformat())]
    seen = {v.get("g") for v in keep if v.get("g")}
    keep.extend(v for v in new if not v.get("g") or v["g"] not in seen)
    keep.sort(key=lambda v: (v["d"], v.get("t", ""), v.get("n", "")))
    data["vouchers"] = keep
    old = {m["month"]: m for m in data.get("monthStatus", [])}
    for st in sts:
        old[st["month"]] = st
    data["monthStatus"] = sorted(old.values(), key=lambda m: m["month"])
    data["loadedAt"] = dt.datetime.now().isoformat(timespec="seconds")
    set_progress("Re-read %d vouchers for %s to %s." % (len(new), a, b), 97)
    return data


# ----------------------------------------------------------------------------- demo data
def demo_dataset():
    R = random.Random(7)
    d1, d2 = dt.date(2025, 4, 1), dt.date(2026, 3, 31)
    groups = [
        ("Bank Accounts", "Current Assets"), ("Cash-in-Hand", "Current Assets"), ("Deposits (Asset)", "Current Assets"),
        ("Loans & Advances (Asset)", "Current Assets"), ("Stock-in-Hand", "Current Assets"),
        ("Sundry Debtors", "Current Assets"), ("Duties & Taxes", "Current Liabilities"),
        ("Provisions", "Current Liabilities"), ("Sundry Creditors", "Current Liabilities"),
        ("Bank OD A/c", "Loans (Liability)"), ("Secured Loans", "Loans (Liability)"),
        ("Unsecured Loans", "Loans (Liability)"), ("Reserves & Surplus", "Capital Account"),
        ("Debtors - North", "Sundry Debtors"), ("Debtors - West", "Sundry Debtors"),
    ]
    G = [{"name": n, "parent": p} for n, p in groups]
    L = {}

    def led(n, p, op=0.0):
        L[n] = {"name": n, "parent": p, "op": op, "mov": 0.0}

    led("Profit & Loss A/c", "Primary", -850000)
    led("Partners Capital - D. Jain", "Capital Account", 0)
    led("HDFC Bank Term Loan", "Secured Loans", -1200000)
    led("Plant & Machinery", "Fixed Assets", 1850000)
    led("Furniture & Fixtures", "Fixed Assets", 320000)
    led("Computers", "Fixed Assets", 210000)
    led("Accumulated Depreciation", "Fixed Assets", -420000)
    led("Fixed Deposit - SBI", "Investments", 500000)
    led("Security Deposit - Office", "Deposits (Asset)", 150000)
    led("Staff Advance", "Loans & Advances (Asset)", 25000)
    led("HDFC Bank Current A/c", "Bank Accounts", 640000)
    led("ICICI Bank A/c", "Bank Accounts", 210000)
    led("Cash", "Cash-in-Hand", 45000)
    led("Output IGST", "Duties & Taxes", -86000)
    led("Input IGST", "Duties & Taxes", 52000)
    led("TDS Payable", "Duties & Taxes", -18000)
    led("Audit Fees Payable", "Provisions", -60000)
    led("Suspense A/c", "Suspense A/c", 0)
    for n in ["Sales - Domestic", "Sales - Export"]:
        led(n, "Sales Accounts")
    led("Purchase - Raw Material", "Purchase Accounts")
    led("Freight Inward", "Direct Expenses")
    led("Job Work Charges", "Direct Expenses")
    led("Interest Received", "Indirect Incomes")
    led("Discount Received", "Indirect Incomes")
    for n in ["Salary", "Rent", "Electricity", "Office Expenses", "Travelling", "Repairs & Maintenance",
              "Depreciation", "Audit Fees", "Bank Charges", "Interest on Loan", "Discount Allowed"]:
        led(n, "Indirect Expenses")
    debtors = {"Sharma Retail Pvt Ltd": "Debtors - North", "Gupta Traders": "Debtors - North",
               "Mehra Enterprises": "Debtors - North", "Patel Distributors": "Debtors - West",
               "Joshi & Sons": "Debtors - West", "Kapoor Stores": "Sundry Debtors",
               "Singh Hardware": "Sundry Debtors", "Verma Industries": "Sundry Debtors"}
    creditors = ["Kumar Packaging", "Bharat Steel Ltd", "Agarwal Chemicals", "National Logistics",
                 "Shree Polymers", "Om Electricals"]
    dop = {"Sharma Retail Pvt Ltd": 0, "Gupta Traders": 185000, "Mehra Enterprises": 96000,
           "Patel Distributors": 240000, "Joshi & Sons": 72000, "Kapoor Stores": 38000,
           "Singh Hardware": 0, "Verma Industries": 410000}
    for n, p in debtors.items():
        led(n, p, dop[n])
    cop = {"Kumar Packaging": -45000, "Bharat Steel Ltd": -380000, "Agarwal Chemicals": -125000,
           "National Logistics": -32000, "Shree Polymers": -210000, "Om Electricals": 0}
    for n in creditors:
        led(n, "Sundry Creditors", cop[n])
    stock_open, stock_close = 450000.0, 615000.0
    # balance the opening trial balance through capital (stock is part of opening for integrated inventory)
    L["Partners Capital - D. Jain"]["op"] = -(sum(x["op"] for x in L.values()) + stock_open)

    V = []
    seq = {"Sales": 0, "Purchase": 0, "Receipt": 0, "Payment": 0, "Journal": 0, "Contra": 0}
    open_bills = {n: [] for n in debtors}
    cred_bills = {n: [] for n in creditors}
    for n, a in dop.items():
        if a:
            open_bills[n].append(["OB/%s" % n.split()[0][:4].upper(), a, "2025-02-15"])
    for n, a in cop.items():
        if a:
            cred_bills[n].append(["OPB/%s" % n.split()[0][:4].upper(), -a, "2025-03-10"])
    cc_names = ["Delhi Branch", "Mumbai Branch", "Head Office"]

    def add(d, t, entries, party="", nar="", num=None):
        if num is None:
            seq[t] = seq.get(t, 0) + 1
            num = str(seq[t])
        for e in entries:
            L[e["l"]]["mov"] += e["a"]
        V.append({"g": "demo-%05d" % (len(V) + 1), "m": str(len(V) + 1), "d": d.isoformat(), "t": t, "n": num,
                  "p": party, "r": nar, "ref": "", "e": entries})

    def E(l, a, bills=None, cc=None):
        e = {"l": l, "a": r2(a)}
        if bills:
            e["b"] = bills
        if cc:
            e["c"] = cc
        return e

    def ccsplit(a, k="Primary Cost Category"):
        w = [R.random() + 0.3 for _ in cc_names]
        s = sum(w)
        parts = [r2(a * x / s) for x in w]
        parts[-1] = r2(a - sum(parts[:-1]))
        return [{"k": k, "n": n, "a": p} for n, p in zip(cc_names, parts)]

    day = d1
    while day <= d2:
        last_day = (day + dt.timedelta(days=1)).month != day.month
        wk = day.weekday()
        if wk != 6:
            # sales
            for _ in range(R.choice([0, 1, 1, 2])):
                cust = R.choice(list(debtors))
                if cust == "Sharma Retail Pvt Ltd" and day >= dt.date(2025, 9, 1):
                    continue
                base = r2(R.randrange(20000, 260000, 500))
                tax = r2(base * 0.18)
                inv = "INV/%04d" % (seq["Sales"] + 1)
                sl = "Sales - Export" if R.random() < 0.15 else "Sales - Domestic"
                if sl == "Sales - Export":
                    tax = 0
                es = [E(cust, base + tax, [{"n": inv, "t": "New Ref", "a": r2(base + tax)}]),
                      E(sl, -base, cc=[{"k": "Primary Cost Category", "n": R.choice(cc_names), "a": -base}])]
                if tax:
                    es.append(E("Output IGST", -tax))
                add(day, "Sales", es, cust, "Being goods sold vide invoice %s" % inv)
                open_bills[cust].append([inv, base + tax, day.isoformat()])
            # purchases
            if R.random() < 0.55:
                sup = R.choice(creditors[1:5])
                base = r2(R.randrange(15000, 220000, 500))
                tax = r2(base * 0.18)
                bill = "PB-%d" % R.randrange(1000, 9999)
                es = [E("Purchase - Raw Material", base), E("Input IGST", tax),
                      E(sup, -(base + tax), [{"n": bill, "t": "New Ref", "a": -r2(base + tax)}])]
                add(day, "Purchase", es, sup, "Being raw material purchased vide bill %s" % bill)
                cred_bills[sup].append([bill, base + tax, day.isoformat()])
            # receipts against oldest bills
            for _ in range(R.choice([1, 1, 2, 2, 3])):
                cust = R.choice(list(debtors))
                bills = open_bills[cust]
                if bills and cust != "Verma Industries":
                    b = bills[0]
                    amt = b[1] if R.random() < 0.8 else r2(b[1] * 0.5)
                    b[1] = r2(b[1] - amt)
                    if b[1] < 1:
                        bills.pop(0)
                    add(day, "Receipt", [E("HDFC Bank Current A/c", amt),
                                         E(cust, -amt, [{"n": b[0], "t": "Agst Ref", "a": -r2(amt)}])],
                        cust, "Received against %s by NEFT" % b[0])
            # payments to creditors
            for _ in range(R.choice([0, 0, 1])):
                sup = R.choice(creditors[:5])
                bills = cred_bills[sup]
                if bills:
                    b = bills[0]
                    amt = b[1]
                    bills.pop(0)
                    add(day, "Payment", [E(sup, amt, [{"n": b[0], "t": "Agst Ref", "a": r2(amt)}]),
                                         E("HDFC Bank Current A/c", -amt)], sup, "Paid against %s" % b[0])
            # petty cash
            if R.random() < 0.5:
                ex = R.choice(["Office Expenses", "Travelling", "Freight Inward"])
                a = r2(R.randrange(300, 7500, 50))
                nar = "" if R.random() < 0.12 else "Being %s paid in cash" % ex.lower()
                add(day, "Payment", [E(ex, a, cc=ccsplit(a) if ex != "Freight Inward" else None), E("Cash", -a)],
                    "", nar)
        if day.day == 1:
            add(day, "Contra", [E("Cash", 58000), E("HDFC Bank Current A/c", -58000)], "", "Cash withdrawn for office use")
        if day.day == 5:
            add(day, "Payment", [E("Rent", 85000, cc=[{"k": "Primary Cost Category", "n": "Head Office", "a": 85000}]),
                                 E("TDS Payable", -8500), E("HDFC Bank Current A/c", -76500)], "",
                "Office rent for the month")
            add(day, "Payment", [E("Electricity", r2(R.randrange(18000, 32000))), E("ICICI Bank A/c", 0)], "", "")
            V[-1]["e"][1]["a"] = -V[-1]["e"][0]["a"]
            L["ICICI Bank A/c"]["mov"] += V[-1]["e"][1]["a"]
            L["Electricity"]["mov"] += 0
        if last_day:
            sal = 485000.0
            add(day, "Payment", [E("Salary", sal, cc=ccsplit(sal)), E("HDFC Bank Current A/c", -sal)], "",
                "Salary for %s" % day.strftime("%b-%Y"))
            add(day, "Payment", [E("Interest on Loan", 11000), E("Bank Charges", 590),
                                 E("HDFC Bank Term Loan", 45000), E("HDFC Bank Current A/c", -56590)], "",
                "Loan EMI and bank charges")
            add(day, "Receipt", [E("Fixed Deposit - SBI", 0), E("Interest Received", -3125)], "", "FD interest accrued")
            V[-1]["e"][0]["a"] = 3125
            L["Fixed Deposit - SBI"]["mov"] += 3125
            V[-1]["t"] = "Journal"
            V[-1]["n"] = str(seq["Journal"] + 1)
            seq["Journal"] += 1
        day += dt.timedelta(days=1)

    # planted situations for the insights
    def D(s):
        return dt.date.fromisoformat(s)
    add(D("2026-02-14"), "Receipt", [E("HDFC Bank Current A/c", 175000),
                                      E("Sharma Retail Pvt Ltd", -175000, [{"n": "ADV-01", "t": "Advance", "a": -175000}])],
        "Sharma Retail Pvt Ltd", "Advance received against future orders")
    add(D("2026-01-20"), "Payment", [E("Om Electricals", 95000, [{"n": "ADV-OM", "t": "Advance", "a": 95000}]),
                                      E("HDFC Bank Current A/c", -95000)], "Om Electricals", "Advance paid for panel work")
    add(D("2025-09-14"), "Payment", [E("Repairs & Maintenance", 28500), E("Cash", -28500)], "",
        "Generator repair paid in cash")  # Sunday + 40A(3)
    add(D("2025-11-03"), "Payment", [E("Repairs & Maintenance", 115000), E("Cash", -115000)], "",
        "Factory shed repair")  # cash goes negative
    add(D("2025-12-12"), "Receipt", [E("Cash", 250000), E("Gupta Traders", -250000,
                                                          [{"n": "OB/GUPT", "t": "Agst Ref", "a": -185000},
                                                           {"n": "", "t": "On Account", "a": -65000}])],
        "Gupta Traders", "Cash received from party")  # 269ST
    for _ in range(2):
        add(D("2025-08-15"), "Purchase", [E("Purchase - Raw Material", 50000), E("Input IGST", 9000),
                                          E("Shree Polymers", -59000, [{"n": "SP-778", "t": "New Ref", "a": -59000}])],
            "Shree Polymers", "Purchase vide bill SP-778")
    add(D("2026-03-31"), "Journal", [E("Depreciation", 412000), E("Accumulated Depreciation", -412000)], "",
        "Depreciation for the year")
    add(D("2026-03-31"), "Journal", [E("Audit Fees", 75000), E("Audit Fees Payable", -75000)], "", "Audit fee provision")
    add(D("2026-03-30"), "Journal", [E("HDFC Bank Current A/c", 40000), E("Suspense A/c", -40000)], "",
        "Unidentified credit in bank")
    add(D("2026-03-25"), "Journal", [E("Discount Allowed", 12000), E("Patel Distributors", -12000)], "Patel Distributors",
        "Discount allowed")
    add(D("2026-02-10"), "Payment", [E("Kumar Packaging", 120000, [{"n": "OPB/KUMA", "t": "Agst Ref", "a": 45000},
                                                                   {"n": "", "t": "On Account", "a": 75000}]),
                                     E("HDFC Bank Current A/c", -120000)], "Kumar Packaging", "Payment to Kumar Packaging")
    # renumber vouchers per type in date order, skip a few numbers to create gaps
    V.sort(key=lambda v: (v["d"], v["m"].zfill(6)))
    cnt = {}
    for v in V:
        cnt[v["t"]] = cnt.get(v["t"], 0) + 1
        if v["t"] == "Sales" and cnt[v["t"]] in (57, 58, 143):
            cnt[v["t"]] += 1
        v["n"] = ("INV/%04d" if v["t"] == "Sales" else "%d") % cnt[v["t"]]
    dup = [v for v in V if v["t"] == "Purchase" and v["d"] == "2025-08-15" and v["p"] == "Shree Polymers"]
    if len(dup) >= 2:
        dup[1]["n"] = dup[0]["n"]
    ledgers = [{"name": x["name"], "parent": x["parent"], "closing": r2(x["op"] + x["mov"]),
                "masterOpening": r2(x["op"]), "billwise": x["parent"] in ("Sundry Debtors", "Sundry Creditors")
                or x["name"] in debtors} for x in L.values()]
    return {
        "company": DEMO_COMPANY, "from": d1.isoformat(), "to": d2.isoformat(), "source": "demo",
        "booksFrom": d1.isoformat(), "loadedAt": dt.datetime.now().isoformat(timespec="seconds"),
        "groups": G, "ledgers": ledgers,
        "vtypes": [{"name": t, "parent": t} for t in ["Sales", "Purchase", "Receipt", "Payment", "Journal", "Contra"]],
        "costCentres": [{"name": n, "parent": "", "category": "Primary Cost Category"} for n in cc_names],
        "stock": {"opening": stock_open, "closing": stock_close, "source": "items"},
        "vouchers": V,
    }


# ----------------------------------------------------------------------------- Zoho Books (read-only)
# Self Client OAuth: the user pastes Client ID / Secret / one-time code on the Load screen; we swap the code
# for a refresh token and keep it in zoho.json next to this file (never sent back to the browser).
ZOHO_PATH = os.path.join(BASE, "zoho.json")
ZOHO_DCS = {"in": "India (.in)", "com": "United States (.com)", "eu": "Europe (.eu)", "com.au": "Australia (.com.au)",
            "jp": "Japan (.jp)", "ca": "Canada (.ca)", "sa": "Saudi Arabia (.sa)", "com.cn": "China (.com.cn)"}
ZOHO_SCOPES = "ZohoBooks.accountants.READ,ZohoBooks.contacts.READ,ZohoBooks.settings.READ,ZohoBooks.banking.READ"
ZOHO_TOKEN = {"access": "", "exp": 0.0}
ZOHO_CALLS = {"n": 0}


class ZohoError(TallyError):
    pass


def zoho_load():
    try:
        with open(ZOHO_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def zoho_save(z):
    with open(ZOHO_PATH, "w", encoding="utf-8") as f:
        json.dump(z, f, indent=1)


def zoho_accounts_url(z):
    return z.get("accounts_url") or "https://accounts.zoho.%s" % (z.get("dc") or "in")


def _zoho_http(url, method="GET", headers=None, timeout=60):
    req = urllib.request.Request(url, data=(b"" if method == "POST" else None), method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            body = {}
        return e.code, body
    except (urllib.error.URLError, socket.timeout, OSError) as e:
        raise ZohoError("Could not reach Zoho (%s). Check the internet connection on this PC." % getattr(e, "reason", e))


OAUTH_HELP = {
    "invalid_code": "The code has expired or was already used. In the Zoho API Console generate a new code and click Connect within its time limit.",
    "invalid_client": "Client ID / Client Secret not recognised - copy them again from the Client Secret tab, and check the data centre is right.",
    "invalid_client_secret": "Client Secret not recognised - copy it again from the Client Secret tab.",
    "access_denied": "Zoho refused the request (too many attempts). Wait 10 minutes and try again.",
}


def zoho_connect(dc, client_id, client_secret, code):
    dc = dc if dc in ZOHO_DCS else "in"
    z = {"dc": dc, "client_id": client_id.strip(), "client_secret": client_secret.strip()}
    q = urllib.parse.urlencode({"grant_type": "authorization_code", "client_id": z["client_id"],
                                "client_secret": z["client_secret"], "code": code.strip()})
    st, body = _zoho_http(zoho_accounts_url(z) + "/oauth/v2/token?" + q, "POST")
    if body.get("error") or not body.get("refresh_token"):
        err = body.get("error") or ("no refresh token returned (HTTP %s)" % st)
        raise ZohoError("Zoho did not accept the code: %s. %s" % (err, OAUTH_HELP.get(err, "")))
    z["refresh_token"] = body["refresh_token"]
    z["api_domain"] = body.get("api_domain") or "https://www.zohoapis.%s" % dc
    z["connectedAt"] = dt.datetime.now().isoformat(timespec="seconds")
    ZOHO_TOKEN.update({"access": body.get("access_token", ""), "exp": time.time() + float(body.get("expires_in", 3600)) - 120})
    zoho_save(z)
    return z


def zoho_access(z, force=False):
    if not force and ZOHO_TOKEN["access"] and time.time() < ZOHO_TOKEN["exp"]:
        return ZOHO_TOKEN["access"]
    if not z.get("refresh_token"):
        raise ZohoError("Zoho Books is not connected yet - connect it on the Load / Refresh data screen.")
    q = urllib.parse.urlencode({"grant_type": "refresh_token", "client_id": z["client_id"],
                                "client_secret": z["client_secret"], "refresh_token": z["refresh_token"]})
    st, body = _zoho_http(zoho_accounts_url(z) + "/oauth/v2/token?" + q, "POST")
    if not body.get("access_token"):
        err = body.get("error") or "HTTP %s" % st
        raise ZohoError("Zoho refused to renew access (%s). If you removed the app's access in Zoho, connect again." % err)
    ZOHO_TOKEN.update({"access": body["access_token"], "exp": time.time() + float(body.get("expires_in", 3600)) - 120})
    return ZOHO_TOKEN["access"]


def zoho_get(z, path, params=None, org=True):
    p = dict(params or {})
    if org:
        p["organization_id"] = z.get("org_id", "")
    url = "%s/books/v3/%s?%s" % (z.get("api_domain", "https://www.zohoapis.in").rstrip("/"), path, urllib.parse.urlencode(p))
    for attempt in range(4):
        tok = zoho_access(z, force=attempt > 0 and attempt == 1)
        if ZOHO_CALLS["n"] >= ZOHO_CALLS.get("max", 10 ** 9):
            raise ZohoError("stopped after %d Zoho calls to protect your daily allowance" % ZOHO_CALLS["n"])
        ZOHO_CALLS["n"] += 1
        st, body = _zoho_http(url, headers={"Authorization": "Zoho-oauthtoken " + tok, "Accept": "application/json"})
        if st == 401 and attempt == 0:
            ZOHO_TOKEN["access"] = ""
            continue
        if st == 429:
            set_progress("  Zoho asked us to slow down - waiting 60 seconds ...")
            time.sleep(60)
            continue
        if st >= 500 and attempt < 3:
            time.sleep(5)
            continue
        if st != 200 or body.get("code", 0) != 0:
            msg = body.get("message") or body.get("error") or "HTTP %s" % st
            if st == 401 or "scope" in str(msg).lower() or "not authorized" in str(msg).lower():
                msg += " - the code may have been generated without the permissions listed on the Load screen; connect again with a new code."
            raise ZohoError("Zoho Books: %s (while reading %s)" % (msg, path))
        time.sleep(0.65)       # stay well under Zoho's 100 requests per minute
        return body
    raise ZohoError("Zoho Books did not answer %s after several tries." % path)


def zoho_pages(z, path, key, params=None, label=""):
    out, page = [], 1
    while True:
        p = dict(params or {})
        p.update({"page": page, "per_page": 200})
        body = zoho_get(z, path, p)
        rows = body.get(key)
        if rows is None:
            for k in ("transaction_list", "transactions", "account_transactions"):
                if isinstance(body.get(k), list):
                    rows = body[k]
                    break
            if rows is None and isinstance(body.get("register_transactions"), dict):
                rows = body["register_transactions"].get("account_transactions")
        rows = rows or []
        out.extend(rows)
        if page == 1 and label:
            save_debug("zoho_%s" % label, json.dumps(body, indent=1)[:200000])
        if not (body.get("page_context") or {}).get("has_more_page") or not rows or page >= 500:
            return out
        page += 1


def zoho_orgs(z):
    try:
        body = zoho_get(z, "organizations", org=False)
    except ZohoError as e:
        return [], str(e)
    return [{"id": str(o.get("organization_id")), "name": o.get("name") or str(o.get("organization_id")),
             "fyStart": o.get("fiscal_year_start_month"), "currency": o.get("currency_code", ""),
             "booksFrom": (o.get("account_created_date") or "")[:10]} for o in body.get("organizations") or []], ""


def _num(x):
    try:
        return float(str(x).replace(",", "")) if x not in (None, "") else 0.0
    except ValueError:
        return 0.0


ZOHO_GROUPS = [  # Tally-style groups the reports expect, under Tally's primary groups
    ("Sundry Debtors", "Current Assets"), ("Bank Accounts", "Current Assets"), ("Cash-in-Hand", "Current Assets"),
    ("Loans & Advances (Asset)", "Current Assets"), ("Stock-in-Hand (Zoho inventory)", "Current Assets"),
    ("Sundry Creditors", "Current Liabilities"), ("Duties & Taxes", "Current Liabilities"),
    ("Provisions", "Current Liabilities"), ("Credit Cards", "Current Liabilities"),
    ("Secured Loans", "Loans (Liability)"), ("Reserves & Surplus", "Capital Account"),
]
ZOHO_TYPE_GROUP = {
    "accounts_receivable": "Sundry Debtors", "accounts_payable": "Sundry Creditors",
    "bank": "Bank Accounts", "cash": "Cash-in-Hand", "credit_card": "Credit Cards",
    "payment_clearing": "Current Assets", "other_current_asset": "Loans & Advances (Asset)",
    "other_asset": "Current Assets", "fixed_asset": "Fixed Assets", "stock": "Stock-in-Hand (Zoho inventory)",
    "input_tax": "Duties & Taxes", "output_tax": "Duties & Taxes",
    "other_current_liability": "Current Liabilities", "long_term_liability": "Loans (Liability)",
    "other_liability": "Current Liabilities", "loans_and_borrowing": "Loans (Liability)",
    "equity": "Capital Account", "income": "Sales Accounts", "other_income": "Indirect Incomes",
    "cost_of_goods_sold": "Purchase Accounts", "expense": "Indirect Expenses", "other_expense": "Indirect Expenses",
}
ZOHO_VTYPES = [  # Zoho transaction type -> (voucher type shown, Tally base type)
    ("invoice", "Invoice", "Sales"), ("sales_without_invoices", "Sales without Invoice", "Sales"),
    ("customer_payment", "Customer Payment", "Receipt"), ("receipt_from_initial_debtors", "Receipt from Opening Debtors", "Receipt"),
    ("deposit", "Deposit", "Receipt"), ("owner_contribution", "Owner Contribution", "Receipt"),
    ("interest_income", "Interest Income", "Receipt"), ("other_income", "Other Income", "Receipt"),
    ("credit_notes", "Credit Note", "Credit Note"), ("creditnote_refund", "Credit Note Refund", "Payment"),
    ("bills", "Bill", "Purchase"), ("bill", "Bill", "Purchase"),
    ("vendor_payment", "Vendor Payment", "Payment"), ("payment_to_initial_creditors", "Payment to Opening Creditors", "Payment"),
    ("vendor_credits", "Vendor Credit", "Debit Note"), ("vendor_credit", "Vendor Credit", "Debit Note"),
    ("expense", "Expense", "Payment"), ("expense_refund", "Expense Refund", "Receipt"),
    ("card_payment", "Card Payment", "Payment"), ("purchase_or_charges", "Purchase / Charges", "Payment"),
    ("owner_drawings", "Owner Drawings", "Payment"), ("refund", "Refund", "Payment"), ("tax_refund", "Tax Refund", "Receipt"),
    ("transfer_fund", "Transfer Fund", "Contra"), ("journal", "Manual Journal", "Journal"),
    ("base_currency_adjustment", "Currency Adjustment", "Journal"),
]


def zoho_group_for(acc):
    t, n = (acc.get("account_type") or "").lower(), acc.get("account_name") or ""
    if re.search(r"\bT\.?D\.?S\b|\bT\.?C\.?S\b", n, re.I):
        return "Loans & Advances (Asset)" if re.search(r"receivable", n, re.I) or t in ("other_current_asset", "other_asset") else "Duties & Taxes"
    if re.search(r"gst|\bitc\b|\bcess\b|tax credit|output tax|input tax", n, re.I) and t not in ("income", "other_income", "expense", "other_expense", "cost_of_goods_sold"):
        return "Duties & Taxes"
    if t in ZOHO_TYPE_GROUP:
        return ZOHO_TYPE_GROUP[t]
    if "asset" in t:
        return "Current Assets"
    if "liabilit" in t:
        return "Current Liabilities"
    if "income" in t:
        return "Indirect Incomes"
    if "expense" in t:
        return "Indirect Expenses"
    return "Suspense A/c"


ZDATE_FMTS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d %b %Y", "%d-%b-%Y", "%b %d, %Y", "%m/%d/%Y")


def zoho_date(t):
    for k in ("transaction_date", "date", "entry_date", "transaction_date_formatted", "date_formatted"):
        v = str(t.get(k) or "").strip()
        if not v:
            continue
        v10 = v[:10] if re.match(r"\d{4}-\d{2}-\d{2}", v) else v
        for f in ZDATE_FMTS:
            try:
                return dt.datetime.strptime(v10, f).date().isoformat()
            except ValueError:
                pass
    return ""


def _znum(x):
    if isinstance(x, (int, float)):
        return float(x)
    s = re.sub(r"[^0-9.\-]", "", str(x or ""))
    try:
        return float(s) if s not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def zoho_amount(t):
    """Debit positive, credit negative, in base currency."""
    dr = cr = 0.0
    for k in ("bcy_debit", "debit_amount", "debit", "fcy_debit"):
        if t.get(k) not in (None, ""):
            dr = _znum(t[k])
            if dr:
                break
    for k in ("bcy_credit", "credit_amount", "credit", "fcy_credit"):
        if t.get(k) not in (None, ""):
            cr = _znum(t[k])
            if cr:
                break
    if dr or cr:
        return r2(dr - cr)
    a = _znum(next((t[k] for k in ("bcy_amount", "amount", "net_amount", "total") if t.get(k) not in (None, "")), 0))
    side = str(t.get("debit_or_credit") or t.get("type") or "").lower()
    return r2(a if side.startswith("d") else -a if side.startswith("c") else 0.0)


def _zflat(rows):
    """Zoho's register reply nests the lines one level down: [{"account_transactions": [line, line, ...]}]."""
    out = []
    for r in rows or []:
        if isinstance(r, dict) and isinstance(r.get("account_transactions"), list) and not zoho_date(r):
            out.extend(_zflat(r["account_transactions"]))
        else:
            out.append(r)
    return out


def zoho_is_opening(t):
    tt = str(t.get("transaction_type") or "").lower()
    return tt == "opening_balance" or "_ob_" in tt or tt.endswith("_ob") or tt.startswith("ob_")


def _zprev(org, d1):
    """Most recent cached Zoho load of this organisation starting on the same date (for incremental refresh)."""
    best = None
    for m in cache_list():
        if m.get("source") == "zoho" and m.get("zohoOrg") == org and m.get("from") == d1.isoformat():
            if not best or m.get("loadedAt", "") > best.get("loadedAt", ""):
                best = m
    if not best:
        return None
    try:
        with gzip.open(os.path.join(CACHE, best["key"] + ".json.gz"), "rb") as f:
            d = json.loads(f.read().decode("utf-8"))
        return d if d.get("zohoSeen") else None
    except (OSError, ValueError):
        return None


def load_from_zoho(cfg, d1, d2, full=False):
    z = zoho_load()
    if not z.get("refresh_token"):
        raise ZohoError("Zoho Books is not connected yet - connect it on the Load / Refresh data screen.")
    if not z.get("org_id"):
        raise ZohoError("Choose the Zoho Books organisation first.")
    ZOHO_CALLS["n"] = 0
    ZOHO_CALLS["max"] = 80          # one load may never use more than 80 of the 1,000 free daily calls
    set_progress("Connecting to Zoho Books (%s) ..." % ZOHO_DCS.get(z.get("dc"), z.get("dc")), 2)
    zoho_access(z)
    org_name = z.get("org_name") or ("Zoho org " + z["org_id"])
    sd1, sd2 = d1.isoformat(), d2.isoformat()
    prev = None if full else _zprev(z["org_id"], d1)
    cutoff = ""
    if prev:
        c = dt.date.fromisoformat(min(prev["to"], sd2)) - dt.timedelta(days=30)
        cutoff = max(c, d1).isoformat()
        set_progress("Quick refresh: re-reading only entries dated %s onwards and only accounts that are in use "
                     "(last full read %s). Tick 'Full reload' to read everything again." % (cutoff, prev.get("zohoFullAt", "?")), 3)

    set_progress("Reading customers and vendors ...", 5)
    contacts = {}
    try:
        for c in zoho_pages(z, "contacts", "contacts", label="contacts"):
            contacts[str(c.get("contact_id"))] = c
    except ZohoError as e:
        set_progress("  Contacts skipped (%s) - party names will come from the transactions." % str(e)[:160])
    set_progress("  %d contacts." % len(contacts))

    set_progress("Reading the chart of accounts ...", 8)
    accounts = zoho_pages(z, "chartofaccounts", "chartofaccounts", {"filter_by": "AccountType.All", "showbalance": "true"},
                          label="chartofaccounts")
    if not accounts:
        raise ZohoError("Zoho Books returned no accounts for organisation %s." % z["org_id"])
    have = {str(a.get("account_id")) for a in accounts}
    bank_note = ""
    try:
        banks = zoho_pages(z, "bankaccounts", "bankaccounts", {"filter_by": "Status.All"}, label="bankaccounts")
        added = []
        for b in banks:
            if str(b.get("account_id")) not in have:
                accounts.append({"account_id": b.get("account_id"), "account_name": b.get("account_name") or b.get("bank_name") or "Bank",
                                 "account_type": "credit_card" if b.get("account_type") == "credit_card" else "bank",
                                 "current_balance": b.get("balance")})
                added.append(b.get("account_name") or "")
        set_progress("  %d bank / card / UPI accounts%s." % (len(banks), (" (" + ", ".join(added) + ")") if added else ""))
    except ZohoError as e:
        bank_note = ("Bank, card and UPI accounts could not be read: Zoho says the current connection does not have the Banking "
                     "permission. Disconnect Zoho on the Load screen and connect again with a NEW code whose Scope includes "
                     "ZohoBooks.banking.READ (the full text is shown on the Load screen).")
        set_progress("  WARNING - " + bank_note)
    if prev:
        active = set(prev.get("zohoActive") or [])
        seen = set(prev.get("zohoSeen") or [])
        used = [a for a in accounts if str(a.get("account_id")) in active or str(a.get("account_id")) not in seen
                or abs(_znum(a.get("current_balance"))) > 0.005]
    else:
        used = list(accounts)
    set_progress("  %d accounts; reading %d." % (len(accounts), len(used)))

    ledgers, names, party_ledgers, acc_by_id = {}, set(), {}, {}
    if prev:
        for l in prev["ledgers"]:
            ledgers[l["name"]] = dict(l)
            names.add(l["name"])
        for k, v in (prev.get("zohoParties") or {}).items():
            g, pn = k.split("|", 1)
            party_ledgers[(g, pn)] = v
    for a in accounts:
        nm = (a.get("account_name") or str(a.get("account_id"))).strip()
        acc_by_id[str(a.get("account_id"))] = (a, nm, zoho_group_for(a))
        names.add(nm)

    def ledger(name, parent, gstin="", credit=""):
        if name not in ledgers:
            ledgers[name] = {"name": name, "parent": parent, "closing": None, "masterOpening": 0.0, "open": 0.0,
                             "billwise": False, "gstin": gstin, "creditPeriod": credit}
        return name

    for aid, (a, nm, grp) in acc_by_id.items():
        if grp not in ("Sundry Debtors", "Sundry Creditors"):
            ledger(nm, grp)

    def party_ledger(nm, grp, line):
        cid = str(line.get("customer_id") or line.get("vendor_id") or line.get("contact_id") or line.get("payee_id") or "")
        c = contacts.get(cid) or {}
        det = str(line.get("transaction_details") or "").strip()
        pn = (c.get("contact_name") or line.get("payee") or line.get("contact_name") or line.get("customer_name")
              or line.get("vendor_name") or (det if det and det not in names else "")).strip()
        if not pn:
            return ledger(nm, grp), ""
        key = (grp, pn)
        if key not in party_ledgers:
            ln = pn if pn not in names else "%s (%s)" % (pn, "Customer" if grp == "Sundry Debtors" else "Vendor")
            terms = c.get("payment_terms")
            party_ledgers[key] = ledger(ln, grp, c.get("gst_no") or "", str(terms) if terms not in (None, "", 0, "0") else "")
            names.add(ln)
        return party_ledgers[key], pn

    OPEN_FROM = (d1 - dt.timedelta(days=3650)).isoformat()   # only for the opening-balance totals (Zoho max 10 years)
    METHOD = {}
    if prev and prev.get("zohoMethod"):     # use the way that worked on the last full read
        METHOD["batch"] = prev["zohoMethod"] == "batch"
        if prev["zohoMethod"] == "journal":
            METHOD["journal"] = True
        METHOD["reg"] = 1
    name_to_id = {nm: aid for aid, (a, nm, grp) in acc_by_id.items()}
    summary = {}

    def looks_tx(rows):
        return any(zoho_date(r) for r in rows[:10])

    def reg_rows(path_id, ids_csv, start, end=None):
        p = {"filter_by": "TransactionDate.CustomDate", "from_date": start or sd1, "to_date": end or sd2, "sort_column": "date"}
        if ids_csv:
            p["account_id"] = ids_csv
        rows = _zflat(zoho_pages(z, "registers/%s/transactions" % path_id, "account_transactions", p,
                          label="register_first" if not METHOD.get("saved") else ""))
        METHOD["saved"] = 1
        return rows

    def per_account(aid, start):
        METHOD["reg"] = 1
        return reg_rows(aid, "", start)

    def per_account_old(aid, start):
        if METHOD.get("single") != "old":
            try:
                METHOD["reg"] = 1
                rows = reg_rows(aid, "", start)
                if not rows or looks_tx(rows):
                    METHOD["single"] = "register"
                    return rows
            except ZohoError as e:
                if METHOD.get("single") == "register":
                    raise
                set_progress("  Account register not available (%s) - trying Zoho's other list." % str(e)[:140])
        p = {"account_id": aid, "date_end": sd2, "filter_by": "TransactionType.All"}
        if start:
            p["date_start"] = start
        rows = zoho_pages(z, "chartofaccounts/accounttransactions", "transactions", p)
        if rows and not looks_tx(rows):     # Zoho sent a usage summary (entity type + count), not ledger lines
            summary[aid] = rows
            return []
        METHOD["single"] = "old"
        return rows

    def balance_off(aid, rows):
        return False    # entries are read only for the chosen period, so they cannot be compared with Zoho's balance today
        a = acc_by_id[aid][0]
        if start_is_full["v"] is False or a.get("current_balance") in (None, "") or sd2 < dt.date.today().isoformat():
            return False
        tot = sum(zoho_amount(r) for r in rows if (zoho_date(r) or "9999") <= sd2)
        return abs(abs(tot) - abs(_znum(a.get("current_balance")))) > 0.5

    start_is_full = {"v": True}

    def fetch_all(acc_list, start, pct0, pct1):
        start_is_full["v"] = not start
        res = {str(a.get("account_id")): [] for a in acc_list}
        ids = list(res)
        if ids and METHOD.get("journal") is not False:
            path = max(ids, key=lambda a: abs(_znum(acc_by_id[a][0].get("current_balance"))))
            set_progress("Reading all ledger entries %s to %s in one request ..." % (start or sd1, sd2), pct0)
            try:
                rows = reg_rows(path, "", start)
                accs = {str(r.get("account_id") or "") for r in rows}
                if (accs - {path} or METHOD.get("journal")) and looks_tx(rows):
                    METHOD["journal"] = True
                    for r in rows:
                        aid = str(r.get("account_id") or "")
                        if aid in acc_by_id:
                            res.setdefault(aid, []).append(r)
                    set_progress("  Zoho sent %d ledger lines across %d accounts." % (len(rows), len(accs)))
                    return res
                if not rows:
                    set_progress("  Nothing came back for %s to %s - double-checking by account list ..." % (start or sd1, sd2))
                METHOD["journal"] = False
            except ZohoError as e:
                METHOD["journal"] = False
                set_progress("  One-request read not available (%s)." % str(e)[:140])
        if METHOD.get("batch") is not False and ids:
            try:
                ok = True
                for k in range(0, len(ids), 50):
                    ch = ids[k:k + 50]
                    set_progress("Reading ledger entries of accounts %d-%d of %d in one request ..." % (k + 1, k + len(ch), len(ids)),
                                 pct0 + int((pct1 - pct0) * k / len(ids)))
                    METHOD["reg"] = 1
                    rows = reg_rows(ch[0], ",".join(ch), start)
                    if rows and not looks_tx(rows):
                        ok = False
                        break
                    if len(ch) > 1 and rows and {str(r.get("account_id") or "") for r in rows} <= {ch[0]}:
                        ok = False      # Zoho ignored the account list and sent only the first account
                        break
                    for r in rows:
                        aid = str(r.get("account_id") or "") or name_to_id.get(r.get("account_name") or "", "")
                        if aid not in res:
                            ok = False
                            break
                        res[aid].append(r)
                    if not ok:
                        break
                if ok:
                    METHOD["batch"] = True
                    bad = [aid for aid in ids if balance_off(aid, res[aid])]
                    if bad:
                        set_progress("  %d account(s) do not agree with Zoho's balance - reading them one by one." % len(bad))
                        for aid in bad:
                            res[aid] = per_account(aid, start)
                    return res
                set_progress("  Combined read not usable - reading account by account.")
            except ZohoError as e:
                set_progress("  Combined read not available (%s) - reading account by account." % str(e)[:140])
            METHOD["batch"] = False
            res = {aid: [] for aid in ids}
        if ids:
            bal = [aid for aid in ids if abs(_znum(acc_by_id[aid][0].get("current_balance"))) > 0.005]
            if not bal:
                set_progress("  None of these accounts carries a balance - nothing more to read.")
                return res
            if len(bal) > 15:
                raise ZohoError("Zoho did not accept the combined read and I stopped instead of reading all %d accounts one by one "
                                "(that would use up your free daily calls). Send me cache\\debug_zoho_register_first.xml." % len(ids))
            set_progress("  Reading only the %d account(s) that carry a balance: %s" % (len(bal), ", ".join(acc_by_id[a][1] for a in bal)))
            ids = bal
        for i, aid in enumerate(ids):
            set_progress("Reading entries: %s (%d/%d) ..." % (acc_by_id[aid][1], i + 1, len(ids)), pct0 + int((pct1 - pct0) * i / len(ids)))
            res[aid] = per_account(aid, start)
        return res

    def read_accounts(acc_list, start, pct0, pct1):
        vt = {k: (n, b) for k, n, b in ZOHO_VTYPES}
        vouchers, st = {}, {"lines": 0, "open": 0, "skip_date": 0, "skip_zero": 0, "active": set(), "dbg": []}
        got = fetch_all(acc_list, start, pct0, pct1)
        for aid, rows in got.items():
            _, nm, grp = acc_by_id[aid]
            if not rows:
                continue
            st["active"].add(aid)
            if len(st["dbg"]) < 8:
                st["dbg"].append({"account": nm, "rows": rows[:3]})
                save_debug("zoho_transactions_sample", json.dumps(st["dbg"], indent=1))
            took = 0
            for t in rows:
                d = zoho_date(t)
                if not d:
                    st["skip_date"] += 1
                    if st["skip_date"] == 1:
                        set_progress("  WARNING - entry without a readable date. Fields Zoho sent: %s" % ", ".join(
                            "%s=%s" % (k, str(v)[:25]) for k, v in list(t.items())[:18]))
                    continue
                if d > sd2 or (start and d < start):
                    continue
                amt = zoho_amount(t)
                if abs(amt) < 0.005:
                    st["skip_zero"] += 1
                    if st["skip_zero"] == 1:
                        set_progress("  NOTE - entry with no amount (skipped). Fields Zoho sent: %s" % ", ".join(
                            "%s=%s" % (k, str(v)[:25]) for k, v in list(t.items())[:18]))
                    continue
                took += 1
                if grp in ("Sundry Debtors", "Sundry Creditors"):
                    lname, party = party_ledger(nm, grp, t)
                else:
                    lname, party = nm, ""
                ttype = str(t.get("transaction_type") or "journal").lower()
                if zoho_is_opening(t):
                    st.setdefault("obd", set()).add(d)
                else:
                    st["first"] = min(st.get("first") or d, d)
                if zoho_is_opening(t) or d < sd1:
                    if not start:
                        ledgers[lname]["masterOpening"] = r2(ledgers[lname]["masterOpening"] + amt)
                        st["open"] += 1
                    continue
                st["lines"] += 1
                tid = str(t.get("transaction_id") or t.get("entity_id") or t.get("categorized_transaction_id") or "")
                key = (ttype, tid or "%s|%s|%s" % (d, t.get("entry_number", ""), t.get("reference_number", "")))
                v = vouchers.get(key)
                if v is None:
                    v = vouchers[key] = {"g": "zoho:%s:%s" % key, "m": tid, "d": d,
                                         "t": vt.get(ttype, (str(t.get("transaction_type_formatted") or ttype.replace("_", " ").title()), "Journal"))[0],
                                         "n": t.get("entry_number") or t.get("entity_number") or t.get("transaction_number") or "", "p": "", "r": "",
                                         "ref": t.get("reference_number") or "", "_e": {}}
                if party and not v["p"]:
                    v["p"] = party
                if not v["p"] and t.get("payee"):
                    v["p"] = t["payee"]
                if not v["r"] and t.get("description"):
                    v["r"] = t["description"]
                det = str(t.get("transaction_details") or "").strip()
                if det and det not in names and not v["r"]:
                    v["r"] = det
                v["_e"][lname] = v["_e"].get(lname, 0.0) + amt
                if d < v["d"]:
                    v["d"] = d
            set_progress("  %s: %d entries%s" % (nm, len(rows), "" if took == len(rows) else " (%d used)" % took))
        return vouchers, st

    vouchers, st = read_accounts(used, cutoff, 10, 80)
    if st.get("obd") and st.get("first") and max(st["obd"]) > st["first"]:
        set_progress("  NOTE - Zoho's opening balances are dated %s, but there are entries from %s. In Zoho, check Settings > "
                     "Opening Balances: the opening balance date should be before your first entry (e.g. 1 April)."
                     % (max(st["obd"]), st["first"]))

    if not prev:    # opening balances as at the From date: one summed read of everything before it
        before = (d1 - dt.timedelta(days=1)).isoformat()
        ids = [str(a.get("account_id")) for a in used]
        if METHOD.get("batch") is False:
            set_progress("  Opening balances before %s skipped (Zoho did not accept the combined read, and reading account by "
                         "account would use too many calls). Opening entries inside your date range are included." % sd1, 82)
        else:
            set_progress("Reading opening balances as at %s (totals of entries before that date) ..." % sd1, 82)
            try:
                n0 = 0
                chunks = [ids[:1]] if METHOD.get("journal") else [ids[k:k + 50] for k in range(0, len(ids), 50)]
                for ch in chunks:
                    if METHOD.get("journal"):
                        ch = [max(ids, key=lambda a: abs(_znum(acc_by_id[a][0].get("current_balance"))))]
                    for t in reg_rows(ch[0], "" if METHOD.get("journal") else ",".join(ch), OPEN_FROM, before):
                        aid = str(t.get("account_id") or "") or name_to_id.get(t.get("account_name") or "", "")
                        if aid not in acc_by_id:
                            continue
                        _, nm, grp = acc_by_id[aid]
                        amt = zoho_amount(t)
                        if abs(amt) < 0.005:
                            continue
                        lname = party_ledger(nm, grp, t)[0] if grp in ("Sundry Debtors", "Sundry Creditors") else nm
                        ledgers[lname]["masterOpening"] = r2(ledgers[lname]["masterOpening"] + amt)
                        st["open"] += 1
                        n0 += 1
                set_progress("  %d earlier entries summed into opening balances." % n0)
            except ZohoError as e:
                set_progress("  Opening balances before %s could not be read (%s)." % (sd1, str(e)[:140]))

    def finish(vs):
        out, unbal = [], []
        for v in vs.values():
            v = dict(v)
            e = [{"l": l, "a": r2(a)} for l, a in v.pop("_e").items() if abs(a) >= 0.005]
            if not e:
                continue
            for x in e:
                if ledgers[x["l"]]["parent"] in ("Sundry Debtors", "Sundry Creditors") and v["n"] and v["t"] in ("Invoice", "Bill"):
                    x["b"] = [{"n": v["n"], "t": "New Ref", "a": x["a"]}]
            if abs(sum(x["a"] for x in e)) > 0.5:
                unbal.append(v)
            v["e"] = e
            out.append(v)
        return out, unbal

    out, unbal = finish(vouchers)
    if unbal and not prev and METHOD.get("batch") and not METHOD.get("journal"):
        empty = [a for a in used if str(a.get("account_id")) not in st["active"]]
        if empty:
            set_progress("  %d entries do not balance - reading the %d accounts without entries one by one." % (len(unbal), len(empty)), 86)
            METHOD["batch"] = False
            v2, st2 = read_accounts(empty, cutoff, 86, 95)
            for k, v in v2.items():
                if k in vouchers:
                    for l, a in v["_e"].items():
                        vouchers[k]["_e"][l] = vouchers[k]["_e"].get(l, 0.0) + a
                else:
                    vouchers[k] = v
            st["active"] |= st2["active"]
            out, unbal = finish(vouchers)
    if prev and unbal and not METHOD.get("journal"):   # an account we skipped has the other side - read the rest for the refresh window
        rest = [a for a in accounts if a not in used]
        set_progress("  %d refreshed entries need accounts not in use before - reading the other %d accounts for the same dates." % (len(unbal), len(rest)), 86)
        v2, st2 = read_accounts(rest, cutoff, 86, 95)
        for k, v in v2.items():
            if k in vouchers:
                for l, a in v["_e"].items():
                    vouchers[k]["_e"][l] = vouchers[k]["_e"].get(l, 0.0) + a
            else:
                vouchers[k] = v
        st["active"] |= st2["active"]
        out, unbal = finish(vouchers)
    if prev:
        keep = [v for v in prev["vouchers"] if v["d"] < cutoff]
        out = keep + out
        st["active"] |= set(prev.get("zohoActive") or [])
    out.sort(key=lambda v: (v["d"], v["t"], v["n"]))
    out = [v for v in out if sd1 <= v["d"] <= sd2]
    for l in ledgers.values():
        l["open"] = l["masterOpening"]
    used_types = sorted({v["t"] for v in out})
    vtypes, seen_vt = [], set()
    for _, n, b in ZOHO_VTYPES:
        if n in used_types and n not in seen_vt:
            seen_vt.add(n)
            vtypes.append({"name": n, "parent": b})
    vtypes += [{"name": n, "parent": "Journal"} for n in used_types if n not in seen_vt]
    ms = []
    for a, b in month_chunks(d1, d2):
        n = sum(1 for v in out if a.isoformat() <= v["d"] <= b.isoformat())
        ms.append({"month": a.isoformat()[:7], "from": a.isoformat(), "to": b.isoformat(), "status": "ok" if n else "empty",
                   "count": n, "method": "zoho", "note": "" if n else "Zoho Books has no transactions in this month"})
    tot_open = r2(sum(l["masterOpening"] for l in ledgers.values()))
    skipped = ""
    if st["skip_date"] or st["skip_zero"]:
        skipped = " %d entries had no readable date and %d had no amount - send me cache\\debug_zoho_transactions_sample.xml." % (st["skip_date"], st["skip_zero"])
    set_progress("Read %d transactions (%d lines) and %d opening entries in %d Zoho calls.%s%s%s"
                 % (len(out), st["lines"], st["open"], ZOHO_CALLS["n"],
                    (" WARNING - %d transactions do not balance (the other side is in an account Zoho did not return%s)." % (len(unbal), ", probably the UPI / bank account" if bank_note else "")) if unbal else "",
                    (" Opening balances differ by Rs %s." % tot_open) if abs(tot_open) > 0.5 and not prev else "", skipped), 97)
    if summary:
        save_debug("zoho_usage_summary", json.dumps({acc_by_id[k][1]: v for k, v in summary.items()}, indent=1))
    if not out and not any(abs(l["masterOpening"]) > 0.005 for l in ledgers.values()):
        raise ZohoError("No usable entries came from Zoho Books up to %s for %s.%s%s"
                        % (sd2, org_name, skipped, (" " + bank_note) if bank_note else ""))
    return {
        "company": "%s (Zoho Books)" % org_name, "from": sd1, "to": sd2, "source": "zoho",
        "booksFrom": z.get("booksFrom", ""), "balances": "opening", "openingFromMaster": True, "openingAsAt": sd1,
        "loadedAt": dt.datetime.now().isoformat(timespec="seconds"),
        "groups": [{"name": n, "parent": p, "isRevenue": None, "affectsGP": None, "isDebit": None} for n, p in ZOHO_GROUPS],
        "ledgers": sorted(ledgers.values(), key=lambda l: l["name"].lower()), "vtypes": vtypes, "costCentres": [],
        "stock": {"opening": 0.0, "closing": 0.0, "source": "zoho"},
        "vouchers": out, "monthStatus": ms, "voucherMethod": "zoho",
        "zohoNote": bank_note, "msme": {}, "msmeNote": "Zoho Books does not send MSME details through this connection - mark suppliers on the MSME screen.",
        "zohoOrg": z["org_id"], "zohoCalls": ZOHO_CALLS["n"],
        "zohoSeen": sorted(acc_by_id), "zohoActive": sorted(st["active"]),
        "zohoParties": {"%s|%s" % k: v for k, v in party_ledgers.items()},
        "zohoFullAt": prev.get("zohoFullAt") if prev else dt.datetime.now().isoformat(timespec="seconds"),
        "zohoMode": "refresh" if prev else "full",
        "zohoMethod": "journal" if METHOD.get("journal") else "batch" if METHOD.get("batch") else ("register" if METHOD.get("single") == "register" else "old"),
    }


# ----------------------------------------------------------------------------- cache
def cache_key(company, d1, d2):
    safe = re.sub(r"[^A-Za-z0-9]+", "_", company).strip("_")[:60] or "company"
    return "%s__%s__%s" % (safe, d1, d2)


def cache_list():
    out = []
    for fn in sorted(os.listdir(CACHE)):
        if fn.endswith(".meta.json"):
            try:
                with open(os.path.join(CACHE, fn), encoding="utf-8") as f:
                    out.append(json.load(f))
            except Exception:  # noqa
                pass
    out.sort(key=lambda m: m.get("loadedAt", ""), reverse=True)
    return out


def cache_save(data):
    key = cache_key(data["company"], data["from"], data["to"])
    body = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    with gzip.open(os.path.join(CACHE, key + ".json.gz"), "wb") as f:
        f.write(body)
    meta = {"key": key, "company": data["company"], "from": data["from"], "to": data["to"],
            "source": data["source"], "loadedAt": data["loadedAt"], "vouchers": len(data["vouchers"]),
            "ledgers": len(data["ledgers"]), "zohoOrg": data.get("zohoOrg", ""), "zohoMode": data.get("zohoMode", ""),
            "incomplete": [m["month"] for m in data.get("monthStatus", []) if m["status"] in ("failed", "partial")],
            "emptyMonths": [m["month"] for m in data.get("monthStatus", []) if m["status"] == "empty"]}
    with open(os.path.join(CACHE, key + ".meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f)
    return meta


# ----------------------------------------------------------------------------- HTTP
MIME = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}


class Handler(BaseHTTPRequestHandler):
    server_version = "TallyInsight/1.0"

    def log_message(self, fmt, *args):
        pass

    def _auth_ok(self):
        pw = CFG.get("access_password") or ""
        if not pw:
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                return b64decode(h[6:]).decode("utf-8").split(":", 1)[1] == pw
            except Exception:  # noqa
                return False
        return False

    def _send(self, code, body, ctype="application/json; charset=utf-8", gz=False):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _guard(self):
        if self._auth_ok():
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Tally Insight"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def do_GET(self):
        if not self._guard():
            return
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/api/config":
                c = dict(CFG)
                c["access_password"] = bool(c.get("access_password"))
                return self._send(200, c)
            if u.path == "/api/zoho":
                z = zoho_load()
                return self._send(200, {"connected": bool(z.get("refresh_token")), "dc": z.get("dc", "in"),
                                        "dcs": ZOHO_DCS, "scopes": ZOHO_SCOPES, "org_id": z.get("org_id", ""),
                                        "org_name": z.get("org_name", ""), "orgs": z.get("orgs", []),
                                        "client_id": (z.get("client_id", "")[:9] + "...") if z.get("client_id") else "",
                                        "connectedAt": z.get("connectedAt", "")})
            if u.path == "/api/progress":
                with LOCK:
                    return self._send(200, dict(PROGRESS))
            if u.path == "/api/msme":
                return self._send(200, {"tags": load_msme_tags()})
            if u.path == "/api/cache":
                return self._send(200, cache_list())
            if u.path == "/api/companies":
                if CFG.get("data_source") == "zoho":
                    return self._send(200, {"ok": False, "error": "Zoho Books is the active source - Tally is not contacted.", "companies": []})
                try:
                    comps = tally_companies(CFG)
                    return self._send(200, {"ok": True, "companies": comps})
                except TallyError as e:
                    return self._send(200, {"ok": False, "error": str(e), "companies": []})
            if u.path == "/api/export_zoho":
                key = re.sub(r"[^A-Za-z0-9_\-]", "", q.get("key", ""))
                p = os.path.join(CACHE, key + ".json.gz")
                if not key or not os.path.exists(p):
                    return self._send(404, {"error": "Open a Tally company first (Load / Refresh data > Open)."})
                with gzip.open(p, "rb") as f:
                    D = json.loads(f.read().decode("utf-8"))
                if D.get("source") == "zoho":
                    return self._send(400, {"error": "Export for Zoho works on Tally data - open a Tally company first."})
                d1 = dt.date.fromisoformat(q.get("from") or D["from"])
                d2 = dt.date.fromisoformat(q.get("to") or D["to"])
                if d1 < dt.date.fromisoformat(D["from"]) or d2 > dt.date.fromisoformat(D["to"]) or d1 > d2:
                    return self._send(400, {"error": "Choose dates inside the loaded period %s to %s." % (D["from"], D["to"])})
                files, summ = zoho_export.build_export(D, d1, d2, q.get("disguise", "1") != "0")
                body = zoho_export.build_zip(files)
                name = "Zoho_Import_%s_%s_to_%s%s.zip" % (re.sub(r"[^A-Za-z0-9]+", "_", D["company"])[:30] if q.get("disguise") == "0" else "Sample",
                                                        d1.isoformat(), d2.isoformat(), "_disguised" if q.get("disguise", "1") != "0" else "")
                out = os.path.join(BASE, "zoho_export")
                os.makedirs(out, exist_ok=True)
                with open(os.path.join(out, name), "wb") as f:
                    f.write(body)
                if q.get("info"):
                    return self._send(200, dict(summ, file=name, folder=out))
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", 'attachment; filename="%s"' % name)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if u.path == "/api/data":
                key = re.sub(r"[^A-Za-z0-9_\-]", "", q.get("key", ""))
                p = os.path.join(CACHE, key + ".json.gz")
                if not key or not os.path.exists(p):
                    return self._send(404, {"error": "Dataset not found"})
                with open(p, "rb") as f:
                    raw = f.read()
                if "gzip" in (self.headers.get("Accept-Encoding") or ""):
                    return self._send(200, raw, gz=True)
                return self._send(200, gzip.decompress(raw))
            # static
            path = u.path if u.path != "/" else "/index.html"
            fp = os.path.normpath(os.path.join(WEB, path.lstrip("/")))
            if not fp.startswith(WEB) or not os.path.isfile(fp):
                return self._send(404, {"error": "Not found"})
            with open(fp, "rb") as f:
                return self._send(200, f.read(), MIME.get(os.path.splitext(fp)[1], "application/octet-stream"))
        except Exception as e:  # noqa
            traceback.print_exc()
            return self._send(500, {"error": str(e)})

    def do_POST(self):
        if not self._guard():
            return
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            body = {}
        if u.path == "/api/config":
            for k in ("tally_host", "tally_port"):
                if k in body and str(body[k]).strip():
                    CFG[k] = int(body[k]) if k == "tally_port" else str(body[k]).strip()
            save_config(CFG)
            return self._send(200, {"ok": True})
        if u.path == "/api/msme":
            tags = load_msme_tags()
            led = str(body.get("ledger") or "")
            if led:
                if body.get("type"):
                    tags[led] = str(body["type"])[:20]
                else:
                    tags.pop(led, None)
                with open(MSME_TAGS, "w", encoding="utf-8") as f:
                    json.dump(tags, f, ensure_ascii=False, indent=1)
            return self._send(200, {"ok": True, "tags": tags})
        if u.path == "/api/msme/refresh":
            if CFG.get("data_source") == "zoho":
                return self._send(200, {"ok": False, "error": "Zoho Books is the active source - MSME details cannot be read from Tally. Mark suppliers on the Suppliers tab."})
            key = re.sub(r"[^A-Za-z0-9_\-]", "", body.get("key", ""))
            p = os.path.join(CACHE, key + ".json.gz")
            if not key or not os.path.exists(p):
                return self._send(200, {"ok": False, "error": "Dataset not found"})
            with LOCK:
                if PROGRESS["busy"]:
                    return self._send(200, {"ok": False, "error": "Another load is running."})
                PROGRESS.update({"busy": True, "pct": 0, "log": [], "message": "Reading MSME details ..."})
            try:
                with gzip.open(p, "rb") as f:
                    data = json.loads(f.read().decode("utf-8"))
                cred = set()
                gp = {g["name"]: g.get("parent") for g in data.get("groups", [])}
                for l in data.get("ledgers", []):
                    g, k = l.get("parent"), 0
                    while g and k < 20:
                        if g == "Sundry Creditors":
                            cred.add(l["name"])
                            break
                        g, k = gp.get(g), k + 1
                data["msme"], data["msmeNote"] = read_msme(CFG, data["company"], sorted(cred))
                cache_save(data)
                return self._send(200, {"ok": True, "count": len(data["msme"]), "note": data["msmeNote"]})
            except Exception as e:  # noqa
                traceback.print_exc()
                return self._send(200, {"ok": False, "error": str(e)})
            finally:
                with LOCK:
                    PROGRESS["busy"] = False
        if u.path == "/api/source":
            src = "zoho" if body.get("source") == "zoho" else "tally"
            if src == "zoho" and not zoho_load().get("refresh_token"):
                return self._send(200, {"ok": False, "error": "Connect Zoho Books first."})
            CFG["data_source"] = src
            save_config(CFG)
            return self._send(200, {"ok": True, "source": src})
        if u.path == "/api/zoho/connect":
            try:
                if not all(str(body.get(k) or "").strip() for k in ("client_id", "client_secret", "code")):
                    raise ZohoError("Fill in Client ID, Client Secret and the code.")
                z = zoho_connect(str(body.get("dc") or "in"), body["client_id"], body["client_secret"], body["code"])
                orgs, err = zoho_orgs(z)
                z["orgs"] = orgs
                if str(body.get("org_id") or "").strip():
                    z["org_id"] = str(body["org_id"]).strip()
                elif len(orgs) == 1:
                    z["org_id"] = orgs[0]["id"]
                for o in orgs:
                    if o["id"] == z.get("org_id"):
                        z["org_name"], z["booksFrom"] = o["name"], o.get("booksFrom", "")
                zoho_save(z)
                CFG["data_source"] = "zoho"
                save_config(CFG)
                return self._send(200, {"ok": True, "orgs": orgs, "org_id": z.get("org_id", ""), "orgNote": err})
            except TallyError as e:
                return self._send(200, {"ok": False, "error": str(e)})
        if u.path == "/api/zoho/org":
            z = zoho_load()
            z["org_id"] = re.sub(r"[^0-9]", "", str(body.get("org_id") or ""))
            z["org_name"] = str(body.get("org_name") or "")[:120] or next((o["name"] for o in z.get("orgs", []) if o["id"] == z["org_id"]), "")
            zoho_save(z)
            return self._send(200, {"ok": True})
        if u.path == "/api/zoho/disconnect":
            z = zoho_load()
            if z.get("refresh_token"):
                try:
                    _zoho_http(zoho_accounts_url(z) + "/oauth/v2/token/revoke?" + urllib.parse.urlencode({"token": z["refresh_token"]}), "POST", timeout=20)
                except TallyError:
                    pass
            try:
                os.remove(ZOHO_PATH)
            except OSError:
                pass
            ZOHO_TOKEN.update({"access": "", "exp": 0.0})
            CFG["data_source"] = "tally"
            save_config(CFG)
            return self._send(200, {"ok": True})
        if u.path == "/api/load":
            with LOCK:
                if PROGRESS["busy"]:
                    return self._send(409, {"ok": False, "error": "Another load is already running."})
                PROGRESS.update({"busy": True, "pct": 0, "log": [], "message": "Starting ..."})
            try:
                if body.get("demo"):
                    set_progress("Generating sample data ...", 30)
                    data = demo_dataset()
                elif body.get("source") == "zoho":
                    d1 = dt.date.fromisoformat(body["from"])
                    d2 = dt.date.fromisoformat(body["to"])
                    if d2 < d1:
                        raise TallyError("'To' date is before 'From' date.")
                    data = load_from_zoho(CFG, d1, d2, bool(body.get("full")))
                elif CFG.get("data_source") == "zoho":
                    raise TallyError("Zoho Books is the active source, so Tally is not contacted. Switch to Tally on the Load / Refresh data screen first.")
                else:
                    company = (body.get("company") or "").strip()
                    d1 = dt.date.fromisoformat(body["from"])
                    d2 = dt.date.fromisoformat(body["to"])
                    if d2 < d1:
                        raise TallyError("'To' date is before 'From' date.")
                    if body.get("refetchKey"):
                        data = refetch_period(CFG, re.sub(r"[^A-Za-z0-9_\-]", "", body["refetchKey"]), d1, d2)
                    else:
                        data = load_from_tally(CFG, company, d1, d2, bool(body.get("skipBalances")))
                meta = cache_save(data)
                set_progress("Done - %d vouchers, %d ledgers." % (meta["vouchers"], meta["ledgers"]), 100)
                return self._send(200, {"ok": True, "meta": meta})
            except (TallyError, KeyError, ValueError) as e:
                set_progress("Failed: %s" % e)
                return self._send(200, {"ok": False, "error": str(e)})
            except Exception as e:  # noqa
                traceback.print_exc()
                set_progress("Failed: %s" % e)
                return self._send(200, {"ok": False, "error": "Unexpected error: %s" % e})
            finally:
                with LOCK:
                    PROGRESS["busy"] = False
                    log = list(PROGRESS["log"])
                try:   # keep the last load's log so problems can be diagnosed afterwards
                    with open(os.path.join(CACHE, "last_load_log.txt"), "w", encoding="utf-8") as f:
                        f.write("\n".join(log))
                except OSError:
                    pass
        return self._send(404, {"error": "Not found"})


def lan_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:  # noqa
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except Exception:  # noqa
        pass
    return sorted(i for i in ips if not i.startswith("127."))


CFG = load_config()
if "data_source" not in json.load(open(CONFIG_PATH, encoding="utf-8")) if os.path.exists(CONFIG_PATH) else {}:
    CFG["data_source"] = "zoho" if zoho_load().get("refresh_token") else "tally"   # first start after the Zoho update

if __name__ == "__main__":
    os.makedirs(CACHE, exist_ok=True)
    if not os.path.exists(CONFIG_PATH):
        save_config(CFG)
    if "--demo-only" in sys.argv:
        cache_save(demo_dataset())
    host, port = CFG["listen_host"], int(CFG["listen_port"])
    srv = None
    if host in ("0.0.0.0", "", "::") and socket.has_ipv6:
        # listen on IPv4 and IPv6 together so http://localhost is instant on Windows (it tries ::1 first)
        class DualStackServer(ThreadingHTTPServer):
            address_family = socket.AF_INET6

            def server_bind(self):
                try:
                    self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
                except (AttributeError, OSError):
                    pass
                super().server_bind()
        try:
            srv = DualStackServer(("::", port), Handler)
        except OSError:
            srv = None
    if srv is None:
        srv = ThreadingHTTPServer((host, port), Handler)
    print("=" * 64)
    print(" Tally Insight is running")
    print("   On this PC : http://localhost:%d" % port)
    for ip in lan_ips():
        print("   On the LAN : http://%s:%d" % (ip, port))
    print("   Tally      : http://%s:%s" % (CFG["tally_host"], CFG["tally_port"]))
    print(" Keep this window open. Press Ctrl+C to stop.")
    print("=" * 64)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")

"""Read-only Tally Prime XML client (same requests as the workbook macro)."""
import re, urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
import scan

class TallyError(Exception):
    pass

class Tally:
    def __init__(self, host="localhost", port=9000, timeout=90):
        self.url = f"http://{host}:{int(port)}"
        self.timeout = timeout
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _vouchers(self, company, frm, to):
        return self._collection("Voucher", "DATE,NARRATION,VOUCHERTYPENAME,VOUCHERNUMBER,ISCANCELLED,ISOPTIONAL,ALLLEDGERENTRIES.LIST,LEDGERENTRIES.LIST,ALLINVENTORYENTRIES.LIST,INVENTORYENTRIES.LIST",
                                company, frm, to, raw=True)

    def _collection(self, typ, fields, company=None, frm=None, to=None, raw=False):
        sv = "<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>"
        if company: sv += f"<SVCURRENTCOMPANY>{escape(company)}</SVCURRENTCOMPANY>"
        if frm: sv += f'<SVFROMDATE TYPE="Date">{frm}</SVFROMDATE>'
        if to: sv += f'<SVTODATE TYPE="Date">{to}</SVTODATE>'
        body = ("<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST>"
                "<TYPE>Collection</TYPE><ID>NCEC</ID></HEADER><BODY><DESC><STATICVARIABLES>" + sv +
                '</STATICVARIABLES><TDL><TDLMESSAGE><COLLECTION NAME="NCEC" ISMODIFY="No">'
                f"<TYPE>{typ}</TYPE><FETCH>{fields}</FETCH></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>")
        req = urllib.request.Request(self.url, data=body.encode("utf-8"),
                                     headers={"Content-Type": "text/xml;charset=utf-8"})
        try:
            with self.opener.open(req, timeout=max(self.timeout, 300) if raw else self.timeout) as r:
                reply = r.read()
        except Exception as e:
            raise TallyError(f"Cannot reach Tally at {self.url}. Open TallyPrime, load the company and set "
                             f"F1 > Settings > Connectivity: acts as 'Both', port 9000.\n({e})")
        return self._parse(reply, typ, raw)

    @staticmethod
    def _parse(raw, typ, elements=False):
        if raw[:2] in (b"\xff\xfe", b"\xfe\xff"): text = raw.decode("utf-16")
        else:
            try: text = raw.decode("utf-8-sig")
            except UnicodeDecodeError: text = raw.decode("cp1252", "replace")
        text = re.sub(r"&#(?:x0*(?:[0-8BbCcEeFf]|1[0-9A-Fa-f])|0*(?:[0-8]|1[124-9]|2[0-9]|3[01]));", "", text)
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
        text = re.sub(r"<(/?)(\w+):", r"<\1\2_", text)      # UDF namespace prefixes
        try: root = ET.fromstring(text)
        except ET.ParseError as e: raise TallyError(f"Tally sent an unreadable reply: {e}")
        err = root.findtext(".//LINEERROR")
        if err: raise TallyError("Tally: " + err)
        tag = typ.upper().replace(" ", "")
        if elements: return list(root.iter(tag))
        out = []
        for el in root.iter(tag):
            name = el.get("NAME") or (el.findtext("NAME") or "")
            if not name.strip(): continue
            rec = {c.tag: (c.text or "").strip() for c in el}
            rec["NAME"] = name.strip()
            out.append(rec)
        return out

    @staticmethod
    def amount(txt):
        """Tally: credit positive, debit negative -> returns Debit positive."""
        if not txt: return 0.0
        t = txt.upper().replace(",", "")
        if "=" in t: t = t.split("=")[-1]          # forex: use base-currency value
        m = re.findall(r"-?\d+(?:\.\d+)?", t)
        if not m: return 0.0
        v = float(m[-1])
        if "DR" in t: return abs(v)
        if "CR" in t: return -abs(v)
        return -v

    def companies(self):
        return [r["NAME"] for r in self._collection("Company", "NAME")]

    def snapshot(self, company, fy_start, with_py, with_moves=True):
        frm, to = f"{fy_start}0401", f"{fy_start+1}0331"
        groups = {r["NAME"].upper(): r.get("PARENT", "") for r in self._collection("Group", "NAME,PARENT", company)}
        leds = self._collection("Ledger", "NAME,PARENT,OPENINGBALANCE,CLOSINGBALANCE,GSTREGISTRATIONTYPE,PARTYGSTIN", company, frm, to)
        if not leds: raise TallyError("Tally returned no ledgers. Check that the company is open.")

        def chain(g):
            out = []
            while g and g not in out and len(out) < 25:
                out.append(g); g = groups.get(g.upper(), "")
            return out

        ledgers = {}
        for r in leds:
            p = r.get("PARENT", "").strip() or "Primary"
            ledgers[r["NAME"]] = {"group": p, "chain": chain(p), "open": self.amount(r.get("OPENINGBALANCE")),
                                  "cy": self.amount(r.get("CLOSINGBALANCE")), "in_tally": True,
                                  "gst": r.get("GSTREGISTRATIONTYPE", "") or ("Regular" if r.get("PARTYGSTIN") else "")}
        def is_stock(n):
            return any("STOCK-IN-HAND" in g.upper() for g in ledgers.get(n, {}).get("chain", []))

        def is_pl(n):
            return n.lower().replace("&", "and") == "profit and loss a/c"

        def pl_account(opening, closing):
            """Tally reports 'Profit & Loss A/c' net of the current profit, so a journal moving the
            profit to capital is hidden there and the profit gets counted twice. Rebuild the ledger's
            own balance from double entry: its movement = minus the movement of all other ledgers."""
            name = next((n for n in closing if is_pl(n)), "Profit & Loss A/c")
            moved = sum(closing[n] - opening.get(n, 0.0) for n in closing if n != name and not is_stock(n))
            return name, round(opening.get(name, 0.0) - moved, 2)

        name, bal = pl_account({n: L["open"] for n, L in ledgers.items()}, {n: L["cy"] for n, L in ledgers.items()})
        ledgers.setdefault(name, {"group": "Primary", "chain": ["Primary"], "open": 0.0, "cy": 0.0, "in_tally": True})
        ledgers[name]["cy"] = bal

        py, py_open = None, {}
        if with_py:
            pf, pt = f"{fy_start-1}0401", f"{fy_start}0331"
            rows = self._collection("Ledger", "NAME,OPENINGBALANCE,CLOSINGBALANCE", company, pf, pt)
            py = {r["NAME"]: self.amount(r.get("CLOSINGBALANCE")) for r in rows}
            py_open = {r["NAME"]: self.amount(r.get("OPENINGBALANCE")) for r in rows}
            if py:
                name, bal = pl_account({r["NAME"]: self.amount(r.get("OPENINGBALANCE")) for r in rows}, py)
                py[name] = bal

        def stock(f, t):
            items = self._collection("Stock Item", "NAME,OPENINGVALUE,CLOSINGVALUE", company, f, t)
            o = abs(sum(self.amount(r.get("OPENINGVALUE")) for r in items))
            c = abs(sum(self.amount(r.get("CLOSINGVALUE")) for r in items))
            if not o and not c:      # accounts-only company: balances sit in Stock-in-hand ledgers
                sl = [r["NAME"] for r in leds if any("STOCK-IN-HAND" in g.upper() for g in chain(r.get("PARENT", "")))]
                if sl:
                    rows = self._collection("Ledger", "NAME,OPENINGBALANCE,CLOSINGBALANCE", company, f, t)
                    o = sum(self.amount(r.get("OPENINGBALANCE")) for r in rows if r["NAME"] in sl)
                    c = sum(self.amount(r.get("CLOSINGBALANCE")) for r in rows if r["NAME"] in sl)
            return o, c

        o, c = stock(frm, to)
        st = {"open": o, "close": c, "py_open": 0.0, "py_close": 0.0}
        if with_py:
            st["py_open"], st["py_close"] = stock(f"{fy_start-1}0401", f"{fy_start}0331")
        moves = scan_data = None
        if with_moves:
            try:
                rows = self._vouchers(company, frm, to)
                scan_data = scan.scan(rows, ledgers, frm, to, self.amount)
                caps = [n for n, L in ledgers.items() if not is_pl(n) and any("CAPITAL ACCOUNT" in g.upper() for g in L["chain"])]
                if caps: moves = self.capital_moves(rows, frm, to, caps)
            except TallyError:
                moves = scan_data = None      # statements still load; tax audit shows "not checked"
        return {"ledgers": ledgers, "py": py, "stock": st, "py_open": py_open, "moves": moves, "scan": scan_data}

    def capital_moves(self, rows, frm, to, names):
        """Year's credits and debits of each capital ledger, and the part that is a profit transfer."""
        mv = {n: {"cr": 0.0, "dr": 0.0, "share": 0.0} for n in names}
        for v in rows:
            if (v.findtext("ISCANCELLED") or "").strip() == "Yes" or (v.findtext("ISOPTIONAL") or "").strip() == "Yes": continue
            day = (v.findtext("DATE") or "").strip()
            if day and not frm <= day <= to: continue
            pairs = scan.entries(v, self.amount)
            transfer = (any(n.lower().replace("&", "and") == "profit and loss a/c" for n, _ in pairs)
                        or bool(re.search(r"(profit|loss).*transfer|share of (profit|loss)", v.findtext("NARRATION") or "", re.I)))
            for n, a in pairs:
                if n not in mv or not a: continue
                mv[n]["dr" if a > 0 else "cr"] += abs(a)
                if transfer: mv[n]["share"] -= a
        return {n: {k: round(x, 2) for k, x in m.items()} for n, m in mv.items()}

def apply_snapshot(d, snap):
    """Merge Tally data into the client file; returns True when anything changed."""
    before = (d["ledgers"], d["py"], d["tally_stock"], d.get("py_open", {}), d.get("moves", {}), d.get("scan", {}))
    if snap["py"] is not None and not any(
            abs(v) > 0.005 and re.search(r"SALES|PURCHASE|EXPENSE|INCOME", " ".join(snap["ledgers"].get(n, {}).get("chain", [])).upper())
            for n, v in snap["py"].items()):
        # Tally holds no previous-year income or expense: keep the figures already in the client file
        kept = {k: d["tally_stock"].get(k, 0.0) for k in ("py_open", "py_close")}
        snap = {**snap, "py": None, "stock": {**snap["stock"], **kept}}
    new = dict(snap["ledgers"])
    for n, v in d["py"].items():      # keep ledgers that only carry a previous-year figure
        if n not in new and v:
            old = d["ledgers"].get(n, {"group": "", "chain": [""]})
            new[n] = {**old, "open": 0.0, "cy": 0.0, "in_tally": False}
    py = snap["py"] if snap["py"] is not None else d["py"]
    py_open = snap.get("py_open") if snap["py"] is not None else d.get("py_open", {})
    moves = snap.get("moves") if snap.get("moves") is not None else d.get("moves", {})
    sc = snap.get("scan") if snap.get("scan") is not None else d.get("scan", {})
    changed = (new, py, snap["stock"], py_open, moves, sc) != before
    d["scan"] = sc
    d["ledgers"], d["py"], d["tally_stock"], d["py_open"], d["moves"] = new, py, snap["stock"], py_open, moves
    return changed

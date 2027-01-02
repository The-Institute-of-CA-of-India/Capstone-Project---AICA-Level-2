"""Read purchase and sales vouchers from TallyPrime (XML over its local port).

Works on ordinary vouchers. Tax ledgers are recognised from the ledger master (duty
head) or the ledger name, so rate-wise ledgers such as "Input CGST 9%" work. What Tally
cannot tell (for example 17(5) blocking) is assumed and listed for review.

An optional narration line overrides the reading for a voucher:
    IDS;T=0;D=0;C=0;H=64029990;R=18;PC=;BL=No;EL=Yes;AMT=18450   (purchases)
    IDS;O=0;D=0;H=64029990;R=5                                   (sales)"""
import re
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import ids_engine as eng

URL = "http://localhost:9000"
TAXES = ("IGST", "CGST", "SGST")
SLABS = (0.1, 0.25, 1, 1.5, 3, 5, 6, 7.5, 12, 18, 28, 40)
VOUCHER_FIELDS = ("DATE,VOUCHERTYPENAME,VOUCHERNUMBER,REFERENCE,REFERENCEDATE,PARTYLEDGERNAME,"
                  "PARTYGSTIN,NARRATION,ISCANCELLED,ISOPTIONAL,ALLLEDGERENTRIES.LIST,"
                  "LEDGERENTRIES.LIST,ALLINVENTORYENTRIES.LIST")
MASTERS = (("Ledger", "NAME,PARENT,TAXTYPE,GSTDUTYHEAD,PARTYGSTIN,LEDGSTREGDETAILS,GSTDETAILS,"
                      "HSNDETAILS"), ("Group", "NAME,PARENT"), ("VoucherType", "NAME,PARENT"),
           ("StockItem", "NAME,PARENT,HSNDETAILS,GSTDETAILS"),
           ("StockGroup", "NAME,PARENT,HSNDETAILS"))


def request_xml(company, from_date, to_date, kind="Voucher", fields=VOUCHER_FIELDS):
    firm = f"<SVCURRENTCOMPANY>{escape(company)}</SVCURRENTCOMPANY>" if company else ""
    return ("<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST>"
            "<TYPE>Collection</TYPE><ID>IDSData</ID></HEADER><BODY><DESC><STATICVARIABLES>"
            f"<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>{firm}"
            f'<SVFROMDATE TYPE="Date">{from_date}</SVFROMDATE>'
            f'<SVTODATE TYPE="Date">{to_date}</SVTODATE></STATICVARIABLES><TDL><TDLMESSAGE>'
            f'<COLLECTION NAME="IDSData" ISMODIFY="No"><TYPE>{kind}</TYPE>'
            f"<FETCH>{fields}</FETCH></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>")


def post(body, url=URL):
    req = urllib.request.Request(url, data=body.encode("utf-8"),
                                 headers={"Content-Type": "text/xml;charset=utf-8"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never via a proxy
    try:
        with opener.open(req, timeout=180) as reply:
            raw = reply.read()
    except OSError as e:
        raise ValueError("Tally did not answer on port 9000. Open TallyPrime with the company "
                         f"loaded and enable it as a server (F1 > Settings > Connectivity). ({e})")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", errors="replace")


def fetch(company, from_date, to_date, url=URL):
    """Return the voucher XML and the list of master XMLs."""
    vouchers = post(request_xml(company, from_date, to_date), url)
    masters = [post(request_xml(company, from_date, to_date, kind, fields), url)
               for kind, fields in MASTERS]
    return vouchers, masters


def clean(xml):
    """Tally can emit control-character references that are not legal XML."""
    def keep(m):
        n = int(m.group(1)[1:], 16) if m.group(1).startswith("x") else int(m.group(1))
        return m.group(0) if n in (9, 10, 13) or n >= 32 else ""
    xml = re.sub(r"&#(x[0-9a-fA-F]+|[0-9]+);", keep, xml)
    xml = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", xml)
    return re.sub(r"(</?)UDF:", r"\1", xml)


def day(value):
    v = (value or "").strip()
    return f"{v[6:8]}-{v[4:6]}-{v[:4]}" if len(v) == 8 else ""


def root_of(xml):
    try:
        return ET.fromstring(clean(xml))
    except ET.ParseError as e:
        raise ValueError(f"Tally sent a reply that could not be read. ({e})")


def text_of(node, tag):
    return (node.findtext(tag) or "").strip()


class Books:
    """Ledger, group and voucher type masters."""

    def __init__(self, master_xml=()):
        self.ledgers, self.groups, self.types = {}, {}, {}
        self.items, self.item_groups = {}, {}
        for xml in master_xml:
            root = root_of(xml)
            for m in root.iter("LEDGER"):
                if m.get("NAME"):
                    gstin = text_of(m, "PARTYGSTIN") or next(
                        (x.text.strip() for x in m.iter("GSTIN") if x.text and x.text.strip()), "")
                    hsn = next((x.text.strip() for x in m.iter("HSNCODE")
                                if x.text and x.text.strip()), "")
                    self.ledgers[m.get("NAME")] = dict(
                        parent=text_of(m, "PARENT"), taxtype=text_of(m, "TAXTYPE"),
                        duty=text_of(m, "GSTDUTYHEAD"), gstin=gstin.upper(), hsn=hsn)
            for tag, store in (("STOCKITEM", self.items), ("STOCKGROUP", self.item_groups)):
                for m in root.iter(tag):
                    if m.get("NAME"):
                        codes = [x.text.strip() for x in m.iter("HSNCODE")
                                 if x.text and x.text.strip()]
                        store[m.get("NAME")] = (text_of(m, "PARENT"), codes[-1] if codes else "")
            for tag, store in (("GROUP", self.groups), ("VOUCHERTYPE", self.types)):
                for m in root.iter(tag):
                    if m.get("NAME"):
                        store[m.get("NAME")] = text_of(m, "PARENT")

    def item_hsn(self, item):
        """HSN of a stock item, or of the stock group it sits in."""
        parent, hsn = self.items.get(item, ("", ""))
        seen = set()
        while not hsn and parent in self.item_groups and parent not in seen:
            seen.add(parent)
            parent, hsn = self.item_groups[parent]
        return hsn

    def under(self, ledger, *names):
        group, seen = self.ledgers.get(ledger, {}).get("parent", ""), set()
        while group and group not in seen:
            if group in names:
                return True
            seen.add(group)
            group = self.groups.get(group, "")
        return False

    def base_type(self, name):
        known = ("Purchase", "Sales", "Debit Note", "Credit Note", "Journal", "Payment",
                 "Receipt", "Contra")
        seen = set()
        while name not in known and name in self.types and name not in seen:
            seen.add(name)
            name = self.types[name]
        return name

    def tax_head(self, ledger):
        """IGST, CGST, SGST or CESS for a GST tax ledger, otherwise None."""
        if self.under(ledger, "Purchase Accounts", "Sales Accounts", "Direct Expenses",
                      "Indirect Expenses", "Fixed Assets", "Sundry Creditors", "Sundry Debtors"):
            return None
        m = self.ledgers.get(ledger, {})
        for source in (m.get("duty", ""), ledger):
            t = source.upper()
            for head, words in (("IGST", ("IGST", "INTEGRATED")), ("CGST", ("CGST", "CENTRAL TAX")),
                                ("SGST", ("SGST", "UTGST", "STATE TAX")), ("CESS", ("CESS",))):
                if any(w in t for w in words):
                    return head
        return None


def name_rate(ledger):
    """Rate written in a ledger name such as 'Input CGST @ 9%', else None."""
    m = re.search(r"(\d{1,2}(?:\.\d+)?)\s*%", ledger) or re.search(r"@\s*(\d{1,2}(?:\.\d+)?)", ledger)
    return float(m.group(1)) if m else None


def lines_of(v):
    """Accounting lines of a voucher as (ledger, amount). Debits are negative."""
    def read(entries):
        out = []
        for e in entries:
            name, amount = text_of(e, "LEDGERNAME"), eng.num(e.findtext("AMOUNT"))
            if name and amount == amount:
                out.append((name, amount, ""))
        return out

    out = read(v.findall("ALLLEDGERENTRIES.LIST"))     # includes the item allocations
    if not out:
        out = read(v.findall("LEDGERENTRIES.LIST")) + read(
            e for item in v.findall("ALLINVENTORYENTRIES.LIST")
            for e in item.findall("ACCOUNTINGALLOCATIONS.LIST"))
    return out


def item_values(v, books):
    """Value of the stock items of a voucher by HSN code."""
    out = {}
    for item in v.findall("ALLINVENTORYENTRIES.LIST"):
        amount = eng.num(item.findtext("AMOUNT"))
        name = text_of(item, "STOCKITEMNAME")
        if name and amount == amount:
            hsn = text_of(item, "GSTHSNNAME") or books.item_hsn(name)
            out[hsn] = out.get(hsn, 0.0) + abs(amount)
    return out


def share(record, parts):
    """Split one tax-rate line into one line per HSN, in proportion to item value."""
    total = sum(parts.values())
    keys = sorted(parts, key=parts.get, reverse=True)
    out, used = [], {}
    for n, hsn in enumerate(keys):
        rec = dict(record, **{"HSN/SAC": hsn})
        for f in ("Taxable value", "IGST", "CGST", "SGST", "Cess", "Total tax", eng.AMT):
            if rec.get(f) not in (None, ""):
                part = (eng.r2(record[f] - used.get(f, 0.0)) if n == len(keys) - 1
                        else eng.r2(record[f] * parts[hsn] / total))
                used[f] = used.get(f, 0.0) + part
                rec[f] = part
        out.append(rec)
    return out


def split_by_rate(tax_lines, value):
    """[(total rate, taxable, {head: tax}), ...] and a remark (blank when clean)."""
    taxes = dict.fromkeys(TAXES, 0.0)
    for name, amount, head in tax_lines:
        taxes[head] += abs(amount)
    total = sum(taxes.values())
    tolerance = max(2.0, value * 0.005)
    rates = [name_rate(name) for name, _, _ in tax_lines]
    if tax_lines and all(r for r in rates):
        for factor in (2, 1):                 # "CGST 9%" means 18% in all
            groups = {}
            for (name, amount, head), rate in zip(tax_lines, rates):
                full = rate if head == "IGST" else rate * factor
                g = groups.setdefault(full, dict.fromkeys(TAXES, 0.0))
                g[head] += abs(amount)
            split = [(r, eng.r2(sum(g.values()) * 100 / r), g) for r, g in sorted(groups.items())]
            covered = sum(t for _, t, _ in split)
            if covered <= value + tolerance:
                left = value - covered
                if abs(left) <= tolerance:
                    if len(split) == 1:
                        split = [(split[0][0], eng.r2(value), split[0][2])]
                    return split, ""
                return split, f"Rs. {left:,.2f} of the value carries no tax in this voucher"
    blended = total * 100 / value if value else 0
    near = [s for s in SLABS if abs(blended - s) <= 0.05]
    if near:
        return [(near[0], eng.r2(value), taxes)], ""
    return ([("", eng.r2(value), taxes)],
            "Tax does not fit one rate: split this voucher into rate-wise lines")


def read_untagged(v, books, me, base):
    """Return (sheet, records, remarks) for an ordinary voucher, or (None, [], reason)."""
    lines = lines_of(v)
    party = text_of(v, "PARTYLEDGERNAME")
    if not any(n == party for n, _, _ in lines):
        party = ""
    if not party:
        for groups in (("Sundry Creditors", "Sundry Debtors"), ("Cash-in-Hand", "Bank Accounts",
                                                              "Bank OD A/c")):
            found = [(abs(a), n) for n, a, _ in lines if books.under(n, *groups)]
            if found:
                party = max(found)[1]
                break
    heads = {n: books.tax_head(n) for n, _, _ in lines}
    if not any(heads.values()):
        return None, [], ""                       # no GST in this voucher
    if not party:
        return None, [], "Has GST but no party, cash or bank ledger"
    sign = sum(a for n, a, _ in lines if n == party) >= 0      # True when the party is credited
    opposite = [(n, a, h) for n, a, h in lines if n != party and (a >= 0) != sign]
    same = [(n, a) for n, a, _ in lines if n != party and (a >= 0) == sign]
    tax = [(n, a, heads[n]) for n, a, _ in opposite if heads[n] in TAXES]
    liability = [n for n, a in same if heads[n] in TAXES]
    values = [(n, a, h) for n, a, h in opposite if not heads[n] and "round" not in n.lower()]
    value = sum(abs(a) for _, a, _ in values) - sum(abs(a) for n, a in same
                                                    if not heads[n] and "discount" in n.lower())
    if not tax or value <= 0:
        return None, [], ""                       # set-off, payment of tax and the like

    if books.under(party, "Sundry Debtors"):
        outward = True
    elif books.under(party, "Sundry Creditors"):
        outward = False
    else:
        outward = base in ("Sales", "Credit Note", "Receipt")
    increases = all(a < 0 for _, a, _ in tax) if not outward else all(a >= 0 for _, a, _ in tax)
    if not increases:
        doc = "Credit Note"
    elif base in ("Debit Note", "Credit Note"):
        doc = "Debit Note"
    else:
        doc = eng.DOC_TYPES[0]

    master = books.ledgers.get(party, {})
    gstin = text_of(v, "PARTYGSTIN").upper() or master.get("gstin", "")
    main = max(values, key=lambda x: abs(x[1]))
    parts = {h: a for h, a in item_values(v, books).items() if a}
    ledger_hsn = books.ledgers.get(main[0], {}).get("hsn", "")
    hsn = max(parts, key=parts.get) if parts else ""
    hsn = hsn or ledger_hsn
    split, remark = split_by_rate(tax, value)
    remarks = [remark] if remark else []
    if not hsn:
        remarks.append("HSN/SAC not found: add it (it can be set in the ledger or item master)")
    elif "" in parts:
        remarks.append("Some items have no HSN in Tally: add it in the item master")
    if len(parts) > 1 and len(split) > 1:
        remarks.append("Items with different HSN codes: check the HSN on each line")
    number = text_of(v, "REFERENCE")
    if not number:
        number = text_of(v, "VOUCHERNUMBER")
        if not outward:
            remarks.append("Supplier invoice number missing: voucher number used")
    cess = sum(abs(a) for n, a, _ in opposite if heads[n] == "CESS")
    booked = day(text_of(v, "DATE"))

    records = []
    for k, (rate, taxable, taxes) in enumerate(split):
        rec = {"Document type": doc, "Document no": number,
               "Document date": day(text_of(v, "REFERENCEDATE") or text_of(v, "DATE")),
               "HSN/SAC": hsn, "Tax rate": rate, "Taxable value": taxable}
        rec.update({h: eng.r2(a) if a else "" for h, a in taxes.items()})
        rec["Cess"] = eng.r2(cess) if cess and k == 0 else ""
        if outward:
            total = value + sum(abs(a) for _, a, _ in tax)
            rec["Outward type"] = ("B2B" if gstin else
                                   "B2C-Large" if taxes["IGST"] and total > 100000 else "B2C-Small")
        else:
            if liability:
                kind = eng.INWARD_TYPES[2 if gstin else 3]
            else:
                kind = eng.INWARD_TYPES[0]
            if books.under(main[0], "Fixed Assets"):
                category = eng.CATEGORIES[2]
            elif books.under(main[0], "Direct Expenses", "Indirect Expenses"):
                category = eng.CATEGORIES[1]
            else:
                category = eng.CATEGORIES[0]
            all_tax = eng.r2(sum(taxes.values()) + (cess if k == 0 else 0))
            no_2b = kind in eng.NO_2B_TYPES
            rec.update({"Type of inward supply": kind,
                        "Supplier GSTIN": me if kind in eng.OWN_GSTIN_TYPES else gstin,
                        "Supplier name": party, "Port code": "", "Category": category,
                        "Total tax": all_tax, eng.BL: "No", eng.EFI: "Yes", eng.AMT: all_tax,
                        eng.P2: "" if no_2b else booked[3:], "ITC availed date": booked})
        records.append(rec)
    if len(records) == 1 and len(parts) > 1:
        records = share(records[0], {h or ledger_hsn: a for h, a in parts.items()})
    if not outward:
        if not gstin and not liability:
            remarks.append("Supplier GSTIN missing (or an import: change the type of supply)")
        if records[0]["Category"] != eng.CATEGORIES[0]:
            remarks.append(f"Treated as {records[0]['Category']} from the ledger group: confirm")
    return "Sales" if outward else "Purchases", records, "; ".join(remarks)


def read_tagged(v, books, me, tag):
    """A voucher carrying the IDS narration line."""
    party = text_of(v, "PARTYLEDGERNAME")
    lines = [(n, a) for n, a, _ in lines_of(v) if n != party]
    sign = sum(a for n, a, _ in lines_of(v) if n == party) >= 0
    tax, value = dict.fromkeys(TAXES, 0.0), 0.0
    for name, amount in lines:
        head = books.tax_head(name)
        if (amount >= 0) == sign:                  # reverse charge liability, discounts
            continue
        if head in TAXES:
            tax[head] += abs(amount)
        elif not head:
            value += abs(amount)
    doc = eng.DOC_TYPES[int(tag["D"])]
    rec = {"Document type": doc,
           "Document no": text_of(v, "REFERENCE") or text_of(v, "VOUCHERNUMBER"),
           "Document date": day(text_of(v, "REFERENCEDATE") or text_of(v, "DATE")),
           "HSN/SAC": tag.get("H", ""), "Tax rate": eng.num(tag["R"]) if tag.get("R") else "",
           "Taxable value": eng.r2(value)}
    rec.update({h: eng.r2(a) if a else "" for h, a in tax.items()})
    rec["Cess"] = ""
    if "T" not in tag:
        rec["Outward type"] = eng.OUTWARD_TYPES[int(tag["O"])]
        return "Sales", [rec], ""
    kind = eng.INWARD_TYPES[int(tag["T"])]
    booked = day(text_of(v, "DATE"))
    no_2b = kind in eng.NO_2B_TYPES      # these never appear in GSTR-2B
    rec.update({"Type of inward supply": kind,
                "Supplier GSTIN": me if kind in eng.OWN_GSTIN_TYPES
                else text_of(v, "PARTYGSTIN").upper(),
                "Supplier name": party, "Port code": tag.get("PC", ""),
                "Category": eng.CATEGORIES[int(tag["C"])],
                "Total tax": eng.r2(sum(tax.values())),
                eng.BL: tag.get("BL", ""), eng.EFI: tag.get("EL", ""),
                eng.AMT: eng.num(tag["AMT"]) if tag.get("AMT") else "",
                # Tally has no 2B period, so the month of booking is taken.
                eng.P2: "" if no_2b else booked[3:], "ITC availed date": booked})
    return "Purchases", [rec], ""


def parse(xml, me, masters=()):
    """Return purchases, sales, review notes and the number of vouchers without GST."""
    me = me.strip().upper()
    books, root = Books(masters), root_of(xml)
    out = {"Purchases": [], "Sales": []}
    notes, skipped = [], 0
    for v in root.iter("VOUCHER"):
        if len(v) == 0:
            continue
        if "Yes" in (text_of(v, "ISCANCELLED"), text_of(v, "ISOPTIONAL")):
            continue
        base = books.base_type(text_of(v, "VOUCHERTYPENAME"))
        parts = text_of(v, "NARRATION").split(";")
        tag = dict(p.split("=", 1) for p in parts[1:] if "=" in p)
        number = text_of(v, "REFERENCE") or text_of(v, "VOUCHERNUMBER")
        try:
            if parts[0] == "IDS" and "D" in tag and {"T", "O"} & tag.keys():
                sheet, records, remark = read_tagged(v, books, me, tag)
            elif base == "Contra":
                sheet, records, remark = None, [], ""
            else:
                sheet, records, remark = read_untagged(v, books, me, base)
        except (KeyError, IndexError, ValueError):
            sheet, records, remark = None, [], "Could not be read"
        if not sheet:
            skipped += 1
            if remark:
                notes.append(["Tally", "-", number, "Check", "Not imported: " + remark, 0.0])
            continue
        if remark:
            records[0]["_note"] = remark
        out[sheet].extend(records)
    for sheet, records in out.items():
        records.sort(key=lambda r: (eng.parse_date(r["Document date"]) or eng.parse_date("01-01-1900"),
                                    str(r["Document no"])))
        for n, r in enumerate(records, start=2):
            r["_row"] = n
            remark = r.pop("_note", "")
            if remark:
                tax = eng.r2(sum(eng.num(r[h] or 0) for h in TAXES))
                notes.append([sheet, n, r["Document no"], "Check", remark, tax])
    return out["Purchases"], out["Sales"], notes, skipped

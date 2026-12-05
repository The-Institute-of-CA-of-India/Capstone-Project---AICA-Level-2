"""
Converts tabular data (list of dict rows, as read from an uploaded Excel sheet)
into Tally-importable XML for:
  - Sales Register  (Sales vouchers)
  - Purchase Register (Purchase vouchers)
  - Stock Item masters

It also builds a MASTERS file (ledgers, units, stock items) that the vouchers depend on,
so the user can import masters first and the vouchers then import without
"ledger not found" / "stock item not found" / "unit not found" errors.

The caller is expected to have already mapped the user's spreadsheet columns
onto our canonical field names (see auto_map_columns / app.py mapping step).
"""
from __future__ import annotations
from collections import OrderedDict
from .xml_builder import esc, tally_message, envelope, parse_date_to_tally, clean_amount, amt

# Canonical fields we need for a voucher row (item-invoice style)
VOUCHER_FIELDS = [
    "date", "voucher_number", "party_name", "item_name", "hsn_code",
    "quantity", "unit", "rate", "amount", "sales_purchase_ledger",
    "cgst_amount", "sgst_amount", "igst_amount", "cgst_ledger", "sgst_ledger",
    "igst_ledger", "narration", "gst_registration_type", "gstin",
]

# Human friendly labels + likely header synonyms used for auto-detection
FIELD_SYNONYMS = {
    "date": ["date", "voucher date", "invoice date", "bill date"],
    "voucher_number": ["voucher no", "voucher number", "invoice no", "invoice number",
                        "bill no", "bill number", "vch no"],
    "party_name": ["party name", "party", "customer name", "supplier name",
                   "vendor name", "ledger name", "customer", "supplier", "party ledger"],
    "item_name": ["item name", "item", "product name", "product", "stock item",
                  "description", "particulars"],
    "hsn_code": ["hsn", "hsn code", "hsn/sac", "sac code", "hsn sac"],
    "quantity": ["qty", "quantity", "qty.", "no of units"],
    "unit": ["unit", "uom", "unit of measure"],
    "rate": ["rate", "price", "unit price", "rate per unit"],
    "amount": ["amount", "taxable amount", "taxable value", "net amount", "total amount",
               "value"],
    "sales_purchase_ledger": ["sales ledger", "purchase ledger", "ledger", "sales account",
                              "purchase account"],
    "cgst_amount": ["cgst", "cgst amount", "cgst amt"],
    "sgst_amount": ["sgst", "sgst amount", "sgst amt", "utgst", "utgst amount"],
    "igst_amount": ["igst", "igst amount", "igst amt"],
    "cgst_ledger": ["cgst ledger"],
    "sgst_ledger": ["sgst ledger"],
    "igst_ledger": ["igst ledger"],
    "narration": ["narration", "remarks", "notes", "description2"],
    "gst_registration_type": ["registration type", "gst registration type"],
    "gstin": ["gstin", "gst no", "gst number", "party gstin"],
    "opening_qty": ["opening qty", "opening quantity", "opening stock qty", "opening balance qty"],
    "opening_rate": ["opening rate", "opening price"],
    "opening_value": ["opening value", "opening amount", "opening stock value"],
}

# Defaults used when a row leaves a field blank. The voucher builder and the
# master collector both use these, so the names they produce always agree.
DEFAULT_PARTY = "Cash"          # built into every Tally company, never created
DEFAULT_ITEM = "Misc Item"
DEFAULT_UNIT = "Nos"
DEFAULT_TAX_LEDGERS = {"cgst": "CGST", "sgst": "SGST", "igst": "IGST"}

# Tally primary groups (present in every company)
PARTY_GROUP = {"Sales": "Sundry Debtors", "Purchase": "Sundry Creditors"}
ACCOUNT_GROUP = {"Sales": "Sales Accounts", "Purchase": "Purchase Accounts"}
TAX_GROUP = "Duties & Taxes"


def normalize_header(h: str) -> str:
    return str(h).strip().lower().replace("_", " ").replace("-", " ")


def auto_map_columns(headers: list[str]) -> dict:
    """Given actual spreadsheet headers, guess the canonical field for each."""
    norm_headers = {normalize_header(h): h for h in headers}
    mapping = {}
    for field, synonyms in FIELD_SYNONYMS.items():
        for syn in synonyms:
            if syn in norm_headers:
                mapping[field] = norm_headers[syn]
                break
    return mapping


# ---------------------------------------------------------------------------
# Shared row handling (used by both voucher and master builders)
# ---------------------------------------------------------------------------

def _qty(q: float) -> str:
    s = f"{q:.3f}".rstrip("0").rstrip(".")
    return s or "0"


def _static(company_name: str) -> dict:
    return {"SVCURRENTCOMPANY": company_name} if company_name else {}


def _line(r: dict, voucher_type: str) -> dict:
    """Normalise one spreadsheet row into the values a voucher inventory line needs."""
    qty = clean_amount(r.get("quantity")) or 1
    rate = clean_amount(r.get("rate"))
    amount = round(clean_amount(r.get("amount")), 2)
    if not amount and rate:
        amount = round(rate * qty, 2)
    if not rate and qty and amount:
        rate = round(amount / qty, 2)
    return {
        "item": str(r.get("item_name") or "").strip() or DEFAULT_ITEM,
        "unit": str(r.get("unit") or "").strip() or DEFAULT_UNIT,
        "qty": qty,
        "rate": round(rate, 2),
        "amount": amount,
        "hsn": str(r.get("hsn_code") or "").strip(),
        "ledger": str(r.get("sales_purchase_ledger") or "").strip() or f"{voucher_type} Account",
        "tax": [
            (str(r.get(f"{k}_ledger") or "").strip() or DEFAULT_TAX_LEDGERS[k],
             round(clean_amount(r.get(f"{k}_amount")), 2))
            for k in ("cgst", "sgst", "igst")
        ],
    }


def _group_vouchers(rows: list[dict]) -> OrderedDict:
    """Rows sharing a voucher number become one voucher with several inventory lines."""
    grouped = OrderedDict()
    for r in rows:
        vn = str(r.get("voucher_number") or "").strip() or f"AUTO-{len(grouped) + 1}"
        grouped.setdefault(vn, []).append(r)
    return grouped


# ---------------------------------------------------------------------------
# Vouchers
# ---------------------------------------------------------------------------

def build_voucher_xml(rows: list[dict], voucher_type: str, company_name: str = "") -> str:
    """
    rows: list of dicts already using canonical field names from VOUCHER_FIELDS.
    voucher_type: 'Sales' or 'Purchase'
    Groups rows that share the same voucher_number into a single voucher with
    multiple inventory entries. Every voucher balances to the paisa.
    """
    assert voucher_type in ("Sales", "Purchase")
    is_sales = voucher_type == "Sales"
    # Tally convention: a POSITIVE AMOUNT is a credit, a NEGATIVE AMOUNT is a debit,
    # and ISDEEMEDPOSITIVE must agree (Yes = debit, No = credit).
    # Sales: sales/tax lines are credits, the party is a debit.
    # Purchase: purchase/tax lines are debits, the supplier is a credit.
    side = 1 if is_sales else -1                 # sign applied to sales/purchase-side entries
    sales_pos = "No" if is_sales else "Yes"      # ISDEEMEDPOSITIVE for sales-side entries
    party_pos = "Yes" if is_sales else "No"      # ISDEEMEDPOSITIVE for the party

    messages = []
    for vn, items in _group_vouchers(rows).items():
        first = items[0]
        vdate = parse_date_to_tally(first.get("date"))
        party = str(first.get("party_name") or "").strip() or DEFAULT_PARTY
        gstin = str(first.get("gstin") or "").strip()
        narration = str(first.get("narration") or "").strip()

        total = 0.0
        taxes: OrderedDict = OrderedDict()       # tax ledger -> amount
        inv_entries = []
        for r in items:
            ln = _line(r, voucher_type)
            total = round(total + ln["amount"], 2)
            qty_str = f"{_qty(ln['qty'])} {ln['unit']}"
            hsn_xml = f"<HSNCODE>{esc(ln['hsn'])}</HSNCODE>" if ln["hsn"] else ""
            inv_entries.append(f"""
            <ALLINVENTORYENTRIES.LIST>
             <STOCKITEMNAME>{esc(ln['item'])}</STOCKITEMNAME>
             <ISDEEMEDPOSITIVE>{sales_pos}</ISDEEMEDPOSITIVE>
             <RATE>{amt(ln['rate'])}/{esc(ln['unit'])}</RATE>
             <AMOUNT>{amt(side * ln['amount'])}</AMOUNT>
             <ACTUALQTY>{esc(qty_str)}</ACTUALQTY>
             <BILLEDQTY>{esc(qty_str)}</BILLEDQTY>
             {hsn_xml}
             <ACCOUNTINGALLOCATIONS.LIST>
              <LEDGERNAME>{esc(ln['ledger'])}</LEDGERNAME>
              <ISDEEMEDPOSITIVE>{sales_pos}</ISDEEMEDPOSITIVE>
              <AMOUNT>{amt(side * ln['amount'])}</AMOUNT>
             </ACCOUNTINGALLOCATIONS.LIST>
            </ALLINVENTORYENTRIES.LIST>""")
            for ledger, value in ln["tax"]:
                if value:
                    taxes[ledger] = round(taxes.get(ledger, 0.0) + value, 2)

        grand = round(total + sum(taxes.values()), 2)

        tax_xml = "".join(f"""
            <LEDGERENTRIES.LIST>
             <LEDGERNAME>{esc(name)}</LEDGERNAME>
             <ISDEEMEDPOSITIVE>{sales_pos}</ISDEEMEDPOSITIVE>
             <AMOUNT>{amt(side * value)}</AMOUNT>
            </LEDGERENTRIES.LIST>""" for name, value in taxes.items())

        gst_xml = f"<LEDGERGSTINNUMBER>{esc(gstin)}</LEDGERGSTINNUMBER>" if gstin else ""
        party_xml = f"""
            <LEDGERENTRIES.LIST>
             <LEDGERNAME>{esc(party)}</LEDGERNAME>
             <ISDEEMEDPOSITIVE>{party_pos}</ISDEEMEDPOSITIVE>
             {gst_xml}
             <AMOUNT>{amt(-side * grand)}</AMOUNT>
            </LEDGERENTRIES.LIST>"""

        voucher_xml = f"""
        <VOUCHER VCHTYPE="{esc(voucher_type)}" ACTION="Create" OBJVIEW="Invoice Voucher View">
         <DATE>{esc(vdate)}</DATE>
         <EFFECTIVEDATE>{esc(vdate)}</EFFECTIVEDATE>
         <VOUCHERTYPENAME>{esc(voucher_type)}</VOUCHERTYPENAME>
         <VOUCHERNUMBER>{esc(vn)}</VOUCHERNUMBER>
         <PARTYLEDGERNAME>{esc(party)}</PARTYLEDGERNAME>
         <PARTYNAME>{esc(party)}</PARTYNAME>
         <NARRATION>{esc(narration)}</NARRATION>
         <ISINVOICE>Yes</ISINVOICE>
         {''.join(inv_entries)}
         {party_xml}
         {tax_xml}
        </VOUCHER>"""
        messages.append(tally_message(voucher_xml))

    return envelope("Vouchers", _static(company_name), messages)


# ---------------------------------------------------------------------------
# Masters: collected from the same rows the vouchers are built from
# ---------------------------------------------------------------------------

def collect_masters(rows: list[dict], voucher_type: str) -> dict:
    """
    Work out every master the vouchers depend on:
      units        - unit names used by the lines
      ledgers      - name -> {parent, gstin, billwise}: parties, sales/purchase accounts, GST ledgers
      stock_items  - list of {name, unit, hsn}
    The built-in "Cash" ledger is never created because every Tally company already has it.
    """
    assert voucher_type in ("Sales", "Purchase")
    units: OrderedDict = OrderedDict()
    ledgers: OrderedDict = OrderedDict()
    stock: OrderedDict = OrderedDict()

    def add_ledger(name, parent, gstin="", billwise=False):
        if not name or name == DEFAULT_PARTY:
            return
        info = ledgers.setdefault(name, {"parent": parent, "gstin": "", "billwise": billwise})
        if gstin and not info["gstin"]:
            info["gstin"] = gstin

    for vn, items in _group_vouchers(rows).items():
        first = items[0]
        party = str(first.get("party_name") or "").strip() or DEFAULT_PARTY
        gstin = str(first.get("gstin") or "").strip()
        add_ledger(party, PARTY_GROUP[voucher_type], gstin, billwise=True)
        for r in items:
            ln = _line(r, voucher_type)
            units.setdefault(ln["unit"], True)
            info = stock.setdefault(ln["item"], {"name": ln["item"], "unit": ln["unit"], "hsn": ""})
            if ln["hsn"] and not info["hsn"]:
                info["hsn"] = ln["hsn"]
            add_ledger(ln["ledger"], ACCOUNT_GROUP[voucher_type])
            for ledger, value in ln["tax"]:
                if value:
                    add_ledger(ledger, TAX_GROUP)

    return {
        "units": list(units),
        "ledgers": ledgers,
        "stock_items": list(stock.values()),
    }


# ---------------------------------------------------------------------------
# Master XML fragments
# ---------------------------------------------------------------------------

def _unit_xml(name: str) -> str:
    return tally_message(f"""
        <UNIT NAME="{esc(name)}" ACTION="Create">
         <NAME>{esc(name)}</NAME>
         <ISSIMPLEUNIT>Yes</ISSIMPLEUNIT>
         <SYMBOL>{esc(name)}</SYMBOL>
         <FORMALNAME>{esc(name)}</FORMALNAME>
         <DECIMALPLACES>2</DECIMALPLACES>
        </UNIT>""")


def _ledger_xml(name: str, parent: str, gstin: str = "", billwise: bool = False) -> str:
    gst_xml = ""
    if gstin:
        gst_xml = (f"<PARTYGSTIN>{esc(gstin)}</PARTYGSTIN>"
                   f"<GSTREGISTRATIONTYPE>Regular</GSTREGISTRATIONTYPE>")
    return tally_message(f"""
        <LEDGER NAME="{esc(name)}" ACTION="Create">
         <NAME>{esc(name)}</NAME>
         <PARENT>{esc(parent)}</PARENT>
         <ISBILLWISEON>{"Yes" if billwise else "No"}</ISBILLWISEON>
         {gst_xml}
        </LEDGER>""")


def _stock_item_xml(name: str, unit: str, hsn: str = "", opening_qty: float = 0.0,
                    opening_rate: float = 0.0, opening_value: float = 0.0) -> str:
    hsn_xml = ""
    if hsn:
        hsn_xml = (f"<GSTHSNCODE>{esc(hsn)}</GSTHSNCODE>"
                   f"<GSTHSNNAME>{esc(hsn)}</GSTHSNNAME>"
                   f"<HSNCODE>{esc(hsn)}</HSNCODE>")
    opening_xml = ""
    if opening_qty:
        # Tally wants the opening QUANTITY in OPENINGBALANCE, the money in OPENINGVALUE
        opening_xml = (f"<OPENINGBALANCE>{_qty(opening_qty)} {esc(unit)}</OPENINGBALANCE>"
                       f"<OPENINGVALUE>{amt(opening_value)}</OPENINGVALUE>"
                       f"<OPENINGRATE>{amt(opening_rate)}/{esc(unit)}</OPENINGRATE>")
    return tally_message(f"""
        <STOCKITEM NAME="{esc(name)}" ACTION="Create">
         <NAME>{esc(name)}</NAME>
         <BASEUNITS>{esc(unit)}</BASEUNITS>
         {hsn_xml}
         {opening_xml}
        </STOCKITEM>""")


def build_masters_xml(masters: dict, company_name: str = "") -> str:
    """Masters file for import BEFORE the vouchers: units, then ledgers, then stock items."""
    messages = [_unit_xml(u) for u in masters["units"]]
    messages += [_ledger_xml(name, info["parent"], info["gstin"], info["billwise"])
                 for name, info in masters["ledgers"].items()]
    messages += [_stock_item_xml(s["name"], s["unit"], s["hsn"]) for s in masters["stock_items"]]
    return envelope("All Masters", _static(company_name), messages)


# ---------------------------------------------------------------------------
# Stock items / standalone masters
# ---------------------------------------------------------------------------

def build_stock_items_xml(rows: list[dict], company_name: str = "",
                          base_unit: str = "Nos") -> str:
    """
    rows: list of dicts with at least item_name; optionally hsn_code, unit,
    opening_qty, opening_rate, opening_value.
    Produces the units needed, then one STOCKITEM master per unique item name.
    """
    items: OrderedDict = OrderedDict()
    for r in rows:
        name = str(r.get("item_name") or "").strip()
        if not name or name in items:
            continue
        unit = str(r.get("unit") or "").strip() or base_unit
        qty = clean_amount(r.get("opening_qty"))
        rate = clean_amount(r.get("opening_rate") or r.get("rate"))
        value = clean_amount(r.get("opening_value"))
        if not value and qty and rate:
            value = round(qty * rate, 2)
        items[name] = {
            "unit": unit,
            "hsn": str(r.get("hsn_code") or "").strip(),
            "qty": qty, "rate": rate, "value": value,
        }

    units = OrderedDict((i["unit"], True) for i in items.values())
    messages = [_unit_xml(u) for u in units]
    messages += [_stock_item_xml(name, i["unit"], i["hsn"], i["qty"], i["rate"], i["value"])
                 for name, i in items.items()]
    return envelope("All Masters", _static(company_name), messages)


def build_units_xml(units: list[str], company_name: str = "") -> str:
    """Simple (non-compound) unit masters."""
    seen = OrderedDict((str(u).strip(), True) for u in units if str(u).strip())
    return envelope("All Masters", _static(company_name), [_unit_xml(u) for u in seen])


def build_ledgers_xml(ledger_names: list[str], group: str, company_name: str = "") -> str:
    """Simple ledger masters (e.g. party ledgers, tax ledgers) under a group."""
    seen = OrderedDict((str(n).strip(), True) for n in ledger_names if str(n).strip())
    return envelope("All Masters", _static(company_name),
                    [_ledger_xml(n, group, billwise=True) for n in seen])

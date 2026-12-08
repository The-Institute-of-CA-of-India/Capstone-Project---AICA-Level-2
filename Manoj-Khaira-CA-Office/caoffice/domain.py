"""Business rules, ported one-for-one from the original HTML tool. No I/O here."""

from __future__ import annotations

import math
import secrets
from datetime import date, timedelta
from typing import Callable

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DEFAULT_FIRM = "M A & Company"


def new_id() -> str:
    return secrets.token_hex(8)


def esc(value) -> str:
    text = "" if value is None else str(value)
    for char, entity in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"),
                         ('"', "&quot;"), ("'", "&#39;")):
        text = text.replace(char, entity)
    return text


def fmt_date(value: str) -> str:
    if not value:
        return "—"
    d = date.fromisoformat(value)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def fy_of(value: str) -> str:
    """Indian financial year (April to March) of an ISO date, e.g. '2026-27'."""
    d = date.fromisoformat(value)
    if d.month >= 4:
        return f"{d.year}-{(d.year + 1) % 100:02d}"
    return f"{d.year - 1}-{d.year % 100:02d}"


def js_round(value: float) -> int:
    return math.floor(value + 0.5)


def inr(value: float) -> str:
    """Rupees with Indian digit grouping: 12,34,567."""
    number = js_round(value or 0)
    digits = str(abs(number))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ("-" if number < 0 else "") + ",".join(groups + [tail])


def plain(value) -> str:
    """Format a number the way JavaScript prints it (no trailing '.0')."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# ---------- invoices ----------

def total(invoice: dict) -> float:
    fee = float(invoice.get("fee") or 0)
    return fee + fee * float(invoice.get("gst") or 0) / 100 + float(invoice.get("ope") or 0)


def balance(invoice: dict) -> float:
    return max(0.0, total(invoice) - float(invoice.get("received") or 0))


def invoice_status(invoice: dict, today: date) -> str:
    if balance(invoice) < 1:
        return "Paid"
    if float(invoice.get("received") or 0) > 0:
        return "Part paid"
    age = (today - date.fromisoformat(invoice["date"])).days
    return "Overdue" if age > 30 else "Unpaid"


_ONES = ("", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
         "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
         "Seventeen", "Eighteen", "Nineteen")
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy",
         "Eighty", "Ninety")


def words(amount: float) -> str:
    """Whole rupees in words, using lakh and crore."""
    n = math.floor(amount)
    if not n:
        return "Zero"

    def two(x: int) -> str:
        return _ONES[x] if x < 20 else _TENS[x // 10] + (" " + _ONES[x % 10] if x % 10 else "")

    def three(x: int) -> str:
        text = _ONES[x // 100] + " Hundred" + (" " if x % 100 else "") if x >= 100 else ""
        return text + (two(x % 100) if x % 100 else "")

    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    out = ""
    if crore:
        out += words(crore) + " Crore "
    if lakh:
        out += two(lakh) + " Lakh "
    if thousand:
        out += two(thousand) + " Thousand "
    if n:
        out += three(n)
    return out.strip()


INVOICE_CSS = (
    ".inv{font:14px/1.5 Manrope,Arial,sans-serif;color:#101418;background:#fff;padding:28px;"
    "max-width:800px;margin:auto}.inv h1{font-size:24px;margin:0}.inv .top{display:flex;"
    "justify-content:space-between;gap:20px;flex-wrap:wrap;border-bottom:3px solid #101418;"
    "padding-bottom:14px;margin-bottom:16px}.inv .r{text-align:right}.inv table{width:100%;"
    "border-collapse:collapse;margin:14px 0}.inv th,.inv td{border:1px solid #cfd5dc;"
    "padding:8px;text-align:left;vertical-align:top}.inv td.n,.inv th.n{text-align:right;"
    "white-space:nowrap}.inv .g{color:#5b6673;font-size:12.5px}.inv .tot td{font-weight:800;"
    "background:#ffd84a}.inv pre{font:inherit;white-space:pre-wrap;margin:0}"
)


def invoice_body(invoice: dict, client: dict | None, firm: dict) -> str:
    f, c, i = firm or {}, client or {}, invoice
    fee, rate = float(i.get("fee") or 0), float(i.get("gst") or 0)
    tax = fee * rate / 100
    grand = total(i)
    money = lambda v: inr(v).replace("₹", "₹ ")

    def row(label: str, value: float, cls: str = "") -> str:
        return (f'<tr class="{cls}"><td colspan="2" class="n">{label}</td>'
                f'<td class="n">{money(value)}</td></tr>')

    taxes = ""
    if rate:
        if i.get("supply") == "inter":
            taxes = row(f"IGST @ {plain(rate)}%", tax)
        else:
            half = plain(rate / 2)
            taxes = row(f"CGST @ {half}%", tax / 2) + row(f"SGST @ {half}%", tax / 2)
    expenses = row("Reimbursement of expenses", float(i["ope"])) if i.get("ope") else ""
    received = (row("Received", float(i["received"])) + row("Balance due", balance(i))
                if i.get("received") else "")
    firm_name = esc(f.get("name") or DEFAULT_FIRM)
    frn = " · FRN " + esc(f["frn"]) if f.get("frn") else ""

    def tax_ids(who: dict) -> str:
        gstin = "GSTIN " + esc(who["gstin"]) + " · " if who.get("gstin") else ""
        pan = "PAN " + esc(who["pan"]) if who.get("pan") else ""
        return gstin + pan

    contact = esc(" · ".join(x for x in (f.get("phone"), f.get("email")) if x))
    bank = (f'<p class="g" style="margin-top:14px">Bank details</p><pre>{esc(f["bank"])}</pre>'
            if f.get("bank") else "")
    return (
        f'<div class="inv"><div class="top"><div><h1>{firm_name}</h1>'
        f'<div class="g">Chartered Accountants{frn}</div>'
        f'<pre class="g">{esc(f.get("address"))}</pre><div class="g">{tax_ids(f)}</div>'
        f'<div class="g">{contact}</div></div>\n'
        f'<div class="r"><h1>{"Tax invoice" if rate else "Invoice"}</h1>'
        f'<div>No. <b>{esc(i.get("no"))}</b></div><div>Date {fmt_date(i.get("date"))}</div></div></div>\n'
        f'<div class="g">Bill to</div><b>{esc(c.get("name") or chr(0x2014))}</b>'
        f'<pre>{esc(c.get("address"))}</pre><div class="g">{tax_ids(c)}</div>\n'
        f'<table><tr><th>Description</th><th>SAC</th><th class="n">Amount</th></tr>'
        f'<tr><td><pre>{esc(i.get("desc"))}</pre></td><td>{esc(i.get("sac"))}</td>'
        f'<td class="n">{money(fee)}</td></tr>\n'
        f'{taxes}{expenses}{row("Total", grand, "tot")}{received}</table>\n'
        f'<div>Amount in words: <b>Rupees {words(grand)} only</b></div>{bank}\n'
        f'<p style="margin-top:40px" class="r">For {firm_name}<br><br><br>Partner</p></div>'
    )


def invoice_page(invoice: dict, client: dict | None, firm: dict) -> str:
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8">'
            f'<title>Invoice {esc(invoice.get("no"))}</title>'
            f'<style>body{{margin:0}}{INVOICE_CSS}@media print{{.inv{{padding:0}}}}</style>'
            f'</head><body>{invoice_body(invoice, client, firm)}</body></html>')


# ---------- statutory due dates (default dates; extensions not included) ----------

def _is_company(client: dict) -> bool:
    return "company" in (client.get("type") or "").lower()


def _is_llp(client: dict) -> bool:
    return client.get("type") == "LLP"


def _is_person(client: dict) -> bool:
    return client.get("type") in ("Individual", "HUF")


def _audited(client: dict) -> bool:
    return "Audit" in (client.get("services") or [])


def statutory(year: int, month: int) -> list[dict]:
    items: list[dict] = []
    prev_month = 12 if month == 1 else month - 1
    prev_year = year - 1 if month == 1 else year
    last_period = f"{MONTHS[prev_month - 1]} {prev_year}"
    prev_fy = f"FY {year - 1}-{year % 100:02d}"

    def add(day: int, title: str, svc: str, period: str,
            applies: Callable[[dict], bool] = lambda c: True) -> None:
        items.append({"due": f"{year}-{month:02d}-{day:02d}", "title": title,
                      "svc": svc, "period": period, "ok": applies})

    add(30 if month == 4 else 7, "TDS/TCS payment", "TDS", last_period)
    add(11, "GSTR-1", "GST", last_period)
    add(20, "GSTR-3B", "GST", last_period)
    quarter = {7: ("Q1", f"{year}-06-30"), 10: ("Q2", f"{year}-09-30"),
               1: ("Q3", f"{year - 1}-12-31"), 5: ("Q4", f"{year}-03-31")}.get(month)
    if quarter:
        add(31, "TDS/TCS returns " + quarter[0], "TDS", f"{quarter[0]} FY {fy_of(quarter[1])}")
    if month in (3, 6, 9, 12):
        add(15, "Advance tax instalment", "Income Tax", "FY " + fy_of(f"{year}-{month:02d}-01"))
    if month == 5:
        add(30, "LLP Form 11 (annual return)", "ROC", prev_fy, _is_llp)
    if month == 7:
        add(31, "Income tax return (non-audit)", "Income Tax", prev_fy,
            lambda c: _is_person(c) and not _audited(c))
    if month == 9:
        add(30, "Tax audit report", "Audit", prev_fy)
    if month == 10:
        add(30, "AOC-4 (financial statements)", "ROC", prev_fy, _is_company)
        add(30, "LLP Form 8 (accounts)", "ROC", prev_fy, _is_llp)
        add(31, "Income tax return (audit / company)", "Income Tax", prev_fy,
            lambda c: not _is_person(c) or _audited(c))
    if month == 11:
        add(29, "MGT-7 (annual return)", "ROC", prev_fy, _is_company)
    if month == 12:
        add(31, "GSTR-9 (annual return)", "GST", prev_fy)
    return sorted(items, key=lambda s: s["due"])


def plan_month(month: str, clients: list[dict], tasks: list[dict]) -> list[dict]:
    """Work items to create for 'YYYY-MM', skipping ones that already exist."""
    year, number = (int(part) for part in month.split("-"))
    existing = {(t["client"], t["title"], t["due"]) for t in tasks}
    out = []
    for item in statutory(year, number):
        for client in clients:
            if item["svc"] not in (client.get("services") or []) or not item["ok"](client):
                continue
            if (client["id"], item["title"], item["due"]) in existing:
                continue
            out.append({"id": new_id(), "client": client["id"], "title": item["title"],
                        "period": item["period"], "due": item["due"],
                        "staff": client.get("staff") or "", "status": "To do",
                        "priority": "Normal", "notes": ""})
    return out


# ---------- CSV export ----------

CSV_COLUMNS = {
    "clients": ("name", "type", "staff", "pan", "gstin", "phone", "email", "services",
                "fee", "since", "address", "notes"),
    "tasks": ("title", "client", "period", "due", "staff", "status", "priority",
              "ack", "doneOn", "notes"),
    "invoices": ("no", "date", "client", "desc", "sac", "fee", "gst", "supply", "ope",
                 "received", "recvDate", "mode", "total", "balance", "status"),
    "staff": ("name", "role", "phone", "email"),
}


def _cell(value) -> str:
    if isinstance(value, str):
        # Stop spreadsheet programs treating typed text as a formula.
        if value[:1] in ("=", "+", "-", "@", "\t", "\r"):
            value = "'" + value
    elif value is None:
        value = ""
    else:
        value = plain(value)
    if any(ch in value for ch in '",\r\n'):
        value = '"' + value.replace('"', '""') + '"'
    return value


def to_csv(collection: str, state: dict, today: date) -> str:
    clients = {c["id"]: c["name"] for c in state["clients"]}
    staff = {s["id"]: s["name"] for s in state["staff"]}
    columns = CSV_COLUMNS[collection]
    lines = [",".join(columns)]
    for record in state[collection]:
        row = dict(record)
        if collection in ("tasks", "invoices"):
            row["client"] = clients.get(record.get("client"), "—")
        if collection in ("clients", "tasks"):
            row["staff"] = staff.get(record.get("staff"), "")
        if collection == "clients":
            row["services"] = "; ".join(record.get("services") or [])
        if collection == "invoices":
            row["total"] = total(record)
            row["balance"] = balance(record)
            row["status"] = invoice_status(record, today)
        lines.append(",".join(_cell(row.get(key)) for key in columns))
    return "﻿" + "\n".join(lines)


# ---------- sample data ----------

def sample_data(today: date) -> dict[str, list[dict]]:
    due = lambda n: (today + timedelta(days=n)).isoformat()
    staff_ids = [new_id() for _ in range(3)]
    client_ids = [new_id() for _ in range(6)]
    staff = [{"id": staff_ids[i], "name": name, "role": role, "sample": True}
             for i, (name, role) in enumerate((("Neha Sharma", "Manager"),
                                               ("Rohit Verma", "Senior"),
                                               ("Aman Gupta", "Article assistant")))]
    rows = (
        ("Mehta Textiles Pvt Ltd", "Private Ltd company",
         ["GST", "TDS", "Income Tax", "Audit", "ROC", "Accounting"], 0, 120000, "AABCM4321K", "27AABCM4321K1Z5"),
        ("Rajesh Kumar", "Individual", ["Income Tax"], 2, 8000, "ABKPK1234L", ""),
        ("Sai Krupa Traders", "Partnership firm",
         ["GST", "Income Tax", "Audit", "Accounting"], 1, 60000, "AAKFS7788Q", "27AAKFS7788Q1Z2"),
        ("Greenleaf Foods LLP", "LLP", ["GST", "TDS", "Income Tax", "ROC"], 1, 75000, "AAPFG5566H", "27AAPFG5566H1ZQ"),
        ("Dr. Anita Desai", "Individual", ["Income Tax", "TDS"], 2, 15000, "ADZPD9087M", ""),
        ("Shree Ganesh Charitable Trust", "Trust / Society", ["Income Tax", "Audit"], 0, 30000, "AACTS2345B", ""),
    )
    clients = [{"id": client_ids[i], "name": n, "type": t, "services": sv, "staff": staff_ids[s],
                "fee": fee, "pan": pan, "gstin": gstin, "phone": f"98200 0000{i}",
                "address": "Mumbai, Maharashtra", "since": "2022-04-01", "sample": True}
               for i, (n, t, sv, s, fee, pan, gstin) in enumerate(rows)]
    work = ((0, "GSTR-3B", "Last month", -2, "In progress", 0),
            (2, "GSTR-3B", "Last month", -2, "Awaiting docs", 1),
            (3, "TDS/TCS payment", "Last month", 1, "To do", 1),
            (0, "Statutory audit", "FY 2025-26", 12, "In progress", 0),
            (1, "Notice reply u/s 143(1)", "AY 2025-26", 4, "To do", 2),
            (4, "Advance tax instalment", "Current FY", 7, "To do", 2),
            (5, "Income tax return", "FY 2025-26", 20, "Under review", 0),
            (3, "GSTR-1", "Last month", -5, "Done", 1),
            (2, "Books of accounts", "Current quarter", 25, "To do", 2))
    tasks = [{"id": new_id(), "client": client_ids[c], "title": title, "period": period,
              "due": due(n), "status": status, "staff": staff_ids[s],
              "priority": "High" if n < 3 else "Normal", "sample": True}
             for c, title, period, n, status, s in work]
    bills = ((0, "Retainership fee — Q2", 90000, 90000, -70),
             (2, "Tax audit and ITR filing", 45000, 20000, -45),
             (3, "ROC annual filings", 25000, 0, -12),
             (1, "ITR filing", 8000, 0, -40))
    invoices = [{"id": new_id(), "no": f"SAMPLE/{i + 1}", "date": due(n), "client": client_ids[c],
                 "desc": desc, "sac": "9982", "fee": fee, "gst": "18", "supply": "intra",
                 "received": js_round(paid * (1.18 if paid == fee else 1)) if paid else 0,
                 "recvDate": due(n + 10) if paid else "", "sample": True}
                for i, (c, desc, fee, paid, n) in enumerate(bills)]
    return {"staff": staff, "clients": clients, "tasks": tasks, "invoices": invoices}

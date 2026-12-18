"""Client records: create, save, search, soft delete / restore, totals and export.

A client record is a plain dict saved in database/clients.json:
{
  "id": "SA-2026-0001", "created": ISO time, "modified": ISO time,
  "deleted": false, "deleted_on": "",
  "personal":  {...name, dob, pan, mobile..., "dependents": [{name, relation, age}]},
  "cashflow":  {"income": [{type, description, amount}], "expenses": [...]},
  "assets":    {"investments": [...], "other_assets": [...], "loans": [...]},
  "insurance": {"life": [...], "health": [...]},
  "tax":       {"regime", "slab"},
  "notes": "",
  "risk_profiles": [], "goals": [], "recommendation": {}   (filled in later phases)
}
"""
from __future__ import annotations

import copy
import csv
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from core.formatting import parse_date
from data.storage import Storage

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
MOBILE_RE = re.compile(r"^[6-9][0-9]{9}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")

GENDERS = ["", "Male", "Female", "Other"]
MARITAL = ["", "Single", "Married", "Divorced", "Widowed"]
RESIDENTIAL = ["Resident", "NRI", "OCI"]
OCCUPATIONS = ["", "Salaried", "Business", "Professional", "Retired", "Other"]
INCOME_TYPES = ["Salary", "Business", "Rental", "Other"]
EXPENSE_TYPES = ["Household", "Rent", "EMIs", "Insurance premiums", "Other"]
INVESTMENT_TYPES = ["Mutual Fund", "Shares", "PPF", "EPF / VPF", "NPS", "Fixed Deposit",
                    "Post Office", "Bonds", "Sukanya Samriddhi", "Gold (paper)", "ULIP",
                    "Other"]
OTHER_ASSET_TYPES = ["Residential property", "Other property", "Gold / jewellery",
                     "Bank balance", "Vehicle", "Other"]
LOAN_TYPES = ["Home loan", "Car loan", "Personal loan", "Education loan",
              "Loan against property", "Credit card", "Other"]
LIFE_TYPES = ["Term", "Endowment", "ULIP", "Money-back", "Other"]
HEALTH_TYPES = ["Individual", "Family floater", "Super top-up", "Employer group", "Other"]
TAX_REGIMES = ["New", "Old"]
TAX_SLABS = ["Nil", "5%", "10%", "15%", "20%", "25%", "30%"]
RELATIONS = ["Spouse", "Son", "Daughter", "Father", "Mother", "Other"]


def empty_client() -> dict[str, Any]:
    return {
        "id": "", "created": "", "modified": "", "deleted": False, "deleted_on": "",
        "personal": {
            "full_name": "", "dob": "", "gender": "", "marital_status": "",
            "residential_status": "Resident", "pan": "", "mobile": "", "email": "",
            "address": "", "city": "", "occupation": "", "nominee": "", "dependents": [],
        },
        "cashflow": {"income": [], "expenses": []},
        "assets": {"investments": [], "other_assets": [], "loans": []},
        "insurance": {"life": [], "health": []},
        "tax": {"regime": "New", "slab": ""},
        "notes": "",
        "risk_profiles": [], "goals": [], "recommendation": {},
    }


def _num(v: Any) -> float:
    try:
        return float(str(v).replace(",", "").replace("₹", "").strip() or 0)
    except ValueError:
        return 0.0


def age_from_dob(dob: str, on: date | None = None) -> int | None:
    """Completed years of age from 'DD-MM-YYYY'; None if blank/invalid."""
    try:
        d = parse_date(dob)
    except (ValueError, AttributeError):
        return None
    on = on or date.today()
    return on.year - d.year - ((on.month, on.day) < (d.month, d.day))


def dob_error(dob: str) -> str:
    """Friendly message if the date of birth cannot be accepted, else ''."""
    dob = dob.strip()
    if not dob:
        return ""
    try:
        d = parse_date(dob)
    except ValueError:
        if re.fullmatch(r"\d{2}-\d{2}-\d{4}", dob):
            return f"Date of birth {dob} is not a real date. Please check day and month."
        return "Enter date of birth as DD-MM-YYYY, e.g. 05-08-1985."
    if d > date.today():
        return "Date of birth cannot be in the future."
    if d.year < 1900:
        return "Please check the year of birth."
    return ""


def totals(c: dict[str, Any]) -> dict[str, float]:
    """Cash-flow and net-worth figures for a client."""
    cf, a, ins = c.get("cashflow", {}), c.get("assets", {}), c.get("insurance", {})
    income = sum(_num(r.get("amount")) for r in cf.get("income", []))
    expenses = sum(_num(r.get("amount")) for r in cf.get("expenses", []))
    inv_cost = sum(_num(r.get("invested")) for r in a.get("investments", []))
    inv_value = sum(_num(r.get("current")) for r in a.get("investments", []))
    sips = sum(_num(r.get("sip")) for r in a.get("investments", []))
    other = sum(_num(r.get("value")) for r in a.get("other_assets", []))
    loans = sum(_num(r.get("outstanding")) for r in a.get("loans", []))
    emis = sum(_num(r.get("emi")) for r in a.get("loans", []))
    life = sum(_num(r.get("cover")) for r in ins.get("life", []))
    health = sum(_num(r.get("cover")) for r in ins.get("health", []))
    premiums = (sum(_num(r.get("premium")) for r in ins.get("life", [])) +
                sum(_num(r.get("premium")) for r in ins.get("health", [])))
    surplus = income - expenses
    return {
        "income": income, "expenses": expenses, "surplus": surplus,
        "savings_ratio": (surplus / income * 100) if income else 0.0,
        "investments_cost": inv_cost, "investments_value": inv_value,
        "existing_sips": sips, "other_assets": other,
        "total_assets": inv_value + other, "loans": loans, "loan_emis": emis,
        "net_worth": inv_value + other - loans,
        "life_cover": life, "health_cover": health, "annual_premiums": premiums,
    }


def validate(c: dict[str, Any]) -> list[tuple[str, str]]:
    """Return [(field_key, friendly message)] – empty list means OK."""
    p = c["personal"]
    errors: list[tuple[str, str]] = []
    if not p.get("full_name", "").strip():
        errors.append(("full_name", "Please enter the client's full name."))
    dob_msg = dob_error(p.get("dob", ""))
    if dob_msg:
        errors.append(("dob", dob_msg))
    pan = p.get("pan", "").strip().upper()
    if pan and not PAN_RE.match(pan):
        errors.append(("pan", "PAN should be 5 letters, 4 digits, 1 letter (e.g. ABCDE1234F)."))
    mobile = p.get("mobile", "").strip()
    if mobile and not MOBILE_RE.match(mobile):
        errors.append(("mobile", "Mobile number should be 10 digits starting with 6, 7, 8 or 9."))
    email = p.get("email", "").strip()
    if email and not EMAIL_RE.match(email):
        errors.append(("email", "Please check the email address (e.g. name@example.com)."))
    for i, dep in enumerate(p.get("dependents", []), 1):
        if not str(dep.get("name", "")).strip():
            errors.append(("dependents", f"Dependent row {i}: please enter a name."))
    return errors


class ClientStore:
    """All client operations, on top of Storage (safe saving and backups)."""

    def __init__(self, storage: Storage) -> None:
        self.storage = storage

    # ------------------------------------------------------------------ read
    def _db(self) -> dict[str, Any]:
        db = self.storage.load("clients")
        db.setdefault("clients", [])
        db.setdefault("last_seq", {})
        return db

    def all(self, include_deleted: bool = False, only_deleted: bool = False
            ) -> list[dict[str, Any]]:
        clients = self._db()["clients"]
        if only_deleted:
            return [c for c in clients if c.get("deleted")]
        return [c for c in clients if include_deleted or not c.get("deleted")]

    def get(self, client_id: str) -> dict[str, Any] | None:
        for c in self._db()["clients"]:
            if c.get("id") == client_id:
                return _with_defaults(c)
        return None

    def search(self, text: str, only_deleted: bool = False) -> list[dict[str, Any]]:
        """Match name, mobile, PAN or client ID (case-insensitive, partial)."""
        t = text.strip().lower()
        items = self.all(only_deleted=only_deleted)
        if not t:
            return items
        out = []
        for c in items:
            p = c.get("personal", {})
            hay = " ".join([c.get("id", ""), p.get("full_name", ""), p.get("mobile", ""),
                            p.get("pan", ""), p.get("city", "")]).lower()
            if t in hay or t.replace(" ", "") in hay.replace(" ", ""):
                out.append(c)
        return out

    def find_duplicate(self, c: dict[str, Any]) -> dict[str, Any] | None:
        """Another active client with the same PAN or mobile, if any."""
        p = c["personal"]
        pan, mob = p.get("pan", "").strip().upper(), p.get("mobile", "").strip()
        for other in self.all():
            if other.get("id") == c.get("id"):
                continue
            op = other.get("personal", {})
            if (pan and op.get("pan", "").upper() == pan) or (mob and op.get("mobile") == mob):
                return other
        return None

    # ------------------------------------------------------------------ write
    def save(self, record: dict[str, Any]) -> dict[str, Any]:
        """Insert or update. New clients get the next ID (SA-<year>-<0001>)."""
        db = self._db()
        now = datetime.now().isoformat(timespec="seconds")
        rec = copy.deepcopy(record)
        rec["personal"]["pan"] = rec["personal"].get("pan", "").strip().upper()
        rec["modified"] = now
        if not rec.get("id"):
            year = str(date.today().year)
            seq = int(db["last_seq"].get(year, 0)) + 1
            existing = {c.get("id") for c in db["clients"]}
            while f"SA-{year}-{seq:04d}" in existing:
                seq += 1
            db["last_seq"][year] = seq
            rec["id"] = f"SA-{year}-{seq:04d}"
            rec["created"] = now
            db["clients"].append(rec)
        else:
            for i, c in enumerate(db["clients"]):
                if c.get("id") == rec["id"]:
                    rec["created"] = c.get("created") or now
                    db["clients"][i] = rec
                    break
            else:
                rec["created"] = rec.get("created") or now
                db["clients"].append(rec)
        self.storage.save("clients", db)
        return rec

    def _set_deleted(self, client_id: str, deleted: bool) -> None:
        db = self._db()
        for c in db["clients"]:
            if c.get("id") == client_id:
                c["deleted"] = deleted
                c["deleted_on"] = datetime.now().isoformat(timespec="seconds") if deleted else ""
                c["modified"] = datetime.now().isoformat(timespec="seconds")
                self.storage.save("clients", db)
                return
        raise KeyError(client_id)

    def soft_delete(self, client_id: str) -> None:
        self._set_deleted(client_id, True)

    def restore(self, client_id: str) -> None:
        self._set_deleted(client_id, False)

    # ------------------------------------------------------------------ export
    EXPORT_HEADERS = ["Client ID", "Full name", "Date of birth", "Age", "Gender",
                      "Marital status", "Residential status", "PAN", "Mobile", "Email",
                      "City", "Occupation", "Monthly income", "Monthly expenses",
                      "Monthly surplus", "Savings ratio %", "Investments (current value)",
                      "Other assets", "Loans outstanding", "Net worth", "Life cover",
                      "Health cover", "Tax regime", "Created", "Last modified"]

    def export_rows(self) -> list[list[Any]]:
        rows = []
        for c in sorted(self.all(), key=lambda c: c.get("id", "")):
            p, t = c.get("personal", {}), totals(c)
            rows.append([
                c.get("id"), p.get("full_name"), p.get("dob"), age_from_dob(p.get("dob", "")),
                p.get("gender"), p.get("marital_status"), p.get("residential_status"),
                p.get("pan"), p.get("mobile"), p.get("email"), p.get("city"),
                p.get("occupation"), round(t["income"]), round(t["expenses"]),
                round(t["surplus"]), round(t["savings_ratio"], 1),
                round(t["investments_value"]), round(t["other_assets"]), round(t["loans"]),
                round(t["net_worth"]), round(t["life_cover"]), round(t["health_cover"]),
                c.get("tax", {}).get("regime"), str(c.get("created", ""))[:10],
                str(c.get("modified", ""))[:16].replace("T", " "),
            ])
        return rows

    def export_csv(self, path: Path) -> int:
        rows = self.export_rows()
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:  # BOM: opens in Excel
            w = csv.writer(fh)
            w.writerow(self.EXPORT_HEADERS)
            w.writerows(rows)
        return len(rows)

    def export_excel(self, path: Path, business_name: str = "") -> int:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter

        rows = self.export_rows()
        wb = Workbook()
        ws = wb.active
        ws.title = "Clients"
        ws.append([f"{business_name} – Client list "
                   f"(exported {datetime.now().strftime('%d-%m-%Y %I:%M %p')})"])
        ws["A1"].font = Font(bold=True, size=13, color="14284B")
        ws.append(self.EXPORT_HEADERS)
        head_fill = PatternFill("solid", fgColor="14284B")
        for cell in ws[2]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = head_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for r in rows:
            ws.append(r)
        money_cols = range(13, 23)  # income .. health cover (1-based)
        for row in ws.iter_rows(min_row=3, max_row=ws.max_row):
            for cell in row:
                if cell.column in money_cols and cell.column != 16:
                    cell.number_format = "[>=10000000]##\\,##\\,##\\,##0;[>=100000]##\\,##\\,##0;##,##0"
        widths = [14, 26, 13, 6, 9, 12, 12, 12, 12, 26, 14, 13] + [15] * 11 + [12, 17]
        for i, wdt in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = wdt
        ws.freeze_panes = "C3"
        ws.auto_filter.ref = f"A2:{get_column_letter(len(self.EXPORT_HEADERS))}{ws.max_row}"
        wb.save(path)
        return len(rows)


def _with_defaults(c: dict[str, Any]) -> dict[str, Any]:
    """Fill any missing sections (older records) so screens never hit a KeyError."""
    base = empty_client()
    out = copy.deepcopy(c)
    for key, val in base.items():
        if key not in out:
            out[key] = val
        elif isinstance(val, dict):
            for k2, v2 in val.items():
                out[key].setdefault(k2, v2)
    return out

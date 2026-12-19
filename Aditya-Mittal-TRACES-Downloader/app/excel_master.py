"""Client_Credentials.xlsx - template creation, validation and import."""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from . import years
from .database import Database
from .log_setup import log, register_secret
from .security import Vault

CLIENT_SHEET = "Clients"
KYC_SHEET = "KYC_Details"

CLIENT_COLUMNS = [
    ("Client ID", "Unique internal client identifier, e.g. C001", 12),
    ("Client Name", "Client / business name", 32),
    ("TAN", "10-character TAN, e.g. DELA12345B", 14),
    ("User ID", "TRACES login user ID", 18),
    ("Password", "TRACES login password (encrypted on import)", 16),
    ("Active", "YES / NO", 9),
    ("Download Form 130", "YES / NO  (salary - Form 16 for FY up to 2025-26)", 12),
    ("Download Form 131", "YES / NO  (non-salary - Form 16A for FY up to 2025-26)", 12),
    ("Default Financial Year", "Optional, e.g. 2025-26", 12),
    ("Notes", "Optional", 30),
    ("Form 131 Statement Types", "Optional: 26Q, 27Q or 26Q,27Q (default 26Q)", 16),
    ("Download Form 133", "YES / NO  (TCS certificate - Form 27D for FY up to 2025-26)", 12),
]
REQUIRED = ["Client ID", "Client Name", "TAN", "User ID"]

KYC_COLUMNS = ["TAN", "Financial Year", "Quarter", "Statement Type", "Token Number",
               "BSR Code", "Challan Date (DD-MM-YYYY)", "Challan Serial No", "Challan Amount",
               "PAN 1", "Amount 1", "PAN 2", "Amount 2", "PAN 3", "Amount 3"]

TAN_RE = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")
YES = {"YES", "Y", "TRUE", "1"}
NO = {"NO", "N", "FALSE", "0", ""}


# ---------------------------------------------------------------------------------
def create_template(path: str | Path, with_samples: bool = True) -> Path:
    path = Path(path)
    wb = Workbook()
    ws = wb.active
    ws.title = CLIENT_SHEET
    head_fill = PatternFill("solid", fgColor="1F4E78")
    thin = Side(style="thin", color="B4C6E7")
    for i, (name, hint, width) in enumerate(CLIENT_COLUMNS, start=1):
        c = ws.cell(row=1, column=i, value=name)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = head_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = Border(bottom=thin)
        h = ws.cell(row=2, column=i, value=hint)
        h.font = Font(italic=True, color="7F7F7F", size=9)
        h.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.row_dimensions[1].height = 32
    ws.row_dimensions[2].height = 36
    ws.freeze_panes = "A3"

    yn = DataValidation(type="list", formula1='"YES,NO"', allow_blank=False)
    ws.add_data_validation(yn)
    for col in ("F", "G", "H", "L"):
        yn.add(f"{col}3:{col}2000")

    if with_samples:
        samples = [
            ["C001", "Sample Traders Pvt Ltd", "DELS12345A", "DELS12345A", "", "YES", "YES", "YES",
             "2025-26", "Replace with real client", "26Q", "NO"],
            ["C002", "Example Consultants LLP", "MUME54321B", "MUME54321B", "", "NO", "NO", "YES",
             "", "Inactive example - will be skipped", "26Q,27Q", "YES"],
        ]
        for r, row in enumerate(samples, start=3):
            for cidx, v in enumerate(row, start=1):
                ws.cell(row=r, column=cidx, value=v)

    k = wb.create_sheet(KYC_SHEET)
    for i, name in enumerate(KYC_COLUMNS, start=1):
        c = k.cell(row=1, column=i, value=name)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="375623")
        c.alignment = Alignment(horizontal="center", wrap_text=True)
        k.column_dimensions[get_column_letter(i)].width = 16
    k.freeze_panes = "A2"
    k.cell(row=3, column=1, value=(
        "Optional. Fill one row per TAN / year / quarter / statement to let the app complete "
        "TRACES non-DSC KYC automatically. Token = token number of the REGULAR (original) statement. "
        "Rows left blank -> the app pauses and asks you to complete KYC (or DSC) in the browser."
    )).font = Font(italic=True, color="7F7F7F")

    info = wb.create_sheet("Instructions")
    lines = [
        "TRACES Certificate Downloader - Client master",
        "",
        "1. One row per client on the 'Clients' sheet, starting at row 3 (row 2 holds hints).",
        "2. Client ID must be unique and must not change - it links the client to its download history.",
        "3. Passwords are encrypted into the application database when you import this file.",
        "   For extra safety you can blank the Password column after import; the stored copy remains.",
        "4. Leaving Password blank on re-import keeps the previously stored password.",
        "5. Active = NO clients are skipped. Removing a row never deletes history.",
        "6. Re-import any time from Client Management > Import Excel.",
    ]
    for i, line in enumerate(lines, start=1):
        info.cell(row=i, column=1, value=line)
    info.column_dimensions["A"].width = 110
    info["A1"].font = Font(bold=True, size=13)

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# ---------------------------------------------------------------------------------
@dataclass
class ImportResult:
    created: int = 0
    updated: int = 0
    skipped_rows: int = 0
    kyc_rows: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def summary(self) -> str:
        s = (f"Created {self.created}, updated {self.updated}, skipped {self.skipped_rows} rows, "
             f"KYC rows {self.kyc_rows}.")
        if self.errors:
            s += f"\n{len(self.errors)} error(s):\n- " + "\n- ".join(self.errors[:30])
        if self.warnings:
            s += f"\n{len(self.warnings)} warning(s):\n- " + "\n- ".join(self.warnings[:30])
        return s


def _yn(value: Any, default: bool) -> bool | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    v = str(value).strip().upper()
    if v in YES:
        return True
    if v in NO:
        return False if v else default
    return None


def strip_link_prefix(value: str) -> str:
    """Excel turns text containing '@' (e.g. a password 'Abc123@') into an e-mail link and may store it as
    'mailto:Abc123@'. TRACES would reject that password, so the link prefix is removed."""
    v = value or ""
    if v.lower().startswith("mailto:"):
        v = v[7:]
    return v


def fix_stored_link_passwords(db, vault) -> int:
    """One-time repair of passwords imported earlier with a 'mailto:' prefix. Returns how many were fixed."""
    n = 0
    for c in db.clients(include_deleted=True):
        if not c["enc_password"]:
            continue
        try:
            pw = vault.decrypt(c["enc_password"])
        except Exception:
            continue
        fixed = strip_link_prefix(pw)
        if fixed != pw and fixed:
            db.x("UPDATE clients SET enc_password=? WHERE id=?", (vault.encrypt(fixed), c["id"]))
            n += 1
        uid = strip_link_prefix(c["user_id"] or "")
        if uid != (c["user_id"] or "") and uid:
            db.x("UPDATE clients SET user_id=? WHERE id=?", (uid, c["id"]))
    return n


def _clean(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def read_clients(path: str | Path) -> tuple[list[dict[str, Any]], ImportResult]:
    """Parse + validate the Clients sheet without touching the database."""
    res = ImportResult()
    try:
        df = pd.read_excel(path, sheet_name=CLIENT_SHEET, dtype=object, keep_default_na=False)
    except ValueError:
        df = pd.read_excel(path, sheet_name=0, dtype=object, keep_default_na=False)
    df.columns = [str(c).strip() for c in df.columns]
    missing_cols = [c for c in REQUIRED + ["Password", "Active"] if c not in df.columns]
    if missing_cols:
        res.errors.append(f"Missing column(s): {', '.join(missing_cols)}")
        return [], res

    rows: list[dict[str, Any]] = []
    seen_ids: dict[str, int] = {}
    seen_tans: dict[str, int] = {}
    for idx, r in df.iterrows():
        excel_row = int(idx) + 2
        code = _clean(r.get("Client ID"))
        name = _clean(r.get("Client Name"))
        # hint row / blank rows
        if not code and not name:
            continue
        if code.lower().startswith("unique internal"):
            continue
        tan = _clean(r.get("TAN")).upper().replace(" ", "")
        user = strip_link_prefix(_clean(r.get("User ID")))
        pwd = strip_link_prefix(_clean(r.get("Password")))
        problems = []
        for col, val in (("Client ID", code), ("Client Name", name), ("TAN", tan), ("User ID", user)):
            if not val:
                problems.append(f"{col} missing")
        if tan and not TAN_RE.match(tan):
            problems.append(f"TAN '{tan}' is not in format AAAA99999A")
        active = _yn(r.get("Active"), True)
        f130 = _yn(r.get("Download Form 130"), True)
        f131 = _yn(r.get("Download Form 131"), True)
        f133 = _yn(r.get("Download Form 133"), False)   # column optional: older Excels -> NO
        for col, val in (("Active", active), ("Download Form 130", f130), ("Download Form 131", f131),
                         ("Download Form 133", f133)):
            if val is None:
                problems.append(f"{col} must be YES or NO")
        dfy = _clean(r.get("Default Financial Year"))
        if dfy:
            try:
                dfy = years.normalize(dfy)
            except ValueError as e:
                problems.append(str(e))
        stypes_raw = _clean(r.get("Form 131 Statement Types", ""))
        stypes = [s.strip().upper() for s in re.split(r"[,;/ ]+", stypes_raw) if s.strip()]
        bad = [s for s in stypes if s not in ("26Q", "27Q", "140", "144")]
        if bad:
            problems.append(f"Unknown Form 131 statement type(s): {', '.join(bad)}")
        if code in seen_ids:
            problems.append(f"duplicate Client ID (also row {seen_ids[code]})")
        if tan and tan in seen_tans:
            problems.append(f"duplicate TAN (also row {seen_tans[tan]})")
        if problems:
            res.errors.append(f"Row {excel_row} ({name or code or '?'}): " + "; ".join(problems))
            res.skipped_rows += 1
            continue
        seen_ids[code] = excel_row
        seen_tans[tan] = excel_row
        if pwd:
            register_secret(pwd)
        if active and not (f130 or f131 or f133):
            res.warnings.append(f"Row {excel_row} ({name}): active but no form selected")
        rows.append({
            "client_code": code, "name": name, "tan": tan, "user_id": user, "password": pwd,
            "active": int(bool(active)), "form130": int(bool(f130)), "form131": int(bool(f131)),
            "form133": int(bool(f133)),
            "default_fy": dfy, "notes": _clean(r.get("Notes")),
            "form131_statements": ",".join(stypes),
            "_row": excel_row,
        })
    return rows, res


def _kyc_rows(path: str | Path) -> list[dict[str, Any]]:
    try:
        df = pd.read_excel(path, sheet_name=KYC_SHEET, dtype=object, keep_default_na=False)
    except ValueError:
        return []
    df.columns = [str(c).strip() for c in df.columns]
    out = []
    for _, r in df.iterrows():
        tan = _clean(r.get("TAN")).upper()
        if not TAN_RE.match(tan):
            continue
        try:
            fy = years.normalize(_clean(r.get("Financial Year")))
        except ValueError:
            continue
        q = _clean(r.get("Quarter")).upper()
        if q not in years.QUARTERS:
            continue
        cd = r.get("Challan Date (DD-MM-YYYY)")
        if isinstance(cd, (_dt.date, _dt.datetime, pd.Timestamp)):
            cd = cd.strftime("%d-%m-%Y")
        pans = []
        for i in (1, 2, 3):
            p, a = _clean(r.get(f"PAN {i}")).upper(), _clean(r.get(f"Amount {i}"))
            if p:
                pans.append({"pan": p, "amount": a})
        out.append({
            "tan": tan, "fy": fy, "quarter": q,
            "statement": _clean(r.get("Statement Type")).upper() or "26Q",
            "token_no": _clean(r.get("Token Number")),
            "bsr": _clean(r.get("BSR Code")), "challan_date": _clean(cd),
            "challan_serial": _clean(r.get("Challan Serial No")),
            "challan_amount": _clean(r.get("Challan Amount")), "pans": pans,
        })
    return out


def import_master(path: str | Path, db: Database, vault: Vault,
                  deactivate_missing: bool = False) -> ImportResult:
    rows, res = read_clients(path)
    # TAN must also be unique against clients already in DB under another Client ID
    for rec in rows:
        clash = db.one("SELECT client_code FROM clients WHERE tan=? AND client_code<>? AND deleted=0",
                       (rec["tan"], rec["client_code"]))
        if clash:
            res.errors.append(f"Row {rec['_row']} ({rec['name']}): TAN already used by client "
                              f"{clash['client_code']} in database")
            res.skipped_rows += 1
            rec["_skip"] = True
    imported_codes = set()
    for rec in rows:
        if rec.get("_skip"):
            continue
        existing = db.client_by_code(rec["client_code"])
        if rec["password"]:
            rec["enc_password"] = vault.encrypt(rec["password"])
        elif not existing or not existing["enc_password"]:
            res.warnings.append(f"Row {rec['_row']} ({rec['name']}): no password stored yet")
        rec.pop("password", None)
        _, created = db.upsert_client(rec)
        imported_codes.add(rec["client_code"])
        if created:
            res.created += 1
            db.add_history("CLIENT_ADDED", f"{rec['client_code']} {rec['name']} imported from Excel")
        else:
            res.updated += 1
    if deactivate_missing and imported_codes:
        for c in db.clients():
            if c["client_code"] not in imported_codes and c["active"]:
                db.set_client_flag(c["id"], active=0)
                res.warnings.append(f"{c['client_code']} not in Excel - marked inactive")
    for k in _kyc_rows(path):
        c = db.one("SELECT id FROM clients WHERE tan=? AND deleted=0", (k["tan"],))
        if not c:
            res.warnings.append(f"KYC row for unknown TAN {k['tan']} ignored")
            continue
        db.upsert_kyc(c["id"], k["fy"], k["quarter"], k["statement"], k["token_no"],
                      {kk: vv for kk, vv in k.items() if kk not in ("tan", "fy", "quarter", "statement", "token_no")})
        res.kyc_rows += 1
    db.add_history("EXCEL_IMPORT", f"{Path(path).name}: {res.created} created, {res.updated} updated, "
                                   f"{len(res.errors)} errors")
    log.info("Excel import %s: %s", Path(path).name, res.summary().splitlines()[0])
    return res


def blank_password_column(path: str | Path) -> None:
    """Optionally remove plaintext passwords from the Excel after a successful import."""
    wb = load_workbook(path)
    ws = wb[CLIENT_SHEET] if CLIENT_SHEET in wb.sheetnames else wb.worksheets[0]
    col = None
    for c in ws[1]:
        if str(c.value).strip() == "Password":
            col = c.column
    if col:
        for r in range(3, ws.max_row + 1):
            ws.cell(row=r, column=col).value = None
        wb.save(path)


def export_clients(path: str | Path, db: Database) -> Path:
    """Write current DB clients back to an Excel (no passwords)."""
    create_template(path, with_samples=False)
    wb = load_workbook(path)
    ws = wb[CLIENT_SHEET]
    for r, c in enumerate(db.clients(), start=3):
        vals = [c["client_code"], c["name"], c["tan"], c["user_id"], "",
                "YES" if c["active"] else "NO", "YES" if c["form130"] else "NO",
                "YES" if c["form131"] else "NO", c["default_fy"], c["notes"], c["form131_statements"],
                "YES" if c["form133"] else "NO"]
        for i, v in enumerate(vals, start=1):
            ws.cell(row=r, column=i, value=v)
    wb.save(path)
    return Path(path)

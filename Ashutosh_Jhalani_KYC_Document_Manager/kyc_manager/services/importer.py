"""Bulk import of existing clients from an Excel sheet."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from .clients import ClientError, ClientService, DeletedPAN, DuplicatePAN, NameClash, NewClient
from .context import AppContext

TEMPLATE_HEADERS = ["PAN No.", "Name of Client", "Father's Name", "Relation (SO/DO/WO)", "Spouse's Name",
                    "DOB (DD/MM/YYYY)", "Gender", "Aadhaar No.", "Mobile No.", "Email ID", "Address"]


@dataclass
class ImportReport:
    created: list = field(default_factory=list)   # (row, code, name)
    rejected: list = field(default_factory=list)  # (row, reason)

    def summary(self) -> str:
        return f"{len(self.created)} client(s) created, {len(self.rejected)} row(s) rejected."


def write_template(path: str) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Clients"
    ws.append(TEMPLATE_HEADERS)
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.append(["ABCPS1234K", "Rahul Kumar Sharma", "Suresh Sharma", "SO", "", "15/08/1985", "Male",
               "", "9876543210", "rahul@example.com", "Jaipur"])
    for i, w in enumerate([14, 28, 24, 12, 24, 16, 10, 16, 14, 28, 40], start=1):
        ws.column_dimensions[chr(64 + i)].width = w
        for row in ws.iter_rows(min_row=1, max_row=500, min_col=i, max_col=i):
            row[0].number_format = "@"
    ws2 = wb.create_sheet("Instructions")
    for line in ["Fill one client per row on the Clients sheet. Delete the sample row first.",
                 "PAN No. and Name of Client are required; everything else is optional.",
                 "If two clients share a name, Father's Name is required for the second one.",
                 "Dates as DD/MM/YYYY. Mobile as 10 digits. Aadhaar as 12 digits."]:
        ws2.append([line])
    out = Path(path).with_suffix(".xlsx")
    wb.save(out)
    return out


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (datetime, date)):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def import_clients(ctx: AppContext, path: str) -> ImportReport:
    from openpyxl import load_workbook

    from ..core.detect import parse_date

    svc = ClientService(ctx)
    report = ImportReport()
    wb = load_workbook(path, data_only=True, read_only=True)
    ws = wb["Clients"] if "Clients" in wb.sheetnames else wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise ClientError("The sheet is empty.")
    header = [_text(h).lower() for h in rows[0]]

    def col(name: str) -> int:
        key = name.lower().split(" (")[0]
        for i, h in enumerate(header):
            if h.split(" (")[0] == key:
                return i
        return -1

    idx = {h: col(h) for h in TEMPLATE_HEADERS}
    if idx["PAN No."] < 0 or idx["Name of Client"] < 0:
        raise ClientError("The sheet must have 'PAN No.' and 'Name of Client' columns. Use the template.")
    for n, row in enumerate(rows[1:], start=2):
        get = lambda h: _text(row[idx[h]]) if idx[h] >= 0 and idx[h] < len(row) else ""  # noqa: E731
        if not any(_text(v) for v in row):
            continue
        dob = get("DOB (DD/MM/YYYY)")
        d = parse_date(dob) if dob else None
        data = NewClient(
            pan=get("PAN No."), full_name=get("Name of Client"), father_name=get("Father's Name"),
            relation=(get("Relation (SO/DO/WO)") or "SO").upper().replace("/", ""),
            spouse_name=get("Spouse's Name"), dob=d.isoformat() if d else dob,
            gender=get("Gender").title(), aadhaar=get("Aadhaar No."), mobile=get("Mobile No."),
            email=get("Email ID"), address=get("Address"), pan_file=None, pan_source="Import")
        try:
            code = svc.create_client(data, reuse_deleted=True)
            report.created.append((n, code, data.full_name))
        except DuplicatePAN as exc:
            report.rejected.append((n, f"Duplicate PAN – already client {exc.code}"))
        except DeletedPAN as exc:
            report.rejected.append((n, f"PAN belongs to deleted client {exc.code} in the Recycle Bin – "
                                       "restore it or add this client through New client"))
        except NameClash:
            report.rejected.append((n, "Same name as an existing client – Father's Name required"))
        except ClientError as exc:
            report.rejected.append((n, str(exc).replace("\n", "; ")))
    ctx.audit("bulk import", details=report.summary())
    return report

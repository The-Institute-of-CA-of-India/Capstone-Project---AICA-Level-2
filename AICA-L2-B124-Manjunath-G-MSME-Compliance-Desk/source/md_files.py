"""MSME Compliance Desk - recognises each file you add and loads it in the right order.

You do not need to open this file. Run app.py.
"""
import re
from pathlib import Path

import openpyxl

import md_checks as checks
import md_import as imp
import md_table as tables
import md_vendors as ven
from md_db import DeskError, fy_end, fy_of, show_date

MASTERS, DAYBOOK, TABLE, BALANCES, VENDORS, BILLS, PDF, UNKNOWN = range(8)     # also the loading order
NAMES = {MASTERS: "Tally Masters", DAYBOOK: "Tally Day Book", TABLE: "List in your own layout", BALANCES: "Year-end vendor balances from Tally", VENDORS: "Vendor list",
         BILLS: "Bill details", PDF: "MSME certificate or declaration", UNKNOWN: "Not recognised, will be skipped"}


def recognise(path):
    """Says what a file is by looking inside it. Nothing is loaded."""
    out = dict(path=str(path), file=Path(path).name, kind=UNKNOWN, as_on=None, why="")
    end = Path(path).suffix.lower()
    if end == ".pdf":
        out["kind"] = PDF
    elif end == ".xml":
        with open(path, "rb") as f:
            while True:
                part = f.read(4_000_000).replace(b"\0", b"").upper()     # Tally may write two bytes for each letter
                if not part:
                    out["why"] = "No ledgers or vouchers were found in this XML file."
                    break
                first = re.search(rb"<(VOUCHER|LEDGER|GROUP|VOUCHERTYPE)[ >]", part)
                if first:
                    out["kind"] = DAYBOOK if first.group(1) == b"VOUCHER" else MASTERS
                    break
    elif end in (".xlsx", ".xls"):
        try:
            if end == ".xlsx":
                wb = openpyxl.load_workbook(path, data_only=True)
                heads = {str(c).strip() for ws in wb.worksheets for r in ws.iter_rows(max_row=8, values_only=True) for c in r if c}
                if "Vendor (as in Tally)" in heads:
                    out["kind"] = VENDORS
                elif "Accepted on" in heads and "Bills" in wb.sheetnames:
                    out["kind"] = BILLS
            if out["kind"] == UNKNOWN:
                out["as_on"] = imp.read_bills_payable(path)[1]
                out["kind"] = BALANCES
        except DeskError as e:
            out["why"] = str(e)
        except Exception:
            out["why"] = "This Excel file could not be opened. If it is open in Excel, close it there and try again."
    else:
        out["why"] = "This kind of file cannot be read."
    return out


def recognise_all(path, common=None, client=None):
    """Like recognise, but a file may hold several lists, and any layout is tried."""
    one, end = recognise(path), Path(path).suffix.lower()
    begin = (client.profile() or {}).get("opening_date") if client else None
    no_tally = client is not None and not client.one("SELECT 1 FROM imports WHERE kind='Masters'")
    first_day = one["kind"] == BALANCES and begin and one["as_on"] and one["as_on"] < begin and no_tally
    if one["kind"] == PDF:
        if _certificate(path):
            return [one]
    elif end == ".xml" or one["kind"] != UNKNOWN and not first_day:
        return [one]
    try:
        grids = [g for g in tables.open_grids(path) if g.head is not None or len(g.rows) > 3]
        if one["kind"] == PDF:          # a scan or a letter is not a list
            grids = [g for g in grids if g.head is not None and not g.missing()]
    except DeskError as e:
        one["why"] = str(e)
        return [one]
    out = []
    for g in grids:
        if first_day:
            g.set_kind(tables.OPEN)
        elif common:
            saved = common.setting(g.signature())
            if saved:
                g.recall(saved)
        if g.head is not None and not any(tables.words(c) for r in g.rows[g.start:] for c in r):
            continue                    # a template sheet that was not filled
        out.append(dict(path=str(path), file=g.title(), kind=TABLE, as_on=one["as_on"], why="", grid=g))
    if not out and one["kind"] != PDF:
        one["why"] = "No filled list was found in this file. If it is a template, please fill at least one row."
    return out or [one]


def _certificate(path):
    import logging
    import pdfplumber
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    try:
        with pdfplumber.open(path) as pdf:
            return bool(re.search(r"udyam|declar", "".join((p.extract_text() or "") for p in pdf.pages[:2]), re.I))
    except Exception:
        return True


def _order(x):
    return x["kind"], tables.KINDS.index(x["grid"].kind) if x["kind"] == TABLE and x["grid"].kind else 0, x["file"].lower()


def load(client, items, user, say=lambda text: None):
    """Loads files in the right order. One bad file does not stop the others.
    Returns ([(file, loaded?, message)], [what was read from PDFs])."""
    results, found, changed = [], [], False
    try:
        for n, x in enumerate(sorted(items, key=_order), 1):
            say(f"File {n} of {len(items)}: {x['file']}")
            path, kind = x["path"], x["kind"]
            try:
                if kind == UNKNOWN:
                    raise DeskError(x["why"])
                if kind in (VENDORS, BILLS, PDF) and not checks.data_date(client):
                    raise DeskError("Add the bills and payments first (from Tally or Excel), then add this file again.")
                if kind in (MASTERS, DAYBOOK):
                    text = imp.import_tally(client, path, user, say)
                elif kind == TABLE:
                    text = tables.load(client, x["grid"], x["as_on"], user, say)
                elif kind == BALANCES:
                    text = imp.import_bills_payable(client, path, x["as_on"], user)
                elif kind == VENDORS:
                    done, notes = ven.import_vendors(client, path, user)
                    text = f"{done} vendor(s) loaded." + (f" {len(notes)} stay Pending until their certificate or declaration is added." if notes else "")
                elif kind == BILLS:
                    done, old = ven.import_bill_details(client, path, user)
                    text = f"{done} bill(s) updated and {old} old opening bill(s) loaded."
                else:
                    found.append(ven.read_certificate(path))
                    continue
                changed = True
                results.append((x["file"], True, text))
            except DeskError as e:
                results.append((x["file"], False, str(e)))
    finally:
        if changed:
            say("Running checks...")
            checks.run_checks(client)
    return results, found


def year_end_hint(client, fy):
    last = checks.data_date(client)
    return show_date(fy_end(fy_of(last) if last else fy))


ADVICE = {
    "NO_SPLIT": "Load the file again with a GST column, or choose the GST rate when you check the columns. Nothing to do if there was no GST.",
    "ACCEPT_MISSING": "On the Bills page, save bill details to Excel, fill 'Accepted on' (the delivery date), and use Add files. If delivery was on the bill date, mark this resolved.",
    "OBJECTION_LATE": "Check both dates. An objection counts only if it is in writing and within 15 days of delivery.",
    "OBJECTION_OPEN": "When the vendor settles the objection, open the bill and enter the date.",
    "OPENING_EXPENSE": "Open each bill on the Bills page, press Change treatment, and enter the expense part from last year's tax audit working.",
    "OTHER_PART": "Open the bill and its Tally voucher. If the amount is really an expense, press Change treatment and enter the expense part.",
    "GST_PARTIAL": "Press Rules on the Tax result page and enter the share of GST that could not be claimed.",
    "NOTE_ONLY": "Nothing to do if this is right.",
    "PAN_MISSING": "Ask the vendor for the PAN. Enter it in the Tally ledger, or open the vendor here and type it under More options.",
    "PAN_WRONG": "Check the PAN with the vendor and correct it in Tally.",
    "GSTIN_WRONG": "Check the GSTIN on a recent invoice and correct it in Tally.",
    "PAN_GSTIN": "One of the two is wrong. Check a recent invoice and correct it in Tally.",
    "BILLWISE_OFF": "If this vendor's bills are never kept, open the vendor, More options, and choose 'Without bill references'. Otherwise switch on bill-by-bill in Tally.",
    "VENDOR_DUP": "If both ledgers are the same supplier, open one of them on the Vendors page, More options, 'Join another ledger'.",
    "BILL_NO_REF": "Add the bill number in the Tally entry, then add the Day Book again.",
    "OPEN_NO_BILL": "Get the list of old bills. On the Bills page, save bill details to Excel, fill the sheet 'Opening bills', and add the file.",
    "BILL_DATE": "Check the bill date in the Tally entry.",
    "BILL_DUP": "Look at both entries. If one is a duplicate, remove it in Tally.",
    "PAY_NO_REF": "On the Payments page, double-click this payment to choose the right bill. Or correct it in Tally.",
    "PAY_REF": "On the Payments page, double-click this payment to choose the right bill. Or correct the reference in Tally.",
    "ADVANCE_OPEN": "Nothing to do if this is a genuine advance. If a bill has come, adjust it in Tally.",
    "REFUND_OPEN": "Check which payment was reversed or refunded.",
    "NO_BANK_DATE": "If the cheque cleared in a different year, enter the bank date in Tally's bank reconciliation.",
    "CHEQUE_YEAR_END": "Keep proof of the date the cheque was handed over, for example the vendor's receipt. If it was given after 31 March, choose 'Bank clearing date' under Rules.",
    "OLDEST_FIRST": "Nothing to correct. For large vendors, get a signed statement of account and attach it to the vendor.",
    "DEBIT_BALANCE": "Check for an advance, a bill not entered, or a payment posted to the wrong vendor.",
    "VCH_BALANCE": "Open this voucher in Tally and check it.",
    "VCH_GONE": "If it was deleted in Tally, use 'Remove Tally data' on the Add files page and add the files again.",
    "NOT_IN_MASTERS": "Export Masters from Tally again and add the file.",
    "OTHER_GROUP": "If this is a vendor, add its Tally group in Client details, More options.",
    "STATUS_PENDING": "Ask the vendor for the Udyam certificate, or a declaration that they are not MSME. Add the PDF with Add files.",
    "CATEGORY_GAP": "Ask the vendor for the latest Udyam certificate. It shows the category for each year.",
    "BEFORE_UDYAM": "Ask if the vendor had an earlier registration. If not, nothing to do.",
    "OVER_45": "Nothing to correct. The law allows at most 45 days.",
    "AGREEMENT_PROOF": "Open the vendor and attach the agreement or purchase order under Evidence.",
    "AGREEMENT_ASSUMED": "Get the written agreement or purchase order from these vendors. If there is none, change them to 'No agreement' on the Vendors page.",
    "OPENING_TYPED": "Correct the 'Opening bills' sheet so that it agrees with Tally, and add the file again.",
    "MANUAL_STALE": "Open this payment on the Payments page and match it again.",
    "OPENING_DATE": "Open Client details and type the date.",
    "BEFORE_OPENING": "Check the opening date in Client details.",
    "MONTH_GAP": "Export the Day Book for these months and add it. If there were no entries, mark this resolved.",
    "NO_MASTERS": "Export Masters from Tally and add the file.",
    "BP_DIFF": "Open Compare with Tally on the Problems page to see the difference.",
}

import re
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace
from tkinter import ttk, filedialog, messagebox
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

AUTHOR = "CA HAMSA JANANEE - 222837 "         # type your name between the quotes to show it on the intro page
MAX_BRANCHES = 30
NAME_HEADINGS = ["particulars", "ledger name"]
FIXED_COLUMNS = ["debit", "credit", "gross total"]     # never combined with others
ROWS_TO_SKIP = ["total", "grand total", "closing balance"]
# a heading with any of these words holds details, not amounts
DETAIL_WORDS = {"date", "particulars", "vch", "voucher", "ref", "reference", "gstin",
                "uin", "pan", "number", "narration", "address", "buyer", "supplier",
                "consignee", "quantity"}
# rows with these words in the Status column are highlighted
COLOURS = {"Unmatched": "FFC7CE", "Unmapped": "FFC7CE",
           "Check": "FFEB9C", "Amount differs": "FFD08A",
           "Accepted, amount differs": "FFD08A", "Accepted": "D3EDE9"}
# colours of the screen
NAVY, TEAL, GOLD = "#0E2238", "#0B7A75", "#F2B84B"
PAGE, WHITE, LINE, GREY = "#F5F7FA", "#FFFFFF", "#D5DDE6", "#5B6D80"


file_checks = {}    # for each branch: group heads left out, and does the total agree?


# ---------- PART 1: READING A TALLY FILE ----------

def words(row):
    """The cells of one row as small letters, to compare headings easily.
    'Debit (₹)', 'Debit Amount' and 'Debit Rs.' are all read as 'debit'."""
    cells = [" ".join(str(cell).lower().split()) for cell in row]
    return [re.sub(r"^(debit|credit)( amount| amt\.?)?( ?\(?(₹|rs\.?|inr)\)?)?$", r"\1", cell)
            for cell in cells]


def to_text(column):
    """Turn a column into text, with blank cells as empty text."""
    return column.astype(object).fillna("").astype(str).str.strip()


def to_amount(column, branch, signed=True):
    """Turn a column into numbers. '500.00 Cr' becomes -500, except in the Debit and
    Credit columns, where the column already tells the side. Stop if unreadable."""
    text = to_text(column).str.lower()
    plain = text.str.replace(",", "").str.replace(r"\s*(dr|cr)\.?$", "", regex=True)
    numbers = pd.to_numeric(plain, errors="coerce").astype(float)
    unreadable = column[numbers.isna() & ~plain.isin(["", "-"])]
    if len(unreadable) > 0:
        raise ValueError(f"{branch}: cannot read this amount: {unreadable.iloc[0]}")
    return numbers.where(~text.str.contains(r"cr\.?$"), -numbers) if signed else numbers


def find_headings(sheet, branch):
    """Find the row with Particulars, and the row with Debit and Credit (if any)."""
    for top in range(min(30, len(sheet))):
        cells = words(sheet.iloc[top])
        places = [i for i, cell in enumerate(cells) if cell in NAME_HEADINGS]
        if places and sheet.iloc[top].notna().sum() >= 2:
            # Debit and Credit can be in the same row or up to 3 rows below
            for row in range(top, min(top + 4, len(sheet))):
                below = words(sheet.iloc[row])
                if "debit" in below and "credit" in below:
                    return top, places[0], row
            return top, places[0], None
    raise ValueError(f"{branch}: could not find the heading row with Particulars.")


def read_names(body, place, last_place):
    """The Particulars column. If it only says To/By or Dr/Cr, use the next column."""
    names = to_text(body[place])
    if place + 1 < last_place:
        marker = names.str.lower().isin(["to", "by", "dr", "cr"])
        names = names.where(~marker, to_text(body[place + 1]))
    return names


def read_indents(path, place):
    """How far each name is indented. Tally indents ledgers below their group head."""
    book = load_workbook(path)
    indents = []
    for cells in book.worksheets[0].iter_rows(min_col=place + 1, max_col=place + 1):
        text = str(cells[0].value or "")
        indents.append((cells[0].alignment.indent or 0) + len(text) - len(text.lstrip()))
    book.close()
    return indents


def find_groups(data, indents):
    """Find the group heads, which repeat the amounts of the ledgers below them.
    A line is a group head only if the lines below it are indented further AND they
    add up to the same debit and credit. Also give the groups above each line."""
    level = [indents[i] if i < len(indents) else 0 for i in data.index]
    debit, credit = data["Debit"].fillna(0).tolist(), data["Credit"].fillna(0).tolist()
    is_group, above = [False] * len(data), [[] for _ in level]
    for i in reversed(range(len(level))):       # from the bottom, so inner groups come first
        end = i + 1
        while end < len(level) and level[end] >= level[i] + 2:
            end += 1
        inside = [j for j in range(i + 1, end) if not is_group[j]]
        if inside and all(abs(side[i] - sum(side[j] for j in inside)) < 0.05
                          for side in (debit, credit)):
            is_group[i] = True
            for j in inside:
                above[j].insert(0, data["Particulars"].iloc[i])
    return is_group, [" > ".join(groups) for groups in above]


def read_balances(path, branch):
    """For a trial balance or group: name, debit, credit and balance of each line."""
    sheet = pd.read_excel(path, header=None)
    top, place, row = find_headings(sheet, branch)
    if row is None:
        raise ValueError(f"{branch}: this report type needs Debit and Credit columns. "
                         "For a register, use Line by line or Summary.")
    cells = words(sheet.iloc[row])
    # if there are several Debit/Credit columns, the last pair is the closing one
    debit = len(cells) - 1 - cells[::-1].index("debit")
    credit = len(cells) - 1 - cells[::-1].index("credit")

    body = sheet.iloc[row + 1:]
    names = read_names(body, place, min(debit, credit))
    keep = (names != "") & ~names.str.lower().isin(ROWS_TO_SKIP)
    data = pd.DataFrame({"Branch": branch, "Particulars": names[keep],
                         "Debit": to_amount(body[debit][keep], branch, signed=False),
                         "Credit": to_amount(body[credit][keep], branch, signed=False)})
    data = data.dropna(subset=["Debit", "Credit"], how="all")
    if data.empty:
        raise ValueError(f"{branch}: no amounts were found in this file.")

    # leave out the group heads, so that nothing is counted twice
    is_group, data["Tally Group"] = find_groups(data, read_indents(path, place))
    data = data[[not group for group in is_group]].copy()
    data["Balance"] = data["Debit"].fillna(0) - data["Credit"].fillna(0)

    # compare with the Grand Total printed by Tally, if there is one
    total = body[names.str.lower().isin(["grand total", "total"])].tail(1)
    printed = [to_amount(total[c], branch, signed=False).sum() for c in (debit, credit)]
    agrees = total.empty or (abs(printed[0] - data["Debit"].sum()) < 0.05
                             and abs(printed[1] - data["Credit"].sum()) < 0.05)
    file_checks[branch] = {"groups": sum(is_group), "agrees": agrees}
    return data


def read_lines(path, branch):
    """For a ledger or register: every line with all its columns."""
    sheet = pd.read_excel(path, header=None)
    top, place, row = find_headings(sheet, branch)
    if row is not None and row > top:       # group report with two heading rows
        return read_balances(path, branch).drop(
            columns=["Balance", "Tally Group"]), ["Debit", "Credit"]

    headings = []
    for heading, word in zip(to_text(sheet.iloc[top]), words(sheet.iloc[top])):
        standard = {"debit": "Debit", "credit": "Credit", "particulars": "Particulars",
                    "ledger name": "Particulars", "narration": "Narration"}
        headings.append(standard.get(word, heading))
    filled = [clean(h) for h in headings if h]
    if len(set(filled)) < len(filled):
        raise ValueError(f"{branch}: the same heading appears twice in this file.")

    def is_amount(heading):
        if heading == "" or DETAIL_WORDS & set(re.findall("[a-z]+", heading.lower())):
            return False
        # the running balance of a ledger must not be added up
        return not (heading.lower() == "balance" and "Debit" in headings)

    amount_places = [i for i, h in enumerate(headings) if is_amount(h)]
    if not amount_places:
        raise ValueError(f"{branch}: no amount columns were found.")

    body = sheet.iloc[top + 1:].copy()
    after = place + 1 < len(headings) and headings[place + 1] == ""
    names = read_names(body, place, len(headings) if after else place + 1)
    dates = [i for i, h in enumerate(headings) if h.lower() == "date"]

    # keep lines with an amount; text below a voucher is its narration
    keep, notes, last = [], {}, None
    for index, cells in zip(body.index, body.itertuples(index=False)):
        name = names[index].lower()
        has_amount = any(pd.notna(cells[i]) and str(cells[i]).strip() for i in amount_places)
        if name in ROWS_TO_SKIP or (name == "" and has_amount):
            last = None
        elif has_amount:
            keep.append(index)
            last = index
        elif last is not None and dates and pd.isna(cells[dates[0]]):
            text = " ".join(str(c).strip() for c in cells if pd.notna(c) and str(c).strip())
            notes[last] = (notes.get(last, "") + " " + text).strip()
    if not keep:
        raise ValueError(f"{branch}: no amounts were found in this file.")

    body, names = body.loc[keep], names[keep]
    data = pd.DataFrame({"Branch": branch}, index=keep)
    amounts = []
    for i, heading in enumerate(headings):
        if i == place:
            data[heading] = names
        elif heading == "":
            if (to_text(body[i]) != "").any() and not (after and i == place + 1):
                # keep a column without a heading, but do not total it
                data[f"Extra (column {get_column_letter(i + 1)})"] = body[i]
        elif i in amount_places:
            data[heading] = to_amount(body[i], f"{branch}, {heading}",
                                      signed=heading not in ("Debit", "Credit"))
            amounts.append(heading)
        else:
            data[heading] = body[i]
    if notes:
        own = to_text(data["Narration"]) if "Narration" in data else ""
        data["Narration"] = (own + " " + pd.Series(notes).reindex(keep).fillna("")).str.strip()
    return data, amounts


def clean(value):
    """Make names easy to compare: 'Branch_A ' and 'branch a' become the same."""
    return " ".join(str(value).replace("_", " ").lower().split())


# ---------- PART 2: THE REPORTS ----------
# Each report returns a set of sheets: {sheet name: table}

def read_column_mapping(path):
    """Read the sheet 'Column mapping': which register columns are added together."""
    book = pd.ExcelFile(path)
    found = "Column mapping" in book.sheet_names
    table = book.parse("Column mapping").fillna("") if found else pd.DataFrame()
    book.close()
    if not found:
        return {}
    table.columns = [clean(c) for c in table.columns]
    if "tally column" not in table or "combined column" not in table:
        raise ValueError("The Column mapping sheet needs the headings "
                         "Tally column and Combined column.")
    columns = {}
    for tally, combined in zip(table["tally column"], table["combined column"]):
        tally, combined = clean(tally), str(combined).strip()
        if tally and combined:
            if clean(columns.get(tally, combined)) != clean(combined):
                raise ValueError(f"Column mapping: {tally} has two different combined columns.")
            columns[tally] = combined
    return columns


def read_all(files, columns):
    """Read the lines of every branch, and add together the columns that are mapped.
    'ROUND OFF' and 'Round Off' are always treated as one column."""
    spelling, tables = {}, []
    for branch, path in files:
        data, amounts = read_lines(path, branch)
        details = [h for h in data.columns if h not in amounts]
        table = data[details].rename(
            columns={h: spelling.setdefault(clean(h), h) for h in details})
        groups = {}             # combined column -> the Tally columns that go into it
        for heading in amounts:
            fixed = clean(heading) in FIXED_COLUMNS
            target = heading if fixed else columns.get(clean(heading), heading)
            groups.setdefault(spelling.setdefault(clean(target), target), []).append(heading)
        for target, headings in groups.items():
            if target in table:
                raise ValueError(f"Column mapping: {target} is already used for details. "
                                 "Choose another combined name.")
            table[target] = data[headings].sum(axis=1, min_count=1)
        tables.append((branch, table, list(groups), amounts))
    return tables


def mapping_sheet(tables, columns):
    """List the register columns, so that the user can fill in the blanks and reuse it."""
    names = {}
    for branch, table, combined, amounts in tables:
        for heading in amounts:
            if clean(heading) not in FIXED_COLUMNS:
                names.setdefault(clean(heading), heading)
    if not names:
        return {}
    return {"Column mapping": pd.DataFrame({
        "Tally column": list(names.values()),
        "Combined column": [columns.get(name, "") for name in names]})}


def line_by_line(files, columns={}):
    """Every line of every branch, one below the other, with the branch name."""
    parts, details, amounts, totals = [], [], [], []
    tables = read_all(files, columns)
    for branch, data, branch_amounts, _ in tables:
        parts.append(data)
        amounts += [h for h in branch_amounts if h not in amounts]
        details += [h for h in data.columns if h not in branch_amounts and h not in details]
        totals.append({"Branch": branch, "Lines": len(data), **data[branch_amounts].sum()})

    extra = [h for h in details if h.startswith("Extra (column")]
    details = [h for h in details if h not in extra]
    lines = pd.concat(parts, ignore_index=True)[details + amounts + extra]
    totals = pd.DataFrame(totals)
    grand = {"Branch": "Grand Total", **totals.drop(columns="Branch").sum()}
    totals = pd.concat([totals, pd.DataFrame([grand])], ignore_index=True)
    totals["Lines"] = totals["Lines"].astype(int)
    if "Debit" in amounts and "Credit" in amounts:
        totals["Balance"] = totals["Debit"].fillna(0) - totals["Credit"].fillna(0)
    return {"Line by line": lines, "Branch totals": totals.round(2),
            **mapping_sheet(tables, columns)}


def branch_columns(lines, name, value, branches):
    """Add up the lines: one row per name, one column per branch, and a total."""
    report = lines.pivot_table(index=name, columns="Branch", values=value,
                               aggfunc="sum", fill_value=0, margins=True, margins_name="Total")
    return report[branches + ["Total"]].astype(float).round(2).reset_index()


def debit_and_credit(lines, names, branches):
    """Total debits and total credits side by side: for each branch, and for all."""
    lines = lines.assign(Debit=lines["Debit"].fillna(0), Credit=lines["Credit"].fillna(0))
    added = lines.pivot_table(index=names, columns="Branch", values=["Debit", "Credit"],
                              aggfunc="sum", fill_value=0)
    table = pd.DataFrame(index=added.index)
    for branch in branches:
        table[f"{branch} Debit"] = added["Debit"][branch]
        table[f"{branch} Credit"] = added["Credit"][branch]
    table["Total Debit"] = added["Debit"].sum(axis=1)
    table["Total Credit"] = added["Credit"].sum(axis=1)
    table["Balance"] = table["Total Debit"] - table["Total Credit"]
    grand = {**{name: "" for name in names}, names[-1]: "Grand Total", **table.sum()}
    table = pd.concat([table.reset_index(), pd.DataFrame([grand])], ignore_index=True)
    return table.round(2)


def summary(files, columns={}):
    """One line per name, one column per branch."""
    branches = [branch for branch, path in files]
    everything = read_all(files, columns)
    tables = [table[:3] for table in everything]
    ledgers = [b for b, data, amounts in tables if "Debit" in amounts and "Credit" in amounts]
    if len(ledgers) == len(files):
        lines = pd.concat([read_balances(path, branch) for branch, path in files])
        return {"Summary": branch_columns(lines, "Particulars", "Balance", branches),
                "Debit and Credit": debit_and_credit(lines, ["Particulars"], branches)}
    if ledgers:
        raise ValueError("Some files have Debit and Credit columns and others are registers. "
                         "Consolidate them separately.")

    # a register: use Gross Total for each party, and also total every ledger column
    for branch, data, amounts in tables:
        if "gross total" not in [h.lower() for h in amounts]:
            raise ValueError(f"{branch}: Summary needs a Gross Total column. "
                             "Use Line by line for this file.")
    lines = pd.concat([data for branch, data, amounts in tables])
    gross = next(h for h in tables[0][2] if h.lower() == "gross total")
    ledger = pd.concat([data[amounts].sum().rename_axis("Column").reset_index(name="Amount")
                        .assign(Branch=branch) for branch, data, amounts in tables])
    order = list(dict.fromkeys(h for branch, data, amounts in tables for h in amounts))
    by_column = ledger.pivot_table(index="Column", columns="Branch", values="Amount",
                                   aggfunc="sum", fill_value=0).loc[order, branches]
    by_column["Total"] = by_column.sum(axis=1)
    return {"Summary": branch_columns(lines, "Particulars", gross, branches),
            "Column totals": by_column.astype(float).round(2).reset_index(),
            **mapping_sheet(everything, columns)}


def read_mapping(path):
    """Read the mapping sheet: which report head each ledger belongs to."""
    book = pd.ExcelFile(path)
    sheet = "Mapping" if "Mapping" in book.sheet_names else book.sheet_names[0]
    table = book.parse(sheet).fillna("")
    book.close()
    table.columns = [clean(c) for c in table.columns]
    if "ledger name" not in table or "report head" not in table:
        raise ValueError("The mapping file needs the headings Ledger Name and Report Head.")
    by_branch, by_name = {}, {}
    for row in table.to_dict("records"):
        head = (str(row["report head"]).strip(), str(row.get("statement", "")).strip())
        if head[0]:
            ledger = clean(row["ledger name"])
            by_branch[clean(row.get("branch", "")), ledger] = head
            by_name.setdefault(ledger, set()).add(head)
    return by_branch, by_name


def trial_balance(files, mapping_path):
    """Every ledger of every branch with its report head, then the consolidated total."""
    by_branch, by_name = read_mapping(mapping_path) if mapping_path else ({}, {})

    def find_head(branch, ledger):
        exact = by_branch.get((clean(branch), clean(ledger)))
        if exact:
            return exact
        # otherwise use the ledger name alone, if it always has the same head
        options = by_name.get(clean(ledger), set())
        return next(iter(options)) if len(options) == 1 else None

    def head_of(branch, ledger, groups):
        head = find_head(branch, ledger)
        if head:
            return *head, "Mapped"
        # the ledger is not in the mapping file: use its Tally group, the nearest first
        for group in reversed(groups.split(" > ")):
            head = find_head(branch, group) if group else None
            if head:
                return *head, "Mapped by group"
        return "Unmapped", "", "Unmapped"

    lines = pd.concat([read_balances(path, branch) for branch, path in files],
                      ignore_index=True).rename(columns={"Particulars": "Ledger Name"})
    heads = [head_of(*line) for line in
             zip(lines["Branch"], lines["Ledger Name"], lines["Tally Group"])]
    lines["Report Head"], lines["Statement"], lines["Status"] = map(list, zip(*heads))

    names = [branch for branch, path in files]
    total = lines.pivot_table(index=["Statement", "Report Head"], columns="Branch",
                              values="Balance", aggfunc="sum", fill_value=0)[names]
    total["Total"] = total.sum(axis=1)
    total = total.astype(float).round(2).reset_index()
    grand = {"Statement": "", "Report Head": "Grand Total",
             **total[names + ["Total"]].sum().round(2)}
    total = pd.concat([total, pd.DataFrame([grand])], ignore_index=True)
    total["Status"] = ["Unmapped" if h == "Unmapped" else "" for h in total["Report Head"]]

    sides = debit_and_credit(lines, ["Statement", "Report Head"], names)
    sides["Status"] = total["Status"]

    lines = lines.sort_values(["Statement", "Report Head"], kind="stable")
    mapping = lines[["Branch", "Ledger Name", "Report Head", "Statement"]].copy()
    mapping["Report Head"] = mapping["Report Head"].replace("Unmapped", "")
    group = ["Tally Group"] if (lines["Tally Group"] != "").any() else []
    lines = lines[["Status", "Branch"] + group + ["Ledger Name", "Report Head", "Statement",
                                                  "Debit", "Credit", "Balance"]]
    return {"Line by line": lines, "Consolidated": total,
            "Debit and Credit": sides, "Mapping": mapping}


def read_entries(branch, path):
    """The lines of one inter-branch ledger, ready for matching."""
    data, _ = read_lines(path, branch)
    if "Debit" not in data or "Credit" not in data:
        raise ValueError(f"{branch}: reconciliation needs a ledger with Debit and Credit.")

    def column(test):
        return next((c for c in data.columns if test(c.lower())), None)

    date = column(lambda c: c == "date")
    voucher = column(lambda c: c in ("vch no.", "voucher no.", "vch no", "voucher number"))
    reference = column(lambda c: {"ref", "reference"} & set(re.findall("[a-z]+", c))
                       and "date" not in c)

    def text(line, heading):
        value = line.get(heading)
        if value is None or pd.isna(value):
            return ""
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return str(value).strip()

    entries = []
    for line in data.to_dict("records"):
        debit = 0 if pd.isna(line["Debit"]) else line["Debit"]
        credit = 0 if pd.isna(line["Credit"]) else line["Credit"]
        if round(debit - credit, 2) != 0:
            entries.append({
                "Branch": branch,
                "Date": pd.to_datetime(line.get(date), errors="coerce", dayfirst=True),
                "Particulars": line["Particulars"], "Vch No.": text(line, voucher),
                "Reference": text(line, reference), "Narration": text(line, "Narration"),
                "Amount": round(debit - credit, 2)})
    return entries


def is_opening(entry):
    return entry["Particulars"].lower().startswith("opening balance")


def quoted_in(reference, narration):
    """Is this reference number written inside the other branch's narration?"""
    reference = re.escape(reference.lower())
    return len(reference) >= 3 and re.search(
        rf"(?<![a-z0-9]){reference}(?![a-z0-9])", narration.lower()) is not None


def same_reference(a, b, use_voucher=True):
    if a["Reference"] and a["Reference"].lower() == b["Reference"].lower():
        return True
    fields = ["Reference", "Vch No."] if use_voucher else ["Reference"]
    numbers_a, numbers_b = [{x[f].lower() for f in fields if x[f]} for x in (a, b)]
    return bool(numbers_a & numbers_b
                or any(quoted_in(n, b["Narration"]) for n in numbers_a)
                or any(quoted_in(n, a["Narration"]) for n in numbers_b))


def same_narration(a, b):
    a, b = clean(a["Narration"]), clean(b["Narration"])
    return bool(a and b) and (a == b or (min(len(a), len(b)) >= 8 and (a in b or b in a)))


# (matched on, amount must agree, test, status) - the strongest evidence comes first
MATCHING_STEPS = [
    ("Opening balance", True, lambda a, b: is_opening(a) and is_opening(b), "Matched"),
    ("Reference + amount", True, same_reference, "Matched"),
    ("Narration + amount", True, same_narration, "Matched"),
    ("Amount only", True, lambda a, b: True, "Check"),
    ("Reference only", False, lambda a, b: same_reference(a, b, False), "Amount differs"),
    ("Narration only", False, same_narration, "Amount differs"),
]


def reconciliation(files):
    """Match each debit in one branch with a credit in another branch."""
    entries = [entry for branch, path in files for entry in read_entries(branch, path)]
    debits = [e for e in entries if e["Amount"] > 0]
    credits = [e for e in entries if e["Amount"] < 0]

    def days_apart(a, b):
        gap = a["Date"] - b["Date"]
        return 9999 if pd.isna(gap) else abs(gap.days)

    pairs = []
    for matched_on, same_amount, test, status in MATCHING_STEPS:
        by_amount = {}
        for j, c in enumerate(credits):
            if "Status" not in c:
                by_amount.setdefault(-c["Amount"], []).append(j)
        everything = [j for group in by_amount.values() for j in group]
        possible = []
        for i, d in enumerate(debits):
            if "Status" in d:
                continue
            for j in by_amount.get(d["Amount"], []) if same_amount else everything:
                c = credits[j]
                if d["Branch"] == c["Branch"] or is_opening(d) != is_opening(c):
                    continue
                if test(d, c):
                    possible.append((days_apart(d, c), i, j))
        for _, i, j in sorted(possible):        # nearest dates are paired first
            if "Status" not in debits[i] and "Status" not in credits[j]:
                debits[i]["Status"] = credits[j]["Status"] = status
                pairs.append((status, matched_on, debits[i], credits[j]))
    pairs += [("Unmatched", "", d, None) for d in debits if "Status" not in d]
    pairs += [("Unmatched", "", None, c) for c in credits if "Status" not in c]

    fields = ["Branch", "Date", "Particulars", "Vch No.", "Reference", "Narration"]
    table = []
    for status, matched_on, d, c in pairs:
        row = {"Status": status, "Matched on": matched_on}
        row.update({f"Debit: {f}": d[f] if d else None for f in fields})
        row["Debit amount"] = d["Amount"] if d else 0.0
        row.update({f"Credit: {f}": c[f] if c else None for f in fields})
        row["Credit amount"] = -c["Amount"] if c else 0.0
        row["Difference"] = round(row["Debit amount"] - row["Credit amount"], 2)
        table.append(row)
    table = pd.DataFrame(table)

    counts = []
    for branch, path in files:
        own = [e for e in entries if e["Branch"] == branch]
        row = {"Branch": branch, "Lines": len(own)}
        for status in ["Matched", "Check", "Amount differs", "Unmatched"]:
            row[status] = sum(e.get("Status", "Unmatched") == status for e in own)
        row["Closing balance"] = float(round(sum(e["Amount"] for e in own), 2))
        counts.append(row)
    counts = pd.DataFrame(counts)
    grand = {"Branch": "Total (balance should be zero)", **counts.drop(columns="Branch").sum()}
    counts = pd.concat([counts, pd.DataFrame([grand])], ignore_index=True)
    whole = ["Lines", "Matched", "Check", "Amount differs", "Unmatched"]
    counts[whole] = counts[whole].astype(int)
    counts["Closing balance"] = counts["Closing balance"].round(2)
    return {"Reconciliation": table,
            "To be checked": table[table["Status"] != "Matched"],
            "Branch totals": counts}


def apply_decision(report, chosen, accept):
    """Accept or reject the suggested pairs in the chosen lines of a reconciliation.
    Accept: the pair is confirmed. Reject: it becomes two unmatched entries again."""
    lines, done = [], 0
    for number, line in enumerate(report["Reconciliation"].to_dict("records")):
        if number not in chosen or line["Status"] not in ("Check", "Amount differs"):
            lines.append(line)
            continue
        done += 1
        if accept:
            # a pair with a difference still needs a correcting entry, so it stays listed
            differs = line["Status"] == "Amount differs"
            lines.append({**line, "Status": "Accepted, amount differs" if differs
                          else "Accepted"})
            continue
        for keep, drop, sign in (("Debit", "Credit", 1), ("Credit", "Debit", -1)):
            half = {h: None if h.startswith(f"{drop}: ") else v for h, v in line.items()}
            half.update({"Status": "Unmatched", "Matched on": "Suggestion rejected",
                         f"{drop} amount": 0.0, "Difference": sign * line[f"{keep} amount"]})
            lines.append(half)
    table = pd.DataFrame(lines)

    # count the lines of each branch again
    totals = report["Branch totals"].copy()
    if "Accepted" not in totals:
        totals.insert(totals.columns.get_loc("Matched") + 1, "Accepted", 0)
    groups = {"Matched": ["Matched"], "Accepted": ["Accepted"], "Check": ["Check"],
              "Amount differs": ["Amount differs", "Accepted, amount differs"],
              "Unmatched": ["Unmatched"]}
    for heading, statuses in groups.items():
        part = table[table["Status"].isin(statuses)]
        counts = [int((part["Debit: Branch"] == b).sum() + (part["Credit: Branch"] == b).sum())
                  for b in totals["Branch"].iloc[:-1]]
        totals[heading] = counts + [sum(counts)]
    return {"Reconciliation": table,
            "To be checked": table[~table["Status"].isin(["Matched", "Accepted"])],
            "Branch totals": totals}, done


# ---------- PART 3: SHOWING AND SAVING ----------

def as_text(value):
    """How one cell is shown on the screen."""
    if value is None or pd.isna(value):
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%d-%b-%y")
    return str(value)


def is_total(row):
    """Is this a total line? Its first or second cell says so."""
    return any(str(cell).lower().startswith(("grand total", "total (balance"))
               or str(cell).lower() == "total" for cell in row[:2])


def show(page, report):
    """Show each sheet of the report in its own tab."""
    tabs = page.tabs
    page.tables.clear()
    for tab in tabs.tabs():
        tabs.nametowidget(tab).destroy()
    for sheet_name, data in report.items():
        frame = ttk.Frame(tabs, style="Card.TFrame")
        tabs.add(frame, text=f"{sheet_name} ({len(data)})")
        table = ttk.Treeview(frame, show="headings", columns=list(data.columns))
        across = ttk.Scrollbar(frame, orient="horizontal", command=table.xview)
        down = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(xscrollcommand=across.set, yscrollcommand=down.set)
        across.pack(side="bottom", fill="x")
        down.pack(side="right", fill="y")
        table.pack(fill="both", expand=True)
        page.tables[str(frame)] = table

        decimals = [pd.api.types.is_float_dtype(data[h]) for h in data.columns]
        lines = [[f"{value:,.2f}" if is_number and pd.notna(value) else as_text(value)
                  for value, is_number in zip(row, decimals)]
                 for row in data.itertuples(index=False)]
        for place, (heading, is_number) in enumerate(zip(data.columns, decimals)):
            side = "e" if is_number else "w"
            longest = max([len(heading)] + [len(line[place]) for line in lines[:300]])
            table.heading(heading, text=heading, anchor=side)
            table.column(heading, width=min(max(longest * (8 if is_number else 9) + 24, 80), 300),
                         stretch=False, anchor=side)

        table.tag_configure("striped", background="#F0F4F8")
        table.tag_configure("total", background="#DCE6F0", font=("Segoe UI", 10, "bold"))
        for status, colour in COLOURS.items():
            table.tag_configure(status, background=f"#{colour}")
        statuses = data["Status"] if "Status" in data else [""] * len(data)
        for number, (line, status) in enumerate(zip(lines, statuses)):
            if status in COLOURS:
                tag = status
            elif is_total(line):
                tag = "total"
            else:
                tag = "striped" if number % 2 else ""
            table.insert("", "end", tags=(tag,), values=line, text=str(data.index[number]))


def show_figures(page, report, branches):
    """Fill the three key figures above the table."""
    main = report.get("Line by line", report.get("Reconciliation"))
    marked = sum(status in COLOURS and status != "Accepted"
                 for status in main["Status"]) if "Status" in main else 0
    last = marked if page.marks else len(report)
    for box, value in zip(page.figures, (branches, len(main), last)):
        box.set(f"{value:,}")


def save(report, path):
    """Save each sheet, with headings in bold and problem rows highlighted."""
    with pd.ExcelWriter(path, engine="openpyxl", datetime_format="DD-MMM-YY") as output:
        for sheet_name, data in report.items():
            data.to_excel(output, sheet_name=sheet_name, index=False)
            sheet = output.sheets[sheet_name]
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for number, heading in enumerate(data.columns, start=1):
                cell = sheet.cell(1, number)
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor=NAVY[1:])
                sheet.column_dimensions[cell.column_letter].width = max(15, len(heading) + 4)
                if pd.api.types.is_float_dtype(data[heading]):
                    for row in range(2, len(data) + 2):
                        sheet.cell(row, number).number_format = "#,##0.00"
            for row, line in enumerate(data.itertuples(index=False), start=2):
                if is_total(line):
                    for number in range(1, len(data.columns) + 1):
                        sheet.cell(row, number).font = Font(bold=True)
            if "Status" in data:
                for row, status in enumerate(data["Status"], start=2):
                    if status in COLOURS:
                        fill = PatternFill("solid", fgColor=COLOURS[status])
                        for number in range(1, len(data.columns) + 1):
                            sheet.cell(row, number).fill = fill


# ---------- PART 4: WHAT THE BUTTONS DO ----------
# Each report has its own page, with its own files, mapping and result.

def add_branch(page):
    """Add one more branch line to the page."""
    if len(page.rows) >= MAX_BRANCHES:
        messagebox.showwarning("Limit", f"You can add up to {MAX_BRANCHES} branches.")
        return None
    used = [row[0].get() for row in page.rows]
    number = 1
    while f"Branch {number}" in used:
        number += 1
    name = tk.StringVar(value=f"Branch {number}")
    path = tk.StringVar()
    shown = tk.StringVar(value="No file chosen yet")    # short version: folder / file name
    path.trace_add("write", lambda *_: shown.set(
        " / ".join(Path(path.get()).parts[-2:]) or "No file chosen yet"))

    line = ttk.Frame(page.branch_list, style="Card.TFrame")
    line.pack(fill="x", pady=(0, 8))
    row = (name, path, line)
    top = ttk.Frame(line, style="Card.TFrame")
    top.pack(fill="x")
    ttk.Button(top, text="Remove", style="Small.TButton",
               command=lambda: remove_branch(page, row)).pack(side="right")
    ttk.Button(top, text="Upload Excel", style="Small.TButton",
               command=lambda: choose_file(row)).pack(side="right", padx=6)
    ttk.Entry(top, textvariable=name).pack(side="left", fill="x", expand=True)
    ttk.Label(line, textvariable=shown, style="Hint.TLabel").pack(anchor="w", pady=(2, 0))
    page.rows.append(row)
    return row


def remove_branch(page, row):
    page.rows.remove(row)
    row[2].destroy()


def set_file(row, path):
    """Put a file on a branch line. The file name becomes the branch name."""
    row[0].set(Path(path).stem.replace("_", " "))
    row[1].set(path)


def choose_file(row):
    path = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx")])
    if path:
        set_file(row, path)


def choose_many(page):
    for path in filedialog.askopenfilenames(filetypes=[("Excel files", "*.xlsx")]):
        empty = [row for row in page.rows if row[1].get() == ""]
        row = empty[0] if empty else add_branch(page)
        if row is None:         # the limit was reached
            return
        set_file(row, path)


def choose_mapping(page):
    path = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx")])
    if path:
        page.mapping_file.set(path)


def run(page):
    """Check the files, make the report of this page and show it."""
    # branches without a file are ignored
    files = [(row[0].get().strip(), row[1].get()) for row in page.rows if row[1].get()]
    names = [name.lower() for name, path in files]
    paths = [path for name, path in files]
    if len(files) < 2:
        messagebox.showwarning("Missing", "Choose Excel files for at least two branches.")
        return
    if "" in names:
        messagebox.showwarning("Missing", "Enter a name for every branch that has a file.")
        return
    if len(set(names)) < len(names) or len(set(paths)) < len(paths):
        messagebox.showwarning("Repeated", "Two branches have the same name or the same file.")
        return

    if page.history and not messagebox.askyesno(
            "Start again?", "Consolidating again removes your Accept and Reject decisions.\n"
                            "Do you want to continue?"):
        return

    kind = page.kind
    mapping = page.mapping_file.get()
    file_checks.clear()
    try:
        if kind == "Trial balance":
            report = trial_balance(files, mapping)
        elif kind == "Reconciliation":
            report = reconciliation(files)
        else:
            columns = read_column_mapping(mapping) if mapping else {}
            report = line_by_line(files, columns)
            if kind == "Summary":
                # the summary sheets first, then every line behind them
                report = {**summary(files, columns), **report}
        show(page, report)
        show_figures(page, report, len(files))
        # keep the report ready for the Download button
        name = page.report_name.get().strip()
        name = name if name.lower() == kind.lower() else f"{name} - {kind}"
        page.latest.clear()
        page.history.clear()
        page.latest.update(report=report, name=f"{name}.xlsx")
        page.download_button.state(["!disabled"])
        left_out = sum(check["groups"] for check in file_checks.values())
        note = f"{left_out} group heads left out, to avoid double counting. " if left_out else ""
        page.message.set(f"{kind} report ready. {note}Click Download Excel to save it.")
        differ = [branch for branch, check in file_checks.items() if not check["agrees"]]
        if kind == "Trial balance" and differ:
            messagebox.showwarning("Please check", "The ledgers do not add up to Tally's Grand "
                                   "Total in: " + ", ".join(differ) + ".\nCheck these files "
                                   "before using the report.")
    except PermissionError as error:
        messagebox.showerror("File is open", f"Close this file in Excel and try again:\n"
                                             f"{error.filename}")
    except Exception as error:
        messagebox.showerror("Could not consolidate", str(error))


def refresh(page, report):
    """Show the changed reconciliation, and stay on the same tab."""
    place = page.tabs.index("current")
    page.latest["report"] = report
    show(page, report)
    show_figures(page, report, len(report["Branch totals"]) - 1)
    page.tabs.select(place)


def decide(page, accept):
    """The Accept and Reject buttons, for the lines selected in the table."""
    table = page.tables.get(page.tabs.select())
    chosen = {int(table.item(line, "text")) for line in table.selection()} if table else set()
    on_totals = page.tabs.tab("current", "text").startswith("Branch totals")
    done = 0
    if page.latest and chosen and not on_totals:
        before = page.latest["report"]
        report, done = apply_decision(before, chosen, accept)
    if not done:
        messagebox.showinfo("Select a suggestion", "First click a line with the status Check "
                            "or Amount differs.\nHold Ctrl to select more than one.")
        return
    page.history.append(before)
    refresh(page, report)
    page.message.set(f"{done} suggestion(s) {'accepted' if accept else 'rejected'}. "
                     "Click Download Excel to save your decisions.")


def undo(page):
    """Take back the last Accept or Reject."""
    if page.history:
        refresh(page, page.history.pop())
        page.message.set("The last decision was taken back.")


def download(page):
    """Save the report on this page as an Excel file."""
    if not page.latest:
        return
    path = filedialog.asksaveasfilename(
        defaultextension=".xlsx", filetypes=[("Excel files", "*.xlsx")],
        initialfile=page.latest["name"])
    if not path:
        return
    try:
        save(page.latest["report"], path)
        page.message.set(f"Saved: {path}")
        messagebox.showinfo("Done", f"Report saved:\n{path}")
    except PermissionError:
        messagebox.showerror("File is open", f"Close this file in Excel and try again:\n{path}")
    except Exception as error:
        messagebox.showerror("Could not save", str(error))


def open_page(name):
    """Show one page and hide the others."""
    current.set(name)
    for frame in frames.values():
        frame.pack_forget()
    frames[name].pack(fill="both", expand=True)


# ---------- PART 5: THE SCREEN ----------

# the four report pages: kind, heading, what it does, first report name,
# hint for the mapping file (blank = not used), what the report contains
REPORTS = [
    ("Line by line", "Line by line",
     "Every entry of every branch in one list, with the branch name beside it.",
     "Sundry Debtors", "Optional: to combine register columns",
     "Every line, and the total of each branch"),
    ("Summary", "Summary",
     "One line for each party, with debits and credits shown branch by branch.",
     "Sundry Debtors", "Optional: to combine register columns",
     "Summary, debits and credits, and every line behind them"),
    ("Trial balance", "Trial balance",
     "Ledgers from every branch, brought together under common report heads.",
     "Trial Balance", "Links each ledger to a report head",
     "Every ledger, the consolidated trial balance, and the mapping"),
    ("Reconciliation", "Inter-branch reconciliation",
     "Entries matched between branches, with the differences highlighted.",
     "Inter-Branch", "",
     "Matched entries, entries to be checked, and branch balances"),
]
STEPS = [("Choose", "Open the page of the report you need"),
         ("Upload", "Add one Excel file for each branch"),
         ("Consolidate", "See the result and download it as Excel")]

window = tk.Tk()
window.title("Multi-Branch Tally Report Consolidator")
wide = min(1280, window.winfo_screenwidth() - 40)
high = min(800, window.winfo_screenheight() - 100)
window.geometry(f"{wide}x{high}+{(window.winfo_screenwidth() - wide) // 2}+20")
window.minsize(min(1180, wide), min(640, high))
window.configure(background=PAGE)

# --- how everything looks ---
style = ttk.Style()
style.theme_use("clam")
style.configure(".", font=("Segoe UI", 10), background=PAGE, foreground=NAVY)
style.configure("Card.TFrame", background=WHITE)
style.configure("TLabel", background=WHITE)
style.configure("Step.TLabel", font=("Segoe UI", 11, "bold"))
style.configure("Hint.TLabel", font=("Segoe UI", 9), foreground=GREY)
style.configure("Status.TLabel", background=PAGE, foreground=GREY)
style.configure("TEntry", fieldbackground=WHITE, bordercolor=LINE, lightcolor=WHITE, padding=5)

style.configure("TButton", background="#E6ECF2", borderwidth=0, relief="flat",
                padding=(12, 6), focuscolor=TEAL)
style.map("TButton", background=[("active", "#D3DDE7")])
style.configure("Small.TButton", font=("Segoe UI", 9), padding=(8, 5))
style.configure("Main.TButton", background=TEAL, foreground=WHITE,
                font=("Segoe UI", 12, "bold"), padding=(12, 10))
style.map("Main.TButton", background=[("active", "#095F5B")], foreground=[("active", WHITE)])

style.configure("Download.TButton", background=GOLD, foreground=NAVY,
                font=("Segoe UI", 12, "bold"), padding=(12, 10))
style.map("Download.TButton",
          background=[("disabled", "#E6ECF2"), ("active", "#E0A32F")],
          foreground=[("disabled", "#8A99A8")])

style.configure("Accept.TButton", background=TEAL, foreground=WHITE)
style.map("Accept.TButton", background=[("active", "#095F5B")])
style.configure("Reject.TButton", background="#B3403A", foreground=WHITE)
style.map("Reject.TButton", background=[("active", "#8F302B")])

# the menu at the top: the open page is shown in gold
style.configure("Menu.Toolbutton", background=NAVY, foreground="#C9D5E1", padding=(12, 8),
                font=("Segoe UI", 10, "bold"), borderwidth=0, relief="flat")
style.map("Menu.Toolbutton",
          background=[("selected", GOLD), ("active", "#1D3A57")],
          foreground=[("selected", NAVY), ("active", WHITE)])

style.configure("Treeview", background=WHITE, fieldbackground=WHITE, rowheight=26, borderwidth=0,
                bordercolor=LINE, lightcolor=WHITE, darkcolor=WHITE)
style.configure("Treeview.Heading", background=NAVY, foreground=WHITE, relief="flat",
                font=("Segoe UI", 10, "bold"), padding=(6, 6))
style.map("Treeview.Heading", background=[("active", NAVY)])
style.map("Treeview", background=[("selected", TEAL)], foreground=[("selected", WHITE)])
style.configure("TNotebook", background=PAGE, borderwidth=0, bordercolor=LINE,
                lightcolor=PAGE, darkcolor=PAGE, tabmargins=0)
style.configure("TNotebook.Tab", background="#DDE5ED", padding=(14, 7), borderwidth=0,
                bordercolor=PAGE, lightcolor="#DDE5ED")
style.map("TNotebook.Tab", background=[("selected", NAVY)], foreground=[("selected", WHITE)],
          padding=[("selected", (14, 7))], expand=[("selected", 0)],
          lightcolor=[("selected", NAVY)])
for direction in ("Vertical", "Horizontal"):
    style.configure(f"{direction}.TScrollbar", background="#C3CEDA", troughcolor=PAGE,
                    borderwidth=0, arrowcolor=GREY, bordercolor=PAGE,
                    lightcolor="#C3CEDA", darkcolor="#C3CEDA", gripcount=0)
    # fade the scrollbar when there is nothing to scroll
    style.map(f"{direction}.TScrollbar", background=[("disabled", PAGE)],
              arrowcolor=[("disabled", PAGE)], lightcolor=[("disabled", PAGE)],
              darkcolor=[("disabled", PAGE)])


def text(parent, words, size=10, colour=NAVY, bold=False, **place):
    """Write some words on a coloured frame. Long text moves to the next line."""
    label = tk.Label(parent, text=words, background=parent["background"], foreground=colour,
                     font=("Segoe UI", size, "bold" if bold else "normal"),
                     justify="left", anchor="w")
    label.bind("<Configure>", lambda e: label.configure(wraplength=e.width))
    label.pack(fill="x", **place)
    return label


# --- the menu at the top of every page ---
current = tk.StringVar(value="Home")
frames, pages = {}, {}
band = tk.Frame(window, background=NAVY, padx=24, pady=10)
band.pack(fill="x")
tk.Label(band, text="Tally Report Consolidator", background=NAVY, foreground=WHITE,
         font=("Segoe UI", 13, "bold")).pack(side="left")
menu = tk.Frame(band, background=NAVY)
menu.pack(side="right")
for name in ["Home"] + [report[0] for report in REPORTS]:
    ttk.Radiobutton(menu, text=name, value=name, variable=current, style="Menu.Toolbutton",
                    command=lambda name=name: open_page(name)).pack(side="left", padx=2)


def build_home():
    """The intro page: what the tool does, the four reports, and the three steps."""
    home = tk.Frame(window, background=PAGE)
    frames["Home"] = home
    hero = tk.Frame(home, background=NAVY, padx=40, pady=18)
    hero.pack(fill="x")
    text(hero, "Multi-Branch Tally Report Consolidator", 28, WHITE, bold=True)
    text(hero, "Many branch files in, one report out, with every entry traceable to its branch",
         13, "#C9D5E1", pady=(4, 0))
    if AUTHOR:
        text(hero, AUTHOR, 11, GOLD, bold=True, pady=(12, 0))
    tk.Frame(home, background=GOLD, height=4).pack(fill="x")

    body = tk.Frame(home, background=PAGE, padx=40, pady=14)
    body.pack(fill="both", expand=True)
    text(body, "Choose a report", 14, bold=True)
    cards = tk.Frame(body, background=PAGE)
    cards.pack(fill="x", pady=(8, 16))
    cards.columnconfigure((0, 1, 2, 3), weight=1, uniform="card")
    for place, (kind, heading, about, *_) in enumerate(REPORTS):
        card = tk.Frame(cards, background=WHITE)
        card.grid(row=0, column=place, sticky="nsew", padx=(0 if place == 0 else 14, 0))
        tk.Frame(card, background=TEAL, height=5).pack(fill="x")
        inner = tk.Frame(card, background=WHITE, padx=18, pady=14)
        inner.pack(fill="both", expand=True)
        ttk.Button(inner, text="Open", style="Main.TButton",
                   command=lambda kind=kind: open_page(kind)).pack(side="bottom", fill="x",
                                                                  pady=(14, 0))
        text(inner, kind, 13, bold=True)
        text(inner, about, 10, GREY, pady=(6, 0))

    text(body, "How it works", 14, bold=True)
    strip = tk.Frame(body, background=PAGE)
    strip.pack(fill="x", pady=(8, 0))
    strip.columnconfigure((0, 1, 2), weight=1, uniform="step")
    for place, (heading, about) in enumerate(STEPS):
        step = tk.Frame(strip, background="#E6ECF2", padx=16, pady=12)
        step.grid(row=0, column=place, sticky="nsew", padx=(0 if place == 0 else 14, 0))
        tk.Label(step, text=place + 1, background=GOLD, foreground=NAVY, width=3,
                 font=("Segoe UI", 13, "bold"), pady=4).pack(side="left", padx=(0, 14))
        words = tk.Frame(step, background="#E6ECF2")
        words.pack(side="left", fill="x", expand=True)
        text(words, heading, 11, bold=True)
        text(words, about, 9, GREY)


def build_report_page(kind, heading, about, first_name, mapping_hint, contents):
    """One report page: the steps on the left, the result on the right."""
    frame = tk.Frame(window, background=PAGE)
    frames[kind] = frame
    page = SimpleNamespace(kind=kind, rows=[], latest={}, figures=[], tables={}, history=[],
                           marks=kind in ("Trial balance", "Reconciliation"),
                           report_name=tk.StringVar(value=first_name),
                           mapping_file=tk.StringVar(), message=tk.StringVar(value="Ready"))
    pages[kind] = page
    tk.Frame(frame, background=GOLD, height=4).pack(fill="x")
    title = tk.Frame(frame, background=PAGE, padx=20)
    title.pack(fill="x", pady=(12, 0))
    text(title, heading, 17, bold=True)
    text(title, about, 10, GREY)
    ttk.Label(frame, textvariable=page.message, style="Status.TLabel").pack(
        side="bottom", anchor="w", padx=20, pady=(0, 8))

    # --- left side: the steps ---
    left = ttk.Frame(frame, style="Card.TFrame", padding=18, width=470)
    left.pack(side="left", fill="y", padx=(20, 10), pady=(12, 8))
    left.pack_propagate(False)
    ttk.Label(left, text="1. Name the report", style="Step.TLabel").pack(anchor="w")
    ttk.Entry(left, textvariable=page.report_name).pack(fill="x", pady=(8, 0))
    if mapping_hint:
        shown = tk.StringVar(value=mapping_hint)
        page.mapping_file.trace_add("write", lambda *_: shown.set(
            Path(page.mapping_file.get()).name or mapping_hint))
        line = ttk.Frame(left, style="Card.TFrame")
        line.pack(fill="x", pady=(10, 0))
        ttk.Button(line, text="Upload mapping",
                   command=lambda: choose_mapping(page)).pack(side="left")
        ttk.Label(line, textvariable=shown, style="Hint.TLabel").pack(side="left", padx=10)

    tk.Frame(left, background=LINE, height=1).pack(fill="x", pady=14)
    ttk.Label(left, text="2. Upload one file for each branch",
              style="Step.TLabel").pack(anchor="w")
    buttons = ttk.Frame(left, style="Card.TFrame")
    buttons.pack(fill="x", pady=(8, 10))
    ttk.Button(buttons, text="Upload several files",
               command=lambda: choose_many(page)).pack(side="left")
    ttk.Button(buttons, text="Add branch",
               command=lambda: add_branch(page)).pack(side="left", padx=8)

    actions = ttk.Frame(left, style="Card.TFrame")
    actions.pack(side="bottom", fill="x", pady=(12, 0))
    actions.columnconfigure((0, 1), weight=1, uniform="action")
    ttk.Button(actions, text="3. Consolidate", style="Main.TButton",
               command=lambda: run(page)).grid(row=0, column=0, sticky="ew", padx=(0, 4))
    page.download_button = ttk.Button(actions, text="Download Excel", style="Download.TButton",
                                      command=lambda: download(page))
    page.download_button.grid(row=0, column=1, sticky="ew", padx=(4, 0))
    page.download_button.state(["disabled"])

    # the branch lines sit in a box that scrolls, so that 30 branches can fit
    box = ttk.Frame(left, style="Card.TFrame")
    box.pack(fill="both", expand=True)
    canvas = tk.Canvas(box, height=100, highlightthickness=0, background=WHITE)
    scroll = ttk.Scrollbar(box, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y", padx=(6, 0))
    canvas.pack(side="left", fill="both", expand=True)
    page.canvas = canvas
    page.branch_list = ttk.Frame(canvas, style="Card.TFrame")
    inside = canvas.create_window(0, 0, window=page.branch_list, anchor="nw")
    page.branch_list.bind("<Configure>",
                          lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(inside, width=e.width))
    for _ in range(3):          # start with three lines; more can be added
        add_branch(page)

    # --- right side: key figures and the report ---
    right = ttk.Frame(frame)
    right.pack(side="left", fill="both", expand=True, padx=(10, 20), pady=(12, 8))
    strip = ttk.Frame(right)
    strip.pack(fill="x", pady=(0, 14))
    strip.columnconfigure((0, 1, 2), weight=1, uniform="figure")
    last = "Highlighted to check" if page.marks else "Sheets in the report"
    for place, label in enumerate(["Branches", "Lines in the report", last]):
        value = tk.StringVar(value="–")
        card = tk.Frame(strip, background=WHITE, padx=18, pady=8)
        card.grid(row=0, column=place, sticky="ew", padx=(0 if place == 0 else 12, 0))
        tk.Label(card, textvariable=value, background=WHITE, foreground=TEAL,
                 font=("Segoe UI", 20, "bold")).pack(anchor="w")
        tk.Label(card, text=label, background=WHITE, foreground=GREY,
                 font=("Segoe UI", 9)).pack(anchor="w")
        page.figures.append(value)

    if kind == "Reconciliation":
        choice = ttk.Frame(right, style="Card.TFrame", padding=(14, 8))
        choice.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Label(choice, text="Select a yellow or orange line, then:").pack(side="left")
        ttk.Button(choice, text="Undo", command=lambda: undo(page)).pack(side="right")
        ttk.Button(choice, text="Reject", style="Reject.TButton",
                   command=lambda: decide(page, False)).pack(side="right", padx=8)
        ttk.Button(choice, text="Accept", style="Accept.TButton",
                   command=lambda: decide(page, True)).pack(side="right")

    page.tabs = ttk.Notebook(right)
    page.tabs.pack(fill="both", expand=True)
    welcome = ttk.Frame(page.tabs, style="Card.TFrame")
    page.tabs.add(welcome, text="Report")
    ttk.Label(welcome, text="Your report will appear here",
              style="Step.TLabel").place(relx=0.5, rely=0.44, anchor="center")
    ttk.Label(welcome, text=contents,
              style="Hint.TLabel").place(relx=0.5, rely=0.52, anchor="center")


def turn_wheel(event):
    """Let the mouse wheel scroll the branch list when the pointer is over it."""
    for page in pages.values():
        if (str(event.widget).startswith(str(page.canvas))
                and page.canvas.yview() != (0.0, 1.0)):
            page.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")


window.bind_all("<MouseWheel>", turn_wheel)

build_home()
for report in REPORTS:
    build_report_page(*report)
open_page("Home")
window.mainloop()

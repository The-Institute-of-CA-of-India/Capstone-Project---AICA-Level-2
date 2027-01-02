"""Segmented chart of accounts checks (Oracle style) and trial balance load files. Offline, rule-based."""
import datetime as dt
import re

from openpyxl import Workbook

import engine as E

SEP = "-"
# segment keys in combination order
ORDER = ["business_unit", "location", "natural_account", "cost_centre", "product_group", "intercompany", "future1", "future2"]
REQUIRED_SEGMENTS = ["business_unit", "natural_account", "cost_centre"]
DEFAULT_STRUCTURE = {"business_unit": (4, ""), "location": (3, ""), "natural_account": (8, ""), "cost_centre": (4, "0000"),
                     "product_group": (3, "000"), "intercompany": (4, "0000"), "future1": (4, "0000"), "future2": (3, "000")}
FILES = {"tb": ("Legacy trial balance", ["ledger", "group", "debit", "credit"]),
         "map": ("Segment mapping", ["legacy_ledger"] + ORDER),
         "values": ("Valid segment values", ["segment", "value", "description"]),
         "structure": ("Segment structure", ["segment", "length", "default_value"])}
SERIES = {"1": "Asset", "2": "Liability", "3": "Owner's equity", "4": "Sales", "5": "Cost of goods sold",
          "6": "Other operating expense", "7": "S&G expense", "8": "S&G expense"}
# words in the legacy group name -> series that fit it
GROUP_SERIES = [("purchase", "5"), ("indirect expense", "678"), ("direct expense", "5"), ("expense", "5678"),
                ("sales", "4"), ("income", "4"), ("capital", "3"), ("reserve", "3"), ("liabilit", "2"), ("loan", "2"),
                ("dut", "2"), ("asset", "1"), ("bank", "1"), ("cash", "1"), ("stock", "1")]

E.RULES.update({
    "CO-15": ("Legacy code matches, name differs", "Medium", "Confirm it is a rename and not a wrong or reused code."),
    "CO-16": ("Legacy code matches, name and account type differ", "High", "Correct the legacy code or the natural account."),
    "CO-17": ("Ledger name matches, legacy code differs", "High", "Confirm the legacy code and correct the mapping."),
    "CO-18": ("Matched by name only", "Medium", "Add the legacy account code to both files."),
    "CO-00": ("Missing or invalid trial balance field", "High", "Correct the legacy trial balance extract."),
    "CO-01": ("Unmapped ledger", "High", "Add the ledger to the segment mapping."),
    "CO-02": ("Ledger mapped more than once", "High", "Keep one combination for each ledger."),
    "CO-03": ("Required segment blank", "High", "Fill in the segment value."),
    "CO-04": ("Wrong segment length or characters", "High", "Use letters and numbers only, with the defined length."),
    "CO-05": ("Segment value not in valid list", "High", "Use a valid value, or get the new value approved and added."),
    "CO-06": ("Invalid natural account series", "High", "Start the natural account with 1 to 8."),
    "CO-07": ("Account series does not suit legacy group", "Medium", "Confirm the natural account chosen for this ledger."),
    "CO-08": ("Cost centre missing", "High", "Series 5 to 8 need a cost centre."),
    "CO-09": ("Product group missing", "High", "Series 4 needs a product group."),
    "CO-10": ("Segment used where not needed", "Medium", "Use the default unless there is an approved reason."),
    "CO-11": ("Intercompany equals own business unit", "High", "Enter the other business unit, or 0000."),
    "CO-12": ("Business unit does not balance", "High", "Debits must equal credits within each balancing segment."),
    "CO-13": ("Trial balance does not balance", "High", "Re-extract the legacy trial balance."),
    "CO-14": ("Intercompany balances do not agree", "High", "Agree the balances between the two business units."),
})


def detect(df):
    heads = {E.norm_header(c) for c in df.columns}
    for key in ("map", "structure", "values", "tb"):
        if set(FILES[key][1][:4] if key != "map" else ["legacy_ledger", "business_unit", "natural_account"]) <= heads:
            return key
    return None


def _rows(df, key):
    df = df.rename(columns={c: E.norm_header(c) for c in df.columns})
    need = ["legacy_ledger"] + REQUIRED_SEGMENTS if key == "map" else FILES[key][1]
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ValueError(f"{FILES[key][0]}: missing column {', '.join(missing)}")
    out = []
    for n, r in enumerate(df.to_dict("records"), start=2):
        if any(E.text(v) for v in r.values()):
            out.append(dict(r, _row=n))
    if not out:
        raise ValueError(f"{FILES[key][0]}: no data rows")
    return out


def read_structure(df):
    if df is None:
        return dict(DEFAULT_STRUCTURE)
    structure = {}
    for r in _rows(df, "structure"):
        name, length = E.norm_header(r["segment"]), E.number(r["length"])
        if name not in ORDER or not length or length < 1 or length != int(length):
            raise ValueError(f"Segment structure row {r['_row']}: check the segment name and length")
        structure[name] = (int(length), _value(r["default_value"], int(length)))
    missing = [s for s in REQUIRED_SEGMENTS if s not in structure]
    if missing or not 5 <= len(structure) <= 8:
        raise ValueError("Use 5 to 8 segments, including business_unit, natural_account and cost_centre")
    return {s: structure[s] for s in ORDER if s in structure}


def _value(v, length):
    """Numbers typed in Excel lose leading zeros, so restore them. Text is left exactly as typed."""
    if isinstance(v, (int, float)) and not isinstance(v, bool) and E.text(v).isdigit():
        return E.text(v).zfill(length)
    return E.text(v).upper()


def run(tb_df, map_df, values_df, structure_df=None, tolerance=1.0):
    st = read_structure(structure_df)
    f = E.Findings()
    tds, mds = FILES["tb"][0], FILES["map"][0]
    valid = {}
    for r in _rows(values_df, "values"):
        seg = E.norm_header(r["segment"])
        if seg in st:
            valid.setdefault(seg, {})[_value(r["value"], st[seg][0])] = E.text(r["description"])

    mapping = {}
    for r in _rows(map_df, "map"):
        ledger = E.text(r["legacy_ledger"])
        code = E.text(r.get("legacy_account_code"))
        key = E.legacy_key(code, ledger)
        if not ledger:
            f.add("CO-03", mds, f"row {r['_row']}", "legacy_ledger is blank", r["_row"], "legacy_ledger")
        elif key in mapping:
            f.add("CO-02", mds, ledger, f"Legacy code {code} already has a combination" if code else "This ledger already has a combination",
                  r["_row"], "legacy_ledger", ledger)
        else:
            segs = {s: _value(r.get(s), st[s][0]) or st[s][1] for s in st}
            mapping[key] = dict(ledger=ledger, name=ledger, code=code, row=r["_row"], segs=segs)

    for m in mapping.values():
        ledger, row, segs = m["ledger"], m["row"], m["segs"]
        good = {}
        for s, (length, default) in st.items():
            v = segs[s]
            if not v:
                good[s] = False
                if s != "cost_centre":
                    f.add("CO-03", mds, ledger, f"{s} is blank", row, s)
                continue
            good[s] = len(v) == length and bool(re.fullmatch(r"[A-Z0-9]+", v))
            if not good[s]:
                f.add("CO-04", mds, ledger, f"{s} must be {length} letters or numbers", row, s, v)
                continue
            listed = "business_unit" if s == "intercompany" else s
            if v != default and listed in valid and v not in valid[listed]:
                good[s] = False
                f.add("CO-05", mds, ledger, f"{v} is not a valid {s}", row, s, v)
        account = segs["natural_account"]
        series = account[:1]
        if account and series not in SERIES:
            f.add("CO-06", mds, ledger, f"Series {series} is not used", row, "natural_account", account)
        cc_default = st["cost_centre"][1]
        if series in "5678" and series:
            if segs["cost_centre"] in ("", cc_default):
                f.add("CO-08", mds, ledger, f"Series {series} needs a cost centre", row, "cost_centre", segs["cost_centre"])
        elif series in SERIES and segs["cost_centre"] not in ("", cc_default):
            f.add("CO-10", mds, ledger, f"Cost centre is not needed for series {series}", row, "cost_centre", segs["cost_centre"])
        if "product_group" in st:
            pg, pg_default = segs["product_group"], st["product_group"][1]
            if series == "4" and pg in ("", pg_default):
                f.add("CO-09", mds, ledger, "Sales account needs a product group", row, "product_group", pg)
            elif series in SERIES and series != "4" and pg not in ("", pg_default):
                f.add("CO-10", mds, ledger, f"Product group is not needed for series {series}", row, "product_group", pg)
        if "intercompany" in st and segs["intercompany"] == segs["business_unit"]:
            f.add("CO-11", mds, ledger, "Intercompany is the same as the business unit", row, "intercompany", segs["intercompany"])

    lines, seen, total_dr, total_cr = [], set(), 0.0, 0.0
    used, unmapped = [], []
    tb_rows = _rows(tb_df, "tb")
    items = [dict(name=E.text(r["ledger"]), code=E.text(r.get("account_code"))) for r in tb_rows]
    matches, note = E.match_legacy([i for i in items if i["name"]], list(mapping.values()))
    matches = iter(matches)
    if note:
        f.add("CO-18", mds, "Whole file", note, field="legacy_account_code")
    for r in tb_rows:
        ledger = E.text(r["ledger"])
        rec = ledger or f"row {r['_row']}"
        amounts = {}
        for c in ("debit", "credit"):
            n = E.number(r[c])
            if n is None and E.text(r[c]):
                f.add("CO-00", tds, rec, f"{c} is not a number", r["_row"], c, r[c])
            amounts[c] = n or 0.0
        total_dr += amounts["debit"]
        total_cr += amounts["credit"]
        if not ledger:
            f.add("CO-00", tds, rec, "ledger is blank", r["_row"], "ledger")
            continue
        code = E.text(r.get("account_code"))
        if E.legacy_key(code, ledger) in seen:
            f.add("CO-00", tds, rec, f"Account code {code} appears more than once" if code else "Ledger appears more than once",
                  r["_row"], "ledger", ledger)
        seen.add(E.legacy_key(code, ledger))
        found, issue = next(matches)
        if issue == "code_differs":
            f.add("CO-17", mds, ledger, f"Trial balance code {code} is not the code in the mapping", r["_row"], "legacy_account_code", code)
            continue
        if issue == "ambiguous":
            f.add("CO-02", mds, ledger, "Several legacy codes carry this name. Add the code to the trial balance", r["_row"], "legacy_ledger")
            continue
        if not found:
            unmapped.append((ledger, code, E.text(r["group"])))
            f.add("CO-01", mds, ledger, "No segment combination for this ledger" + (f" (legacy code {code})" if code else ""),
                  field="legacy_ledger")
            continue
        m = found[0]
        used.append((code, ledger, m, amounts, E.text(r["group"])))
        series = m["segs"]["natural_account"][:1]
        group = E.text(r["group"]).lower()
        fits = next((s for word, s in GROUP_SERIES if word in group), None)
        wrong_series = bool(fits and series in SERIES and series not in fits)
        if issue == "name_only" and not note:
            f.add("CO-18", mds, ledger, "Legacy code missing on one side, so matched by name only", r["_row"], "legacy_account_code")
        if issue == "name_differs":
            why = f"Code {code}: trial balance says '{ledger}', mapping says '{m['name']}'"
            if wrong_series:
                f.add("CO-16", mds, ledger, f"{why}. Group '{E.text(r['group'])}' does not suit series {series} ({SERIES[series]})",
                      m["row"], "natural_account", m["segs"]["natural_account"])
            else:
                f.add("CO-15", mds, ledger, why, r["_row"], "legacy_ledger", ledger)
        elif wrong_series:
            f.add("CO-07", mds, ledger, f"Legacy group '{E.text(r['group'])}' is mapped to series {series} ({SERIES[series]})",
                  m["row"], "natural_account", m["segs"]["natural_account"])
        lines.append(dict(ledger=ledger, segs=m["segs"], net=amounts["debit"] - amounts["credit"]))

    if round(abs(total_dr - total_cr), 2) > tolerance:
        f.add("CO-13", tds, "Whole file", f"Debits {total_dr:,.2f}, credits {total_cr:,.2f}, difference {total_dr - total_cr:,.2f}")

    units, pairs = {}, {}
    for l in lines:
        bu, ic = l["segs"]["business_unit"], l["segs"].get("intercompany", "")
        u = units.setdefault(bu, [0.0, 0.0])
        u[0 if l["net"] >= 0 else 1] += abs(l["net"])
        default = st["intercompany"][1] if "intercompany" in st else ""
        if ic and ic != default and ic != bu:
            pair = tuple(sorted((bu, ic)))
            pairs[pair] = pairs.get(pair, 0.0) + l["net"]
    for bu, (dr, cr) in sorted(units.items()):
        if round(abs(dr - cr), 2) > tolerance:
            f.add("CO-12", tds, f"Business unit {bu}", f"Debits {dr:,.2f}, credits {cr:,.2f}, difference {dr - cr:,.2f}")
    for (a, b), net in sorted(pairs.items()):
        if round(abs(net), 2) > tolerance:
            f.add("CO-14", tds, f"{a} and {b}", f"Intercompany balances differ by {net:,.2f}")

    combos = {}
    for l in lines:
        code = SEP.join(l["segs"][s] for s in st)
        c = combos.setdefault(code, dict(combination=code, segs=l["segs"], net=0.0, ledgers=[]))
        c["net"] += l["net"]
        c["ledgers"].append(l["ledger"])
    balances = []
    for code in sorted(combos):
        c = combos[code]
        na = c["segs"]["natural_account"]
        balances.append(dict(combination=code, segs=c["segs"], account_type=SERIES.get(na[:1], "Unknown"),
                             description=valid.get("natural_account", {}).get(na, ""), ledgers=", ".join(c["ledgers"]),
                             debit=round(max(c["net"], 0), 2), credit=round(max(-c["net"], 0), 2)))
    findings = f.frame()
    counts = {s: int((findings.severity == s).sum()) for s in E.SEVERITY_ORDER}
    return dict(findings=findings, counts=counts, status="Ready" if counts["High"] == 0 else "Not ready",
                structure=st, balances=balances, units={k: tuple(v) for k, v in sorted(units.items())},
                rows={"tb": len(seen), "map": len(mapping)},
                totals=(round(total_dr, 2), round(total_cr, 2)),
                xref=[[c, l, SEP.join(m["segs"][s] for s in st), a["debit"], a["credit"]] for c, l, m, a, _ in used],
                suggestions=E.suggest(unmapped, [(l, g, m["segs"]["natural_account"],
                                                  valid.get("natural_account", {}).get(m["segs"]["natural_account"], ""))
                                                 for _, l, m, _, g in used]), run_at=dt.datetime.now().strftime("%d-%m-%Y %H:%M:%S"))


# ---------- outputs ----------
def _book():
    wb = Workbook()
    wb.remove(wb.active)
    return wb


def _tb_sheet(wb, result):
    names = list(result["structure"])
    E._sheet(wb, "Trial balance", ["combination"] + names + ["account_type", "description", "legacy_ledgers", "debit", "credit"],
             [[b["combination"]] + [b["segs"][s] for s in names] +
              [b["account_type"], b["description"], b["ledgers"], b["debit"], b["credit"]] for b in result["balances"]])


def report(result):
    wb = _book()
    E._sheet(wb, "Summary", ["Item", "Value"], [["Status", result["status"]], ["Run date and time", result["run_at"]],
             ["High errors", result["counts"]["High"]], ["Medium warnings", result["counts"]["Medium"]],
             ["Segments", SEP.join(result["structure"])]])
    E._sheet(wb, "Business units", ["business_unit", "debit", "credit", "difference"],
             [[k, float(d), float(c), float(round(d - c, 2))] for k, (d, c) in result["units"].items()])
    E._sheet(wb, "Errors", E.FINDING_COLUMNS, [list(r) for r in result["findings"].itertuples(index=False)])
    _tb_sheet(wb, result)
    if result["suggestions"]:
        E._sheet(wb, "Suggested accounts", ["ledger", "legacy_code", "suggested_natural_account", "description",
                                            "based_on", "name_similarity_pct"], result["suggestions"])
    return E._bytes(wb)


# ---------- sign-off ----------
def _signoff_parts(result, prepared, reviewed, files):
    dr, cr = result["totals"]
    mdr, mcr = sum(x[3] for x in result["xref"]), sum(x[4] for x in result["xref"])
    info = [["Status", result["status"]], ["Run date and time", result["run_at"]], ["Prepared by", prepared],
            ["Reviewed by", reviewed], ["Tool version", E.VERSION], ["Open High errors", result["counts"]["High"]],
            ["Open Medium errors", result["counts"]["Medium"]], ["Segments", SEP.join(result["structure"])]]
    totals = [["Legacy trial balance", dr, cr, round(dr - cr, 2)], ["Mapped to combinations", mdr, mcr, round(mdr - mcr, 2)]]
    totals += [[f"Business unit {k}", d, c, round(d - c, 2)] for k, (d, c) in result["units"].items()]
    totals = [[t[0]] + [float(v) for v in t[1:]] for t in totals]
    return info, totals, [[FILES[k][0], v["name"], v["hash"]] for k, v in files.items()]


def signoff_excel(result, prepared, reviewed, files):
    info, totals, used = _signoff_parts(result, prepared, reviewed, files)
    wb = _book()
    E._sheet(wb, "Summary", ["Item", "Value"], info)
    E._sheet(wb, "Control totals", ["Control", "Debit", "Credit", "Difference"], totals)
    E._sheet(wb, "Files", ["Data set", "File", "SHA-256"], used)
    E._sheet(wb, "Open errors", E.FINDING_COLUMNS, [list(r) for r in result["findings"].itertuples(index=False)])
    E._sheet(wb, "Code cross-reference", ["legacy_code", "legacy_ledger", "account_combination", "debit", "credit"], result["xref"])
    return E._bytes(wb)


def signoff_word(result, prepared, reviewed, files):
    info, totals, used = _signoff_parts(result, prepared, reviewed, files)
    doc = E.Document()
    doc.add_heading("MigrateSure - Oracle Trial Balance Sign-off Report", 0)

    def table(title, header, rows):
        doc.add_heading(title, 1)
        grid = doc.add_table(rows=1, cols=len(header))
        grid.style = "Light Grid Accent 1"
        for i, h in enumerate(header):
            grid.rows[0].cells[i].text = h
        for row in rows:
            for i, (cell, v) in enumerate(zip(grid.add_row().cells, row)):
                cell.text = f"{v:,.2f}" if isinstance(v, float) else re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(v))

    table("Summary", ["Item", "Value"], info)
    table("Control totals", ["Control", "Debit", "Credit", "Difference"], totals)
    table("Source files", ["Data set", "File", "SHA-256"], used)
    if len(result["findings"]):
        table("Open errors", ["Rule", "Severity", "Record", "Reason"],
              result["findings"][["rule_id", "severity", "record", "reason"]].head(200).values)
    else:
        doc.add_heading("Open errors", 1)
        doc.add_paragraph("No open errors.")
    table("Code cross-reference", ["Legacy code", "Legacy ledger", "Account combination", "Debit", "Credit"],
          [[c, l, s, float(d), float(k)] for c, l, s, d, k in result["xref"][:300]])
    doc.add_paragraph("\nPrepared by: ____________________    Date: ________")
    doc.add_paragraph("Reviewed by: ____________________    Date: ________")
    return E._bytes(doc)


def load_file(result, target, accounting_date, currency="INR"):
    """target: 'Fusion' or 'EBS'. Simplified journal import layout, only when Ready."""
    if result["status"] != "Ready":
        raise ValueError("The load file is available only when the status is Ready.")
    names = list(result["structure"])
    segs = [f"Segment{i}" if target == "Fusion" else f"SEGMENT{i}" for i in range(1, len(names) + 1)]
    today = dt.date.today()
    if target == "Fusion":
        header = ["Status Code", "Ledger ID", "Effective Date of Transaction", "Journal Source", "Journal Category",
                  "Currency Code", "Journal Entry Creation Date", "Actual Flag"] + segs + ["Entered Debit Amount", "Entered Credit Amount"]
    else:
        header = ["STATUS", "LEDGER_ID", "ACCOUNTING_DATE", "USER_JE_SOURCE_NAME", "USER_JE_CATEGORY_NAME",
                  "CURRENCY_CODE", "DATE_CREATED", "ACTUAL_FLAG"] + segs + ["ENTERED_DR", "ENTERED_CR"]
    rows = [["NEW", "<ledger id>", accounting_date, "Conversion", "Opening Balance", currency, today, "A"] +
            [b["segs"][s] for s in names] + [b["debit"] or None, b["credit"] or None]
            for b in result["balances"] if b["debit"] or b["credit"]]
    wb = _book()
    E._sheet(wb, "READ FIRST", ["Note"], [[E.ERP_LABEL], [f"Modelled on the Oracle {target} GL journal import. Replace <ledger id>."],
             ["Segment order: " + ", ".join(f"{a} = {b}" for a, b in zip(segs, names))]])
    E._sheet(wb, "GL_INTERFACE", header, rows)
    _tb_sheet(wb, result)
    return E._bytes(wb)


def template(key):
    wb = _book()
    extra = {"tb": ["account_code"], "map": ["legacy_account_code"]}.get(key, [])
    E._sheet(wb, "Data", extra + FILES[key][1], [])
    return E._bytes(wb)


# ---------- upload guidance for the generic tabs ----------
def upload_problem(name, df, box=None):
    """Explain why a file does not suit tab 1. Returns (level, message) or None.

    level 'reject' means the file is not used. 'warn' means it is used but needs attention.
    box is the data set of a one-at-a-time upload box, or None for the combined upload.
    """
    kind = detect(df)
    if kind in ("map", "values", "structure"):
        return ("reject", f"**{name}** is an Oracle segmented file ({FILES[kind][0]}), so it is not used here. "
                          "Remove it from this tab and upload it on tab **8 Oracle COA**.")
    found = E.detect(name, df)
    ledger = E.auto_columns(df, "tb").get("ledger")
    if ledger and len(df):
        segmented = df[ledger].astype(str).str.strip().str.fullmatch(r"[A-Za-z0-9]+(-[A-Za-z0-9]+){4,7}")
        if segmented.mean() > 0.5:
            return ("reject", f"**{name}** is an Oracle segmented trial balance, so it is not used here. "
                              "Remove it from this tab and upload it on tab **8 Oracle COA**.")
    if found == "settings":
        return None if box is None else ("reject", f"**{name}** is a settings file. Upload it in the settings box.")
    hits = {k: sum(E.auto_columns(df, k)[c] is not None for c in E.DATASETS[k][1]) for k in E.DATASETS}
    if box:
        title, need = E.DATASETS[box]
        columns = E.auto_columns(df, box)
        if found and found != box and not {found, box} <= {"ap", "ar"}:
            return ("reject", f"**{name}** looks like the {E.DATASETS[found][0]} file, not {title}. "
                              "Remove it and upload the correct file.")
        missing = [c for c in need if columns[c] is None]
        if len(missing) == len(need):
            return ("reject", f"**{name}** is not in the required format for {title}. It needs the columns "
                              f"{', '.join(need)}. Please upload the correct file.")
        if missing:
            return ("warn", f"**{name}** has no column named {', '.join(missing)}. Match the columns on tab 2 Map, "
                            "or upload the correct file.")
    elif not found and not any(hits[k] == len(E.DATASETS[k][1]) for k in hits):
        if max(hits.values()) < 3:
            return ("reject", f"**{name}** is not in a required format. Remove it and upload the correct file. "
                              "The blank templates show the columns needed.")
    return None

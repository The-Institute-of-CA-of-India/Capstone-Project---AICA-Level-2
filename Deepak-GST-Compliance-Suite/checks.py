"""Sanity checks on the two input files, run BEFORE trusting the reconciliation.

Each check returns rows: Severity (Error / Warning / Info), Check, Source, GSTIN, Vendor, Invoice No, Detail.
"""
import datetime as dt
import re

import pandas as pd

import recon

VALID_STATES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}
STD_RATES = [0, 0.1, 0.25, 1, 1.5, 3, 5, 6, 7.5, 12, 18, 28]  # common GST effective rates (%)
INV_RE = re.compile(r"^[A-Za-z0-9/\-]{1,16}$")  # GST rule: max 16 chars, letters/digits, '/' and '-'
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ORDER = {"Error": 0, "Warning": 1, "Info": 2}
COLS = ["Severity", "Check", "Source", "GSTIN", "Vendor", "Invoice No", "Detail"]


def gstin_checksum_ok(g: str) -> bool:
    if len(g) != 15 or any(c not in CHARS for c in g):
        return False
    total = 0
    for i, ch in enumerate(g[:14]):
        v = CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += v // 36 + v % 36
    return CHARS[(36 - total % 36) % 36] == g[14]


def _blank(x) -> bool:
    return str(x).strip().upper() in ("", "NAN", "NONE", "NAT")


def run_checks(df: pd.DataFrame, source: str, client_state: str = "", strict_checksum: bool = False) -> pd.DataFrame:
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=COLS)
    raw = df.copy()
    d = recon.clean(df)
    d["_date"] = pd.to_datetime(raw["Invoice Date"].values, dayfirst=True, errors="coerce")
    d["_inv_raw"] = raw["Invoice No"].astype(str).str.strip().values
    d["_vendor"] = raw["Vendor Name"].astype(str).values
    out = []

    def add(sev, check, r, detail):
        out.append((sev, check, source, r["GSTIN"], r["_vendor"], r["_inv_raw"], detail))

    for _, r in d.iterrows():
        g, inv = r["GSTIN"], r["_inv_raw"]
        # 1. blanks
        blanks = [n for n, v in (("GSTIN", g), ("Vendor Name", r["_vendor"]), ("Invoice No", inv)) if _blank(v)]
        if blanks:
            add("Error", "Blank field", r, f"Missing: {', '.join(blanks)}")
        # 2. GSTIN
        if not _blank(g):
            if not r["GSTIN Valid"]:
                add("Error", "Invalid GSTIN format", r, "Must be 15 characters: 2-digit state, PAN, entity no., 'Z', check digit")
            elif g[:2] not in VALID_STATES:
                add("Error", "Invalid state code", r, f"State code {g[:2]} does not exist")
            elif strict_checksum and not gstin_checksum_ok(g):
                add("Warning", "GSTIN checksum fails", r, "15th character does not match the checksum - likely a typo")
        # 3. invoice number rule
        if not _blank(inv) and not INV_RE.match(inv):
            add("Warning", "Invoice number format", r, "Max 16 characters; only letters, digits, '/' and '-' are allowed")
        # 4. negatives
        if min(r["Taxable Value"], r["IGST"], r["CGST"], r["SGST"]) < 0:
            add("Warning", "Negative value", r, "Negative amount - credit note? Confirm it is intended")
        # 5. effective tax rate
        if r["Taxable Value"] > 0 and r["Tax"] >= 0:
            rate = r["Tax"] / r["Taxable Value"] * 100
            if min(abs(rate - s) for s in STD_RATES) > 0.15:
                add("Warning", "Unusual tax rate", r, f"Effective rate {rate:.2f}% is not a standard GST rate")
        # 6. tax head consistency
        if r["IGST"] > 0 and (r["CGST"] > 0 or r["SGST"] > 0):
            add("Error", "IGST with CGST/SGST", r, "An invoice cannot carry both IGST and CGST/SGST")
        if abs(r["CGST"] - r["SGST"]) > recon.TOLERANCE:
            add("Error", "CGST not equal to SGST", r, f"CGST {r['CGST']:,.2f} vs SGST {r['SGST']:,.2f}")
        # 7. place of supply vs client state
        if client_state and g[:2].isdigit() and not _blank(g):
            intra = g[:2] == client_state
            if intra and r["IGST"] > 0:
                add("Warning", "Wrong tax head", r, "Vendor is in your state - expected CGST+SGST, found IGST")
            if not intra and (r["CGST"] > 0 or r["SGST"] > 0):
                add("Warning", "Wrong tax head", r, "Vendor is in another state - expected IGST, found CGST/SGST")
        # 8. dates
        if pd.isna(r["_date"]):
            add("Error", "Invalid date", r, "Invoice date missing or unreadable")
        elif r["_date"].date() > dt.date.today():
            add("Error", "Future-dated invoice", r, f"Date {r['_date']:%d-%b-%Y} is in the future")
        elif r["_date"].date() < dt.date(2017, 7, 1):
            add("Warning", "Date before GST", r, f"Date {r['_date']:%d-%b-%Y} is before 1 July 2017")

    # 9. duplicates within the file
    dup = d[d.duplicated("key", keep=False) & ~d["GSTIN"].map(_blank)]
    for _, r in dup.iterrows():
        add("Error", "Duplicate invoice", r, "Same GSTIN + invoice number appears more than once (counted once in matching)")
    soft = d[~d["key"].isin(dup["key"])]
    soft = soft[soft.duplicated(["GSTIN", "Taxable Value", "_date"], keep=False) & (soft["Taxable Value"] > 0)]
    for _, r in soft.iterrows():
        add("Warning", "Possible duplicate", r, "Same GSTIN, date and amount under different invoice numbers")
    # 10. one GSTIN, several names
    names = d[~d["GSTIN"].map(_blank)].groupby("GSTIN")["_vendor"].nunique()
    for g in names[names > 1].index:
        r = d[d["GSTIN"] == g].iloc[0]
        add("Info", "Vendor name varies", r, f"GSTIN appears with {names[g]} different vendor names")

    res = pd.DataFrame(out, columns=COLS)
    return res.sort_values("Severity", key=lambda s: s.map(ORDER), kind="stable").reset_index(drop=True)


def cross_checks(books: pd.DataFrame, g2b: pd.DataFrame, tol: float = recon.TOLERANCE) -> pd.DataFrame:
    """Checks that need BOTH files: probable invoice-number typos, date and name differences."""
    if len(books) == 0 or len(g2b) == 0:
        return pd.DataFrame(columns=COLS)
    b, g = recon.clean(books), recon.clean(g2b)
    b["_date"] = pd.to_datetime(books["Invoice Date"].values, dayfirst=True, errors="coerce")
    g["_date"] = pd.to_datetime(g2b["Invoice Date"].values, dayfirst=True, errors="coerce")
    b, g = b.drop_duplicates("key"), g.drop_duplicates("key")
    out = []
    only_b, only_g = b[~b["key"].isin(g["key"])], g[~g["key"].isin(b["key"])]
    used = set()
    for _, rb in only_b.iterrows():
        cand = only_g[(only_g["GSTIN"] == rb["GSTIN"]) & ((only_g["Tax"] - rb["Tax"]).abs() <= tol) & ~only_g["key"].isin(used)]
        if len(cand):
            rg = cand.iloc[0]; used.add(rg["key"])
            out.append(("Warning", "Probable invoice-number typo", "Books vs 2B", rb["GSTIN"], rb["Vendor Name"], rb["Invoice No"],
                        f"Books has '{rb['Invoice No']}', 2B has '{rg['Invoice No']}' - same vendor and tax Rs {rb['Tax']:,.2f}. Likely the same invoice"))
    both = b.merge(g, on="key", suffixes=("_b", "_g"))
    for _, r in both.iterrows():
        if pd.notna(r["_date_b"]) and pd.notna(r["_date_g"]) and r["_date_b"] != r["_date_g"]:
            out.append(("Warning", "Invoice date differs", "Books vs 2B", r["GSTIN_b"], r["Vendor Name_b"], r["Invoice No_b"],
                        f"Books {r['_date_b']:%d-%b-%Y} vs 2B {r['_date_g']:%d-%b-%Y}"))
        if str(r["Vendor Name_b"]).strip().lower() != str(r["Vendor Name_g"]).strip().lower():
            out.append(("Info", "Vendor name differs", "Books vs 2B", r["GSTIN_b"], r["Vendor Name_b"], r["Invoice No_b"],
                        f"Books '{r['Vendor Name_b']}' vs 2B '{r['Vendor Name_g']}'"))
        if abs(r["Taxable Value_b"] - r["Taxable Value_g"]) > tol and abs(r["Tax_b"] - r["Tax_g"]) <= tol:
            out.append(("Warning", "Taxable value differs, tax same", "Books vs 2B", r["GSTIN_b"], r["Vendor Name_b"], r["Invoice No_b"],
                        f"Taxable Books {r['Taxable Value_b']:,.2f} vs 2B {r['Taxable Value_g']:,.2f}"))
    res = pd.DataFrame(out, columns=COLS)
    return res.sort_values("Severity", key=lambda s: s.map(ORDER), kind="stable").reset_index(drop=True) if len(res) else res


def all_checks(books, g2b, client_state="", strict_checksum=False, tol=recon.TOLERANCE) -> pd.DataFrame:
    frames = [run_checks(books, "Books", client_state, strict_checksum), run_checks(g2b, "GSTR-2B", client_state, strict_checksum),
              cross_checks(books, g2b, tol)]
    res = pd.concat([f for f in frames if len(f)], ignore_index=True) if any(len(f) for f in frames) else pd.DataFrame(columns=COLS)
    return res.sort_values("Severity", key=lambda s: s.map(ORDER), kind="stable").reset_index(drop=True)


def all_checks_many(books, g2b, fallback_state="", strict_checksum=False, tol=recon.TOLERANCE, rg="Recipient GSTIN") -> pd.DataFrame:
    """Run the sanity checks separately for each client GSTIN (state code comes from the GSTIN itself)."""
    gs = sorted(set(books[rg]) | set(g2b[rg])) if len(books) or len(g2b) else []
    multi, frames = len(gs) > 1, []
    for g in gs:
        st = g[:2] if recon.GSTIN_RE.match(g) and g[:2] in VALID_STATES else fallback_state
        b = books[books[rg] == g].drop(columns=rg) if len(books) else books
        c = g2b[g2b[rg] == g].drop(columns=rg) if len(g2b) else g2b
        b = b if len(b) else pd.DataFrame(columns=recon.REQUIRED); c = c if len(c) else pd.DataFrame(columns=recon.REQUIRED)
        iss = all_checks(b, c, st, strict_checksum, tol)
        if multi and len(iss): iss.insert(0, "Client GSTIN", g)
        frames.append(iss)
    frames = [f for f in frames if len(f)]
    if not frames:
        return pd.DataFrame(columns=COLS)
    res = pd.concat(frames, ignore_index=True)
    return res.sort_values("Severity", key=lambda s: s.map(ORDER), kind="stable").reset_index(drop=True)

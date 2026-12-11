"""Core GST reconciliation logic (no AI needed - deterministic, so results are auditable)."""
import re
import pandas as pd

REQUIRED = ["GSTIN", "Vendor Name", "Invoice No", "Invoice Date",
            "Taxable Value", "IGST", "CGST", "SGST"]
GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
TOLERANCE = 1.0  # Rs, allowed tax difference


def norm_inv(x) -> str:
    """INV/001, inv-001 and 'INV 001' all become 'inv001'."""
    return re.sub(r"[^a-z0-9]", "", str(x).lower())


def clean(df: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {', '.join(missing)}")
    df = df[REQUIRED].copy()
    df["GSTIN"] = df["GSTIN"].astype(str).str.strip().str.upper()
    for c in ["Taxable Value", "IGST", "CGST", "SGST"]:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    df["Tax"] = df["IGST"] + df["CGST"] + df["SGST"]
    df["key"] = df["GSTIN"].astype(str) + "|" + df["Invoice No"].astype(str).map(norm_inv).astype(str)
    df["GSTIN Valid"] = df["GSTIN"].map(lambda g: bool(GSTIN_RE.match(str(g)))).astype(bool)
    return df


def reconcile(books: pd.DataFrame, gstr2b: pd.DataFrame, tolerance: float = TOLERANCE) -> dict:
    global TOLERANCE
    TOLERANCE = tolerance
    b_all, g_all = clean(books), clean(gstr2b)
    dups = int(b_all.duplicated("key").sum() + g_all.duplicated("key").sum())
    b, g = b_all.drop_duplicates("key"), g_all.drop_duplicates("key")  # duplicates would double-count; flagged by checks
    both = b.merge(g, on="key", how="outer", suffixes=("_books", "_2b"), indicator=True)

    only_b = both[both["_merge"] == "left_only"]
    only_g = both[both["_merge"] == "right_only"]
    common = both[both["_merge"] == "both"].copy()
    common["Tax Diff (Books - 2B)"] = (common["Tax_books"] - common["Tax_2b"]).round(2)
    common["Taxable Diff"] = (common["Taxable Value_books"] - common["Taxable Value_2b"]).round(2)
    bad = (common["Tax Diff (Books - 2B)"].abs() > TOLERANCE)

    missing_in_2b = only_b[["GSTIN_books", "Vendor Name_books", "Invoice No_books",
                            "Invoice Date_books", "Taxable Value_books", "Tax_books"]]
    missing_in_2b.columns = ["GSTIN", "Vendor Name", "Invoice No", "Invoice Date", "Taxable Value", "Tax (ITC at risk)"]

    missing_in_books = only_g[["GSTIN_2b", "Vendor Name_2b", "Invoice No_2b",
                               "Invoice Date_2b", "Taxable Value_2b", "Tax_2b"]]
    missing_in_books.columns = ["GSTIN", "Vendor Name", "Invoice No", "Invoice Date", "Taxable Value", "Tax (not booked)"]

    mismatch = common[bad][["GSTIN_books", "Vendor Name_books", "Invoice No_books",
                            "Taxable Value_books", "Taxable Value_2b", "Tax_books", "Tax_2b",
                            "Tax Diff (Books - 2B)"]]
    mismatch.columns = ["GSTIN", "Vendor Name", "Invoice No", "Taxable (Books)", "Taxable (2B)",
                        "Tax (Books)", "Tax (2B)", "Tax Diff (Books - 2B)"]

    matched = common[~bad][["GSTIN_books", "Vendor Name_books", "Invoice No_books",
                            "Taxable Value_books", "Tax_books"]]
    matched.columns = ["GSTIN", "Vendor Name", "Invoice No", "Taxable Value", "Tax"]

    summary = {
        "Invoices in books": len(b), "Invoices in 2B": len(g),
        "Matched": len(matched), "Missing in 2B": len(missing_in_2b),
        "Missing in books": len(missing_in_books), "Value mismatch": len(mismatch),
        "ITC as per books": round(b_all["Tax"].sum(), 2), "ITC as per 2B": round(g_all["Tax"].sum(), 2),
        "ITC at risk (missing in 2B)": round(missing_in_2b["Tax (ITC at risk)"].sum(), 2),
        "Invalid GSTINs": int((~b["GSTIN Valid"]).sum() + (~g["GSTIN Valid"]).sum()),
        "Duplicate rows ignored": dups,
        # ITC bridge (2B -> books); every figure comes from the same frames, so it always ties
        "Br missing in 2B": round(float(only_b["Tax_books"].sum()), 2),
        "Br missing in books": round(float(only_g["Tax_2b"].sum()), 2),
        "Br mismatch": round(float(common.loc[bad, "Tax Diff (Books - 2B)"].sum()), 2),
        "Br rounding": round(float(common.loc[~bad, "Tax Diff (Books - 2B)"].sum()), 2),
        "Br dup books": round(float(b_all["Tax"].sum() - b["Tax"].sum()), 2),
        "Br dup 2B": round(float(g_all["Tax"].sum() - g["Tax"].sum()), 2),
    }
    allv = pd.concat([
        matched.assign(Status="Matched", **{"Tax Diff": 0.0}),
        missing_in_2b.rename(columns={"Tax (ITC at risk)": "Tax"}).assign(Status="Missing in 2B", **{"Tax Diff": 0.0}),
        missing_in_books.rename(columns={"Tax (not booked)": "Tax"}).assign(Status="Missing in books", **{"Tax Diff": 0.0}),
        mismatch.rename(columns={"Taxable (Books)": "Taxable Value", "Tax (Books)": "Tax", "Tax Diff (Books - 2B)": "Tax Diff"})
                .drop(columns=["Taxable (2B)", "Tax (2B)"]).assign(Status="Value mismatch"),
    ], ignore_index=True)[["Status", "GSTIN", "Vendor Name", "Invoice No", "Taxable Value", "Tax", "Tax Diff"]]
    return {"all": allv, "summary": summary, "matched": matched.reset_index(drop=True),
            "missing_in_2b": missing_in_2b.reset_index(drop=True),
            "missing_in_books": missing_in_books.reset_index(drop=True),
            "mismatch": mismatch.reset_index(drop=True)}


def vendor_risk(res: dict, issues: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per vendor with exceptions, plus an explainable 0-100 risk score.

    Score = 25 per invoice missing in 2B + 15 per value mismatch + 10 per invoice missing in books
            + up to 30 points for the share of the vendor's booked ITC that is at risk. Capped at 100.
    High >= 60, Medium 30-59, Low < 30.
    """
    a = res["all"]
    cols = ["Vendor Name", "GSTIN", "Invoices", "Missing in 2B", "Missing in books", "Value mismatch", "Issues",
            "ITC at risk (Rs)", "Mismatch (Rs)", "Data issues", "Risk Score", "Risk"]
    if a.empty:
        return pd.DataFrame(columns=cols)
    g = a.groupby(["Vendor Name", "GSTIN"])
    t = pd.DataFrame({
        "Invoices": g.apply(lambda d: int((d["Status"] != "Missing in books").sum()), include_groups=False),
        "Missing in 2B": g.apply(lambda d: int((d["Status"] == "Missing in 2B").sum()), include_groups=False),
        "Missing in books": g.apply(lambda d: int((d["Status"] == "Missing in books").sum()), include_groups=False),
        "Value mismatch": g.apply(lambda d: int((d["Status"] == "Value mismatch").sum()), include_groups=False),
        "ITC at risk (Rs)": g.apply(lambda d: float(d.loc[d["Status"] == "Missing in 2B", "Tax"].sum()), include_groups=False),
        "Mismatch (Rs)": g.apply(lambda d: float(d.loc[d["Status"] == "Value mismatch", "Tax Diff"].abs().sum()), include_groups=False),
        "_booked": g.apply(lambda d: float(d.loc[d["Status"] != "Missing in books", "Tax"].sum()), include_groups=False),
    }).reset_index()
    t["Issues"] = t["Missing in 2B"] + t["Missing in books"] + t["Value mismatch"]
    t = t[t["Issues"] > 0].copy()
    exposure = (t["ITC at risk (Rs)"] / t["_booked"].replace(0, float("nan"))).fillna(0) * 30
    t["Risk Score"] = (25 * t["Missing in 2B"] + 15 * t["Value mismatch"] + 10 * t["Missing in books"] + exposure).clip(upper=100).round().astype(int)
    t["Risk"] = t["Risk Score"].map(lambda s: "High" if s >= 60 else "Medium" if s >= 30 else "Low")
    if issues is not None and len(issues):
        cnt = issues[issues["Severity"].isin(["Error", "Warning"])].groupby("GSTIN").size()
        t["Data issues"] = t["GSTIN"].map(cnt).fillna(0).astype(int)
    else:
        t["Data issues"] = 0
    return t[cols].sort_values(["Risk Score", "ITC at risk (Rs)"], ascending=False).reset_index(drop=True)


def vendor_message(vendor: str, res: dict, firm="Your CA Firm", month="the period") -> tuple[str, str]:
    """Template-based email + WhatsApp drafts (works offline; Gemini can polish them in the app)."""
    lines = []
    for _, r in res["missing_in_2b"][res["missing_in_2b"]["Vendor Name"] == vendor].iterrows():
        lines.append(f"- {r['Invoice No']} (Taxable Rs {r['Taxable Value']:,.0f}, tax Rs {r['Tax (ITC at risk)']:,.0f}): not reflecting in GSTR-2B, please file/amend")
    for _, r in res["mismatch"][res["mismatch"]["Vendor Name"] == vendor].iterrows():
        lines.append(f"- {r['Invoice No']}: tax differs by Rs {abs(r['Tax Diff (Books - 2B)']):,.0f} (our books Rs {r['Tax (Books)']:,.0f} vs 2B Rs {r['Tax (2B)']:,.0f}), please confirm")
    if not lines:
        return "", ""
    body = "\n".join(lines)
    email = (f"Subject: GST invoice reconciliation - {vendor} - {month}\n\nDear Sir/Madam,\n\n"
             f"During our GST reconciliation for {month}, the following invoices need your attention:\n\n{body}\n\n"
             f"Kindly rectify in your GSTR-1 at the earliest so that input tax credit can be availed.\n\n"
             f"Regards,\n{firm}")
    wa = f"Hello, GST reconciliation ({month}) for {vendor}:\n{body}\nPlease update your GSTR-1. Thanks - {firm}"
    return email, wa


def reconcile_many(books: pd.DataFrame, g2b: pd.DataFrame, tolerance: float = TOLERANCE, rg: str = "Recipient GSTIN") -> dict:
    """Reconcile each client GSTIN separately, then consolidate. Works for one GSTIN or many."""
    gs = sorted(set(books[rg]) | set(g2b[rg])) if len(books) or len(g2b) else []
    multi = len(gs) > 1
    parts, per = {}, []
    for g in gs:
        b = books[books[rg] == g].drop(columns=rg) if len(books) else books
        c = g2b[g2b[rg] == g].drop(columns=rg) if len(g2b) else g2b
        r = reconcile(b if len(b) else pd.DataFrame(columns=REQUIRED), c if len(c) else pd.DataFrame(columns=REQUIRED), tolerance)
        parts[g] = r
        per.append({"Client GSTIN": g, **{k: v for k, v in r["summary"].items()}})
    if not parts:
        raise ValueError("No data to reconcile for the selected period and GSTIN(s).")
    out = {}
    for k in ("all", "matched", "missing_in_2b", "missing_in_books", "mismatch"):
        frames = []
        for g, r in parts.items():
            f = r[k].copy()
            if multi: f.insert(0, "Client GSTIN", g)
            frames.append(f)
        out[k] = pd.concat([f for f in frames if len(f)] or [frames[0]], ignore_index=True)
    by = pd.DataFrame(per)
    summ = {}
    for k in parts[gs[0]]["summary"]:
        summ[k] = by[k].sum()
    out["summary"] = summ
    out["by_gstin"] = by
    return out


def bridge(s: dict) -> dict:
    """ITC reconciliation statement: ITC as per GSTR-2B -> add/less reasons -> ITC as per purchase register."""
    reasons = [
        ("Add: invoices in books but not in GSTR-2B", s["Br missing in 2B"]),
        ("Less: invoices in GSTR-2B but not booked", -s["Br missing in books"]),
        ("Add/(less): tax value mismatches", s["Br mismatch"]),
        ("Add/(less): rounding within tolerance", s["Br rounding"]),
    ]
    if abs(s["Br dup books"]) > 0.004: reasons.append(("Add: duplicate invoices in books (ignored in matching)", s["Br dup books"]))
    if abs(s["Br dup 2B"]) > 0.004: reasons.append(("Less: duplicate invoices in GSTR-2B (ignored in matching)", -s["Br dup 2B"]))
    reasons = [(l, round(float(v), 2)) for l, v in reasons]
    g2b, books = round(float(s["ITC as per 2B"]), 2), round(float(s["ITC as per books"]), 2)
    diff = round(books - (g2b + sum(v for _, v in reasons)), 2)
    return {"g2b": g2b, "reasons": reasons, "books": books, "diff": diff}

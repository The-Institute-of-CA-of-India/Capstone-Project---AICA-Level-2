"""Prepare uploaded data, and slice it by period (month / quarter / financial year / custom) and GSTIN."""
import datetime as dt

import pandas as pd

import recon

RG = "Recipient GSTIN"  # the client's own GSTIN (the registration the purchases belong to)
ALIASES = {"recipient gstin", "client gstin", "buyer gstin", "gstin of recipient", "your gstin"}
UNSPECIFIED = "(not specified)"
MODES = ["All data", "Month", "Quarter", "Financial year", "Custom range"]


def to_dt(s: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        return s
    txt = s.astype(str).str.strip().replace({"nan": None, "NaT": None, "None": None, "": None})
    return pd.to_datetime(txt, dayfirst=True, errors="coerce", format="mixed")


def prepare(df: pd.DataFrame, default_gstin: str = "") -> pd.DataFrame:
    """Normalise a raw upload: alias columns, add Recipient GSTIN, parse dates."""
    d = df.copy()
    d.columns = [str(c).strip() for c in d.columns]
    ren = {c: RG for c in d.columns if c != RG and c.lower() in ALIASES}
    d = d.rename(columns=ren)
    default = (default_gstin or "").strip().upper() or UNSPECIFIED
    if RG not in d.columns:
        d[RG] = default
    else:
        d[RG] = d[RG].astype(str).str.strip().str.upper().replace({"": default, "NAN": default, "NONE": default})
    if "Invoice Date" in d.columns:
        d["Invoice Date"] = to_dt(d["Invoice Date"])
    return d


def key_series(d: pd.DataFrame) -> pd.Series:
    return d[RG].astype(str) + "|" + d["GSTIN"].astype(str).str.strip().str.upper() + "|" + d["Invoice No"].map(recon.norm_inv)


def merge_data(*frames: pd.DataFrame) -> pd.DataFrame:
    """Stack frames; for the same (client GSTIN, vendor GSTIN, invoice) the LATER frame wins."""
    fs = [f for f in frames if f is not None and len(f)]
    if not fs:
        return pd.DataFrame()
    d = pd.concat(fs, ignore_index=True)
    d["_k"] = key_series(d)
    return d.drop_duplicates("_k", keep="last").drop(columns="_k").reset_index(drop=True)


# ------------------------------------------------------------------ periods
def fy_start_year(ts: pd.Timestamp) -> int:
    return ts.year if ts.month >= 4 else ts.year - 1


def fy_label(y: int) -> str:
    return f"{y}-{str(y + 1)[-2:]}"


def period_options(dates: pd.Series) -> dict:
    """{mode: [(label, start, end), ...]} for the dates present in the data (newest first)."""
    dates = dates.dropna()
    out = {"Month": [], "Quarter": [], "Financial year": []}
    if dates.empty:
        return out
    for p in sorted(dates.dt.to_period("M").unique(), reverse=True):
        out["Month"].append((p.strftime("%b %Y"), p.start_time, p.end_time))
    seen = set()
    for ts in sorted(dates, reverse=True):
        fy = fy_start_year(ts); q = ((ts.month - 4) % 12) // 3 + 1
        if (fy, q) in seen: continue
        seen.add((fy, q))
        sm = 4 + 3 * (q - 1); sy = fy if sm <= 12 else fy + 1; sm = sm if sm <= 12 else sm - 12
        start = pd.Timestamp(sy, sm, 1); end = (start + pd.DateOffset(months=3)) - pd.Timedelta(seconds=1)
        out["Quarter"].append((f"Q{q} FY {fy_label(fy)}", start, end))
    out["Quarter"].sort(key=lambda x: x[1], reverse=True)
    for fy in sorted({fy_start_year(t) for t in dates}, reverse=True):
        out["Financial year"].append((f"FY {fy_label(fy)}  (Apr {fy} - Mar {fy + 1})", pd.Timestamp(fy, 4, 1), pd.Timestamp(fy + 1, 3, 31, 23, 59, 59)))
    return out


def in_period(d: pd.DataFrame, start, end) -> pd.DataFrame:
    if d.empty or start is None:
        return d
    return d[(d["Invoice Date"] >= start) & (d["Invoice Date"] <= end)]


def in_gstins(d: pd.DataFrame, gstins) -> pd.DataFrame:
    if d.empty or not gstins:
        return d
    return d[d[RG].isin(gstins)]

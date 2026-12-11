"""Purchase registers come in many layouts (Tally, Busy, Marg, SAP, hand-made Excel...).
This module maps any layout onto the standard columns, and remembers the mapping as a named template.
GSTR-2B needs none: its format is fixed by the GST portal."""
import json
import re

import pandas as pd

import recon
import store

NONE = "(not in my file)"
TOTAL = "Total GST"   # optional: one combined tax column
FIELDS = ["GSTIN", "Vendor Name", "Invoice No", "Invoice Date", "Taxable Value", "IGST", "CGST", "SGST", TOTAL, "Recipient GSTIN"]
NEEDED = ["GSTIN", "Invoice No", "Invoice Date", "Taxable Value"]      # must be mapped
HELP = {
    "GSTIN": "Supplier / vendor GSTIN", "Vendor Name": "Supplier name (optional - blank if missing)",
    "Invoice No": "Supplier invoice number", "Invoice Date": "Supplier invoice date",
    "Taxable Value": "Taxable amount", "IGST": "Integrated tax (blank = 0)", "CGST": "Central tax (blank = 0)",
    "SGST": "State / UT tax (blank = 0)", TOTAL: "Use ONLY if your file has one combined GST column. It is split into CGST+SGST for same-state vendors, otherwise IGST.",
    "Recipient GSTIN": "Your client's GSTIN, if the file holds several (optional)",
}
SYN = {
    "GSTIN": ["gstin", "gstinuin", "supplier gstin", "vendor gstin", "party gstin", "gstin of supplier", "gst no", "gst number", "gstin no", "supplier gst no"],
    "Vendor Name": ["vendor name", "supplier name", "party name", "name of supplier", "trade name", "particulars", "vendor", "supplier", "party"],
    "Invoice No": ["invoice no", "invoice number", "inv no", "bill no", "bill number", "invoice", "voucher no", "supplier invoice no", "document number", "doc no"],
    "Invoice Date": ["invoice date", "inv date", "bill date", "date", "voucher date", "document date", "supplier invoice date"],
    "Taxable Value": ["taxable value", "taxable amount", "taxable", "basic value", "basic amount", "assessable value", "net amount"],
    "IGST": ["igst", "integrated tax", "igst amount", "igst amt"], "CGST": ["cgst", "central tax", "cgst amount", "cgst amt"],
    "SGST": ["sgst", "state tax", "sgst amount", "sgst amt", "sgst/utgst", "state/ut tax", "utgst"],
    TOTAL: ["total gst", "total tax", "gst amount", "gst", "tax amount", "total gst amount"],
    "Recipient GSTIN": ["recipient gstin", "client gstin", "buyer gstin", "your gstin", "gstin of recipient"],
}


def _n(s) -> str:
    return re.sub(r"[^a-z0-9/ ]", "", str(s).lower()).strip()


def guess(columns) -> dict:
    """Best-guess mapping {field: column or NONE} from column headings."""
    cols = list(columns); low = {c: _n(c) for c in cols}; used = set(); out = {}
    for f in FIELDS:
        pick = NONE
        for syn in SYN[f]:                       # exact heading match first, then 'contains'
            hit = [c for c in cols if low[c] == syn and c not in used]
            if hit: pick = hit[0]; break
        if pick == NONE and f not in ("IGST", "CGST", "SGST", TOTAL):
            for syn in SYN[f]:
                hit = [c for c in cols if syn in low[c] and c not in used]
                if hit: pick = hit[0]; break
        if pick != NONE: used.add(pick)
        out[f] = pick
    if all(out[k] != NONE for k in ("IGST", "CGST", "SGST")): out[TOTAL] = NONE
    return out


def missing(mp: dict) -> list:
    return [f for f in NEEDED if mp.get(f, NONE) == NONE]


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(",", "").str.replace("₹", "").str.replace("Rs.", "", regex=False).str.strip().replace({"": None, "nan": None, "-": None}), errors="coerce").fillna(0.0)


def apply(raw: pd.DataFrame, mp: dict) -> pd.DataFrame:
    """Return a frame with the standard columns (plus Recipient GSTIN when mapped)."""
    raw = raw.copy(); raw.columns = [str(c).strip() for c in raw.columns]
    bad = [f"{f} -> '{c}'" for f, c in mp.items() if c != NONE and c not in raw.columns]
    if bad: raise ValueError("these mapped columns are not in the file: " + ", ".join(bad))
    if missing(mp): raise ValueError("please map: " + ", ".join(missing(mp)))
    g = lambda f: (raw[mp[f]] if f == "Invoice Date" else raw[mp[f]].fillna("").astype(str)) if mp.get(f, NONE) != NONE else None
    out = pd.DataFrame(index=raw.index)
    out["GSTIN"] = g("GSTIN").str.strip().str.upper()
    out["Vendor Name"] = g("Vendor Name").str.strip() if g("Vendor Name") is not None else ""
    out["Invoice No"] = g("Invoice No").str.strip()
    out["Invoice Date"] = g("Invoice Date")
    out["Taxable Value"] = _num(g("Taxable Value"))
    for h in ("IGST", "CGST", "SGST"):
        out[h] = _num(g(h)) if g(h) is not None else 0.0
    if g(TOTAL) is not None and all(g(h) is None for h in ("IGST", "CGST", "SGST")):
        tot = _num(g(TOTAL))
        rg = g("Recipient GSTIN")
        own = rg.str.strip().str[:2] if rg is not None else None
        same = (out["GSTIN"].str[:2] == own) if own is not None else None
        if same is None:
            out["IGST"] = tot            # state unknown here; resolved below when a default GSTIN is known
        else:
            out["CGST"] = (tot / 2).where(same, 0.0); out["SGST"] = out["CGST"]; out["IGST"] = tot.where(~same, 0.0)
    if g("Recipient GSTIN") is not None: out["Recipient GSTIN"] = g("Recipient GSTIN")
    out = out[~(out["GSTIN"].isin(["", "NAN"]) & out["Invoice No"].isin(["", "NAN"]))]   # blank / total rows
    return out.reset_index(drop=True)


def split_total(df: pd.DataFrame, own_gstin: str) -> pd.DataFrame:
    """For a 'Total GST' mapping with no Recipient column: split using the client's GSTIN state."""
    own = (own_gstin or "").strip().upper()[:2]
    if not own.isdigit(): return df
    d = df.copy(); only_igst = (d["CGST"] == 0) & (d["SGST"] == 0)
    same = d["GSTIN"].str[:2] == own
    m = only_igst & same
    d.loc[m, "CGST"] = d.loc[m, "IGST"] / 2; d.loc[m, "SGST"] = d.loc[m, "IGST"] / 2; d.loc[m, "IGST"] = 0.0
    return d


# ----------------------------------------------------------------- saved templates (global, on this computer)
def _file():
    return store.ROOT / "_register_templates.json"


def load_templates() -> dict:
    try: return json.loads(_file().read_text(encoding="utf-8"))
    except Exception: return {}


def save_template(name: str, mp: dict, header_row: int = 1) -> None:
    t = load_templates(); t[name.strip()] = {"map": mp, "header_row": int(header_row)}
    store.ROOT.mkdir(parents=True, exist_ok=True); _file().write_text(json.dumps(t, indent=2), encoding="utf-8")


def delete_template(name: str) -> None:
    t = load_templates(); t.pop(name, None)
    if store.ROOT.exists(): _file().write_text(json.dumps(t, indent=2), encoding="utf-8")

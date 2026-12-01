"""SQLite store + validated imports.  Imports never silently drop data: bad rows are returned with a reason; existing keys are skipped."""
from __future__ import annotations

import datetime as dt
import io
import re
import sqlite3
from pathlib import Path

import pandas as pd

from . import geo

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "data" / "base"
TEST = ROOT / "data" / "test_uploads"
DB = ROOT / "outputs" / "fm360.db"
TABLES = ["sites", "employees", "attendance", "consumption", "complaints", "financials"]

KINDS = {
    "attendance": dict(label="Attendance", table="attendance", key=["emp_id", "work_date"], required=["emp_id", "site_id", "work_date", "status", "ot_hours"]),
    "employees": dict(label="Employees - joiners & leavers", table="employees", key=["emp_id"], required=["emp_id", "site_id", "emp_name", "join_date"], upsert=True),
    "consumption": dict(label="Consumption (monthly by item)", table="consumption", key=["site_id", "month", "item"],
                        required=["site_id", "month", "item", "qty_used", "std_qty", "unit_cost"]),
    "complaints": dict(label="Complaints / SLA register", table="complaints", key=["complaint_id"],
                       required=["complaint_id", "site_id", "category", "severity", "opened_at", "sla_hours"]),
    "financials": dict(label="Financials (invoice, labour, other cost)", table="financials", key=["site_id", "month"],
                       required=["site_id", "month", "invoice_amount", "labour_cost", "other_direct"]),
}
DEFAULTS = {"employees": {"designation": "Housekeeper", "exit_date": "", "exit_reason": ""}, "complaints": {"closed_at": ""}, "consumption": {"unit": ""}}


def connect(path: Path = DB) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(path), check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE IF NOT EXISTS import_log(import_id INTEGER PRIMARY KEY AUTOINCREMENT, imported_at TEXT, kind TEXT, filename TEXT, rows_read INT, rows_loaded INT, rows_rejected INT, rows_skipped INT)")
    return c


def init(conn: sqlite3.Connection, base: Path = BASE):
    have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "sites" in have:
        return
    for t in TABLES:
        df = pd.read_csv(base / f"{t}.csv", dtype=str, keep_default_na=False)
        df.to_sql(t, conn, index=False)
    for t in ("attendance",):
        conn.execute("CREATE INDEX IF NOT EXISTS ix_att ON attendance(site_id, work_date)")
    conn.commit()


def reset(path: Path = DB):
    for f in path.parent.glob(path.name + "*"):
        f.unlink(missing_ok=True)


def load(conn) -> dict:
    T = {}
    for t in TABLES:
        T[t] = pd.read_sql_query(f"SELECT * FROM {t}", conn)
    s = T["sites"]
    for c in ("lat", "lon", "contracted_hc", "rate_per_head", "fixed_fee", "sla_target"):
        s[c] = pd.to_numeric(s[c])
    a = T["attendance"]
    a["ot_hours"] = pd.to_numeric(a.ot_hours)
    k = T["consumption"]
    for c in ("qty_used", "std_qty", "unit_cost"):
        k[c] = pd.to_numeric(k[c])
    k = T["complaints"]
    k["sla_hours"] = pd.to_numeric(k.sla_hours)
    f = T["financials"]
    for c in ("invoice_amount", "labour_cost", "other_direct"):
        f[c] = pd.to_numeric(f[c])
    return T


def stamp(conn) -> int:
    """Changes whenever data changes (cache key)."""
    return conn.execute("SELECT COALESCE(MAX(import_id),0) FROM import_log").fetchone()[0] * 1000 + conn.execute("SELECT COUNT(*) FROM sites").fetchone()[0]


# ------------------------------------------------------------------ reading uploads
def read_upload(name: str, data: bytes) -> dict[str, pd.DataFrame]:
    if name.lower().endswith(".csv"):
        return {"csv": pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False)}
    xl = pd.read_excel(io.BytesIO(data), sheet_name=None, dtype=str)
    return {k: v.fillna("") for k, v in xl.items()}


def detect_kind(name: str, sheet: str, df: pd.DataFrame) -> str | None:
    cols = {c.strip().lower() for c in df.columns}
    best, score = None, 0
    for k, spec in KINDS.items():
        sc = len(cols & set(spec["required"])) / len(spec["required"])
        if sc > score:
            best, score = k, sc
    return best if score >= 0.8 else None


def _parse_date(s: pd.Series, fmt_hint=None) -> pd.Series:
    return pd.to_datetime(s.replace("", pd.NA), errors="coerce", format=fmt_hint)


def prepare(conn, kind: str, raw: pd.DataFrame) -> dict:
    spec = KINDS[kind]
    df = raw.copy()
    df.columns = [c.strip().lower() for c in df.columns]
    df = df.astype(str).apply(lambda s: s.str.strip())
    res = dict(kind=kind, rows_read=len(df), missing=[c for c in spec["required"] if c not in df.columns], issues=[], clean=df.iloc[0:0], rejected=df.iloc[0:0], skipped=0, new_rows=0, updated_rows=0)
    if res["missing"]:
        return res
    for c, v in DEFAULTS.get(kind, {}).items():
        if c not in df.columns:
            df[c] = v
    df["_row"] = range(2, len(df) + 2)
    bad = pd.Series(False, index=df.index)
    issues = []

    def flag(mask, msg):
        nonlocal bad
        m = mask & ~bad
        for r in df.loc[m, "_row"]:
            issues.append({"row": int(r), "issue": msg})
        bad |= mask

    sites = {r[0] for r in conn.execute("SELECT site_id FROM sites")}
    for c in spec["required"]:
        if c not in ("exit_date",):
            flag(df[c].eq(""), f"Missing value in '{c}'")
    if "site_id" in df:
        flag(~df.site_id.isin(sites) & df.site_id.ne(""), "Unknown site_id (not in sites master)")
    num = {"attendance": ["ot_hours"], "consumption": ["qty_used", "std_qty", "unit_cost"], "complaints": ["sla_hours"], "financials": ["invoice_amount", "labour_cost", "other_direct"]}.get(kind, [])
    for c in num:
        v = pd.to_numeric(df[c], errors="coerce")
        flag(v.isna() & df[c].ne(""), f"'{c}' is not a number")
        flag(v < 0, f"Negative value in '{c}'")
        if c == "ot_hours":
            flag(v > 12, "Overtime hours above 12 in a day")
    datecols = {"attendance": ["work_date"], "employees": ["join_date", "exit_date"], "complaints": ["opened_at", "closed_at"]}.get(kind, [])
    for c in datecols:
        parsed = pd.to_datetime(df[c].replace("", pd.NA), errors="coerce")
        flag(parsed.isna() & df[c].ne(""), f"'{c}' is not a valid date")
    if "month" in df:
        flag(~df.month.str.match(r"^\d{4}-(0[1-9]|1[0-2])$") & df.month.ne(""), "'month' must be YYYY-MM")
    if kind == "attendance":
        flag(~df.status.isin(["P", "A", "L"]) & df.status.ne(""), "Invalid status (allowed: P, A, L)")
    if kind == "complaints":
        flag(~df.severity.isin(["Critical", "High", "Medium", "Low"]) & df.severity.ne(""), "Invalid severity")
    flag(df.duplicated(subset=spec["key"], keep="first") & ~bad, "Duplicate record in file")
    res["issues"] = issues
    res["rejected"] = df[bad].drop(columns="_row")
    clean = df[~bad].drop(columns="_row").reset_index(drop=True)
    # existing keys
    tbl = spec["table"]
    key = spec["key"]
    if len(clean):
        ex = pd.read_sql_query(f"SELECT {', '.join(key)} FROM {tbl}", conn).astype(str)
        m = clean[key].merge(ex.drop_duplicates(), on=key, how="left", indicator=True)
        dup = (m["_merge"] == "both").values
        if spec.get("upsert"):
            res["updated_rows"] = int(dup.sum())
            res["new_rows"] = int((~dup).sum())
        else:
            res["skipped"] = int(dup.sum())
            clean = clean[~dup].reset_index(drop=True)
            res["new_rows"] = len(clean)
    res["clean"] = clean
    return res


def commit(conn, res: dict, filename: str) -> int:
    spec, kind, clean = KINDS[res["kind"]], res["kind"], res["clean"]
    if res["missing"] or clean.empty:
        loaded = 0
    else:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({spec['table']})")]
        out = clean[[c for c in cols if c in clean.columns]].copy()
        if spec.get("upsert"):
            for r in out.itertuples(index=False):
                d = r._asdict()
                if conn.execute("SELECT 1 FROM employees WHERE emp_id=?", (d["emp_id"],)).fetchone():
                    conn.execute("UPDATE employees SET exit_date=?, exit_reason=? WHERE emp_id=?", (d.get("exit_date", ""), d.get("exit_reason", ""), d["emp_id"]))
                else:
                    out_row = pd.DataFrame([d])
                    out_row.to_sql("employees", conn, if_exists="append", index=False)
            loaded = len(out)
        else:
            out.to_sql(spec["table"], conn, if_exists="append", index=False)
            loaded = len(out)
    conn.execute("INSERT INTO import_log(imported_at,kind,filename,rows_read,rows_loaded,rows_rejected,rows_skipped) VALUES (?,?,?,?,?,?,?)",
                 (dt.datetime.now().isoformat(timespec="seconds"), kind, filename, res["rows_read"], loaded, len(res["rejected"]), res["skipped"]))
    conn.commit()
    return loaded


def history(conn) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM import_log ORDER BY import_id DESC", conn)


def template(kind: str) -> pd.DataFrame:
    ex = {"attendance": ["S01-E001", "S01", "2026-12-01", "P", 1.0], "employees": ["S01-E099", "S01", "New Name", "Housekeeper", "2026-12-05", "", ""],
          "consumption": ["S01", "2026-12", "Floor Cleaner", "L", 120, 115, 95], "complaints": ["CMP-S01-2612-001", "S01", "Housekeeping", "High", "2026-12-03 10:00:00", "", 8],
          "financials": ["S01", "2026-12", 1180000, 880000, 60000]}[kind]
    cols = KINDS[kind]["required"] if kind != "employees" else ["emp_id", "site_id", "emp_name", "designation", "join_date", "exit_date", "exit_reason"]
    if kind == "consumption":
        cols = ["site_id", "month", "item", "unit", "qty_used", "std_qty", "unit_cost"]
    if kind == "complaints":
        cols = ["complaint_id", "site_id", "category", "severity", "opened_at", "closed_at", "sla_hours"]
    return pd.DataFrame([ex], columns=cols)


def add_site(conn, name: str, industry: str, locality: str, contracted_hc: int, rate: float, fixed: float, sla_target: float = 90) -> str:
    info = geo.locality_info(locality)
    n = conn.execute("SELECT COUNT(*) FROM sites").fetchone()[0] + 1
    sid = f"S{n:02d}"
    conn.execute("INSERT INTO sites VALUES (?,?,?,?,?,?,?,?,?,?,?)", (sid, name, industry, locality, info[1], str(info[2]), str(info[3]), str(contracted_hc), str(rate), str(fixed), str(sla_target)))
    conn.execute("INSERT INTO import_log(imported_at,kind,filename,rows_read,rows_loaded,rows_rejected,rows_skipped) VALUES (?,?,?,?,?,?,?)",
                 (dt.datetime.now().isoformat(timespec="seconds"), "new client site", name, 1, 1, 0, 0))
    conn.commit()
    return sid

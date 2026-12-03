"""GSTR-9 Table 8A / GSTR-8A vs Tally Prime Purchase Register - Streamlit application.

Run with:  streamlit run app.py   (served at http://localhost:8501)
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as pgo   # never name this "go": go() is the page-navigation helper
import streamlit as st

from gstrecon import APP_NAME, __version__
from gstrecon import classic as C
from gstrecon import licensing as LIC
from gstrecon import dataset as D
from gstrecon import manual as M
from gstrecon import recon as R
from gstrecon import report as REP
from gstrecon import winfocus as WF
from gstrecon import notes as N
from gstrecon.clients import ClientError, ClientManager
from gstrecon.config import data_root
from gstrecon.db import Database
from gstrecon.logging_setup import get_logger
from gstrecon.paths import ensure_structure, financial_years, remove_client_data, safe_name
from gstrecon.vault import InvalidMasterPassword, Vault, VaultError

log = get_logger("gstrecon.app")
st.set_page_config(page_title="GSTR-9 8A Reconciliation", page_icon="📊", layout="wide",
                   initial_sidebar_state="expanded")

C_ONE = "#257de0"
st.markdown("""
<style>
.block-container {padding-top: 1.6rem;}
h1 {color: #123F78;}

/* ---------- sidebar: menu as large coloured buttons ---------- */
[data-testid="stSidebar"] {background: linear-gradient(180deg, rgba(18,63,120,.10) 0%, rgba(37,125,224,.04) 60%, transparent 100%);}
[data-testid="stSidebar"] [role="radiogroup"] {gap: 6px; display: flex; flex-direction: column; align-items: stretch;}
[data-testid="stSidebar"] [role="radiogroup"] > * {width: 100%;}
[data-testid="stSidebar"] [role="radiogroup"] label[data-testid="stRadioOption"] {width: 100%; box-sizing: border-box; padding: 9px 12px; border-radius: 10px;
  border: 1px solid rgba(18,63,120,.18); background: rgba(255,255,255,.55); transition: all .15s ease; cursor: pointer;}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {background: rgba(37,125,224,.14); border-color: #257DE0;
  transform: translateX(3px);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background: linear-gradient(90deg,#123F78,#257DE0);
  border-color: #123F78; box-shadow: 0 2px 8px rgba(18,63,120,.30);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {color: #fff !important; font-weight: 600;}
[data-testid="stSidebar"] label[data-testid="stRadioOption"] > div > div:first-child:not([data-testid]) {display: none;}   /* hide radio dots */

/* ---------- buttons ---------- */
.stButton button[kind="primary"], .stDownloadButton button[kind="primary"], .stFormSubmitButton button[kind="primary"] {
  background: linear-gradient(90deg,#123F78,#257DE0); border: none; box-shadow: 0 2px 6px rgba(18,63,120,.25);}
.stButton button[kind="primary"]:hover {filter: brightness(1.12);}
.stButton button[kind="secondary"]:hover {border-color: #257DE0; color: #257DE0;}

/* ---------- all tabs: rounded pill buttons ---------- */
[role="tablist"] {gap: 6px; flex-wrap: wrap; border-bottom: none !important;}
[data-testid="stTab"] {--tab: #123F78; border-radius: 999px; padding: 6px 14px !important; margin: 0 !important;
  border: 1.5px solid color-mix(in srgb, var(--tab) 55%, transparent);
  background: color-mix(in srgb, var(--tab) 8%, transparent); transition: all .15s ease;}
[data-testid="stTab"] p {color: var(--tab) !important; font-weight: 600;}
[data-testid="stTab"]:hover {background: color-mix(in srgb, var(--tab) 20%, transparent);}
[data-testid="stTab"][aria-selected="true"] {background: var(--tab); border-color: var(--tab);
  box-shadow: 0 2px 6px color-mix(in srgb, var(--tab) 40%, transparent);}
[data-testid="stTab"][aria-selected="true"] p {color: #fff !important;}
[data-testid="stTab"] .react-aria-SelectionIndicator {display: none;}
/* status colours on the reconciliation tabs */
.st-key-statustabs [data-testid="stTab"]:nth-child(1) {--tab: #123F78;}
.st-key-statustabs [data-testid="stTab"]:nth-child(2) {--tab: #1E8E4F;}
.st-key-statustabs [data-testid="stTab"]:nth-child(3) {--tab: #0F8C83;}
.st-key-statustabs [data-testid="stTab"]:nth-child(4) {--tab: #C0362C;}
.st-key-statustabs [data-testid="stTab"]:nth-child(5) {--tab: #B7791F;}
.st-key-statustabs [data-testid="stTab"]:nth-child(6) {--tab: #D9731A;}
.st-key-statustabs [data-testid="stTab"]:nth-child(7) {--tab: #C2417A;}
.st-key-statustabs [data-testid="stTab"]:nth-child(8) {--tab: #6B4FD3;}
.st-key-statustabs [data-testid="stTab"]:nth-child(9) {--tab: #5B6B80;}
.st-key-statustabs [data-testid="stTab"]:nth-child(10) {--tab: #8A5A00;}

/* ---------- KPI boxes ---------- */
div[data-testid="stMetric"] {background: var(--secondary-background-color); border-radius: 12px;
  padding: 10px 14px; border: 1px solid rgba(128,128,128,.18);}
.st-key-kpi_all [data-testid="stMetric"] {border-left: 6px solid #123F78; background: color-mix(in srgb, #123F78 9%, var(--secondary-background-color));}
.st-key-kpi_all [data-testid="stMetricValue"] {color: #123F78;}
.st-key-kpi_exact [data-testid="stMetric"] {border-left: 6px solid #1E8E4F; background: color-mix(in srgb, #1E8E4F 9%, var(--secondary-background-color));}
.st-key-kpi_exact [data-testid="stMetricValue"] {color: #1E8E4F;}
.st-key-kpi_format [data-testid="stMetric"] {border-left: 6px solid #0F8C83; background: color-mix(in srgb, #0F8C83 9%, var(--secondary-background-color));}
.st-key-kpi_format [data-testid="stMetricValue"] {color: #0F8C83;}
.st-key-kpi_taxdiff [data-testid="stMetric"] {border-left: 6px solid #C0362C; background: color-mix(in srgb, #C0362C 9%, var(--secondary-background-color));}
.st-key-kpi_taxdiff [data-testid="stMetricValue"] {color: #C0362C;}
.st-key-kpi_partial [data-testid="stMetric"] {border-left: 6px solid #B7791F; background: color-mix(in srgb, #B7791F 9%, var(--secondary-background-color));}
.st-key-kpi_partial [data-testid="stMetricValue"] {color: #B7791F;}
.st-key-kpi_onlyt [data-testid="stMetric"] {border-left: 6px solid #D9731A; background: color-mix(in srgb, #D9731A 9%, var(--secondary-background-color));}
.st-key-kpi_onlyt [data-testid="stMetricValue"] {color: #D9731A;}
.st-key-kpi_onlyg [data-testid="stMetric"] {border-left: 6px solid #C2417A; background: color-mix(in srgb, #C2417A 9%, var(--secondary-background-color));}
.st-key-kpi_onlyg [data-testid="stMetricValue"] {color: #C2417A;}
.st-key-kpi_dup [data-testid="stMetric"] {border-left: 6px solid #6B4FD3; background: color-mix(in srgb, #6B4FD3 9%, var(--secondary-background-color));}
.st-key-kpi_dup [data-testid="stMetricValue"] {color: #6B4FD3;}
.st-key-kpi_amb [data-testid="stMetric"] {border-left: 6px solid #5B6B80; background: color-mix(in srgb, #5B6B80 9%, var(--secondary-background-color));}
.st-key-kpi_amb [data-testid="stMetricValue"] {color: #5B6B80;}
.st-key-kpi_rcm [data-testid="stMetric"] {border-left: 6px solid #8A5A00; background: color-mix(in srgb, #8A5A00 9%, var(--secondary-background-color));}
.st-key-kpi_rcm [data-testid="stMetricValue"] {color: #8A5A00;}
.st-key-kpi_tally [data-testid="stMetric"] {border-left: 6px solid #123F78; background: color-mix(in srgb, #123F78 9%, var(--secondary-background-color));}
.st-key-kpi_tally [data-testid="stMetricValue"] {color: #123F78;}
.st-key-kpi_gstr [data-testid="stMetric"] {border-left: 6px solid #257DE0; background: color-mix(in srgb, #257DE0 9%, var(--secondary-background-color));}
.st-key-kpi_gstr [data-testid="stMetricValue"] {color: #257DE0;}
.st-key-kpi_matched [data-testid="stMetric"] {border-left: 6px solid #1E8E4F; background: color-mix(in srgb, #1E8E4F 9%, var(--secondary-background-color));}
.st-key-kpi_matched [data-testid="stMetricValue"] {color: #1E8E4F;}
.st-key-kpi_reviewed [data-testid="stMetric"] {border-left: 6px solid #6B4FD3; background: color-mix(in srgb, #6B4FD3 9%, var(--secondary-background-color));}
.st-key-kpi_reviewed [data-testid="stMetricValue"] {color: #6B4FD3;}
</style>""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# shared resources & state
# ---------------------------------------------------------------------------
@st.cache_resource
def get_db() -> Database:
    return Database()


db = get_db()
vault_store = Vault(db)
clients = ClientManager(db)
ss = st.session_state
for key, default in {"vault": None, "client_id": None, "fy": None, "sides": {"T": [], "G": [], "J": [], "D": [], "C": []},
                     "res": None,
                     "report_path": None, "portal": None}.items():
    ss.setdefault(key, default)


def settings() -> dict:
    return db.load_settings()


def current_client():
    if ss.client_id is None:
        return None
    try:
        return clients.get(ss.client_id)
    except ClientError:
        ss.client_id = None
        return None


def folders():
    c = current_client()
    return ensure_structure(c.name, c.gstin, ss.fy) if c and ss.fy else None


def reset_work():
    for k in ("manual", "manual_for", "mm_sel", "matching_run", "files_T", "files_G", "files_J",
              "files_D", "files_C"):
        ss.pop(k, None)
    ss.sides = {"T": [], "G": [], "J": [], "D": [], "C": []}
    ss.res = None
    ss.report_path = None


# ---------------------------------------------------------------------------
# authentication (master password unlocks the credential vault)
# ---------------------------------------------------------------------------
def auth_gate() -> bool:
    if ss.vault is not None:
        return True
    st.title(f"🔐 {APP_NAME}")
    st.caption(f"Version {__version__} · all data stays on this computer · data folder: {data_root()}")
    if not vault_store.is_initialized():
        st.subheader("First-time setup: create a master password")
        st.info("The master password encrypts stored GST Portal credentials. It is never saved; "
                "if you forget it, stored portal passwords cannot be recovered (client data and "
                "reports are not affected).")
        with st.form("setup"):
            p1 = st.text_input("Master password (min. 8 characters)", type="password")
            p2 = st.text_input("Confirm master password", type="password")
            if st.form_submit_button("Create vault", type="primary"):
                if p1 != p2:
                    st.error("Passwords do not match.")
                else:
                    try:
                        ss.vault = vault_store.initialize(p1)
                        st.rerun()
                    except VaultError as exc:
                        st.error(str(exc))
    else:
        with st.form("login"):
            pw = st.text_input("Master password", type="password")
            if st.form_submit_button("Unlock", type="primary"):
                try:
                    ss.vault = vault_store.unlock(pw)
                    st.rerun()
                except InvalidMasterPassword:
                    st.error("Incorrect master password.")
    return False


def logout():
    portal = ss.get("portal")
    if portal is not None:
        try:
            portal.close()
        except Exception:
            pass
    db.audit("LOGOUT")
    for k in list(ss.keys()):
        del ss[k]
    st.rerun()


# ---------------------------------------------------------------------------
# sidebar
# ---------------------------------------------------------------------------
PAGES = ["Dashboard", "Client Management", "GST Portal Download", "Purchase Register Upload",
         "Reconciliation", "Manual Matching", "Reports", "Settings"]
ICONS = {"Dashboard": "📊", "Client Management": "👥", "GST Portal Download": "🌐",
         "Purchase Register Upload": "📥", "Reconciliation": "⚖️", "Manual Matching": "🔗", "Reports": "📑", "Settings": "⚙️"}


def go(page: str, note: str | None = None):
    """Button callback: switch the sidebar navigation to another page."""
    ss["nav"] = page
    if note:
        ss["_nav_note"] = note


def sidebar() -> str:
    with st.sidebar:
        st.markdown(f"### 📊 GSTR-9 · Table 8A\n<span style='opacity:.7'>Reconciliation v{__version__}</span>",
                    unsafe_allow_html=True)
        all_clients = clients.list()
        labels = {c.id: c.label for c in all_clients}
        if all_clients:
            ids = [None] + [c.id for c in all_clients]
            idx = ids.index(ss.client_id) if ss.client_id in ids else 0
            chosen = st.selectbox("STEP 1 · Client", ids, index=idx,
                                  format_func=lambda i: "— select client —" if i is None else labels[i])
        else:
            st.info("Add a client in Client Management to begin.")
            chosen = None
        fys = financial_years()
        default_fy = ss.fy if ss.fy in fys else fys[1]
        fy = st.selectbox("STEP 2 · Financial Year", fys, index=fys.index(default_fy))
        if chosen != ss.client_id or fy != ss.fy:
            if ss.client_id is not None or ss.fy is not None:
                reset_work()
            ss.client_id, ss.fy = chosen, fy
        st.divider()
        if "_nav_pending" in ss:
            ss["nav"] = ss.pop("_nav_pending")
        page = st.radio("Navigation", PAGES, format_func=lambda p: f"{ICONS[p]}  {p}",
                        label_visibility="collapsed", key="nav")
        st.divider()
        if current_client() is not None and ss.fy:
            if st.button("💾 Save work", width="stretch", type="primary",
                         help="Saves files, worksheet / column choices, matching rules and all manual work for this "
                              "client and FY. Next time, click ▶ Resume on the Dashboard."):
                save_session()
                st.toast("Work saved ✓")
            if ss.get("_saved_at"):
                st.caption(f"✓ Saved {ss['_saved_at']} (auto-saves after every action)")
        if st.button("🚪 Logout", width="stretch"):
            logout()
        if st.button("⏻ Close the tool", width="stretch", key="close_tool",
                     help="Saves your work and stops the tool (it runs without a window). Start it again with "
                          "GSTR9_8A_Reconciliation.exe."):
            close_tool_dialog()
        st.caption("Data is processed locally only.")
    return page


def _shutdown() -> None:
    """Save work, close the portal browser, stop the server (the .exe has no window to close)."""
    try:
        if ss.get("client_id") is not None and ss.get("fy"):
            save_session()
    except Exception as exc:
        log.warning("Save before closing failed: %s", exc)
    try:
        if ss.get("portal") is not None:
            ss.portal.close()
    except Exception:
        pass
    try:
        db.audit("APP_CLOSED", "closed from the sidebar")
    except Exception:
        pass
    threading.Timer(1.5, os._exit, args=(0,)).start()


@st.dialog("Close the tool?")
def close_tool_dialog():
    st.write("Your work is saved first. The tool then stops – you can close this browser tab afterwards. "
             "To use it again, start **GSTR9_8A_Reconciliation.exe**.")
    a, b = st.columns(2)
    if a.button("⏻ Yes, close", type="primary", width="stretch", key="close_yes"):
        _shutdown()
        st.success("✅ Work saved. The tool is closed – you can close this browser tab now.")
        st.stop()
    if b.button("Cancel", width="stretch", key="close_no"):
        st.rerun()


def need_client() -> bool:
    if current_client() is None:
        st.warning("Select a client and financial year in the sidebar first (STEP 1 and STEP 2). "
                   "No client yet? Add one in Client Management.")
        st.button("👥 Go to Client Management", on_click=go, args=("Client Management",),
                  key=f"need_client_{ss.get('nav')}")
        return False
    return True



# ---------------------------------------------------------------------------
# data import: Tally Purchase Register ('T') and GSTR-8A / Table 8A ('G')
# ---------------------------------------------------------------------------
REQUIRED = ("gstin", "invoice", "taxable")
CHIP_TEXT = {"GSTIN_BLANK": "blank GSTIN", "INVALID_FORMAT": "invalid GSTIN format", "INVALID_CHECKSUM":
             "GSTIN check digit wrong", "INV_BLANK": "blank invoice no.", "DATE_BLANK": "blank date",
             "DATE_INVALID": "unreadable date", "AMOUNT_INVALID": "invalid amount", "NO_GST": "no taxable & no GST",
             "GROSS_MISMATCH": "gross total mismatch", "DUPLICATE": "duplicates", "EXCLUDED": "total lines excluded",
             "JOURNAL_LEFT_OUT": "non-purchase journal entries left out"}


def matching_ui() -> dict:
    return {**settings()["matching"], **(ss.get("matching_run") or {})}


def _kw(key: str, **defaults) -> dict:
    """Widget defaults only when the widget has no value yet (e.g. restored from saved work)."""
    return {} if key in ss else defaults


def candidate_files(src: str) -> list[Path]:
    f = folders()
    if not f:
        return []
    exts = {".xlsx", ".xls", ".csv", ".xlsm"}
    roots = {"G": [f["Table_8A"], f["Extracted_Files"]], "T": [f["Purchase_Register"]],
             "J": [f["Journal_Register"]], "D": [f["Debit_Note_Register"]], "C": [f["Credit_Note_Register"]]}[src]
    files = [p for r in roots for p in r.rglob("*") if p.is_file() and p.suffix.lower() in exts
             and not p.name.startswith("~$")]
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)


@st.cache_data(show_spinner=False, max_entries=16)
def _load_file(path: str, mtime: float, src: str) -> dict:
    p = Path(path)
    return D.new_file(p.read_bytes(), p.name, src)


def _col_label(labels, c, totals=None):
    from openpyxl.utils import get_column_letter
    lab = labels[c] if c < len(labels) else ""
    s = f"{get_column_letter(c + 1)} · {lab or '(no heading)'}"
    if totals is not None and totals[c]:
        s += f"  · Σ ₹{C.fmt_money(totals[c])}"
    return s


def journal_info(f: dict, fk: str) -> None:
    """Journal check: which ledger columns are taxable / party, and which entries are not purchases."""
    check = f.get("journalCheck") or D.journal_column_check(f)
    D.journal_filter(f, include_all=bool(ss.get(f"{fk}|jall")))
    unclear = [x for x in check if x["kind"] == "unclear" and x["col"] in C.cols_of(f["map"].get("taxable", -1))]
    st.markdown(f"**Journal check:** {len(f['records'])} purchase / expense entr{'y' if len(f['records']) == 1 else 'ies'}"
                f" taken · {f.get('journalDropped', 0)} entr{'y' if f.get('journalDropped', 0) == 1 else 'ies'} without "
                "GSTIN and GST left out (depreciation, salary, provisions …)")
    if unclear:
        st.warning("⚠️ Please check: " + ", ".join(f"**{x['label']}**" for x in unclear) + " – these columns appear only "
                   "in entries without GST, so the tool cannot tell whether they are the expense or the party. If one "
                   "is the party / creditor, remove it from *Taxable Value* in Column mapping.")
    with st.expander("How the journal ledger columns were read"):
        st.dataframe(pd.DataFrame([{"Column": x["label"], "Used as": {"party": "Party / creditor – NOT taxable",
                                    "taxable": "Taxable value (expense / purchase)", "unclear": "Taxable – please check"}
                                    [x["kind"]], "Reason": x["why"], "Column total ₹": C.fmt_money(x["total"])}
                                   for x in check]), hide_index=True, width="stretch")
        st.checkbox("Also take journal entries without GSTIN and GST", key=f"{fk}|jall",
                    help="Normally left out: they are not purchases (depreciation, salary, provisions …).")


def required_of(src: str) -> tuple:
    return N.REQUIRED if src in "DC" else REQUIRED


def side_ready(src: str) -> bool:
    files = ss.sides.get(src) or []
    return bool(files) and all(all(C.cols_of(f["map"].get(k, -1)) for k in required_of(src)) for f in files) and \
        bool(D.side_records(files))


def side_panel(src: str):
    """Select file(s) → worksheet → header row → column mapping → validation (applied immediately)."""
    label = D.SIDE_NAME[src]
    files = candidate_files(src)
    if not files:
        st.info(f"No {label} file in the client folder yet.")
        ss.sides[src] = []
        return
    base = folders()["base"]
    key = f"files_{src}"
    if key in ss:
        ss[key] = [p for p in ss[key] if p in files] or files[:1]
    chosen = st.multiselect(f"{label} file{'' if src == 'G' else '(s)'} to use", files,
                            default=None if key in ss else files[:1], key=key, max_selections=1 if src == "G" else None,
                            format_func=lambda p: f"{p.relative_to(base)}  "
                                                  f"({datetime.fromtimestamp(p.stat().st_mtime):%d-%m-%Y %H:%M})")
    abs_amounts = bool(matching_ui().get("absAmounts")) or src in "DC"
    req = required_of(src)
    built = []
    for k, p in enumerate(chosen):
        try:
            f = _load_file(str(p), p.stat().st_mtime, "T" if src in "JDC" else src)
            f["path"] = str(p)
        except Exception as exc:
            st.error(f"Could not read {p.name}: {exc}. If the file is password-protected, open it in Excel, remove "
                     "the password and save it again.")
            continue
        fk = f"{src}|{p.name}|{p.stat().st_mtime}"
        names = [s["name"] for s in f["sheets"]]
        rows_of = {s["name"]: s["dataRows"] for s in f["sheets"]}
        with st.container(border=True):
            st.markdown(f"**📄 {p.name}**" + ("  ·  ✓ GST portal file recognised – invoices are read from the **B2B** "
                                              "sheet exactly as downloaded" if f["portal"] else ""))
            a, b = st.columns([3, 1])
            sheet = a.selectbox("Worksheet", names, key=f"{fk}|sheet",
                                **_kw(f"{fk}|sheet", index=names.index(f["sheet"])),
                                format_func=lambda n: f"{n}  ({rows_of[n]} data rows)")
            if sheet != f["sheet"]:
                D.set_sheet(f, sheet)
            hdr = b.number_input("Header row (Excel row no.)", 1, 60, key=f"{fk}|{sheet}|hdr",
                                 **_kw(f"{fk}|{sheet}|hdr", value=f["hdrIdx"] + 1))
            f["hdrIdx"] = int(hdr) - 1
            pref = f"{src}{k + 1}:" if src in "JDC" else ("" if k == 0 else f"{k + 1}:")
            D.apply_mapping(f, keep_map=False, abs_amounts=abs_amounts, id_prefix=pref)
            if src == "J":                      # party / creditor columns are not taxable value
                D.journal_fix_map(f)
                D.apply_mapping(f, keep_map=True, abs_amounts=abs_amounts, id_prefix=pref)
            elif src in "DC":                   # SALE / PURCHASE / Discount ledgers = value; tax heads must say GST
                N.fix_map(f)
                D.apply_mapping(f, keep_map=True, abs_amounts=abs_amounts, id_prefix=pref)
            auto = dict(f["map"])
            labels = f["labels"]
            cols = list(range(len(labels)))
            aoa = D.sheet_aoa(f)
            totals = [sum(C.parse_amount(C._cell(r or [], c), abs_amounts)["v"] for r in aoa[f["hdrIdx"] + 1:])
                      for c in cols]
            wk = f"{fk}|{sheet}|{hdr}"
            with st.expander("Column mapping" + ("  ·  ⚠️ required column missing"
                                                 if not all(C.cols_of(auto.get(x, -1)) for x in req) else
                                                 "  ·  auto-detected" + (" (taxable value = sum of ledger columns)"
                                                                          if auto.get("ledgerMode") else "")),
                             expanded=not all(C.cols_of(auto.get(x, -1)) for x in req)):
                new_map = {"ledgerMode": auto.get("ledgerMode", False)}
                grid = st.columns(3)
                for n, fd in enumerate(C.FIELDS):
                    fkey = fd["key"]
                    title = fd["label"] + (" *" if fkey in req else "")
                    with grid[n % 3]:
                        if fkey in C.MULTI_FIELDS:
                            sel = st.multiselect(title, cols, key=f"{wk}|{fkey}",
                                                 **_kw(f"{wk}|{fkey}", default=C.cols_of(auto.get(fkey, -1))),
                                                 format_func=lambda c: _col_label(labels, c, totals))
                            new_map[fkey] = sel if len(sel) > 1 else (sel[0] if sel else -1)
                            if sel:
                                st.caption(f"Σ ₹{C.fmt_money(sum(totals[c] for c in sel))}")
                        else:
                            opts = [-1] + cols
                            cur = auto.get(fkey, -1)
                            v = st.selectbox(title, opts, **_kw(f"{wk}|{fkey}", index=opts.index(cur) if cur in opts else 0),
                                             key=f"{wk}|{fkey}",
                                             format_func=lambda c: "— not mapped —" if c == -1 else _col_label(labels, c))
                            new_map[fkey] = v
                st.caption("Amount fields can combine several columns (e.g. INPUT CGST (9%) + INPUT CGST 2.5%). In a Tally "
                           "ledger-wise register the taxable value is the sum of every purchase / expense ledger column.")
            if {k2: v for k2, v in new_map.items() if k2 != "ledgerMode"} != \
                    {k2: v for k2, v in auto.items() if k2 != "ledgerMode"}:
                f["map"] = new_map
                D.apply_mapping(f, keep_map=True, abs_amounts=abs_amounts, id_prefix=pref)
            if src == "J":
                journal_info(f, fk)
            missing = [C.FIELD_LABEL[x] for x in req if not C.cols_of(f["map"].get(x, -1))]
            if missing:
                st.error("Map the required column(s): " + ", ".join(missing) + " (open 'Column mapping').")
            counts = D.issue_summary(f["records"], f["excluded"])
            chips = [f"**{len(f['records']):,} records imported**"] + \
                [f"{n} {CHIP_TEXT.get(code, code)}" for code, n in counts.items() if n]
            st.markdown(" · ".join(chips))
            with st.expander("View validation details / records"):
                issues = D.issue_rows(f["records"], f["excluded"])
                if issues:
                    st.dataframe(pd.DataFrame(issues), hide_index=True, width="stretch", height=220)
                st.caption("Invalid records are flagged and still reconciled – nothing is silently discarded. "
                           "Total lines (e.g. Grand Total) are excluded and listed.")
                st.dataframe(R.record_frame(f["records"]).drop(columns=["Status", "id"]), hide_index=True,
                             width="stretch", height=260)
        built.append(f)
    ss.sides[src] = built
    if built and side_ready(src):
        recs = D.side_records(built)
        st.success(f"✅ {label} ready: {len(recs):,} records · taxable ₹{C.fmt_money(sum(r['taxable'] for r in recs))}")


# ---------------------------------------------------------------------------
# reconciliation state & helpers
# ---------------------------------------------------------------------------
def get_work() -> dict:
    tag = (ss.client_id, ss.fy)
    if ss.get("manual_for") != tag or "manual" not in ss:
        ss.manual = M.load(db, ss.client_id, ss.fy) if ss.client_id else M.new_work()
        ss.manual_for = tag
    return ss.manual


def save_work() -> None:
    M.save(db, ss.client_id, ss.fy, ss.manual)


# ---------------------------------------------------------------------------
# save work / resume  (per client + financial year, in the local database)
# ---------------------------------------------------------------------------
SESSION_SCHEMA = ("CREATE TABLE IF NOT EXISTS saved_session (client_id INTEGER NOT NULL, fy TEXT NOT NULL, "
                  "data TEXT NOT NULL, saved_at TEXT NOT NULL, PRIMARY KEY (client_id, fy))")
_FORM_KEYS = {"tol_taxable": "tolt", "tol_igst": "toli", "tol_cgst": "tolc", "tol_sgst": "tols"}


def session_snapshot() -> dict:
    files = {src: [{"path": f.get("path"), "name": f["name"], "sheet": f["sheet"], "hdrIdx": f["hdrIdx"],
                    "map": f["map"]} for f in ss.sides.get(src) or []] for src in "TGJDC"}
    return {"version": 1, "files": files, "matching": ss.get("matching_run"),
            "saved_at": datetime.now().strftime("%d-%m-%Y %H:%M")}


def save_session() -> dict | None:
    if ss.get("client_id") is None or not ss.get("fy"):
        return None
    snap = session_snapshot()
    db.execute(SESSION_SCHEMA)
    if any(snap["files"].values()):          # never overwrite a saved session with an empty one
        db.execute("INSERT OR REPLACE INTO saved_session(client_id, fy, data, saved_at) VALUES (?,?,?,?)",
                   (ss.client_id, ss.fy, json.dumps(snap, default=str), snap["saved_at"]))
    save_work()
    ss["_saved_at"] = snap["saved_at"]
    return snap


def load_session() -> dict | None:
    db.execute(SESSION_SCHEMA)
    rows = db.query("SELECT data FROM saved_session WHERE client_id=? AND fy=?", (ss.client_id, ss.fy))
    return json.loads(rows[0]["data"]) if rows else None


def build_side(src: str, entries: list[dict]) -> list[str]:
    """Load one side from files. entries: [{"path", "name", optional "sheet", "hdrIdx", "map"}].
    Without saved choices the worksheet, header row and columns are detected automatically.
    The upload pages then show the same choices."""
    problems, built, chosen = [], [], []
    ui = matching_ui()
    for k, fs in enumerate(entries):
        p = Path(fs.get("path") or "")
        if not fs.get("path") or not p.exists():
            problems.append(f"{fs.get('name') or p.name} is no longer in the client folder")
            continue
        f = _load_file(str(p), p.stat().st_mtime, "T" if src in "JDC" else src)
        f["path"] = str(p)
        if fs.get("sheet") in [x["name"] for x in f["sheets"]]:
            D.set_sheet(f, fs["sheet"])
        if fs.get("hdrIdx") is not None:
            f["hdrIdx"] = int(fs["hdrIdx"])
        if fs.get("map"):
            f["map"] = fs["map"]
        pref = f"{src}{k + 1}:" if src in "JDC" else ("" if k == 0 else f"{k + 1}:")
        D.apply_mapping(f, keep_map=bool(fs.get("map")), abs_amounts=bool(ui.get("absAmounts")) or src in "DC",
                        id_prefix=pref)
        fk = f"{src}|{p.name}|{p.stat().st_mtime}"
        if src in "DC" and not fs.get("map"):
            N.fix_map(f)
            D.apply_mapping(f, keep_map=True, abs_amounts=True, id_prefix=pref)
        if src == "J":
            if not fs.get("map"):
                D.journal_fix_map(f)
                D.apply_mapping(f, keep_map=True, abs_amounts=bool(ui.get("absAmounts")), id_prefix=pref)
            D.journal_filter(f, include_all=bool(ss.get(f"{fk}|jall")))
        built.append(f)
        chosen.append(p)
        fk = f"{src}|{p.name}|{p.stat().st_mtime}"
        hdr = f["hdrIdx"] + 1
        ss[f"{fk}|sheet"] = f["sheet"]
        ss[f"{fk}|{f['sheet']}|hdr"] = hdr
        wk = f"{fk}|{f['sheet']}|{hdr}"
        for fd in C.FIELDS:
            v = f["map"].get(fd["key"], -1)
            ss[f"{wk}|{fd['key']}"] = C.cols_of(v) if fd["key"] in C.MULTI_FIELDS else (v if isinstance(v, int) else -1)
    ss[f"files_{src}"] = chosen
    ss.sides = {**ss.sides, src: built}
    return problems


def restore_session(snap: dict) -> list[str]:
    """Rebuild both sides exactly as saved, re-run the reconciliation (manual work is re-applied)."""
    if snap.get("matching"):
        ss.matching_run = snap["matching"]
    problems = []
    for src in "TGJDC":
        problems += build_side(src, snap["files"].get(src, []))
    if side_ready("T") and side_ready("G"):
        run_recon()
    else:
        problems.append("both files are needed to re-run the reconciliation")
    return problems


def auto_continue_after_8a() -> str:
    """After a Table 8A download: load 8A, load the Tally register (saved choices, else the latest file),
    reconcile with saved manual work and open the Dashboard."""
    build_side("G", [{"path": str(x)} for x in ss.get("files_G") or []])
    if not side_ready("T"):
        snap = load_session()
        saved_t = [x for x in (snap or {}).get("files", {}).get("T", []) if x.get("path") and Path(x["path"]).exists()]
        if saved_t:
            if snap.get("matching"):
                ss.matching_run = snap["matching"]
            build_side("T", saved_t)
        elif candidate_files("T"):
            build_side("T", [{"path": str(candidate_files("T")[0])}])
        for src in "JDC":                  # journal, debit note and credit note registers: saved choice, else all files
            saved = [x for x in (snap or {}).get("files", {}).get(src, []) if x.get("path") and Path(x["path"]).exists()]
            if saved:
                build_side(src, saved)
            elif candidate_files(src) and not ss.sides.get(src):
                build_side(src, [{"path": str(p)} for p in candidate_files(src)])
    if side_ready("T") and side_ready("G"):
        res = run_recon()
        cnt = res["summary"]["counts"]
        c = current_client()
        db.audit("RECONCILIATION_RUN", f"automatic after Table 8A download: Tally={cnt['tally']} 8A={cnt['gstr']}",
                 c.id, c.name)
        ss["_nav_pending"] = "Dashboard"
        tally_names = ", ".join(f["name"] for f in ss.sides["T"])
        msg = (f"Table 8A downloaded and reconciled automatically with {tally_names}: "
               f"{cnt[R.ST['EXACT']]} exact, {cnt[R.ST['FORMAT']]} format, {cnt[R.ST['TAXDIFF']]} tax difference, "
               f"{cnt[R.ST['PARTIAL']]} partial, {cnt[R.ST['ONLY_T']]} only in Tally, {cnt[R.ST['ONLY_G']]} only in "
               f"GSTR-8A. Saved manual work was re-applied.")
        ss["_flash"] = msg
        return msg
    ss["_nav_pending"] = "Purchase Register Upload"
    msg = ("Table 8A downloaded and loaded. Upload the Tally Purchase Register to continue – then click "
           "START RECONCILIATION.")
    ss["_flash"] = msg
    return msg


def _resume_cb(snap):
    problems = restore_session(snap)
    ss["_flash"] = ("Saved work resumed – files, settings and manual work restored."
                    if not problems else "Resumed with problems: " + "; ".join(problems))


def resume_banner():
    """Offer to continue yesterday's work (shown when nothing is loaded yet)."""
    if ss.get("res") is not None or current_client() is None or ss.get("_resume_dismissed") == (ss.client_id, ss.fy):
        return
    snap = load_session()
    if not snap:
        return
    w = get_work()
    names = lambda src: ", ".join(f["name"] for f in snap["files"].get(src, [])) or "—"
    with st.container(border=True):
        st.markdown(f"#### 💾 Saved work found · {snap['saved_at']}\nTally: **{names('T')}** · GSTR-8A: "
                    f"**{names('G')}** · {len(w['links'])} manual link(s), {len(w['forbidden'])} unmatch(es), "
                    f"{sum(1 for m in w['meta'].values() if m.get('reviewed'))} reviewed line(s)")
        a, b, _ = st.columns([1, 1, 3])
        a.button("▶ Resume", type="primary", on_click=_resume_cb, args=(snap,), width="stretch", key="resume_btn")
        if b.button("Not now", width="stretch", key="resume_no"):
            ss["_resume_dismissed"] = (ss.client_id, ss.fy)
            st.rerun()


def backup_panel():
    """Backup file to keep a copy or continue on another computer (like 'Save work / Open saved work')."""
    import base64
    with st.expander("🗄️ Backup file – keep a copy, or continue on another computer"):
        c = current_client()
        a, b = st.columns(2)
        with a:
            st.markdown("**Download backup**")
            st.caption("One file with both source files, worksheet / column choices, matching rules and all manual "
                       "work. It contains client financial data – keep it as safely as the Excel files.")
            if st.button("Prepare backup file", key="bk_prep"):
                snap = save_session() or session_snapshot()
                blobs = {}
                for src in "TGJDC":
                    for fs in snap["files"].get(src, []):
                        if fs.get("path") and Path(fs["path"]).exists():
                            blobs[fs["path"]] = base64.b64encode(Path(fs["path"]).read_bytes()).decode()
                data = {"kind": "gstrecon-backup", "version": 1, "client": {"name": c.name, "gstin": c.gstin},
                        "fy": ss.fy, "session": snap, "work": get_work(), "files": blobs}
                ss["_backup"] = json.dumps(data).encode()
            if ss.get("_backup"):
                st.download_button("⬇️ Download backup file", ss["_backup"],
                                   f"GST_Recon_{c.gstin}_{ss.fy.replace('-', '_')}_{datetime.now():%Y%m%d_%H%M}"
                                   ".gstrecon.json", "application/json", key="bk_dl")
        with b:
            st.markdown("**Open saved work**")
            up = st.file_uploader("Backup file (.gstrecon.json)", type=["json"], key="bk_up")
            if up is not None and st.button("Restore this backup", type="primary", key="bk_restore"):
                try:
                    data = json.loads(up.getvalue())
                    assert data.get("kind") == "gstrecon-backup"
                except Exception:
                    st.error("This is not a backup file of this tool.")
                    return
                if data["client"]["gstin"] != c.gstin or data["fy"] != ss.fy:
                    st.error(f"This backup is for {data['client']['name']} ({data['client']['gstin']}), FY "
                             f"{data['fy']}. Select that client and financial year first.")
                    return
                fo = folders()
                snap = data["session"]
                for src in "TGJDC":
                    for fs in snap["files"].get(src, []):
                        blob = data["files"].get(fs.get("path") or "")
                        if blob is None:
                            continue
                        raw = base64.b64decode(blob)
                        target = fo[{"G": "Table_8A", "T": "Purchase_Register", "J": "Journal_Register",
                                     "D": "Debit_Note_Register", "C": "Credit_Note_Register"}[src]] / fs["name"]
                        if not target.exists() or target.read_bytes() != raw:
                            if target.exists():
                                target = target.with_name(f"{target.stem}_restored_{datetime.now():%Y%m%d_%H%M%S}"
                                                          f"{target.suffix}")
                            target.write_bytes(raw)
                        fs["path"] = str(target)
                ss.manual = {**M.new_work(), **data["work"]}
                ss.manual_for = (ss.client_id, ss.fy)
                problems = restore_session(snap)
                db.audit("WORK_RESTORED_FROM_BACKUP", up.name, c.id, c.name)
                ss["_flash"] = "Backup restored." + (" Problems: " + "; ".join(problems) if problems else "")
                st.rerun()


def run_recon() -> dict:
    T = D.side_records(ss.sides.get("T") or []) + D.side_records(ss.sides.get("J") or [])
    G = D.side_records(ss.sides.get("G") or [])
    res = R.run(T, G, matching_ui(), get_work())
    res["notes"] = notes_check()
    ss.res = res
    ss.report_path = None
    try:
        save_session()
    except Exception as exc:          # saving must never break the reconciliation
        log.warning("Auto-save failed: %s", exc)
    return res


def notes_check() -> dict | None:
    """Debit / Credit Note registers vs the 8A (CDNR notes + GSTIN presence). None when there is nothing to check."""
    gfiles = ss.sides.get("G") or []
    dn, cn = ss.sides.get("D") or [], ss.sides.get("C") or []
    gfile = gfiles[0] if gfiles else None
    if not dn and not cn and not N.parse_8a_notes(gfile):
        return None
    tol = int(round(float(matching_ui().get("tol_taxable", 1.0)) * 100))
    try:
        return N.check(dn, cn, gfile, D.side_records(gfiles), tol_paise=tol)
    except Exception as exc:                  # the notes check must never break the invoice reconciliation
        log.exception("Notes check failed")
        return {"error": str(exc)}


def after_manual(msg: str) -> None:
    save_work()
    run_recon()
    db.audit("MANUAL_MATCHING", msg, ss.client_id, current_client().name)
    ss["_flash"] = msg


def show_flash():
    msg = ss.pop("_flash", None)
    if msg:
        st.success("✅ " + msg)


def fmt_amt(paise) -> str:
    return C.fmt_money(paise)


def matching_rules_form(ui: dict, prefix: str) -> dict:
    u = dict(ui)
    a, b, c = st.columns(3)
    a.markdown("**Tolerances (₹)**")
    for f, lab in (("taxable", "Taxable value"), ("igst", "IGST"), ("cgst", "CGST"), ("sgst", "SGST")):
        u["tol_" + f] = a.number_input(lab, 0.0, 100000.0, float(u["tol_" + f]), 0.5, key=f"{prefix}tol{f}")
    b.markdown("**Dates & levels**")
    u["dateTolDays"] = b.number_input("Date difference allowed for a clean match (days)", 0, 365,
                                      int(u["dateTolDays"]), key=f"{prefix}dt")
    u["validationWindowDays"] = b.number_input("Validation window for L3–L6 (days)", 0, 365,
                                               int(u["validationWindowDays"]), key=f"{prefix}vw")
    u["enableL3"] = b.checkbox("L3 – numeric portion + financial validation", bool(u["enableL3"]), key=f"{prefix}l3")
    u["enableL4"] = b.checkbox("L4 – fuzzy similarity", bool(u["enableL4"]), key=f"{prefix}l4")
    u["fuzzyThreshold"] = b.slider("Fuzzy threshold (%)", 50, 100, int(u["fuzzyThreshold"]), key=f"{prefix}fz")
    u["enableL5"] = b.checkbox("L5 – numeric portion + date (amounts may differ)", bool(u["enableL5"]), key=f"{prefix}l5")
    u["enableL6"] = b.checkbox("L6 – same amounts + date (number typed differently)", bool(u["enableL6"]),
                               key=f"{prefix}l6")
    c.markdown("**Invoice number & amounts**")
    u["separators"] = c.text_input("Separators to ignore", u["separators"], key=f"{prefix}sep")
    u["ignoreCase"] = c.checkbox("Ignore case", bool(u["ignoreCase"]), key=f"{prefix}ic")
    u["stripLeadingZeros"] = c.checkbox("Remove leading zeros (000456 = 456)", bool(u["stripLeadingZeros"]),
                                        key=f"{prefix}lz")
    u["stripFY"] = c.checkbox("Ignore FY suffix such as /2025-26", bool(u["stripFY"]), key=f"{prefix}fy")
    u["rcmSeparate"] = c.checkbox("RCM invoices: judge on taxable value only", bool(u["rcmSeparate"]), key=f"{prefix}rcm")
    u["absAmounts"] = c.checkbox("Make amounts absolute (ignore signs)", bool(u["absAmounts"]), key=f"{prefix}abs")
    return u


# ---------------------------------------------------------------------------
# pages: dashboard & reconciliation
# ---------------------------------------------------------------------------
def workflow_steps():
    f = folders()
    portal = ss.get("portal")
    has_8a = bool(candidate_files("G")) if f else False
    res = ss.get("res")
    return [
        ("Select client", current_client() is not None, "Client Management",
         "Add a client (tab 'Add client'), then pick it in the sidebar under STEP 1."),
        ("Select financial year", ss.fy is not None and current_client() is not None, "Client Management",
         "Choose the financial year in the sidebar under STEP 2."),
        ("Connect to GST Portal", bool(portal and portal.status.phase not in ("not_started", "closed", "error")) or has_8a,
         "GST Portal Download", "Click 'START AUTOMATIC TABLE 8A DOWNLOAD' – or use the other tabs."),
        ("Authenticate & download Table 8A", has_8a, "GST Portal Download",
         "You type the CAPTCHA / OTP; the tool downloads, unzips and loads Table 8A."),
        ("Upload Tally Purchase Register", bool(f and candidate_files("T")), "Purchase Register Upload",
         "Choose the Tally export, then click 'Save uploaded file(s) to client folder'."),
        ("Validate both datasets", side_ready("T") and side_ready("G"),
         "GST Portal Download" if not side_ready("G") else "Purchase Register Upload",
         "Check the record count and column mapping of each file."),
        ("Start reconciliation", res is not None, "Reconciliation", "Click START RECONCILIATION."),
        ("Resolve open items (manual matching)", res is not None and bool(get_work()["audit"]), "Manual Matching",
         "Link, unmatch, confirm and review – same as the browser tool."),
        ("Download Excel report", ss.report_path is not None, "Reports",
         "Click 'Generate Excel report', then 'Download'."),
    ]


def page_dashboard():
    c = current_client()
    st.title("📊 Reconciliation Dashboard")
    st.caption(f"{c.label} · FY {ss.fy}" if c else "No client selected")
    show_flash()
    resume_banner()
    left, right = st.columns([1.35, 3])
    steps = workflow_steps()
    nxt = next((i for i, s in enumerate(steps) if not s[1]), None)
    with left:
        st.markdown("**Workflow** — click a step to open it")
        for n, (label, done, target, hint) in enumerate(steps, start=1):
            st.button(f"{'✅' if done else ('👉' if n - 1 == nxt else '⬜')}  STEP {n}: {label}", key=f"wf_{n}",
                      on_click=go, args=(target, f"STEP {n}: {hint}"), width="stretch",
                      type="primary" if n - 1 == nxt else "secondary")
    with right:
        if ss.get("res") is None:
            if nxt is not None:
                label, _, target, hint = steps[nxt]
                st.info(f"**Next: STEP {nxt + 1} — {label}.** {hint}")
                st.button(f"➡️  Go to {target}", on_click=go, args=(target, f"STEP {nxt + 1}: {hint}"),
                          type="primary", key="wf_next")
        else:
            render_summary(ss.res)
    if ss.get("res") is not None:
        render_tabs(ss.res)
    if c is not None and ss.fy:
        backup_panel()


def render_summary(res):
    sm = res["summary"]
    c, fin = sm["counts"], sm["fin"]
    total_lines = len(res["rows"])
    reviewed = sum(1 for r in res["rows"] if r.get("reviewed"))
    k = st.columns(4)
    k[0].container(key="kpi_tally").metric("Invoices in Tally", f"{c['tally']:,}")
    k[1].container(key="kpi_gstr").metric("Invoices in GSTR-8A", f"{c['gstr']:,}")
    k[2].container(key="kpi_matched").metric("Matched lines", f"{c['matched']:,}", help="Exact + format + tax difference + partially matched")
    k[3].container(key="kpi_reviewed").metric("Reviewed", f"{reviewed} / {total_lines}")
    k = st.columns(4)
    k[0].container(key="kpi_exact").metric("Exact matches", f"{c[R.ST['EXACT']]:,}")
    k[1].container(key="kpi_format").metric("Invoice format matches", f"{c[R.ST['FORMAT']]:,}")
    k[2].container(key="kpi_taxdiff").metric("Tax differences", f"{c[R.ST['TAXDIFF']]:,}")
    k[3].container(key="kpi_partial").metric("Partially matched", f"{c[R.ST['PARTIAL']]:,}", help="needs confirmation")
    k = st.columns(4)
    k[0].container(key="kpi_onlyt").metric("Only in Tally", f"{c[R.ST['ONLY_T']]:,}")
    k[1].container(key="kpi_onlyg").metric("Only in GSTR-8A", f"{c[R.ST['ONLY_G']]:,}")
    k[2].container(key="kpi_dup").metric("Duplicate invoices", f"{c[R.ST['DUP']]:,}")
    k[3].container(key="kpi_amb").metric("Ambiguous matches", f"{c[R.ST['AMB']]:,}", help="need manual selection")
    st.markdown(f"**Financial summary** (all {total_lines:,} reconciliation lines)")
    data = []
    for label, key in (("Taxable Value", "taxable"), ("IGST", "igst"), ("CGST", "cgst"), ("SGST / UTGST", "sgst"),
                       ("Total Tax", "total")):
        t, g = fin[key]["t"], fin[key]["g"]
        data.append({"Particulars": label, "Tally (₹)": fmt_amt(t), "GSTR-8A (₹)": fmt_amt(g),
                     "Difference (₹)": fmt_amt(t - g)})
    st.dataframe(pd.DataFrame(data), hide_index=True, width="stretch")
    st.caption("Differences are always Tally − GSTR-8A.")
    render_revised(res)
    nres = res.get("notes")
    if nres and nres.get("error"):
        st.warning(f"Debit / Credit Notes check could not run: {nres['error']}")
    elif nres:
        cnt = nres["counts"]
        st.info(f"🧾 **Debit / Credit Notes vs 8A:** {nres['n_d']} debit + {nres['n_c']} credit notes · party GSTIN in "
                f"8A for {nres['gstin_in8a']} · matched with supplier notes {sum(cnt[x] for x in N.MATCHED)} · "
                f"not in 8A {cnt[N.ST['NOT_G']] + cnt[N.ST['NOT_X']]} · supplier notes not in Tally "
                f"{cnt[N.ST['ONLY_G']]}. Details in the tab *Debit / Credit Notes* below the dashboard.")
    sts = list(C.ALL_STATUSES)
    vals = [c[x] for x in sts]
    nice = {R.ST["EXACT"]: "Exact Match", R.ST["FORMAT"]: "Invoice Format Difference", R.ST["TAXDIFF"]: "Tax Difference",
            R.ST["PARTIAL"]: "Partially Matched", R.ST["ONLY_T"]: "Only in Tally", R.ST["ONLY_G"]: "Only in GSTR-8A",
            R.ST["DUP"]: "Duplicate Invoice", R.ST["AMB"]: "Ambiguous Match"}
    bar_colors = {R.ST["EXACT"]: "#1E8E4F", R.ST["FORMAT"]: "#0F8C83", R.ST["TAXDIFF"]: "#C0362C",
                  R.ST["PARTIAL"]: "#B7791F", R.ST["ONLY_T"]: "#D9731A", R.ST["ONLY_G"]: "#C2417A",
                  R.ST["DUP"]: "#6B4FD3", R.ST["AMB"]: "#5B6B80"}
    fig = pgo.Figure(pgo.Bar(x=vals, y=[nice[x] for x in sts], orientation="h",
                             marker_color=[bar_colors[x] for x in sts], text=vals,
                             textposition="outside", cliponaxis=False,
                             hovertemplate="%{y}: %{x} line(s)<extra></extra>"))
    fig.update_layout(title="Reconciliation lines by status", height=330, margin=dict(l=10, r=40, t=45, b=10),
                      yaxis=dict(autorange="reversed", automargin=True), plot_bgcolor="rgba(0,0,0,0)", bargap=0.35,
                      xaxis=dict(gridcolor="rgba(128,128,128,.15)"))
    st.plotly_chart(fig, width="stretch")


def render_revised(res):
    """Revised difference: what is left after the differences the user confirmed / reviewed."""
    rd = R.revised_differences(res["rows"])
    st.markdown("**Revised difference after your confirmations**")
    data = []
    for key, label in R.REVISED_LINES:
        d = rd[key]
        data.append({"Particulars": label.strip(), "Lines": d["n"], "Taxable (₹)": fmt_amt(d["taxable"]),
                     "IGST (₹)": fmt_amt(d["igst"]), "CGST (₹)": fmt_amt(d["cgst"]), "SGST (₹)": fmt_amt(d["sgst"]),
                     "Total Tax (₹)": fmt_amt(d["tax"])})
    mark = {"total": "", "accepted": "✅ ", "revised": "🔴 "}
    for (key, _), row in zip(R.REVISED_LINES, data):
        row["Particulars"] = mark.get(key, "") + row["Particulars"]
    st.dataframe(pd.DataFrame(data), hide_index=True, width="stretch",
                 column_config={"Particulars": st.column_config.TextColumn(width="medium")})
    a = rd["accepted"]
    if a["n"]:
        st.caption(f"✅ {a['n']} matched line(s) confirmed, linked or reviewed by you – {a['n_diff']} of them carry a "
                   f"difference (taxable ₹{fmt_amt(a['taxable'])}, tax ₹{fmt_amt(a['tax'])}), which is now treated as "
                   "accepted. To undo, untick *Mark as reviewed* or *Unmatch* the line. The full list is in the Excel "
                   "report, sheet *Accepted Differences*.")
    else:
        st.caption("Nothing accepted yet. Open a line under *Tax Differences* (or any matched tab), check it, then click "
                   "**✅ Confirm match** or tick **Mark as reviewed** → *Save review*: its difference moves from "
                   "C (still to be explained) to B (accepted).")


def _row_table(rows):
    data = []
    for r in rows:
        flags = (" · JOURNAL" if any(x.get("journal") for x in r["t"]) else "") + \
            (" · MANUAL" if r.get("manual") else "") + (" · ✓ REVIEWED" if r.get("reviewed") else "") + \
            (" · RCM" if r["rcm"] else "") + (" · 💡 possible match" + (" (other GSTIN)" if r.get("crossHint") else "")
                                             if r.get("hasHint") else "")
        data.append({"Status": r["status"] + flags, "GSTIN": r["gstin"], "Supplier": r["name"],
                     "Tally Invoice": ", ".join(x["inv"] for x in r["t"]),
                     "GSTR-8A Invoice": ", ".join(x["inv"] for x in r["g"]),
                     "Tally Date": ", ".join(C.fmt_date(x["date"]) for x in r["t"] if x["date"]),
                     "8A Date": ", ".join(C.fmt_date(x["date"]) for x in r["g"] if x["date"]),
                     "Tally Taxable": r["totals"]["t_taxable"] / 100 if r["t"] else None,
                     "8A Taxable": r["totals"]["g_taxable"] / 100 if r["g"] else None,
                     "Taxable Diff": r["diffs"]["taxable"] / 100,
                     "Tax Diff": (r["diffs"]["igst"] + r["diffs"]["cgst"] + r["diffs"]["sgst"]) / 100,
                     "Method": r["method"], "Remarks": r.get("remark", "")})
    return pd.DataFrame(data)


def _filter(rows, q, supplier, review):
    out = rows
    if supplier != "All suppliers":
        out = [r for r in out if r["gstin"] == supplier.split(" · ")[0]]
    if review == "Reviewed":
        out = [r for r in out if r.get("reviewed")]
    elif review == "Not reviewed":
        out = [r for r in out if not r.get("reviewed")]
    if q:
        ql = q.lower()
        out = [r for r in out if ql in " ".join([r["gstin"], r["name"], r["status"], r.get("remark", "")] +
                                                [x["inv"] for x in r["t"] + r["g"]]).lower()]
    return out


def render_tabs(res):
    rows = res["rows"]
    st.markdown("#### Reconciliation lines")
    f1, f2, f3 = st.columns([2, 2, 1])
    q = f1.text_input("🔎 Search invoice no., GSTIN, supplier, remark", key="rt_q")
    sups = sorted({(r["gstin"], r["name"]) for r in rows if r["gstin"]})
    supplier = f2.selectbox("Supplier", ["All suppliers"] + [f"{g} · {n}" for g, n in sups], key="rt_sup")
    review = f3.selectbox("Review", ["All", "Reviewed", "Not reviewed"], key="rt_rev")
    view = _filter(rows, q, supplier, review)
    rc = R.rcm_summary(view)
    names = [f"{name} ({len(view) if st_ is None else sum(1 for r in view if r['status'] == st_)})"
             for name, st_ in R.TAB_ORDER] + [f"RCM Invoices (8A) ({len(rc['list'])})"]
    nres = res.get("notes")
    if nres and not nres.get("error"):
        names.append(f"Debit / Credit Notes ({len(nres['rows'])})")
    # remember the open tab by name (counts in the labels change after manual work)
    base = lambda n: n.split(" (")[0]
    active = ss.get("_active_tab")
    default = next((n for n in names if base(n) == active), None)
    if ss.get("status_tab") not in names:
        ss.pop("status_tab", None)

    def _remember():
        if ss.get("status_tab"):
            ss["_active_tab"] = base(ss["status_tab"])
    tabs = st.container(key="statustabs").tabs(names, key="status_tab", on_change=_remember,
                                                **({"default": default} if default and "status_tab" not in ss else {}))
    for (name, st_), tab in zip(R.TAB_ORDER, tabs):
        with tab:
            lst = view if st_ is None else [r for r in view if r["status"] == st_]
            if not lst:
                st.caption("No lines.")
                continue
            sel = st.dataframe(_row_table(lst), hide_index=True, width="stretch", height=380, on_select="rerun",
                               selection_mode="single-row", key=f"tab_{name}")
            if sel and sel.selection.rows:
                row_detail(res, lst[sel.selection.rows[0]], f"d_{name}")
            else:
                st.caption("👆 Click a row for details, review and manual actions.")
    with tabs[len(R.TAB_ORDER)]:
        render_rcm(res, rc)
    if len(tabs) > len(R.TAB_ORDER) + 1:
        with tabs[-1]:
            render_notes(nres)


def render_notes(nres: dict) -> None:
    """Debit / Credit Note registers checked against GSTR-8A."""
    cnt = nres["counts"]
    matched = sum(cnt[x] for x in N.MATCHED)
    k = st.columns(4)
    k[0].container(key="kpi_nt_tally").metric("Tally notes", f"{nres['n_d']} DN · {nres['n_c']} CN")
    k[1].container(key="kpi_nt_gstin").metric("Party GSTIN found in 8A", f"{nres['gstin_in8a']} notes",
                                              help=f"{nres['gstins_in8a']} different GSTIN(s) – B2B invoices or notes")
    k[2].container(key="kpi_nt_match").metric("Matched with 8A notes", f"{matched}",
                                              help=f"{cnt[N.ST['DIFF']]} of them with an amount difference")
    k[3].container(key="kpi_nt_only").metric("8A notes not in Tally", f"{cnt[N.ST['ONLY_G']]}",
                                             help=f"{nres['notes8a']} note(s) in the 8A CDNR sheet")
    if not nres["has_cdnr"]:
        st.warning("The GSTR-8A file has no **CDNR** sheet, so supplier notes cannot be matched – only the GSTIN check "
                   "is done.")
    st.caption(" · ".join(f"{v}: **{cnt[v]}**" for v in N.ST.values() if cnt[v]))
    a, b, c = st.columns([2, 2, 1])
    show = a.multiselect("Status", list(N.ST.values()), key="nt_status", placeholder="All statuses")
    q = b.text_input("🔎 Search party, GSTIN, note no.", key="nt_q")
    only_in8a = c.checkbox("GSTIN in 8A only", key="nt_in8a")
    data = [N.row_record(ln, i) for i, ln in enumerate(nres["rows"])]
    if show:
        data = [d for d in data if d["Status"] in show]
    if only_in8a:
        data = [d for d in data if d["GSTIN in 8A?"].startswith("Yes")]
    if q:
        ql = q.lower()
        data = [d for d in data if ql in " ".join(str(d[x]) for x in ("Party", "GSTIN", "Tally Note No.",
                                                                       "8A Note No.")).lower()]
    if not data:
        st.caption("No notes in this view.")
        return
    order = ["Sr. No.", "Status", "GSTIN in 8A?"] + [c for c in N.COLUMNS if c not in ("Sr. No.", "Status", "GSTIN in 8A?")]
    df = pd.DataFrame(data)[order]
    money = {c: st.column_config.NumberColumn(format="%.2f") for c in N.COLUMNS
             if any(k in c for k in ("Taxable", "IGST", "CGST", "SGST", "Tax", "Difference")) and "invoices" not in c}
    st.dataframe(df, hide_index=True, width="stretch", height=420,
                 column_config={**money, "Status": st.column_config.TextColumn(width="large"),
                                "Party": st.column_config.TextColumn(width="medium")})
    st.caption("Our debit note ↔ supplier's credit note in 8A; supplier's debit note (booked as Credit Note) ↔ 8A debit "
               "note. Matched on note number first, then taxable value + tax within the tolerance, nearest date. "
               "The same list is in the Excel report, sheet *Debit-Credit Notes*.")


def row_detail(res, row, kp):
    S = res["settings"]
    with st.container(border=True):
        st.markdown(f"#### {row['status']}" + ("  ·  🖐️ MANUAL" if row.get("manual") else "") +
                    ("  ·  ✅ REVIEWED" if row.get("reviewed") else "") + ("  ·  RCM" if row["rcm"] else ""))
        st.caption(f"{row['method'] or 'No automatic match'}" +
                   (f" · confidence {row['confidence']}%" if row.get("confidence") is not None else ""))
        recs_t, recs_g = row["t"], row["g"]
        data = [{"Field": "Invoice number", "Tally": ", ".join(x["inv"] for x in recs_t),
                 "GSTR-8A": ", ".join(x["inv"] for x in recs_g), "Difference (Tally − 8A)": ""},
                {"Field": "Invoice date", "Tally": ", ".join(C.fmt_date(x["date"]) or x.get("dateRaw", "") for x in recs_t),
                 "GSTR-8A": ", ".join(C.fmt_date(x["date"]) or x.get("dateRaw", "") for x in recs_g),
                 "Difference (Tally − 8A)": f"{row['dateDiff']} day(s)" if row.get("dateDiff") else ""},
                {"Field": "GSTIN", "Tally": ", ".join(x["gstin"] for x in recs_t),
                 "GSTR-8A": ", ".join(x["gstin"] for x in recs_g), "Difference (Tally − 8A)": ""}]
        for f, lab in (("taxable", "Taxable value"), ("igst", "IGST"), ("cgst", "CGST"), ("sgst", "SGST")):
            d = row["diffs"][f]
            data.append({"Field": lab, "Tally": fmt_amt(row["totals"]["t_" + f]) if recs_t else "",
                         "GSTR-8A": fmt_amt(row["totals"]["g_" + f]) if recs_g else "",
                         "Difference (Tally − 8A)": (("⚠️ " if abs(d) > S["tol"][f] and recs_t and recs_g else "")
                                                     + fmt_amt(d)) if recs_t and recs_g else ""})
        data.append({"Field": "Excel row(s)", "Tally": ", ".join(str(x["row"]) for x in recs_t),
                     "GSTR-8A": ", ".join(str(x["row"]) for x in recs_g), "Difference (Tally − 8A)": ""})
        st.dataframe(pd.DataFrame(data), hide_index=True, width="stretch")
        st.info("**Why:** " + row["explanation"] + ("\n\n" + "\n".join("- " + n for n in row["notes"]) if row["notes"] else ""))
        work = get_work()
        rk = row["key"]
        cands = row.get("cands") or []
        if cands:
            st.markdown("**Candidates** – click *Link* next to the right invoice")
            base = (recs_t or recs_g)[0]
            for cd in cands:
                o = res["byId"].get(cd["id"])
                if not o:
                    continue
                cur = res["recRow"].get(o["id"])
                a, b = st.columns([5, 1])
                a.write(f"{'Tally' if o['src'] == 'T' else 'GSTR-8A'} row {o['row']}: **{o['inv']}** · {o['gstin']} · "
                        f"{C.fmt_date(o['date'])} · taxable ₹{fmt_amt(o['taxable'])} · similarity {cd.get('sim', '')}%"
                        + (f" · {cd['hint']}" if cd.get("hint") else "") + (f" · now: {cur['status']}" if cur else ""))
                if b.button("Link", key=f"{kp}|lk|{rk}|{o['id']}"):
                    M.link(work, base, [o], "", res["recRow"])
                    after_manual(f"Linked {base['inv']} ↔ {o['inv']}")
                    st.rerun()
        a, b, c = st.columns([2, 1, 1])
        remark = a.text_input("Remarks", value=row.get("remark", ""), key=f"{kp}|rem|{rk}")
        reviewed = a.checkbox("Mark as reviewed", value=bool(row.get("reviewed")), key=f"{kp}|rv|{rk}")
        rcm_paid = None
        if row["rcm"] and row["g"]:
            g8 = sum(x["igst"] + x["cgst"] + x["sgst"] for x in row["g"])
            v = a.number_input("Tally RCM amount (₹) – leave as is if equal to 8A RCM tax", 0.0, 1e12,
                               float((row.get("rcmPaid") if row.get("rcmPaid") is not None else g8) / 100), 1.0,
                               key=f"{kp}|rcm|{rk}")
            rcm_paid = int(round(v * 100))
        if a.button("💾 Save review", key=f"{kp}|save|{rk}"):
            M.set_review(work, row, reviewed, remark, rcm_paid)
            save_work()
            ss["_flash"] = "Review saved"
            st.rerun()
        if row["kind"] == "MATCH":
            if not row.get("manual") and b.button("✅ Confirm match" if row["level"] not in (4,) else "✅ Confirm fuzzy match",
                                                  key=f"{kp}|conf|{rk}", type="primary"):
                M.confirm(work, row, remark)
                after_manual("Match confirmed")
                st.rerun()
            if c.button("❌ Unmatch", key=f"{kp}|un|{rk}",
                        help="These records will not be auto-matched to each other again (allow it again in the Audit "
                             "trail)."):
                M.unmatch(work, row, remark)
                after_manual("Invoices unmatched")
                st.rerun()
        else:
            base = (recs_t or recs_g)[0]
            b.button("🔗 Find match manually…", key=f"{kp}|find|{rk}", type="primary", on_click=_find_manually,
                     args=(base,))


def _find_manually(base):
    """Button callback (runs before widgets are drawn): open Manual Matching on this invoice."""
    ss["_mm_pending"] = {"mm_base": "Tally" if base["src"] == "T" else "GSTR-8A", "mm_incl": True, "mm_q": "",
                         "mm_sel": base["id"], "mm_mode": "🔗 Link invoices"}
    ss["nav"] = "Manual Matching"


def render_rcm(res, rc):
    tot, cf = rc["tot"], rc["tot"]["conf"]
    work = get_work()
    bk = work.setdefault("rcmBooks", {"igst": None, "cgst": None, "sgst": None})
    st.markdown("**Reverse charge (RCM) – tax payable reconciliation**")
    data = [
        {"": f"A. RCM tax as per GSTR-8A ({tot['n']} invoices)", "IGST": tot["igst"], "CGST": tot["cgst"],
         "SGST": tot["sgst"]},
        {"": f"B. RCM recorded in Tally – reviewed ({cf['n']} of {tot['withRcm8A']})", "IGST": cf["igst"],
         "CGST": cf["cgst"], "SGST": cf["sgst"]},
        {"": "A − B = not yet confirmed", "IGST": tot["igst"] - cf["igst"], "CGST": tot["cgst"] - cf["cgst"],
         "SGST": tot["sgst"] - cf["sgst"]},
        {"": "C. RCM Tax Payable ledger (Tally books)", "IGST": bk.get("igst") or 0, "CGST": bk.get("cgst") or 0,
         "SGST": bk.get("sgst") or 0},
        {"": "B − C", "IGST": cf["igst"] - (bk.get("igst") or 0), "CGST": cf["cgst"] - (bk.get("cgst") or 0),
         "SGST": cf["sgst"] - (bk.get("sgst") or 0)}]
    for d in data:
        d["Total"] = d["IGST"] + d["CGST"] + d["SGST"]
        for k in ("IGST", "CGST", "SGST", "Total"):
            d[k] = fmt_amt(d[k])
    st.dataframe(pd.DataFrame(data), hide_index=True, width="stretch")
    with st.expander("Enter C. RCM Tax Payable ledger amounts from Tally (optional)"):
        x, y, z, w2 = st.columns(4)
        vals = [x.number_input(h, 0.0, 1e12, float((bk.get(k) or 0) / 100), 1.0, key=f"rcmbk_{k}")
                for h, k, x in (("IGST ₹", "igst", x), ("CGST ₹", "cgst", y), ("SGST ₹", "sgst", z))]
        if w2.button("Save ledger amounts"):
            work["rcmBooks"] = {k: int(round(v * 100)) for k, v in zip(("igst", "cgst", "sgst"), vals)}
            save_work()
            ss["_flash"] = "RCM ledger amounts saved"
            st.rerun()
    if not rc["list"]:
        st.caption("No RCM invoices. (If your 8A has a 'Supply Attract Reverse Charge' column, check it is mapped.)")
        return
    work = get_work()
    g8 = lambda r: sum(x["igst"] + x["cgst"] + x["sgst"] for x in r["g"])
    f1, f2 = st.columns([2, 3])
    show = f1.radio("Show", ["All", "Pending", "Confirmed"], horizontal=True, key="rcm_show",
                    label_visibility="collapsed")
    lst = [r for r in rc["list"] if show == "All" or (show == "Confirmed") == bool(r.get("reviewed"))]
    n_conf = sum(1 for r in rc["list"] if r.get("reviewed"))
    f2.markdown(f"**{n_conf}** of **{len(rc['list'])}** RCM invoice(s) confirmed as recorded in Tally")
    if not lst:
        st.caption("No RCM invoices in this view.")
        return
    nonce = ss.get("rcm_nonce", 0)
    tab = pd.DataFrame([{
        "✓ RCM recorded in Tally": bool(r.get("reviewed")),
        "Tally RCM amount ₹": ((r["rcmPaid"] if r.get("rcmPaid") is not None else g8(r)) / 100),
        "Supplier": r["name"], "8A Invoice": ", ".join(x["inv"] for x in r["g"]),
        "Tally Invoice": ", ".join(x["inv"] for x in r["t"]),
        "8A Taxable": sum(x["taxable"] for x in r["g"]) / 100, "RCM Tax (8A)": g8(r) / 100,
        "Status": r["status"], "Assessment": R.rcm_assessment(r, res["settings"]), "Remarks": r.get("remark", "")}
        for r in lst])
    st.caption("Tick **✓ RCM recorded in Tally** after checking the invoice in Tally – it is saved at once and "
               "counted in B. If Tally holds a different amount, type it in **Tally RCM amount ₹**.")
    edited = st.data_editor(
        tab, hide_index=True, width="stretch", height=min(420, 38 + 35 * len(lst)), num_rows="fixed",
        key=f"rcm_editor_{show}_{nonce}",
        disabled=[c for c in tab.columns if c not in ("✓ RCM recorded in Tally", "Tally RCM amount ₹", "Remarks")],
        column_config={"✓ RCM recorded in Tally": st.column_config.CheckboxColumn(width="small"),
                       "Tally RCM amount ₹": st.column_config.NumberColumn(format="%.2f", min_value=0.0),
                       "8A Taxable": st.column_config.NumberColumn(format="%.2f"),
                       "RCM Tax (8A)": st.column_config.NumberColumn(format="%.2f"),
                       "Assessment": st.column_config.TextColumn(width="large")})
    changed = 0
    for i, r in enumerate(lst):
        new_rev = bool(edited.iloc[i]["✓ RCM recorded in Tally"])
        amt = edited.iloc[i]["Tally RCM amount ₹"]
        new_paid = int(round(float(amt) * 100)) if amt is not None and not pd.isna(amt) else g8(r)
        new_rem = str(edited.iloc[i]["Remarks"] or "")
        old_paid = r["rcmPaid"] if r.get("rcmPaid") is not None else g8(r)
        if new_rev != bool(r.get("reviewed")) or new_paid != old_paid or new_rem != (r.get("remark") or ""):
            if new_paid != old_paid:
                new_rev = True            # typing the Tally amount confirms the invoice (as in the browser tool)
            M.set_review(work, r, new_rev, new_rem, new_paid if new_paid != g8(r) or r.get("rcmPaid") is not None
                         else None)
            changed += 1
    if changed:
        M.apply_meta(res["rows"], work)
        save_session()
        ss["rcm_nonce"] = nonce + 1
        ss["_flash"] = f"RCM confirmation saved ({changed} invoice(s))"
        st.rerun()
    pend = [r for r in lst if not r.get("reviewed")]
    a, b = st.columns([1, 3])
    if a.button(f"✅ Confirm all shown ({len(pend)})", disabled=not pend, key="rcm_all"):
        for r in pend:
            M.set_review(work, r, True, r.get("remark", ""))
        M.apply_meta(res["rows"], work)
        save_session()
        ss["rcm_nonce"] = nonce + 1
        ss["_flash"] = f"{len(pend)} RCM invoice(s) confirmed as recorded in Tally"
        st.rerun()
    with st.expander("Open an RCM invoice for full details / unmatch / link"):
        pick = st.selectbox("RCM invoice", range(len(lst)), key=f"rcm_pick_{show}",
                            format_func=lambda i: f"{lst[i]['name']} · 8A {', '.join(x['inv'] for x in lst[i]['g'])} · "
                                                  f"Tally {', '.join(x['inv'] for x in lst[i]['t']) or '—'}")
        row_detail(res, lst[pick], "d_rcm")


def _save_uploads(ups, folder: Path, tag: str) -> list[Path]:
    saved = []
    for up in ups:
        target = folder / Path(up.name).name
        if target.exists():
            target = target.with_name(f"{target.stem}_{datetime.now():%Y%m%d_%H%M%S}{target.suffix}")
        target.write_bytes(up.getvalue())
        saved.append(target)
        db.audit(tag, target.name, ss.client_id, current_client().name)
    _load_file.clear()
    return saved


def notes_upload_tab(src: str, f: dict) -> None:
    kind = "Debit Note" if src == "D" else "Credit Note"
    st.markdown(f"Upload the **{kind} Register** exported from Tally Prime (ledger-wise columns, with **GSTIN/UIN** and "
                "**Voucher No.**). Every note is checked against the GSTR-8A download: is the party's **GSTIN in 8A**, "
                "and did the supplier report a matching **credit / debit note** (8A sheet *CDNR*)?")
    st.caption("A debit note you issue to a supplier (purchase return, rate difference) appears in 8A as the supplier's "
               "**credit note**; a supplier's debit note booked as a Credit Note voucher appears as a **debit note**. "
               "Customer notes (SALE / OUTPUT ledgers) and notes without GST (TDS, discount) are not expected in 8A – "
               "they are shown as such, still with the GSTIN-in-8A check. The invoice reconciliation is not changed.")
    ups = st.file_uploader(f"{kind} Register file(s)", type=["xlsx", "xls", "xlsm", "csv"], accept_multiple_files=True,
                           key=f"{src}_upload")
    if ups and st.button(f"Save {kind.lower()} file(s) to client folder", type="primary", key=f"{src}_save"):
        ss[f"files_{src}"] = _save_uploads(ups, f[f"{kind.replace(' ', '_')}_Register"],
                                           f"{kind.upper().replace(' ', '_')}_REGISTER_UPLOADED")
        st.success(f"Saved {len(ups)} file(s).")
    side_panel(src)
    if side_ready(src) and ss.get("res") is not None:
        if st.button("▶ Check notes against 8A now", key=f"{src}_rerun", type="primary"):
            run_recon()
            ss["_flash"] = "Debit / Credit Notes checked against GSTR-8A – see the tab 'Debit / Credit Notes'."
            ss["_active_tab"] = "Debit / Credit Notes"
            ss["_nav_pending"] = "Dashboard"
            st.rerun()


def page_pr():
    st.title("📥 Tally Prime Registers")
    if not need_client():
        return
    show_flash()
    f = folders()
    n_j = len(D.side_records(ss.sides.get("J") or []))
    n_d = len(D.side_records(ss.sides.get("D") or []))
    n_c = len(D.side_records(ss.sides.get("C") or []))
    t_pr, t_jr, t_dn, t_cn = st.tabs(["📒 Purchase Register",
                                      f"📓 Journal Register (optional){f' – {n_j} entries' if n_j else ''}",
                                      f"📕 Debit Note Register (optional){f' – {n_d} notes' if n_d else ''}",
                                      f"📗 Credit Note Register (optional){f' – {n_c} notes' if n_c else ''}"])
    for tab, src in ((t_dn, "D"), (t_cn, "C")):
        with tab:
            notes_upload_tab(src, f)
    with t_pr:
        st.markdown("**STEP 5 · Upload** the Purchase Register exported from Tally Prime (ledger-wise columns, as "
                    "exported). Taxable value = the sum of every purchase / expense ledger column; tax ledgers are added "
                    "up by head; Round-off, TDS and Gross Total are never part of taxable value.")
        ups = st.file_uploader("Purchase Register file(s)", type=["xlsx", "xls", "xlsm", "csv"],
                               accept_multiple_files=True, key="pr_upload")
        if ups and st.button("Save uploaded file(s) to client folder", type="primary"):
            ss["files_T"] = _save_uploads(ups, f["Purchase_Register"], "PR_UPLOADED")
            st.success(f"Saved {len(ups)} file(s).")
        st.markdown("##### STEP 6 · Check worksheet, columns and records")
        side_panel("T")
    with t_jr:
        st.markdown("If some purchases / expenses of this client are booked as **Journal vouchers** in Tally (rent, "
                    "professional fees, transport / RCM bills, adjustments …), upload the **Journal Register** too. Its "
                    "entries are reconciled together with the Purchase Register.")
        st.caption("Export the Journal Register from Tally in the same ledger-wise (columnar) way as the Purchase Register, "
                   "with GSTIN/UIN and the voucher reference (supplier's bill no. and date). The party / creditor "
                   "columns are recognised and kept out of the taxable value; entries without GSTIN and GST "
                   "(depreciation, salary, provisions …) are left out automatically.")
        jups = st.file_uploader("Journal Register file(s)", type=["xlsx", "xls", "xlsm", "csv"],
                                accept_multiple_files=True, key="jr_upload")
        if jups and st.button("Save journal file(s) to client folder", type="primary"):
            ss["files_J"] = _save_uploads(jups, f["Journal_Register"], "JOURNAL_UPLOADED")
            ss.res = None
            st.success(f"Saved {len(jups)} file(s).")
        side_panel("J")
        if candidate_files("J") and ss.get("res") is not None:
            st.info("Journal entries changed? Re-run the reconciliation to include them.")
            if st.button("▶ Re-run reconciliation with journal entries", key="rerun_j"):
                run_recon()
                ss["_flash"] = "Reconciliation re-run including the Journal Register."
                ss["_nav_pending"] = "Dashboard"
                st.rerun()
    if side_ready("T") and side_ready("G") and ss.get("res") is None:
        if st.button("▶ START RECONCILIATION now", type="primary", width="stretch"):
            res = run_recon()
            cnt = res["summary"]["counts"]
            ss["_flash"] = (f"Reconciliation completed: {cnt[R.ST['EXACT']]} exact, {cnt[R.ST['FORMAT']]} format, "
                            f"{cnt[R.ST['TAXDIFF']]} tax difference, {cnt[R.ST['ONLY_T']]} only in Tally, "
                            f"{cnt[R.ST['ONLY_G']]} only in GSTR-8A.")
            ss["_nav_pending"] = "Dashboard"
            st.rerun()


def page_recon():
    st.title("⚖️ Reconciliation")
    if not need_client():
        return
    show_flash()
    resume_banner()
    c1, c2 = st.columns(2)
    for col, src in ((c1, "T"), (c2, "G")):
        with col:
            if side_ready(src):
                recs = D.side_records(ss.sides[src])
                st.success(f"✅ {D.SIDE_NAME[src]}: {len(recs):,} records "
                           f"({', '.join(f['name'] for f in ss.sides[src])})")
            else:
                st.error(f"❌ {D.SIDE_NAME[src]} not loaded — open "
                         f"{'GST Portal Download' if src == 'G' else 'Purchase Register Upload'}.")
                st.button(f"Go to {'GST Portal Download' if src == 'G' else 'Purchase Register Upload'}",
                          on_click=go, args=("GST Portal Download" if src == "G" else "Purchase Register Upload",),
                          key=f"go_{src}")
    for src, icon in (("D", "📕"), ("C", "📗")):
        if ss.sides.get(src):
            st.info(f"{icon} {D.SIDE_NAME[src]}: {len(D.side_records(ss.sides[src])):,} notes – checked against 8A "
                    f"(tab *Debit / Credit Notes*).")
    if ss.sides.get("J"):
        st.info(f"📓 Journal Register included: {len(D.side_records(ss.sides['J'])):,} purchase / expense entries "
                f"({', '.join(f['name'] for f in ss.sides['J'])}).")
    with st.expander("⚙️ Matching rules (optional)"):
        ss.matching_run = matching_rules_form(matching_ui(), "run_")
        st.caption("Changing tolerances or rules keeps your manual work; click START RECONCILIATION to apply them.")
    ready = side_ready("T") and side_ready("G")
    if st.button("▶️  START RECONCILIATION", type="primary", disabled=not ready, width="stretch"):
        with st.spinner("Matching… (exact → normalised → numeric → fuzzy → number+date → amounts+date)"):
            try:
                t0 = time.time()
                res = run_recon()
                cnt = res["summary"]["counts"]
                db.record_run(ss.client_id, ss.fy, cnt, None)
                db.audit("RECONCILIATION_RUN", f"Tally={cnt['tally']} 8A={cnt['gstr']} exact={cnt[R.ST['EXACT']]} "
                         f"in {time.time() - t0:.1f}s", ss.client_id, current_client().name)
                w = get_work()
                st.success(f"Reconciliation completed in {time.time() - t0:.1f} s."
                           + (f" Saved manual work applied ({len(w['links'])} link(s), {len(w['forbidden'])} blocked "
                              "pair(s))." if w["links"] or w["forbidden"] else ""))
                if res["skippedLinks"]:
                    st.warning(f"{len(res['skippedLinks'])} manual link(s) could not be applied (record missing or used "
                               "twice) – see Manual Matching → Audit trail.")
            except Exception as exc:
                log.exception("Reconciliation failed")
                st.error(f"Reconciliation failed: {exc}")
    if ss.get("res") is not None:
        render_summary(ss.res)
        render_tabs(ss.res)


# ---------------------------------------------------------------------------
# manual matching
# ---------------------------------------------------------------------------
def _do_link(base_id: str, other_ids: list[str], remark: str, next_id: str | None) -> None:
    res, work = ss.res, get_work()
    base = res["byId"][base_id]
    others = [res["byId"][i] for i in other_ids]
    M.link(work, base, others, remark, res["recRow"],
           "SPLIT / CONSOLIDATED LINK" if len(others) > 1 else "MANUAL LINK")
    ss["mm_sel"] = next_id
    ss["mm_nonce"] = ss.get("mm_nonce", 0) + 1          # resets list selection & ticks
    after_manual(f"Linked {base['inv'] or '(blank)'} ↔ {', '.join(o['inv'] or '(blank)' for o in others)}"
                 + (" – moved to next invoice" if next_id else ""))


@st.dialog("Please confirm this link")
def _confirm_link_dialog(base_id, other_ids, remark, next_id, warnings):
    for w in warnings:
        st.warning(w)
    a, b = st.columns(2)
    if a.button("🔗 Link anyway", type="primary", width="stretch"):
        _do_link(base_id, other_ids, remark, next_id)
        st.rerun()
    if b.button("Cancel", width="stretch"):
        st.rerun()


def _link_request(res, base, others, remark, next_id, approved_split=True):
    warnings = []
    diff_g = sorted({o["gstin"] or "(blank)" for o in others if o["gstin"] != base["gstin"]})
    if diff_g:
        warnings.append(f"The selected invoice(s) belong to a DIFFERENT GSTIN ({', '.join(diff_g)}). Automatic "
                        "matching never does this. The line will be shown as Partially Matched.")
    busy = [o for o in others if res["recRow"][o["id"]]["kind"] == "MATCH"]
    if busy:
        warnings.append(", ".join(f'"{o["inv"]}"' for o in busy) + " is already matched to another invoice. That "
                        "match will be replaced by this one.")
    if res["recRow"][base["id"]]["kind"] == "MATCH":
        warnings.append(f'The selected invoice "{base["inv"]}" is already matched. That match will be replaced.')
    if len(others) > 1 and not approved_split:
        st.error("Linking one invoice with several invoices is a split / consolidated reconciliation – tick the "
                 "approval box first.")
        return
    if warnings:
        _confirm_link_dialog(base["id"], [o["id"] for o in others], remark, next_id, warnings)
    else:
        _do_link(base["id"], [o["id"] for o in others], remark, next_id)
        st.rerun()


def page_manual():
    st.title("🔗 Manual Matching")
    if not need_client():
        return
    res = ss.get("res")
    if res is None:
        st.info("Run a reconciliation first. Manual work is saved per client and financial year and re-applied every "
                "time you reconcile.")
        st.button("⚖️ Go to Reconciliation", on_click=go, args=("Reconciliation",))
        return
    for k, v in (ss.pop("_mm_pending", None) or {}).items():
        ss[k] = v
    show_flash()
    work = get_work()
    mode = st.radio("Mode", ["🔗 Link invoices", "📜 Audit trail"], horizontal=True, key="mm_mode",
                    label_visibility="collapsed")
    if mode.startswith("📜"):
        manual_audit(res, work)
        return
    S = res["settings"]
    nonce = ss.get("mm_nonce", 0)
    left, right = st.columns([1, 1.45], gap="large")

    # ---------------- left: the invoice to resolve ----------------
    with left:
        st.markdown("##### 1 · Select an invoice")
        base_side = st.radio("Side", ["Tally", "GSTR-8A"], horizontal=True, key="mm_base", label_visibility="collapsed")
        incl = st.checkbox("include matched", key="mm_incl")
        q = st.text_input(f"🔎 Search {base_side} invoice no., amount, GSTIN, supplier", key="mm_q")
        src = "T" if base_side == "Tally" else "G"
        pool = res["T"] if src == "T" else res["G"]
        lst = [r for r in pool if (incl or res["recRow"][r["id"]]["status"] not in C.MATCHED_STATUSES
                                   or r["id"] == ss.get("mm_sel")) and M.smart_find(r, q, S)][:400]
        if not lst:
            st.info(f"No {base_side} invoice found for “{q}”." if q else
                    f"No unresolved {base_side} invoices. Tick “include matched” to override an automatic match.")
            return
        ids = [r["id"] for r in lst]
        if ss.get("mm_sel") not in ids:
            ss["mm_sel"] = ids[0]
        table = pd.DataFrame([{"": "▶" if r["id"] == ss["mm_sel"] else "", "Invoice No": r["inv"] or "(blank)",
                               "Taxable ₹": fmt_amt(r["taxable"]), "Date": C.fmt_date(r["date"]),
                               "Supplier": r["name"] or r["gstin"], "GSTIN": r["gstin"],
                               "Status": res["recRow"][r["id"]]["status"]} for r in lst])
        st.caption("👇 Click an invoice to select it")
        sel = st.dataframe(table, hide_index=True, width="stretch", height=420, on_select="rerun",
                           selection_mode="single-row", key=f"mm_left_{src}_{incl}_{q}_{nonce}",
                           column_config={"": st.column_config.TextColumn(width=28)})
        if sel and sel.selection.rows:
            clicked = ids[sel.selection.rows[0]]
            tag = (f"mm_left_{src}_{incl}_{q}_{nonce}", clicked)
            if tag != ss.get("mm_clicked"):
                ss["mm_clicked"] = tag
                if clicked != ss["mm_sel"]:
                    ss["mm_sel"] = clicked
                    st.rerun()
        idx = ids.index(ss["mm_sel"])
        p, n = st.columns(2)
        if p.button("‹ Prev", width="stretch", disabled=idx == 0):
            ss["mm_sel"], ss["mm_nonce"] = ids[idx - 1], nonce + 1
            st.rerun()
        if n.button("Next ›", width="stretch", disabled=idx >= len(ids) - 1):
            ss["mm_sel"], ss["mm_nonce"] = ids[idx + 1], nonce + 1
            st.rerun()
    base = res["byId"][ss["mm_sel"]]
    next_id = next((i for i in ids[idx + 1:]), None) or next((i for i in reversed(ids[:idx])), None)
    other_name = "GSTR-8A" if src == "T" else "Tally"
    others = res["G"] if src == "T" else res["T"]

    # ---------------- right: find & link ----------------
    with right:
        st.markdown(f"##### 2 · Find & link the matching {other_name} invoice")
        cur = res["recRow"][base["id"]]
        st.info(f"**▶ SELECTED {base_side.upper()} INVOICE · {idx + 1} of {len(ids)}**  \n"
                f"**{base['inv'] or '(blank)'}** · {base['name']} · `{base['gstin'] or 'no GSTIN'}` · "
                f"{C.fmt_date(base['date']) or 'no date'}  \n"
                f"Taxable ₹{fmt_amt(base['taxable'])} · IGST ₹{fmt_amt(base['igst'])} · CGST ₹{fmt_amt(base['cgst'])} · "
                f"SGST ₹{fmt_amt(base['sgst'])} · **{cur['status']}**")
        fkey = f"mm_find_{base['id']}"
        fa, fb = st.columns([4, 1.2])
        if fb.button(f"Use {base_side} ref", width="stretch", key=f"useref_{base['id']}"):
            ss["_mm_pending"] = {fkey: base["inv"]}
            st.rerun()
        fq = fa.text_input(f"🔎 Find in {other_name}: type / paste invoice no. (e.g. {base['inv'] or 'INV-001'}), "
                           "amount, GSTIN or name", key=fkey)
        why = {}
        note = ""
        if fq.strip():
            for o in others:
                w = M.smart_find(o, fq, S)
                if w:
                    why[o["id"]] = w
            pool2 = [o for o in others if o["id"] in why]
            note = (f"**{len(pool2)}** {other_name} invoice(s) found for “{fq}” in all suppliers – best match first."
                    if pool2 else f"Nothing found in {other_name} for “{fq}”. Try part of the number, or the amount.")
        else:
            o1, o2 = st.columns(2)
            all_g = o1.checkbox("show other GSTINs", key="mm_og")
            cand_m = o2.checkbox("include already matched", key="mm_cm")
            unresolved = lambda o: res["recRow"][o["id"]]["status"] not in C.MATCHED_STATUSES
            pool2 = [o for o in others if (all_g or o["gstin"] == base["gstin"]) and (cand_m or unresolved(o))]
            note = "Showing ranked suggestions for the " + ("same GSTIN." if not all_g else "all suppliers.")
            if not pool2:
                # nothing open for this supplier: look for the same invoice number anywhere, then closest invoices
                for o in others:
                    w = M.smart_find(o, base["inv"], S) if base["inv"] else ""
                    if w and w not in ("all", "party"):
                        why[o["id"]] = w
                pool2 = [o for o in others if o["id"] in why]
                if pool2:
                    note = (f"⚠️ No {'unmatched ' if not cand_m else ''}{other_name} invoice for this GSTIN. Showing "
                            f"{other_name} invoices with the **same invoice number** (any supplier, matched or not).")
                else:
                    pool2 = list(others)
                    note = (f"⚠️ No {'unmatched ' if not cand_m else ''}{other_name} invoice for this GSTIN and no "
                            f"invoice with the same number. Showing the **closest {other_name} invoices** – this "
                            "supplier's already-matched invoices first, then other suppliers. Link only if you are "
                            "sure it is the same bill (or use the Find box).")
        ranked = C.rank_candidates(base, pool2, S)[:30]
        st.markdown(note)
        if not ranked:
            return
        sgn = 1 if src == "T" else -1
        tol = S["tol"]
        st.caption("Click **Link** for a one-to-one match, or tick several rows and use **Link selected** for a split "
                   "/ consolidated match.")
        hdr = st.columns([0.9, 0.45, 5])
        hdr[2].markdown("**Invoice no.** · date · taxable · IGST / CGST / SGST · Δ taxable · Δ tax · similarity · "
                        "GSTIN · current status")
        ticked = []
        for cnd in ranked:
            o = cnd["rec"]
            row = res["recRow"][o["id"]]
            d_t = sgn * (base["taxable"] - o["taxable"])
            d_x = sgn * (base["igst"] + base["cgst"] + base["sgst"] - o["igst"] - o["cgst"] - o["sgst"])
            c0, c1, c2 = st.columns([0.9, 0.45, 5], vertical_alignment="center")
            if c0.button("Link", key=f"lnk_{base['id']}_{o['id']}_{nonce}", type="primary"):
                _link_request(res, base, [o], ss.get(f"mm_rem_{base['id']}", ""), next_id)
            if c1.checkbox("tick", key=f"chk_{base['id']}_{o['id']}_{nonce}", label_visibility="collapsed"):
                ticked.append(o)
            tag = M.FIND_TAG.get(why.get(o["id"], ""), "")
            with_txt = ""
            if row["kind"] == "MATCH":
                partner = row["t"] if o["src"] == "G" else row["g"]
                with_txt = " with " + ", ".join(x["inv"] for x in partner)
            c2.markdown(
                f"**{o['inv'] or '(blank)'}**" + (f" `{tag}`" if tag else "") +
                f" · {C.fmt_date(o['date'])}" + (f" ({cnd['dateGap']}d)" if cnd["dateGap"] else "") +
                f" · ₹{fmt_amt(o['taxable'])} · {fmt_amt(o['igst'])} / {fmt_amt(o['cgst'])} / {fmt_amt(o['sgst'])}"
                f" · Δ {(':red[' + fmt_amt(d_t) + ']') if abs(d_t) > tol['taxable'] else fmt_amt(d_t)}"
                f" · Δtax {(':red[' + fmt_amt(d_x) + ']') if abs(d_x) > tol['igst'] + tol['cgst'] + tol['sgst'] else fmt_amt(d_x)}"
                f" · {cnd['sim']}%" + (" `numeric =`" if cnd["numHit"] else "") +
                f" · `{o['gstin'] or 'no GSTIN'}`" + ("" if cnd["sameG"] else " :red[**different**]") +
                f" · _{row['status']}{with_txt}_")
        st.divider()
        sel_tax = sum(o["taxable"] for o in ticked)
        st.markdown(f"**{len(ticked)}** ticked · taxable ₹{fmt_amt(sel_tax)} · Δ vs selected invoice "
                    f"₹{fmt_amt(base['taxable'] - sel_tax if src == 'T' else sel_tax - base['taxable'])}")
        approve = True
        if len(ticked) > 1:
            approve = st.checkbox(f"I approve a **split / consolidated** reconciliation of one {base_side} invoice "
                                  f"against {len(ticked)} {other_name} invoices.", key=f"mm_appr_{base['id']}_{nonce}")
        ra, rb = st.columns([3, 1])
        ra.text_input("Remarks for the audit trail (optional)", key=f"mm_rem_{base['id']}",
                      label_visibility="collapsed", placeholder="Remarks for the audit trail (optional)")
        if rb.button("Link selected", type="primary", disabled=not ticked, width="stretch"):
            _link_request(res, base, ticked, ss.get(f"mm_rem_{base['id']}", ""), next_id, approve)


def manual_audit(res, work):
    by = res["byId"]
    st.markdown(f"##### Active manual links ({len(work['links'])})")
    for lk in list(work["links"]):
        a, b = st.columns([5, 1])
        a.write(f"Tally **{', '.join(by.get(i, {}).get('inv', i) for i in lk['t'])}** ↔ GSTR-8A "
                f"**{', '.join(by.get(i, {}).get('inv', i) for i in lk['g'])}** · {lk.get('ts', '')} · "
                f"{lk.get('remark', '')}")
        if b.button("Remove", key=f"rm_{lk['id']}"):
            M.remove_link(work, lk["id"], by)
            after_manual("Manual link removed")
            st.rerun()
    st.markdown(f"##### Blocked automatic matches ({len(work['forbidden'])})")
    for k in list(work["forbidden"]):
        t, g = k.split("|")
        a, b = st.columns([5, 1])
        a.write(f"Tally **{by.get(t, {}).get('inv', t)}** (row {by.get(t, {}).get('row', '?')}) ✕ GSTR-8A "
                f"**{by.get(g, {}).get('inv', g)}** (row {by.get(g, {}).get('row', '?')})")
        if b.button("Allow again", key=f"allow_{k}"):
            M.allow_again(work, k, by)
            after_manual("Automatic matching allowed again")
            st.rerun()
    st.markdown(f"##### Manual adjustments log ({len(work['audit'])})")
    if work["audit"]:
        st.dataframe(pd.DataFrame(work["audit"][::-1]).rename(columns={
            "ts": "Timestamp", "action": "Action", "gstin": "GSTIN", "tInv": "Tally Invoice(s)", "tRows": "Tally Row(s)",
            "gInv": "GSTR-8A Invoice(s)", "gRows": "GSTR-8A Row(s)", "detail": "Details", "remark": "Remarks"}),
            hide_index=True, width="stretch")
    else:
        st.caption("No manual actions yet. Every link, unmatch, confirmation, review mark and remark is recorded here "
                   "and exported to the 'Manual Adjustments' sheet.")
    if res["skippedLinks"]:
        st.warning(f"{len(res['skippedLinks'])} saved link(s) could not be applied (record missing or used twice).")


# ---------------------------------------------------------------------------
# reports
# ---------------------------------------------------------------------------
def _taxable_desc(files, src):
    parts = []
    for f in files:
        cols = C.cols_of(f["map"].get("taxable", -1))
        parts.append((f"{f['sheet']} / " if src == "G" else "") + " + ".join(f["labels"][c] for c in cols))
    return " | ".join(parts)


def page_reports():
    st.title("📑 Excel Reports")
    if not need_client():
        return
    c, f = current_client(), folders()
    res = ss.get("res")
    if res is None:
        st.info("Run a reconciliation first.")
    else:
        default = f"GST_Reconciliation_{safe_name(c.name)}_{ss.fy.replace('-', '_')}.xlsx"
        name = st.text_input("Report file name", default)
        if not name.lower().endswith(".xlsx"):
            name += ".xlsx"
        target = f["Reconciliation_Reports"] / Path(name).name
        overwrite = False
        if target.exists():
            choice = st.radio(f"'{target.name}' already exists.", ["Save as a new version", "Overwrite existing report"])
            if choice.startswith("Overwrite"):
                overwrite = st.checkbox("Yes, overwrite the existing report")
                if not overwrite:
                    st.warning("Tick the confirmation to overwrite.")
            else:
                from gstrecon.paths import unique_path
                target = unique_path(target)
                st.caption(f"Will be saved as {target.name}")
        if st.button("📊 Generate Excel report", type="primary"):
            if target.exists() and not overwrite:
                st.error("Not saved: confirm overwrite or choose a new version.")
            else:
                sides = ss.sides
                meta = {"client_name": c.name, "gstin": c.gstin, "fy": ss.fy,
                        "taxable_cols_T": _taxable_desc(sides.get("T") or [], "T"),
                        "taxable_cols_G": _taxable_desc(sides.get("G") or [], "G"),
                        "excluded_T": sum(len(x["excluded"]) for x in (sides.get("T") or []) + (sides.get("J") or [])),
                        "excluded_G": sum(len(x["excluded"]) for x in sides.get("G") or []),
                        "excluded_rows_T": [e for x in (sides.get("T") or []) + (sides.get("J") or [])
                                            for e in x["excluded"]],
                        "excluded_rows_G": [e for x in sides.get("G") or [] for e in x["excluded"]]}
                files = {s: ", ".join(f"{x['name']} [{x['sheet']}]" for x in sides.get(s) or []) for s in "TG"}
                if sides.get("J"):
                    files["T"] += " + Journal: " + ", ".join(f"{x['name']} [{x['sheet']}]" for x in sides["J"])
                for src, lab in (("D", "Debit Notes"), ("C", "Credit Notes")):
                    if sides.get(src):
                        files["T"] += f" + {lab}: " + ", ".join(x["name"] for x in sides[src])
                with st.spinner("Building workbook…"):
                    try:
                        path = REP.save_report(res, meta, get_work(), target, overwrite=overwrite, files=files)
                        ss.report_path = str(path)
                        db.record_run(ss.client_id, ss.fy, res["summary"]["counts"], str(path))
                        db.audit("REPORT_GENERATED", path.name, c.id, c.name)
                        get_work()["audit"].append({"ts": M.now(), "action": "REPORT EXPORTED", "gstin": "", "tInv": "",
                                                    "tRows": "", "gInv": "", "gRows": "",
                                                    "detail": f"{path.name} ({len(res['rows'])} lines)", "remark": ""})
                        save_work()
                        st.success(f"Saved: {path}")
                    except Exception as exc:
                        log.exception("Report failed")
                        st.error(f"Report could not be generated: {exc}")
        if ss.report_path and Path(ss.report_path).exists():
            p = Path(ss.report_path)
            st.download_button("⬇️ STEP 9 · Download Excel report", p.read_bytes(), p.name,
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    st.divider()
    st.subheader("Saved reports for this client / FY")
    reports = sorted(f["Reconciliation_Reports"].glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not reports:
        st.caption("None yet.")
    for p in reports:
        a, b = st.columns([4, 1])
        a.write(f"📄 {p.name} · {datetime.fromtimestamp(p.stat().st_mtime):%d-%m-%Y %H:%M} · "
                f"{p.stat().st_size / 1024:,.0f} KB")
        b.download_button("Download", p.read_bytes(), p.name, key=f"dl_{p.name}")


def page_clients():
    st.title("👥 Client Management")
    flash = st.session_state.pop("_flash", None)
    if flash:
        st.success(flash)
    tabs = st.tabs(["Clients", "Add client", "Edit / delete", "Bulk import", "Clear client data"])
    all_clients = clients.list()
    with tabs[0]:
        if not all_clients:
            st.info("No clients yet.")
        else:
            df = pd.DataFrame([{"Client Name": c.name, "GSTIN": c.gstin, "Portal User ID": c.portal_user_id,
                                "Portal Password": "🔒 stored (encrypted)" if c.has_password else "— not stored —",
                                "Notes": c.notes} for c in all_clients])
            st.dataframe(df, width="stretch", hide_index=True)
            pick = st.selectbox("Select for reconciliation", [c.id for c in all_clients],
                                format_func=lambda i: next(c.label for c in all_clients if c.id == i))
            if st.button("Use this client"):
                reset_work()
                ss.client_id = pick
                st.rerun()
    with tabs[1]:
        with st.form("add_client", clear_on_submit=True):
            name = st.text_input("Client name *")
            gstin = st.text_input("GSTIN *", max_chars=15)
            uid = st.text_input("GST Portal User ID")
            pw = st.text_input("GST Portal password (optional — stored encrypted)", type="password")
            notes = st.text_input("Notes")
            if st.form_submit_button("Add client", type="primary"):
                try:
                    new_id = clients.add(name, gstin, uid, pw or None, ss.vault, notes)
                    if ss.client_id is None:
                        ss.client_id = new_id          # auto-select the first client
                    st.toast(f"Client '{name}' added.")
                    st.session_state["_flash"] = f"Client '{name}' added."
                    st.rerun()
                except (ClientError, VaultError) as exc:
                    st.error(str(exc))
    with tabs[2]:
        if all_clients:
            cid = st.selectbox("Client", [c.id for c in all_clients], key="edit_pick",
                               format_func=lambda i: next(c.label for c in all_clients if c.id == i))
            c = clients.get(cid)
            with st.form(f"edit_{cid}"):
                name = st.text_input("Client name", c.name)
                gstin = st.text_input("GSTIN", c.gstin, max_chars=15)
                uid = st.text_input("GST Portal User ID", c.portal_user_id)
                notes = st.text_input("Notes", c.notes)
                pw = st.text_input("New portal password (leave blank to keep current)", type="password")
                clear = st.checkbox("Remove stored portal password")
                if st.form_submit_button("Save changes", type="primary"):
                    try:
                        clients.update(cid, name, gstin, uid, notes, pw or None, ss.vault, clear)
                        st.success("Saved.")
                    except (ClientError, VaultError) as exc:
                        st.error(str(exc))
            st.markdown("---")
            st.markdown("**Delete client**")
            also_files = st.checkbox("Also delete this client's local folders and reports", key="del_files")
            confirm = st.text_input(f"Type the GSTIN **{c.gstin}** to confirm deletion", key="del_confirm")
            if st.button("Delete client", type="secondary"):
                if confirm.strip().upper() != c.gstin:
                    st.error("GSTIN confirmation does not match.")
                else:
                    clients.delete(cid, also_files)
                    if ss.client_id == cid:
                        ss.client_id = None
                        reset_work()
                    st.success("Client deleted.")
                    st.rerun()
    with tabs[3]:
        st.markdown("Import a client master (Excel/CSV) with columns such as **Client Name**, **GSTIN**, "
                    "**User ID** and optionally **Password**.")
        st.download_button("Download blank template", clients.template_bytes(), "client_master_template.xlsx")
        up = st.file_uploader("Client master spreadsheet", type=["xlsx", "xls", "csv"], key="bulk")
        if up:
            try:
                rows = clients.parse_import(up.getvalue(), up.name)
            except Exception as exc:
                st.error(f"Could not read spreadsheet: {exc}")
                rows = None
            if rows is not None:
                has_pw = (rows["Password"].astype(str).str.strip() != "").any()
                preview = rows.copy()
                preview["Password"] = preview["Password"].map(lambda p: "••••••" if str(p).strip() else "")
                st.dataframe(preview, width="stretch", hide_index=True)
                migrate = False
                if has_pw:
                    st.warning("This spreadsheet contains plain-text passwords. They are read in memory "
                               "only, never written to disk unencrypted, and can be migrated into the "
                               "encrypted vault after you verify them.")
                    migrate = st.checkbox("I have verified these credentials and authorise storing them "
                                          "encrypted in the local vault")
                ready = int((rows["Status"] == "Ready").sum())
                if st.button(f"Import {ready} client(s)", type="primary", disabled=ready == 0):
                    out = clients.import_rows(rows, ss.vault, migrate)
                    st.session_state["_flash"] = f"Imported {out['added']} client(s); skipped {out['skipped']}."
                    st.success(st.session_state["_flash"])
                    for e in out["errors"]:
                        st.error(e)
                    if has_pw:
                        st.info("Recommended: delete or password-protect the original spreadsheet, as "
                                "it still holds plain-text passwords.")
    with tabs[4]:
        st.markdown("Deletes all downloaded files, extracted files, uploaded registers and reports for "
                    "the selected client (the client record is kept).")
        if all_clients:
            cid = st.selectbox("Client", [c.id for c in all_clients], key="clear_pick",
                               format_func=lambda i: next(c.label for c in all_clients if c.id == i))
            c = clients.get(cid)
            confirm = st.text_input(f"Type **DELETE {c.gstin}** to confirm", key="clear_confirm")
            if st.button("Clear client data", type="secondary"):
                if confirm.strip().upper() != f"DELETE {c.gstin}":
                    st.error("Confirmation text does not match.")
                else:
                    removed = remove_client_data(c.name, c.gstin)
                    db.audit("CLIENT_DATA_CLEARED", f"folders removed: {removed}", cid, c.name)
                    if ss.client_id == cid:
                        reset_work()
                    st.success("Client data cleared." if removed else "No local data existed.")


def load_8a_into_tool(res) -> str:
    """Load a verified Table 8A / GSTR-8A download (ZIP already extracted) straight into STEP 6."""
    if res.extracted:
        files = [p for p, n in D.find_8a_files(res.extracted) if n > 0][:1] or [res.data_file]
    else:
        files = [res.data_file]
    f = D.apply_mapping(D.new_file(files[0].read_bytes(), files[0].name, "G"))
    if not f["records"]:
        raise ValueError("The downloaded file has no invoice records in its B2B sheet.")
    ss["files_G"] = files
    ss.res = None
    _load_file.clear()
    c = current_client()
    db.audit("DATASET_8A_LOADED", f"auto-loaded {files[0].name} sheet={f['sheet']} records={len(f['records'])}",
             c.id, c.name)
    return (f"Table 8A loaded into the tool: {len(f['records']):,} invoices from sheet {f['sheet']} of {files[0].name}.")



def downloads_candidates(days: int = 10) -> list[Path]:
    """Recent ZIP/Excel files in the user's Downloads folder (for manual portal downloads)."""
    found = []
    for d in {Path.home() / "Downloads", Path.home() / "OneDrive" / "Downloads"}:
        if not d.is_dir():
            continue
        cutoff = time.time() - days * 86400
        for p in d.iterdir():
            try:
                if p.is_file() and p.suffix.lower() in (".zip", ".xlsx", ".xls") and p.stat().st_mtime >= cutoff:
                    found.append(p)
            except OSError:
                continue
    # most likely Table 8A files first, then newest
    return sorted(found, key=lambda p: ("8a" not in p.name.lower() and "gstr9" not in p.name.lower(),
                                        -p.stat().st_mtime))[:25]


def finish_download(res, box=None) -> None:
    c = current_client()
    if res is None:
        ss.flow = {"stage": "no_download"}
        return
    db.audit("TABLE8A_DOWNLOADED" if res.ok else "TABLE8A_DOWNLOAD_UNVERIFIED",
             f"{res.path.name}: {res.message}", c.id, c.name)
    if not res.ok:
        ss.flow = {"stage": "error", "message": f"A file was downloaded but could not be verified: {res.message}"}
        return
    try:
        msg = load_8a_into_tool(res)
        ss.flow = {"stage": "done", "message": f"{res.message}. {msg}"}
    except Exception as exc:
        ss.flow = {"stage": "error", "message": f"Downloaded and verified, but loading failed: {exc}"}
        return
    portal = ss.get("portal")
    if portal is not None and portal.alive and settings()["portal"].get("close_after_download", True):
        try:
            portal.close()            # back to the tool: the portal window is no longer needed
            WF.restore_tool()
            db.audit("PORTAL_CLOSED", "closed automatically after Table 8A download", c.id, c.name)
        except Exception as exc:
            log.warning("Could not close portal browser: %s", exc)
    try:
        ss.flow["message"] += " " + auto_continue_after_8a()
    except Exception as exc:
        log.exception("Automatic reconciliation after download failed")
        ss.flow["message"] += f" (Automatic reconciliation could not run: {exc} – use the Reconciliation page.)"


def safe_diagnose(portal) -> dict:
    try:
        return portal.diagnose(folders()["Logs"])
    except Exception as exc:
        log.warning("diagnose failed: %s", exc)
        return {}


def show_diag(diag: dict | None) -> None:
    if not diag:
        return
    if diag.get("notes"):
        st.info("**What the portal is showing:**\n\n" + "\n".join(f"- {n}" for n in diag["notes"]))
    shot = diag.get("screenshot")
    if shot and Path(shot).exists():
        with st.expander("📸 Screenshot of the portal page (saved in the client's Logs folder)"):
            st.image(str(shot))
            st.caption(f"{Path(shot).name} · {diag.get('url', '')}")


def retry_download_loop(minutes: int = 30, every_s: int = 120) -> None:
    """Re-click 'DOWNLOAD TABLE 8A DOCUMENT DETAILS' until the portal hands over the file."""
    portal = ss.get("portal")
    idx = portal.download_step_index()
    box = st.status("Waiting for the portal to prepare the Table 8A file…", expanded=True)
    with box:
        info = st.empty()
        end = time.time() + minutes * 60
        attempt = 0
        while time.time() < end and portal.alive:
            attempt += 1
            info.write(f"Attempt {attempt}: clicking DOWNLOAD TABLE 8A DOCUMENT DETAILS… "
                       f"({int((end - time.time()) // 60)} min left)")
            try:
                res = portal.run_flow(ss.fy, idx, download_wait_s=40)
            except Exception as exc:
                res = None
                info.write(f"Attempt {attempt}: {exc}")
            if res is not None:
                finish_download(res)
                box.update(label="Table 8A downloaded and loaded" if ss.flow.get("stage") == "done"
                           else "Download problem", state="complete", expanded=False)
                return
            for left in range(every_s, 0, -5):
                if not portal.alive:
                    break
                info.write(f"No file yet (attempt {attempt}). Next try in {left} s… "
                           "(you can keep working in the browser window)")
                time.sleep(5)
        ss.flow = {"stage": "no_download", "diag": safe_diagnose(portal)}
        box.update(label="The portal did not provide the file in time", state="error", expanded=False)


def run_auto_download(start_index: int | None, pw_choice: str, runtime_pw: str | None) -> None:
    """One-click flow. On Windows the tool is minimised while the portal window is in use and is always
    brought back (maximised, in front) when the flow ends – downloaded, paused or stopped."""
    switch = WF.IS_WINDOWS and bool(settings()["portal"].get("switch_windows", True))
    try:
        _run_auto_download(start_index, pw_choice, runtime_pw, switch)
    finally:
        if switch:
            WF.restore_tool()


def _run_auto_download(start_index: int | None, pw_choice: str, runtime_pw: str | None, switch: bool) -> None:
    """One-click flow. start_index=None -> full run including login."""
    from gstrecon.portal.automation import ManualActionRequired, PortalSession
    c, f = current_client(), folders()
    portal_settings = settings()["portal"]
    box = st.status("Automatic Table 8A download", expanded=True)
    with box:
        portal = ss.get("portal")
        if not (portal and portal.alive):
            st.write("🖥️ Starting the browser…")
            portal = PortalSession(f["Table_8A"], f["Extracted_Files"], portal_settings)
            portal.start()
            ss.portal = portal
            db.audit("PORTAL_OPENED", "", c.id, c.name)
        if switch:
            st.write("🪟 Switching to the GST Portal window – the tool comes back by itself after the download.")
            WF.minimize_tool(exclude_hwnd=getattr(portal, "hwnd", None))
            portal.to_front()
        if start_index is None:
            if not portal.status.logged_in:
                st.write("🌐 Opening the official GST Portal (www.gst.gov.in)…")
                portal.open_portal()
                try:
                    portal.open_login()
                    st.write("🔑 Login page opened.")
                except ManualActionRequired:
                    st.write("⚠️ Login link not found — please click **Login** in the browser window.")
                pw = None
                try:
                    if pw_choice.startswith("Use") and c.has_password:
                        pw = clients.get_password(c.id, ss.vault)
                    elif pw_choice.startswith("Enter"):
                        pw = runtime_pw or None
                    if c.portal_user_id:
                        filled = portal.fill_credentials(c.portal_user_id, pw)
                        st.write(f"✍️ Filled {filled}.")
                    else:
                        st.write("⚠️ No portal User ID saved for this client — type it in the browser.")
                except ManualActionRequired as exc:
                    st.write(f"⚠️ {exc}")
                finally:
                    pw = None
                try:
                    portal.focus_captcha()
                except Exception:
                    pass
                prompt = st.empty()
                minutes = int(portal_settings.get("login_wait_minutes", 10))
                deadline = time.time() + minutes * 60
                logged = False
                while time.time() < deadline and portal.alive:
                    left = int(deadline - time.time())
                    prompt.warning(
                        "### 🔐 Your action needed in the browser window\n"
                        "1. Type the **CAPTCHA** shown on the login page\n"
                        "2. Click **LOGIN**\n"
                        "3. Enter the **OTP** if the portal asks for one\n\n"
                        f"The tool continues automatically as soon as you are logged in "
                        f"(waiting {left // 60}:{left % 60:02d} more).")
                    try:
                        if portal.check_login():
                            logged = True
                            break
                    except Exception:
                        pass
                    time.sleep(2)
                prompt.empty()
                if not logged:
                    box.update(label="Login not completed", state="error", expanded=True)
                    ss.flow = {"stage": "login_timeout"}
                    return
                db.audit("PORTAL_LOGIN_DETECTED", "", c.id, c.name)
            st.write("✅ Logged in.")
            start_index = 0
        steps = portal.flow_steps()
        st.write(f"🧭 Navigating: Annual Return → FY {ss.fy} → GSTR-9 Prepare Online → Nil return: NO → "
                 "Download Table 8A document details…")
        try:
            res = portal.run_flow(ss.fy, start_index)
        except ManualActionRequired as exc:
            ss.flow = {"stage": "paused", "index": exc.index, "description": exc.description,
                       "message": str(exc), "total": len(steps), "diag": safe_diagnose(portal)}
            box.update(label=f"Paused at step {exc.index + 1}: {exc.description}", state="error", expanded=False)
            return
        except Exception as exc:
            ss.flow = {"stage": "error", "message": f"Automation stopped: {exc}"}
            box.update(label="Automation stopped", state="error", expanded=False)
            return
        if res is not None:
            st.write("📦 Download received — verifying and unzipping…")
        finish_download(res)
        if res is None:
            ss.flow["diag"] = safe_diagnose(portal)
        ok = ss.flow.get("stage") == "done"
        box.update(label="Table 8A downloaded and loaded" if ok else "Download not completed",
                   state="complete" if ok else "error", expanded=False)
    if ss.flow.get("stage") == "done":
        st.rerun()          # show the result (Dashboard after the automatic reconciliation)


def page_portal():
    st.title("🌐 GST Portal — Table 8A Download")
    if not need_client():
        return
    c, f = current_client(), folders()
    st.caption(f"{c.label} · FY {ss.fy} · files are saved to {f['Table_8A']}")
    from gstrecon.portal.automation import import_manual_file, playwright_available
    ok, err = playwright_available()
    ss.setdefault("flow", {})
    tab_auto, tab_dl, tab_manual, tab_files = st.tabs(
        ["🤖 Automatic download", "📂 From my Downloads folder", "⬆️ Upload file", "🗂️ Saved files"])

    with tab_auto:
        st.markdown(
            "**One click does it all:** opens the official GST Portal → fills your login → "
            "**asks you to type the CAPTCHA** (and OTP) → Annual Return → FY "
            f"**{ss.fy}** → GSTR-9 **PREPARE ONLINE** → Nil return **NO** → **NEXT** → "
            "**DOWNLOAD TABLE 8A DOCUMENT DETAILS** → unzips → loads the Excel into this tool.")
        st.caption("The tool never files or submits GSTR-9 and never answers 'Yes' to the Nil return question.")
        if not ok:
            st.error(f"Browser automation is unavailable on this computer ({err}). Use the other tabs.")
        else:
            pw_choice = st.radio("Portal password",
                                 ["Use password from encrypted vault", "Enter password now (not stored)",
                                  "I will type it in the browser"],
                                 index=0 if c.has_password else 2, horizontal=True)
            runtime_pw = st.text_input("Portal password", type="password") if pw_choice.startswith("Enter") else None
            if not c.portal_user_id:
                st.warning("No GST Portal User ID is saved for this client — you will type it in the browser. "
                           "(Add it under Client Management → Edit.)")
            portal = ss.get("portal")
            alive = bool(portal and portal.alive)
            a, b = st.columns([3, 1])
            if a.button("🚀 START AUTOMATIC TABLE 8A DOWNLOAD", type="primary", width="stretch"):
                ss.flow = {}
                run_auto_download(None, pw_choice, runtime_pw)
            if b.button("Close browser", disabled=not alive, width="stretch"):
                portal.close()
                ss.flow = {}
                st.rerun()

            flow = ss.flow
            stage = flow.get("stage")
            if stage == "paused":
                st.warning(f"### ⏸️ Paused at step {flow['index'] + 1} of {flow['total']}: {flow['description']}\n"
                           f"{flow['message']}")
                show_diag(flow.get("diag"))
                x, y, z = st.columns(3)
                if x.button("✅ I did it in the browser — continue", type="primary", width="stretch"):
                    run_auto_download(flow["index"] + 1, pw_choice, runtime_pw)
                    st.rerun()
                if y.button("🔁 Retry this step", width="stretch"):
                    run_auto_download(flow["index"], pw_choice, runtime_pw)
                    st.rerun()
                if z.button("⬇️ I clicked download myself — capture it", width="stretch"):
                    with st.spinner("Waiting up to 2 minutes for the download…"):
                        finish_download(ss.portal.wait_for_download(120))
                    st.rerun()
            elif stage == "login_timeout":
                st.error("Login was not completed in time. Click START again, or log in in the open browser "
                         "window and then use the button below.")
                if st.button("I am logged in now — continue"):
                    ss.portal.confirm_login_manually()
                    run_auto_download(0, pw_choice, runtime_pw)
                    st.rerun()
            elif stage == "no_download":
                st.warning("### ⏳ DOWNLOAD TABLE 8A DOCUMENT DETAILS was clicked, but no file arrived yet\n"
                           "For larger data the portal first **generates** the file (it may say the request "
                           "was accepted / try after some time) and only then offers a "
                           "**'Click here to download – File 1'** link. Choose an option below.")
                show_diag(flow.get("diag"))
                alive_now = bool(ss.get("portal") and ss.portal.alive)
                x, y, z = st.columns(3)
                if x.button("🔄 Click DOWNLOAD again now", type="primary", width="stretch", disabled=not alive_now):
                    run_auto_download(ss.portal.download_step_index(), pw_choice, runtime_pw)
                    st.rerun()
                if y.button("⏳ Keep trying every 2 min (up to 30 min)", width="stretch", disabled=not alive_now):
                    retry_download_loop()
                    st.rerun()
                if z.button("⬇️ I clicked download myself — capture it", width="stretch", disabled=not alive_now):
                    with st.spinner("Waiting up to 2 minutes for the download…"):
                        finish_download(ss.portal.wait_for_download(120))
                    st.rerun()
                st.caption("Tip: if the file already reached your Windows Downloads folder, use the "
                           "'📂 From my Downloads folder' tab.")
            elif stage == "error":
                st.error(flow["message"])
            elif stage == "done":
                st.success("✅ " + flow["message"])
                st.button("➡️ Next: upload the Tally Purchase Register", type="primary",
                          on_click=go, args=("Purchase Register Upload", "STEP 5: choose the Tally export, "
                                             "then click 'Save uploaded file(s) to client folder'."))
            if portal and portal.status.events:
                with st.expander("Automation log"):
                    st.code("\n".join(portal.status.events[-80:]))
                    st.caption(f"Current page: {portal.status.url}")

    with tab_dl:
        st.markdown("Downloaded Table 8A yourself (e.g. while logged in to the portal in your own browser)? "
                    "Pick the file from your **Downloads** folder — it is copied, unzipped and loaded automatically.")
        cands = downloads_candidates()
        if not cands:
            st.info("No ZIP/Excel files from the last 10 days were found in your Downloads folder.")
        else:
            pick = st.selectbox("File", cands, format_func=lambda p: f"{p.name}  ·  "
                                f"{datetime.fromtimestamp(p.stat().st_mtime):%d-%m-%Y %H:%M}  ·  "
                                f"{p.stat().st_size / 1024:,.0f} KB")
            if st.button("📥 Import, unzip and load", type="primary"):
                res = import_manual_file(pick.name, pick.read_bytes(), f["Table_8A"], f["Extracted_Files"])
                finish_download(res)
                st.rerun()
        if ss.flow.get("stage") in ("done", "error"):
            (st.success if ss.flow["stage"] == "done" else st.error)(ss.flow["message"])

    with tab_manual:
        up = st.file_uploader("Table 8A file (ZIP, XLSX, XLS or CSV)", type=["zip", "xlsx", "xls", "csv"],
                              key="manual8a")
        if up and st.button("Save, unzip and load", type="primary"):
            res = import_manual_file(up.name, up.getvalue(), f["Table_8A"], f["Extracted_Files"])
            finish_download(res)
            st.rerun()
        if ss.flow.get("stage") in ("done", "error"):
            (st.success if ss.flow["stage"] == "done" else st.error)(ss.flow["message"])

    with tab_files:
        files = sorted(f["Table_8A"].glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
        if files:
            st.dataframe(pd.DataFrame([{"File": p.name, "Size (KB)": round(p.stat().st_size / 1024, 1),
                                        "Saved": datetime.fromtimestamp(p.stat().st_mtime)} for p in files]),
                         width="stretch", hide_index=True)
        else:
            st.info("No Table 8A files saved yet.")
    st.divider()
    st.subheader("STEP 6 · Check worksheet, columns and records")
    st.caption("Filled in automatically after a download (the B2B sheet of the portal file). Change the column "
               "mapping only if something looks wrong.")
    side_panel("G")


def page_settings():
    st.title("⚙️ Settings")
    cfg = settings()
    tabs = st.tabs(["Matching rules", "GST Portal", "Security", "Licence", "Audit log", "About"])
    with tabs[0]:
        st.caption("Default matching rules for new reconciliations (same defaults as the browser tool).")
        with st.form("matching_defaults"):
            new = matching_rules_form(cfg["matching"], "def_")
            if st.form_submit_button("Save defaults", type="primary"):
                cfg["matching"] = new
                db.save_settings(cfg)
                st.success("Saved.")
    with tabs[1]:
        from gstrecon.portal.automation import (default_portal_config, load_portal_config,
                                                save_portal_config, user_config_path)
        p = cfg["portal"]
        with st.form("portal_settings"):
            ch = st.text_input("Browsers to try (comma separated: msedge, chrome, chromium)", ", ".join(p["browser_channels"]))
            to = st.number_input("Wait per navigation step (seconds)", 3, 120, int(p["step_timeout_ms"] / 1000))
            close_dl = st.checkbox("After Table 8A is downloaded: close the portal window and reconcile automatically",
                                   bool(p.get("close_after_download", True)))
            switch_w = st.checkbox("Minimise this tool while the GST Portal window is open, and bring it back "
                                   "(maximised) after the download – Windows", bool(p.get("switch_windows", True)))
            if st.form_submit_button("Save"):
                p["browser_channels"] = [x.strip() for x in ch.split(",") if x.strip()]
                p["step_timeout_ms"] = int(to * 1000)
                p["close_after_download"] = bool(close_dl)
                p["switch_windows"] = bool(switch_w)
                db.save_settings(cfg)
                st.success("Saved.")
        st.markdown("**Portal page locators** — update these when the GST Portal layout changes. "
                    f"Saved to `{user_config_path()}`.")
        text = st.text_area("portal_config.json", json.dumps(load_portal_config(), indent=2), height=380)
        a, b = st.columns(2)
        if a.button("Save locator configuration"):
            try:
                save_portal_config(json.loads(text))
                st.success("Saved.")
            except Exception as exc:
                st.error(f"Invalid configuration: {exc}")
        if b.button("Reset to defaults"):
            save_portal_config(default_portal_config())
            st.success("Defaults restored.")
            st.rerun()
    with tabs[2]:
        with st.form("chg_master"):
            old = st.text_input("Current master password", type="password")
            new1 = st.text_input("New master password", type="password")
            new2 = st.text_input("Confirm new master password", type="password")
            if st.form_submit_button("Change master password"):
                if new1 != new2:
                    st.error("New passwords do not match.")
                else:
                    try:
                        ss.vault = vault_store.change_master(old, new1)
                        st.success("Master password changed; stored credentials re-encrypted.")
                    except (VaultError, InvalidMasterPassword) as exc:
                        st.error(str(exc))
        from gstrecon.vault import BACKEND
        st.caption(f"Encryption engine: {BACKEND}")
        st.markdown("- Portal passwords are encrypted with Fernet (AES-128-CBC + HMAC) using a key derived "
                    "from your master password (PBKDF2-SHA256, 600,000 iterations).\n"
                    "- Passwords, OTPs and CAPTCHAs are never shown or written to logs.\n"
                    "- No client data is sent to any service other than the official GST Portal you "
                    "log in to.")
    with tabs[3]:
        licence_settings_tab()
    with tabs[4]:
        st.dataframe(pd.DataFrame(db.audit_entries(1000)), width="stretch", hide_index=True)
    with tabs[5]:
        st.markdown(f"**{APP_NAME}** v{__version__}\n\nData folder: `{data_root()}`\n\n"
                    "Logs: `Logs/application.log` in the data folder.")



# ---------------------------------------------------------------------------
def licence_contact(compact: bool = False) -> None:
    """Who to contact for a one-year licence (trial version and licence screens)."""
    c = LIC.CONTACT
    if compact:
        st.markdown(f"📞 **For a 1-year licence contact:**  \n**{c['name']}**  \n"
                    f"Phone: [{c['phone']}](tel:+91{c['phone']})  \n"
                    f"E-mail: [{c['email']}](mailto:{c['email']})")
        return
    with st.container(border=True, key="licence_contact"):
        st.markdown(f"#### 📞 To get a licence for one year, contact\n"
                    f"**{c['name']}** · Phone **[{c['phone']}](tel:+91{c['phone']})** · E-mail "
                    f"**[{c['email']}](mailto:{c['email']})**")
        st.caption("Send the Machine ID shown on this page with your name / firm name. You will receive a licence key "
                   "valid for one year; renewal works the same way every year.")


def licence_entry(key_prefix: str) -> None:
    key = st.text_area("Paste the licence key you received (starts with GST9-)", key=f"{key_prefix}_key", height=110)
    if st.button("🔑 Activate licence", type="primary", key=f"{key_prefix}_btn"):
        if not key.strip():
            st.error("Paste the licence key first.")
            return
        try:
            info = LIC.activate(db, key)
            ss["_lic"] = None
            st.success(f"Licence activated for {info.get('cust', '')} – valid till {info['exp_date']:%d-%m-%Y}.")
            st.balloons()
            st.rerun()
        except LIC.LicenceError as exc:
            st.error(str(exc))


def licence_gate() -> bool:
    """Blocks the tool when the trial / licence has ended; shows the activation screen."""
    lic = LIC.status(db)
    ss["_lic"] = lic
    if lic["ok"]:
        return True
    st.title("🔑 Licence required")
    if lic["state"] == "trial_over":
        st.error(f"The {lic['trial_days']}-day trial ended on {lic['trial_end']:%d-%m-%Y}.")
    elif lic["state"] == "expired":
        st.error(f"The licence for {lic.get('customer', '')} expired on {lic['expiry']:%d-%m-%Y}. "
                 "Please enter a renewal key.")
    elif lic["state"] == "clock":
        st.error(f"The computer's date ({datetime.now():%d-%m-%Y}) is earlier than the last use of this tool "
                 f"({lic['last_seen']:%d-%m-%Y}). Please correct the date and time of this computer.")
        return False
    licence_contact()
    st.markdown(f"**Machine ID of this computer** – send it to {LIC.CONTACT['name']}; you will receive a licence key:")
    st.code(lic["machine_id"], language=None)
    licence_entry("gate")
    st.caption("Your client data, reports and saved work stay on this computer and are not affected.")
    return False


def licence_sidebar_note() -> None:
    lic = ss.get("_lic") or {}
    with st.sidebar:
        if lic.get("state") == "trial":
            st.warning(f"⏳ **Trial version:** {lic['days_left'] + 1} day(s) left (till {lic['trial_end']:%d-%m-%Y}). "
                       "Settings → Licence to activate.")
            licence_contact(compact=True)
        elif lic.get("state") == "licensed":
            msg = f"🔑 Licensed to {lic.get('customer', '')} · valid till {lic['expiry']:%d-%m-%Y}"
            (st.warning if lic.get("renew_soon") else st.caption)(
                msg + (f" – renew within {lic['days_left']} day(s)" if lic.get("renew_soon") else ""))


def licence_settings_tab() -> None:
    lic = LIC.status(db)
    if lic["state"] == "unconfigured":
        st.info("Licensing is not configured in this copy (developer mode – no restrictions). The vendor configures "
                "it with license_admin/license_manager.bat before building the .exe.")
        return
    if lic["state"] == "licensed":
        st.success(f"Licensed to **{lic.get('customer', '')}** · valid till **{lic['expiry']:%d-%m-%Y}** "
                   f"({lic['days_left']} day(s) left) · licence {lic.get('licence_id', '')}")
    elif lic["state"] == "trial":
        st.warning(f"Trial version – {lic['days_left'] + 1} day(s) left (till {lic['trial_end']:%d-%m-%Y}).")
    licence_contact()
    st.markdown(f"**Machine ID of this computer** (send it to {LIC.CONTACT['name']} to get a licence or renewal key):")
    st.code(lic["machine_id"], language=None)
    st.markdown("**Activate / renew**")
    licence_entry("settings")


def main():
    if not licence_gate():
        return
    if not auth_gate():
        return
    licence_sidebar_note()
    page = sidebar()
    note = ss.pop("_nav_note", None)
    if note:
        st.info("👉 " + note)
    try:
        {"Dashboard": page_dashboard, "Client Management": page_clients,
         "GST Portal Download": page_portal, "Purchase Register Upload": page_pr,
         "Reconciliation": page_recon, "Manual Matching": page_manual, "Reports": page_reports,
         "Settings": page_settings}[page]()
    except Exception as exc:  # last-resort guard: meaningful message instead of a stack trace
        log.exception("Unhandled error on page %s", page)
        st.error(f"Something went wrong on this page: {exc}. Details were written to the application log.")


main()

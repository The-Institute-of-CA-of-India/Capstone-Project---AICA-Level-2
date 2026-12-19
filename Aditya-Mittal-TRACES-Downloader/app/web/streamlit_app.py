"""TRACES Certificate Downloader - browser interface (Streamlit).

Started by main.py (`python main.py`), which opens http://localhost:8501 in the default browser.
Everything runs on this PC: the TRACES browser window, the PDF utility and all files.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
import streamlit.components.v1 as components  # noqa: E402

from app import converter, engine as eng, excel_master, organizer, paths, pdf_utility, reports, years  # noqa: E402
from app.database import FAILED, MANUAL, PENDING_STATES  # noqa: E402
from app.log_setup import log  # noqa: E402
from app.selection import Selection, effective, resolve  # noqa: E402
from app.web import dashboard_ui as ui  # noqa: E402
from app.web.runtime import Runtime  # noqa: E402

st.set_page_config(page_title="TRACES Downloader", page_icon="📄", layout="wide",
                   initial_sidebar_state="expanded")


@st.cache_resource(show_spinner="Starting TRACES Downloader...")
def get_runtime() -> Runtime:
    return Runtime()


rt = get_runtime()
db, s, E = rt.db, rt.settings, rt.engine
ss = st.session_state
ss.setdefault("flash", [])
ss.setdefault("ver", 0)            # bumped to reset data editors after button actions
ss.setdefault("shown_prompt", None)
ss.setdefault("was_running", E.running)

QUARTERS = list(years.QUARTERS)
FORMS = list(years.FORMS)
STATUS_TEXT = {"NO_DATA": "∅ No data", "REQUESTED": "⏳ Requested", "AVAILABLE": "⬇ Ready",
               "DOWNLOADED": "📦 Downloaded (ZIP)", "COMPLETED": "✅ Completed", "FAILED": "❌ Failed",
               "MANUAL": "⚠ Needs attention", "QUEUED": "… Queued", "SKIPPED": "↷ Skipped"}

st.markdown(ui.THEME_CSS, unsafe_allow_html=True)


# ====================================================================================== helpers
def flash(kind: str, text: str) -> None:
    ss.flash.append((kind, text))


def show_flash() -> None:
    for kind, text in ss.flash:
        getattr(st, kind, st.info)(text)
    ss.flash = []


def bump() -> None:
    ss.ver += 1


def busy_guard(what: str) -> bool:
    if E.running:
        flash("info", f"{what}: a session is running. Use PAUSE / STOP first.")
        return True
    return False


def open_path(p) -> None:
    try:
        organizer.open_folder(Path(p))
    except Exception as exc:
        flash("error", f"Could not open {p}: {exc}")


def open_file(p) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(p))  # type: ignore[attr-defined]
        else:
            import subprocess
            subprocess.Popen(["xdg-open", str(p)])
    except Exception as exc:
        flash("error", f"Could not open {p}: {exc}")


def year_list() -> list[str]:
    return years.available_years(s.get("first_year"), s.get("extra_future_years"), s.get("custom_years"))


def term(fy: str) -> str:
    return "TY" if years.parse_year(fy) >= years.parse_year(s.get("new_act_first_tax_year")) else "FY"


def selected_ids() -> list[int]:
    active = {c["id"] for c in db.clients(include_inactive=False)}
    return [i for i in (s.get("selected_clients") or []) if i in active]


def task_df(tasks, with_folder: bool = False) -> pd.DataFrame:
    rows = []
    for t in tasks:
        pf = years.portal_form(t["form"], t["fy"], t["statement"], s.get("new_act_first_tax_year"))
        r = {"id": t["id"], "Client": t["client_name"], "TAN": t["tan"], "Year": t["fy"], "Qtr": t["quarter"],
             "Form": f"{t['form']} ({pf.portal_name})", "Stmt": pf.statement,
             "Status": STATUS_TEXT.get(t["status"], t["status"]), "Request No": t["request_no"] or "",
             "Requested": t["requested_at"] or "", "PDFs": t["pdf_count"], "Tries": t["attempts"],
             "Message": t["last_error"] or "", "Updated": t["updated_at"]}
        if with_folder:
            r["Folder"] = t["output_dir"] or ""
        rows.append(r)
    cols = ["id", "Client", "TAN", "Year", "Qtr", "Form", "Stmt", "Status", "Request No", "Requested", "PDFs",
            "Tries", "Message", "Updated"] + (["Folder"] if with_folder else [])
    return pd.DataFrame(rows, columns=cols).set_index("id")


def table(df: pd.DataFrame, key: str, height: int = 420, multi: bool = True) -> list:
    """Shows a table with row selection; returns the index values of the selected rows."""
    height = min(height, 40 + 35 * max(1, len(df)))
    ev = st.dataframe(df, key=key, height=height, width="stretch", hide_index=True,
                      on_select="rerun", selection_mode="multi-row" if multi else "single-row")
    rows = ev.selection.rows if ev and hasattr(ev, "selection") else []
    return [df.index[i] for i in rows if i < len(df)]


def open_task_folders(task_ids) -> None:
    n = 0
    for tid in list(task_ids)[:3]:
        t = db.task(int(tid))
        if t and t["output_dir"]:
            open_path(t["output_dir"])
            n += 1
    if not n:
        flash("info", "Select rows that have a folder (tick the rows on the left of the table).")


# ====================================================================================== starting runs
@st.dialog("Please confirm", width="large")
def dlg_confirm(heading: str, text: str, action: str, payload: dict) -> None:
    st.subheader(heading)
    st.markdown(text)
    c1, c2 = st.columns(2)
    if c1.button("Yes, go ahead", type="primary", width="stretch"):
        _do_confirmed(action, payload)
        st.rerun()
    if c2.button("Cancel", width="stretch"):
        st.rerun()


def _do_confirmed(action: str, p: dict) -> None:
    if action == "start":
        launch(p["mode"], p["jobs"], p["ids"])
    elif action == "stop":
        E.stop()
        flash("warning", "Stopping after the current step...")
    elif action == "clear_history":
        n = db.clear_history()
        log.info("Download history cleared by user (%d period record(s))", n)
        flash("success", f"History cleared ({n} period record(s)). Files in your folders are kept.")
    elif action == "clear_pending":
        n = db.clear_pending()
        log.info("Pending list cleared by user (%d item(s))", n)
        flash("success", f"{n} pending / failed item(s) removed.")
    elif action == "delete_clients":
        for cid in p["ids"]:
            db.set_client_flag(cid, deleted=1, active=0)
            db.add_history("CLIENT_REMOVED", "", client_id=cid)
        flash("success", f"{len(p['ids'])} client(s) removed from the active master.")
    elif action == "exit":
        shutdown()


def launch(mode: str, jobs, ids) -> None:
    if E.running:
        flash("info", "A session is already running.")
        return
    try:
        total = E.start(mode, jobs, ids)
    except Exception as exc:
        flash("error", f"Cannot start: {exc}")
        return
    ss.was_running = True
    if total == 0 and mode in (eng.MODE_RETRY, eng.MODE_REFRESH):
        flash("info", f"{eng.MODE_NAMES[mode]}: nothing to process.")
    else:
        flash("success", f"{eng.MODE_NAMES[mode]} started. Watch for the CAPTCHA box at the top of the page.")
    ss.goto = "Dashboard"


def start_engine(mode: str, explicit_ids: list[int] | None = None) -> None:
    if busy_guard(eng.MODE_NAMES[mode]):
        return
    ids = list(explicit_ids or selected_ids())
    extra = ""
    if not ids and mode in (eng.MODE_FULL, eng.MODE_MISSING):
        ids = [c["id"] for c in db.clients(include_inactive=False)]
        if not ids:
            flash("warning", "No clients yet - import the client Excel first (Clients page).")
            return
        extra = f"**No clients are ticked in Download Selection - all {len(ids)} active clients will be processed.**\n\n"
    jobs = []
    if mode in (eng.MODE_FULL, eng.MODE_MISSING):
        jobs, notes = resolve(db, ids, s.get("form131_statement_types"), s.get("new_act_first_tax_year"),
                              all_forms=bool(s.get("all_forms_start")))
        if not jobs:
            flash("warning", "The selection produces no requests. Tick years/quarters and forms in Download "
                             "Selection.\n\n" + "\n".join(notes[:10]))
            return
        n = len({j.client_id for j in jobs})
        dsc = bool(s.get("pdf_dsc")) and n == 1
        text = (extra + f"**{len(jobs)}** certificate request(s) for **{n}** client(s).\n\n"
                f"- Mode: **{str(s.get('portal_mode')).upper()}**\n"
                f"- PDFs: {'**WITH DSC** - you pick the DSC and type the token PIN in the utility' if dsc else 'without DSC - generated and saved automatically'}\n"
                f"- Clients are processed **one by one**; you type one CAPTCHA per client in this page.")
        dlg_confirm(eng.MODE_NAMES[mode], text, "start", {"mode": mode, "jobs": jobs, "ids": ids})
        return
    if mode in (eng.MODE_RETRY, eng.MODE_REFRESH) and not explicit_ids:
        ids = []
    launch(mode, jobs, ids)


def start_all_forms(ids: list[int]) -> None:
    if busy_guard("Download all forms"):
        return
    ids = [i for i in ids if (db.client(i) or {"active": 0})["active"]]
    if not ids:
        flash("warning", "Select at least one active client.")
        return
    jobs, notes = resolve(db, ids, s.get("form131_statement_types"), s.get("new_act_first_tax_year"), all_forms=True)
    if len(ids) > 1:
        text = (f"**{len(ids)}** clients, **{len(jobs)}** certificate request(s), all enabled forms.\n\n"
                "Clients run one by one, one TRACES login each. PDFs without DSC, automatic.")
        dlg_confirm("Download all forms - several clients", text, "start",
                    {"mode": eng.MODE_FULL, "jobs": jobs, "ids": ids})
        return
    c = db.client(ids[0])
    pending = db.tasks_view(statuses=["REQUESTED", "AVAILABLE", "DOWNLOADED"], client_id=ids[0])
    if not jobs and not pending:
        flash("warning", f"Nothing to download for {c['name']}. Tick years/quarters in Download Selection and "
                         "enable forms for the client.\n\n" + "\n".join(notes[:8]))
        return
    forms = sorted({j.form for j in jobs})
    periods = sorted({(j.fy, j.quarter) for j in jobs})
    dsc = bool(s.get("pdf_dsc"))
    text = (f"**{c['name']}** ({c['tan']})\n\n- Forms: {', '.join('Form ' + f for f in forms) or '-'}\n"
            f"- Periods: {len(periods)}  ·  certificates to request: {len(jobs)}\n"
            f"- Earlier pending files collected in the same session: {len(pending)}\n"
            f"- PDFs: {'**WITH DSC** (you type the token PIN in the utility)' if dsc else 'without DSC, automatic'}\n\n"
            "Everything is done in **one TRACES login** (one CAPTCHA).")
    dlg_confirm("Download all forms - one login", text, "start", {"mode": eng.MODE_FULL, "jobs": jobs, "ids": ids})


def shutdown() -> None:
    if E.running:
        E.stop()
        t0 = time.time()
        while E.running and time.time() - t0 < 15:
            time.sleep(0.3)
    log.info("Application closed from the browser")
    try:
        db.close()
    except Exception:
        pass
    threading.Timer(1.0, lambda: os._exit(0)).start()
    ss.exited = True


# ====================================================================================== prompts (CAPTCHA etc.)
def _run_script(html: str) -> None:
    """Run a small script in the page (st.iframe replaces the removed st.components.v1.html)."""
    if hasattr(st, "iframe"):
        st.iframe(html, height=1)
    else:   # older Streamlit
        components.html(html, height=0)


def beep(prompt_id: int) -> None:
    _run_script(f"""<script>
    try{{const c=new (window.AudioContext||window.webkitAudioContext)();const o=c.createOscillator();
    o.type='sine';o.frequency.value=880;o.connect(c.destination);o.start();setTimeout(()=>o.stop(),350);}}catch(e){{}}
    try{{window.parent.document.title='🔔 CAPTCHA needed - TRACES Downloader';}}catch(e){{}}
    </script><!-- {prompt_id} -->""")


def render_prompt() -> None:
    p = rt.ui.pending()
    ss.shown_prompt = p.id if p else None
    if not p:
        return
    with st.container(border=True):
        if p.kind == "captcha":
            st.markdown("### 🔐 Enter CAPTCHA")
            st.markdown(f"**{p.message}**".replace("\n", "  \n"))
            ok_img = False
            if p.image:
                try:
                    import io
                    from PIL import Image
                    img = Image.open(io.BytesIO(p.image))
                    if img.width >= 20:
                        st.image(img, width=int(min(360, img.width * 3)))
                        ok_img = True
                except Exception:
                    pass
            if not ok_img:
                st.caption("[The CAPTCHA picture could not be captured - click 🔄 New picture]")
            with st.form(f"captcha_{p.id}", clear_on_submit=True, border=False):
                code = st.text_input("Type the characters shown", key=f"cap_{p.id}", max_chars=20)
                c1, c2, c3, _ = st.columns([1, 1.3, 1, 2.7])
                go = c1.form_submit_button("Login", type="primary", width="stretch")
                newpic = c2.form_submit_button("🔄 New picture", width="stretch")
                cancel = c3.form_submit_button("Cancel", width="stretch")
            st.caption("You type the CAPTCHA; the app never solves it automatically. Can't read it? Click 🔄 New picture.")
            if go and code.strip():
                rt.ui.answer(p.id, code.strip())
                st.rerun()
            if newpic:
                from app.portal.traces import NEW_CAPTCHA
                rt.ui.answer(p.id, NEW_CAPTCHA)
                st.rerun()
            if cancel:
                rt.ui.answer(p.id, None)
                st.rerun()
        else:
            st.markdown(f"### ⚠ {p.title}")
            st.text(p.message)
            cols = st.columns(max(3, len(p.buttons)))
            for i, b in enumerate(p.buttons):
                if cols[i].button(b, key=f"man_{p.id}_{b}", type="primary" if b == "Done" else "secondary",
                                  width="stretch"):
                    rt.ui.answer(p.id, b)
                    st.rerun()
    if ss.get("beeped") != p.id:
        ss.beeped = p.id
        beep(p.id)


@st.fragment(run_every=1.5)
def watcher() -> None:
    """Runs every 1.5 s in the sidebar: shows run state, pops up CAPTCHA, refreshes pages when a run ends."""
    p = rt.ui.pending()
    if (p.id if p else None) != ss.shown_prompt:
        st.rerun()
    pr = rt.poll()
    if ss.was_running and not E.running:
        ss.was_running = False
        flash("success", f"Session finished: {pr.operation}")
        st.rerun()
    if E.running:
        ss.was_running = True
        st.markdown(f"**{'⏸ PAUSED' if pr.paused else '▶ RUNNING'}** - {eng.MODE_NAMES.get(pr.mode, '')}")
        st.progress(min(1.0, pr.done / pr.total) if pr.total else 0.0, text=f"{pr.done} / {pr.total}")
        st.caption(f"{pr.client or ''}  \n{pr.operation}")
    else:
        st.caption("Idle - no download running")


# ====================================================================================== action bar
def action_bar() -> None:
    run, paused = E.running, E.p.paused
    with st.container(key="actionbar"):
        c = st.columns([1.2, 0.9, 0.95, 0.8, 1.15, 1.15, 1.05, 0.95])
        if c[0].button("▶ START", type="primary", help="Start download for the selected clients", disabled=run, width="stretch", key="ab_1"):
            start_engine(eng.MODE_FULL)
        if c[1].button("⏸ PAUSE", disabled=not run or paused, width="stretch", key="ab_2"):
            E.pause()
        if c[2].button("▶ RESUME", disabled=not (run and paused), width="stretch", key="ab_3"):
            E.resume()
        if c[3].button("■ STOP", disabled=not run, width="stretch", key="ab_4"):
            dlg_confirm("Stop", "Stop after the current step?", "stop", {})
        if c[4].button("↻ RETRY", disabled=run, help="Retry failed downloads", width="stretch", key="ab_5"):
            start_engine(eng.MODE_RETRY)
        if c[5].button("MISSING ONLY", disabled=run, help="Download only periods not downloaded yet", width="stretch", key="ab_6"):
            start_engine(eng.MODE_MISSING)
        if c[6].button("⟳ REFRESH", disabled=run, help="Check TRACES for pending requests and download them", width="stretch", key="ab_7"):
            start_engine(eng.MODE_REFRESH)
        if c[7].button("📂 Folder", help="Open the download folder", width="stretch", key="ab_8"):
            open_path(s.get("download_root"))




# ====================================================================================== pages
def _dashboard_data():
    status_counts = {r[0]: r[1] for r in db.q("SELECT status, COUNT(*) FROM tasks GROUP BY status")}
    form_rows = [tuple(r) for r in db.q(
        "SELECT form, status, COUNT(*), COALESCE(SUM(pdf_count),0) FROM tasks GROUP BY form, status")]
    client_rows = [tuple(r) for r in db.q(
        """SELECT c.name, c.tan, SUM(t.status='COMPLETED'), COUNT(*), SUM(t.status IN ('FAILED','MANUAL'))
           FROM tasks t JOIN clients c ON c.id=t.client_id WHERE c.deleted=0
           GROUP BY c.id ORDER BY COUNT(*) DESC, c.name COLLATE NOCASE LIMIT 6""")]
    return status_counts, form_rows, client_rows


def page_dashboard() -> None:
    st_ = db.stats()
    st_["selected"] = len(selected_ids())
    p = rt.poll()
    mode = eng.MODE_NAMES.get(p.mode, "")
    last = (f"{mode} running" if E.running else f"Last run: {mode} - {p.operation}") if mode else "No run yet"
    st.markdown(ui.hero(st_, s.get("portal_mode") != "simulation", last), unsafe_allow_html=True)
    st.markdown(ui.kpi_grid(st_), unsafe_allow_html=True)
    st.markdown(ui.charts_row(*_dashboard_data()), unsafe_allow_html=True)
    live_panel()


@st.fragment(run_every=1.5)
def live_panel() -> None:
    p = rt.poll()
    st.markdown(ui.live_panel(p, E.running, eng.MODE_NAMES.get(p.mode, "")), unsafe_allow_html=True)
    for t, msg in list(rt.ui.notices)[-3:]:
        if time.time() - t < 600:
            st.warning(msg)
    c1, c2 = st.columns([1.55, 1], gap="medium")
    with c1:
        st.markdown('<div class="dz-sec">🖥️ Live activity log <span style="font-weight:500;color:#64748B;'
                    'font-size:.78rem">· passwords are never shown</span></div>', unsafe_allow_html=True)
        st.code("\n".join(list(rt.log_lines)[-250:]) or "(no activity yet)", language=None, height=360)
    with c2:
        st.markdown(ui.activity_feed(db.history_view(limit=7)), unsafe_allow_html=True)


def page_clients() -> None:
    st.header("Client Management")
    with st.expander("📥 Import client Excel / templates", expanded=not db.clients()):
        c1, c2 = st.columns([3, 1])
        path = c1.text_input("Client master Excel (full path on this PC)",
                             value=s.get("client_master_path") or str(pdf_utility.app_root() / "Client_Credentials.xlsx"))
        deact = st.checkbox("Mark clients that are NOT in this Excel as inactive (history is never deleted)")
        blank = st.checkbox("After import, blank the Password column in the Excel (close it in Excel first)")
        if c2.button("Import Excel", type="primary", width="stretch"):
            import_excel(path, deact, blank)
        up = st.file_uploader("...or upload an Excel file", type=["xlsx", "xlsm"])
        if up is not None and st.button("Import uploaded file"):
            dest = paths.DATA_DIR / "uploads"
            dest.mkdir(parents=True, exist_ok=True)
            f = dest / Path(up.name).name
            f.write_bytes(up.getvalue())
            import_excel(str(f), deact, False)
        st.divider()
        c1, c2, c3 = st.columns(3)
        tpl = c1.text_input("Save new blank template to", value=str(Path.home() / "Documents" / "Client_Credentials_TEMPLATE.xlsx"))
        if c1.button("Create Excel template"):
            try:
                excel_master.create_template(tpl)
                flash("success", f"Template saved: {tpl}")
            except PermissionError:
                flash("error", "The file is open in Excel - close it and retry.")
        exp = c2.text_input("Export clients (without passwords) to", value=str(Path.home() / "Documents" / "Client_Master_Export.xlsx"))
        if c2.button("Export clients"):
            try:
                excel_master.export_clients(exp, db)
                flash("success", f"Clients exported: {exp}")
            except PermissionError:
                flash("error", "The file is open in Excel - close it and retry.")
        c3.write("")
        c3.write("")
        if c3.button("Open client master in Excel"):
            mp = s.get("client_master_path")
            if mp and Path(mp).exists():
                open_file(mp)
            else:
                flash("info", "No client master Excel imported yet.")

    c1, c2 = st.columns([2, 1])
    search = c1.text_input("Search name / TAN / Client ID", key="cl_search")
    filt = c2.segmented_control("Show", ["All", "Active", "Inactive"], default="All", key="cl_filter") or "All"
    rows = []
    for c in db.clients(search=search.strip()):
        if filt == "Active" and not c["active"] or filt == "Inactive" and c["active"]:
            continue
        login = (f"OK {c['last_login_ok']}" if c["last_login_ok"] and not c["last_login_error"]
                 else f"ERROR: {c['last_login_error']}" if c["last_login_error"] else "-")
        rows.append({"id": c["id"], "Client ID": c["client_code"], "Client Name": c["name"], "TAN": c["tan"],
                     "User ID": c["user_id"], "Active": "YES" if c["active"] else "NO",
                     "Form 130": "YES" if c["form130"] else "NO", "Form 131": "YES" if c["form131"] else "NO",
                     "Form 133": "YES" if c["form133"] else "NO", "131 Stmts": c["form131_statements"] or "default",
                     "Default FY": c["default_fy"] or "", "Password": "stored" if c["enc_password"] else "⚠ MISSING",
                     "Last login": login, "Notes": c["notes"]})
    df = pd.DataFrame(rows, columns=["id", "Client ID", "Client Name", "TAN", "User ID", "Active", "Form 130",
                                     "Form 131", "Form 133", "131 Stmts", "Default FY", "Password", "Last login",
                                     "Notes"]).set_index("id")
    st.caption("Tick rows (left edge of the table) to act on them.")
    sel = [int(i) for i in table(df, f"cl_tbl_{ss.ver}", height=380)]
    b = st.columns([0.7, 0.7, 0.9, 1, 0.9, 1.2, 1.6, 1])
    if b[0].button("➕ Add", width="stretch"):
        dlg_client(None)
    if b[1].button("✏ Edit", width="stretch"):
        if len(sel) != 1:
            flash("info", "Select exactly one client to edit.")
            st.rerun()
        dlg_client(sel[0])
    if b[2].button("Activate", width="stretch", disabled=not sel):
        for cid in sel:
            db.set_client_flag(cid, active=1)
            db.add_history("ACTIVATED", "", client_id=cid)
        bump(); st.rerun()
    if b[3].button("Deactivate", width="stretch", disabled=not sel):
        for cid in sel:
            db.set_client_flag(cid, active=0)
            db.add_history("DEACTIVATED", "", client_id=cid)
        bump(); st.rerun()
    if b[4].button("🗑 Delete", width="stretch", disabled=not sel):
        dlg_confirm("Remove from active master",
                    f"Remove **{len(sel)}** client(s) from the active master?\n\nDownload history and files are "
                    "kept. Re-importing the client from Excel restores it.", "delete_clients", {"ids": sel})
    if b[5].button("Validate logins", width="stretch"):
        ids = sel or [c["id"] for c in db.clients(include_inactive=False)]
        if ids:
            dlg_confirm("Validate logins", f"Log in to TRACES for **{len(ids)}** client(s) to check credentials? "
                        "You will be asked for each CAPTCHA.", "start", {"mode": eng.MODE_VALIDATE, "jobs": [], "ids": ids})
    if b[6].button("⬇ Download all forms", type="primary", width="stretch", disabled=not sel):
        start_all_forms(sel)
    st.caption(f"Client master: {s.get('client_master_path') or 'not set - use Import'}  ·  "
               f"Credential store: {rt.vault.backend}")


def import_excel(path: str, deact: bool, blank: bool) -> None:
    p = Path(path.strip().strip('"'))
    if not p.is_file():
        flash("error", f"File not found: {p}")
        return
    try:
        rows, pre = excel_master.read_clients(p)
    except PermissionError:
        flash("error", "The Excel file is open/locked - close it in Excel and retry.")
        return
    except Exception as exc:
        flash("error", f"Could not read Excel: {exc}")
        return
    if not rows and pre.errors:
        flash("error", pre.summary())
        return
    res = excel_master.import_master(p, db, rt.vault, deactivate_missing=deact)
    if "uploads" not in p.parts:
        s.set("client_master_path", str(p))
    flash("warning" if res.errors else "success", res.summary())
    if blank and res.created + res.updated:
        try:
            excel_master.blank_password_column(p)
            flash("info", "Password column blanked in the Excel file.")
        except PermissionError:
            flash("error", "Close the Excel file and try blanking again.")
    bump()


@st.dialog("Client details", width="large")
def dlg_client(cid) -> None:
    row = db.client(cid) if cid else None
    cs = db.clients(include_deleted=True)
    codes = {c["client_code"] for c in cs}
    tans = {c["tan"] for c in cs if c["id"] != cid and not c["deleted"]}
    g = (lambda k: (row[k] or "") if row is not None else "")
    with st.form("client_form", border=False):
        c1, c2 = st.columns(2)
        code = c1.text_input("Client ID", value=g("client_code"), disabled=row is not None)
        name = c2.text_input("Client Name", value=g("name"))
        tan = c1.text_input("TAN", value=g("tan"))
        uid = c2.text_input("TRACES User ID", value=g("user_id"))
        pwd = c1.text_input("Password", type="password", placeholder="(unchanged)" if row is not None else "")
        dfy = c2.text_input("Default Financial Year", value=g("default_fy"))
        st131 = c1.text_input("Form 131 statement types (26Q,27Q)", value=g("form131_statements"))
        notes = c2.text_input("Notes", value=g("notes"))
        k1, k2, k3, k4 = st.columns(4)
        active = k1.checkbox("Active", value=bool(row["active"]) if row is not None else True)
        f130 = k2.checkbox("Form 130", value=bool(row["form130"]) if row is not None else True)
        f131 = k3.checkbox("Form 131", value=bool(row["form131"]) if row is not None else True)
        f133 = k4.checkbox("Form 133 (TCS)", value=bool(row["form133"]) if row is not None else False)
        st.caption("Re-importing the Excel master overwrites these values for the same Client ID.")
        ok = st.form_submit_button("Save", type="primary")
    if not ok:
        return
    v = {"client_code": row["client_code"] if row is not None else code.strip(), "name": name.strip(),
         "tan": tan.strip().upper(), "user_id": uid.strip(), "default_fy": dfy.strip(),
         "form131_statements": st131.strip(), "notes": notes.strip()}
    errs = []
    for k, label in (("client_code", "Client ID"), ("name", "Client Name"), ("tan", "TAN"), ("user_id", "User ID")):
        if not v[k]:
            errs.append(f"{label} is required")
    if v["tan"] and not excel_master.TAN_RE.match(v["tan"]):
        errs.append("TAN must be in format AAAA99999A")
    if row is None and v["client_code"] in codes:
        errs.append("Client ID already exists")
    if v["tan"] in tans:
        errs.append("TAN already belongs to another client")
    if row is None and not pwd:
        errs.append("Password is required for a new client")
    if v["default_fy"]:
        try:
            v["default_fy"] = years.normalize(v["default_fy"])
        except ValueError as e:
            errs.append(str(e))
    if errs:
        st.error("\n".join(f"- {e}" for e in errs))
        return
    v.update(active=int(active), form130=int(f130), form131=int(f131), form133=int(f133))
    if pwd:
        v["enc_password"] = rt.vault.encrypt(pwd)
    new_id, created = db.upsert_client(v)
    db.add_history("CLIENT_ADDED" if created else "CLIENT_EDITED", v["name"], client_id=new_id)
    log.info("Client %s %s", v["name"], "added" if created else "updated")
    flash("success", f"Client {v['name']} {'added' if created else 'updated'}.")
    bump()
    st.rerun()


def matrix_editor(key: str, matrix: dict, yrs: list[str], height: int | None = None) -> dict:
    df = pd.DataFrame([{"Year": f"{term(fy)} {fy}", **{q: q in matrix.get(fy, []) for q in QUARTERS}} for fy in yrs])
    out = st.data_editor(df, key=key, hide_index=True, num_rows="fixed", disabled=["Year"], width="stretch",
                         height=height or min(420, 38 + 35 * max(1, len(yrs))),
                         column_config={q: st.column_config.CheckboxColumn(q, width="small") for q in QUARTERS})
    res = {}
    for i, fy in enumerate(yrs):
        qs = [q for q in QUARTERS if bool(out.iloc[i][q])]
        if qs:
            res[fy] = qs
    return res


def forms_picker(key: str, current: list[str]) -> list[str]:
    v = st.pills("Forms", [f"Form {f}" for f in FORMS], selection_mode="multi",
                 default=[f"Form {f}" for f in current if f in FORMS], key=key)
    return [x.split()[-1] for x in (v or [])]


def page_selection() -> None:
    st.header("Download Selection")
    yrs = year_list()
    sels = db.all_selections()
    overrides = {int(k.split(":")[1]) for k, v in sels.items() if k.startswith("client:") and v.get("override")}

    left, right = st.columns([1, 2.2])
    with left:
        st.markdown("**Clients to process**")
        b1, b2 = st.columns(2)
        if b1.button("All active", width="stretch"):
            s.set("selected_clients", [c["id"] for c in db.clients(include_inactive=False)])
            bump(); st.rerun()
        if b2.button("None", width="stretch"):
            s.set("selected_clients", [])
            bump(); st.rerun()
        picked = set(s.get("selected_clients") or [])
        clients = db.clients()
        cdf = pd.DataFrame([{"id": c["id"], "Include": c["id"] in picked and bool(c["active"]),
                             "Client": c["name"] + (" ★" if c["id"] in overrides else ""),
                             "TAN": c["tan"], "Active": bool(c["active"])} for c in clients],
                           columns=["id", "Include", "Client", "TAN", "Active"]).set_index("id")
        ed = st.data_editor(cdf, key=f"pick_{ss.ver}", hide_index=True, width="stretch",
                            height=min(430, 40 + 35 * max(1, len(cdf))),
                            disabled=["Client", "TAN", "Active"], num_rows="fixed",
                            column_config={"Include": st.column_config.CheckboxColumn("✓", width="small"),
                                           "Active": st.column_config.CheckboxColumn("Active", width="small")})
        active_ids = {c["id"] for c in clients if c["active"]}
        new_pick = [int(i) for i, r in ed.iterrows() if r["Include"] and int(i) in active_ids]
        if sorted(new_pick) != sorted(i for i in picked if i in active_ids):
            s.set("selected_clients", new_pick)
        st.caption("★ = client has its own year/quarter selection. Inactive clients are never processed.")

    with right:
        t1, t2 = st.tabs(["Common selection (all clients)", "Client-specific override"])
        with t1:
            com = Selection.from_dict(db.load_selection("common"))
            r1, r2, r3, r4, r5 = st.columns([1, 1, 1.4, 1, 1])
            yf = r1.selectbox("From", yrs, index=0, key="r_from")
            yt = r2.selectbox("To", yrs, index=len(yrs) - 1, key="r_to")
            r3.write(""); r4.write(""); r5.write("")
            if r3.button("Select range (all quarters)", width="stretch"):
                com.select_years(years.year_range(yf, yt))
                db.save_selection("common", com.to_dict()); bump(); st.rerun()
            if r4.button("All years", width="stretch"):
                com.select_years(yrs)
                db.save_selection("common", com.to_dict()); bump(); st.rerun()
            if r5.button("Clear all", width="stretch"):
                com.clear()
                db.save_selection("common", com.to_dict()); bump(); st.rerun()
            mx = matrix_editor(f"common_mx_{ss.ver}", com.matrix, yrs)
            fm = forms_picker(f"common_forms_{ss.ver}", com.forms)
            new = Selection(matrix=mx, forms=fm)
            if new.to_dict() != com.to_dict():
                db.save_selection("common", new.to_dict())
        with t2:
            clients_all = {c["id"]: c for c in db.clients()}
            if not clients_all:
                st.info("No clients yet.")
            else:
                cid = st.selectbox("Client", list(clients_all),
                                   format_func=lambda i: f"{clients_all[i]['name']} ({clients_all[i]['tan']})"
                                                         + (" ★" if i in overrides else ""), key="ov_client")
                c = clients_all[cid]
                saved = Selection.from_dict(db.load_selection(f"client:{cid}"))
                draft = ss.get(f"ov_draft_{cid}")
                if draft is None:
                    draft = saved if saved.override else Selection(
                        matrix=dict(Selection.from_dict(db.load_selection("common")).matrix),
                        forms=Selection.from_dict(db.load_selection("common")).forms)
                    if not saved.override and c["default_fy"] and not draft.matrix:
                        draft.matrix = {c["default_fy"]: list(QUARTERS)}
                on = st.toggle("Use a custom selection for this client", value=saved.override, key=f"ov_on_{cid}_{ss.ver}")
                omx = matrix_editor(f"ov_mx_{cid}_{ss.ver}", draft.matrix, yrs)
                ofm = forms_picker(f"ov_forms_{cid}_{ss.ver}", draft.forms)
                b = st.columns(4)
                if b[0].button("Copy common", width="stretch"):
                    ss[f"ov_draft_{cid}"] = Selection(matrix=dict(Selection.from_dict(db.load_selection("common")).matrix),
                                                      forms=Selection.from_dict(db.load_selection("common")).forms)
                    bump(); st.rerun()
                if b[1].button("Save client", type="primary", width="stretch"):
                    db.save_selection(f"client:{cid}", Selection(matrix=omx, forms=ofm, override=on).to_dict())
                    ss.pop(f"ov_draft_{cid}", None)
                    flash("success", f"Selection saved for {c['name']}" + ("" if on else " (custom selection is OFF - common is used)"))
                    bump(); st.rerun()
                if b[2].button("Remove", width="stretch"):
                    db.delete_selection(f"client:{cid}")
                    ss.pop(f"ov_draft_{cid}", None)
                    bump(); st.rerun()
                if b[3].button("All forms · 1 login", width="stretch"):
                    if on:
                        db.save_selection(f"client:{cid}", Selection(matrix=omx, forms=ofm, override=True).to_dict())
                    start_all_forms([cid])

    # ---- PDF signing + all-forms switch
    with st.container(border=True):
        n = len(selected_ids())
        c1, c2, c3 = st.columns([1.3, 3, 1.4])
        if n == 1:
            v = c1.segmented_control("PDF certificates", ["Without DSC", "With DSC"],
                                     default="With DSC" if s.get("pdf_dsc") else "Without DSC", key=f"dsc_{ss.ver}")
            want = v == "With DSC"
            if want != bool(s.get("pdf_dsc")):
                s.set("pdf_dsc", want)
            c2.caption("With DSC: the TRACES utility will ask you to pick your DSC and type its token PIN yourself."
                       if want else "PDFs are generated and saved to the client folder automatically after download.")
        else:
            c1.segmented_control("PDF certificates", ["Without DSC", "With DSC"], default="Without DSC",
                                 disabled=True, key=f"dsc_off_{ss.ver}")
            c2.caption("Bulk download: PDFs are generated WITHOUT DSC and saved automatically. "
                       "Select a single client to sign with DSC.")
        af = c3.toggle("All enabled forms per client", value=bool(s.get("all_forms_start")))
        if af != bool(s.get("all_forms_start")):
            s.set("all_forms_start", af)

    # ---- preview
    ids = selected_ids()
    all_forms = bool(s.get("all_forms_start"))
    jobs, notes = resolve(db, ids, s.get("form131_statement_types"), s.get("new_act_first_tax_year"), all_forms=all_forms)
    per: dict[int, int] = {}
    for j in jobs:
        per[j.client_id] = per.get(j.client_id, 0) + 1
    prow = []
    for cid in ids:
        c = db.client(cid)
        sel = effective(db, c)
        forms = [f for f in FORMS if c[f"form{f}"]] if all_forms else sel.forms
        prow.append({"Client": c["name"], "TAN": c["tan"], "Source": "Override" if sel.override else "Common",
                     "Years & quarters": sel.describe(), "Forms": ", ".join(f"Form {f}" for f in forms) or "-",
                     "Requests": per.get(cid, 0)})
    st.markdown(f"**Final download selection - {len(ids)} client(s), {len(jobs)} request(s)**")
    st.dataframe(pd.DataFrame(prow, columns=["Client", "TAN", "Source", "Years & quarters", "Forms", "Requests"]),
                 hide_index=True, width="stretch", height=min(300, 40 + 35 * max(1, len(prow))))
    if notes:
        st.caption("\n".join(dict.fromkeys(notes))[:1200])


def page_history() -> None:
    st.header("Download History")
    c1, c2, c3 = st.columns([3, 1, 1])
    search = c1.text_input("Search", key="h_search")
    c2.write(""); c3.write("")
    if c3.button("🗑 Clear History", width="stretch"):
        if not busy_guard("Clear History"):
            dlg_confirm("Clear History", "Delete **ALL** download history and pending/failed items?\n\n"
                        "Clients, settings and the certificate files in your folders are kept.", "clear_history", {})
    t1, t2 = st.tabs(["Certificates by period", "Event history"])
    with t1:
        df = task_df(db.tasks_view(search=search.strip()), with_folder=True)
        sel = table(df, f"h_tasks_{ss.ver}", height=480)
        if c2.button("📂 Open folder", width="stretch"):
            open_task_folders(sel)
        st.download_button("Download as CSV", df.to_csv().encode("utf-8-sig"), "TRACES_history.csv", "text/csv")
    with t2:
        h = pd.DataFrame([{"Time": r["ts"], "Client": r["client_name"], "TAN": r["tan"], "Year": r["fy"],
                           "Qtr": r["quarter"], "Form": r["form"], "Request": r["request_no"], "Event": r["event"],
                           "Detail": r["detail"]} for r in db.history_view(search=search.strip())],
                         columns=["Time", "Client", "TAN", "Year", "Qtr", "Form", "Request", "Event", "Detail"])
        st.dataframe(h, hide_index=True, width="stretch", height=480)


def page_pending() -> None:
    st.header("Pending Downloads")
    b = st.columns(5)
    if b[0].button("⟳ Refresh Status", type="primary", width="stretch", disabled=E.running):
        start_engine(eng.MODE_REFRESH)
    if b[1].button("Open PDF Utility", width="stretch"):
        ok, why = converter.converter_ready(s)
        if ok:
            converter.launch_utility(s)
        else:
            flash("warning", why)
    if b[2].button("Scan for converted PDFs", width="stretch"):
        n = eng.scan_converted(db, s)
        flash("success", f"{n} period(s) marked completed.")
        st.rerun()
    df = task_df(db.tasks_view(statuses=PENDING_STATES), with_folder=True)
    sel = table(df, f"p_tbl_{ss.ver}", height=460)
    if b[3].button("📂 Open folder", width="stretch"):
        open_task_folders(sel)
    if b[4].button("🗑 Clear Pending", width="stretch"):
        if not busy_guard("Clear Pending"):
            dlg_confirm("Clear Pending", "Remove all pending, failed and needs-attention items from the list?\n\n"
                        "Completed history and all files are kept.", "clear_pending", {})
    st.caption("REQUESTED = submitted on TRACES, file not ready yet - use REFRESH STATUS later.  \n"
               "DOWNLOADED = ZIP saved, PDF not made yet - convert with the TRACES PDF utility "
               "(password = TAN in capitals) into the same folder, then 'Scan for converted PDFs'.")


def page_failed() -> None:
    st.header("Failed Downloads & Manual Attention")
    b = st.columns([1, 1, 1, 3])
    if b[0].button("↻ Retry Failed", type="primary", width="stretch", disabled=E.running):
        start_engine(eng.MODE_RETRY)
    df = task_df(db.tasks_view(statuses=(FAILED, MANUAL)), with_folder=True)
    sel = table(df, f"f_tbl_{ss.ver}", height=460)
    if b[1].button("Mark skipped", width="stretch", disabled=not sel):
        for tid in sel:
            db.update_task(int(tid), "SKIPPED", "marked skipped by user", status="SKIPPED")
        bump(); st.rerun()
    if b[2].button("Screenshots", width="stretch"):
        open_path(paths.SCREENSHOT_DIR)
    st.caption("FAILED items are retried by RETRY FAILED. MANUAL items need you: complete KYC / convert the ZIP / "
               "read the message, then retry or refresh.")


def page_reports() -> None:
    st.header("Reports")
    with st.container(border=True):
        st.markdown("**Excel report workbook** - sheets: Summary, Client-wise, All Periods, Pending, Failed, "
                    "Manual Attention, History, Clients. Figures are read from the database at export time.")
        out_dir = Path(s.get("download_root") or Path.home()) / "Reports"
        c1, c2 = st.columns([1, 3])
        if c1.button("EXPORT REPORT", type="primary", width="stretch"):
            out_dir.mkdir(parents=True, exist_ok=True)
            p = out_dir / f"TRACES_Report_{time.strftime('%Y%m%d_%H%M')}.xlsx"
            try:
                reports.export(db, p, s.get("new_act_first_tax_year"))
                log.info("Report exported: %s", p)
                ss.last_report = str(p)
                flash("success", f"Report saved: {p}")
            except PermissionError:
                flash("error", "The report file is open in Excel - close it and retry.")
            st.rerun()
        c2.caption(f"Saved in: {out_dir}")
        lr = ss.get("last_report")
        if lr and Path(lr).exists():
            d1, d2 = st.columns([1, 1])
            d1.download_button("⬇ Download last report", Path(lr).read_bytes(), Path(lr).name,
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            if d2.button("Open reports folder"):
                open_path(out_dir)
    st_ = db.stats()
    cols = st.columns(4)
    for i, (k, v) in enumerate(st_.items()):
        cols[i % 4].metric(k.replace("_", " ").title(), v)
    by: dict[str, int] = {}
    for t in db.tasks_view():
        by[t["status"]] = by.get(t["status"], 0) + 1
    c1, c2 = st.columns([1, 2])
    c1.markdown("**Periods by status**")
    c1.dataframe(pd.DataFrame([{"Status": STATUS_TEXT.get(k, k), "Periods": v} for k, v in sorted(by.items())],
                              columns=["Status", "Periods"]), hide_index=True, width="stretch")
    runs = db.q("SELECT * FROM runs ORDER BY id DESC LIMIT 10")
    c2.markdown("**Recent sessions**")
    c2.dataframe(pd.DataFrame([{"Started": r["started_at"], "Mode": eng.MODE_NAMES.get(r["mode"], r["mode"]),
                                "Summary": r["summary"] or "running"} for r in runs],
                              columns=["Started", "Mode", "Summary"]), hide_index=True, width="stretch")


def _client_root(c) -> Path:
    p = organizer.task_folder(s, c["name"], c["tan"], "2025-26", "Q4", "131", "26Q")
    rel = p.relative_to(Path(s.get("download_root")))
    return Path(s.get("download_root")) / rel.parts[0]


def page_folders() -> None:
    st.header("Folder Management")
    with st.container(border=True):
        with st.form("folders"):
            root = st.text_input("Download root folder", value=s.get("download_root"))
            pat = st.text_input("Folder pattern", value=s.get("folder_pattern"),
                                help="Placeholders: {client_name} {tan} {fy} {fy_label} {quarter} {form} {form_label} {statement}")
            if st.form_submit_button("Save", type="primary"):
                pat = pat.strip() or "{client_name}_{tan}/{fy_label}/{quarter}/{form_label}"
                try:
                    pat.format(client_name="a", tan="b", fy="c", fy_label="d", quarter="e", form="f", form_label="g", statement="h")
                    s.set("download_root", root.strip())
                    s.set("folder_pattern", pat)
                    flash("success", "Folder settings saved.")
                    st.rerun()
                except (KeyError, IndexError) as e:
                    st.error(f"Unknown placeholder {e}")
        st.caption(f"Example: {organizer.task_folder(s, 'ABC Traders', 'DELA12345B', '2025-26', 'Q4', '131', '26Q')}")
    b = st.columns(4)
    if b[0].button("📂 Open root folder", width="stretch"):
        open_path(s.get("download_root"))
    if b[1].button("Create client folders", width="stretch"):
        for c in db.clients(include_inactive=False):
            _client_root(c).mkdir(parents=True, exist_ok=True)
        flash("success", "Client folders created.")
        st.rerun()
    if b[2].button("Scan for converted PDFs", width="stretch"):
        n = eng.scan_converted(db, s)
        flash("success", f"{n} period(s) marked completed.")
        st.rerun()
    rows = []
    for c in db.clients():
        p = _client_root(c)
        rows.append({"id": c["id"], "Client": c["name"], "TAN": c["tan"],
                     "PDF files": len(list(p.rglob("*.pdf"))) if p.exists() else 0, "Folder": str(p)})
    df = pd.DataFrame(rows, columns=["id", "Client", "TAN", "PDF files", "Folder"]).set_index("id")
    sel = table(df, f"fo_tbl_{ss.ver}", height=420)
    if b[3].button("Open selected client folder", width="stretch", disabled=not sel):
        for cid in sel[:3]:
            open_path(_client_root(db.client(int(cid))))


SETTINGS_SPEC = [
    ("Portal", [
        ("portal_mode", "Mode", ["live", "simulation"], "simulation = practice without TRACES"),
        ("login_url", "TRACES login URL", None, ""),
        ("browser_channel", "Browser", ["chrome", "msedge", "chromium"], "chrome = Google Chrome (separate window)"),
        ("show_browser", "Show TRACES browser window", bool, "off = Chrome works in the background (recommended)"),
        ("captcha_mode", "CAPTCHA entry", ["dialog", "browser"], "dialog = image shown in this page (always used in background mode)"),
        ("manual_wait_timeout_min", "Max wait for CAPTCHA / manual step (min)", int, ""),
        ("slow_mo_ms", "Browser action delay (ms)", int, "higher = gentler on the portal"),
        ("page_timeout_s", "Page timeout (s)", int, ""),
        ("login_wait_s", "Wait for dashboard after Login (s)", int, ""),
        ("form131_statement_types", "Default Form 131 statements", list, "e.g. 26Q,27Q"),
    ]),
    ("Years", [
        ("first_year", "First year shown", "year", ""),
        ("extra_future_years", "Years after current to show", int, ""),
        ("custom_years", "Additional years", list, "comma separated, e.g. 2019-20,2020-21"),
        ("new_act_first_tax_year", "First Tax Year under IT Act 2025", "year", "from this year Form 130/131/133"),
    ]),
    ("Retries & pacing", [
        ("max_retries", "Automatic retries per step", int, ""),
        ("retry_backoff_s", "Retry back-off (s)", int, ""),
        ("delay_between_clients_s", "Pause between clients (s)", int, ""),
        ("ready_wait_s", "Wait for file after request (s)", int, "download in the same login"),
        ("ready_poll_s", "Check every (s)", int, ""),
        ("download_wait_s", "Max wait for a download (s)", int, ""),
        ("replace_old_files", "Replace old ZIP/PDFs on a new download", bool, ""),
        ("allow_local_apps", "Auto-allow TRACES 'access other apps' prompt", bool, ""),
    ]),
    ("PDF conversion (official TRACES utility)", [
        ("converter_mode", "Mode", ["utility", "assisted", "cli", "off"], "utility = app runs the PDF Generation Utility"),
        ("pdf_utility_exe", "PDF Generation Utility .exe", None, "blank = tools\\pdf_utility (auto)"),
        ("converter_jar", "TRACES PDF Converter .jar", None, ""),
        ("java_path", "Java executable", None, ""),
        ("converter_cli_template", "CLI template (cli mode)", None, "{java} {jar} {zip} {password} {out}"),
    ]),
    ("Application", [
        ("web_port", "Browser port", int, "takes effect after restart: http://localhost:<port>"),
    ]),
]


def page_settings() -> None:
    st.header("Settings")
    with st.form("settings"):
        vals = {}
        for section, fields in SETTINGS_SPEC:
            st.subheader(section)
            cols = st.columns(2)
            for i, (k, label, kind, hint) in enumerate(fields):
                col = cols[i % 2]
                cur = (not s.get("headless")) if k == "show_browser" else s.get(k)
                if isinstance(kind, list):
                    cur = cur or ("chromium" if k == "browser_channel" else kind[0])
                    vals[k] = col.selectbox(label, kind, index=kind.index(cur) if cur in kind else 0, help=hint or None)
                elif kind is bool:
                    vals[k] = col.checkbox(label, value=bool(cur), help=hint or None)
                else:
                    shown = ",".join(cur) if isinstance(cur, list) else ("" if cur is None else str(cur))
                    vals[k] = col.text_input(label, value=shown, help=hint or None)
        saved = st.form_submit_button("💾 Save settings", type="primary")
    if saved:
        errs, new = [], {}
        kinds = {k: kind for _, f in SETTINGS_SPEC for k, _, kind, _ in f}
        for k, v in vals.items():
            kind = kinds[k]
            if kind is int:
                try:
                    v = int(float(str(v).strip()))
                except ValueError:
                    errs.append(f"{k}: number expected")
                    continue
            elif kind is list:
                v = [x.strip().upper() if k == "form131_statement_types" else x.strip() for x in str(v).split(",") if x.strip()]
                if k == "custom_years":
                    for cy in v:
                        try:
                            years.normalize(cy)
                        except ValueError as e:
                            errs.append(str(e))
            elif kind == "year":
                try:
                    v = years.normalize(str(v))
                except ValueError as e:
                    errs.append(str(e))
                    continue
            elif kind is None:
                v = str(v).strip()
            if k == "browser_channel" and v == "chromium":
                v = ""
            new[k] = v
        if errs:
            st.error("\n".join(f"- {e}" for e in errs))
        else:
            if "show_browser" in new:
                new["headless"] = not new.pop("show_browser")
            for k, v in new.items():
                s.set(k, v, save=False)
            s.save()
            flash("success", "Settings saved.")
            bump()
            st.rerun()
    st.subheader("Tools")
    b = st.columns(3)
    if b[0].button("Test PDF utility", width="stretch"):
        from app import pdf_utility
        try:
            p = pdf_utility.dump_controls(s)
            flash("success", f"Utility opened and its screen labels were saved to: {p} - send this file if automatic "
                             "conversion fails.")
        except Exception as exc:
            flash("error", f"PDF utility: {exc}")
        st.rerun()
    if b[1].button("Edit portal selectors (selectors.json)", width="stretch"):
        if not paths.SELECTORS_PATH.exists():
            from app.portal import selectors
            selectors.load(paths.SELECTORS_PATH)
        open_file(paths.SELECTORS_PATH)
    if b[2].button("Open data folder", width="stretch"):
        open_path(paths.DATA_DIR)
    st.caption(f"Database: {paths.DB_PATH}  ·  Logs: {paths.LOG_DIR}  ·  Config: {paths.CONFIG_DIR}  ·  "
               f"Credential store: {rt.vault.backend}")


def page_logs() -> None:
    st.header("Activity Logs")
    c1, c2, c3 = st.columns([2, 1, 1])
    lvl = c1.segmented_control("Show", ["ALL", "WARNING", "ERROR"], default="ALL", key="log_lvl") or "ALL"
    c2.button("Reload", width="stretch")
    if c3.button("Open logs folder", width="stretch"):
        open_path(paths.LOG_DIR)
    p = paths.LOG_DIR / "activity.log"
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()[-3000:] if p.exists() else []
    if lvl == "WARNING":
        lines = [x for x in lines if "| WARNING" in x or "| ERROR" in x]
    elif lvl == "ERROR":
        lines = [x for x in lines if "| ERROR" in x]
    st.code("\n".join(lines[-1500:]) or "(empty)", language=None, height=600)


PAGES = {"Dashboard": page_dashboard, "Clients": page_clients, "Download Selection": page_selection,
         "Download History": page_history, "Pending Downloads": page_pending, "Failed & Attention": page_failed,
         "Reports": page_reports, "Folders": page_folders, "Settings": page_settings, "Activity Logs": page_logs}


# ====================================================================================== layout
if ss.get("exited"):
    st.title("TRACES Downloader has been closed")
    st.write("You can close this browser tab. Start the app again with run.bat.")
    st.stop()

render_prompt()          # must run before the sidebar watcher (it records which prompt is on screen)

with st.sidebar:
    st.markdown("## 📄 TRACES Downloader")
    st.caption("Form 130 / 131 / 133 · 16 / 16A / 27D")
    sim = s.get("portal_mode") == "simulation"
    st.markdown(f"<span class='{'mode-sim' if sim else 'mode-live'}'>{'SIMULATION MODE' if sim else 'LIVE - TRACES'}"
                f"</span>", unsafe_allow_html=True)
    st.write("")
    ss.setdefault("page", "Dashboard")
    if "goto" in ss:
        ss.page = ss.pop("goto")
    st.radio("Go to", list(PAGES), key="page", label_visibility="collapsed")
    st.divider()
    watcher()
    st.divider()
    if st.button("⏻ Exit application", width="stretch"):
        dlg_confirm("Exit", ("A download session is running - it will be stopped. " if E.running else "")
                    + "Close TRACES Downloader?", "exit", {})

action_bar()
show_flash()
PAGES[ss.page]()
show_flash()

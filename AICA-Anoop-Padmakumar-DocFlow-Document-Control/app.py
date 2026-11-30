"""DocFlow Document Control - Streamlit front end.

Run:   streamlit run app.py          (or the packaged DocFlow.exe)
Data:  folder given by DOCFLOW_HOME (default ./docflow_data). First start creates sample data.
"""
from __future__ import annotations

import os
from datetime import date

import streamlit as st

from docflow import auth, compliance, demo, documents, engine, pdfs, reports, storage, workflow
from docflow.config import Config
from docflow.constants import (ARRIVAL_CHECKS, ATTACH_KINDS, DOC_TYPES, PAYMENT_LABELS, REJECTION_CATEGORIES,
                               STATE_LABELS)
from docflow.db import Ctx, DMSError, PermissionDenied, init_db, verify_audit_chain

st.set_page_config(page_title="DocFlow Document Control", page_icon=":material/lab_profile:", layout="wide")

CSS = """
<style>
.block-container{padding-top:2.2rem;max-width:1500px}
h1,h2,h3{letter-spacing:.2px}
.tile{border:1px solid #223039;border-radius:12px;padding:16px 18px;background:linear-gradient(160deg,#10222a,#0d1a20)}
.tile.warn{background:linear-gradient(160deg,#2a2112,#1d170d);border-color:#3a2f19}
.tile .k{font-size:.9rem;color:#9fb3bd}.tile .v{font-size:2.1rem;font-weight:700;margin-top:6px}
.chip{display:inline-block;padding:3px 10px;border-radius:999px;font-size:.78rem;margin:2px 4px 2px 0;border:1px solid #2b3a44;color:#b8c7cf}
.chip.done{background:#10332f;border-color:#1f6b60;color:#7ee0cf}
.chip.now{background:#12304a;border-color:#2f7fc0;color:#9fd0ff;font-weight:600}
.chip.bad{background:#40181c;border-color:#8a2f38;color:#ff9aa4}
.chip.skip{opacity:.45;text-decoration:line-through}
.pill{display:inline-block;padding:2px 10px;border-radius:8px;font-size:.8rem;background:#16303a;color:#9fe3d6}
.pill.bad{background:#40181c;color:#ff9aa4}.pill.ok{background:#10332f;color:#7ee0cf}
.muted{color:#8aa0ab;font-size:.9rem}
.card{border:1px solid #223039;border-radius:12px;padding:14px 18px;background:#0f1a20;margin-bottom:12px}
[data-testid=stSidebar]{border-right:1px solid #1d2a32}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ----------------------------------------------------------------------------------- start-up
@st.cache_resource(show_spinner=False)
def boot() -> Config:
    cfg = Config.load(os.environ.get("DOCFLOW_HOME") or "docflow_data")
    init_db(cfg)
    c = Ctx(cfg)
    if not c.q1("SELECT 1 FROM users LIMIT 1") and not os.environ.get("DOCFLOW_NO_DEMO"):
        demo.create_demo(cfg)                       # first start: sample users, scans and documents
    return cfg


cfg = boot()
if "ctx" not in st.session_state:
    st.session_state.ctx = Ctx(cfg)                 # one database connection per browser session
ctx: Ctx = st.session_state.ctx


def user() -> auth.User | None:
    uid = st.session_state.get("uid")
    return auth.get_user(ctx, uid) if uid else None


def money(x) -> str:
    try:
        return f"{float(x):,.3f}"
    except (TypeError, ValueError):
        return "-"


def run(fn, ok_msg: str | None = None, *a, **kw) -> bool:
    """Call an engine function; show its refusal message politely instead of a crash."""
    try:
        fn(*a, **kw)
    except (DMSError, PermissionDenied) as e:
        st.error(str(e))
        return False
    if ok_msg:
        st.session_state["flash"] = ok_msg
        st.rerun()
    return True


def goto(page: str, doc_id: int | None = None):
    st.session_state["goto"] = page
    if doc_id is not None:
        st.session_state["doc_id"] = doc_id
    st.rerun()


# ----------------------------------------------------------------------------------- login
def login_page():
    left, mid, right = st.columns([1, 1.2, 1])
    with mid:
        st.markdown("## :material/lab_profile: DocFlow")
        st.markdown('<span class="muted">Document control for supplier invoices and payment documents: '
                    'registration, checks, approvals by amount, payment tracking and an audit trail.</span>',
                    unsafe_allow_html=True)
        with st.form("login"):
            un = st.text_input("Username")
            pw = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in", type="primary", use_container_width=True):
                u = auth.authenticate(ctx, un, pw)
                if u:
                    st.session_state["uid"] = u.id
                    st.rerun()
                st.error("Wrong username or password, or the account is disabled.")
        if demo.is_demo_database(ctx):
            with st.expander("Demo mode: sign in as a sample user", expanded=True):
                rows = {f"{full}  ({', '.join(auth.ROLES[r] for r in roles)})": uname
                        for uname, full, div, roles, mgr in demo.DEMO_USERS}
                pick = st.selectbox("Sample user", list(rows))
                if st.button("Sign in as this user", use_container_width=True):
                    u = auth.authenticate(ctx, rows[pick], demo.DEMO_PASSWORD)
                    st.session_state["uid"] = u.id
                    st.rerun()
                st.caption(f"All sample users share the password  {demo.DEMO_PASSWORD}  (sample data only).")


# ----------------------------------------------------------------------------------- small UI parts
def tiles(items: list[tuple[str, int, bool]]):
    for col, (label, n, warn) in zip(st.columns(len(items)), items):
        col.markdown(f'<div class="tile {"warn" if warn else ""}"><div class="k">{label}</div>'
                     f'<div class="v">{n}</div></div>', unsafe_allow_html=True)


def doc_table(rows, key: str, extra: dict | None = None):
    """Show documents; clicking a row opens the document."""
    if not rows:
        st.info("Nothing here.")
        return
    data = []
    for r in rows:
        r = r["doc"] if isinstance(r, dict) and "doc" in r else r
        row = {"Serial": r["serial"], "Type": DOC_TYPES.get(r["doc_type"], r["doc_type"]),
               "Supplier / payee": r["supplier"], "Invoice / ref": r["invoice_number"] or "",
               "Division": r["division"] or "", "Amount": money(r["amount"]) if r["amount"] else "-"}
        data.append(row)
    if extra:
        for i, r in enumerate(rows):
            for k, fn in extra.items():
                data[i][k] = fn(r)
    ev = st.dataframe(data, hide_index=True, use_container_width=True, on_select="rerun",
                      selection_mode="single-row", key=key)
    sel = ev.selection.rows if ev and ev.selection else []
    if sel:
        r = rows[sel[0]]
        r = r["doc"] if isinstance(r, dict) and "doc" in r else r
        goto("Document", r["id"])
    st.caption("Click a row to open the document.")


def pipeline_html(d, root) -> str:
    wf = workflow.get_version(ctx, root["workflow_version_id"]) if root["workflow_version_id"] else None
    if not wf:
        return ""
    visits = {}
    for v in ctx.q("SELECT v.*, cu.full_name cname FROM step_visits v LEFT JOIN users cu ON cu.id=v.completed_by "
                   "WHERE v.document_id=? ORDER BY v.id", (root["id"],)):
        if v["step_key"] != "_rejected":
            visits[v["step_index"]] = v
    chips = []
    for i, s in enumerate(wf["steps"]):
        v = visits.get(i)
        st_ = ""
        if root["state"] == "completed" or (v and v["completed_at"] and v["outcome"] not in ("returned", "rejected")):
            st_ = "done"
        elif root["state"] == "rejected" and root["step_index"] == i:
            st_ = "bad"
        elif root["state"] == "in_workflow" and root["step_index"] == i:
            st_ = "now"
        if st_ == "" and not v and (not engine.step_applies(ctx, root, s) or s.get("kind") == "stores"):
            st_ = "skip"
        who = f" - {v['cname']}" if v and v["completed_at"] and v["cname"] else ""
        chips.append(f'<span class="chip {st_}">{s["name"]}{who}</span>')
    return "".join(chips)


# ----------------------------------------------------------------------------------- pages
def page_my_work(u):
    st.title("My work")
    queue = reports.my_queue(ctx, u)
    age = reports.ageing(ctx, u)
    old = sum(1 for q in queue if reports.age_days(ctx, q["doc"]["entered_at"]) > age["threshold"])
    if old:
        st.warning(f"{old} document(s) in your list have waited more than {age['threshold']} days.")
    st.markdown(f"**{len(queue)}** document(s) waiting for you.")
    doc_table(queue, "q_my", {
        "Step": lambda r: r["doc"]["step_name"],
        "Days here": lambda r: reports.age_days(ctx, r["doc"]["entered_at"]),
        "Acting for": lambda r: r["acting_for"].full_name if r["acting_for"] else ""})
    notes = reports.list_notifications(ctx, u, 6)
    if notes:
        with st.expander(f"Notifications ({reports.unread_count(ctx, u)} unread)"):
            for n in notes:
                st.write(f"- {ctx.fmt(n['ts'])}: {n['message']}")
            if st.button("Mark all as read"):
                reports.mark_read(ctx, u)
                st.rerun()


def page_register(u):
    st.title("Register a document")
    if not u.has("document_controller"):
        st.error("Only document control registers documents.")
        return
    divisions = [r["name"] for r in ctx.q("SELECT name FROM divisions WHERE business=1 ORDER BY name")]
    c1, c2 = st.columns(2)
    dt = c1.selectbox("Document type", list(DOC_TYPES), format_func=DOC_TYPES.get)
    supplier = c2.text_input("Supplier / payee")
    c1, c2, c3 = st.columns(3)
    inv = c1.text_input("Invoice / reference number")
    po = c2.text_input("PO number")
    division = c3.selectbox("Division", divisions)
    c1, c2, c3 = st.columns(3)
    ddate = c1.date_input("Document date", value=date.today())
    amount = c2.text_input("Amount (OMR)", placeholder="750.000")
    parent = c3.text_input("Invoice serial (credit notes only)")
    notes = st.text_input("Notes")
    f_main = st.file_uploader("Scanned document (PDF)", type=["pdf"])
    c1, c2 = st.columns(2)
    f_grn = c1.file_uploader("GRN scan (optional, skips the Stores step)", type=["pdf"])
    f_do = c2.file_uploader("Delivery order scan (optional)", type=["pdf"])
    st.markdown("**Desk checks**")
    checks = [x for x in ARRIVAL_CHECKS[dt] if st.checkbox(x, key=f"chk_{dt}_{x}")]
    dup = st.checkbox("Register even if it looks like a duplicate")
    c1, c2 = st.columns([1, 4])
    if c1.button("Register", type="primary"):
        if not f_main:
            st.error("Choose the scanned PDF first.")
            return
        extras = [(k, f.name, f.getvalue()) for k, f in (("grn", f_grn), ("do", f_do)) if f]
        try:
            did = documents.register(
                ctx, u, doc_type=dt, supplier=supplier, file_name=f_main.name, file_bytes=f_main.getvalue(),
                checks_ok=checks, division=division, po_number=po, invoice_number=inv, doc_date=ddate.isoformat(),
                amount=amount, notes=notes, parent_serial=parent or None, extra_files=extras, confirm_duplicate=dup)
        except (DMSError, PermissionDenied) as e:
            st.error(str(e))
            return
        st.session_state["flash"] = f"Registered as {engine.get_doc(ctx, did)['serial']}."
        goto("Document", did)
    if c2.button("Refuse at the desk (no serial used)"):
        run(documents.log_refusal, "Refusal recorded.", ctx, u, dt, supplier, "Not met: " + "; ".join(
            x for x in ARRIVAL_CHECKS[dt] if x not in checks))


def page_search(u):
    st.title("Search")
    c = st.columns(4)
    q = c[0].text_input("Anything (serial, supplier, invoice, PO, GRN, voucher)")
    supplier = c[1].text_input("Supplier")
    number = c[2].text_input("Invoice number")
    division = c[3].selectbox("Division", [""] + [r["name"] for r in ctx.q("SELECT name FROM divisions ORDER BY name")])
    c = st.columns(3)
    status = c[0].selectbox("Status", ["", "unpaid", "in_workflow", "rejected", "completed", "closed"])
    dtype = c[1].selectbox("Type", [""] + list(DOC_TYPES), format_func=lambda x: DOC_TYPES.get(x, "All"))
    po = c[2].text_input("PO number")
    rows = reports.search(ctx, u, q=q, supplier=supplier, number=number, division=division, status=status,
                          doc_type=dtype, po=po, limit=100)
    doc_table(rows, "q_search", {"Status": lambda r: STATE_LABELS.get(r["root_state"], r["root_state"]),
                                 "Where": lambda r: r["step_name"] or ""})


def page_board(u):
    st.title("Status board")
    st.caption("What is open, and exactly where it is and with whom. You see your own division's documents and those you handled.")
    b = reports.board(ctx, u)
    s = b["stats"]
    tiles([("Open in workflow", s["open"], False), ("Rejected awaiting resolution", s["rejected"], True),
           ("Not yet paid", s["unpaid"], True), ("Completed", s["completed"], False)])
    st.subheader("Where documents are now")
    if not b["groups"]:
        st.info("No open documents.")
    for i, g in enumerate(b["groups"]):
        with st.container(border=True):
            st.markdown(f"**{g['step']}** &nbsp; <span class='pill'>with {g['holder']}</span> "
                        f"<span class='pill'>{len(g['items'])} document(s)</span> "
                        f"<span class='pill'>oldest {g['oldest']} day(s)</span>", unsafe_allow_html=True)
            doc_table(g["items"], f"q_board{i}", {"Taken / assigned": lambda r: r["who"] or "-",
                                                  "Days here": lambda r: r["days"]})


def page_ageing(u):
    st.title("Ageing")
    days = st.number_input("Show documents waiting more than (days)", 0, 60, int(ctx.setting("ageing_days")))
    a = reports.ageing(ctx, u, int(days))
    tiles([("Documents over the limit", a["total"], a["total"] > 0)])
    for title, grp in (("By person", a["by_person"]), ("By position", a["by_position"])):
        st.subheader(title)
        for k, items in grp.items():
            with st.expander(f"{k}  ({len(items)})"):
                doc_table(items, f"q_age_{title}_{k}", {"Days": lambda r: r["days"], "Step": lambda r: r["position"]})


def page_unpaid(u):
    st.title("Unpaid")
    rows = reports.search(ctx, u, status="unpaid", limit=1000)
    st.markdown(f"**{len(rows)}** document(s) not yet paid.")
    doc_table(rows, "q_unpaid", {"Payment": lambda r: PAYMENT_LABELS.get(r["payment_status"], r["payment_status"] or "-"),
                                 "Where": lambda r: r["step_name"] or ""})


def page_history(u):
    st.title("History")
    c = st.columns(2)
    days = c[0].selectbox("Period", [30, 90, 180, 365], index=1, format_func=lambda x: f"last {x} days")
    q = c[1].text_input("Filter")
    rows = reports.history(ctx, u, days, q)
    doc_table(rows, "q_hist", {"Last activity": lambda r: ctx.fmt(r["last_ts"]),
                               "My last action": lambda r: (r["last_action"] or "").replace("_", " ")})


def page_workflows(u):
    st.title("Workflows and approval limits")
    can_edit = u.has(*auth.WORKFLOW_ADMINS)
    wfs = workflow.list_workflows(ctx)
    wf = st.selectbox("Workflow", wfs, format_func=lambda w: f"{w['name']}  (version {w['version_no']})")
    steps = [dict(s) for s in wf["steps"]]
    st.markdown("Each step can be limited to an amount band: **above** the first figure and **up to** the second. "
                "Leave both empty for a step that applies to every amount. A document keeps the workflow version it started with.")
    new = []
    for i, s in enumerate(steps):
        c = st.columns([3, 2, 1.2, 1.2])
        c[0].markdown(f"**{i + 1}. {s['name']}**")
        c[1].markdown(f"<span class='muted'>{auth.ROLES.get(s['role'], s['role'])}</span>", unsafe_allow_html=True)
        lo = c[2].text_input("Above", s.get("amount_from") or "", key=f"lo{i}", disabled=not can_edit,
                             label_visibility="collapsed", placeholder="above")
        hi = c[3].text_input("Up to", s.get("amount_to") or "", key=f"hi{i}", disabled=not can_edit,
                             label_visibility="collapsed", placeholder="up to")
        new.append(dict(s, amount_from=lo.strip() or None, amount_to=hi.strip() or None))
    try:
        bands = workflow.amount_bands(workflow.validate_steps(new))
    except DMSError as e:
        bands = []
        st.error(str(e))
    if bands:
        st.subheader("Approval matrix (preview)")
        st.markdown("| Invoice amount (OMR) | Steps that apply |\n|---|---|\n" + "\n".join(
            f"| {b['label']} | " + " &rarr; ".join(b["steps"]) + " |" for b in bands))
    if can_edit and st.button("Save as a new version", type="primary"):
        run(workflow.save_workflow, "Saved. New documents use the new version; open ones keep theirs.",
            ctx, u, wf["id"], wf["name"], wf["doc_types"], new, "limits changed in the app")
    elif not can_edit:
        st.caption("Only the finance head or administrator can change workflows.")


def page_integrity(u):
    st.title("Audit trail")
    ok, bad, n = verify_audit_chain(ctx)
    if ok:
        st.success(f"{n} audit entries checked: the hash chain is intact (nothing edited or removed).")
    else:
        st.error(f"Tampering detected at entry {bad}.")
    rows = ctx.q("SELECT ts, username, action, serial, detail FROM audit_log ORDER BY id DESC LIMIT 200") \
        if u.has(*auth.FULL_VISIBILITY, "admin") else []
    st.dataframe([dict(r) for r in rows], hide_index=True, use_container_width=True)


# ----------------------------------------------------------------------------------- document page
def page_document(u):
    did = st.session_state.get("doc_id")
    if not did:
        st.info("Open a document from any list.")
        return
    try:
        d = engine.get_doc(ctx, did)
        if not workflow.can_view(ctx, u, did):
            st.error("This document is outside your visibility.")
            return
    except DMSError as e:
        st.error(str(e))
        return
    root = engine.root_doc(ctx, did)
    visit = engine.open_visit(ctx, root)
    step = engine.current_step(ctx, root)
    can_act = bool(visit) and workflow.acting_info(ctx, u, visit)[0]
    st.title(d["serial"])
    st.markdown(f"**{d['supplier']}** &nbsp; <span class='pill {'bad' if root['state']=='rejected' else 'ok' if root['state']=='completed' else ''}'>"
                f"{STATE_LABELS.get(root['state'], root['state'])}</span>", unsafe_allow_html=True)
    st.markdown(pipeline_html(d, root), unsafe_allow_html=True)
    if visit:
        st.caption(f"Now: {visit['step_name']}  |  {reports.age_days(ctx, visit['entered_at'])} day(s) at this step")
    tab_names = ["Details", "Action", "Files", "History"]
    t_det, t_act, t_files, t_hist = st.tabs(tab_names)

    with t_det:
        c = st.columns(3)
        items = [("Type", DOC_TYPES.get(d["doc_type"])), ("Division", d["division"]), ("Date", d["doc_date"]),
                 ("Invoice / ref", d["invoice_number"]), ("PO number", d["po_number"]), ("Amount (OMR)", money(d["amount"]) if d["amount"] else "-"),
                 ("GRN number", d["grn_number"]), ("GRN amount", money(d["grn_amount"]) if d["grn_amount"] else "-"),
                 ("Payment status", PAYMENT_LABELS.get(d["payment_status"], d["payment_status"] or "-")),
                 ("Booking ref", d["booking_ref"]), ("Cheque No / Bank Trf Reference", d["voucher_number"]), ("Paid on", d["paid_date"])]
        for i, (k, v) in enumerate(items):
            c[i % 3].markdown(f"<div class='muted'>{k}</div><div>{v or '-'}</div>", unsafe_allow_html=True)
        var = engine.grn_variance(root)
        if var:
            st.warning(f"Invoice and GRN amounts differ by {abs(var):.3f}.")
        wf = workflow.get_version(ctx, root["workflow_version_id"]) if root["workflow_version_id"] else None
        if wf and root["amount"]:
            st.caption("Approval route for this amount: " + "  >  ".join(
                s["name"] for s in wf["steps"] if engine.step_applies(ctx, root, s)))
        for m in engine.package_members(ctx, root["id"]):
            st.markdown(f"Credit note attached: **{m['serial']}**  {money(m['amount'])}")
        if u.has("document_controller"):
            pdf = pdfs.build_working_copy(ctx, did) if d["deletion_status"] != "disposed" else None
            if pdf:
                st.download_button("Download working copy (PDF with record pages)", pdf, f"{d['serial']}-working.pdf",
                                   "application/pdf")
            st.caption("Label QR code")
            st.markdown(pdfs.qr_svg(d["serial"], 3), unsafe_allow_html=True)

    with t_act:
        if root["state"] == "completed":
            st.success("This document is complete.")
        elif not can_act:
            holder = visit["step_name"] if visit else "nobody"
            st.info(f"You cannot act on this step. It waits at: {holder}.")
        elif root["state"] == "rejected":
            action_rejected(u, root)
        else:
            action_step(u, root, step)

    with t_files:
        rid = [root["id"]] + [m["id"] for m in engine.package_members(ctx, root["id"])]
        atts = ctx.q(f"SELECT a.*, d.serial FROM attachments a JOIN documents d ON d.id=a.document_id "
                     f"WHERE a.document_id IN ({','.join('?' * len(rid))}) ORDER BY a.id", rid)
        for a in atts:
            ok = storage.sha256_of(cfg, a["rel_path"]) == a["sha256"]
            c = st.columns([4, 2, 1])
            c[0].markdown(f"**{ATTACH_KINDS.get(a['kind'], a['kind'] or 'Master scan')}** - {a['filename']}  ({a['serial']})")
            c[1].markdown("<span class='pill ok'>integrity OK</span>" if ok else "<span class='pill bad'>CHANGED</span>",
                          unsafe_allow_html=True)
            try:
                c[2].download_button("Download", storage.read(cfg, a["rel_path"]), a["filename"], "application/pdf",
                                     key=f"dl{a['id']}")
            except Exception:
                c[2].write("missing")

    with t_hist:
        rows = ctx.q("SELECT ts, username, action, detail FROM audit_log WHERE document_id IN "
                     f"({','.join('?' * len(rid))}) ORDER BY id DESC", rid)
        st.dataframe([{"When": ctx.fmt(r["ts"]), "Who": r["username"], "What": r["action"].replace("_", " "),
                       "Detail": r["detail"]} for r in rows], hide_index=True, use_container_width=True)


def action_step(u, root, step):
    did = root["id"]
    if step is None:
        st.info("No open step.")
        return
    st.subheader(step["name"])
    kind = step["kind"]
    if kind == "payment":
        c = st.columns(2)
        opts = step.get("payment_options", [])
        new = c[0].selectbox("Payment status", opts, format_func=lambda x: PAYMENT_LABELS.get(x, x),
                             index=opts.index(root["payment_status"]) if root["payment_status"] in opts else 0)
        if c[0].button("Update status"):
            run(engine.set_payment_status, "Payment status updated.", ctx, u, did, new)
        st.markdown("**Mark as paid**")
        v = st.text_input("Cheque No / Bank Trf Reference", key="pv")
        pdte = st.date_input("Payment date", value=date.today(), key="pd")
        if st.button("Mark paid", type="primary", disabled=not v.strip()):
            run(engine.mark_paid, "Marked paid. The document is complete.", ctx, u, did, v, pdte.isoformat())
    else:
        if kind == "stores":
            st.markdown("Attach the **GRN scan** first (ticking is not enough).")
            f = st.file_uploader("GRN scan (PDF)", type=["pdf"], key=f"grnup{did}")
            if f and st.button("Attach scan"):
                run(documents.attach, "Scan attached.", ctx, u, did, "grn", f.name, f.getvalue())
            st.caption("GRN scan attached." if engine.has_grn(ctx, did) else "No GRN scan attached yet.")
        form = {}
        with st.form(f"act{did}"):
            ticks = set()
            for item in engine.full_checklist(ctx, root, step):
                if st.checkbox(engine.clean_label(item) + ("  (optional)" if engine.is_optional(item) else ""), key=f"t{did}{item}"):
                    ticks.add(item)
            if kind == "stores":
                c = st.columns(3)
                form["grn_number"] = c[0].text_input("GRN number")
                form["grn_date"] = c[1].text_input("GRN date (YYYY-MM-DD)")
                form["grn_amount"] = c[2].text_input("GRN total amount")
            if step.get("require_attachment") == "grn":
                var = engine.grn_variance(root)
                if var:
                    st.warning(f"Invoice and GRN amounts differ by {abs(var):.3f}. Return the document, or record why it is accepted.")
                    form["variance_note"] = st.text_input("Reason the difference is accepted")
            if kind == "booking":
                opts = step.get("payment_options", [])
                form["payment_route"] = st.selectbox("How will it be paid?", opts, format_func=lambda x: PAYMENT_LABELS.get(x, x.replace("_", " ").title()))
                form["booking_ref"] = st.text_input("Booking reference (optional)")
                form["voucher_number"] = st.text_input("Cheque No / Bank Trf Reference (needed if already paid)")
                form["paid_date"] = st.text_input("Payment date, YYYY-MM-DD (needed if already paid)")
            if st.form_submit_button("Complete this step", type="primary"):
                run(engine.act, "Step completed. The document has moved on.", ctx, u, did, ticks, form)
    if step.get("can_reject") or kind not in ("payment",):
        c1, c2 = st.columns(2)
        with c1.expander("Return to an earlier person"):
            targets = engine.return_targets(ctx, root)
            if targets:
                t = st.selectbox("Return to", targets, format_func=lambda x: x["label"], key="rt")
                why = st.text_area("Reason (mandatory)", key="rr")
                if st.button("Return", key="rbtn"):
                    run(engine.send_back, "Returned with your reason.", ctx, u, did, t["value"], why)
            else:
                st.caption("Nobody earlier to return it to.")
        if step.get("can_reject"):
            with c2.expander("Reject this document"):
                cat = st.selectbox("Category", REJECTION_CATEGORIES, key="rc")
                route = st.selectbox("Who resolves it?", list(engine.ROUTES), format_func=lambda k: engine.ROUTES[k][1], key="rro")
                why = st.text_area("Reason (mandatory)", key="rrw")
                if st.button("Reject", key="rjb"):
                    run(engine.reject, "Rejected and routed.", ctx, u, did, cat, why, route)


def action_rejected(u, root):
    did = root["id"]
    st.subheader("This document was rejected")
    for r in ctx.q("SELECT r.*, x.full_name FROM rejections r JOIN users x ON x.id=r.rejected_by WHERE r.document_id=? "
                   "ORDER BY r.id DESC LIMIT 1", (did,)):
        st.markdown(f"**{r['category']}** by {r['full_name']}: {r['reason']}")
    c = st.columns(3)
    with c[0].container(border=True):
        note = st.text_area("How it was resolved", key="rs")
        if st.button("Resubmit into the workflow", key="rsb"):
            run(engine.resubmit, "Resubmitted.", ctx, u, did, note)
    with c[1].container(border=True):
        why = st.text_area("Why close it", key="cl")
        if st.button("Close (will not be paid)", key="clb"):
            run(engine.close_rejected, "Closed.", ctx, u, did, why)
    with c[2].container(border=True):
        route = st.selectbox("Pass to", list(engine.ROUTES), format_func=lambda k: engine.ROUTES[k][1], key="ra")
        n = st.text_input("Note", key="rn")
        if st.button("Reassign", key="rab"):
            run(engine.reassign_rejected, "Reassigned.", ctx, u, did, route, None, n)


# ----------------------------------------------------------------------------------- shell
PAGES = {"My work": page_my_work, "Register document": page_register, "Search": page_search,
         "Status board": page_board, "Ageing": page_ageing, "Unpaid": page_unpaid, "History": page_history,
         "Workflows": page_workflows, "Audit trail": page_integrity, "Document": page_document}


def main():
    u = user()
    if not u:
        login_page()
        return
    if "goto" in st.session_state:
        st.session_state["nav"] = st.session_state.pop("goto")
    nav = [p for p in PAGES if p != "Document" and (p != "Register document" or u.has("document_controller"))]
    if st.session_state.get("doc_id"):
        nav.insert(1, "Document")
    if st.session_state.get("nav") not in nav:
        st.session_state["nav"] = "My work"
    with st.sidebar:
        st.markdown("### :material/lab_profile: DocFlow")
        st.caption("Document control")
        st.markdown(f"**{u.full_name}**  \n<span class='muted'>{', '.join(auth.ROLES[r] for r in sorted(u.roles))}</span>",
                    unsafe_allow_html=True)
        st.radio("Menu", nav, key="nav", label_visibility="collapsed")
        if st.button("Sign out", use_container_width=True):
            for k in list(st.session_state):
                if k != "ctx":
                    del st.session_state[k]
            st.rerun()
        st.caption("AICA Level 2 capstone  |  Build: v1.0")
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))
    PAGES[st.session_state["nav"]](u)


main()

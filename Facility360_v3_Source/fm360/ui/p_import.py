"""Import Data page: upload, validate, quarantine, commit; add a client site; history."""
import pandas as pd
import streamlit as st

from fm import geo, store
from ui import common as C

LABEL = {k: v["label"] for k, v in store.KINDS.items()}


def import_data():
    conn = C.conn()
    C.header("Import Data", "Upload the month's files. The system recognises each file, checks every row, rejects what is wrong (with the reason) and loads the rest")
    t1, t2, t3 = st.tabs(["Upload files", "Add a client site", "History"])
    with t1:
        src = st.radio("Source", ["Upload a file", "Use a demo test file"], horizontal=True, key="imp_src")
        files = []
        if src == "Upload a file":
            up = st.file_uploader("CSV or Excel (multi-sheet Excel supported)", type=["csv", "xlsx"], accept_multiple_files=True, key="imp_up")
            files = [(u.name, u.getvalue()) for u in up or []]
        else:
            demo = sorted(p for p in store.TEST.glob("*") if p.suffix in (".csv", ".xlsx"))
            pick = st.selectbox("Demo file (December 2026)", [p.name for p in demo], key="imp_demo", help="Suggested order is in README_test_files.md: start with the file containing errors")
            p = next(x for x in demo if x.name == pick)
            files = [(p.name, p.read_bytes())]
            st.download_button("Download this file", p.read_bytes(), p.name, key="imp_dl")
        with st.expander("Blank templates"):
            cols = st.columns(len(store.KINDS))
            for c, k in zip(cols, store.KINDS):
                c.download_button(LABEL[k], store.template(k).to_csv(index=False).encode(), f"template_{k}.csv", "text/csv", key=f"tpl_{k}")
        if not files:
            return
        state = st.session_state.setdefault("imp_state", {})
        if st.button("Validate", type="primary", key="imp_val"):
            items = []
            for name, data in files:
                try:
                    sheets = store.read_upload(name, data)
                except Exception as e:
                    st.error(f"{name}: cannot be read ({e})")
                    continue
                for s, df in sheets.items():
                    items.append(dict(file=name, sheet=s, kind=store.detect_kind(name, s, df), raw=df))
            state["items"], state["results"], state["done"] = items, {}, {}
        items = state.get("items")
        if not items:
            return
        ok_any = False
        for i, it in enumerate(items):
            with st.container(border=True):
                st.markdown(f"**{it['file']}**" + (f" › {it['sheet']}" if it["sheet"] != "csv" else ""))
                opts = ["(unrecognised)"] + list(LABEL)
                k = it["kind"] or "(unrecognised)"
                sel = st.selectbox("Detected as", opts, index=opts.index(k), format_func=lambda x: LABEL.get(x, x), key=f"imp_k{i}")
                if sel == "(unrecognised)":
                    st.warning("Cannot identify this file - choose its type.")
                    continue
                res = store.prepare(conn, sel, it["raw"])
                state["results"][i] = (sel, res)
                if res["missing"]:
                    st.error("Missing required columns: " + ", ".join(res["missing"]))
                    continue
                m = st.columns(5)
                m[0].metric("Rows read", res["rows_read"]); m[1].metric("Ready to load", len(res["clean"]))
                m[2].metric("Rejected", len(res["rejected"])); m[3].metric("Already present", res["skipped"]); m[4].metric("Updated records", res["updated_rows"])
                if res["issues"]:
                    st.error(f"{len(res['issues'])} problem(s) found - these rows are NOT loaded:")
                    st.dataframe(pd.DataFrame(res["issues"]), hide_index=True, width="stretch", height=180)
                    st.download_button("Download rejected rows", res["rejected"].to_csv(index=False).encode(), f"rejected_{sel}.csv", key=f"imp_rj{i}")
                if len(res["clean"]):
                    ok_any = True
                    with st.expander("Preview clean rows"):
                        st.dataframe(res["clean"].head(12), hide_index=True, width="stretch")
                if i in state.get("done", {}):
                    st.success(f"Loaded {state['done'][i]:,} row(s).")
        if ok_any and st.button("Load all validated data", type="primary", key="imp_commit"):
            total = 0
            for i, it in enumerate(items):
                if i in state["results"]:
                    sel, res = state["results"][i]
                    if not res["missing"] and len(res["clean"]):
                        n = store.commit(conn, res, it["file"])
                        state["done"][i] = n
                        total += n
            C.touch()
            st.success(f"Loaded {total:,} rows. Every tab now reflects the new data - pick the new month in the sidebar.")
            st.rerun()
    with t2:
        st.caption("Add a new client site. It appears straight away on the Goa map (blue square) and joins the dashboards as soon as its first attendance and financials are loaded.")
        with st.form("add_site", clear_on_submit=True):
            a, b, c = st.columns(3)
            name = a.text_input("Client / site name *")
            ind = b.selectbox("Industry", ["Hospitality", "Healthcare", "Manufacturing", "Corporate/IT", "Retail", "Residential", "Education"])
            loc = c.selectbox("Locality (Goa) *", sorted(geo.LOCALITIES))
            d, e, f = st.columns(3)
            hc = d.number_input("Contracted headcount", 1, 500, 20)
            rate = e.number_input("Rate per head per month (₹)", 10000, 100000, 29000, step=500)
            fixed = f.number_input("Fixed monthly fee (₹)", 0, 2000000, 40000, step=5000)
            if st.form_submit_button("Add client site", type="primary"):
                if not name.strip():
                    st.error("Name is required.")
                else:
                    sid = store.add_site(conn, name.strip(), ind, loc, hc, rate, fixed)
                    C.touch()
                    st.success(f"{sid} added at {loc}. Monthly contract value ₹{hc * rate + fixed:,.0f}. See it on the Goa Site Map.")
    with t3:
        h = store.history(conn)
        st.dataframe(h, hide_index=True, width="stretch") if len(h) else st.info("No imports yet in this session.")

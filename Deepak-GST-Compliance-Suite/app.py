import pandas as pd
import streamlit as st
import ai, checks, mapping, recon, report, scope, store

st.set_page_config(page_title="GST Compliance Suite", page_icon="📑", layout="wide")
st.title("📑 GST Compliance Suite for CAs")
st.caption("Prepared by **Ahuja Deepak & Associates**  ·  GSTR-2B reconciliation, sanity checks and vendor follow-up")
st.warning("Use dummy data only. Do not upload confidential client data to any AI tool.")

FIRM_NAME = "Ahuja Deepak & Associates"      # fixed - change it here in the code, not on screen
firm = FIRM_NAME

with st.sidebar:
    st.markdown(
        f"""<div style="background:linear-gradient(135deg,#1F3864 0%,#1B7F8C 100%);border-radius:12px;padding:16px 14px;margin-bottom:10px;
        box-shadow:0 2px 8px rgba(31,56,100,.25);text-align:center">
        <div style="font-size:11px;letter-spacing:2px;color:#BFD6EA;font-weight:600">CHARTERED ACCOUNTANTS</div>
        <div style="font-size:19px;font-weight:700;color:#FFFFFF;line-height:1.25;margin-top:4px">{FIRM_NAME}</div>
        <div style="height:2px;width:40px;background:#7FD1DB;margin:9px auto 7px;border-radius:2px"></div>
        <div style="font-size:12px;color:#DCE6F2">GST Compliance Suite</div></div>""", unsafe_allow_html=True)
    st.header("Settings")

    st.subheader("Client")
    names = store.list_clients()
    NONE_, NEW_ = "(no client - session only)", "➕ New client"
    if "_pending_client" in st.session_state:                      # set BEFORE the widget is created
        st.session_state["client_choice"] = st.session_state.pop("_pending_client")
    if "client_choice" not in st.session_state:                    # reopen with the client used last time
        try:
            _last = (store.ROOT / "_last_client.txt").read_text(encoding="utf-8").strip()
            if _last in names: st.session_state["client_choice"] = _last
        except Exception:
            pass
    choice = st.selectbox("Client", [NONE_, *names, NEW_], key="client_choice",
                          help="Pick a client to save and reuse their data. 'Session only' keeps nothing on disk.")
    active = choice if choice in names else None
    if active:
        try:
            store.ROOT.mkdir(parents=True, exist_ok=True); (store.ROOT / "_last_client.txt").write_text(active, encoding="utf-8")
        except Exception:
            pass
    info = store.load_client(active) if active else None

    def _check_gstins(text):
        gl = store.parse_gstins(text)
        bad = [g for g in gl if not recon.GSTIN_RE.match(g)]
        return gl, bad

    if choice == NEW_:
        nn = st.text_input("New client name", key="nc_name")
        ng = st.text_area("Client GSTIN(s)", key="nc_g", help="One or more registrations, separated by comma or new line.")
        if st.button("Create client", type="primary"):
            gl, bad = _check_gstins(ng)
            if not nn.strip(): st.error("Enter a client name.")
            elif nn.strip() in names: st.error("A client with this name already exists.")
            elif bad: st.error(f"Invalid GSTIN: {', '.join(bad)}")
            else:
                store.save_client(nn.strip(), gl); st.session_state["_pending_client"] = nn.strip(); st.rerun()
    elif active:
        eg = st.text_area("Client GSTIN(s)", "\n".join(info["gstins"]), key=f"eg_{active}", height=90,
                          help="All registrations of this client. Separate by comma or new line.")
        if st.button("Save GSTINs"):
            gl, bad = _check_gstins(eg)
            if bad: st.error(f"Invalid GSTIN: {', '.join(bad)}")
            else: store.save_client(active, gl, info.get("notes", "")); st.success("Saved."); st.rerun()
        with st.expander("Delete this client"):
            st.caption("Removes the client and ALL their saved data from this computer.")
            if st.checkbox("I understand - delete permanently", key=f"del_{active}") and st.button("Delete client"):
                store.delete_client(active); st.session_state["_pending_client"] = NONE_; st.rerun()
        st.caption(f"Saved on this computer in: {store.ROOT}")
    client_input = st.text_input("Client name (for reports)", "Sample Client Pvt Ltd (Dummy)") if not active else active
    client = active or client_input
    period = ""

    st.subheader("Reconciliation rules")
    client_state = st.text_input("Fallback state code", "", max_chars=2,
                                 help="Normally the state is read from the client's GSTIN. Used only when the GSTIN is unknown (07 = Delhi, 27 = Maharashtra...). Leave blank to skip the CGST/SGST vs IGST check.")
    tol = st.number_input("Tax tolerance (Rs)", 0.0, 100.0, 1.0, 0.5, help="Differences up to this amount are treated as a match.")
    strict = st.checkbox("Strict GSTIN checksum", False, help="Also verify the GSTIN's 15th check character. Leave off for dummy GSTINs.")
    st.subheader("AI (optional)")
    api_key = st.text_input("Gemini API key (optional)", type="password",
                            help="Free key from aistudio.google.com. Needed only for Invoice Reader and message polishing.")
    model = st.text_input("Gemini model", ai.DEFAULT_MODEL,
                          help="If Google renames/retires a model, type the new name here. The app also auto-tries other flash models.")

tab1, tab2, tab3, tab4 = st.tabs(["1. Reconciliation", "2. Vendor Risk & Follow-up", "3. Invoice Reader (AI Vision)", "4. Reports"])

with tab1:
    st.markdown("##### 1 · Data")
    c1, c2 = st.columns(2)
    f_books = c1.file_uploader("Purchase Register (Excel) - any format", type=["xlsx"])
    f_2b = c2.file_uploader("GSTR-2B (Excel)", type=["xlsx"])
    g1, g2 = st.columns([2, 3])
    default_gstin = g1.text_input("GSTIN of these files", value=(info["gstins"][0] if info and info["gstins"] else ""),
                                  key=f"dg_{active}", placeholder="15-character GSTIN",
                                  help="Your client's GSTIN. Used for files WITHOUT a 'Recipient GSTIN' column. If your files have that column, many GSTINs are handled at once.")
    dg = default_gstin.strip().upper()
    if dg and not recon.GSTIN_RE.match(dg):
        g2.warning("That does not look like a valid 15-character GSTIN. Reconciliation will still run.")
    else:
        g2.caption("Files with a **Recipient GSTIN** column can hold several GSTINs - reconcile one, some or all at once below.")

    def _load(f):
        raw = pd.read_excel(f)
        miss = [c for c in recon.REQUIRED if c not in [str(x).strip() for x in raw.columns]]
        if miss: raise ValueError(f"{f.name}: missing columns {', '.join(miss)}")
        return scope.prepare(raw, dg)

    def _load_books(f):
        """Purchase register in our standard layout, or any other layout via a column-mapping template."""
        f.seek(0)
        xl = pd.ExcelFile(f)
        std_ok = all(c in [str(x).strip() for x in pd.read_excel(xl, sheet_name=0, nrows=0).columns] for c in recon.REQUIRED)
        tpls = mapping.load_templates()
        STD, NEW = "Standard format (this app's template)", "➕ My file has a different format - map columns"
        choices = [STD] + [f"Template: {n}" for n in tpls] + [NEW]
        default = 0 if std_ok else len(choices) - 1
        with st.container(border=True):
            fmt = st.selectbox("Purchase register format", choices, index=default, key=f"fmt_{f.name}_{f.size}",
                               help="GSTR-2B always has the GST-portal format. Your purchase register can be in any layout - map its columns once and save it as a template.")
            if fmt == STD:
                if not std_ok:
                    raise ValueError(f"{f.name} is not in the standard layout. Choose a template or map its columns.")
                return scope.prepare(pd.read_excel(xl, sheet_name=0), dg)
            if fmt in choices[1:-1]:
                name = fmt[len("Template: "):]; t = tpls[name]
                raw = pd.read_excel(xl, sheet_name=t.get("sheet", 0) if t.get("sheet") in xl.sheet_names else 0, header=t["header_row"] - 1)
                if st.button("🗑 Delete this template", key=f"dt_{name}"):
                    mapping.delete_template(name); st.rerun()
                out = mapping.split_total(mapping.apply(raw, t["map"]), dg)
                return scope.prepare(out, dg)
            # --- new mapping
            m1, m2 = st.columns(2)
            sheet = m1.selectbox("Sheet", xl.sheet_names, key=f"sh_{f.name}") if len(xl.sheet_names) > 1 else xl.sheet_names[0]
            hdr = int(m2.number_input("Heading row number", 1, 50, 1, key=f"hr_{f.name}", help="The Excel row that holds the column headings. Rows above it (company name, report title) are skipped."))
            raw = pd.read_excel(xl, sheet_name=sheet, header=hdr - 1)
            raw = raw.loc[:, ~raw.columns.astype(str).str.startswith("Unnamed")]
            guessed = mapping.guess(raw.columns); opts = [mapping.NONE] + [str(c) for c in raw.columns]
            st.caption("Tell the app which column of YOUR file holds each item. It has made a best guess - check it.")
            mp = {}; cols = st.columns(3)
            for i, fld in enumerate(mapping.FIELDS):
                dv = guessed.get(fld, mapping.NONE)
                mp[fld] = cols[i % 3].selectbox(fld + (" *" if fld in mapping.NEEDED else ""), opts, index=opts.index(dv) if dv in opts else 0,
                                                 key=f"mp_{fld}_{f.name}_{hdr}_{sheet}", help=mapping.HELP[fld])
            miss = mapping.missing(mp)
            if miss:
                raise ValueError("Map the required (*) columns: " + ", ".join(miss))
            out = mapping.split_total(mapping.apply(raw, mp), dg)
            st.success(f"Read {len(out)} purchase invoices using this mapping.")
            if mp.get("IGST") == mapping.NONE and mp.get("CGST") == mapping.NONE and mp.get("SGST") == mapping.NONE and mp.get(mapping.TOTAL) == mapping.NONE:
                st.warning("No tax columns are mapped - tax will be treated as 0.")
            with st.expander("Preview (first 5 rows)"):
                st.dataframe(out.head(), hide_index=True, use_container_width=True)
            t1, t2 = st.columns([3, 1])
            tname = t1.text_input("Save this mapping as a template (e.g. 'Tally export')", key=f"tn_{f.name}")
            if t2.button("Save template", key=f"ts_{f.name}") and tname.strip():
                mapping.save_template(tname, mp, hdr); st.success(f"Saved. Next time choose 'Template: {tname.strip()}'."); st.rerun()
            return scope.prepare(out, dg)

    up_b = up_g = None
    try:
        if f_books: up_b = _load_books(f_books)
    except Exception as e:
        st.error(f"Purchase register: {e}")
    try:
        if f_2b: up_g = _load(f_2b)
    except Exception as e:
        st.error(f"GSTR-2B: {e}")
    extra = st.session_state.get("extra_rows")
    extra_p = scope.prepare(extra, dg) if extra is not None and len(extra) else None

    # --- saved client data
    saved_b = saved_g = pd.DataFrame()
    use_saved = False
    if active:
        saved_b, saved_g = store.load_ledger(active)
        if len(saved_b) or len(saved_g):
            dd = pd.concat([saved_b.get("Invoice Date", pd.Series(dtype="datetime64[ns]")), saved_g.get("Invoice Date", pd.Series(dtype="datetime64[ns]"))]).dropna()
            span = f" ({dd.min():%d %b %Y} to {dd.max():%d %b %Y})" if len(dd) else ""
            sc1, sc2 = st.columns([3, 2])
            sc1.info(f"💾 Saved for **{active}**: {len(saved_b)} purchase invoices, {len(saved_g)} GSTR-2B invoices{span}")
            use_saved = sc2.checkbox("Include saved data", True, key=f"us_{active}")
        if (up_b is not None) or (up_g is not None):
            if st.button("💾 Save uploaded files to this client", help="Adds to the client's saved data. The same invoice is updated, not duplicated."):
                stt = store.append_ledger(active, up_b, up_g)
                st.session_state["flash_save"] = "Saved - " + "; ".join(f"{('Purchase register' if k == 'books' else 'GSTR-2B')}: {v['new']} new, {v['uploaded'] - v['new']} updated/unchanged (total {v['total_saved']})" for k, v in stt.items())
                st.rerun()
        if st.session_state.get("flash_save"):
            st.success(st.session_state.pop("flash_save"))
        if len(saved_b) or len(saved_g):
            with st.expander("Manage saved data"):
                st.caption("Upload newer files any time and save them - saved data accumulates, so you can reconcile any month or year later without re-uploading.")
                cc = st.columns(3)
                sure = st.checkbox("Yes, delete the selected saved data", key=f"sd_{active}")
                if cc[0].button("Clear purchase register") and sure: store.clear_ledger(active, "books.csv"); st.rerun()
                if cc[1].button("Clear GSTR-2B") and sure: store.clear_ledger(active, "gstr2b.csv"); st.rerun()
                if cc[2].button("Clear both") and sure: store.clear_ledger(active); st.rerun()
    else:
        st.caption("Tip: create a client in the sidebar to save data and reuse it later.")

    books_all = scope.merge_data(saved_b if use_saved else None, up_b, extra_p)
    g2b_all = scope.merge_data(saved_g if use_saved else None, up_g)
    period_text = ""
    if len(books_all) and len(g2b_all):
        # ----- scope: period + GSTIN(s)
        st.markdown("##### 2 · Scope")
        dates = pd.concat([books_all["Invoice Date"], g2b_all["Invoice Date"]])
        opts = scope.period_options(dates)
        s1, s2, s3 = st.columns([1.3, 2.2, 3])
        mode = s1.selectbox("Period", scope.MODES, key="pmode", help="Reconcile everything, or one month, quarter, financial year (Apr-Mar) or a custom date range.")
        start = end = None; plabel = "All periods"
        if mode == "Custom range" and dates.notna().any():
            lo, hi = dates.min().date(), dates.max().date()
            rng = s2.date_input("From - To", (lo, hi), min_value=lo, max_value=hi, format="DD/MM/YYYY", key="prange")
            if isinstance(rng, (tuple, list)) and len(rng) == 2:
                start, end = pd.Timestamp(rng[0]), pd.Timestamp(rng[1]) + pd.Timedelta(hours=23, minutes=59, seconds=59)
                plabel = f"{rng[0]:%d %b %Y} to {rng[1]:%d %b %Y}"
            else:
                start, end = pd.Timestamp(lo), pd.Timestamp(hi) + pd.Timedelta(hours=23, minutes=59, seconds=59); plabel = "All periods"
        elif mode in opts and opts[mode]:
            ch = opts[mode]
            i = s2.selectbox(mode, range(len(ch)), format_func=lambda k: ch[k][0], key=f"pv_{mode}")
            plabel, start, end = ch[i]
        else:
            s2.caption("Using every invoice date in the data.")
        all_g = sorted(set(books_all[scope.RG]) | set(g2b_all[scope.RG]))
        if info:
            all_g = sorted(set(all_g) | set(info["gstins"]))
        sel_g = s3.multiselect("GSTIN(s)", all_g, default=all_g, key=f"gsel_{active}_{hash(tuple(all_g))}",
                               help="Pick one GSTIN for an individual reconciliation, or several to run them all at once.")
        if start is not None and dates.isna().any():
            st.caption(f"{int(dates.isna().sum())} row(s) with a missing/invalid date are excluded from this period (they show in 'All data').")
        st.caption("Periods are filtered by **invoice date**. An invoice dated in an earlier month but reported by the vendor in a later GSTR-2B will look 'missing' - widen the period to include it.")

        bf = scope.in_gstins(scope.in_period(books_all, start, end), sel_g)
        gf = scope.in_gstins(scope.in_period(g2b_all, start, end), sel_g)
        period_text = plabel.split("  (")[0]
        if not sel_g:
            st.warning("Select at least one GSTIN.")
            for k in ("res", "issues", "risk"): st.session_state.pop(k, None)
        else:
            try:
                st.session_state["res"] = recon.reconcile_many(bf, gf, tol)
                st.session_state["res"]["src_books"] = bf.copy(); st.session_state["res"]["src_2b"] = gf.copy()
                st.session_state["issues"] = checks.all_checks_many(bf, gf, client_state.strip(), strict, tol)
                st.session_state["risk"] = recon.vendor_risk(st.session_state["res"], st.session_state["issues"])
                st.session_state["scope_label"] = (plabel, list(sel_g))
                period = period_text
                client = client if len(sel_g) == 0 else (f"{client} - GSTIN {', '.join(sel_g)}" if len(sel_g) <= 2 else f"{client} - {len(sel_g)} GSTINs")
            except ValueError as e:
                for k in ("res", "issues", "risk"): st.session_state.pop(k, None)
                st.warning(str(e))
            except Exception as e:
                st.error(f"Could not process the data: {e}")
    else:
        for k in ("res", "issues", "risk"): st.session_state.pop(k, None)
        if len(books_all) or len(g2b_all):
            st.info("Provide both a Purchase Register and a GSTR-2B (uploaded or saved) to continue.")
    res = st.session_state.get("res")
    issues = st.session_state.get("issues", pd.DataFrame(columns=checks.COLS))
    if res:
        s = res["summary"]
        n_err, n_warn = int((issues["Severity"] == "Error").sum()), int((issues["Severity"] == "Warning").sum())

        # --- data-quality banner
        if n_err:
            st.error(f"**{n_err} error(s) and {n_warn} warning(s) found in your data.** Review the *Sanity checks* tab before relying on these results.")
        elif n_warn:
            st.warning(f"**{n_warn} warning(s)** found in your data - see the *Sanity checks* tab.")
        else:
            st.success("All sanity checks passed - no data-quality issues found.")
        if extra is not None and len(extra):
            st.info(f"Reconciliation includes {len(extra)} invoice(s) added from the Invoice Reader (tab 3).")

        # --- KPI cards
        cards = [("Matched", s["Matched"], "🟢"), ("Missing in 2B", s["Missing in 2B"], "🔴"),
                 ("Missing in books", s["Missing in books"], "🟠"), ("Value mismatch", s["Value mismatch"], "🟠"),
                 ("ITC at risk (Rs)", report.inr(s["ITC at risk (missing in 2B)"])[:-3], "🔴")]
        for col, (lab, val, ico) in zip(st.columns(5), cards):
            with col.container(border=True):
                st.metric(f"{ico} {lab}", val)
        rate = s["Matched"] / max(s["Invoices in books"], 1)
        st.progress(rate, text=f"Match rate: {rate:.0%} of books invoices matched GSTR-2B  |  ITC as per books Rs {report.inr(s['ITC as per books'])}  vs  GSTR-2B Rs {report.inr(s['ITC as per 2B'])}")

        # --- per-GSTIN breakdown (only when more than one GSTIN is reconciled)
        if len(res["by_gstin"]) > 1:
            with st.container(border=True):
                st.caption(f"By GSTIN - {len(res['by_gstin'])} registrations reconciled together")
                bg = res["by_gstin"][["Client GSTIN", "Invoices in books", "Invoices in 2B", "Matched", "Missing in 2B",
                                      "Missing in books", "Value mismatch", "ITC at risk (missing in 2B)"]]
                st.dataframe(bg, use_container_width=True, hide_index=True,
                             column_config={"ITC at risk (missing in 2B)": st.column_config.NumberColumn("ITC at risk (Rs)", format="%.0f")})

        # --- charts
        ch1, ch2 = st.columns(2)
        with ch1.container(border=True):
            st.caption("ITC comparison (Rs)")
            st.bar_chart(pd.DataFrame({"Rs": [s["ITC as per books"], s["ITC as per 2B"], s["ITC at risk (missing in 2B)"]]},
                                      index=["As per books", "As per 2B", "At risk"]), horizontal=True, height=200)
        with ch2.container(border=True):
            st.caption("Invoices by status")
            st.bar_chart(res["all"]["Status"].value_counts().rename("Invoices"), horizontal=True, height=200)

        # --- filters
        allv = res["all"]
        f1, f2, f3 = st.columns([2, 2, 3])
        vend = f1.multiselect("Vendor", sorted(allv["Vendor Name"].unique()), placeholder="All vendors")
        stat = f2.multiselect("Status", list(allv["Status"].unique()), placeholder="All statuses")
        q = f3.text_input("Search", placeholder="Invoice no, vendor or GSTIN")

        def filt(df):
            if vend and "Vendor Name" in df: df = df[df["Vendor Name"].isin(vend)]
            if stat and "Status" in df: df = df[df["Status"].isin(stat)]
            if q:
                m = pd.Series(False, index=df.index)
                for c in [c for c in ("Invoice No", "Vendor Name", "GSTIN", "Vendor") if c in df]:
                    m |= df[c].astype(str).str.contains(q, case=False, na=False)
                df = df[m]
            return df

        COL = {"Matched": "#E8F5EE", "Missing in 2B": "#FDECEA", "Missing in books": "#FFF4E0", "Value mismatch": "#FFF4E0",
               "Error": "#FDECEA", "Warning": "#FFF4E0", "Info": "#EAF0F8"}
        money = lambda v: report.inr(v)

        def pretty(df, key="Status"):
            fmt = {c: money for c in df.columns if df[c].dtype.kind == "f" or c.startswith(("Taxable", "Tax"))}
            sty = df.style.format(fmt, na_rep="")
            if key in df: sty = sty.apply(lambda r: [f"background-color: {COL.get(r[key], '')}"] * len(r), axis=1)
            return sty

        cats = [("Missing in 2B", "missing_in_2b"), ("Missing in books", "missing_in_books"),
                ("Value mismatch", "mismatch"), ("Matched", "matched")]
        fa = filt(allv); fi = filt(issues)
        tabs = st.tabs([f"All ({len(fa)})"] + [f"{n} ({len(filt(res[k]))})" for n, k in cats] + [f"Sanity checks ({len(fi)})"])

        with tabs[0]:
            ev = st.dataframe(pretty(fa), use_container_width=True, hide_index=True, on_select="rerun",
                              selection_mode="single-row", key="all_tbl")
            st.download_button("⬇ Download this view (.csv)", fa.to_csv(index=False), "reconciliation_view.csv", mime="text/csv")
            sel = ev.selection.rows if ev is not None else []
            if sel:
                row = fa.iloc[sel[0]]
                with st.container(border=True):
                    st.markdown(f"**{row['Invoice No']}** - {row['Vendor Name']}  \nStatus: **{row['Status']}**  |  GSTIN `{row['GSTIN']}`  |  Taxable Rs {money(row['Taxable Value'])}  |  Tax Rs {money(row['Tax'])}")
                    rel = issues[issues["Invoice No"].astype(str).str.strip() == str(row["Invoice No"]).strip()]
                    if len(rel):
                        st.markdown("**Sanity checks for this invoice**")
                        for _, i in rel.iterrows(): st.markdown(f"- {i['Severity']}: **{i['Check']}** - {i['Detail']}")
                    else:
                        st.caption("No sanity-check issues on this invoice.")
            else:
                st.caption("Tip: click a row's checkbox on the left to see that invoice's details and any data issues.")
        explain = {"missing_in_2b": "In your books but not in GSTR-2B - ITC at risk until the vendor files.",
                   "missing_in_books": "In GSTR-2B but not booked - check for unrecorded purchases.",
                   "mismatch": "On both sides but tax differs by more than the tolerance.", "matched": "Agree on both sides."}
        for t, (n, k) in zip(tabs[1:5], cats):
            with t:
                st.caption(explain[k]); d = filt(res[k])
                st.dataframe(d.style.format({c: money for c in d.columns if d[c].dtype.kind == "f"}), use_container_width=True, hide_index=True)
                st.download_button(f"⬇ {n} (.csv)", d.to_csv(index=False), f"{k}.csv", mime="text/csv", key=f"dl_{k}")
        with tabs[5]:
            if issues.empty:
                st.success("No issues found.")
            else:
                sev = st.multiselect("Severity", ["Error", "Warning", "Info"], default=["Error", "Warning", "Info"], key="sev")
                d = fi[fi["Severity"].isin(sev)]
                st.bar_chart(issues.groupby("Check").size().sort_values().rename("Issues"), horizontal=True, height=max(160, 28 * issues["Check"].nunique()))
                st.dataframe(pretty(d, "Severity"), use_container_width=True, hide_index=True)
                st.download_button("⬇ Sanity checks (.csv)", d.to_csv(index=False), "sanity_checks.csv", mime="text/csv")
        # --- save this result / history (client mode only)
        if active:
            st.divider()
            sr1, sr2 = st.columns([1, 3])
            if sr1.button("💾 Save this result to client history"):
                lab, gl = st.session_state.get("scope_label", ("", []))
                store.save_run(active, {"period": lab, "gstins": gl, "matched": int(s["Matched"]), "missing_in_2b": int(s["Missing in 2B"]),
                                        "missing_in_books": int(s["Missing in books"]), "value_mismatch": int(s["Value mismatch"]),
                                        "itc_at_risk": float(s["ITC at risk (missing in 2B)"]), "errors": n_err, "warnings": n_warn})
                st.session_state["flash_run"] = "Result saved to history."; st.rerun()
            if st.session_state.get("flash_run"):
                sr2.success(st.session_state.pop("flash_run"))
            runs = store.load_runs(active)
            if runs:
                with st.expander(f"Saved results for {active} ({len(runs)})"):
                    h = pd.DataFrame(runs).rename(columns={"saved_at": "Saved", "period": "Period", "gstins": "GSTINs", "matched": "Matched",
                                                           "missing_in_2b": "Missing in 2B", "missing_in_books": "Missing in books",
                                                           "value_mismatch": "Mismatch", "itc_at_risk": "ITC at risk (Rs)", "errors": "Errors", "warnings": "Warnings"})
                    h["GSTINs"] = h["GSTINs"].map(lambda g: ", ".join(g) if isinstance(g, list) else g)
                    st.dataframe(h.iloc[::-1], use_container_width=True, hide_index=True)
    else:
        st.info("Upload both files to start. Required columns: " + ", ".join(recon.REQUIRED) + ".  Optional: Recipient GSTIN (for several registrations in one file).")

with tab2:
    res = st.session_state.get("res")
    if not res:
        st.info("Run the reconciliation first (tab 1).")
    elif st.session_state["risk"].empty:
        st.success("No vendor has any exception - nothing to follow up.")
    else:
        import urllib.parse, io
        risk = st.session_state["risk"]
        BADGE = {"High": "🔴 High", "Medium": "🟠 Medium", "Low": "🟢 Low"}
        track = st.session_state.setdefault("followup", {})   # GSTIN -> status
        STATUS = ["Not sent", "Sent", "Replied", "Resolved"]
        # widget value is the live source of truth (it is updated before the script reruns)
        status_of = lambda g: st.session_state.get(f"st_{g}", track.get(g, "Not sent"))

        # --- summary cards
        cards = [("Vendors to follow up", len(risk)), ("High risk", int((risk["Risk"] == "High").sum())),
                 ("ITC at risk (Rs)", report.inr(risk["ITC at risk (Rs)"].sum())[:-3]),
                 ("Followed up (sent or later)", f"{sum(1 for g in risk['GSTIN'] if status_of(g) != 'Not sent')} / {len(risk)}")]
        for col, (lab, val) in zip(st.columns(4), cards):
            with col.container(border=True):
                st.metric(lab, val)

        # --- filter + chart
        left, right = st.columns([3, 2])
        with left:
            rf = st.multiselect("Risk level", ["High", "Medium", "Low"], default=["High", "Medium", "Low"], key="rf")
        view = risk[risk["Risk"].isin(rf)].reset_index(drop=True)
        with right.container(border=True):
            st.caption("ITC at risk by vendor (Rs)")
            if view["ITC at risk (Rs)"].sum() > 0:
                st.bar_chart(view.assign(V=view["Vendor Name"].str.slice(0, 22) + " ..." + view["GSTIN"].str[-4:]).set_index("V")["ITC at risk (Rs)"], horizontal=True, height=200)
            else:
                st.caption("No ITC at risk for the selected vendors.")
        show = view.assign(Risk=view["Risk"].map(BADGE), Status=view["GSTIN"].map(status_of))
        ev = st.dataframe(
            show[["Vendor Name", "GSTIN", "Risk", "Risk Score", "Missing in 2B", "Value mismatch", "Missing in books",
                  "ITC at risk (Rs)", "Data issues", "Status"]],
            use_container_width=True, hide_index=True, on_select="rerun", selection_mode="single-row", key="vtbl",
            column_config={"Risk Score": st.column_config.ProgressColumn("Risk Score", min_value=0, max_value=100, format="%d"),
                           "ITC at risk (Rs)": st.column_config.NumberColumn("ITC at risk (Rs)", format="%.0f"),
                           "Missing in 2B": st.column_config.NumberColumn("Not in 2B", width="small"),
                           "Missing in books": st.column_config.NumberColumn("Not in books", width="small"),
                           "Value mismatch": st.column_config.NumberColumn("Mismatch", width="small"),
                           "Issues": st.column_config.NumberColumn("Issues", width="small"),
                           "Data issues": st.column_config.NumberColumn("Data issues", width="small"),
                           "Risk": st.column_config.TextColumn("Risk", width="small"),
                           "GSTIN": st.column_config.TextColumn("GSTIN", width="medium"),
                           "Status": st.column_config.TextColumn("Follow-up", width="small")})
        with st.expander("How is the risk score calculated?"):
            st.markdown("**Score (0-100)** = 25 per invoice missing in 2B + 15 per value mismatch + 10 per invoice missing in books "
                        "+ up to 30 points for the share of that vendor's booked ITC that is at risk (capped at 100).  \n"
                        "**High** = 60 or more, **Medium** = 30 to 59, **Low** = below 30.  \n"
                        "*Data issues* counts sanity-check errors and warnings for the vendor's GSTIN (tab 1).")
        if view.empty:
            st.info("No vendors match the selected risk levels.")
        else:
            sel = ev.selection.rows if ev is not None else []
            v = view.iloc[sel[0]] if sel else view.iloc[0]
            if not sel:
                st.caption("Tip: click a row's checkbox to work on a different vendor. Showing the highest-risk vendor.")

            # --- vendor detail
            st.divider()
            h1, h2 = st.columns([3, 1])
            h1.subheader(f"{BADGE[v['Risk']].split()[0]}  {v['Vendor Name']}")
            h1.caption(f"{v['Risk']} risk  |  GSTIN {v['GSTIN']}  |  Risk score {v['Risk Score']}/100  |  {v['Issues']} issue(s)  |  ITC at risk Rs {report.inr(v['ITC at risk (Rs)'])}")
            track[v["GSTIN"]] = h2.selectbox("Follow-up status", STATUS, index=STATUS.index(track.get(v["GSTIN"], "Not sent")), key=f"st_{v['GSTIN']}")
            det = res["all"][(res["all"]["GSTIN"] == v["GSTIN"]) & (res["all"]["Status"] != "Matched")]
            st.dataframe(det.style.format({c: report.inr for c in ("Taxable Value", "Tax", "Tax Diff")}).apply(
                lambda r: [f"background-color: {dict([('Missing in 2B', '#FDECEA'), ('Missing in books', '#FFF4E0'), ('Value mismatch', '#FFF4E0')]).get(r['Status'], '')}"] * len(r), axis=1),
                use_container_width=True, hide_index=True)
            vi = st.session_state.get("issues", pd.DataFrame(columns=checks.COLS))
            vi = vi[(vi["GSTIN"] == v["GSTIN"]) & (vi["Severity"] != "Info")]
            if len(vi):
                with st.expander(f"Data sanity issues for this vendor ({len(vi)})"):
                    st.dataframe(vi[["Severity", "Check", "Invoice No", "Detail"]], use_container_width=True, hide_index=True)

            # --- messages
            email, wa = recon.vendor_message(v["Vendor Name"], res, firm, period)
            ek, wk = f"email_{v['GSTIN']}", f"wa_{v['GSTIN']}"
            st.session_state.setdefault(ek, email); st.session_state.setdefault(wk, wa)

            def polish(k):
                try:
                    st.session_state[k] = ai.polish_message(api_key, st.session_state[k], model)
                except Exception as e:
                    st.session_state["polish_err"] = str(e)

            m1, m2 = st.tabs(["✉️ Email", "💬 WhatsApp"])
            with m1:
                to = st.text_input("Vendor email (optional)", key=f"to_{v['GSTIN']}")
                st.text_area("Email draft", key=ek, height=260)
                body = st.session_state[ek]
                subj = body.split("\n", 1)[0].replace("Subject:", "").strip()
                text = body.split("\n", 1)[1].strip() if "\n" in body else body
                b1, b2, b3 = st.columns([1, 1, 3])
                b1.link_button("Open in email app", f"mailto:{to}?subject={urllib.parse.quote(subj)}&body={urllib.parse.quote(text)}")
                if api_key: b2.button("✨ Polish with Gemini", key=f"pe_{v['GSTIN']}", on_click=polish, args=(ek,))
            with m2:
                ph = st.text_input("Vendor WhatsApp number with country code (optional)", placeholder="919876543210", key=f"ph_{v['GSTIN']}")
                st.text_area("WhatsApp draft", key=wk, height=180)
                w1, w2, w3 = st.columns([1, 1, 3])
                w1.link_button("Open in WhatsApp", f"https://wa.me/{''.join(ch for ch in ph if ch.isdigit())}?text={urllib.parse.quote(st.session_state[wk])}")
                if api_key: w2.button("✨ Polish with Gemini", key=f"pw_{v['GSTIN']}", on_click=polish, args=(wk,))
            if st.session_state.get("polish_err"):
                st.error(f"Gemini error: {st.session_state.pop('polish_err')}")
            st.caption("Tip: use the copy icon at the top-right of the code box below to copy a message in one click.")
            st.code(st.session_state[wk], language=None)

            # --- bulk pack
            st.divider()
            rows = []
            for _, rr in risk.iterrows():
                e, w = recon.vendor_message(rr["Vendor Name"], res, firm, period)
                rows.append({"Vendor": rr["Vendor Name"], "GSTIN": rr["GSTIN"], "Risk": rr["Risk"], "Risk Score": rr["Risk Score"],
                             "ITC at risk (Rs)": rr["ITC at risk (Rs)"], "Status": status_of(rr["GSTIN"]), "Email": e, "WhatsApp": w})
            pack = pd.DataFrame(rows); buf = io.BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as xw:
                pack.to_excel(xw, sheet_name="Follow-ups", index=False)
                ws = xw.sheets["Follow-ups"]
                for col, wd in zip("ABCDEFGH", [26, 18, 9, 11, 15, 11, 70, 55]): ws.column_dimensions[col].width = wd
            d1, d2 = st.columns([1, 3])
            d1.download_button("⬇ All vendor follow-ups (.xlsx)", buf.getvalue(), "Vendor_Followups.xlsx")
            d2.caption(f"One row per vendor ({len(pack)}) with ready email and WhatsApp text and the follow-up status you set above.")

with tab3:
    st.write("Upload a vendor invoice (image/PDF). Gemini vision extracts the fields; review, then add to the purchase register.")
    inv = st.file_uploader("Invoice", type=["png", "jpg", "jpeg", "pdf"])
    # Removing the file (or choosing a different one) discards the previously extracted row.
    sig = (inv.name, inv.size) if inv else None
    if st.session_state.get("inv_sig") != sig:
        st.session_state.pop("inv", None)
        st.session_state["inv_sig"] = sig
    if inv and st.button("Extract with Gemini"):
        if not api_key:
            st.error("Enter your Gemini API key in the sidebar.")
        else:
            try:
                st.session_state["inv"] = ai.read_invoice(api_key, inv.getvalue(), inv.type, model)
            except Exception as e:
                st.error(f"Gemini error: {e}")
    d = st.session_state.get("inv")
    if d:
        edited = st.data_editor(pd.DataFrame([d]), hide_index=True)
        if st.button("Discard extracted row"):
            st.session_state.pop("inv", None); st.rerun()
        if st.button("Add to purchase register"):
            rows = st.session_state.get("extra_rows", pd.DataFrame())
            new = pd.concat([rows, edited], ignore_index=True)
            new["_k"] = new["GSTIN"].astype(str) + new["Invoice No"].map(recon.norm_inv)
            st.session_state["extra_rows"] = new.drop_duplicates("_k").drop(columns="_k").reset_index(drop=True)
            st.session_state.pop("inv", None)
            st.session_state["flash"] = f"Added {edited.iloc[0]['Invoice No']} to the purchase register. Go to tab 1 to see the updated reconciliation."
            st.rerun()
    if st.session_state.get("flash"):
        st.success(st.session_state.pop("flash"))
    extra_now = st.session_state.get("extra_rows")
    if extra_now is not None and len(extra_now):
        st.subheader(f"Invoices added so far ({len(extra_now)})")
        st.dataframe(extra_now, hide_index=True, use_container_width=True)
        st.caption("These are kept in this browser session only and are merged into the Purchase Register when the reconciliation runs (tab 1). Your Excel file is not changed.")
        c1, c2 = st.columns(2)
        if c1.button("Clear added invoices"):
            st.session_state.pop("extra_rows", None); st.rerun()
        import io
        buf = io.BytesIO(); extra_now.to_excel(buf, sheet_name="Added invoices", index=False)
        c2.download_button("⬇ Download added invoices (.xlsx)", buf.getvalue(), "Added_Invoices.xlsx")

with tab4:
    res = st.session_state.get("res")
    if not res:
        st.info("Run the reconciliation first.")
    else:
        risk = st.session_state["risk"]
        c1, c2, c3 = st.columns(3)
        c1.download_button("⬇ PDF report (.pdf)", report.pdf_report(res, risk, firm, client, period, st.session_state.get('issues')),
                           "GST_Reconciliation_Report.pdf", mime="application/pdf")
        c2.download_button("⬇ Word report (.docx)", report.word_report(res, risk, firm, client, period, st.session_state.get('issues')),
                           "GST_Reconciliation_Report.docx")
        c3.download_button("⬇ Excel workbook (.xlsx)", report.excel_report(res, risk, firm, client, period, st.session_state.get('issues')),
                           "GST_Reconciliation.xlsx")

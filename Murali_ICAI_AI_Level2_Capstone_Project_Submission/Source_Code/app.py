"""MigrateSure screens. Run with: py -m streamlit run app.py"""
import datetime as dt
import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

import coa
import engine as E
import ui

RUNS = Path(os.environ.get("MIGRATESURE_HOME", Path(__file__).parent)) / "runs"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

st.set_page_config(page_title="MigrateSure", layout="wide")
ui.header()
progress = st.empty()  # filled at the end, once files and results are known
ss = st.session_state
ss.setdefault("saved", {})  # column and ledger mappings loaded from a JSON file

tabs = st.tabs(["1 Upload", "2 Map", "3 Run", "4 Dashboard", "5 Corrections", "6 Compare", "7 Sign-off", "8 Oracle COA"])
raw, info = {}, {}
rejected, oracle_seen = [], False  # files on tab 1 that cannot be used
ss.setdefault("gen", 0)  # changing this empties every upload box


def remove_all():
    ss["gen"] += 1
    ss.pop("result", None)


with tabs[0]:
    gen = ss["gen"]
    st.subheader("Upload all files in one go")
    many = st.file_uploader("Select all five files together (the settings file can be included)", type=["xlsx", "csv"],
                            accept_multiple_files=True, key=f"bulk_{gen}")
    bulk, bulk_settings = {}, None
    labels = {title: key for key, (title, _) in E.DATASETS.items()}
    for i, one in enumerate(many or []):
        try:
            frame = E.read_table(one.name, one.getvalue())
        except Exception as ex:
            st.error(f"Could not read {one.name}: {ex}")
            continue
        problem = coa.upload_problem(one.name, frame)
        if problem:
            st.error(problem[1])
            rejected.append(problem[1])
            oracle_seen = oracle_seen or "8 Oracle COA" in problem[1]
            continue
        key = E.detect(one.name, frame)
        if key is None:
            choice = st.selectbox(f"Which data set is {one.name}?", ["(choose)"] + list(labels), key=f"which_{gen}_{i}_{one.name}")
            key = labels.get(choice)
        if key == "settings":
            bulk_settings = one
        elif key in bulk:
            st.warning(f"{one.name} and {bulk[key].name} are both {E.DATASETS[key][0]}. Only {bulk[key].name} is used.")
        elif key:
            bulk[key] = one
    if many:
        st.success(f"{len(bulk)} of 5 data sets recognised")
    st.button("Remove all files", on_click=remove_all, key="remove_all")
    st.divider()
    st.subheader("Or upload one file at a time")
    grid = st.columns(2)
    for n, (key, (title, cols)) in enumerate(E.DATASETS.items()):
        with grid[n % 2].container(border=True):
            up = st.file_uploader(f"**{title}**", type=["xlsx", "csv"], key=f"file_{key}_{gen}")
            if not up and key in bulk:
                up = bulk[key]
                st.caption(f"From the combined upload: {up.name}")
            if up:
                data = up.getvalue()
                try:
                    frame = E.read_table(up.name, data)
                    problem = coa.upload_problem(up.name, frame, key)
                    if problem and problem[0] == "reject":
                        st.error(problem[1])
                        rejected.append(problem[1])
                        oracle_seen = oracle_seen or "8 Oracle COA" in problem[1]
                    else:
                        raw[key] = frame
                        info[key] = {"name": up.name, "hash": E.fingerprint(data)}
                        st.caption(f"\u2705 {len(frame)} rows read")
                        if problem:
                            st.warning(problem[1])
                except Exception as ex:  # show a readable message for a damaged file
                    st.error(f"Could not read {up.name}: {ex}")
            st.download_button("Blank template", E.blank_template(key), f"{title} template.xlsx", XLSX, key=f"tpl_{key}")
    if oracle_seen:
        st.info("Oracle segmented files are checked only on tab **8 Oracle COA**.")
    st.divider()
    st.subheader("Settings")
    defaults = {"cut_over_date": dt.date(2026, 9, 30), "creditors_control_ledger": "Sundry Creditors",
                "debtors_control_ledger": "Sundry Debtors", "tolerance_inr": 1.0}
    sfile = st.file_uploader("Optional settings file (setting, value)", type=["xlsx", "csv"], key=f"settings_file_{gen}") or bulk_settings
    if sfile:
        try:
            s = E.read_table(sfile.name, sfile.getvalue())
            loaded = {E.text(a).lower(): b for a, b in zip(s.iloc[:, 0], s.iloc[:, 1])}
            defaults["cut_over_date"] = E.date_value(loaded.get("cut_over_date")) or defaults["cut_over_date"]
            for k in ("creditors_control_ledger", "debtors_control_ledger"):
                defaults[k] = E.text(loaded.get(k)) or defaults[k]
            t = E.number(loaded.get("tolerance_inr"))
            defaults["tolerance_inr"] = t if t is not None and t >= 0 else defaults["tolerance_inr"]
        except Exception as ex:
            st.error(f"Could not read the settings file: {ex}")
    sig = f"{sfile.name if sfile else 'none'}_{gen}"  # new widgets when a settings file is added
    cutover = st.date_input("Cut-over date", defaults["cut_over_date"], format="DD-MM-YYYY", key=f"cut_{sig}")
    creditors = st.text_input("Creditors control ledger", defaults["creditors_control_ledger"], key=f"cr_{sig}")
    debtors = st.text_input("Debtors control ledger", defaults["debtors_control_ledger"], key=f"dr_{sig}")
    tolerance = st.number_input("Control total tolerance (INR)", min_value=0.0, value=float(defaults["tolerance_inr"]), key=f"tol_{sig}")

colmaps = {}
with tabs[1]:
    saved_file = st.file_uploader("Reload a saved mapping (JSON)", type=["json"], key="map_json")
    if saved_file:
        try:
            ss["saved"] = json.loads(saved_file.getvalue().decode("utf-8"))
        except ValueError:
            st.error("This is not a valid mapping file.")
    saved = ss["saved"]
    st.subheader("Columns")
    if not raw:
        st.info("Upload files on tab 1 first.")
    for key, df in raw.items():
        auto = E.auto_columns(df, key)
        matched = all(auto[c] for c in E.DATASETS[key][1])
        with st.expander(E.DATASETS[key][0] + ("" if matched else " - needs attention"), expanded=not matched):
            options = ["(choose)"] + list(df.columns)
            colmaps[key] = {}
            for need in E.columns_for(key):
                guess = saved.get("columns", {}).get(key, {}).get(need) or auto[need]
                index = options.index(guess) if guess in options else 0
                label = need if need in E.DATASETS[key][1] else f"{need} (optional)"
                pick = st.selectbox(label, options, index=index, key=f"col_{key}_{need}_{info[key]['hash']}_{bool(saved)}")
                colmaps[key][need] = None if pick == "(choose)" else pick

    st.subheader("Ledgers")
    st.caption("Edit or add accounts here. Your uploaded mapping file is not changed.")
    ledger_table = None
    if "mapping" in raw:
        try:
            m = E.apply_columns(raw["mapping"], "mapping", colmaps["mapping"])
            base = pd.DataFrame({c: [E.text(v) for v in m[c]] for c in E.columns_for("mapping")})
            if saved.get("ledgers"):
                base = pd.DataFrame(saved["ledgers"], columns=E.columns_for("mapping")).fillna("")
            ledger_table = st.data_editor(base, num_rows="dynamic", key=f"led_{info['mapping']['hash']}_{bool(saved)}")
            ledger_table = ledger_table.fillna("")
        except ValueError as ex:
            st.warning(str(ex))
    if colmaps:
        payload = {"columns": colmaps, "ledgers": [] if ledger_table is None else ledger_table.to_dict("records")}
        st.download_button("Save mapping", json.dumps(payload, indent=2), "MigrateSure mapping.json", "application/json")

with tabs[2]:
    missing = [t for k, (t, _) in E.DATASETS.items() if k not in raw]
    if missing:
        st.info("Run checks is disabled. Still to upload on tab 1: " + ", ".join(missing))
    for message in rejected:
        st.error(message)
    st.download_button("Download the list of all checks", E.rules_file(), "MigrateSure rule list.xlsx", XLSX, key="rules_list")
    if st.button("Run checks", type="primary", disabled=bool(missing)):
        try:
            tables = {k: E.apply_columns(raw[k], k, colmaps[k]) for k in E.DATASETS}
            if ledger_table is not None:
                edited = ledger_table[ledger_table.astype(str).ne("").any(axis=1)].copy()
                edited["_row"] = range(2, len(edited) + 2)
                tables["mapping"] = edited
            result = E.run_checks(tables, cutover, creditors, debtors, tolerance, info)
            ss["result"] = result
            try:
                E.save_run(result, RUNS)
            except OSError as ex:
                st.warning(f"Results are shown, but run history could not be saved: {ex}")
        except ValueError as ex:
            ss.pop("result", None)
            st.error(str(ex))
    if "result" in ss:
        st.success(f"Last run {ss['result']['run_at']}: {ss['result']['status']}")

result = ss.get("result")
if result:
    now = {k: v["hash"] for k, v in info.items()}
    then = {k: v["hash"] for k, v in result["files"].items()}
    if now != then:
        st.warning("The uploaded files have changed since the last run. Run the checks again.")

with tabs[3]:
    if not result:
        st.info("Run the checks first.")
    else:
        ui.cards(result)
        df = result["findings"]
        if len(df):
            st.subheader("Errors by data set")
            ui.bars(df)
            st.subheader("Error details")
            x, y = st.columns(2)
            sev = x.multiselect("Severity", sorted(df.severity.unique()), key="f_sev")
            data_set = y.multiselect("Data set", sorted(df.dataset.unique()), key="f_ds")
            shown = df[(df.severity.isin(sev) if sev else True) & (df.dataset.isin(data_set) if data_set else True)] if (sev or data_set) else df
            st.dataframe(ui.coloured(shown), hide_index=True)
        else:
            st.success("No errors found.")
        found = E.suggestions(result)
        if found:
            st.subheader("Suggested accounts for unmapped ledgers")
            st.caption(E.SUGGESTION_NOTE)
            st.dataframe(pd.DataFrame(found, columns=E.SUGGESTION_COLUMNS), hide_index=True)

with tabs[4]:
    if not result:
        st.info("Run the checks first.")
    else:
        st.warning(f"**Disclaimer:** {E.CORRECTION_NOTE}")
        st.write("Download the error list, correct the source data, upload the new extract and run the checks again.")
        st.download_button("Download error and correction file", E.correction_file(result), "MigrateSure corrections.xlsx", XLSX)

with tabs[5]:
    runs = E.load_runs(RUNS)
    if len(runs) < 2:
        st.info("Run the checks at least twice to compare.")
    else:
        fixed, new, still = E.compare_runs(runs[-2], runs[-1])
        st.write(f"Previous run {runs[-2]['run_at']} compared with latest run {runs[-1]['run_at']}")
        old_files, new_files = runs[-2].get("files", {}), runs[-1].get("files", {})
        rows, renamed = [], False
        for k in E.DATASETS:
            a, b = old_files.get(k, {}), new_files.get(k, {})
            renamed = renamed or a.get("name") != b.get("name")
            rows.append({"data set": E.DATASETS[k][0], "previous file": a.get("name", ""), "latest file": b.get("name", ""),
                         "content": "Same" if a.get("hash") == b.get("hash") else "Changed"})
        if renamed:
            st.warning("Some file names differ between these two runs. Check that both are for the same data set.")
        st.dataframe(pd.DataFrame(rows), hide_index=True)
        for title, frame in (("Cleared", fixed), ("New", new), ("Still open", still)):
            st.subheader(f"{title}: {len(frame)}")
            if len(frame):
                st.dataframe(frame.astype(str), hide_index=True)

with tabs[6]:
    if not result:
        st.info("Run the checks first.")
    else:
        prepared = st.text_input("Prepared by", key="prepared")
        reviewed = st.text_input("Reviewed by", key="reviewed")
        st.download_button("Sign-off report (Excel)", E.signoff_excel(result, prepared, reviewed), "MigrateSure sign-off.xlsx", XLSX)
        st.download_button("Sign-off report (Word)", E.signoff_word(result, prepared, reviewed), "MigrateSure sign-off.docx", DOCX)
        st.subheader("New ERP System output")
        st.caption(E.ERP_LABEL)
        if result["status"] == "Ready":
            st.download_button("Download New ERP layout", E.erp_export(result), "MigrateSure New ERP prototype.xlsx", XLSX)
        else:
            st.info("Available when the status is Ready.")

with tabs[7]:
    gen = ss["gen"]
    st.subheader("Oracle segmented chart of accounts")
    st.caption("A separate sample flow for Oracle Fusion and EBS. It does not change tabs 1 to 7. No connection to Oracle.")
    picked = st.file_uploader("Select together: legacy trial balance, segment mapping, valid segment values, segment structure",
                              type=["xlsx", "csv"], accept_multiple_files=True, key=f"coa_{gen}")
    frames, marks, used_files = {}, [], {}
    for one in picked or []:
        try:
            frame = E.read_table(one.name, one.getvalue())
        except Exception as ex:
            st.error(f"Could not read {one.name}: {ex}")
            continue
        key = coa.detect(frame)
        if key is None:
            if E.detect(one.name, frame):
                st.warning(f"**{one.name}** is a generic (non-Oracle) file. Remove it here and upload it on tab **1 Upload**.")
            else:
                st.warning(f"**{one.name}** is not in a required Oracle format. Please upload the correct file.")
        elif key in frames:
            st.warning(f"More than one {coa.FILES[key][0]} file. {one.name} is ignored.")
        else:
            frames[key] = frame
            marks.append(E.fingerprint(one.getvalue()))
            used_files[key] = {"name": one.name, "hash": marks[-1]}
    if frames:
        st.success("Recognised: " + ", ".join(coa.FILES[k][0] for k in frames))
    with st.expander("Blank templates"):
        for key, (title, _) in coa.FILES.items():
            st.download_button(title, coa.template(key), f"{title} template.xlsx", XLSX, key=f"coa_tpl_{key}")
    st.button("Remove these files", on_click=remove_all, key="remove_coa", help="Clears all uploads on every tab")
    ready = {"tb", "map", "values"} <= set(frames)
    if not ready:
        st.info("The trial balance, segment mapping and valid values are needed. Without a structure file, 8 segments are assumed.")
    if st.button("Run Oracle checks", type="primary", disabled=not ready, key="run_coa"):
        try:
            ss["coa"] = (marks, coa.run(frames["tb"], frames["map"], frames["values"], frames.get("structure")))
        except ValueError as ex:
            ss.pop("coa", None)
            st.error(str(ex))
    if ready and "coa" in ss and ss["coa"][0] == marks:
        res = ss["coa"][1]
        ui.cards({**res, "rows": {"ledgers": res["rows"]["tb"]}})
        st.subheader("Balancing by business unit")
        st.dataframe(pd.DataFrame([{"business_unit": k, "debit": f"{d:,.2f}", "credit": f"{c:,.2f}",
                                    "difference": f"{d - c:,.2f}"} for k, (d, c) in res["units"].items()]), hide_index=True)
        if len(res["findings"]):
            st.subheader("Errors")
            st.dataframe(ui.coloured(res["findings"]), hide_index=True)
        st.subheader("Trial balance by account combination")
        st.dataframe(pd.DataFrame([{"combination": b["combination"], "account_type": b["account_type"],
                                    "description": b["description"], "debit": f"{b['debit']:,.2f}",
                                    "credit": f"{b['credit']:,.2f}"} for b in res["balances"]]), hide_index=True)
        if res["suggestions"]:
            st.subheader("Suggested natural accounts for unmapped ledgers")
            st.caption(E.SUGGESTION_NOTE + " Set the business unit and other segments yourself.")
            st.dataframe(pd.DataFrame(res["suggestions"], columns=E.SUGGESTION_COLUMNS), hide_index=True)
        st.subheader("Sign-off")
        prepared_by = st.text_input("Prepared by", key="coa_prepared")
        reviewed_by = st.text_input("Reviewed by", key="coa_reviewed")
        st.download_button("Oracle sign-off report (Excel)", coa.signoff_excel(res, prepared_by, reviewed_by, used_files),
                           "Oracle sign-off.xlsx", XLSX, key="coa_so_xlsx")
        st.download_button("Oracle sign-off report (Word)", coa.signoff_word(res, prepared_by, reviewed_by, used_files),
                           "Oracle sign-off.docx", DOCX, key="coa_so_docx")
        st.download_button("Download check report", coa.report(res), "Oracle COA check report.xlsx", XLSX, key="coa_report")
        when = st.date_input("Accounting date", dt.date(2026, 9, 30), format="DD-MM-YYYY", key="coa_date")
        if res["status"] == "Ready":
            for target in ("Fusion", "EBS"):
                st.download_button(f"Download {target} trial balance load file", coa.load_file(res, target, when),
                                   f"{target} GL load prototype.xlsx", XLSX, key=f"coa_{target}")
        else:
            st.info("Load files are available when the status is Ready.")

progress.markdown(ui.steps(len(raw), result), unsafe_allow_html=True)

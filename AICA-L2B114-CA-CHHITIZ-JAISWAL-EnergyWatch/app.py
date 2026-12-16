"""Run with: python -m streamlit run app.py"""
from pathlib import Path
from io import BytesIO
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st
from energywatch.analysis import analyze, summarize, report_markdown, excel_bytes

ROOT = Path(__file__).parent
st.set_page_config(page_title="EnergyWatch", page_icon="⚡", layout="wide")
st.markdown('''<style>
.stApp {background:#f5f8fa} h1,h2,h3{color:#153f50}
[data-testid="stMetricValue"]{font-size:1.35rem}
[data-testid="stMetric"]{background:white;padding:16px;border-radius:12px;border:1px solid #dce6eb}
</style>''', unsafe_allow_html=True)
st.title("⚡ EnergyWatch")
st.caption("Daily energy intelligence · One site · Explainable anomaly detection")
st.write("Compare electricity use with production, identify unusual days, and turn readings into an investigation register.")

with st.sidebar:
    st.header("Analysis settings")
    source = st.radio("Data source", ["90-day sample", "Upload your data"])
    tariff = st.number_input("Flat electricity tariff / kWh", min_value=0.0, value=8.0, step=0.5)
    currency = st.selectbox("Currency label", ["INR", "USD", "EUR", "GBP", "Other"])
    sensitivity = st.slider("Statistical tolerance (higher = fewer flags)", 1.0, 6.0, 3.0, 0.25)
    minimum_pct = st.slider("Minimum excess above baseline (%)", 0, 100, 15, 5)
    st.caption("A day is flagged only when it exceeds both the statistical tolerance and the percentage tolerance.")
    st.divider()
    st.download_button("Download CSV template", "date,energy_kwh,production_units,operating_hours,notes\n2026-09-01,1250,500,8,Example reading\n", "energywatch_template.csv", "text/csv")
    st.caption("No external AI calls. Files are processed by the Python process running this app. Use local hosting for local processing.")


def read_file(upload):
    if upload.size > 10 * 1024 * 1024:
        raise ValueError("File exceeds the 10 MB prototype limit.")
    if upload.name.lower().endswith(".csv"):
        return pd.read_csv(upload)
    return pd.read_excel(upload, sheet_name=0)


def mapped_data(raw, prefix):
    st.write("Map your columns. Use one row per calendar day and ISO dates (YYYY-MM-DD).")
    fields = ["date", "energy_kwh", "production_units", "operating_hours", "notes"]
    selected = {}
    cols = st.columns(3)
    for i, field in enumerate(fields):
        choices = ["(not supplied)"] + list(raw.columns)
        with cols[i % 3]:
            selected[field] = st.selectbox(field, choices, index=choices.index(field) if field in choices else 0, key=f"{prefix}_{field}")
    used = [v for v in selected.values() if v != "(not supplied)"]
    if len(used) != len(set(used)):
        raise ValueError("Map each input column to only one field.")
    return pd.DataFrame({k: raw[v] for k, v in selected.items() if v != "(not supplied)"})


try:
    if source == "90-day sample":
        raw = pd.read_csv(ROOT / "data/sample_90_days.csv")
        st.info("Synthetic factory data: 1 September–29 November 2026. All records are fictional. Ground-truth anomaly labels are kept separately from the model inputs.")
        with st.expander("Preview sample readings"):
            st.dataframe(raw.head(12), hide_index=True)
    else:
        uploaded = st.file_uploader("Upload daily energy readings", type=["csv", "xlsx"])
        if uploaded is None:
            st.info("Upload a CSV/XLSX or select the 90-day sample to explore the dashboard.")
            st.stop()
        original = read_file(uploaded)
        st.dataframe(original.head(10), hide_index=True)
        raw = mapped_data(original, "readings")
    baseline = None
    with st.expander("Optional: use a separate historical reference file"):
        st.write("Without a reference file, the baseline is fitted to the full uploaded dataset. That is exploratory analysis, not a prospective forecast. Date filters below never refit the model.")
        reference_upload = st.file_uploader("Reference CSV/XLSX", type=["csv", "xlsx"], key="reference")
        if reference_upload:
            baseline = mapped_data(read_file(reference_upload), "reference")
    result = analyze(raw, tariff, sensitivity, minimum_pct, baseline)
except (ValueError, TypeError, OSError, KeyError, ImportError) as error:
    st.error(str(error))
    st.stop()

for warning in result.model["warnings"]:
    st.warning(warning)
if not result.quality.empty:
    excluded = result.quality.loc[result.quality.excluded, "source_row"].nunique()
    st.warning(f"Data-quality issues found. {excluded} input rows excluded. Review the Data quality tab.")

lo, hi = result.daily.date.min().date(), result.daily.date.max().date()
period = st.date_input("Display period", value=(lo, hi), min_value=lo, max_value=hi)
if len(period) != 2:
    st.info("Select an end date to complete the period.")
    st.stop()
daily = result.daily[result.daily.date.dt.date.between(period[0], period[1])].copy()
if daily.empty:
    st.warning("No valid readings in this period.")
    st.stop()
s = summarize(daily)
a, b, c, d = st.columns(4)
a.metric("Electricity", f"{s['total_kwh']:,.0f} kWh")
b.metric("Energy cost", f"{currency} {s['total_cost']:,.0f}")
c.metric("Anomaly days", s["anomaly_days"])
d.metric("Flagged excess cost", f"{currency} {s['flagged_excess_cost']:,.0f}")
a, b, c = st.columns(3)
a.metric("Total production", f"{s['production_units']:,.0f}" if s['production_units'] is not None else "Not supplied")
b.metric("Period kWh / production unit", f"{s['weighted_kwh_per_unit']:.3f}" if s['weighted_kwh_per_unit'] is not None else "N/A")
c.metric("Idle consumption review days", s["idle_review_days"])
st.caption("Period intensity includes idle energy. Excess estimates cover flagged days only; they are not verified wastage or guaranteed savings.")

trend, investigation, quality, methodology = st.tabs(["Consumption & production", "Investigation register", "Data quality", "Method & exports"])
with trend:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=daily.date, y=daily.energy_kwh, name="Actual kWh", line=dict(color="#147d92")))
    fig.add_trace(go.Scatter(x=daily.date, y=daily.expected_kwh, name="Expected kWh", line=dict(color="#43a773", dash="dash")))
    fig.add_trace(go.Scatter(x=daily.date, y=daily.threshold_kwh, name="Upper threshold", line=dict(color="#d69b31", dash="dot")))
    flagged = daily[daily.is_anomaly]
    fig.add_trace(go.Scatter(x=flagged.date, y=flagged.energy_kwh, mode="markers", name="Anomaly", marker=dict(color="#d94752", size=11)))
    fig.update_layout(template="plotly_white", height=390, yaxis_title="Electricity (kWh)", legend=dict(orientation="h"), margin=dict(t=25))
    st.plotly_chart(fig, width="stretch")
    if "production_units" in daily:
        left, right = st.columns(2)
        with left:
            st.plotly_chart(px.bar(daily, x="date", y="production_units", title="Daily production", template="plotly_white"), width="stretch")
        with right:
            st.plotly_chart(px.line(daily, x="date", y="kwh_per_unit", title="Operating-day energy intensity", template="plotly_white"), width="stretch")
        st.plotly_chart(px.scatter(daily[daily.production_units > 0], x="production_units", y="energy_kwh", color="is_anomaly", hover_data=["date"], title="Energy versus production", template="plotly_white", color_discrete_map={False: "#147d92", True: "#d94752"}), width="stretch")
with investigation:
    show_all = st.checkbox("Show all valid days")
    view = daily if show_all else daily[daily.is_anomaly | daily.idle_consumption]
    st.write("Check readings, run hours, product mix, maintenance, weather, and equipment left running. A flag alone does not identify the cause.")
    st.dataframe(view, hide_index=True, width="stretch")
with quality:
    st.write(f"Uploaded rows: {len(raw)} · Valid rows: {len(result.daily)}")
    st.dataframe(result.quality, hide_index=True)
    expected_dates = pd.date_range(result.daily.date.min(), result.daily.date.max())
    missing = expected_dates.difference(result.daily.date)
    st.write(f"Missing calendar days within the valid data range: {len(missing)}")
    if len(missing):
        st.write(", ".join(d.strftime("%Y-%m-%d") for d in missing))
    st.caption("Missing days are not filled with zero. Data-quality export covers the entire upload.")
with methodology:
    st.subheader("Explainable baseline")
    st.write(result.model["method"])
    st.json(result.model)
    st.write("Operating days use a robust production-adjusted line when possible, otherwise median intensity. Idle days use a separate median with at least three idle reference days. Sensitivity controls the residual tolerance; the percentage floor prevents tiny deviations being flagged.")
    st.caption("The model does not adjust for weather, product mix, shift patterns, solar generation, or tariff complexity. Input kWh must represent daily consumption, not cumulative meter readings.")
    st.download_button("Download analysis workbook", excel_bytes(result, daily), "EnergyWatch_Analysis.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.download_button("Download investigation report", report_markdown(daily, result.model), "EnergyWatch_Report.md", "text/markdown")
    st.download_button("Download daily CSV", daily.to_csv(index=False), "EnergyWatch_Daily.csv", "text/csv")
    if source == "90-day sample":
        st.download_button("Download 90-day sample", (ROOT / "data/sample_90_days.csv").read_bytes(), "sample_90_days.csv", "text/csv")
st.divider()
st.caption("EnergyWatch · Python capstone prototype · No external AI service · Review anomalies before taking operational decisions")

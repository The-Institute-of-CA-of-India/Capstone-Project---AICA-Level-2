"""Validation, robust baselines, and reports, independent of the UI."""
from dataclasses import dataclass
from io import BytesIO
import numpy as np
import pandas as pd

REQUIRED = ("date", "energy_kwh")
OPTIONAL = ("production_units", "operating_hours", "notes")

@dataclass
class Analysis:
    daily: pd.DataFrame
    quality: pd.DataFrame
    summary: dict
    model: dict


def validate(raw):
    """Strict ISO dates; reject bad rows visibly, never silently coerce to zero."""
    df = raw.copy()
    missing = [c for c in REQUIRED if c not in df]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    df = df.reset_index(drop=True)
    df["source_row"] = np.arange(2, len(df) + 2)
    issues, reject = [], set()
    def mark(mask, field, message, fatal=True):
        for i in df.index[mask]:
            issues.append({"source_row": int(df.at[i, "source_row"]), "field": field,
                           "issue": message, "excluded": fatal})
            if fatal:
                reject.add(i)
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d", errors="coerce")
    mark(df.date.isna(), "date", "Missing/invalid date; use YYYY-MM-DD")
    for col in ("energy_kwh", "production_units", "operating_hours"):
        if col not in df:
            continue
        df[col] = pd.to_numeric(df[col], errors="coerce")
        mark(df[col].isna() | ~np.isfinite(df[col]), col, "Missing or non-finite numeric value")
        mark(df[col] < 0, col, "Negative value")
    if "operating_hours" in df:
        mark(df.operating_hours > 24, "operating_hours", "Daily operating hours exceed 24")
    # All duplicate-date rows are excluded: do not arbitrarily retain a reading.
    mark(df.date.notna() & df.date.duplicated(keep=False), "date", "Duplicate date; consolidate one site reading per day")
    if "production_units" in df:
        mark((df.production_units > 0) & (df.energy_kwh == 0), "energy_kwh",
             "Production with zero energy: verify meter reading", False)
    clean = df.drop(index=list(reject)).sort_values("date").reset_index(drop=True)
    quality = pd.DataFrame(issues, columns=["source_row", "field", "issue", "excluded"])
    if clean.empty:
        raise ValueError("No valid daily readings remain. Correct dates, numbers and duplicate dates.")
    return clean, quality


def robust_fit(x, y):
    """Iterative residual trimming prevents a few spikes from setting the baseline."""
    keep = np.ones(len(y), dtype=bool)
    for _ in range(6):
        if keep.sum() < 5:
            break
        slope, intercept = np.polyfit(x[keep], y[keep], 1)
        residual = y - (intercept + slope * x)
        centre = np.median(residual[keep])
        scale = max(1.4826 * np.median(np.abs(residual[keep] - centre)), 1.0)
        new_keep = np.abs(residual - centre) <= 3.5 * scale
        if new_keep.sum() < 5 or np.array_equal(new_keep, keep):
            break
        keep = new_keep
    slope, intercept = np.polyfit(x[keep], y[keep], 1)
    return float(intercept), float(slope), keep


def analyze(raw, tariff=8.0, sensitivity=3.0, minimum_excess_pct=15.0, baseline=None):
    """Fit once to unfiltered data or an explicit reference set; flags are upper-tail."""
    if tariff < 0 or not np.isfinite(tariff):
        raise ValueError("Tariff must be a finite, non-negative number")
    if not 1 <= sensitivity <= 6 or not 0 <= minimum_excess_pct <= 100:
        raise ValueError("Invalid sensitivity or minimum excess percentage")
    daily, quality = validate(raw)
    reference, reference_quality = validate(baseline) if baseline is not None else (daily.copy(), quality)
    if baseline is not None and not reference_quality.empty:
        rows = ", ".join(str(v) for v in reference_quality.source_row.unique()[:8])
        raise ValueError("Correct reference-file data quality issues before fitting. Source rows: " + rows)
    warnings = []
    if len(reference) < 14:
        warnings.append("Fewer than 14 reference days: treat this baseline as preliminary.")
    use_production = "production_units" in daily and "production_units" in reference
    if use_production:
        train = reference[reference.production_units > 0]
    else:
        train = reference
        warnings.append("No production adjustment: flags reflect consumption only.")
    if len(train) < 5:
        raise ValueError("Need at least five valid operating reference days (or five readings without production).")
    y = train.energy_kwh.to_numpy(float)
    if use_production and train.production_units.nunique() >= 4 and train.production_units.max() - train.production_units.min() > 0.1 * train.production_units.median():
        x = train.production_units.to_numpy(float)
        intercept, slope, keep = robust_fit(x, y)
        if slope > 0 and intercept >= 0:
            method = "Robust linear baseline: fixed daily load + production × variable load"
            expected = intercept + slope * daily.production_units.to_numpy(float)
            train_expected = intercept + slope * x
        else:
            slope = float(np.median(y / x)); intercept = 0.0
            keep = np.ones(len(y), bool)
            method = "Median kWh per production unit (linear fit was not physically plausible)"
            expected = slope * daily.production_units.to_numpy(float)
            train_expected = slope * x
            warnings.append("Linear fit had a negative fixed load or non-positive slope; using median intensity.")
    elif use_production:
        x = train.production_units.to_numpy(float)
        slope = float(np.median(y / x)); intercept = 0.0
        keep = np.ones(len(y), bool)
        method = "Median kWh per production unit (limited production variation)"
        expected = slope * daily.production_units.to_numpy(float)
        train_expected = slope * x
    else:
        intercept = float(np.median(y)); slope = 0.0
        keep = np.ones(len(y), bool)
        method = "Median daily consumption (production unavailable)"
        expected = np.full(len(daily), intercept)
        train_expected = np.full(len(y), intercept)
    residual = y - train_expected
    centre = float(np.median(residual[keep]))
    scale = max(float(1.4826 * np.median(np.abs(residual[keep] - centre))), 1.0)
    expected = np.maximum(expected + centre, 0)
    daily["expected_kwh"] = expected
    daily["threshold_kwh"] = expected + np.maximum(sensitivity * scale, expected * minimum_excess_pct / 100)
    daily["baseline_group"] = "Operating" if use_production else "All days"
    daily["baseline_available"] = True
    daily["idle_consumption"] = False
    if use_production:
        idle = daily.production_units == 0
        daily.loc[idle, "baseline_group"] = "Idle"
        daily.loc[idle, "idle_consumption"] = daily.loc[idle, "energy_kwh"] > 0
        idle_ref = reference.loc[reference.production_units == 0, "energy_kwh"]
        if len(idle_ref) >= 3:
            idle_expected = float(idle_ref.median())
            idle_scale = max(float(1.4826 * (idle_ref - idle_expected).abs().median()), 1.0)
            daily.loc[idle, "expected_kwh"] = idle_expected
            daily.loc[idle, "threshold_kwh"] = idle_expected + max(sensitivity * idle_scale, idle_expected * minimum_excess_pct / 100)
        else:
            daily.loc[idle, ["expected_kwh", "threshold_kwh"]] = np.nan
            daily.loc[idle, "baseline_available"] = False
            if idle.any():
                warnings.append("Fewer than three idle reference days: idle consumption is shown for review without an excess-cost estimate.")
        daily["kwh_per_unit"] = daily.energy_kwh.div(daily.production_units.where(daily.production_units > 0))
        outside = (daily.production_units > 0) & ((daily.production_units < train.production_units.min()) | (daily.production_units > train.production_units.max()))
        if outside.any():
            warnings.append("Some production values lie outside the reference range: baseline extrapolation needs review.")
    else:
        daily["kwh_per_unit"] = np.nan
    daily["excess_kwh"] = (daily.energy_kwh - daily.expected_kwh).clip(lower=0)
    daily["is_anomaly"] = daily.energy_kwh > daily.threshold_kwh
    daily["estimated_excess_cost"] = daily.excess_kwh * tariff
    daily["energy_cost"] = daily.energy_kwh * tariff
    daily["reason"] = np.where(daily.is_anomaly, "Above baseline plus statistical and percentage tolerance", "Within tolerance")
    daily.loc[daily.idle_consumption & ~daily.is_anomaly, "reason"] = "Idle consumption: review standby load; may be legitimate"
    daily.loc[~daily.baseline_available, "reason"] = "Idle consumption: insufficient idle history for baseline"
    daily.loc[daily.is_anomaly & daily.idle_consumption, "reason"] = "Idle-day consumption above idle baseline tolerance"
    summary = summarize(daily)
    model = {"method": method, "fixed_load_kwh": intercept, "variable_kwh_per_unit": slope,
             "residual_centre_kwh": centre, "residual_scale_kwh": scale,
             "reference_days": len(reference), "operating_reference_days": len(train),
             "tariff": tariff, "sensitivity": sensitivity, "minimum_excess_pct": minimum_excess_pct,
             "reference_mode": "Separate reference file" if baseline is not None else "Exploratory fit to uploaded data",
             "warnings": warnings}
    return Analysis(daily, quality, summary, model)


def summarize(df):
    production = float(df.production_units.sum()) if "production_units" in df else None
    return {"valid_days": len(df), "total_kwh": float(df.energy_kwh.sum()),
            "total_cost": float(df.energy_cost.sum()), "production_units": production,
            "weighted_kwh_per_unit": float(df.energy_kwh.sum() / production) if production and production > 0 else None,
            "anomaly_days": int(df.is_anomaly.sum()), "idle_review_days": int(df.idle_consumption.sum()),
            "flagged_excess_kwh": float(df.loc[df.is_anomaly, "excess_kwh"].sum()),
            "flagged_excess_cost": float(df.loc[df.is_anomaly, "estimated_excess_cost"].sum())}


def report_markdown(daily, model):
    s = summarize(daily)
    rows = ["# EnergyWatch — investigation report", "", f"Period: {daily.date.min():%Y-%m-%d} to {daily.date.max():%Y-%m-%d}",
            f"Valid days: {s['valid_days']} | Consumption: {s['total_kwh']:,.1f} kWh | Cost: {s['total_cost']:,.2f}",
            f"Anomalies: {s['anomaly_days']} | Idle consumption review days: {s['idle_review_days']}",
            f"Flagged excess: {s['flagged_excess_kwh']:,.1f} kWh | Estimated cost: {s['flagged_excess_cost']:,.2f}",
            "", "## Method", model['method'], f"Reference: {model['reference_mode']}; {model['reference_days']} days.",
            f"Tolerance: greater of {model['sensitivity']} × residual scale or {model['minimum_excess_pct']}% of expected consumption.",
            "", "## Flagged readings"]
    for _, r in daily[daily.is_anomaly].iterrows():
        rows.append(f"- {r.date:%Y-%m-%d}: actual {r.energy_kwh:,.1f}; expected {r.expected_kwh:,.1f}; excess {r.excess_kwh:,.1f} kWh. {r.reason}.")
    rows += ["", "## Investigation steps", "Verify readings and production units; check operating hours, product mix, maintenance, weather and standby equipment.",
             "", "## Limitations", "Excess cost is an investigation estimate, not verified wastage or guaranteed savings. The model does not establish root cause. Flat tariff excludes demand charges and time-of-use pricing."]
    rows += ["- " + w for w in model['warnings']]
    return "\n".join(rows)


def excel_bytes(result, daily=None):
    daily = result.daily if daily is None else daily
    stream = BytesIO()
    with pd.ExcelWriter(stream, engine="openpyxl") as writer:
        daily.to_excel(writer, sheet_name="Daily analysis", index=False)
        daily[daily.is_anomaly | daily.idle_consumption].to_excel(writer, sheet_name="Investigation register", index=False)
        result.quality.to_excel(writer, sheet_name="Data quality", index=False)
        pd.DataFrame(list(summarize(daily).items()), columns=["Metric", "Value"]).to_excel(writer, sheet_name="Summary", index=False)
        pd.DataFrame([(k, str(v)) for k, v in result.model.items()], columns=["Setting", "Value"]).to_excel(writer, sheet_name="Method", index=False)
        from openpyxl.styles import Font, PatternFill
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for cell in ws[1]:
                cell.font = Font(color="FFFFFF", bold=True)
                cell.fill = PatternFill("solid", fgColor="174A5B")
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(65, max(16, max(len(str(c.value or '')) for c in col) + 2))
            for row in ws.iter_rows(min_row=2):
                for cell in row:
                    if isinstance(cell.value, float):
                        cell.number_format = "#,##0.00"
                    # Escape user-supplied formulas in text fields.
                    if isinstance(cell.value, str) and cell.value.startswith(("=", "+", "-", "@")):
                        cell.value = "'" + cell.value
    return stream.getvalue()

"""Seasonality detection and forecasting (Holt-Winters exponential smoothing)."""
import warnings
import numpy as np
import pandas as pd

try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    from statsmodels.tsa.seasonal import seasonal_decompose
    HAVE_SM = True
except Exception:  # pragma: no cover
    HAVE_SM = False

MONTH_NAMES = ["Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"]


def seasonal_profile(s):
    """Seasonal index by calendar month (1.00 = average month). s: monthly Series with Period index."""
    df = pd.DataFrame({"v": s.values}, index=s.index)
    df["m"] = [p.month for p in s.index]
    # detrend with a centred 12-month moving average when possible
    if len(s) >= 24:
        trend = pd.Series(s.values).rolling(12, center=True, min_periods=6).mean().values
        ratio = df["v"].values / np.where(trend > 0, trend, np.nan)
    else:
        ratio = df["v"].values / df["v"].mean()
    df["r"] = ratio
    idx = df.groupby("m")["r"].mean()
    idx = idx / idx.mean()
    order = [4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3]
    return pd.Series([idx.get(m, np.nan) for m in order], index=MONTH_NAMES)


def seasonality_strength(s):
    """0 = no seasonality, 1 = strongly seasonal (Wang/Hyndman style strength measure)."""
    if not HAVE_SM or len(s) < 24 or (s <= 0).any():
        prof = seasonal_profile(s)
        return float(np.clip((prof.max() - prof.min()) / 2, 0, 1))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = seasonal_decompose(pd.Series(s.values, dtype=float), period=12, model="multiplicative",
                               extrapolate_trend="freq")
    resid = np.log(r.resid.dropna())
    seas_resid = np.log(r.seasonal * r.resid).dropna()
    return float(max(0.0, 1 - np.var(resid) / np.var(seas_resid))) if np.var(seas_resid) > 0 else 0.0


def trend_growth(s):
    """Annualised growth from a log-linear fit."""
    v = np.asarray(s.values, dtype=float)
    if (v <= 0).any() or len(v) < 6:
        return np.nan
    x = np.arange(len(v))
    slope = np.polyfit(x, np.log(v), 1)[0]
    return float(np.exp(slope * 12) - 1)


def forecast(s, horizon=3):
    """Forecast next `horizon` months with an 80%/95% band. Returns DataFrame indexed by future periods."""
    v = pd.Series(np.asarray(s.values, dtype=float))
    future = [s.index[-1] + k for k in range(1, horizon + 1)]
    method = "Holt-Winters (additive trend, multiplicative seasonality)"
    fitted = None
    try:
        if not HAVE_SM or len(v) < 24 or (v <= 0).any():
            raise ValueError
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = ExponentialSmoothing(v, trend="add", damped_trend=True, seasonal="mul",
                                         seasonal_periods=12, initialization_method="estimated").fit()
        fc = model.forecast(horizon).values
        fitted = model.fittedvalues.values
        resid = v.values - fitted
    except Exception:
        method = "Seasonal naive with trend (fallback)"
        g = trend_growth(s)
        g = 0 if not np.isfinite(g) else g
        if len(v) >= 12 + horizon:
            fc = np.array([v.iloc[len(v) - 12 + k] * (1 + g) for k in range(horizon)])
        elif len(v) >= 12:
            fc = np.array([v.iloc[len(v) - 12 + (k % 12)] * (1 + g) for k in range(horizon)])
        else:
            fc = np.repeat(v.iloc[-3:].mean(), horizon)
        resid = v.diff().dropna().values
    sd = float(np.std(resid[-12:])) if len(resid) else 0.0
    steps = np.sqrt(np.arange(1, horizon + 1))
    out = pd.DataFrame({"forecast": fc, "lo80": fc - 1.28 * sd * steps, "hi80": fc + 1.28 * sd * steps,
                        "lo95": fc - 1.96 * sd * steps, "hi95": fc + 1.96 * sd * steps}, index=future)
    out.attrs["method"] = method
    out.attrs["fitted"] = fitted
    return out


def backtest(s, holdout=3):
    """Hold out the last `holdout` months, forecast them, report MAPE (accuracy evidence for the report)."""
    if len(s) < holdout + 6:
        return dict(mape=np.nan, actual=None, forecast=None)
    train, test = s.iloc[:-holdout], s.iloc[-holdout:]
    fc = forecast(train, holdout)
    denom = np.where(test.values == 0, np.nan, test.values)
    mape = float(np.nanmean(np.abs((test.values - fc["forecast"].values) / denom)) * 100)
    return dict(mape=mape, actual=test, forecast=fc)


def summary_table(m):
    """Per-account trend & seasonality summary. m: account x month matrix."""
    rows = []
    for idx, s in m.iterrows():
        if s.sum() <= 0:
            continue
        prof = seasonal_profile(s)
        rows.append(dict(account_code=idx[0], account_name=idx[1], reporting_head=idx[2],
                         annual_growth_pct=trend_growth(s) * 100 if np.isfinite(trend_growth(s)) else np.nan,
                         seasonality_strength=seasonality_strength(s),
                         peak_month=prof.idxmax(), low_month=prof.idxmin(),
                         peak_index=prof.max(), low_index=prof.min()))
    return pd.DataFrame(rows).sort_values("seasonality_strength", ascending=False)

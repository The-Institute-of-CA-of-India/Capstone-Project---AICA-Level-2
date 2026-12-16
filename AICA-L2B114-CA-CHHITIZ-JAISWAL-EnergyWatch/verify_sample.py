"""Create reproducible analysis exports and measured synthetic-data results."""
from pathlib import Path
import json
import pandas as pd
from energywatch.analysis import analyze, excel_bytes, report_markdown
ROOT = Path(__file__).parent
raw = pd.read_csv(ROOT / "data/sample_90_days.csv")
r = analyze(raw)
truth = pd.read_csv(ROOT / "data/sample_ground_truth.csv")
a = r.daily[["date", "is_anomaly"]].copy()
a["date"] = a.date.dt.strftime("%Y-%m-%d")
joined = a.merge(truth, on="date")
tp = int((joined.is_anomaly & joined.expected_anomaly.eq(1)).sum())
fp = int((joined.is_anomaly & joined.expected_anomaly.eq(0)).sum())
fn = int((~joined.is_anomaly & joined.expected_anomaly.eq(1)).sum())
metrics = {"true_positives": tp, "false_positives": fp, "false_negatives": fn,
           "precision": tp / (tp + fp) if tp + fp else None,
           "recall": tp / (tp + fn) if tp + fn else None,
           "summary": r.summary, "model": r.model}
(ROOT / "examples/validation_metrics.json").write_text(json.dumps(metrics, indent=2))
(ROOT / "examples/Sample_Analysis.xlsx").write_bytes(excel_bytes(r))
(ROOT / "examples/Sample_Report.md").write_text(report_markdown(r.daily, r.model))
r.daily.to_csv(ROOT / "examples/Sample_Daily_Analysis.csv", index=False)
print(json.dumps(metrics, indent=2))

"""Measure detection accuracy against the synthetic ground truth.

    python tools/evaluate.py sample_data/customer_master_30k.csv sample_data/ground_truth_30k.csv
"""

import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fawtara_readiness.catalogue import CATALOGUE  # noqa: E402
from fawtara_readiness.checks import prepare, record_checks  # noqa: E402
from fawtara_readiness.duplicates import find_duplicates  # noqa: E402
from fawtara_readiness.loader import load_master  # noqa: E402
from fawtara_readiness.scoring import enrich_findings  # noqa: E402

# Codes whose truth comes from dates, not injection; evaluated separately.
NATURAL = {"LIF-01"}


def evaluate(master, truth, as_of="2026-11-25", master_type="Customer"):
    t0 = time.time()
    df, _, _ = load_master(master)
    p = prepare(df, as_of)
    f1 = record_checks(p, master_type)
    if master_type == "Vendor":
        from fawtara_readiness.checks import shared_iban_findings
        f1 += shared_iban_findings(p)
    t1 = time.time()
    f2, _ = find_duplicates(p)
    t2 = time.time()
    f = enrich_findings(f1 + f2)
    gt = pd.read_csv(truth)
    found = set(zip(f["record_id"], f["code"]))
    true = set(zip(gt["record_id"], gt["code"]))
    rows = []
    for code in sorted(CATALOGUE):
        if code in NATURAL:
            continue
        t = {r for r, c in true if c == code}
        d = {r for r, c in found if c == code}
        if not t and not d:
            continue
        tp = len(t & d)
        rows.append({"code": code, "injected": len(t), "detected": len(d), "true_pos": tp,
                     "missed": len(t - d), "extra": len(d - t),
                     "recall_%": round(100 * tp / len(t), 1) if t else None,
                     "precision_%": round(100 * tp / len(d), 1) if d else None})
    res = pd.DataFrame(rows)
    tp, inj, det = res["true_pos"].sum(), res["injected"].sum(), res["detected"].sum()
    print(res.to_string(index=False))
    print(f"\nOverall recall {100 * tp / inj:.1f}%  precision {100 * tp / det:.1f}%  "
          f"(checks {t1 - t0:.1f}s, duplicates {t2 - t1:.1f}s)")
    return res, f, gt, p


if __name__ == "__main__":
    evaluate(sys.argv[1], sys.argv[2], master_type=sys.argv[3] if len(sys.argv) > 3 else "Customer")

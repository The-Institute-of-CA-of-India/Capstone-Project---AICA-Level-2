"""Round 2 progress test: a BEFORE master and an AFTER master (same records after a
clean-up sprint, plus a few new errors), so the Progress tab can be tested.

    python tools/make_round2.py  ->  sample_data/test_pack/06_round2_BEFORE.xlsx / 07_round2_AFTER.xlsx
"""
import random
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fawtara_readiness.checks import prepare, record_checks  # noqa: E402
from fawtara_readiness.loader import load_master  # noqa: E402

OUT = Path("sample_data/test_pack")
rng = random.Random(2026)
src = pd.read_csv("sample_data/customer_master_30k.csv", dtype=str, keep_default_na=False)
ents = ["OPCO-FOODS", "OPCO-HEALTHCARE"]
before = src[src["Entity"].isin(ents)].sample(n=820, random_state=2026).reset_index(drop=True)
before.to_excel(OUT / "06_round2_BEFORE.xlsx", index=False)

df, mapping, _ = load_master(OUT / "06_round2_BEFORE.xlsx")
p = prepare(df, "2026-11-25")
f = pd.DataFrame(record_checks(p))
codes = f.groupby("record_id")["code"].agg(set).to_dict()
after = before.copy()
col = {v: k for k, v in mapping.items()}
fix_rate = 0.62
for i in range(len(after)):
    rid = f"R{i + 1:06d}"
    for code in sorted(codes.get(rid, ())):
        if rng.random() > fix_rate:
            continue
        r = after.loc[i]
        if code in ("VAT-01", "VAT-02", "VAT-03") and r["Customer Type"] not in ("B2C", "Consumer", "Individual", "consumer"):
            after.loc[i, "VAT Number"] = f"OM12{rng.randint(0, 99999999):08d}"
        elif code == "VAT-06":
            after.loc[i, "VAT Number"] = p.loc[i, "_vatin"]
        elif code == "NAM-03":
            after.loc[i, "Customer Name"] = " ".join(str(r["Customer Name"]).split())
        elif code == "NAM-04":
            after.loc[i, "Arabic Name"] = "شركة " + str(i)
        elif code == "ADR-01":
            after.loc[i, "Address"] = f"Way {rng.randint(100, 999)}, Building {rng.randint(1, 99)}"
            after.loc[i, "City"] = after.loc[i, "City"] or "Muscat"
        elif code == "ADR-05":
            after.loc[i, "Address Line 2"] = after.loc[i, "Address Line 2"] or "Al Khuwair, Block 230"
            after.loc[i, "Address Line 3"] = after.loc[i, "Address Line 3"] or "PO Box 100"
        elif code in ("ADR-06", "ADR-04"):
            after.loc[i, "Postal Code"] = "112"
        elif code in ("ADR-02", "ADR-08"):
            after.loc[i, "Zone"] = "MO"
        elif code == "REG-01":
            after.loc[i, "CR Number"] = str(1500000 + i)
        elif code == "CLS-01":
            after.loc[i, "Customer Type"] = "B2B"
        elif code == "CON-03":
            after.loc[i, "Phone"] = f"+968 9{rng.randint(1000000, 9999999)}"
        elif code == "LIF-01":
            after.loc[i, "Status"] = "Blocked"
# seven new errors introduced during the sprint (the Progress tab must show them as New)
for i in rng.sample(range(len(after)), 7):
    after.loc[i, "Postal Code"] = "PC 999"
after.to_excel(OUT / "07_round2_AFTER.xlsx", index=False)
print("Round 2 files:", len(before), "records")

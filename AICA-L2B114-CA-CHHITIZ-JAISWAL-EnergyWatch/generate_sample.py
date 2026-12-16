"""Deterministic, fictional daily factory readings; labels never enter model inputs."""
from pathlib import Path
import csv
import random
from datetime import date, timedelta

ROOT = Path(__file__).parent

def generate():
    rng = random.Random(42)
    rows, truth = [], []
    spikes = {12: 520, 31: 680, 53: 580, 76: 740}
    for i in range(90):
        day = date(2026, 9, 1) + timedelta(days=i)
        idle = day.weekday() == 6
        production = 0 if idle else rng.randint(330, 720)
        energy = (110 + rng.gauss(0, 9)) if idle else (180 + 2.35 * production + rng.gauss(0, 24))
        label, added = "normal", 0
        if i in spikes:
            added = spikes[i]
            label = "operating_spike"
        if i == 47:  # Sunday 18 October
            added = 360
            label = "idle_spike"
        energy += added
        rows.append({"date": day.isoformat(), "energy_kwh": round(energy, 2),
                     "production_units": production, "operating_hours": 0 if idle else 8,
                     "notes": "Scheduled non-production day" if idle else "Regular production"})
        truth.append({"date": day.isoformat(), "expected_anomaly": int(label != "normal"),
                      "planted_type": label, "added_kwh": added})
    for filename, contents in [("sample_90_days.csv", rows), ("sample_ground_truth.csv", truth)]:
        with (ROOT / "data" / filename).open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(contents[0]))
            writer.writeheader(); writer.writerows(contents)
    invalid = [dict(r) for r in rows[:10]]
    invalid[1]["energy_kwh"] = -10
    invalid[2]["date"] = "not-a-date"
    invalid[3]["production_units"] = "missing"
    invalid[4]["operating_hours"] = 30
    invalid.append(dict(invalid[0]))
    with (ROOT / "data" / "invalid_rows_demo.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(invalid)
    with (ROOT / "data" / "input_template.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader()
    return rows

if __name__ == "__main__":
    generate()
    print("Generated 90 sample days, separate ground truth, template, and invalid-input demo.")

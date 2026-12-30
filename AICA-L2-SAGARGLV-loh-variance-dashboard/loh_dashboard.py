"""LOH forecast-to-forecast variance dashboard.
Usage: python loh_dashboard.py                  (newest .xlsx in input/ + settings.xlsx)
       python loh_dashboard.py --data f.xlsx --settings s.xlsx --out folder
Sign convention: costs are negative in the source; positive variance = favourable.
"""
import argparse, json, sys, datetime, webbrowser
from collections import defaultdict
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parent
MONTHS = ["January","February","March","April","May","June","July","August","September","October","November","December"]
SHEETS = {"PT": ("PTO Current","PTO Prior","PT Volume Current","PT Volume Prior"),
          "VO": ("VO Current","VO Prior","VO Volume Current","VO Volume Prior")}

class DataError(Exception):
    pass

def text(v):
    return v.strip() if isinstance(v, str) else v

def read_rows(wb, name):
    match = [s for s in wb.sheetnames if s.strip().lower() == name.lower()]
    if not match:
        raise DataError(f"Missing tab '{name}'")
    rows, blank = [], 0
    for r in wb[match[0]].iter_rows(values_only=True):
        blank = blank + 1 if all(v is None for v in r) else 0
        if blank > 200:            # some extracts carry ~1m empty rows
            break
        rows.append(r)
    return rows

def read_table(wb, name):
    """Return (forecast name, list of records) from a cost or volume tab."""
    rows = read_rows(wb, name)
    fcst = next((text(v) for r in rows[:5] for v in r if str(v).strip().lower().startswith("fcst")), "?")
    h = next((i for i, r in enumerate(rows) if "Vehicle line" in [text(v) for v in r]), None)
    if h is None:
        raise DataError(f"'{name}': no 'Vehicle line' header found")
    head = [text(v) for v in rows[h]]
    if "January" not in head:
        raise DataError(f"'{name}': no 'January' column in the header row")
    j = head.index("January")
    if head[j:j+12] != MONTHS:
        raise DataError(f"'{name}': month columns are not January to December")
    records = []
    for n, r in enumerate(rows[h+1:], start=h+2):
        if all(v is None for v in r):
            continue
        rec = {head[i]: text(r[i]) for i in range(j) if head[i]}
        try:
            rec["m"] = [float(v or 0) for v in r[j:j+12]]
        except (TypeError, ValueError):
            raise DataError(f"'{name}' row {n}: a month cell is not a number")
        records.append(rec)
    return fcst, records

def read_exchange(wb):
    """Left block = current forecast rates, right block = prior. Rates are local currency per USD."""
    rows = read_rows(wb, "Exchange")
    for i, r in enumerate(rows):
        cols = [k for k, v in enumerate(r) if text(v) == "January"]
        if len(cols) == 2:
            a, b = cols
            rates = {}
            for row in rows[i+1:]:
                name = text(row[a-1]) if row[a-1] else None
                cur, pri = row[a:a+12], row[b:b+12]
                if name and all(isinstance(v, (int, float)) and v for v in cur + pri):
                    rates[name] = (list(cur), list(pri))
            versions = [text(rows[i-1][a]), text(rows[i-1][b])] if i else ["?", "?"]
            return rates, versions
    raise DataError("Exchange tab: could not find the two January-December rate blocks")

def read_settings(path):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    def tab(n):
        return [[text(v) for v in r] for r in read_rows(wb, n)[1:] if any(v not in (None, "") for v in r)]
    return {
        "rates":   {(r[0], r[1], r[2]): float(r[3]) for r in tab("Linear Rates") if r[3] not in (None, "")},
        "regions": {r[0]: r[1] for r in tab("Market Regions")},
        "groups":  {r[0]: r[1] for r in tab("Component Plants")},
        "country": {r[0]: r[1] for r in tab("Plant Countries")},
        "alias":   {r[0]: r[1] for r in tab("Market Aliases")},
        "suffix":  [r[0] for r in tab("Market Suffixes")],
        "comments":[{"compare": r[0], "view": r[1], "item": r[2], "text": r[3], "author": r[4] or ""}
                    for r in tab("Comments") if len(r) > 4 and r[3]],
    }

def calculate(data_path, settings_path):
    cfg = read_settings(settings_path)
    wb = openpyxl.load_workbook(data_path, data_only=True, read_only=True)
    fx_rates, versions = read_exchange(wb)
    rows, names, errors = [], {}, []

    def market(m):
        for s in cfg["suffix"]:
            if m.endswith(" " + s):
                m = m[:-len(s)-1].strip()
        return cfg["alias"].get(m, m)

    for stream, tabs in SHEETS.items():
        keys = (["Component Plant"] if stream == "PT" else []) + ["Assembly Plant", "End Market", "Vehicle line"]
        sets, location = [], {}
        for idx, tab_name in enumerate(tabs):
            fcst, records = read_table(wb, tab_name)
            if idx < 2:
                label = "current" if idx == 0 else "prior"
                if names.setdefault(label, fcst) != fcst:
                    raise DataError(f"'{tab_name}' is {fcst} but other {label} tabs are {names[label]}")
            agg = defaultdict(lambda: [0.0]*12)
            for rec in records:
                try:
                    k = tuple(market(rec[c]) if c == "End Market" else rec[c] for c in keys)
                except KeyError as e:
                    raise DataError(f"'{tab_name}': missing column {e}")
                agg[k] = [x + y for x, y in zip(agg[k], rec["m"])]
                if idx < 2:
                    location[k] = next((v for c, v in rec.items() if "Location" in c), None)
            sets.append(agg)
        cc, pc, vc, vp = sets
        for k in set(vc) | set(vp):
            if k not in cc and k not in pc:
                errors.append(f"{stream}: units with no cost row: {' | '.join(k)}")
        zero = [0.0]*12
        for k in sorted(set(cc) | set(pc)):
            d = dict(zip(keys, k))
            plant = d["Component Plant"] if stream == "PT" else d["Assembly Plant"]
            mkt, veh, loc = d["End Market"], d["Vehicle line"], location.get(k)
            units_c, units_p = vc.get(k, zero), vp.get(k, zero)
            rate = cfg["rates"].get((stream, plant, veh))
            if rate is None:
                if any(units_c) or any(units_p):
                    errors.append(f"Add Linear Rate: {stream} | {plant} | {veh}")
                rate = 0.0
            if mkt not in cfg["regions"]:
                errors.append(f"Add Market Region: {mkt}")
            group = "Assembly"
            if stream == "PT":
                group = cfg["groups"].get(plant)
                if not group:
                    errors.append(f"Add Component Plant group: {plant}")
            currency = cfg["country"].get(loc)
            if currency not in fx_rates:
                errors.append(f"Add Plant Country / exchange rate for location: {loc}")
                continue
            rc, rp = fx_rates[currency]
            p, c = pc.get(k, zero), cc.get(k, zero)
            rows.append({"t": stream, "plant": plant, "ap": d["Assembly Plant"], "veh": veh, "mkt": mkt,
                "reg": cfg["regions"].get(mkt, "?"), "grp": group, "rate": rate, "pc": p, "cc": c,
                "vc": units_c, "vp": units_p,
                "fx": [p[i]*(rp[i]/rc[i]-1) for i in range(12)],
                "vol": [-(units_c[i]-units_p[i])*rate/1e6 for i in range(12)]})
    if errors:
        raise DataError("Please fix these, then run again:\n  " + "\n  ".join(sorted(set(errors))))

    # variance window = first month where the two forecasts differ
    first = next((i for i in range(12) if any(abs(r["cc"][i]-r["pc"][i]) > 1e-8 or r["vc"][i] != r["vp"][i] for r in rows)), 0)
    win = lambda a: sum(a[first:])

    # sourcing: shift in component-plant share within assembly plant x vehicle x component group
    src, pool = defaultdict(lambda: [0.0, 0.0]), defaultdict(lambda: [0.0, 0.0])
    for r in rows:
        if r["t"] == "PT":
            for bucket in (src[(r["plant"], r["ap"], r["veh"])], pool[(r["ap"], r["veh"], r["grp"])]):
                bucket[0] += win(r["vc"]); bucket[1] += win(r["vp"])
    for r in rows:
        r["src"] = 0.0
        if r["t"] != "PT":
            continue
        uc, up = src[(r["plant"], r["ap"], r["veh"])]
        gc, gp = pool[(r["ap"], r["veh"], r["grp"])]
        value = -(uc - (up/gp if gp else 0)*gc) * r["rate"] / 1e6
        r["src"] = value * (win(r["vc"])/uc if uc else (win(r["vp"])/up if up else 0))

    total = {k: sum(sum(r[k]) for r in rows) for k in ("pc", "cc", "fx", "vol")}
    total["src"] = sum(r["src"] for r in rows)
    total["lv"] = total["vol"] - total["src"]
    total["perf"] = total["cc"] - total["pc"] - total["fx"] - total["vol"]
    nocost = sum(sum(r["cc"])-sum(r["pc"]) for r in rows if not any(r["vc"]) and not any(r["vp"]))
    checks = [f"Variance on rows with cost but no units (inside cost performance): {nocost:+.2f}",
              f"Exchange versions used: current = {versions[0]}, prior = {versions[1]}",
              f"Cost rows processed: {len(rows)}"]
    digits = lambda a: [round(x, 9) for x in a]
    out = [{"t": r["t"], "plant": r["plant"], "veh": r["veh"], "mkt": r["mkt"], "reg": r["reg"],
            "pc": digits(r["pc"]), "cc": digits(r["cc"]), "fx": digits(r["fx"]), "vol": digits(r["vol"]),
            "src": round(r["src"], 9), "vc": digits(r["vc"]), "vp": digits(r["vp"])} for r in rows]
    label = lambda f: f.replace("Fcst_", "").replace("_", "+")
    meta = {"current": label(names["current"]), "prior": label(names["prior"]), "first": first,
            "file": Path(data_path).name, "built": datetime.datetime.now().strftime("%d %b %Y %H:%M"),
            "checks": checks}
    meta["comments"] = [c for c in cfg["comments"]
                        if c["compare"] in (None, "", f"{meta['current']} vs {meta['prior']}")]
    return {"meta": meta, "rows": out}, total

HEAD = ["Stream","Plant where incurred","Cost performance (USD M)","of which first variance month",
        "Explanation 1","Amount 1","Explanation 2","Amount 2","Explanation 3","Amount 3","Unexplained","Owner"]

def performance_lines(payload):
    """Cost performance by stream and plant (same basis as the dashboard)."""
    first, lines = payload["meta"]["first"], defaultdict(lambda: [0.0, 0.0])
    for r in payload["rows"]:
        month = [r["cc"][i]-r["pc"][i]-r["fx"][i]-r["vol"][i] for i in range(12)]
        line = lines[(r["t"], r["plant"])]
        line[0] += sum(month); line[1] += month[first]
    return dict(sorted(lines.items(), key=lambda kv: (kv[0][0] != "VO", kv[1][0])))

def write_template(path, payload, lines, typed=None):
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Explanations"
    month = MONTHS[payload["meta"]["first"]]
    ws.append([h.replace("first variance month", month) for h in HEAD])
    for n, ((t, plant), (perf, first)) in enumerate(lines.items(), start=2):
        items, owner = (typed or {}).get((t, plant), ([], ""))
        cells = [v for i in range(3) for v in (items[i] if i < len(items) else [None, None])]
        ws.append([t, plant, round(perf, 2), round(first, 2)] + cells + [f"=C{n}-SUM(F{n},H{n},J{n})", owner or None])
        for col in "EFGHIJL":
            ws[f"{col}{n}"].fill = PatternFill("solid", fgColor="FFF2CC")
        for col in "CDFHJK":
            ws[f"{col}{n}"].number_format = '#,##0.00;-#,##0.00;0.00'
        for col in "EGI":
            ws[f"{col}{n}"].alignment = Alignment(wrap_text=True, vertical="top")
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0B2545")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for col, width in zip("ABCDEFGHIJKL", [8,40,16,16,45,11,45,11,45,11,13,18]):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "C2"
    note = wb.create_sheet("How to fill")
    for t in ["One row per plant. Type only in the yellow cells.",
              "Amounts are USD M: unfavourable is negative, favourable is positive.",
              "Aim for Unexplained = 0.",
              "Save, close, and run the dashboard again. This file is never overwritten."]:
        note.append([t])
    note.column_dimensions["A"].width = 100
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)

def read_explanations(path):
    """Return {(stream, plant): (items, owner)} and the cost performance shown in the file.
    Files with a 'Vehicle line' column are rolled up to plant; identical reasons are added together."""
    rows = read_rows(openpyxl.load_workbook(path, data_only=True, read_only=True), "Explanations")
    skip = 1 if text(rows[0][2]) == "Vehicle line" else 0
    found, shown, owners = defaultdict(dict), defaultdict(float), {}
    for n, r in enumerate(rows[1:], start=2):
        r = [text(v) for v in r] + [None]*14
        if not r[0]:
            continue
        key = (r[0], r[1])
        shown[key] += r[2+skip] if isinstance(r[2+skip], (int, float)) else 0
        owners[key] = r[11+skip] or owners.get(key, "")
        found[key]
        for pos, c in enumerate((4+skip, 6+skip, 8+skip)):
            note, amount = r[c], r[c+1]
            if amount not in (None, "") and not isinstance(amount, (int, float)):
                raise DataError(f"{path.name} row {n}: amount '{amount}' is not a number")
            if note:            # an amount without a reason stays unexplained
                item = found[key].setdefault((pos, str(note)), [str(note), None])
                if amount not in (None, ""):
                    item[1] = (item[1] or 0) + amount
    typed = {k: ([v[i] for i in sorted(v, key=lambda x: x[0])], owners[k]) for k, v in found.items()}
    return typed, shown

def explanations(payload, folder):
    """Create the template on the first run; afterwards read what was typed."""
    meta, lines = payload["meta"], performance_lines(payload)
    path = folder / f"Explanations_{meta['current']}_vs_{meta['prior']}.xlsx"
    typed = {}
    if path.exists():
        typed, shown = read_explanations(path)
        stale = {k for k in set(lines) | set(shown)
                 if k not in lines or k not in shown or abs(shown[k]-lines[k][0]) > 0.03}
        if stale:
            meta["checks"].append(f"{len(stale)} plant(s) in {path.name} no longer match the data. "
                                  "Rename the file and run again for a fresh template, then copy the text across.")
    else:
        write_template(path, payload, lines)
        meta["checks"].append(f"New explanation template created: {path.name}")
    meta["explanations"] = [{"t": k[0], "plant": k[1], "items": typed.get(k, ([], ""))[0],
                             "owner": typed.get(k, ([], ""))[1]} for k in lines]

def build(data_path, settings_path, out_dir, notes_dir=None):
    payload, total = calculate(data_path, settings_path)
    explanations(payload, Path(notes_dir or Path(settings_path).resolve().parent / "explanations"))
    template = (ROOT / "dashboard_template.html").read_text(encoding="utf-8")
    blob = json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c")
    out_dir.mkdir(parents=True, exist_ok=True)
    m = payload["meta"]
    out = out_dir / f"LOH_dashboard_{m['current']}_vs_{m['prior']}.html"
    out.write_text(template.replace("/*__DATA__*/null", blob), encoding="utf-8")
    print(f"\n{m['current']} vs {m['prior']}  (USD M, + = favourable)")
    for label, key in [("Prior cost","pc"),("Exchange","fx"),("Volume","lv"),("Sourcing","src"),("Cost performance","perf"),("Current cost","cc")]:
        print(f"  {label:<18}{total[key]:>12,.2f}")
    print("\n".join("  Check: " + c for c in m["checks"]))
    print(f"\nDashboard written: {out}")
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data"); ap.add_argument("--settings"); ap.add_argument("--out", default=str(ROOT/"output"))
    ap.add_argument("--open", action="store_true"); ap.add_argument("--explanations")
    a = ap.parse_args()
    files = [f for f in (ROOT/"input").glob("*.xlsx") if not f.name.startswith("~$")]
    data, settings = a.data, a.settings
    if not data and files:
        data, settings = max(files, key=lambda p: p.stat().st_mtime), settings or ROOT/"settings.xlsx"
    if not data:
        print("No file in input/. Running the made-up SAMPLE data.")
        data, settings = ROOT/"sample"/"sample_data.xlsx", settings or ROOT/"sample"/"sample_settings.xlsx"
    try:
        result = build(Path(data), Path(settings or ROOT/"settings.xlsx"), Path(a.out), a.explanations)
        if a.open:
            webbrowser.open(result.resolve().as_uri())
    except (DataError, FileNotFoundError, PermissionError) as e:
        sys.exit(f"\nSTOPPED: {e}")

if __name__ == "__main__":
    main()

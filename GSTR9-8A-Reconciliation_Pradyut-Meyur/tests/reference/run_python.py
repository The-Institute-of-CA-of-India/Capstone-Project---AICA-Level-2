"""Python counterpart of run_reference.js (same JSON shape)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from gstrecon import classic as C, dataset as D  # noqa: E402


def side(sheets, src):
    sheets = [{"name": n, "aoa": a, "det": C.detect_header_row(a)} for n, a in sheets]
    best, _ = D.choose_sheet(sheets, src)
    labels = C.build_headers(best["aoa"], best["det"]["index"])
    m = C.auto_map(labels, best["aoa"], best["det"]["index"])
    p = C.parse_records(best["aoa"], best["det"]["index"], m, src, {"labels": labels})
    return {"sheet": best["name"], "hdr": best["det"]["index"], "labels": labels, "map": m, **p}


def run(T, G, S=None):
    res = C.reconcile(T["records"], G["records"], S or {}, {"links": [], "forbidden": []})
    rec = lambda r: {"id": r["id"], "gstin": r["gstin"], "inv": r["inv"], "name": r["name"], "date": C.fmt_date(r["date"]),
                     "taxable": r["taxable"], "igst": r["igst"], "cgst": r["cgst"], "sgst": r["sgst"], "rcm": r["rcm"],
                     "issues": [i["code"] for i in r["issues"]]}
    sm = C.summarize(res["rows"])
    return {"T": {"sheet": T["sheet"], "hdr": T["hdr"], "map": T["map"], "records": [rec(r) for r in T["records"]],
                  "excluded": [x["row"] for x in T["excluded"]]},
            "G": {"sheet": G["sheet"], "hdr": G["hdr"], "map": G["map"], "records": [rec(r) for r in G["records"]],
                  "excluded": [x["row"] for x in G["excluded"]]},
            "rows": [{"status": r["status"], "t": [x["id"] for x in r["t"]], "g": [x["id"] for x in r["g"]],
                      "method": r["method"], "notes": r["notes"], "explanation": r["explanation"], "conf": r["confidence"]}
                     for r in res["rows"]],
            "counts": sm["counts"], "fin": sm["fin"]}


if __name__ == "__main__":
    from gstrecon.xlio import read_workbook
    if sys.argv[1] == "files":
        t, g = Path(sys.argv[2]), Path(sys.argv[3])
        out = run(side(read_workbook(t.read_bytes(), t.name), "T"), side(read_workbook(g.read_bytes(), g.name), "G"))
    else:
        inp = json.loads(Path(sys.argv[2]).read_text())
        out = run(side([("S", inp["T"])], "T"), side([("B2B", inp["G"])], "G"), inp.get("S"))
    print(json.dumps(out))

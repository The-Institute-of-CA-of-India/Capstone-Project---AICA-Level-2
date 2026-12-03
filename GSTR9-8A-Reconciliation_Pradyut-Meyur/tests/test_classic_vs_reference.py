"""Differential tests: the Python engine must give exactly the same result as the original
JavaScript engine of the browser tool (tests/reference/recon-engine.js). Skipped without Node.js."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REF = Path(__file__).parent / "reference"
sys.path.insert(0, str(REF))
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")


def js(args):
    out = subprocess.run([NODE, str(REF / "run_reference.js"), *args], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def py(args):
    import run_python
    from gstrecon.xlio import read_workbook
    if args[0] == "files":
        t, g = Path(args[1]), Path(args[2])
        return run_python.run(run_python.side(read_workbook(t.read_bytes(), t.name), "T"),
                              run_python.side(read_workbook(g.read_bytes(), g.name), "G"))
    inp = json.loads(Path(args[1]).read_text())
    return run_python.run(run_python.side([("S", inp["T"])], "T"), run_python.side([("B2B", inp["G"])], "G"),
                          inp.get("S"))


def assert_same(a, b):
    for side in "TG":
        for k in ("sheet", "hdr", "map", "excluded"):
            assert a[side][k] == b[side][k], (side, k)
        assert a[side]["records"] == b[side]["records"], side
    assert a["counts"] == b["counts"]
    assert a["fin"] == b["fin"]
    assert len(a["rows"]) == len(b["rows"])
    for x, y in zip(a["rows"], b["rows"]):
        assert x == y


def test_sample_files_identical():
    root = Path(__file__).parents[1] / "sample_data"
    args = ["files", str(root / "Sample_Tally_Purchase_Register.xlsx"), str(root / "Sample_GSTR-8A.xlsx")]
    a, b = js(args), py(args)
    assert_same(a, b)
    assert a["counts"]["EXACT MATCH"] == 57 and a["counts"]["AMBIGUOUS MATCH"] == 5


@pytest.mark.parametrize("seed", range(40))
def test_random_registers_identical(seed, tmp_path):
    import fuzz_data
    data = fuzz_data.make(seed, n=40 + seed * 3)
    if seed % 5 == 0:   # also exercise non-default settings
        data["S"] = {"validationWindowDays": 3, "dateTolDays": 2, "fuzzyThreshold": 70,
                     "tol": {"taxable": 1000, "igst": 50, "cgst": 50, "sgst": 50}, "enableL6": seed % 10 == 0}
    p = tmp_path / "in.json"
    p.write_text(json.dumps(data))
    assert_same(js(["aoa", str(p)]), py(["aoa", str(p)]))


def test_planted_expectations():
    """The 99 planted cases of the original tool's test-suite, checked against the Python engine."""
    root = Path(__file__).parents[1] / "sample_data"
    res = py(["files", str(root / "Sample_Tally_Purchase_Register.xlsx"), str(root / "Sample_GSTR-8A.xlsx")])
    recs = {r["id"]: r for r in res["T"]["records"] + res["G"]["records"]}
    pool = list(res["rows"])
    for x in json.loads((REF / "expected.json").read_text()):
        def ok(r):
            if r["status"] != x["status"]:
                return False
            t = [recs[i] for i in r["t"]]
            g = [recs[i] for i in r["g"]]
            tok = (not t) if x.get("tally") is None else any(
                v["inv"] == x["tally"] and (not x.get("gstin") or v["gstin"] == x["gstin"]) for v in t)
            gok = (not g) if x.get("gstr") is None else any(
                v["inv"] == x["gstr"] and (not x.get("gstin") or v["gstin"] == x["gstin"]) for v in g)
            return tok and gok
        i = next((k for k, r in enumerate(pool) if ok(r)), None)
        assert i is not None, x
        pool.pop(i)
    assert not pool

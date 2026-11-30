"""Copy the official PINT OM 1.0.1 code lists and compiled rule files (XSLT) from the
OTA resource packs in reference/ into fawtara_readiness/resources/pint_om/.

    python tools/import_pint_resources.py
"""
import json
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference" / "pint_om_1.0.1"
OUT = ROOT / "fawtara_readiness" / "resources" / "pint_om"
PACKS = {"invoice": "pint-om-resources-dev.zip", "selfbilling": "pint-om-sb-resources-dev.zip", "tdd": "om-tdd-resources-dev.zip"}


def read_gc(data: bytes):
    t = ET.fromstring(data)
    rows = []
    for row in t.iter():
        if row.tag.endswith("Row"):
            vals = {}
            for v in row:
                if v.tag.endswith("Value"):
                    sv = [x for x in v if x.tag.endswith("SimpleValue")]
                    vals[v.get("ColumnRef")] = (sv[0].text or "").strip() if sv else ""
            rows.append(vals)
    return rows


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "codelists").mkdir(parents=True)
    with zipfile.ZipFile(REF / PACKS["invoice"]) as z:
        for name, out in (("ISO3166.gc", "countries"), ("CountrySubdivision.gc", "zones"),
                          ("BuyerSellerIdentifier.gc", "identifier_schemes"), ("EAS.gc", "eas")):
            rows = read_gc(z.read(f"trn-invoice/codelist/{name}"))
            (OUT / "codelists" / f"{out}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    with zipfile.ZipFile(REF / PACKS["selfbilling"]) as z:
        rows = read_gc(z.read("trn-invoice/codelist/transactiontype.gc"))
        (OUT / "codelists" / "transaction_types.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    # compiled rule files (XSLT) for the e-invoice validator, per document family
    for pack, zipname in PACKS.items():
        with zipfile.ZipFile(REF / zipname) as z:
            for n in z.namelist():
                if n.endswith(".xslt"):
                    dest = OUT / "xslt" / pack / n.split("/")[0] / Path(n).name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(z.read(n))
                if "/example/" in n and n.endswith(".xml"):
                    dest = OUT / "examples" / pack / n.split("/")[0] / Path(n).name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(z.read(n))
    (OUT / "VERSION.txt").write_text("PINT OM 1.0.1 (OTA resource packs, -dev builds dated 2026-08-12). "
                                     "Replace with the production release before go-live.\n", encoding="utf-8")
    print("imported to", OUT)


if __name__ == "__main__":
    main()

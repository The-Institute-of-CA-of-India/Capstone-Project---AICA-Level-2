"""Command line entry point.

Examples
    python -m fawtara_readiness sample_data/customer_master_30k.csv
    python -m fawtara_readiness tally_export.xlsx --mask --entity "OPCO-1"
    python -m fawtara_readiness zoho_contacts.csv --mapping my_mapping.json
"""

import argparse
import json
import sys
from pathlib import Path

from .catalogue import set_owner_overrides
from .engine import run

APP_SETTINGS = Path.home() / "Documents" / "Daqeeq" / "settings.json"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fawtara_readiness",
                                 description="Fawtara master data readiness check (runs fully offline).")
    ap.add_argument("input", help="CSV or Excel export of the customer or vendor master")
    ap.add_argument("--out", default="output", help="output folder (default: output)")
    ap.add_argument("--mapping", help="JSON file mapping canonical fields to your column names")
    ap.add_argument("--mask", action="store_true", help="pseudonymise names, contacts and IDs for sharing")
    ap.add_argument("--as-of", help="reference date for dormancy, YYYY-MM-DD (default: today)")
    ap.add_argument("--entity", default="ENTITY-1", help="entity name when the file has no entity column")
    ap.add_argument("--type", default="Customer", choices=["Customer", "Vendor", "Own entity"], help="master type")
    a = ap.parse_args(argv)
    if APP_SETTINGS.exists():                    # owners edited in the desktop app apply here too
        try:
            set_owner_overrides(json.loads(APP_SETTINGS.read_text(encoding="utf-8")).get("owner_map", {}))
        except ValueError:
            pass

    res = run(a.input, a.out, mapping_file=a.mapping, mask=a.mask, as_of=a.as_of,
              default_entity=a.entity, master_type=a.type)
    print(f"Records analysed : {res['records']:,}")
    print(f"Findings         : {res['findings']:,}")
    print(f"Run time         : {res['seconds']} s")
    print(f"Report           : {res['output']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

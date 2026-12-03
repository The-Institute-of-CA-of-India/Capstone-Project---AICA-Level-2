"""Licence Manager – FOR THE VENDOR ONLY. Never give this folder (or private_key.txt) to clients.

  1  First-time setup   creates your signing keys and the tool's licence configuration
  2  Issue / renew       makes a licence key for a client PC (renewal = +1 year from current expiry)
  3  List issued         shows every key issued so far

Run:  license_manager.bat   (or: python license_admin/license_manager.py)
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from gstrecon import ed25519, licensing as L  # noqa: E402

PRIVATE = HERE / "private_key.txt"
LOG = HERE / "issued_licences.csv"
CONFIG = ROOT / "gstrecon" / L.CONFIG_NAME
FIELDS = ["issued_on", "licence_id", "customer", "machine_id", "valid_till", "key"]


def ask(prompt, default=""):
    v = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return v or default


def setup():
    if PRIVATE.exists():
        print("\nSetup was already done – your private key exists:", PRIVATE)
        if ask("Create NEW keys? Old licence keys will stop working in tools built afterwards (yes/no)", "no") != "yes":
            return
    vendor = ask("Your name / firm (shown to clients)", "PRADYUT MEYUR")
    contact = ask("Your phone / e-mail for licence requests (shown to clients)", "9831802787 / gdascoca@yahoo.co.in")
    sk = ed25519.generate_private_key()
    PRIVATE.write_text(sk.hex())
    CONFIG.write_text(json.dumps({"public_key": ed25519.public_key(sk).hex(), "vendor_name": vendor,
                                  "vendor_contact": contact}, indent=2))
    print("\nDone.")
    print(" * Private key (KEEP SECRET, BACK IT UP – without it you cannot issue or renew licences):")
    print("   ", PRIVATE)
    print(" * Licence configuration for the tool:", CONFIG)
    print("Now run build_exe.bat to build the .exe – from then on it has a 7-day trial and needs your licence keys.")


def load_log():
    if not LOG.exists():
        return []
    with open(LOG, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def issue():
    if not PRIVATE.exists():
        print("\nRun option 1 (First-time setup) first.")
        return
    sk = bytes.fromhex(PRIVATE.read_text().strip())
    print("\nThe client sees the Machine ID on the tool's licence screen (or Settings → Licence).")
    machine = ask("Client's Machine ID (or * for any computer)").upper()
    if not machine:
        print("Machine ID is required.")
        return
    prev = [r for r in load_log() if r["machine_id"] == machine]
    last_exp = max((date.fromisoformat(r["valid_till"]) for r in prev), default=None)
    customer = ask("Client name", prev[-1]["customer"] if prev else "")
    years = int(ask("Validity in years", "1"))
    start = max(date.today(), last_exp) if last_exp else date.today()
    expiry = L.add_years(start, years)
    if last_exp:
        print(f"Renewal: current licence valid till {last_exp:%d-%m-%Y} -> new licence valid till {expiry:%d-%m-%Y}")
    custom = ask(f"Valid till (dd-mm-yyyy) – press Enter for {expiry:%d-%m-%Y}", "")
    if custom:
        expiry = datetime.strptime(custom, "%d-%m-%Y").date()
    lid = "L" + datetime.now().strftime("%Y%m%d%H%M%S")
    key = L.issue(sk, customer, machine, expiry, lid)
    # self-check with the public key in the tool's configuration
    payload = L.parse_key(key, json.loads(CONFIG.read_text())["public_key"])
    assert payload["exp"] == expiry.isoformat()
    new = not LOG.exists()
    with open(LOG, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({"issued_on": date.today().isoformat(), "licence_id": lid, "customer": customer,
                    "machine_id": machine, "valid_till": expiry.isoformat(), "key": key})
    out = HERE / "keys" / f"{customer.replace(' ', '_')}_{lid}.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text(f"Licence key for {customer}\nMachine ID: {machine}\nValid till: {expiry:%d-%m-%Y}\n\n{key}\n")
    print(f"\nLICENCE KEY for {customer} (valid till {expiry:%d-%m-%Y}) – send this to the client:\n")
    print(key)
    print(f"\nAlso saved to {out}")


def list_issued():
    rows = load_log()
    if not rows:
        print("\nNo licences issued yet.")
        return
    print(f"\n{'Issued':<11} {'Valid till':<11} {'Machine ID':<20} Client")
    for r in rows:
        print(f"{r['issued_on']:<11} {r['valid_till']:<11} {r['machine_id']:<20} {r['customer']}")


def main():
    if len(sys.argv) > 1:                       # scripted use: setup | issue | list
        {"setup": setup, "issue": issue, "list": list_issued}[sys.argv[1]]()
        return
    while True:
        print("\n=== GSTR-9 Reconciliation – Licence Manager ===")
        print(" 1  First-time setup (create keys)\n 2  Issue / renew a licence\n 3  List issued licences\n 0  Exit")
        c = ask("Choose")
        if c == "1":
            setup()
        elif c == "2":
            issue()
        elif c == "3":
            list_issued()
        elif c == "0":
            break


if __name__ == "__main__":
    main()

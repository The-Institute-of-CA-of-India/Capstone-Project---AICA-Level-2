#!/usr/bin/env python3
"""OmniBooks vendor tool - issue licence keys, support tokens and password-reset tokens.

KEEP THIS FOLDER PRIVATE. private_key.pem is the only thing that can create valid keys. Back it up
(password manager / encrypted USB). If it is lost, every future key needs a new public key inside the program.

Usage (run keygen.bat, or ..\\OmniBooks\\.venv\\Scripts\\python.exe keygen.py ...):

  keygen.py                                   interactive menu
  keygen.py issue --customer "Al Noor Trading LLC" --users 5 --months 12 --install-id ABCD-EF01-2345-6789
            [--plan Business] [--expires 2027-11-21] [--any-pc] [--out "AlNoor.lic"]
  keygen.py support --install-id ... --code AB12-CD34-EF56 [--hours 24] [--who "Noor"]
  keygen.py reset   --install-id ... --code AB12-CD34-EF56 [--user admin] [--hours 24]
  keygen.py verify  OMNI-....                 decode and check any key/token
  keygen.py list                              show the issued-licence register (issued_licences.csv)
  keygen.py new-keypair                       create private_key.pem + public_key.b64 (only once!)

Every licence issued is appended to issued_licences.csv (date, id, customer, users, expiry, install id, key).
"""
import argparse
import base64
import csv
import json
import os
import sys
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
PRIV = os.environ.get("OMNI_PRIVATE_KEY") or os.path.join(HERE, "private_key.pem")
PUB = os.path.join(HERE, "public_key.b64")
REGISTER = os.path.join(HERE, "issued_licences.csv")
PREFIX = "OMNI-"


def _b64e(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _b64d(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def load_private():
    from cryptography.hazmat.primitives import serialization
    if not os.path.exists(PRIV):
        sys.exit(f"Private key not found: {PRIV}\nRun 'keygen.py new-keypair' once (and never again).")
    with open(PRIV, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def sign(payload: dict) -> str:
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return PREFIX + _b64e(body) + "." + _b64e(load_private().sign(body))


def verify(key: str) -> dict:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    key = "".join(key.split())
    pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(open(PUB).read().strip()))
    p64, s64 = key[len(PREFIX):].split(".", 1)
    payload, sig = _b64d(p64), _b64d(s64)
    pub.verify(sig, payload)
    return json.loads(payload)


def next_id():
    n = 1
    if os.path.exists(REGISTER):
        with open(REGISTER, newline="", encoding="utf-8") as f:
            n = sum(1 for _ in csv.reader(f))      # header counts as row 1 -> first licence is 0001 after header
    return f"L-{date.today():%Y%m}-{n:04d}"


def register(row):
    new = not os.path.exists(REGISTER)
    with open(REGISTER, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["issued_at", "licence_id", "customer", "users", "plan", "expires", "install_id", "key"])
        w.writerow(row)


def norm_install(s):
    s = "".join(ch for ch in (s or "").upper() if ch.isalnum())
    if s == "*" or not s:
        return "*"
    if len(s) != 16:
        sys.exit("Installation ID must be 16 characters, e.g. ABCD-EF01-2345-6789 (or * for any computer)")
    return "-".join(s[i:i + 4] for i in range(0, 16, 4))


def cmd_issue(a):
    if a.expires:
        exp = date.fromisoformat(a.expires)
    else:
        exp = date.today() + timedelta(days=int(round(30.44 * a.months)))
    m = "*" if a.any_pc else norm_install(a.install_id)
    lic_id = a.id or next_id()
    payload = dict(t="lic", v=1, id=lic_id, c=a.customer.strip(), u=int(a.users), exp=exp.isoformat(), m=m,
                   plan=a.plan, iat=date.today().isoformat())
    key = sign(payload)
    register([datetime.now().isoformat(timespec="minutes"), lic_id, a.customer, a.users, a.plan, exp.isoformat(), m, key])
    out = a.out or f"{lic_id}_{''.join(ch for ch in a.customer if ch.isalnum())[:24]}.lic"
    with open(os.path.join(HERE, out), "w", encoding="utf-8") as f:
        f.write(key + "\n")
    print(f"\nLicence {lic_id} for {a.customer}: {a.users} user(s), valid to {exp:%d/%m/%Y}, "
          f"{'any computer' if m == '*' else 'Installation ID ' + m}")
    print(f"Saved to {out}. Send the file or paste this key to the customer:\n\n{key}\n")


def cmd_support(a):
    exp = datetime.now() + timedelta(hours=a.hours)
    payload = dict(t="support", v=1, id=f"S-{datetime.now():%Y%m%d%H%M}", m=norm_install(a.install_id),
                   ch=a.code.strip().upper(), exp=exp.isoformat(timespec="minutes"), h=a.hours, who=a.who)
    print(f"\nSupport token (valid until {exp:%d/%m/%Y %H:%M}). Enter it on the customer's login screen > "
          f"Vendor support access:\n\n{sign(payload)}\n")


def cmd_reset(a):
    exp = datetime.now() + timedelta(hours=a.hours)
    payload = dict(t="reset", v=1, id=f"R-{datetime.now():%Y%m%d%H%M}", m=norm_install(a.install_id),
                   ch=a.code.strip().upper(), exp=exp.isoformat(timespec="minutes"), user=a.user.lower())
    print(f"\nPassword-reset token for user '{a.user}' (valid until {exp:%d/%m/%Y %H:%M}). The customer enters it on "
          f"the login screen > Forgotten administrator password:\n\n{sign(payload)}\n")


def cmd_verify(a):
    try:
        d = verify(a.key)
        print("Signature OK:", json.dumps(d, indent=2))
    except Exception as e:                          # noqa: BLE001
        print("NOT VALID:", e)


def cmd_list(a):
    if not os.path.exists(REGISTER):
        print("No licences issued yet.")
        return
    with open(REGISTER, newline="", encoding="utf-8") as f:
        for row in csv.reader(f):
            print(" | ".join(row[:7]))


def cmd_new_keypair(a):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    if os.path.exists(PRIV):
        sys.exit("private_key.pem already exists. Delete it ONLY if you really want a new key (all old keys stop "
                 "working once the program ships the new public key).")
    k = Ed25519PrivateKey.generate()
    with open(PRIV, "wb") as f:
        f.write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()))
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw,
                                                        serialization.PublicFormat.Raw)).decode()
    with open(PUB, "w") as f:
        f.write(pub)
    print("Created private_key.pem and public_key.b64.")
    print("Paste this into OmniBooks\\app\\licence.py as PUBLIC_KEY_B64 and rebuild the EXE:\n", pub)


def interactive():
    print("OmniBooks vendor tool\n 1) Issue licence key\n 2) Support token\n 3) Password-reset token\n 4) Verify a key\n 5) List issued licences\n")
    ch = input("Choice: ").strip()
    if ch == "1":
        a = argparse.Namespace(customer=input("Customer name: "), users=int(input("Number of users: ") or 1),
                               months=int(input("Months (default 12): ") or 12), expires=None,
                               install_id=input("Installation ID (blank = any computer): "), plan=input("Plan name (default Standard): ") or "Standard",
                               id=None, out=None)
        a.any_pc = not a.install_id.strip()
        cmd_issue(a)
    elif ch == "2":
        cmd_support(argparse.Namespace(install_id=input("Installation ID: "), code=input("Request code: "),
                                       hours=int(input("Hours (default 24): ") or 24), who=input("Your name (default Noor): ") or "Noor"))
    elif ch == "3":
        cmd_reset(argparse.Namespace(install_id=input("Installation ID: "), code=input("Request code: "),
                                     user=input("Username (default admin): ") or "admin", hours=int(input("Hours (default 24): ") or 24)))
    elif ch == "4":
        cmd_verify(argparse.Namespace(key=input("Key: ")))
    elif ch == "5":
        cmd_list(None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("issue")
    p.add_argument("--customer", required=True)
    p.add_argument("--users", type=int, required=True)
    p.add_argument("--months", type=int, default=12)
    p.add_argument("--expires")
    p.add_argument("--install-id", default="")
    p.add_argument("--any-pc", action="store_true")
    p.add_argument("--plan", default="Standard")
    p.add_argument("--id")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_issue)
    p = sub.add_parser("support")
    p.add_argument("--install-id", required=True)
    p.add_argument("--code", required=True)
    p.add_argument("--hours", type=int, default=24)
    p.add_argument("--who", default="Noor")
    p.set_defaults(fn=cmd_support)
    p = sub.add_parser("reset")
    p.add_argument("--install-id", required=True)
    p.add_argument("--code", required=True)
    p.add_argument("--user", default="admin")
    p.add_argument("--hours", type=int, default=24)
    p.set_defaults(fn=cmd_reset)
    p = sub.add_parser("verify")
    p.add_argument("key")
    p.set_defaults(fn=cmd_verify)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    sub.add_parser("new-keypair").set_defaults(fn=cmd_new_keypair)
    a = ap.parse_args()
    if not a.cmd:
        interactive()
        return
    if a.cmd == "issue" and not a.any_pc and not a.install_id:
        ap.error("--install-id is required (or --any-pc)")
    a.fn(a)


if __name__ == "__main__":
    main()

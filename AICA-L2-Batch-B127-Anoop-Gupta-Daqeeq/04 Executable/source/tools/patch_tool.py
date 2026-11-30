"""Make and seal Daqeeq patches (v3.2, CR-34).

    python tools/patch_tool.py keys                          create the signing key pair (once)
    python tools/patch_tool.py make --version 3.2.1 --notes "Fixes ..."
                                                             build dist/Daqeeq-patch-3.2.1.dqp

The PRIVATE key is kept outside the project, in %USERPROFILE%\\.daqeeq-signing\\patch_signing_key.json,
so it never goes into a zip, GitHub or the exe. Back it up: without it no further patches can be made
for exes built with its public key. The PUBLIC key is written to app/patch_key.json and built into the exe.
"""

import argparse
import hashlib
import io
import json
import secrets
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import patching  # noqa: E402

KEY_DIR = Path.home() / ".daqeeq-signing"
PRIVATE = KEY_DIR / "patch_signing_key.json"
PUBLIC = ROOT / "app" / "patch_key.json"

# Daqeeq's own code and data that a patch may carry
INCLUDE = [("fawtara_readiness", "*.py"), ("fawtara_readiness/resources", "**/*"), ("app", "fawtara_gui.py"),
           ("app", "themes.py"), ("app/assets", "*")]


# --------------------------------------------------------------------------- RSA key pair
def _probable_prime(n: int) -> bool:
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(40):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(bits: int) -> int:
    while True:
        c = secrets.randbits(bits) | (1 << (bits - 1)) | (1 << (bits - 2)) | 1
        if _probable_prime(c):
            return c


def new_keys(bits=3072):
    e = 65537
    while True:
        p, q = _prime(bits // 2), _prime(bits // 2)
        phi = (p - 1) * (q - 1)
        if p != q and phi % e:
            break
    n, d = p * q, pow(e, -1, phi)
    return {"n": format(n, "x"), "e": format(e, "x")}, {"n": format(n, "x"), "e": format(e, "x"), "d": format(d, "x")}


def ensure_keys():
    """Create the key pair if needed; always (re)write the public key next to the app."""
    if PRIVATE.exists():
        priv = json.loads(PRIVATE.read_text(encoding="utf-8"))
        pub = {"n": priv["n"], "e": priv["e"]}
    else:
        KEY_DIR.mkdir(parents=True, exist_ok=True)
        pub, priv = new_keys()
        priv["created"] = datetime.now().isoformat(timespec="seconds")
        PRIVATE.write_text(json.dumps(priv), encoding="utf-8")
        print(f"New patch signing key created: {PRIVATE}\nBack this file up somewhere safe.")
    pub["fingerprint"] = hashlib.sha256(bytes.fromhex(pub["n"])).hexdigest()[:16]
    PUBLIC.write_text(json.dumps(pub), encoding="utf-8")
    return pub, priv


# --------------------------------------------------------------------------- patch
def collect():
    files = {}
    for folder, pattern in INCLUDE:
        base = ROOT / folder
        for f in sorted(base.glob(pattern)):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
                files[f.relative_to(ROOT).as_posix()] = f.read_bytes()
    return files


def make(version, notes="", out_dir=None):
    if not PRIVATE.exists():
        sys.exit(f"No signing key at {PRIVATE}. Patches must be sealed with the key the exe was built with.")
    priv = json.loads(PRIVATE.read_text(encoding="utf-8"))
    sys.path.insert(0, str(ROOT))
    from fawtara_readiness import __version__
    version = version or __version__
    if __version__ != version:
        sys.exit(f"Set __version__ in fawtara_readiness/__init__.py to {version} first (it is {__version__}).")
    if version.endswith(".0"):
        sys.exit(f"Version {version} is a full release. Raise the last number (e.g. 3.2.1) for a patch.")
    files = collect()
    base = sys.modules["patching"]
    manifest = {"product": "Daqeeq", "version": version, "base_version": ".".join(version.split(".")[:2]) + ".0",
                "created": datetime.now().isoformat(timespec="seconds"), "notes": notes,
                "files": {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}}
    mb = json.dumps(manifest, indent=1, sort_keys=True).encode("utf-8")
    sig = base.sign(mb, priv)
    out_dir = Path(out_dir or ROOT / "dist")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"Daqeeq-patch-{version}.dqp"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)
        z.writestr(base.MANIFEST, mb)
        z.writestr(base.SIGNATURE, sig)
    out.write_bytes(buf.getvalue())
    print(f"{out}  ({len(files)} files, {out.stat().st_size / 1024:,.0f} KB)")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keys")
    mk = sub.add_parser("make")
    mk.add_argument("--version", default="", help="defaults to __version__ in fawtara_readiness/__init__.py")
    mk.add_argument("--notes", default="")
    mk.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "keys":
        ensure_keys()
    else:
        make(a.version, a.notes, a.out)

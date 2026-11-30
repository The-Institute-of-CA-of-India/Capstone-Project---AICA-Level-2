"""Daqeeq patches (v3.2, CR-34).

A patch is a small sealed file (.dqp, a zip) holding a newer copy of Daqeeq's own Python code and
resources. It lets later changes reach users without a new 290 MB exe.

Safety
  - Every patch carries an RSA signature over its manifest; the manifest lists the SHA-256 of every
    file. The exe holds only the PUBLIC key (patch_key.json), so it can check patches but cannot make
    them. The private key stays with the developer (see tools/patch_tool.py).
  - The installed copy is re-checked against the manifest at every start. A changed, extra or missing
    file disables the patch and the built-in version runs.
  - A patch only applies to the exe version it was made for (same major.minor, e.g. 3.2.x).
  - Patches replace Daqeeq's own code only. New libraries or a new Python still need a full rebuild.

This module is part of the launcher and is never replaced by a patch.
"""

import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

PATCH_ROOT = Path.home() / ".daqeeq" / "patches"
ACTIVE = PATCH_ROOT / "active"
MANIFEST = "manifest.json"
SIGNATURE = "manifest.sig"
MAX_FILES = 2000
MAX_BYTES = 40 * 1024 * 1024

# DER prefix of DigestInfo for SHA-256 (EMSA-PKCS1-v1_5, RFC 8017)
_SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


class PatchError(Exception):
    pass


# --------------------------------------------------------------------------- signature
def _emsa(message: bytes, k: int) -> int:
    t = _SHA256_PREFIX + hashlib.sha256(message).digest()
    if k < len(t) + 11:
        raise PatchError("Key too short.")
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return int.from_bytes(em, "big")


def sign(message: bytes, private: dict) -> str:
    n, d = int(private["n"], 16), int(private["d"], 16)
    k = (n.bit_length() + 7) // 8
    return pow(_emsa(message, k), d, n).to_bytes(k, "big").hex()


def verify(message: bytes, sig_hex: str, public: dict) -> bool:
    try:
        n, e = int(public["n"], 16), int(public["e"], 16)
        k = (n.bit_length() + 7) // 8
        s = int(sig_hex.strip(), 16)
        return 0 < s < n and pow(s, e, n) == _emsa(message, k)
    except (ValueError, KeyError, TypeError, PatchError):
        return False


def public_key(base: Path):
    """The public key bundled with the exe, or None when patching is not enabled for this build."""
    for p in (base / "app" / "patch_key.json", base / "patch_key.json"):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None


# --------------------------------------------------------------------------- checks
def _major_minor(v: str) -> str:
    return ".".join(str(v).split(".")[:2])


def _safe_name(name: str) -> bool:
    p = Path(name)
    return not (p.is_absolute() or ".." in p.parts or name.startswith(("/", "\\")) or ":" in name)


def check_manifest(manifest_bytes: bytes, sig_hex: str, public: dict, exe_version: str) -> dict:
    if not public:
        raise PatchError("This copy of Daqeeq was built without patch support.")
    if not verify(manifest_bytes, sig_hex, public):
        raise PatchError("The patch seal is not valid. It was not made for this copy of Daqeeq, "
                         "or the file was changed.")
    m = json.loads(manifest_bytes.decode("utf-8"))
    if m.get("product") != "Daqeeq":
        raise PatchError("This is not a Daqeeq patch.")
    if _major_minor(m.get("base_version", "")) != _major_minor(exe_version):
        raise PatchError(f"This patch is for Daqeeq {m.get('base_version')}; this program is {exe_version}. "
                         "A full update is needed instead.")
    files = m.get("files") or {}
    if not files or len(files) > MAX_FILES or not all(_safe_name(f) for f in files):
        raise PatchError("The patch contents are not valid.")
    return m


def read_patch(path, public: dict, exe_version: str) -> dict:
    """Check a .dqp file without installing it. Returns its manifest."""
    try:
        with zipfile.ZipFile(path) as z:
            mb, sig = z.read(MANIFEST), z.read(SIGNATURE).decode("ascii")
            m = check_manifest(mb, sig, public, exe_version)
            names = set(z.namelist()) - {MANIFEST, SIGNATURE}
            if names != set(m["files"]):
                raise PatchError("The patch contents do not match its seal.")
            total = 0
            for name, digest in m["files"].items():
                data = z.read(name)
                total += len(data)
                if total > MAX_BYTES or hashlib.sha256(data).hexdigest() != digest:
                    raise PatchError("A file in the patch does not match its seal.")
            return m
    except (zipfile.BadZipFile, KeyError, OSError, UnicodeDecodeError, ValueError) as e:
        raise PatchError(f"Not a readable Daqeeq patch ({e.__class__.__name__}).") from None


def install(path, public: dict, exe_version: str) -> dict:
    m = read_patch(path, public, exe_version)
    tmp = PATCH_ROOT / "incoming"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    with zipfile.ZipFile(path) as z:
        for name in list(m["files"]) + [MANIFEST, SIGNATURE]:
            dest = tmp / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(name))
    shutil.rmtree(ACTIVE, ignore_errors=True)
    tmp.rename(ACTIVE)
    return m


def remove() -> bool:
    if ACTIVE.exists():
        shutil.rmtree(ACTIVE, ignore_errors=True)
        return True
    return False


def active_manifest(public: dict, exe_version: str):
    """Manifest of the installed patch if it is intact and fits this exe; otherwise None."""
    try:
        mb = (ACTIVE / MANIFEST).read_bytes()
        sig = (ACTIVE / SIGNATURE).read_text(encoding="ascii")
        m = check_manifest(mb, sig, public, exe_version)
        present = {p.relative_to(ACTIVE).as_posix() for p in ACTIVE.rglob("*") if p.is_file()
                   and "__pycache__" not in p.parts} - {MANIFEST, SIGNATURE}
        if present != set(m["files"]):
            return None
        for name, digest in m["files"].items():
            if hashlib.sha256((ACTIVE / name).read_bytes()).hexdigest() != digest:
                return None
        return m
    except (OSError, ValueError, PatchError):
        return None


def activate(base: Path, exe_version: str):
    """Called by the launcher before Daqeeq's code is imported. Puts a verified patch first on the
    import path and returns its manifest, or returns None (built-in version)."""
    m = active_manifest(public_key(base), exe_version)
    if m is None:
        return None
    sys.dont_write_bytecode = True          # keep the patch folder exactly as sealed
    sys.path.insert(0, str(ACTIVE))
    sys.path.insert(0, str(ACTIVE / "app"))
    sys._daqeeq_patch = {"dir": str(ACTIVE), "version": m.get("version", ""), "base": base}
    return m

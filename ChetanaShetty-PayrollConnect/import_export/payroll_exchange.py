"""Encrypted, signed payroll packages (.payroll from client to CA, .approvedpayroll back).

Package = UTF-8 JSON envelope (data only, never executable):

    {
      "format": "PayrollConnect.Package", "format_version": 1, "kind": "payroll" | "approvedpayroll",
      "header": {company_code, fy, month_index, version, submission_id, created_at, schema_version,
                 payload_sha256, recipient_fingerprint},
      "sender": {"name", "sign_pub", "enc_pub", "fingerprint"},
      "ephemeral_pub": <X25519 one-time public key>,
      "ciphertext": <AES-256-GCM(nonce || ct), AAD = canonical header>,
      "signature": <Ed25519 over canonical(envelope without signature)>
    }

Key agreement: X25519(ephemeral, recipient) -> HKDF-SHA256 -> 256-bit AES-GCM key.
Integrity: GCM tag + Ed25519 signature + SHA-256 of the plaintext payload.
Authenticity: the CA registers the client's signing key on first import (fingerprint shown for
out-of-band confirmation); later packages must be signed by the same key. The client verifies
approved packages against the CA public key it imported.
"""
from __future__ import annotations

import gzip
import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from core.security import (KeyPair, SecurityError, aead_decrypt, aead_encrypt, b64d, b64e, canonical_json,
                           fingerprint, load_ed25519_public, load_x25519_public, public_b64, sha256_hex)

FORMAT = "PayrollConnect.Package"
FORMAT_VERSION = 1
SCHEMA_VERSION = "1.0"
KINDS = ("payroll", "approvedpayroll")
EXTENSIONS = {"payroll": ".payroll", "approvedpayroll": ".approvedpayroll"}


class PackageError(Exception):
    pass


@dataclass
class OpenedPackage:
    kind: str
    header: dict
    sender: dict
    payload: dict
    file_hash: str


def _derive(shared: bytes, kind: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=f"PayrollConnect v{FORMAT_VERSION} {kind}".encode()).derive(shared)


def new_submission_id() -> str:
    return str(uuid.uuid4())


def seal(kind: str, payload: dict, sender: KeyPair, sender_name: str, recipient_enc_pub: str,
         recipient_sign_pub: str, header_fields: dict) -> bytes:
    if kind not in KINDS:
        raise PackageError(f"Unknown package kind {kind}")
    plain = canonical_json(payload)
    header = {
        **header_fields,
        "schema_version": SCHEMA_VERSION,
        "created_at": datetime.now().replace(microsecond=0).isoformat(),
        "payload_sha256": sha256_hex(plain),
        "recipient_fingerprint": fingerprint(recipient_sign_pub, recipient_enc_pub),
    }
    eph = X25519PrivateKey.generate()
    key = _derive(eph.exchange(load_x25519_public(recipient_enc_pub)), kind)
    ciphertext = aead_encrypt(key, gzip.compress(plain), canonical_json(header))
    envelope = {
        "format": FORMAT, "format_version": FORMAT_VERSION, "kind": kind, "header": header,
        "sender": {"name": sender_name, "sign_pub": sender.sign_public_b64, "enc_pub": sender.enc_public_b64,
                   "fingerprint": sender.fingerprint},
        "ephemeral_pub": public_b64(eph.public_key()),
        "ciphertext": b64e(ciphertext),
    }
    envelope["signature"] = b64e(sender.sign_private.sign(canonical_json(envelope)))
    return json.dumps(envelope, indent=1).encode("utf-8")


# ------------------------------------------------------------------ password-protected packages (simple mode)
# Used when the one-time key-card exchange has not been done. The payload is encrypted with AES-256-GCM under a
# key derived from a password agreed between client and CA (scrypt, random salt per file). There is no digital
# signature: anyone who knows the password could create a file, so the CA should agree the password privately.
PW_SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}


def _pw_key(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    import hashlib
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=128 * 1024 * 1024, dklen=32)


def seal_with_password(kind: str, payload: dict, password: str, sender_name: str, header_fields: dict) -> bytes:
    if kind not in KINDS:
        raise PackageError(f"Unknown package kind {kind}")
    if not password:
        raise PackageError("A file password is required.")
    plain = canonical_json(payload)
    header = {**header_fields, "schema_version": SCHEMA_VERSION,
              "created_at": datetime.now().replace(microsecond=0).isoformat(), "payload_sha256": sha256_hex(plain)}
    salt = os.urandom(16)
    kdf = {"name": "scrypt", "salt": b64e(salt), **PW_SCRYPT}
    key = _pw_key(password, salt, **PW_SCRYPT)
    ciphertext = aead_encrypt(key, gzip.compress(plain), canonical_json({"header": header, "kdf": kdf, "kind": kind}))
    env = {"format": FORMAT, "format_version": FORMAT_VERSION, "kind": kind, "protection": "password",
           "header": header, "sender": {"name": sender_name}, "kdf": kdf, "ciphertext": b64e(ciphertext)}
    return json.dumps(env, indent=1).encode("utf-8")


def is_password_protected(data_or_env) -> bool:
    env = data_or_env if isinstance(data_or_env, dict) else read_envelope(data_or_env)
    return env.get("protection") == "password"


def open_with_password(data: bytes, password: str, expected_kind: str | None = None) -> OpenedPackage:
    env = read_envelope(data)
    if env.get("protection") != "password":
        raise PackageError("This file is protected with keys, not with a password.")
    kind = env["kind"]
    if expected_kind and kind != expected_kind:
        raise PackageError(f"Expected a {EXTENSIONS[expected_kind]} file but this is a {EXTENSIONS.get(kind, kind)} file.")
    kdf, header = env["kdf"], env["header"]
    try:
        key = _pw_key(password or "", b64d(kdf["salt"]), int(kdf["n"]), int(kdf["r"]), int(kdf["p"]))
        plain = gzip.decompress(aead_decrypt(key, b64d(env["ciphertext"]),
                                             canonical_json({"header": header, "kdf": kdf, "kind": kind})))
    except (SecurityError, OSError, ValueError, KeyError) as exc:
        raise PackageError("Wrong file password, or the file has been altered.") from exc
    if sha256_hex(plain) != header.get("payload_sha256"):
        raise PackageError("Integrity check failed (payload hash mismatch).")
    return OpenedPackage(kind=kind, header=header, sender=env.get("sender") or {},
                         payload=json.loads(plain.decode("utf-8")), file_hash=sha256_hex(data))


def read_envelope(data: bytes) -> dict:
    try:
        env = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PackageError("Not a Payroll Connect package (unreadable file).") from exc
    if not isinstance(env, dict) or env.get("format") != FORMAT:
        raise PackageError("Not a Payroll Connect package.")
    if env.get("format_version") != FORMAT_VERSION:
        raise PackageError(f"Unsupported package version {env.get('format_version')}.")
    required = (("kind", "header", "kdf", "ciphertext") if env.get("protection") == "password" else
                ("kind", "header", "sender", "ephemeral_pub", "ciphertext", "signature"))
    for k in required:
        if k not in env:
            raise PackageError(f"Package is incomplete (missing {k}).")
    return env


def open_package(data: bytes, recipient: KeyPair, expected_kind: str | None = None,
                 trusted_sender_sign_pub: str | None = None) -> OpenedPackage:
    env = read_envelope(data)
    kind = env["kind"]
    if expected_kind and kind != expected_kind:
        raise PackageError(f"Expected a {EXTENSIONS[expected_kind]} file but this is a {EXTENSIONS.get(kind, kind)} file.")
    sender = env["sender"]
    # 1. signature over the whole envelope
    unsigned = {k: v for k, v in env.items() if k != "signature"}
    try:
        load_ed25519_public(sender["sign_pub"]).verify(b64d(env["signature"]), canonical_json(unsigned))
    except (InvalidSignature, ValueError, KeyError) as exc:
        raise PackageError("Digital signature is invalid - the file has been altered or is not genuine.") from exc
    # 2. sender authenticity
    if trusted_sender_sign_pub and sender["sign_pub"] != trusted_sender_sign_pub:
        raise PackageError("This package was signed by an unknown key (fingerprint "
                           f"{sender.get('fingerprint')}). It does not match the registered key for this party.")
    # 3. recipient check
    header = env["header"]
    if header.get("recipient_fingerprint") != recipient.fingerprint:
        raise PackageError("This package was encrypted for a different recipient.")
    # 4. decrypt + integrity
    try:
        key = _derive(recipient.enc_private.exchange(load_x25519_public(env["ephemeral_pub"])), kind)
        plain = gzip.decompress(aead_decrypt(key, b64d(env["ciphertext"]), canonical_json(header)))
    except (SecurityError, OSError, ValueError) as exc:
        raise PackageError("Package could not be decrypted - it is corrupted or tampered with.") from exc
    if sha256_hex(plain) != header.get("payload_sha256"):
        raise PackageError("Integrity check failed (payload hash mismatch).")
    payload = json.loads(plain.decode("utf-8"))
    return OpenedPackage(kind=kind, header=header, sender=sender, payload=payload, file_hash=sha256_hex(data))


def package_filename(company_code: str, fy_label_text: str, month_name: str, kind: str, version: int) -> str:
    tag = "Payroll" if kind == "payroll" else "Approved"
    safe = "".join(ch for ch in company_code if ch.isalnum() or ch in "-_")
    return f"{safe}_{fy_label_text}_{month_name}_{tag}_V{version:02d}{EXTENSIONS[kind]}"


# ------------------------------------------------------------------ public key cards
def export_key_card(kp: KeyPair, name: str, role: str) -> bytes:
    card = {"format": "PayrollConnect.KeyCard", "role": role, "name": name, "sign_pub": kp.sign_public_b64,
            "enc_pub": kp.enc_public_b64, "fingerprint": kp.fingerprint,
            "created_at": datetime.now().replace(microsecond=0).isoformat()}
    card["self_signature"] = b64e(kp.sign_private.sign(canonical_json(card)))
    return json.dumps(card, indent=1).encode("utf-8")


def read_key_card(data: bytes) -> dict:
    try:
        card = json.loads(data.decode("utf-8"))
        assert card.get("format") == "PayrollConnect.KeyCard"
        sig = card.pop("self_signature")
        load_ed25519_public(card["sign_pub"]).verify(b64d(sig), canonical_json(card))
        load_x25519_public(card["enc_pub"])
    except Exception as exc:
        raise PackageError("Invalid or damaged public key file.") from exc
    if card["fingerprint"] != fingerprint(card["sign_pub"], card["enc_pub"]):
        raise PackageError("Key fingerprint mismatch.")
    return card


def write_bytes(path, data: bytes) -> None:
    tmp = str(path) + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)

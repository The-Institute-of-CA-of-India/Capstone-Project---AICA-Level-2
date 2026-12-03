"""Pure-Python, Fernet-compatible encryption (AES-128-CBC + HMAC-SHA256).

Used only if the `cryptography` package cannot load its compiled module on a
PC (e.g. "DLL load failed while importing _rust"). Tokens are byte-for-byte
in the Fernet format, so data written by either implementation can be read by
the other. Only short secrets (portal passwords) are encrypted, so the speed
of pure-Python AES is irrelevant.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import struct
import time


class InvalidToken(Exception):
    pass


# ---- AES-128 ------------------------------------------------------------------
def _build_tables():
    sbox = [0] * 256
    p = q = 1
    sbox[0] = 0x63
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1) | (q >> 7)) ^ ((q << 2) | (q >> 6)) ^ ((q << 3) | (q >> 5)) ^ ((q << 4) | (q >> 4))
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i
    return sbox, inv


_SBOX, _INV_SBOX = _build_tables()
_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]


def _xt(a: int) -> int:
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1


def _mul(a: int, b: int) -> int:
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xt(a)
        b >>= 1
    return r


def _expand_key(key: bytes) -> list[list[int]]:
    words = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 44):
        t = list(words[i - 1])
        if i % 4 == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= _RCON[i // 4 - 1]
        words.append([a ^ b for a, b in zip(words[i - 4], t)])
    return [sum(words[r * 4:r * 4 + 4], []) for r in range(11)]


def _encrypt_block(rk, block: bytes) -> bytes:
    s = [b ^ k for b, k in zip(block, rk[0])]
    for rnd in range(1, 11):
        s = [_SBOX[b] for b in s]
        s = [s[(i + 4 * (i % 4)) % 16] for i in range(16)]          # ShiftRows
        if rnd != 10:
            out = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                out += [_xt(a[0]) ^ _xt(a[1]) ^ a[1] ^ a[2] ^ a[3],
                        a[0] ^ _xt(a[1]) ^ _xt(a[2]) ^ a[2] ^ a[3],
                        a[0] ^ a[1] ^ _xt(a[2]) ^ _xt(a[3]) ^ a[3],
                        _xt(a[0]) ^ a[0] ^ a[1] ^ a[2] ^ _xt(a[3])]
            s = out
        s = [b ^ k for b, k in zip(s, rk[rnd])]
    return bytes(s)


def _decrypt_block(rk, block: bytes) -> bytes:
    s = [b ^ k for b, k in zip(block, rk[10])]
    for rnd in range(9, -1, -1):
        s = [s[(i - 4 * (i % 4)) % 16] for i in range(16)]          # InvShiftRows
        s = [_INV_SBOX[b] for b in s]
        s = [b ^ k for b, k in zip(s, rk[rnd])]
        if rnd != 0:
            out = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                out += [_mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9),
                        _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13),
                        _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11),
                        _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)]
            s = out
    return bytes(s)


# ---- Fernet -----------------------------------------------------------------------
class Fernet:
    def __init__(self, key: bytes | str):
        raw = base64.urlsafe_b64decode(key)
        if len(raw) != 32:
            raise ValueError("Fernet key must be 32 url-safe base64-encoded bytes.")
        self._signing_key, self._rk = raw[:16], _expand_key(raw[16:])

    @staticmethod
    def generate_key() -> bytes:
        return base64.urlsafe_b64encode(os.urandom(32))

    def encrypt(self, data: bytes) -> bytes:
        iv = os.urandom(16)
        pad = 16 - len(data) % 16
        padded = data + bytes([pad]) * pad
        prev, out = iv, b""
        for i in range(0, len(padded), 16):
            prev = _encrypt_block(self._rk, bytes(a ^ b for a, b in zip(padded[i:i + 16], prev)))
            out += prev
        body = b"\x80" + struct.pack(">Q", int(time.time())) + iv + out
        mac = hmac.new(self._signing_key, body, hashlib.sha256).digest()
        return base64.urlsafe_b64encode(body + mac)

    def decrypt(self, token: bytes | str) -> bytes:
        try:
            data = base64.urlsafe_b64decode(token)
        except (TypeError, binascii.Error) as exc:
            raise InvalidToken from exc
        if len(data) < 57 or data[0] != 0x80 or (len(data) - 57) % 16:
            raise InvalidToken
        body, mac = data[:-32], data[-32:]
        if not hmac.compare_digest(hmac.new(self._signing_key, body, hashlib.sha256).digest(), mac):
            raise InvalidToken
        iv, ct = body[9:25], body[25:]
        prev, out = iv, b""
        for i in range(0, len(ct), 16):
            blk = ct[i:i + 16]
            out += bytes(a ^ b for a, b in zip(_decrypt_block(self._rk, blk), prev))
            prev = blk
        pad = out[-1] if out else 0
        if not 1 <= pad <= 16 or out[-pad:] != bytes([pad]) * pad:
            raise InvalidToken
        return out[:-pad]

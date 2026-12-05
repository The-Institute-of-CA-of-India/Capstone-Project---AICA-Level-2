"""Time-based one-time codes (RFC 6238), as used by free authenticator apps."""
import base64, hashlib, hmac, secrets, struct, time
from urllib.parse import quote

def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode()

def code(secret, step):
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    at = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[at:at + 4])[0] & 0x7fffffff) % 1000000:06d}"

def match(secret, entered, after=0, now=None):
    """Returns the time step of a valid code that has not been used before, else None."""
    current = int((now or time.time()) // 30)
    for step in (current - 1, current, current + 1):
        if step > after and hmac.compare_digest(code(secret, step), entered):
            return step

def uri(secret, user, issuer):
    return f"otpauth://totp/{quote(issuer)}:{quote(user)}?secret={secret}&issuer={quote(issuer)}"

def backup_codes():
    return [f"{secrets.token_hex(4)}-{secrets.token_hex(4)}" for _ in range(8)]

def digest(text):
    return hashlib.sha256(text.strip().lower().encode()).hexdigest()
